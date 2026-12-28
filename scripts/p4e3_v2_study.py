"""Phase 4 Experiment 3, correction round v2 (2026-12-28): supplementary studies.

Everything here is post hoc and supplementary. The frozen v1 protocol (docs/phase4/exp3/PROTOCOL.md)
and its results (docs/phase4/exp3/results/) are not touched; output goes to results_v2/.

Sections
  param   x_vol (innovation vol) versus sigma_X (stationary deviation SD) for the v1 grid, and the
          implied return autocorrelations under both readings (closed form, no simulation)
  bounds  profitability maps for five policies on a grid parameterised by sigma_X (Part 2 and 3),
          slices in fundamental volatility and cost, and a rerun of the v1 x_vol grid near its
          boundary on fresh seeds. Each cell: 2,000 evaluation paths, matched mix calibrated on
          1,000 independent paths, combined standard error (paired paths + calibration of the
          matched weight), Bonferroni-simultaneous intervals within each policy map.
  core70  CORE70_dip against five benchmarks on the 16 confirmation markets (new seeds), an
          additive decomposition, and an impairment study on E3 (rate, severity, timing).
Run: uv run python scripts/p4e3_v2_study.py param bounds core70 [--workers 4]
"""

from __future__ import annotations

import argparse
import json
import math
import time
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from scipy.stats import norm

from pts.portfolio.position import env3 as E
from pts.portfolio.position import exp3 as X
from pts.portfolio.position import inventory as I
from pts.portfolio.position import policies3 as Q
from pts.strict_json import dumps_strict

OUT = Path("docs/phase4/exp3/results_v2")
SEED, SEED_CAL = 33001, 33002  # bounds: evaluation / calibration
SEED_REP, SEED_REP_CAL = 33003, 33004  # bounds: rerun of the v1 x_vol grid
SEED_C, SEED_C_CAL = 33101, 33102  # core70
PATHS, PATHS_CAL = 2000, 1000
MARGIN = 0.0025
EX = I.ExecConfig()
BOUND_POLICIES = ("DIP_peak_dollar", "GRID_geo_fixed", "DEV_linear", "CORE70_dip", "CORE70_grid")
HLS = (10, 20, 40, 80, 160, 320)
SDS = (0.025, 0.05, 0.10, 0.15, 0.20)
st = E.State


# ---------------------------------------------------------------- param
def sec_param(_workers):
    rows = []
    for hl in HLS:
        for xv in (0.10, 0.20, 0.30):
            sx = E.stationary_sd(hl, xv)
            rows.append(
                {
                    "hl": hl,
                    "x_vol": xv,
                    "sigma_x": sx,
                    "ac_monthly": E.implied_autocorr(hl, sx, 0.12, 21),
                    "ac_yearly": E.implied_autocorr(hl, sx, 0.12, 252),
                    "ac_monthly_if_x_vol_were_sigma_x": E.implied_autocorr(hl, xv, 0.12, 21),
                    "ac_yearly_if_x_vol_were_sigma_x": E.implied_autocorr(hl, xv, 0.12, 252),
                }
            )
    grid = []
    for hl in HLS:
        for sx in SDS:
            grid.append(
                {
                    "hl": hl,
                    "sigma_x": sx,
                    "x_vol": E.innovation_vol(hl, sx),
                    "ac_daily": E.implied_autocorr(hl, sx, 0.12, 1),
                    "ac_monthly": E.implied_autocorr(hl, sx, 0.12, 21),
                    "ac_yearly": E.implied_autocorr(hl, sx, 0.12, 252),
                }
            )
    # standard errors of a sample autocorrelation with ten years of data (about 1/sqrt(n))
    se = {"daily": 1 / math.sqrt(2520), "monthly": 1 / math.sqrt(120), "yearly": 1 / math.sqrt(10)}
    return {"v1_grid": rows, "sigma_x_grid": grid, "se_10y": se, "f_vol": 0.12}


# ---------------------------------------------------------------- bounds
def _spec_sigma(hl, sx, f_vol=0.12, name=None):
    xv = 0.0 if hl is None else E.innovation_vol(hl, sx)
    return E.Env3Spec(name or f"s_{hl}_{sx}_{f_vol}", f_vol=f_vol, states=(st(mu=0.06, x_hl=hl, x_vol=xv),))


def _spec_xvol(hl, xv):
    return E.Env3Spec(f"x_{hl}_{xv}", f_vol=0.12, states=(st(mu=0.06, x_hl=hl, x_vol=xv),))


def compare(pol, mk, mk_cal, ex=EX, dw=0.05):
    """Policy against its exposure-matched monthly mix and buy-and-hold on paired paths.

    The matched weight w is the policy's mean exposure on the calibration paths. Its sampling
    error is carried into the standard error through the slope of the mix's log growth in w,
    measured on the evaluation paths (w +/- dw)."""
    rc = I.run(X.fresh(pol), mk_cal, ex)
    w = float(np.mean(rc.exp_mean))
    se_w = float(np.std(rc.exp_mean, ddof=1) / math.sqrt(len(rc.exp_mean)))
    r = I.run(X.fresh(pol), mk, ex)
    e = I.run(Q.ConstMix(w, every=21), mk, ex)
    lo, hi = max(w - dw, 0.0), min(w + dw, 1.0)
    slope = (
        np.mean(I.run(Q.ConstMix(hi, every=21), mk, ex).log_growth)
        - np.mean(I.run(Q.ConstMix(lo, every=21), mk, ex).log_growth)
    ) / (hi - lo)
    bh = I.run(Q.Hold(1.0), mk, ex)
    d, se_p = X.paired(r.log_growth, e.log_growth)
    se = math.sqrt(se_p**2 + (slope * se_w) ** 2)
    d_bh, se_bh = X.paired(r.log_growth, bh.log_growth)
    ew, se_ew = X.ln_ratio_mean_wealth(r.wealth, e.wealth, r.years)
    return {
        "w": w,
        "se_w": se_w,
        "slope": float(slope),
        "d": d,
        "se_paired": se_p,
        "se": se,
        "d_bh": d_bh,
        "se_bh": se_bh,
        "d_lnEW": ew,
        "se_lnEW": se_ew,
        "exp_mean_eval": float(np.mean(r.exp_mean)),
        "turnover": float(np.mean(r.turnover)),
    }


def _bound_cell(args):
    kind, key, spec, seed, seed_cal, cm = args
    ex = replace(EX, cost_mult=cm)
    mk = E.generate(spec, seed, PATHS, with_truth=False)
    mk_cal = E.generate(spec, seed_cal, PATHS_CAL, with_truth=False)
    out = {"kind": kind, **key, "cost_bp": 5.0 * cm}
    for n in BOUND_POLICIES:
        out[n] = compare(X.policies()[n], mk, mk_cal, ex)
    return out


def classify(d, se, m, margin=MARGIN, alpha=0.05):
    """Region from a Bonferroni-simultaneous two-sided interval over m cells."""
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


def sec_bounds(workers):
    jobs = []
    for hl in (*HLS, None):
        for sx in SDS if hl is not None else (0.0,):
            jobs.append(
                ("main", {"hl": hl, "sigma_x": sx, "f_vol": 0.12}, _spec_sigma(hl, sx), SEED, SEED_CAL, 1.0)
            )
    for hl in (40, 160):
        for fv in (0.03, 0.08, 0.18, 0.25, 0.35):
            jobs.append(
                (
                    "f_vol",
                    {"hl": hl, "sigma_x": 0.10, "f_vol": fv},
                    _spec_sigma(hl, 0.10, fv),
                    SEED,
                    SEED_CAL,
                    1.0,
                )
            )
        for cm in (0.0, 2.0, 4.0, 8.0):
            jobs.append(
                (
                    "cost",
                    {"hl": hl, "sigma_x": 0.10, "f_vol": 0.12},
                    _spec_sigma(hl, 0.10),
                    SEED,
                    SEED_CAL,
                    cm,
                )
            )
    for hl in (80, 160, 320):
        for xv in (0.10, 0.20, 0.30):
            key = {"hl": hl, "x_vol": xv, "sigma_x": E.stationary_sd(hl, xv), "f_vol": 0.12}
            jobs.append(("v1_xvol_rerun", key, _spec_xvol(hl, xv), SEED_REP, SEED_REP_CAL, 1.0))
    with Pool(workers) as pool:
        cells = []
        for c in pool.imap_unordered(_bound_cell, jobs):
            cells.append(c)
            print(f"  {c['kind']} {c.get('hl')} {c.get('sigma_x'):.3f} {c['cost_bp']:.0f}bp", flush=True)
    # regions: one family per (policy, map kind); the main map has 31 cells
    for kind in {c["kind"] for c in cells}:
        cs = [c for c in cells if c["kind"] == kind]
        for n in BOUND_POLICIES:
            for c in cs:
                c[n]["simultaneous"] = classify(c[n]["d"], c[n]["se"], len(cs))
                c[n]["single"] = classify(c[n]["d"], c[n]["se"], 1)
    meta = {
        "seed": SEED,
        "seed_cal": SEED_CAL,
        "seed_rerun": SEED_REP,
        "seed_rerun_cal": SEED_REP_CAL,
        "paths": PATHS,
        "paths_cal": PATHS_CAL,
        "margin": MARGIN,
        "policies": BOUND_POLICIES,
        "base_cost_bp_one_way": 5.0,
        "note": "post hoc, supplementary; d = mean annual log growth minus the exposure-matched monthly mix",
    }
    return {"meta": meta, "cells": cells}


# ---------------------------------------------------------------- core70
def _match_hold(pol_exp_mean, mk_cal, ex):
    """Initial weight w0 of a never-rebalanced holding whose mean exposure on the calibration paths
    equals the policy's (bisection; exposure is monotone in w0)."""
    lo, hi = 0.0, 1.0
    for _ in range(18):
        mid = 0.5 * (lo + hi)
        e = float(np.mean(I.run(Q.Hold(mid), mk_cal, ex).exp_mean))
        lo, hi = (mid, hi) if e < pol_exp_mean else (lo, mid)
    return 0.5 * (lo + hi)


def core_compare(spec, seed, seed_cal, paths=PATHS, paths_cal=PATHS_CAL, ex=EX, impair=False):
    pol = X.policies()["CORE70_dip"]
    mk_cal = E.generate(spec, seed_cal, paths_cal, with_truth=False)
    mk = E.generate(spec, seed, paths, with_truth=impair)
    rc = I.run(X.fresh(pol), mk_cal, ex)
    w_em = float(np.mean(rc.exp_mean))
    w0 = _match_hold(w_em, mk_cal, ex)
    runs = {
        "CORE70_dip": I.run(X.fresh(pol), mk, ex),
        "BH": I.run(Q.Hold(1.0), mk, ex),
        "EM_monthly": I.run(Q.ConstMix(w_em, every=21), mk, ex),
        "HOLD_matched": I.run(Q.Hold(w0), mk, ex),
        "HOLD70_cash": I.run(Q.Hold(0.7), mk, ex),
    }
    p = runs["CORE70_dip"]
    out = {"w_em": w_em, "w0_hold": w0, "years": p.years}
    for k, r in runs.items():
        out[k] = {
            "lg": float(np.mean(r.log_growth)),
            "exp_mean": float(np.mean(r.exp_mean)),
            "maxdd": float(np.mean(r.maxdd)),
            "ew_ann": float(math.log(np.mean(r.wealth) / ex.capital) / r.years),
            "median_w": float(np.median(r.wealth)),
        }
        if k != "CORE70_dip":
            d, se = X.paired(p.log_growth, r.log_growth)
            ew, se_ew = X.ln_ratio_mean_wealth(p.wealth, r.wealth, p.years)
            out[k].update(d=d, se=se, d_lnEW=ew, se_lnEW=se_ew, p_under=float(np.mean(p.wealth < r.wealth)))
    lgs = {k: r.log_growth for k, r in runs.items()}

    def pd(a, b):
        return X.paired(lgs[a], lgs[b])

    # additive decomposition of CORE70_dip minus buy-and-hold (log growth, pp a year):
    #   = [CORE70_dip - HOLD_matched]   dip timing beyond its average exposure
    #   + [HOLD_matched - BH]           retaining cash (lower average exposure, passive form)
    # and CORE70_dip minus the 70% core with cash:
    #   = [CORE70_dip - HOLD_matched] + [HOLD_matched - HOLD70_cash]  (extra passive exposure)
    # [HOLD_matched - EM_monthly] measures passive drift against monthly rebalancing at that level.
    out["decomp"] = {
        "timing_vs_hold_matched": pd("CORE70_dip", "HOLD_matched"),
        "cash_retained_hold_matched_minus_bh": pd("HOLD_matched", "BH"),
        "extra_exposure_hold_matched_minus_hold70": pd("HOLD_matched", "HOLD70_cash"),
        "drift_hold_matched_minus_em": pd("HOLD_matched", "EM_monthly"),
    }
    if impair:
        state = mk.truth.state  # (P, T); impaired state is 1 in E3-type specs
        hit = state.max(axis=1) > 0
        t_hit = np.where(hit, np.argmax(state > 0, axis=1), -1)
        out["impair"] = {"p_any": float(hit.mean())}
        T0 = ex.warmup
        buckets = {
            "none": ~hit,
            "warmup": hit & (t_hit < T0),
            "years_1_3": hit & (t_hit >= T0) & (t_hit < T0 + 3 * 252),
            "years_4_6": hit & (t_hit >= T0 + 3 * 252) & (t_hit < T0 + 6 * 252),
            "years_7_10": hit & (t_hit >= T0 + 6 * 252),
        }
        cond = {}
        for b, m in buckets.items():
            if m.sum() < 2:
                cond[b] = {"n": int(m.sum())}
                continue
            cond[b] = {"n": int(m.sum()), "share": float(m.mean())}
            for k in ("BH", "EM_monthly", "HOLD_matched", "HOLD70_cash"):
                cond[b][k] = X.paired(lgs["CORE70_dip"][m], lgs[k][m])
        out["impair"]["by_timing"] = cond
    return out


def _core_env(args):
    name, seed, seed_cal = args
    spec = X.environments()[name]
    has_states = len(spec.states) > 1
    t0 = time.time()
    res = core_compare(spec, seed, seed_cal, impair=name.startswith("E3"))
    res["env"] = name
    res["has_hidden_states"] = has_states
    print(f"  core70 {name} {time.time() - t0:.0f}s", flush=True)
    return res


def _e3_variant(rate_mult=1.0, jump=-0.5):
    base = X.environments()["E3_mr_with_rare_impairment"]
    q = 0.0003 * rate_mult
    s0, s1 = base.states
    return replace(
        base,
        name=f"E3_r{rate_mult}_j{jump}",
        states=(s0, replace(s1, entry_jump=jump)),
        trans=((1 - q, q), (0.0, 1.0)),
    )


def _e3_cell(args):
    rate_mult, jump = args
    spec = _e3_variant(rate_mult, jump)
    res = core_compare(spec, SEED_C + 7, SEED_C_CAL + 7, impair=rate_mult > 0)
    q = 0.0003 * rate_mult
    res.update(
        rate_mult=rate_mult,
        jump_log=jump,
        loss_simple=1 - math.exp(jump),
        p_daily=q,
        p_cum_path=1 - (1 - q) ** spec.n_days,
        p_cum_warmup=1 - (1 - q) ** EX.warmup,
        p_cum_eval_given_none_in_warmup=1 - (1 - q) ** (spec.n_days - EX.warmup),
    )
    print(f"  e3 rate x{rate_mult} jump {jump}", flush=True)
    return res


def sec_core70(workers):
    proto = json.loads(Path("docs/phase4/exp3/protocol.json").read_text())
    envs = proto["environments"]
    with Pool(workers) as pool:
        by_env = list(pool.imap_unordered(_core_env, [(n, SEED_C, SEED_C_CAL) for n in envs]))
        e3 = list(
            pool.imap_unordered(
                _e3_cell, [(r, j) for r in (0.0, 0.5, 1.0, 2.0, 4.0) for j in (-0.1, -0.25, -0.5, -1.0)]
            )
        )
    meta = {
        "seed": SEED_C,
        "seed_cal": SEED_C_CAL,
        "paths": PATHS,
        "paths_cal": PATHS_CAL,
        "note": "post hoc, supplementary; the frozen CORE70_dip verdict stands; no tuning",
        "e3_base": {"p_daily": 0.0003, "entry_jump_log": -0.5, "loss_simple": 1 - math.exp(-0.5)},
    }
    return {"meta": meta, "by_env": sorted(by_env, key=lambda r: r["env"]), "e3_grid": e3}


SECTIONS = {"param": sec_param, "bounds": sec_bounds, "core70": sec_core70}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("sections", nargs="*", default=list(SECTIONS))
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for s in a.sections:
        t0 = time.time()
        res = SECTIONS[s](a.workers)
        (OUT / f"v2_{s}.json").write_text(dumps_strict(res))
        print(f"{s}: {time.time() - t0:.0f}s", flush=True)
