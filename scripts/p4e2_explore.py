"""Phase 4 Experiment 2, exploration (2A exits, 2B re-entry, Q5 persistence sweep, 2C breakdown).

Exploration seeds only; nothing here is a confirmation result. The frozen candidates and the
confirmation design are chosen from these outputs and written down in
docs/phase4/exp2/PROTOCOL.md before scripts/p4e2_confirm.py runs. Results go to
docs/phase4/exp2/results/explore_{grid,sweep,signal}.json:

    uv run --frozen python scripts/p4e2_explore.py grid   --paths 400 --workers 3 --out <file>
    uv run --frozen python scripts/p4e2_explore.py sweep  --paths 300 --workers 3 --out <file>
    uv run --frozen python scripts/p4e2_explore.py signal --paths 300 --workers 3 --out <file>
"""

from __future__ import annotations

import argparse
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

SEED_EXPLORE = 31227001
SEED_CAL = 31227002


def _const_rows(arr, cfg):
    rows, pps = {}, {}
    for c in C.CONST_LEVELS:
        w = np.full(arr.close.shape[:2], c)
        w[:, : C.START] = 0.0
        pp = C.per_path(C.execute(arr, w, cfg))
        rows[c], pps[c] = C.summary(pp), pp
    return rows, pps


def grid_env(args):
    name, spec, idx, paths, policies, k_bps = args
    t0 = time.time()
    arr, _truth = E.generate(spec, SEED_EXPLORE + 1000 * idx, paths)
    o = D.Obs.build(arr.close[:, :, 0])
    cfg = C.sim_cfg(k_bps)
    const_rows, _ = _const_rows(arr, cfg)
    out = {
        "env": name,
        "spec": spec.key(),
        "paths": paths,
        "k_bps": k_bps,
        "const": {str(k): v for k, v in const_rows.items()},
        "policies": {},
    }
    bh = None
    for p in policies:
        w = p.weights(o, C.START)
        pp = C.per_path(C.execute(arr, w, cfg))
        if bh is None:
            bh = pp
        row = {"summary": C.summary(pp), "vs_bh": C.paired(pp, bh)}
        s = row["summary"]
        row["matched_exposure_lg"] = C.interp_matched(const_rows, "gross", s["gross"])
        row["matched_vol_lg"] = C.interp_matched(const_rows, "vol", s["vol"])
        if p.label != "buy_hold":
            sh = C.per_path(C.execute(arr, D.shuffled(w), cfg))
            row["shuffled"] = C.summary(sh)
            row["vs_shuffled"] = C.paired(pp, sh)
        if isinstance(p, D.StopPolicy) and p.exit.kind != "none":
            row["episodes"] = D.episodes_stats(o.C, w, C.START)
        out["policies"][p.label] = row
    out["runtime_s"] = time.time() - t0
    print(f"{name} done {out['runtime_s']:.0f}s", flush=True)
    return out


SWEEP_POLICIES = [
    D.StopPolicy(),
    D.StopPolicy(D.Exit("trailing", L=0.10), D.Reentry("recover", h=0.0)),
    D.StopPolicy(D.Exit("voltrail", k=3.0), D.Reentry("recover", h=0.0)),
    D.StopPolicy(D.Exit("fixed", L=0.10), D.Reentry("cooldown", n=21)),
    D.StopPolicy(D.Exit("trend", n=200), D.Reentry("trend", n=200)),
    D.StopPolicy(D.Exit("trend", n=50), D.Reentry("trend", n=50)),
]


def sweep_env(args):
    name, spec, idx, paths = args
    t0 = time.time()
    arr, _truth = E.generate(spec, SEED_EXPLORE + 50_000 + 1000 * idx, paths)
    o = D.Obs.build(arr.close[:, :, 0])
    C_ = arr.close[:, C.START :, 0]
    m = np.log(C_[:, ::21])
    mr = np.diff(m, axis=1)
    rho_m = float(np.mean([np.corrcoef(x[:-1], x[1:])[0, 1] for x in mr]))
    sr_m = float(np.mean((mr.mean(1) - 0.02 / 12) / mr.std(1)))
    out = {"env": name, "spec": spec.key(), "monthly_autocorr": rho_m, "monthly_sharpe": sr_m, "costs": {}}
    for k in (0.0, 5.0, 20.0):
        cfg = C.sim_cfg(k)
        const_rows, _ = _const_rows(arr, cfg)
        res = {}
        bh = None
        for p in SWEEP_POLICIES:
            pp = C.per_path(C.execute(arr, p.weights(o, C.START), cfg))
            bh = pp if bh is None else bh
            s = C.summary(pp)
            res[p.label] = {
                "summary": s,
                "vs_bh": C.paired(pp, bh),
                "vs_matched_exposure": s["log_growth"] - C.interp_matched(const_rows, "gross", s["gross"]),
                "vs_matched_vol": s["log_growth"] - C.interp_matched(const_rows, "vol", s["vol"]),
            }
        out["costs"][str(k)] = res
    out["runtime_s"] = time.time() - t0
    print(f"{name} done {out['runtime_s']:.0f}s", flush=True)
    return out


# ------------------------------------------------------------------ 2C
def calibrate(ic: float, mu0: float, paths: int) -> dict:
    """Thresholds for each switch detector and false-alarm target, from intact paths drawn with
    the calibration seed (never the exploration or confirmation paths)."""
    arr, _ = E.generate(C.signal_env("none", ic), SEED_CAL + round(ic * 1000), paths)
    si = B.SignalInputs.build(arr.close[:, :, 0], arr.forecast[:, :, 0], C.START)
    w_act = C.STRATEGY.active(si)
    thr = {}
    for name, make, (lo, hi), inc in C.switch_detectors():
        for fa in C.FA_TARGETS:
            h = B.calibrate_threshold(
                make,
                si.u,
                C.START,
                mu0,
                fa,
                lo,
                hi,
                extra={"w_act": w_act, "r": si.r, "w0": C.STRATEGY.w0},
                increasing=inc,
            )
            thr[f"{name}_fa{int(fa * 100)}"] = h
    return thr


def signal_policies(thr: dict) -> list:
    st = C.STRATEGY
    pols = [
        B.BreakdownPolicy(st, None, B.Response("continue"), "continue"),
        B.BreakdownPolicy(st, None, B.Response("benchmark"), "fallback_benchmark"),
        B.BreakdownPolicy(st, None, B.Response("oracle_fallback"), "oracle_fallback"),
    ]
    for name, make, _, _ in C.switch_detectors():
        for fa in C.FA_TARGETS:
            key = f"{name}_fa{int(fa * 100)}"
            for resp in ("fallback", "suspend"):
                if resp == "suspend" and name != "cusum":
                    continue
                pols.append(B.BreakdownPolicy(st, make(thr[key]), B.Response(resp), f"{key}_{resp}"))
    for name, det in C.gradual_detectors():
        pols.append(B.BreakdownPolicy(st, det, B.Response("gradual"), f"{name}_gradual"))
    return pols


def signal_env_run(args):
    kind, ic, idx, paths, mu0_mult, thr = args
    t0 = time.time()
    mu0 = ic * mu0_mult
    arr, truth = E.generate(C.signal_env(kind, ic), SEED_EXPLORE + 100_000 + 1000 * idx, paths)
    si = B.SignalInputs.build(arr.close[:, :, 0], arr.forecast[:, :, 0], C.START)
    cfg = C.sim_cfg(5.0)
    out = {
        "env": f"{kind}_ic{ic:g}",
        "kind": kind,
        "ic": ic,
        "mu0_mult": mu0_mult,
        "thresholds": thr,
        "policies": {},
    }
    base = {}
    for p in signal_policies(thr):
        w, state = p.weights(si, C.START, mu0, loading=truth.loading)
        pp = C.per_path(C.execute(arr, w, cfg))
        base.setdefault("continue", pp)
        row = {"summary": C.summary(pp), "vs_continue": C.paired(pp, base["continue"])}
        if "fallback_benchmark" in base:
            row["vs_benchmark"] = C.paired(pp, base["fallback_benchmark"])
        if p.label == "fallback_benchmark":
            base["fallback_benchmark"] = pp
        if p.response.kind not in ("continue", "benchmark"):
            row["detection"] = B.detection_stats(state, truth.tau, truth.loading, C.START)
        out["policies"][p.label] = row
    out["runtime_s"] = time.time() - t0
    print(f"{out['env']} x{mu0_mult} done {out['runtime_s']:.0f}s", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["grid", "sweep", "signal"])
    ap.add_argument("--paths", type=int, default=400)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t0 = time.time()
    if a.what == "grid":
        pols = C.grid_policies()
        jobs = [(n, s, i, a.paths, pols, 5.0) for i, (n, s) in enumerate(C.ENVS.items())]
        fn = grid_env
    elif a.what == "sweep":
        specs = [C.trend_env(*x) for x in C.TREND_SWEEP] + [C.regime_env(*x) for x in C.REGIME_SWEEP]
        jobs = [(s.name, s, i, a.paths) for i, s in enumerate(specs)]
        fn = sweep_env
    else:
        cal = {}
        for ic in C.IC_LEVELS:
            for mult in (1.0, 0.5, 2.0):
                cal[(ic, mult)] = calibrate(ic, ic * mult, a.paths)
                print(
                    "calibrated", ic, mult, {k: round(v, 3) for k, v in cal[(ic, mult)].items()}, flush=True
                )
        jobs = []
        i = 0
        for kind in C.SIGNAL_KINDS:
            for ic in C.IC_LEVELS:
                for mult in (1.0, 0.5, 2.0):
                    jobs.append((kind, ic, i, a.paths, mult, cal[(ic, mult)]))
                i += 1
        fn = signal_env_run
    with ProcessPoolExecutor(a.workers) as ex:
        res = list(ex.map(fn, jobs))
    doc = {
        "what": a.what,
        "paths": a.paths,
        "seed": SEED_EXPLORE,
        "runtime_s": time.time() - t0,
        "results": res,
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(dumps_strict(doc, indent=1))
    print("EXPLORE_DONE", a.what, f"{time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
