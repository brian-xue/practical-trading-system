"""Kelly decomposition at matched exposure (M3.2 follow-up, synthetic only).

    uv run --frozen python scripts/m32_kelly_decomp.py repro            # reviewer's 200-path check
    uv run --frozen python scripts/m32_kelly_decomp.py stage1 [--paths 300]
    uv run --frozen python scripts/m32_kelly_decomp.py stage2 [--paths 300]
    uv run --frozen python scripts/m32_kelly_confirm.py        # frozen confirmation (separate script)

Writes docs/phase3/m32/kelly_decomp_<stage>.json (summaries, paired differences, diagnostics)
and runs/m32/kelly_<stage>_<cell>_per_path.csv (gitignored). Every policy in a cell sees the
same market paths (common random numbers); shuffled policies draw their assignment from their
own named stream, so they cannot disturb the market or each other.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from m32_sizing_study import BASE_EX, BASE_MK, BASE_SIG  # noqa: E402

from pts.portfolio.harness.dgp import StressCorrSpec, VolSpec, generate  # noqa: E402
from pts.portfolio.harness.gq import (  # noqa: E402
    GBreadth,
    GConst,
    GFull,
    GKelly,
    GKellyExact,
    GQPolicy,
    QConfidence,
    QCovKelly,
    QDiagKelly,
    QEqual,
    QInvVol,
    QKellyExact,
    QKellyRef,
    QLinear,
    QRank,
    QRankPreserving,
    QShuffled,
    QSigVol,
    QSupportEqual,
)
from pts.portfolio.harness.policies import Cash, EqualWeight, Observation  # noqa: E402
from pts.portfolio.harness.runner import (  # noqa: E402
    ExecutionSpec,
    _oracle,
    decide_path,
    evaluate_path,
    execute,
    summarize,
)
from pts.portfolio.harness.sizing import (  # noqa: E402
    EdgeAbove,
    EqualWeightSizer,
    ForecastEstimator,
    KellySizer,
    SizedPolicy,
)

OUT = ROOT / "docs" / "phase3" / "m32"
RUNS = ROOT / "runs" / "m32"
METRICS = (
    "ann_log_growth",
    "max_drawdown",
    "es05_session",
    "ann_vol",
    "turnover_ann",
    "cost_drag_ann",
    "mean_gross",
    "mean_eff_positions",
    "terminal_wealth_multiple",
)


# ---------------------------------------------------------------------------- policies
def kelly_ref(lam: float = 0.5, use_cov: bool = True) -> QKellyRef:
    return QKellyRef(KellySizer(lam, cap=0.25, use_cov=use_cov))


def repro_policies(h: int = 5) -> list:
    raw, el = ForecastEstimator(), EdgeAbove(0.0)
    return [
        SizedPolicy("ew_elig", raw, el, EqualWeightSizer(), rebalance_every=h),
        SizedPolicy("kelly_raw_0.5", raw, el, KellySizer(0.5), rebalance_every=h),
        GQPolicy("matched_ew", QEqual(), GKelly(kelly_ref()), rebalance_every=h),
    ]


def q_rules() -> dict:
    """The relative-allocation rules compared at a common gross (Part 3 A-I)."""
    k = kelly_ref()
    return {
        "eq": QEqual(),
        "rank": QRank(),
        "lin": QLinear(),
        "conf": QConfidence(),
        "iv": QInvVol(),
        "sv": QSigVol(),
        "dk": QDiagKelly(),
        "ck": QCovKelly(),
        "kref": k,
        "ksup": QSupportEqual(k),
        "krp": QRankPreserving(k),
        "kshf": QShuffled(k, "fresh"),
        "kshp": QShuffled(k, "persistent"),
        "kshs": QShuffled(k, "slow"),
    }


def matched_set(g_name: str, g_rule, names: tuple[str, ...] | None = None, h: int = 5) -> list:
    out = []
    for qn, q in q_rules().items():
        if names is not None and qn not in names:
            continue
        out.append(GQPolicy(f"{g_name}:{qn}", q, g_rule, rebalance_every=h))
    return out


def shuffle_seeds(g_name: str, g_rule, modes=("fresh", "persistent"), seeds=(1, 2, 3), h: int = 5) -> list:
    k = kelly_ref()
    return [
        GQPolicy(f"{g_name}:ksh{m[0]}_s{s}", QShuffled(k, m), g_rule, rebalance_every=h)
        for m in modes
        for s in seeds
    ]


def stage1_policies(h: int = 5) -> list:
    """Mechanism isolation at Kelly's endogenous gross, a constant 70% and a breadth schedule."""
    k = kelly_ref()
    P = [Cash(), EqualWeight()]
    P += repro_policies(h)[:2]
    P += matched_set("gk", GKelly(k), h=h)
    P += shuffle_seeds("gk", GKelly(k), h=h)
    P += matched_set("g70", GConst(0.7), ("eq", "rank", "lin", "sv", "dk", "ck", "krp", "kshf", "kshp"), h)
    P += matched_set("gbr", GBreadth(), ("eq", "lin", "dk", "ck", "krp", "kshp"), h)
    P += matched_set("g100", GFull(), ("eq", "lin", "dk", "ck"), h)
    # matched ex-ante risk against raw half Kelly
    P += [
        GQPolicy(f"vk:{qn}", q, GFull(), match=("vol", k, GKelly(k)), rebalance_every=h)
        for qn, q in (("eq", QEqual()), ("lin", QLinear()), ("dk", QDiagKelly()), ("ck", QCovKelly()))
    ]
    P += [
        GQPolicy(f"dk_drv:{qn}", q, GFull(), match=("driver", k, GKelly(k)), rebalance_every=h)
        for qn, q in (("eq", QEqual()), ("lin", QLinear()))
    ]
    # exact constrained Kelly (what the clip-then-scale sizer approximates), at its own gross
    # and at the clipped sizer's gross
    P += [GQPolicy("kexact", QKellyExact(), GKellyExact(), rebalance_every=h)]
    P += [GQPolicy("gk:kexq", QKellyExact(), GKelly(k), rebalance_every=h)]
    # Kelly with no cap (to measure how much the cap shapes Kelly's q and g)
    k_nocap = QKellyRef(KellySizer(0.5, cap=None))
    P += [GQPolicy("nocap:kref", k_nocap, GKelly(k_nocap), cap=None, rebalance_every=h)]
    P += [GQPolicy("nocap_gk:eq", QEqual(), GKelly(k_nocap), cap=None, rebalance_every=h)]
    return P


def stage2_policies(h: int = 5) -> list:
    """Smaller set for the environment sweep."""
    k = kelly_ref()
    P = [Cash(), EqualWeight()]
    P += repro_policies(h)[:2]
    P += matched_set(
        "gk",
        GKelly(k),
        ("eq", "rank", "lin", "iv", "sv", "dk", "ck", "kref", "ksup", "krp", "kshf", "kshp"),
        h,
    )
    P += matched_set("g70", GConst(0.7), ("eq", "lin", "dk", "ck"), h)
    P += [GQPolicy("vk:lin", QLinear(), GFull(), match=("vol", k, GKelly(k)), rebalance_every=h)]
    P += [GQPolicy("vk:eq", QEqual(), GFull(), match=("vol", k, GKelly(k)), rebalance_every=h)]
    return P


# ---------------------------------------------------------------------------- environments
def env_cells(stage: str) -> dict:
    """(MarketSpec, ExecutionSpec) per cell. Stage 1: the M3.2 base market at three cost levels.
    Stage 2: one change at a time from the base."""
    c = {}
    if stage in ("repro",):
        c["base_5bp"] = (BASE_MK, BASE_EX)
        return c
    if stage == "stage1":
        for bps in (0.0, 5.0, 20.0):
            c[f"base_{int(bps)}bp"] = (BASE_MK, replace(BASE_EX, cost_bps=bps))
        return c
    if stage == "stage2":
        sig = BASE_SIG
        c["zero_edge"] = (replace(BASE_MK, signal=replace(sig, coef_before=0.0, coef_after=0.0)), BASE_EX)
        c["weak_edge"] = (replace(BASE_MK, signal=replace(sig, pred_vol=0.0005)), BASE_EX)
        c["strong_edge"] = (replace(BASE_MK, signal=replace(sig, pred_vol=0.002)), BASE_EX)
        c["low_noise"] = (replace(BASE_MK, signal=replace(sig, noise_ratio=0.5)), BASE_EX)
        het = tuple(0.10 + 0.04 * i for i in range(10))  # idiosyncratic vol 10%..46%
        c["het_vol"] = (replace(BASE_MK, idio_vol=het), BASE_EX)
        c["duplicates"] = (replace(BASE_MK, duplicates=((1, 0), (3, 2), (5, 4))), BASE_EX)
        c["rough"] = (
            replace(
                BASE_MK, tails="t", t_dof=4.0, vol=VolSpec(0.06, 0.88, 0.10), stress_corr=StressCorrSpec()
            ),
            BASE_EX,
        )
        c["slow_hl60_20bp"] = (
            replace(BASE_MK, signal=replace(sig, persistence=0.5 ** (1 / 60))),
            replace(BASE_EX, cost_bps=20.0),
        )
        c["persistent_err"] = (replace(BASE_MK, signal=replace(sig, noise_persistence=0.9)), BASE_EX)
        c["decay"] = (
            replace(BASE_MK, signal=replace(sig, coef_after=0.0, change_day=252 + 252, decay_days=126)),
            BASE_EX,
        )
        c["overconf_x2"] = (BASE_MK, BASE_EX)  # handled by policy scale (see stage2 runner)
        return c
    raise ValueError(stage)


# ---------------------------------------------------------------------------- diagnostics
class CachedEst:
    """Per-path memo around an estimator: identical estimators at the same decision are computed
    once and shared by every policy (estimates are deterministic functions of observable data)."""

    def __init__(self, inner, memo: dict):
        self.inner, self.memo = inner, memo

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def __call__(self, obs, oracle, h):
        key = (repr(self.inner), obs.t, h, oracle is None)
        if key not in self.memo:
            self.memo[key] = self.inner(obs, oracle, h)
        return self.memo[key]


_TRUTH: dict = {}


def alignment(world, targets: dict, ex: ExecutionSpec, est_rule) -> dict:
    """Ex-post diagnostics using hidden truth (labeled): per decision, the true expected excess
    return over the holding interval per invested dollar, sum_i q_i mu_i^true, and the rank
    correlation between assigned weights and true mu over the eligible assets."""
    edge, rho = [], []
    for t, w in targets.items():
        if not w:
            continue
        if (id(world), t) not in _TRUTH:
            orc = _oracle(world, t, ex, "parameter_oracle")
            _TRUTH[(id(world), t)] = ((orc.mu_hold - orc.cash_hold).to_numpy(float), list(orc.mu_hold.index))
        true, names = _TRUTH[(id(world), t)]
        v = np.array([w.get(a, 0.0) for a in names])
        g = v.sum()
        if g <= 0:
            continue
        edge.append(float((v / g) @ true))
        ok = est_rule(t)
        if ok is not None and ok.sum() >= 3:
            a, b = v[ok], true[ok]
            if a.std() > 0 and b.std() > 0:
                ra = pd.Series(a).rank().to_numpy()
                rb = pd.Series(b).rank().to_numpy()
                rho.append(float(np.corrcoef(ra, rb)[0, 1]))
    return {
        "true_edge_per_dollar": float(np.mean(edge)) if edge else float("nan"),
        "weight_truth_rank_corr": float(np.mean(rho)) if rho else float("nan"),
    }


def _diag_summary(diag: list) -> dict:
    if not diag:
        return {}
    d = pd.DataFrame(diag)
    held = d[d["g_set"] > 0]
    return {
        "mean_g_target": float(d["g_target"].mean()),
        "mean_g_set": float(d["g_set"].mean()),
        "infeasible_share": float((d["shortfall"] > 1e-9).mean()),
        "mean_shortfall": float(d["shortfall"].mean()),
        "mean_n_eligible": float(d["n_eligible"].mean()),
        "mean_eff_n_target": float(held["eff_n"].mean()) if len(held) else float("nan"),
        "mean_hhi_target": float(held["herfindahl"].mean()) if len(held) else float("nan"),
        "mean_n_nonzero": float(held["n_nonzero"].mean()) if len(held) else float("nan"),
        "mean_vol_ex_ante": float(d["vol_ex_ante"].mean()),
    }


# ---------------------------------------------------------------------------- runner
def run_path(args) -> list[dict]:
    market, ex, seed, path, pol_fn, _stage, cell, diag_on = args
    world = generate(market, seed, path)
    pols = pol_fn()
    if cell == "overconf_x2":
        for p in pols:
            if hasattr(p, "est"):
                p.est = replace(p.est, scale=2.0)
            if hasattr(p, "elig_est"):
                p.elig_est = replace(p.elig_est, scale=2.0)
    memo: dict = {}
    _TRUTH.clear()
    for p in pols:
        for attr in ("est", "elig_est", "size_est"):
            if getattr(p, attr, None) is not None:
                setattr(p, attr, CachedEst(getattr(p, attr), memo))
    est = CachedEst(ForecastEstimator(), memo)
    rule = EdgeAbove(0.0)
    ok_cache: dict = {}

    def elig(t):
        if t not in ok_cache:
            h = ex.rebalance_every
            ok_cache[t] = rule(est(Observation(world.observable, t), None, h), h)
        return ok_cache[t]

    rows = []
    for p in pols:
        tg = decide_path(world, p, ex)
        run = execute(world, tg, ex)
        met = evaluate_path(world, run, tg, ex)
        row = {"policy": p.name, "path": path, **met}
        if isinstance(p, GQPolicy):
            row.update(_diag_summary(p.diag))
        if diag_on and p.name not in ("cash", "equal_weight"):
            row.update(alignment(world, tg, ex, elig))
        rows.append(row)
    return rows


def paired_table(pp: pd.DataFrame, pairs: list[tuple[str, str]], metrics=METRICS) -> dict:
    out = {}
    piv = {m: pp.pivot(index="path", columns="policy", values=m) for m in metrics}
    for a, b in pairs:
        if a not in piv["ann_log_growth"] or b not in piv["ann_log_growth"]:
            continue
        rec = {}
        for m in metrics:
            d = (piv[m][a] - piv[m][b]).replace([np.inf, -np.inf], np.nan).dropna()
            if len(d) < 2:
                continue
            rec[m] = {"mean": float(d.mean()), "se": float(d.std(ddof=1) / math.sqrt(len(d))), "n": len(d)}
        for thr, key in ((-0.20, "p_dd20"), (-0.40, "p_dd40")):
            x = (piv["max_drawdown"][a] <= thr).astype(float) - (piv["max_drawdown"][b] <= thr).astype(float)
            rec[key] = {"mean": float(x.mean()), "se": float(x.std(ddof=1) / math.sqrt(len(x))), "n": len(x)}
        # expected shortfall of annual log growth (worst 10% of paths), paired by bootstrap-free
        # difference of tail means is not paired; report the difference of ES and its rough SE
        ga, gb = piv["ann_log_growth"][a], piv["ann_log_growth"][b]
        qa, qb = ga.quantile(0.10), gb.quantile(0.10)
        rec["es10_growth"] = {"a": float(ga[ga <= qa].mean()), "b": float(gb[gb <= qb].mean())}
        out[f"{a} - {b}"] = rec
    return out


def extra_summary(pp: pd.DataFrame) -> dict:
    keys = [
        "mean_g_target",
        "mean_g_set",
        "infeasible_share",
        "mean_shortfall",
        "mean_n_eligible",
        "mean_eff_n_target",
        "mean_hhi_target",
        "mean_n_nonzero",
        "mean_vol_ex_ante",
        "true_edge_per_dollar",
        "weight_truth_rank_corr",
        "mean_gross_overnight",
        "mean_gross_intraday",
    ]
    out = {}
    for pol, g in pp.groupby("policy"):
        out[pol] = {k: float(g[k].mean()) for k in keys if k in g and g[k].notna().any()}
    return out


def run_cell(stage, cell, market, ex, seed, paths, pol_fn, workers, diag_on=True) -> pd.DataFrame:
    args = [(market, ex, seed, i, pol_fn, stage, cell, diag_on) for i in paths]
    rows = []
    if workers > 1:
        with ProcessPoolExecutor(workers) as pool:
            for r in pool.map(run_path, args, chunksize=4):
                rows += r
    else:
        for a in args:
            rows += run_path(a)
    pp = pd.DataFrame(rows)
    RUNS.mkdir(parents=True, exist_ok=True)
    pp.to_csv(RUNS / f"kelly_{stage}_{cell}_per_path.csv", index=False)
    return pp


def compact(summary: dict) -> dict:
    keep = {
        "ann_log_growth",
        "max_drawdown",
        "es05_session",
        "ann_vol",
        "turnover_ann",
        "cost_drag_ann",
        "mean_gross",
        "mean_eff_positions",
        "terminal_wealth_multiple",
        "excess_vs_exposure_matched",
    }
    out = {}
    for pol, s in summary.items():
        r = {}
        for k, v in s.items():
            if k in keep and isinstance(v, dict):
                r[k] = {x: v[x] for x in ("mean", "se", "median", "p05", "p95") if x in v}
            elif not isinstance(v, dict):
                r[k] = v
        out[pol] = r
    return out


def dd_probs(pp: pd.DataFrame) -> dict:
    out = {}
    for pol, g in pp.groupby("policy"):
        n = len(g)
        rec = {"n": n, "p_ruin": float(g["ruined"].mean())}
        for thr, key in ((-0.20, "p_dd20"), (-0.40, "p_dd40")):
            x = float((g["max_drawdown"] <= thr).mean())
            rec[key] = x
            rec[key + "_se"] = math.sqrt(x * (1 - x) / n)
        lg = g["ann_log_growth"]
        q = lg.quantile(0.10)
        rec["es10_ann_log_growth"] = float(lg[lg <= q].mean())
        out[pol] = rec
    return out


STAGE_PAIRS = {
    "repro": [("kelly_raw_0.5", "matched_ew"), ("kelly_raw_0.5", "ew_elig"), ("matched_ew", "ew_elig")],
}


def default_pairs(names: list[str]) -> list[tuple[str, str]]:
    pairs = [("kelly_raw_0.5", "ew_elig")]
    for prefix in ("gk", "g70", "gbr", "g100", "vk", "dk_drv"):
        base = f"{prefix}:eq"
        for n in names:
            if n.startswith(prefix + ":") and n != base:
                pairs.append((n, base))
    for ref in ("gk:kref",):
        for n in names:
            if n.startswith("gk:") and n != ref:
                pairs.append((ref, n))
    pairs += [("kelly_raw_0.5", "gk:kref"), ("vk:lin", "vk:eq"), ("nocap:kref", "nocap_gk:eq")]
    return pairs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["repro", "stage1", "stage2"])
    ap.add_argument("--paths", type=int, default=None)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--cells", default=None)
    a = ap.parse_args()
    seed = a.seed if a.seed is not None else {"repro": 8741, "stage1": 20261225, "stage2": 20261226}[a.stage]
    n = a.paths if a.paths is not None else {"repro": 200, "stage1": 300, "stage2": 200}[a.stage]
    pol_fn = {"repro": repro_policies, "stage1": stage1_policies, "stage2": stage2_policies}[a.stage]
    cells = env_cells(a.stage)
    if a.cells:
        cells = {k: v for k, v in cells.items() if k in a.cells.split(",")}
    out_path = OUT / f"kelly_decomp_{a.stage}.json"
    res = json.loads(out_path.read_text()) if (out_path.exists() and a.cells) else {"cells": {}}
    paths = list(range(a.first, a.first + n))
    for cell, (mk, ex) in cells.items():
        t0 = time.perf_counter()
        pp = run_cell(a.stage, cell, mk, ex, seed, paths, pol_fn, a.workers, diag_on=a.stage != "repro")
        names = sorted(pp["policy"].unique())
        pairs = STAGE_PAIRS.get(a.stage) or default_pairs(names)
        res["cells"][cell] = {
            "seed": seed,
            "paths": [paths[0], paths[-1]],
            "n_paths": len(paths),
            "market": json.loads(json.dumps(mk.__dict__, default=str)),
            "execution": json.loads(json.dumps(ex.__dict__, default=str)),
            "summary": compact(summarize(pp)),
            "extra": extra_summary(pp),
            "drawdown": dd_probs(pp),
            "paired": paired_table(pp, pairs),
            "runtime_s": time.perf_counter() - t0,
        }
        print(f"{cell}: {len(paths)} paths in {time.perf_counter() - t0:.0f}s", flush=True)
        out_path.write_text(json.dumps(res, indent=1, default=float))
    res["script_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out_path.write_text(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
