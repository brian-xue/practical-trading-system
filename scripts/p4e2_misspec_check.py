"""Phase 4 Experiment 2: post-hoc check of skill misspecification in the threshold calibration.

NOT part of the frozen protocol exp2-confirmation-v1. The frozen S7 family changes only the
skill the trader assumes inside the detector statistic (mu0); its switch thresholds were still
calibrated on intact paths generated at the TRUE IC, which a real trader cannot do. This check
calibrates every switch threshold on intact paths generated at the ASSUMED IC (mu0), as a trader
who believes that skill would, and then trades paths at the true IC. Fresh seeds; no frozen
result is changed. Results go to docs/phase4/exp2/results/posthoc_misspec.json.

Usage: uv run --frozen python scripts/p4e2_misspec_check.py [--paths N] [--workers W]
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import p4e2_common as C
import p4e2_confirm as K

from pts.portfolio.position import breakdown as B
from pts.portfolio.position import env2 as E

SEED_CAL = 31227011  # calibration at the assumed IC
SEED_EVAL = 31227012  # evaluation paths at the true IC
ICS = (0.05, 0.1)
MULTS = (0.5, 2.0)
KINDS = ("none", "invert", "temporary_invert")
POLICIES = ("continue", "cusum_fallback", "rollmean252_fallback", "active_dd_fallback", "bayes252_gradual")


def calibrate_assumed(ic_assumed: float, paths: int) -> dict:
    arr, _ = E.generate(C.signal_env("none", ic_assumed), SEED_CAL + round(ic_assumed * 1000), paths)
    si = B.SignalInputs.build(arr.close[:, :, 0], arr.forecast[:, :, 0], C.START)
    w_act = C.STRATEGY.active(si)
    thr = {}
    for name, make, (lo, hi), inc in C.switch_detectors():
        thr[name] = B.calibrate_threshold(
            make,
            si.u,
            C.START,
            ic_assumed,
            K.FA_TARGET,
            lo,
            hi,
            extra={"w_act": w_act, "r": si.r, "w0": C.STRATEGY.w0},
            increasing=inc,
        )
    return thr


def _cell(args):
    kind, ic, mult, idx, paths, thr = args
    t0 = time.time()
    mu0 = ic * mult
    arr, truth = E.generate(C.signal_env(kind, ic), SEED_EVAL + 1000 * idx, paths)
    si = B.SignalInputs.build(arr.close[:, :, 0], arr.forecast[:, :, 0], C.START)
    cfg = C.sim_cfg(5.0)
    tab = K._sig_policy_table(thr)
    pps, out = {}, {"kind": kind, "ic": ic, "mu0_mult": mult, "thresholds": thr, "policies": {}}
    for lab in POLICIES:
        w, state = tab[lab].weights(si, C.START, mu0, loading=truth.loading)
        pp = C.per_path(C.execute(arr, w, cfg))
        pps[lab] = pp
        row = {"summary": C.summary(pp)}
        if lab != "continue":
            row["vs_continue"] = K.compare(pp, pps["continue"])
            row["detection"] = B.detection_stats(state, truth.tau, truth.loading, C.START)
        out["policies"][lab] = row
    out["runtime_s"] = time.time() - t0
    print(f"{kind} ic{ic:g} x{mult:g} done {out['runtime_s']:.0f}s", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    cal = {}
    for ic in ICS:
        for mult in MULTS:
            cal[(ic, mult)] = calibrate_assumed(ic * mult, a.paths)
            print("calibrated at assumed IC", ic * mult, cal[(ic, mult)], flush=True)
    jobs = []
    idx = 0
    for ic in ICS:
        for mult in MULTS:
            for kind in KINDS:
                jobs.append((kind, ic, mult, idx, a.paths, cal[(ic, mult)]))
                idx += 1
    with ProcessPoolExecutor(a.workers) as ex:
        res = list(ex.map(_cell, jobs))
    K._write(
        "posthoc_misspec.json",
        {
            "note": "post-hoc, outside the frozen protocol; thresholds calibrated at the assumed IC",
            "seeds": {"calibration": SEED_CAL, "evaluation": SEED_EVAL},
            "paths": a.paths,
            "results": res,
        },
    )


if __name__ == "__main__":
    main()
