"""Experiment 1, Stage D: frozen confirmation of the reduced policy set.

The protocol is docs/phase4/exp1/CONFIRMATION_PROTOCOL.md. Everything that decides the outcome
(seed, path counts, cells, policies and their parameters, comparisons, margin, multiple-comparison
rule, classification rules) is fixed in the constants below and was committed before the run.
Do not edit them after the run; a change needs a new protocol revision and new seeds.

    uv run --frozen python scripts/p4e1_confirm.py --workers 4 \\
        --out docs/phase4/exp1/results/confirmation.json

Paths are simulated in chunks without the on-disk cache (the arrays for 4,000 paths would
not fit in memory at once). Each path is generated from its own seeded stream, so a chunked
run gives exactly the paths an unchunked run would.
"""

from __future__ import annotations

import argparse
import dataclasses
import math
import os
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p4e1_explore as X

from pts.portfolio.position import arrays, metrics, sim, targets
from pts.portfolio.position import managers as M
from pts.strict_json import dumps_strict

# ------------------------------------------------------------------ frozen protocol constants
PROTOCOL_VERSION = "exp1-confirmation-v1"
SEED = 20261228  # new; exploration used 20261227, demos 20261224, Phase 3 20261225
SEED_RANKING = 20261229
PATHS = 4000
PATHS_RANKING = 2000
CHUNK = 400
MARGIN = 0.005  # 0.5 pp of annualised log growth: the minimum economically meaningful effect
ALPHA = 0.05
TURNOVER_RATIO_B = 0.75  # operational improvement needs at least a 25% turnover cut
DD_MARGIN = 0.02  # 2 pp of mean maximum drawdown
GROSS_TOL = 0.05  # realised intraday gross within 5% of the baseline's counts as matched
BAND_MATCH_GROSS = 0.58  # A5 target gross matched to the band rule's exploration exposure

# cell id -> (environment, cost bp, SimConfig overrides, role, evaluation windows)
CELLS = {
    "C0": ("base", 0, {}, "diagnostic (frictionless reference)", {}),
    "C1": ("base", 5, {}, "primary", {}),
    "C2": ("base", 20, {}, "primary", {}),
    "C3": ("base", 5, {"signal_lag": 1}, "robustness (stale signal)", {}),
    "C4": ("noise_persistent", 5, {}, "conditional (persistent forecast errors)", {}),
    "C5": ("zero_info", 5, {}, "negative control (no information)", {}),
    "C6": ("signal_vanishes", 20, {}, "deterioration", {"after_break": (630, 1008)}),
    "C7": ("signal_inverts_6m", 5, {}, "deterioration", {"inversion": (630, 756), "after": (756, 1008)}),
    "C8": ("hl60", 20, {}, "slow signal", {}),
    "C9": (
        "base",
        5,
        {"integer_shares": True, "capital": 10_000.0, "fee_min": 1.0},
        "small account (whole shares, $10k, $1 minimum fee)",
        {},
    ),
}
PRIMARY = ("C1", "C2")
BASELINE = "A5 immediate weekly"
OFFSET_PERIOD = {"A5 immediate weekly": 5, "A21 immediate monthly": 21}


def policy_table() -> dict:
    P = M.Policy
    return {
        "A5 immediate weekly": lambda off=0: (P("A5", M.Immediate(), decide_every=5, offset=off), None),
        "A1 immediate daily": lambda off=0: (P("A1", M.Immediate()), None),
        "A21 immediate monthly": lambda off=0: (P("A21", M.Immediate(), decide_every=21, offset=off), None),
        "B partial 0.2": lambda off=0: (P("B.2", M.Partial(0.2)), None),
        "B partial, cost-scaled": lambda off=0: (P("Bc", M.CostScaledPartial(0.2, 5.0)), None),
        "D band 0.05 to boundary, zero exit": lambda off=0: (
            P("D.05z", M.Band(0.05, "abs", "boundary", zero_exit=True)),
            None,
        ),
        "A5 weekly, exposure-matched to the band": lambda off=0: (
            P("A5m", M.Immediate(), decide_every=5, offset=off),
            targets.CappedLinear(g=BAND_MATCH_GROSS),
        ),
        "F forecast EWMA 10": lambda off=0: (P("Ff10", M.Immediate(), M.ForecastEWMA(10)), None),
        "F forecast EWMA 5 + B partial 0.5": lambda off=0: (
            P("Ff5+B.5", M.Partial(0.5), M.ForecastEWMA(5)),
            None,
        ),
        "F forecast Kalman + B partial 0.5": lambda off=0: (
            P("Fk+B.5", M.Partial(0.5), M.ForecastKalman()),
            None,
        ),
    }


# the exposure-matched benchmark rebalances weekly and also uses the offset rule
OFFSET_PERIOD["A5 weekly, exposure-matched to the band"] = 5

# primary family: (test id, cell, policy X, comparator, sidedness)
CANDIDATES = (
    "A1 immediate daily",
    "A21 immediate monthly",
    "B partial 0.2",
    "B partial, cost-scaled",
    "D band 0.05 to boundary, zero exit",
    "F forecast EWMA 10",
    "F forecast EWMA 5 + B partial 0.5",
    "F forecast Kalman + B partial 0.5",
)
FORECAST_LAYER = {
    "F forecast EWMA 10",
    "F forecast EWMA 5 + B partial 0.5",
    "F forecast Kalman + B partial 0.5",
}


def primary_family():
    fam = []
    for c in PRIMARY:
        for x in CANDIDATES:
            fam.append((f"{c}:{x} vs A5", c, x, BASELINE, "greater"))
        fam.append(
            (
                f"{c}:Kalman+partial vs EWMA5+partial",
                c,
                "F forecast Kalman + B partial 0.5",
                "F forecast EWMA 5 + B partial 0.5",
                "two-sided",
            )
        )
        fam.append(
            (
                f"{c}:band vs exposure-matched A5",
                c,
                "D band 0.05 to boundary, zero exit",
                "A5 weekly, exposure-matched to the band",
                "two-sided",
            )
        )
    return fam


# secondary family: does the position manager change the Phase 3 target ranking?
RANK_CELLS = {"R1": ("base", 5), "R2": ("base", 20)}
RANK_TARGETS = {
    "equal_eligible": lambda: targets.EqualEligible(),
    "capped_linear": lambda: targets.CappedLinear(),
    "top3": lambda: targets.TopK(),
    "fixed_fractional": lambda: targets.FixedFractional(),
}
RANK_POLICIES = ("A5 immediate weekly", "A21 immediate monthly", "F forecast EWMA 5 + B partial 0.5")


# ------------------------------------------------------------------ simulation
def _window_growth(r: sim.RunResult, warmup: int, a: int, b: int) -> np.ndarray:
    lo, hi = max(a - warmup - 1, 0), min(b - warmup - 1, r.ret.shape[1])
    lr = np.log1p(np.maximum(r.ret[:, lo:hi], -0.999999))
    return lr.sum(1) / ((hi - lo) / metrics.YEAR)


def _run_policy(arr, name, make, tf_default, cfg, est, oracle, windows):
    period = OFFSET_PERIOD.get(name)
    ids = np.asarray(arr.paths)
    if period is None:
        pol, tf = make()
        r = sim.run(arr, pol, tf or tf_default(), cfg, est=est, oracle_phi=oracle)
        pp = metrics.per_path(r)
        for w, (a, b) in windows.items():
            pp[f"win_{w}"] = _window_growth(r, cfg.warmup, a, b)
        return pp
    # implementable timing-luck control: path p rebalances on offset p mod period
    out: dict[str, np.ndarray] = {}
    for off in range(period):
        sel = np.nonzero(ids % period == off)[0]
        if sel.size == 0:
            continue
        sub = arr.subset(sel)
        sub_est = sim.Estimates(
            var=est.var[sel],
            phi=est.phi[sel],
            f_sd=est.f_sd[sel],
            phi2=None if est.phi2 is None else est.phi2[sel],
        )
        pol, tf = make(off)
        r = sim.run(sub, pol, tf or tf_default(), cfg, est=sub_est, oracle_phi=oracle)
        pp = metrics.per_path(r)
        for w, (a, b) in windows.items():
            pp[f"win_{w}"] = _window_growth(r, cfg.warmup, a, b)
        for k, v in pp.items():
            if k not in out:
                out[k] = np.full(ids.size, np.nan)
            out[k][sel] = v
    return out


def chunk_task(args):
    kind, cell, start, stop = args
    pols = policy_table()
    if kind == "main":
        env_name, cost, over, _role, windows = CELLS[cell]
        seed, names, tgts = SEED, list(pols), {"capped_linear": RANK_TARGETS["capped_linear"]}
    else:
        env_name, cost = RANK_CELLS[cell]
        over, windows = {}, {}
        seed, names, tgts = SEED_RANKING, list(RANK_POLICIES), RANK_TARGETS
    spec = X.env(env_name)
    arr = arrays.build(spec, seed, range(start, stop), cache=False)
    cfg = sim.SimConfig(k_real_bps=cost, **over)
    est = sim.estimates(arr, cfg)
    oracle = spec.signal.persistence if spec.signal else None
    res = {}
    for tname, tf in tgts.items():
        for name in names:
            key = name if kind == "main" else f"{tname}|{name}"
            res[key] = _run_policy(arr, name, pols[name], tf, cfg, est, oracle, windows)
    return kind, cell, start, res


# ------------------------------------------------------------------ statistics
def _norm_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def diff_stats(x: np.ndarray, y: np.ndarray, side: str) -> dict:
    d = x - y
    n = d.size
    mu = float(d.mean())
    se = float(d.std(ddof=1) / math.sqrt(n))
    z = mu / se if se > 0 else (math.inf if mu > 0 else -math.inf if mu < 0 else 0.0)
    if side == "greater":
        p = _norm_sf(z)
    else:
        p = 2 * _norm_sf(abs(z))
    return {
        "mean": mu,
        "se": se,
        "ci95": [mu - 1.959964 * se, mu + 1.959964 * se],
        "ci90": [mu - 1.644854 * se, mu + 1.644854 * se],
        "p": min(max(p, 0.0), 1.0),
        "side": side,
        "n": n,
        "p_x_worse": float((d < 0).mean()),
    }


def holm(pvals: dict) -> dict:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out, run = {}, 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def summarise(pp: dict) -> dict:
    s = metrics.summarise({k: v for k, v in pp.items() if not k.startswith("win_")})
    for k, v in pp.items():
        if k.startswith("win_"):
            s[k] = float(np.mean(v))
            s[k + "_se"] = float(np.std(v, ddof=1) / math.sqrt(v.size))
    return s


def classify(c: dict) -> str:
    """Classes of the brief's section 15, applied per (policy, cell) against the baseline."""
    d = c["log_growth"]
    p = c["p_holm"] if c["p_holm"] is not None else d["p"]  # secondary cells: unadjusted
    if p < ALPHA and d["mean"] >= MARGIN:
        if abs(c["gross_ratio"] - 1) <= GROSS_TOL and c["max_dd_diff"] <= DD_MARGIN:
            return "A economic"
        return "A? economic but exposure or drawdown differs"
    if c["turnover_ratio"] <= TURNOVER_RATIO_B and d["ci95"][0] >= -MARGIN:
        return "B operational"
    if c["max_dd_diff"] <= -DD_MARGIN:
        return "C risk"
    if d["ci95"][1] < -MARGIN:
        return "E inferior"
    if -MARGIN < d["ci90"][0] and d["ci90"][1] < MARGIN:
        return "E equivalent (no improvement)"
    return "E no robust improvement"


# ------------------------------------------------------------------ main
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument("--out", default="docs/phase4/exp1/results/confirmation.json")
    ap.add_argument("--paths", type=int, default=PATHS, help="smoke tests only; the protocol is 4000")
    ap.add_argument("--paths-ranking", type=int, default=PATHS_RANKING)
    a = ap.parse_args()
    t0 = time.time()
    tasks = []
    for cell in CELLS:
        for s in range(0, a.paths, CHUNK):
            tasks.append(("main", cell, s, min(s + CHUNK, a.paths)))
    for cell in RANK_CELLS:
        for s in range(0, a.paths_ranking, CHUNK):
            tasks.append(("rank", cell, s, min(s + CHUNK, a.paths_ranking)))
    parts: dict = {}
    with ProcessPoolExecutor(a.workers) as ex:
        for i, (kind, cell, start, res) in enumerate(ex.map(chunk_task, tasks)):
            parts.setdefault((kind, cell), []).append((start, res))
            print(f"[{i + 1}/{len(tasks)}] {kind} {cell} {start} {time.time() - t0:.0f}s", flush=True)

    def joined(kind, cell):
        chunks = sorted(parts[(kind, cell)], key=lambda t: t[0])
        keys = chunks[0][1].keys()
        return {k: {m: np.concatenate([c[1][k][m] for c in chunks]) for m in chunks[0][1][k]} for k in keys}

    main_pp = {cell: joined("main", cell) for cell in CELLS}
    rank_pp = {cell: joined("rank", cell) for cell in RANK_CELLS}

    cells_out = {}
    for cell, pps in main_pp.items():
        env_name, cost, over, role, windows = CELLS[cell]
        base = pps[BASELINE]
        cmp = {}
        for name, pp in pps.items():
            if name == BASELINE:
                continue
            cmp[name] = {
                "log_growth": diff_stats(pp["log_growth"], base["log_growth"], "greater"),
                "turnover_ratio": float(pp["turnover"].mean() / base["turnover"].mean()),
                "gross_ratio": float(pp["gross_intraday"].mean() / base["gross_intraday"].mean()),
                "max_dd_diff": float(pp["max_dd"].mean() - base["max_dd"].mean()),
                "cost_saved": float(base["cost_drag"].mean() - pp["cost_drag"].mean()),
                "gross_return_diff": float(pp["gross_return"].mean() - base["gross_return"].mean()),
                "pred_capture_diff": float(pp["pred_capture"].mean() - base["pred_capture"].mean()),
            }
            for w in windows:
                cmp[name][f"win_{w}"] = diff_stats(pp[f"win_{w}"], base[f"win_{w}"], "two-sided")
        cells_out[cell] = {
            "env": env_name,
            "cost_bp": cost,
            "config": over,
            "role": role,
            "windows": {k: list(v) for k, v in windows.items()},
            "summary": {name: summarise(pp) for name, pp in pps.items()},
            "vs_baseline": cmp,
        }

    fam = primary_family()
    tests = {}
    for tid, cell, x, y, side in fam:
        pps = main_pp[cell]
        tests[tid] = diff_stats(pps[x]["log_growth"], pps[y]["log_growth"], side)
        tests[tid].update({"cell": cell, "x": x, "y": y})
    adj = holm({k: v["p"] for k, v in tests.items()})
    for k in tests:
        tests[k]["p_holm"] = adj[k]

    classes = {}
    for cell, co in cells_out.items():
        for name, c in co["vs_baseline"].items():
            tid = f"{cell}:{name} vs A5"
            c["p_holm"] = adj.get(tid)
            c["family"] = "primary" if tid in adj else "secondary (unadjusted)"
            c["class"] = "benchmark (not a candidate)" if name not in CANDIDATES else classify(c)
            c["layer"] = "forecasting" if name in FORECAST_LAYER else "position management"
            classes.setdefault(name, {})[cell] = c["class"]

    def overall(name):
        prim = [classes[name][c] for c in PRIMARY]
        good = [p.startswith(("A economic", "B operational")) for p in prim]
        bad = [p.startswith("E inferior") for p in prim]
        if all(good):
            return "robust across primary cells: " + " / ".join(prim)
        if any(good) and any(bad):
            return "D conditional: " + " / ".join(prim)
        if any(good):
            return "partial: " + " / ".join(prim)
        return "E no robust improvement: " + " / ".join(prim)

    overall_cls = {n: overall(n) for n in CANDIDATES}

    ranking = {}
    for cell, pps in rank_pp.items():
        env_name, cost = RANK_CELLS[cell]
        tab = {k: summarise(v) for k, v in pps.items()}
        lin_vs_ew = {
            p: diff_stats(
                pps[f"capped_linear|{p}"]["log_growth"], pps[f"equal_eligible|{p}"]["log_growth"], "greater"
            )
            for p in RANK_POLICIES
        }
        order = {p: sorted(RANK_TARGETS, key=lambda t: -tab[f"{t}|{p}"]["log_growth"]) for p in RANK_POLICIES}
        ranking[cell] = {
            "env": env_name,
            "cost_bp": cost,
            "summary": tab,
            "capped_linear_vs_equal": lin_vs_ew,
            "order": order,
        }

    out = {
        "protocol": PROTOCOL_VERSION,
        "seed": SEED,
        "seed_ranking": SEED_RANKING,
        "paths": a.paths,
        "paths_ranking": a.paths_ranking,
        "chunk": CHUNK,
        "margin": MARGIN,
        "alpha": ALPHA,
        "classification_thresholds": {
            "turnover_ratio_operational": TURNOVER_RATIO_B,
            "drawdown_margin": DD_MARGIN,
            "gross_tolerance": GROSS_TOL,
        },
        "band_match_gross": BAND_MATCH_GROSS,
        "baseline": BASELINE,
        "offset_rule": {k: f"path id mod {v}" for k, v in OFFSET_PERIOD.items()},
        "environments": {c: dataclasses.asdict(X.env(v[0])) for c, v in CELLS.items()},
        "cells": cells_out,
        "primary_tests": tests,
        "overall_class": overall_cls,
        "ranking": ranking,
        "runtime_s": time.time() - t0,
        "python": platform.python_version(),
        "numpy": np.__version__,
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(dumps_strict(out, indent=1))
    print(f"wrote {a.out} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
