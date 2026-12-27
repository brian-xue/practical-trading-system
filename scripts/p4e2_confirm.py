"""Phase 4 Experiment 2: frozen confirmation (exits, re-entry, signal breakdown).

The protocol is docs/phase4/exp2/PROTOCOL.md (version below). Everything that decides the
outcome (seeds, path counts, environments, cells, candidates and their parameters, matched
benchmarks, comparisons, margins, multiple-comparison rule, classification) is fixed in the
constants of this file and in scripts/p4e2_common.py, committed before the run. A change after
the run needs a new protocol version and new seeds.

    uv run --frozen python scripts/p4e2_confirm.py match  --workers 3   # matched constants (own seed)
    uv run --frozen python scripts/p4e2_confirm.py ab     --workers 3   # 2A/2B candidates
    uv run --frozen python scripts/p4e2_confirm.py decomp --workers 3   # exit x re-entry grid
    uv run --frozen python scripts/p4e2_confirm.py signal --workers 3   # 2C
    uv run --frozen python scripts/p4e2_confirm.py tests                # Holm, classes

Results go to docs/phase4/exp2/results/confirm_*.json. ``--paths`` exists only for smoke
tests; their output is not evidence and is not kept.
"""

from __future__ import annotations

import argparse
import math
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p4e2_common as C

from pts.portfolio.position import breakdown as B
from pts.portfolio.position import dynamic as D
from pts.portfolio.position import env2 as E
from pts.strict_json import dumps_strict

# ------------------------------------------------------------------ frozen protocol constants
PROTOCOL_VERSION = "exp2-confirmation-v1"
SEED_CONFIRM = 31227003  # new: exploration used 31227001, 2C threshold calibration 31227002
SEED_MATCH = 31227004  # matched-benchmark calibration (never a confirmation path)
SEED_CAL2 = 31227005  # 2C threshold calibration for the confirmation
PATHS_AB = 2000
PATHS_MATCH = 1000
PATHS_DECOMP = 1000
PATHS_SIG = 1500
PATHS_CAL = 1000
MARGIN = 0.0025  # 0.25 pp a year of log growth (about 2.5% of terminal wealth over 10 years)
ALPHA = 0.05
DD_MARGIN = 0.02  # 2 pp of mean maximum drawdown
FA_TARGET = 0.20  # 2C: probability of at least one false alarm in ten intact years
RESULTS = Path("docs/phase4/exp2/results")

AB_ENVS = tuple(C.ENVS)  # all twelve 2A/2B environments
AB_CANDIDATES = (
    "trendsma200+re_trendsma200",  # simple trend filter (also a benchmark)
    "trailing10%+re_recover+0%",
    "trailing10%+re_recover+5%",  # hysteresis between exit and entry
    "trailing10%+re_cooldown21d",
    "trailing10%+re_volnorm",
    "trailing10%+re_immediate",  # expected failure: re-entry that undoes the exit
    "trailing5%+re_cooldown21d",
    "voltrail3s+re_recover+0%",
    "fixed10%+re_cooldown21d",
    "trailing10%_cut0.5+re_recover+0%",  # partial liquidation
    "progressive5%-20%_f0",
    "ddcap20%_m3",
)
# cell -> (cost bp, account); k5 is primary, k0 is only for the cost attribution
AB_CELLS = {"k5": (5.0, "base"), "k20": (20.0, "base"), "small": (5.0, "small_account"), "k0": (0.0, "base")}
SHUFFLED_CELLS = ("k5", "k20")

SIG_KINDS = C.SIGNAL_KINDS  # none, decay, vanish, invert, temporary, temporary_invert
SIG_ICS = C.IC_LEVELS
SIG_MULTS = (1.0, 0.5, 2.0)  # detector's assumed intact skill relative to the true one
SIG_CANDIDATES = (
    "continue",
    "fallback_benchmark",
    "oracle_fallback",  # not implementable: uses the true loading
    "cusum_fallback",
    "cusum_suspend",
    "rollmean252_fallback",
    "active_dd_fallback",
    "bayes252_gradual",
    "bocpd_gradual",
)
SIG_TESTED = (
    "cusum_fallback",
    "cusum_suspend",
    "rollmean252_fallback",
    "active_dd_fallback",
    "bayes252_gradual",
    "bocpd_gradual",
)


def all_policies() -> dict:
    return {p.label: p for p in C.grid_policies()}


# ------------------------------------------------------------------ statistics
def diff_stats(a: np.ndarray, b: np.ndarray) -> dict:
    d = a - b
    n = d.size
    mu = float(d.mean())
    se = float(d.std(ddof=1) / math.sqrt(n))
    z = mu / se if se > 0 else 0.0
    p = math.erfc(abs(z) / math.sqrt(2))  # two-sided
    return {
        "mean": mu,
        "se": se,
        "ci95": [mu - 1.959964 * se, mu + 1.959964 * se],
        "ci90": [mu - 1.644854 * se, mu + 1.644854 * se],
        "p": p,
        "p_under": float((d < 0).mean()),
    }


def holm(pvals: dict) -> dict:
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out, run = {}, 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def classify(d: dict, p_adj: float, dd_diff: float | None = None) -> str:
    """Better / worse / equivalent / inconclusive at the margin, with the risk side noted."""
    if p_adj < ALPHA and d["mean"] >= MARGIN:
        out = "better"
    elif p_adj < ALPHA and d["mean"] <= -MARGIN:
        out = "worse"
    elif -MARGIN < d["ci90"][0] and d["ci90"][1] < MARGIN:
        out = "equivalent"
    elif d["ci95"][1] < 0 and p_adj < ALPHA:
        out = "worse, below margin"
    elif d["ci95"][0] > 0 and p_adj < ALPHA:
        out = "better, below margin"
    else:
        out = "inconclusive"
    if dd_diff is not None and dd_diff <= -DD_MARGIN:
        out += "; lower drawdown"
    elif dd_diff is not None and dd_diff >= DD_MARGIN:
        out += "; higher drawdown"
    return out


KEYS = ("log_growth", "terminal", "max_dd", "vol", "cost_drag", "turnover", "gross", "es05_daily")


def compare(pp, ref) -> dict:
    return {k: diff_stats(pp[k], ref[k]) for k in KEYS}


# ------------------------------------------------------------------ matched constants
def _match_env(args):
    idx, name, paths = args
    spec = C.ENVS[name]
    arr, _ = E.generate(spec, SEED_MATCH + 1000 * idx, paths)
    o = D.Obs.build(arr.close[:, :, 0])
    pols = all_policies()
    out = {}
    for cell, (k, acct) in AB_CELLS.items():
        if cell == "k0":
            continue
        cfg = C.sim_cfg(k, acct)
        grid = {}
        for c in np.round(np.arange(0.05, 1.0001, 0.05), 2):
            w = np.full(arr.close.shape[:2], c)
            w[:, : C.START] = 0.0
            grid[float(c)] = C.summary(C.per_path(C.execute(arr, w, cfg)))
        cs = np.array(sorted(grid))
        g = np.array([grid[c]["gross"] for c in cs])
        v = np.array([grid[c]["vol"] for c in cs])
        res = {}
        for lab in AB_CANDIDATES:
            s = C.summary(C.per_path(C.execute(arr, pols[lab].weights(o, C.START), cfg)))
            res[lab] = {
                "gross": s["gross"],
                "vol": s["vol"],
                "const_exposure": float(np.interp(s["gross"], g, cs)),
                "const_vol": float(np.interp(s["vol"], v, cs)),
            }
        out[cell] = res
    print(f"match {name} done", flush=True)
    return name, out


# ------------------------------------------------------------------ 2A / 2B confirmation
def _run_const(arr, cfg, cache, level):
    key = round(float(level), 4)
    if key not in cache:
        w = np.full(arr.close.shape[:2], key)
        w[:, : C.START] = 0.0
        cache[key] = C.per_path(C.execute(arr, w, cfg))
    return cache[key]


def _ab_env(args):
    idx, name, paths, match = args
    t0 = time.time()
    spec = C.ENVS[name]
    arr, _ = E.generate(spec, SEED_CONFIRM + 1000 * idx, paths)
    o = D.Obs.build(arr.close[:, :, 0])
    pols = all_policies()
    W = {lab: pols[lab].weights(o, C.START) for lab in AB_CANDIDATES}
    bh_w = D.StopPolicy().weights(o, C.START)
    out = {"env": name, "spec": spec.key(), "paths": paths, "cells": {}}
    for cell, (k, acct) in AB_CELLS.items():
        cfg = C.sim_cfg(k, acct)
        mcell = match["k5" if cell == "k0" else cell]
        cache = {}

        bh = C.per_path(C.execute(arr, bh_w, cfg))
        res = {"buy_hold": {"summary": C.summary(bh)}, "candidates": {}}
        for lab in AB_CANDIDATES:
            pp = C.per_path(C.execute(arr, W[lab], cfg))
            ce, cv = mcell[lab]["const_exposure"], mcell[lab]["const_vol"]
            pe, pv = _run_const(arr, cfg, cache, ce), _run_const(arr, cfg, cache, cv)
            row = {
                "summary": C.summary(pp),
                "const_exposure_level": ce,
                "const_vol_level": cv,
                "matched_exposure": C.summary(pe),
                "matched_vol": C.summary(pv),
                "vs_bh": compare(pp, bh),
                "vs_matched_exposure": compare(pp, pe),
                "vs_matched_vol": compare(pp, pv),
                "matched_exposure_vs_bh": compare(pe, bh),
            }
            if cell in SHUFFLED_CELLS:
                sh = C.per_path(C.execute(arr, D.shuffled(W[lab]), cfg))
                row["shuffled"] = C.summary(sh)
                row["vs_shuffled"] = compare(pp, sh)
                row["shuffled_vs_matched_exposure"] = compare(sh, pe)
            if cell == "k5" and isinstance(pols[lab], D.StopPolicy):
                row["episodes"] = D.episodes_stats(o.C, W[lab], C.START)
            res["candidates"][lab] = row
        out["cells"][cell] = res
    out["runtime_s"] = time.time() - t0
    print(f"ab {name} done {out['runtime_s']:.0f}s", flush=True)
    return out


# ------------------------------------------------------------------ exit x re-entry grid
def _decomp_env(args):
    idx, name, paths = args
    t0 = time.time()
    spec = C.ENVS[name]
    arr, _ = E.generate(spec, SEED_CONFIRM + 500_000 + 1000 * idx, paths)
    o = D.Obs.build(arr.close[:, :, 0])
    cfg = C.sim_cfg(5.0)
    const_rows = {}
    for c in C.CONST_LEVELS:
        w = np.full(arr.close.shape[:2], c)
        w[:, : C.START] = 0.0
        const_rows[c] = C.summary(C.per_path(C.execute(arr, w, cfg)))
    rows = {}
    for p in C.grid_policies():
        s = C.summary(C.per_path(C.execute(arr, p.weights(o, C.START), cfg)))
        s["matched_exposure_lg"] = C.interp_matched(const_rows, "gross", s["gross"])
        rows[p.label] = s
    print(f"decomp {name} done {time.time() - t0:.0f}s", flush=True)
    return {
        "env": name,
        "paths": paths,
        "const": {str(k): v for k, v in const_rows.items()},
        "policies": rows,
    }


# ------------------------------------------------------------------ 2C
def _sig_policy_table(thr: dict) -> dict:
    st = C.STRATEGY
    sw = {name: make for name, make, _, _ in C.switch_detectors()}
    gr = dict(C.gradual_detectors())
    tab = {
        "continue": B.BreakdownPolicy(st, None, B.Response("continue"), "continue"),
        "fallback_benchmark": B.BreakdownPolicy(st, None, B.Response("benchmark"), "fallback_benchmark"),
        "oracle_fallback": B.BreakdownPolicy(st, None, B.Response("oracle_fallback"), "oracle_fallback"),
    }
    for lab in SIG_CANDIDATES:
        if lab in tab:
            continue
        det, resp = lab.rsplit("_", 1)
        if resp == "gradual":
            tab[lab] = B.BreakdownPolicy(st, gr[det], B.Response("gradual"), lab)
        else:
            tab[lab] = B.BreakdownPolicy(st, sw[det](thr[det]), B.Response(resp), lab)
    return tab


def calibrate_sig(ic: float, mu0: float, paths: int = PATHS_CAL) -> dict:
    arr, _ = E.generate(C.signal_env("none", ic), SEED_CAL2 + round(ic * 1000), paths)
    si = B.SignalInputs.build(arr.close[:, :, 0], arr.forecast[:, :, 0], C.START)
    w_act = C.STRATEGY.active(si)
    thr = {}
    for name, make, (lo, hi), inc in C.switch_detectors():
        thr[name] = B.calibrate_threshold(
            make,
            si.u,
            C.START,
            mu0,
            FA_TARGET,
            lo,
            hi,
            extra={"w_act": w_act, "r": si.r, "w0": C.STRATEGY.w0},
            increasing=inc,
        )
    return thr


def _sig_env(args):
    kind, ic, idx, paths, mult, thr = args
    t0 = time.time()
    mu0 = ic * mult
    arr, truth = E.generate(C.signal_env(kind, ic), SEED_CONFIRM + 100_000 + 1000 * idx, paths)
    si = B.SignalInputs.build(arr.close[:, :, 0], arr.forecast[:, :, 0], C.START)
    cfg = C.sim_cfg(5.0)
    tab = _sig_policy_table(thr)
    pps, out = (
        {},
        {
            "env": f"{kind}_ic{ic:g}",
            "kind": kind,
            "ic": ic,
            "mu0_mult": mult,
            "thresholds": thr,
            "policies": {},
        },
    )
    for lab in SIG_CANDIDATES:
        w, state = tab[lab].weights(si, C.START, mu0, loading=truth.loading)
        pp = C.per_path(C.execute(arr, w, cfg))
        pps[lab] = pp
        row = {"summary": C.summary(pp)}
        if lab != "continue":
            row["vs_continue"] = compare(pp, pps["continue"])
        if lab not in ("continue", "fallback_benchmark"):
            row["vs_benchmark"] = compare(pp, pps["fallback_benchmark"])
            row["detection"] = B.detection_stats(state, truth.tau, truth.loading, C.START)
        out["policies"][lab] = row
    out["runtime_s"] = time.time() - t0
    print(f"signal {out['env']} x{mult} done {out['runtime_s']:.0f}s", flush=True)
    return out


# ------------------------------------------------------------------ tests and classes
def run_tests() -> dict:
    ab = _load("confirm_ab.json")
    sig = _load("confirm_signal.json")
    doc = {"protocol": PROTOCOL_VERSION, "margin": MARGIN, "alpha": ALPHA, "families": {}}

    def fam(name, items):
        """items: key -> (diff dict, dd diff or None)."""
        adj = holm({k: v[0]["p"] for k, v in items.items()})
        doc["families"][name] = {
            k: {
                "mean": v[0]["mean"],
                "se": v[0]["se"],
                "ci95": v[0]["ci95"],
                "p": v[0]["p"],
                "p_holm": adj[k],
                "dd_diff": v[1],
                "class": classify(v[0], adj[k], v[1]),
            }
            for k, v in items.items()
        }

    rows = {r["env"]: r["cells"] for r in ab["results"]}
    for contrast, cell, famname in (
        ("vs_matched_exposure", "k5", "P1 primary: candidate vs exposure-matched constant, 5 bp"),
        ("vs_bh", "k5", "S1: candidate vs buy-and-hold, 5 bp"),
        ("vs_matched_vol", "k5", "S2: candidate vs volatility-matched constant, 5 bp"),
        ("vs_matched_exposure", "k20", "S3: candidate vs exposure-matched constant, 20 bp"),
        ("vs_matched_exposure", "small", "S4: candidate vs exposure-matched constant, small account"),
        ("vs_shuffled", "k5", "S5: candidate vs its own weights on other paths, 5 bp"),
    ):
        fam(
            famname,
            {
                f"{lab} | {env}": (
                    rows[env][cell]["candidates"][lab][contrast]["log_growth"],
                    rows[env][cell]["candidates"][lab][contrast]["max_dd"]["mean"],
                )
                for env in AB_ENVS
                for lab in AB_CANDIDATES
            },
        )
    srows = [r for r in sig["results"] if r["mu0_mult"] == 1.0]
    fam(
        "P2 primary: breakdown response vs continuing, design skill",
        {
            f"{lab} | {r['env']}": (
                r["policies"][lab]["vs_continue"]["log_growth"],
                r["policies"][lab]["vs_continue"]["max_dd"]["mean"],
            )
            for r in srows
            for lab in SIG_TESTED
        },
    )
    fam(
        "S6: breakdown response vs the benchmark fallback, design skill",
        {
            f"{lab} | {r['env']}": (
                r["policies"][lab]["vs_benchmark"]["log_growth"],
                r["policies"][lab]["vs_benchmark"]["max_dd"]["mean"],
            )
            for r in srows
            for lab in SIG_TESTED
        },
    )
    for mult in (0.5, 2.0):
        mrows = [r for r in sig["results"] if r["mu0_mult"] == mult]
        fam(
            f"S7: breakdown response vs continuing, assumed skill x{mult:g}",
            {
                f"{lab} | {r['env']}": (
                    r["policies"][lab]["vs_continue"]["log_growth"],
                    r["policies"][lab]["vs_continue"]["max_dd"]["mean"],
                )
                for r in mrows
                for lab in SIG_TESTED
            },
        )
    return doc


def _load(name):
    import json

    return json.loads((RESULTS / name).read_text())


def _write(name, doc):
    RESULTS.mkdir(parents=True, exist_ok=True)
    doc.setdefault("protocol", PROTOCOL_VERSION)
    doc.setdefault("python", platform.python_version())
    (RESULTS / name).write_text(dumps_strict(doc, indent=1))
    print("WROTE", RESULTS / name, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["match", "ab", "decomp", "signal", "tests"])
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--paths", type=int, default=None, help="smoke tests only")
    ap.add_argument("--smoke", action="store_true", help="write to /tmp, never to results/")
    a = ap.parse_args()
    global RESULTS
    if a.smoke:
        RESULTS = Path("/tmp/p4e2_smoke")
    t0 = time.time()
    if a.what == "match":
        n = a.paths or PATHS_MATCH
        with ProcessPoolExecutor(a.workers) as ex:
            res = dict(ex.map(_match_env, [(i, e, n) for i, e in enumerate(AB_ENVS)]))
        _write("confirm_match.json", {"seed": SEED_MATCH, "paths": n, "match": res})
    elif a.what == "ab":
        n = a.paths or PATHS_AB
        match = _load("confirm_match.json")["match"]
        jobs = [(i, e, n, match[e]) for i, e in enumerate(AB_ENVS)]
        with ProcessPoolExecutor(a.workers) as ex:
            res = list(ex.map(_ab_env, jobs))
        _write(
            "confirm_ab.json",
            {
                "seed": SEED_CONFIRM,
                "paths": n,
                "candidates": AB_CANDIDATES,
                "cells": AB_CELLS,
                "results": res,
                "runtime_s": time.time() - t0,
            },
        )
    elif a.what == "decomp":
        n = a.paths or PATHS_DECOMP
        with ProcessPoolExecutor(a.workers) as ex:
            res = list(ex.map(_decomp_env, [(i, e, n) for i, e in enumerate(AB_ENVS)]))
        _write("confirm_decomp.json", {"seed": SEED_CONFIRM + 500_000, "paths": n, "results": res})
    elif a.what == "signal":
        n = a.paths or PATHS_SIG
        cal = {}
        for ic in SIG_ICS:
            for mult in SIG_MULTS:
                cal[(ic, mult)] = calibrate_sig(ic, ic * mult, n if a.smoke else PATHS_CAL)
                print(
                    "calibrated", ic, mult, {k: round(v, 4) for k, v in cal[(ic, mult)].items()}, flush=True
                )
        jobs, i = [], 0
        for kind in SIG_KINDS:
            for ic in SIG_ICS:
                for mult in SIG_MULTS:
                    jobs.append((kind, ic, i, n, mult, cal[(ic, mult)]))
                i += 1
        with ProcessPoolExecutor(a.workers) as ex:
            res = list(ex.map(_sig_env, jobs))
        _write(
            "confirm_signal.json",
            {
                "seed": SEED_CONFIRM + 100_000,
                "paths": n,
                "cal_seed": SEED_CAL2,
                "cal_paths": PATHS_CAL,
                "fa_target": FA_TARGET,
                "candidates": SIG_CANDIDATES,
                "results": res,
                "runtime_s": time.time() - t0,
            },
        )
    else:
        _write("confirm_tests.json", run_tests())
    print("CONFIRM_DONE", a.what, f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
