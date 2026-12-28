"""Phase 4 Experiment 3, final correction round v3 (2026-12-28): supplementary studies.

Everything here is post hoc and supplementary. The frozen v1 protocol and results, and the v2
results, are not touched; output goes to results_v3/.

Sections
  bench  CORE70_dip on the 31 cells of the v2 main map (same seeds, 2,000 evaluation paths, 1,000
         calibration paths) against two exposure-matched benchmarks with the same estimand (mean
         annual log growth difference on paired paths):
           EM_monthly    constant mix at the policy's calibrated mean exposure, rebalanced every
                         21 sessions (the v2 map benchmark; reproduced exactly)
           HOLD_matched  one purchase at the open of the first evaluation session, never rebalanced,
                         initial weight chosen so that its mean exposure on the calibration paths
                         equals the policy's
         plus full buy-and-hold for reference. Calibration uncertainty enters both standard errors;
         regions use two-sided Bonferroni intervals over the 31 cells of each map.
  power  Monte Carlo size and power of the ten-year monthly lag-1 autocorrelation test at 5%, one-
         and two-sided, on the 31 cells: an exact Gaussian model of 120 non-overlapping 21-session
         log returns, cross-checked on engine-generated paths for a subset of cells.
Run: uv run --frozen python scripts/p4e3_v3_study.py bench power [--workers 4]
"""

from __future__ import annotations

import argparse
import math
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy.stats import norm

from pts.portfolio.position import env3 as E
from pts.portfolio.position import exp3 as X
from pts.portfolio.position import inventory as I
from pts.portfolio.position import policies3 as Q
from pts.strict_json import dumps_strict

OUT = Path("docs/phase4/exp3/results_v3")
EX = I.ExecConfig()
MARGIN = 0.0025
SEED, SEED_CAL = 33001, 33002  # identical to the v2 main map, so EM_monthly reproduces it
PATHS, PATHS_CAL = 2000, 1000
HLS = (10, 20, 40, 80, 160, 320)
SDS = (0.025, 0.05, 0.10, 0.15, 0.20)
F_VOL = 0.12
POWER_SEED = 34001
POWER_REPS = 100_000
ENGINE_SEED = 34002
ENGINE_PATHS = 4000
MONTH, MONTHS = 21, 120


def _spec_sigma(hl, sx, f_vol=F_VOL):
    xv = 0.0 if hl is None else E.innovation_vol(hl, sx)
    st = E.State
    return E.Env3Spec(f"s_{hl}_{sx}_{f_vol}", f_vol=f_vol, states=(st(mu=0.06, x_hl=hl, x_vol=xv),))


def classify(d, se, m, margin=MARGIN, alpha=0.05):
    """Region from a Bonferroni-simultaneous two-sided interval over m cells (as in v2)."""
    z = norm.ppf(1 - alpha / (2 * m))
    lo, hi = d - z * se, d + z * se
    if lo > margin:
        reg = "gain_above_margin"
    elif lo > 0 and hi < margin:
        reg = "gain_below_margin"
    elif hi < 0:
        reg = "loss"
    elif lo > -margin and hi < margin:
        reg = "within_margin_of_zero"
    else:
        reg = "inconclusive"
    return {"lo": lo, "hi": hi, "z": z, "region": reg}


# ---------------------------------------------------------------- bench
def _match_hold(target, mk_cal, ex, iters=30):
    """Initial weight of a never-rebalanced holding whose mean calibration exposure equals target.
    Exposure is increasing in the initial weight, so bisection converges."""
    lo, hi = 0.0, 1.0
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        e = float(np.mean(I.run(Q.Hold(mid), mk_cal, ex).exp_mean))
        lo, hi = (mid, hi) if e < target else (lo, mid)
    return 0.5 * (lo + hi)


def _bench_cell(args):
    hl, sx = args
    spec = _spec_sigma(hl, sx)
    mk = E.generate(spec, SEED, PATHS, with_truth=False)
    mk_cal = E.generate(spec, SEED_CAL, PATHS_CAL, with_truth=False)
    pol = X.policies()["CORE70_dip"]
    rc = I.run(X.fresh(pol), mk_cal, EX)
    r = I.run(X.fresh(pol), mk, EX)
    w = float(np.mean(rc.exp_mean))
    n_cal = len(rc.exp_mean)

    # EM_monthly, exactly as the v2 map: calibration error of w through the slope of the mix
    se_w = float(np.std(rc.exp_mean, ddof=1) / math.sqrt(n_cal))
    e = I.run(Q.ConstMix(w, every=21), mk, EX)
    dw = 0.05
    lo, hi = max(w - dw, 0.0), min(w + dw, 1.0)
    slope_em = (
        np.mean(I.run(Q.ConstMix(hi, every=21), mk, EX).log_growth)
        - np.mean(I.run(Q.ConstMix(lo, every=21), mk, EX).log_growth)
    ) / (hi - lo)
    d_em, sep_em = X.paired(r.log_growth, e.log_growth)
    se_em = math.sqrt(sep_em**2 + (slope_em * se_w) ** 2)

    # HOLD_matched: w0 matched on the calibration paths. Its error comes from the paired calibration
    # residual (hold exposure minus policy exposure, path by path), carried through the slope of the
    # hold's log growth per unit of mean exposure (delta method).
    w0 = _match_hold(w, mk_cal, EX)
    h_cal = I.run(Q.Hold(w0), mk_cal, EX)
    resid = h_cal.exp_mean - rc.exp_mean
    se_resid = float(np.std(resid, ddof=1) / math.sqrt(n_cal))
    eps = 0.01
    up, dn = min(w0 + eps, 1.0), max(w0 - eps, 0.0)
    exp_up = float(np.mean(I.run(Q.Hold(up), mk_cal, EX).exp_mean))
    exp_dn = float(np.mean(I.run(Q.Hold(dn), mk_cal, EX).exp_mean))
    lg_up = float(np.mean(I.run(Q.Hold(up), mk, EX).log_growth))
    lg_dn = float(np.mean(I.run(Q.Hold(dn), mk, EX).log_growth))
    slope_h = (lg_up - lg_dn) / (exp_up - exp_dn)
    hm = I.run(Q.Hold(w0), mk, EX)
    d_h, sep_h = X.paired(r.log_growth, hm.log_growth)
    se_h = math.sqrt(sep_h**2 + (slope_h * se_resid) ** 2)

    bh = I.run(Q.Hold(1.0), mk, EX)
    d_bh, se_bh = X.paired(r.log_growth, bh.log_growth)
    d_hem, se_hem = X.paired(hm.log_growth, e.log_growth)
    return {
        "hl": hl,
        "sigma_x": sx,
        "f_vol": F_VOL,
        "w": w,
        "w0_hold": w0,
        "exp_mean_policy_eval": float(np.mean(r.exp_mean)),
        "exp_mean_hold_eval": float(np.mean(hm.exp_mean)),
        "exp_mean_hold_cal": float(np.mean(h_cal.exp_mean)),
        "EM_monthly": {"d": d_em, "se_paired": sep_em, "se_w": se_w, "slope": float(slope_em), "se": se_em},
        "HOLD_matched": {
            "d": d_h,
            "se_paired": sep_h,
            "se_resid": se_resid,
            "slope": float(slope_h),
            "se": se_h,
        },
        "BH": {"d": d_bh, "se": se_bh},
        "hold_minus_em": {"d": d_hem, "se": se_hem},
    }


def sec_bench(workers):
    jobs = [(hl, sx) for hl in HLS for sx in SDS] + [(None, 0.0)]
    with Pool(workers) as pool:
        cells = []
        for c in pool.imap_unordered(_bench_cell, jobs):
            cells.append(c)
            print(f"  bench {c['hl']} {c['sigma_x']:.3f}", flush=True)
    m = len(cells)
    for c in cells:
        for k in ("EM_monthly", "HOLD_matched", "BH"):
            c[k]["simultaneous"] = classify(c[k]["d"], c[k]["se"], m)
            c[k]["single"] = classify(c[k]["d"], c[k]["se"], 1)
    cells.sort(key=lambda c: (c["hl"] is None, c["hl"] or 0, c["sigma_x"]))
    meta = {
        "seed": SEED,
        "seed_cal": SEED_CAL,
        "paths": PATHS,
        "paths_cal": PATHS_CAL,
        "margin": MARGIN,
        "cells": m,
        "policy": "CORE70_dip",
        "estimand": "mean annual log growth of CORE70_dip minus the benchmark, paired paths",
        "note": "post hoc, supplementary; the frozen CORE70_dip verdict stands; no tuning",
    }
    return {"meta": meta, "cells": cells}


# ---------------------------------------------------------------- power
def _ac1(y):
    y = y - y.mean(axis=1, keepdims=True)
    return (y[:, :-1] * y[:, 1:]).sum(1) / (y * y).sum(1)


def _gauss_monthly(rng, hl, sx, n, months=MONTHS, f_vol=F_VOL, chunk=10_000):
    """Exact Gaussian model of non-overlapping 21-session log returns: random-walk fundamental
    (annual vol f_vol) plus first differences of a stationary AR(1) deviation sampled every 21
    sessions (phi_21 = 2^(-21/h), stationary SD sx). Drift is removed by demeaning."""
    out = []
    phi = 0.0 if hl is None else 2.0 ** (-MONTH / hl)
    left = n
    while left > 0:
        k = min(chunk, left)
        f = rng.normal(size=(k, months)) * f_vol * math.sqrt(MONTH / 252)
        x = rng.normal(size=(k, months + 1)) * sx
        x[:, 1:] *= math.sqrt(1 - phi**2)
        for i in range(1, months + 1):
            x[:, i] += phi * x[:, i - 1]
        out.append(_ac1(f + np.diff(x, axis=1)))
        left -= k
    return np.concatenate(out)


def _engine_monthly(hl, sx, years=10, seed=ENGINE_SEED, paths=ENGINE_PATHS):
    mk = E.generate(_spec_sigma(hl, sx), seed, paths, with_truth=False)  # 10 evaluation years
    c = np.log(mk.close[:, EX.warmup - 1 :])
    idx = np.arange(0, c.shape[1], MONTH)
    m = np.diff(c[:, idx], axis=1)[:, : years * 12]
    return _ac1(m)


def sec_power(_workers):
    rng = np.random.default_rng(POWER_SEED)
    res = {"meta": {}, "null": {}, "cells": [], "engine_check": []}
    out = {}
    for years in (10, 20):
        months = 12 * years
        null = _gauss_monthly(rng, None, 0.0, POWER_REPS, months)
        lo2, hi2 = np.quantile(null, [0.025, 0.975])
        lo1 = float(np.quantile(null, 0.05))
        # the textbook asymptotic test: rho_hat ~ N(-1/n, 1/n)
        z2, z1 = norm.ppf(0.975), norm.ppf(0.95)
        mu0, s0 = -1.0 / months, 1.0 / math.sqrt(months)
        size_asym2 = float(np.mean((null < mu0 - z2 * s0) | (null > mu0 + z2 * s0)))
        size_asym1 = float(np.mean(null < mu0 - z1 * s0))
        size_naive2 = float(np.mean(np.abs(null) > z2 * s0))  # ignores the -1/n bias
        size_naive1 = float(np.mean(null < -z1 * s0))
        out[years] = (lo2, hi2, lo1)
        res["null"][str(years)] = {
            "months": months,
            "crit_two_sided": [float(lo2), float(hi2)],
            "crit_one_sided_lower": lo1,
            "null_mean": float(null.mean()),
            "null_sd": float(null.std(ddof=1)),
            "size_asymptotic_bias_corrected": {"two_sided": size_asym2, "one_sided": size_asym1},
            "size_asymptotic_naive": {"two_sided": size_naive2, "one_sided": size_naive1},
        }
    for hl in HLS:
        for sx in SDS:
            row = {"hl": hl, "sigma_x": sx, "rho_theory": E.implied_autocorr(hl, sx, F_VOL, MONTH)}
            for years in (10, 20):
                a = _gauss_monthly(rng, hl, sx, POWER_REPS // 2, 12 * years)
                lo2, hi2, lo1 = out[years]
                row[str(years)] = {
                    "rho_mean": float(a.mean()),
                    "power_two_sided": float(np.mean((a < lo2) | (a > hi2))),
                    "power_one_sided": float(np.mean(a < lo1)),
                }
            res["cells"].append(row)
            print(f"  power {hl} {sx:.3f} {row['10']['power_two_sided']:.3f}", flush=True)
    # engine cross-check: the same test on monthly closes from the simulator (daily paths)
    lo2, hi2, lo1 = out[10]
    for hl, sx in ((None, 0.0), (10, 0.025), (20, 0.05), (20, 0.10), (40, 0.10), (160, 0.10)):
        a = _engine_monthly(hl, sx)
        g = next((c for c in res["cells"] if c["hl"] == hl and c["sigma_x"] == sx), None)
        res["engine_check"].append(
            {
                "hl": hl,
                "sigma_x": sx,
                "paths": ENGINE_PATHS,
                "rho_mean": float(a.mean()),
                "reject_two_sided": float(np.mean((a < lo2) | (a > hi2))),
                "reject_one_sided": float(np.mean(a < lo1)),
                "gauss_power_two_sided": None if g is None else g["10"]["power_two_sided"],
                "gauss_power_one_sided": None if g is None else g["10"]["power_one_sided"],
            }
        )
        print(f"  engine {hl} {sx:.3f} {res['engine_check'][-1]['reject_two_sided']:.3f}", flush=True)
    res["meta"] = {
        "seed": POWER_SEED,
        "reps_null": POWER_REPS,
        "reps_cell": POWER_REPS // 2,
        "engine_seed": ENGINE_SEED,
        "engine_paths": ENGINE_PATHS,
        "f_vol": F_VOL,
        "alpha": 0.05,
        "statistic": "lag-1 sample autocorrelation of non-overlapping 21-session log returns, demeaned",
        "critical_values": "simulated from the IID Gaussian null of the same length (exact size 5%)",
        "one_sided": "rejects in the lower tail (mean reversion implies negative autocorrelation)",
        "note": "post hoc, supplementary; synthetic model only; no historical data",
    }
    return res


SECTIONS = {"bench": sec_bench, "power": sec_power}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("sections", nargs="*", default=list(SECTIONS))
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for s in a.sections:
        t0 = time.time()
        res = SECTIONS[s](a.workers)
        (OUT / f"v3_{s}.json").write_text(dumps_strict(res))
        print(f"{s}: {time.time() - t0:.0f}s", flush=True)
