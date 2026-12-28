"""Phase 4 Experiment 3: controlled mechanism experiments (Part 6), risk and invalidation (Part 7),
decision boundaries (Part 10) and the multi-asset study (Part 11). Exploration seeds only.

Run: uv run python scripts/p4e3_mech.py [section ...] --workers 4
Sections: order, volpred, freq, capital, impair, estim, invalid, bounds, multi, traj, exec
"""

from __future__ import annotations

import argparse
import math
import time
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from pts.portfolio.position import env3 as E
from pts.portfolio.position import exp3 as X
from pts.portfolio.position import inventory as I
from pts.portfolio.position import policies3 as Q
from pts.strict_json import dumps_strict

OUT = Path("docs/phase4/exp3/results")
SEED, SEED_CAL = 32001, 32002
EX = I.ExecConfig()
EXG = replace(EX, cost_mult=0.0)
st = E.State


def lg(r):
    return float(np.mean(r.log_growth))


def em_weight(pol, spec, paths=200):
    mk = E.generate(spec, SEED_CAL, paths)
    return float(np.mean(I.run(X.fresh(pol), mk, EX).exp_mean))


def vs_em(pol, spec, mk, w=None, ex=EX, paths_cal=200):
    w = em_weight(pol, spec, paths_cal) if w is None else w
    r = I.run(X.fresh(pol), mk, ex)
    e = I.run(Q.ConstMix(w, every=21), mk, ex)
    d, se = X.paired(r.log_growth, e.log_growth)
    return {"w": w, "d_lg": d, "se": se, "turnover": float(np.mean(r.turnover)), "pol": r.summary(ex.capital)}


# ---------------------------------------------------------------- 6.1 same terminal price
def market_from_returns(lr):
    """Single-asset market from log returns (P, T): no overnight gap, tiny intraday range."""
    P = lr.shape[0]
    c = 100 * np.exp(np.concatenate([np.zeros((P, 1)), np.cumsum(lr, axis=1)], axis=1))
    o = np.concatenate([c[:, :1], c[:, :-1]], axis=1)
    return E.Market(
        open=o,
        close=c,
        sig_id=np.full(c.shape, 0.002),
        tradable=np.ones(c.shape, bool),
        spread_mult=np.ones(c.shape),
        delist_t=np.full(P, -1),
        rf_d=0.02 / 252,
        seed=SEED,
        spec_name="order",
    )


def _excursion_sets(r, L):
    """Indices of the most negative returns summing to about -L, and of the most positive summing
    to about +L (disjoint), so a reordering can place a bounded crash or rally."""
    o = np.argsort(r)
    neg = o[: int(np.searchsorted(-np.cumsum(r[o]), L)) + 1]
    po = o[::-1]
    pos = po[: int(np.searchsorted(np.cumsum(r[po]), L)) + 1]
    return neg, pos


def _reorder(base, kind, rng):
    P, T = base.shape
    L = math.log(1 / 0.6)  # a 40% fall in log units
    out = np.empty_like(base)
    for i in range(P):
        r = base[i]
        neg, pos = _excursion_sets(r, L)
        used = np.zeros(T, bool)
        used[neg] = used[pos] = True
        rest = r[~used]
        rn, rp = rng.permutation(r[neg]), rng.permutation(r[pos])
        if kind == "early_crash_then_rebound":
            seq = [rest[:252], rn, rp, rest[252:]]
        elif kind == "early_crash_slow_recovery":  # the gains spread over the next two years
            k = len(rp)
            mid = rest[252 : 252 + 504].copy()
            slots = np.linspace(0, len(mid), k + 1, dtype=int)[:-1]
            seq = [rest[:252], rn, np.insert(mid, slots, rp), rest[252 + 504 :]]
        elif kind == "rally_then_late_crash":
            seq = [rest[:1260], rp, rest[1260:2200], rn, rest[2200:]]
        elif kind == "alternating":  # largest loss, largest gain, next loss, next gain, ...
            srt = np.sort(r)
            n = T // 2
            a = np.empty(T)
            a[0::2], a[1::2] = srt[:n], srt[n:][::-1]
            seq = [a]
        elif kind == "clustered_runs":  # runs of 10 same-sign returns, alternating sign
            ng, ps = rng.permutation(r[r < 0]), rng.permutation(r[r >= 0])
            parts, a, b = [], 0, 0
            while a < len(ng) or b < len(ps):
                parts.append(ng[a : a + 10])
                parts.append(ps[b : b + 10])
                a, b = a + 10, b + 10
            seq = parts
        else:
            raise ValueError(kind)
        out[i] = np.concatenate(seq)
        assert abs(out[i].sum() - r.sum()) < 1e-9
    return out


def sec_order():
    """6.1: the same multiset of daily returns in different orders, so every path starts and ends
    at the same price; crashes and rallies are bounded to a 40% excursion. Plus three
    deterministic shapes with the same end price but other returns (labelled as such)."""
    rng = np.random.default_rng(SEED)
    T, P, W = 2520, 100, 252
    s = 0.25 / math.sqrt(252)
    base = rng.standard_normal((P, T)) * s
    base -= base.mean(1, keepdims=True)  # same terminal price as the start (zero sum)
    warm = rng.standard_normal((P, W)) * s
    orders = {"original_random": base}
    for k in (
        "early_crash_then_rebound",
        "early_crash_slow_recovery",
        "rally_then_late_crash",
        "alternating",
        "clustered_runs",
    ):
        orders[k] = _reorder(base, k, rng)
    a = math.log(1.4) / 1260  # deterministic hump: steady 40% rise, then steady fall to the start
    orders["other_returns_hump_no_noise"] = np.tile(np.r_[np.full(1260, a), np.full(1260, -a)], (P, 1))
    orders["other_returns_sideways_low_vol"] = base * 0.2
    orders["other_returns_steady_up_60pct"] = np.full((P, T), math.log(1.6) / T)
    orders["other_returns_steady_down_40pct"] = np.full((P, T), math.log(0.6) / T)
    pols = {
        "BH": Q.Hold(1.0),
        "CM60_monthly": Q.ConstMix(0.6),
        "DIP_peak_dollar": Q.DipBuy(),
        "GRID_geo_fixed": Q.Grid(s=0.05, N=5),
        "CORE70_grid": Q.Grid(s=0.05, N=5, grid_w=0.3, base_w=0.7),
        "DEV_linear": Q.DevTarget(),
    }
    out = {}
    for k, lr in orders.items():
        mk = market_from_returns(np.concatenate([warm, lr], axis=1))
        row = {}
        for n, p in pols.items():
            r = I.run(X.fresh(p), mk, EX)
            row[n] = {
                "mean_W": float(np.mean(r.wealth)) / EX.capital,
                "median_W": float(np.median(r.wealth)) / EX.capital,
                "realized": float(np.mean(r.realized)) / EX.capital,
                "unrealized": float(np.mean(r.unrealized)) / EX.capital,
                "exp_mean": float(np.mean(r.exp_mean)),
                "maxdd": float(np.mean(r.maxdd)),
            }
        out[k] = row
    # shuffles of the same multiset: spread of outcomes due only to ordering
    shuf = {n: [] for n in pols}
    for _ in range(10):
        lr = np.take_along_axis(base, np.argsort(rng.random(base.shape), axis=1), axis=1)
        mk = market_from_returns(np.concatenate([warm, lr], axis=1))
        for n, p in pols.items():
            shuf[n].append(I.run(X.fresh(p), mk, EX).wealth / EX.capital)
    out["shuffle_spread"] = {
        n: {"sd_within_multiset": float(np.mean(np.std(np.array(v), axis=0))), "mean": float(np.mean(v))}
        for n, v in shuf.items()
    }
    return out


# ---------------------------------------------------------------- 6.2 volatility vs predictability
def _volpred_cell(args):
    sig, mu, pred = args
    kw = {}
    if pred == "none":
        states = (st(mu=mu),)
        fv = sig
    elif pred == "mr_weak":
        states = (st(mu=mu, x_hl=120, x_vol=sig * 0.6),)
        fv = sig * 0.6
    elif pred == "mr_strong":
        states = (st(mu=mu, x_hl=20, x_vol=sig * 1.0),)
        fv = sig * 0.6
    elif pred == "momentum":
        states = (st(mu=mu, trend=(0.995, 0.04)),)
        fv = sig
    spec = E.Env3Spec(f"vp_{sig}_{mu}_{pred}", f_vol=fv, states=states, n_days=252 + 2520, **kw)
    mk = E.generate(spec, SEED, 300)
    bh_vol = float(np.mean(I.run(Q.Hold(1.0), mk, EXG).vol))
    out = {"sig": sig, "mu": mu, "pred": pred, "realized_vol_bh": bh_vol}
    for n in ("DEV_linear", "GRID_geo_fixed", "DIP_peak_dollar", "CM60_monthly", "CORE70_grid"):
        p = X.policies()[n]
        w = em_weight(p, spec)
        cell = {}
        for cm in (0.0, 1.0, 4.0):
            cell[f"cost{int(cm * 5)}bp"] = vs_em(p, spec, mk, w=w, ex=replace(EX, cost_mult=cm))
        out[n] = cell
    return out


def sec_volpred(workers):
    cells = [
        (s, m, p)
        for s in (0.10, 0.25, 0.40)
        for m in (0.0, 0.06)
        for p in ("none", "mr_weak", "mr_strong", "momentum")
    ]
    with Pool(workers) as pool:
        return list(pool.imap_unordered(_volpred_cell, cells))


# ---------------------------------------------------------------- 6.3 trading frequency
def _freq_env(name):
    spec = X.environments()[name]
    mk = E.generate(spec, SEED, 400)
    out = {}
    variants = {}
    for k, lab in ((1, "daily"), (5, "weekly"), (21, "monthly")):
        variants[f"DEV_{lab}"] = Q.Every(Q.DevTarget(band=0.0), k, name=f"DEV_{lab}")
        variants[f"GRIDclose_{lab}"] = Q.Every(Q.Grid(s=0.05, N=5, exec="close"), k, name=f"GRIDc_{lab}")
    variants["DEV_threshold5"] = Q.DevTarget(band=0.05)
    variants["DEV_threshold15"] = Q.DevTarget(band=0.15)
    variants["GRID_limit_intraday"] = Q.Grid(s=0.05, N=5)
    for n, p in variants.items():
        w = float(np.mean(I.run(_fresh_wrapped(p), E.generate(spec, SEED_CAL, 200), EX).exp_mean))
        g = I.run(_fresh_wrapped(p), mk, EXG)
        nt = I.run(_fresh_wrapped(p), mk, EX)
        hi = I.run(_fresh_wrapped(p), mk, replace(EX, cost_mult=4.0))
        eg = I.run(Q.ConstMix(w), mk, EXG)
        en = I.run(Q.ConstMix(w), mk, EX)
        gross = lg(g) - lg(eg)
        net = lg(nt) - lg(en)
        net20 = lg(hi) - lg(I.run(Q.ConstMix(w), mk, replace(EX, cost_mult=4.0)))
        slope = (net20 - net) / 15.0  # per bp of one-way cost
        be = 5.0 - net / slope if slope < 0 else float("inf")
        out[n] = {
            "w_em": w,
            "gross_vs_em": gross,
            "net5_vs_em": net,
            "net20_vs_em": net20,
            "breakeven_one_way_bp": be,
            "turnover": float(np.mean(nt.turnover)),
            "fills_per_year": float(np.mean(nt.fills)),
            "exp_mean": float(np.mean(nt.exp_mean)),
            "exp_max": float(np.mean(nt.exp_max)),
            "cash_low": float(np.mean(nt.cash_low)),
        }
    return name, out


def _fresh_wrapped(p):
    if isinstance(p, Q.Every):
        return Q.Every(X.fresh(p.inner), p.k, name=p.name)
    return X.fresh(p)


def sec_freq(workers):
    with Pool(workers) as pool:
        return dict(
            pool.imap_unordered(
                _freq_env, ["A2_iid_premium", "B2_growing_value", "B4_strong_mr", "E2_hidden_mr_on_off"]
            )
        )


# ---------------------------------------------------------------- 6.4 finite capital
def _cap_cell(args):
    env, cap, integer, fmin = args
    spec = X.environments()[env]
    mk = E.generate(spec, SEED, 300)
    ex = replace(EX, capital=cap, integer_shares=integer, fee_min=fmin)
    out = {"env": env, "capital": cap, "integer": integer, "fee_min": fmin}
    for n in ("DIP_peak_dollar", "GRID_geo_fixed", "GRID_tight", "CORE70_grid", "DEV_linear", "CM60_monthly"):
        r = I.run(X.fresh(X.policies()[n]), mk, ex)
        ref = I.run(X.fresh(X.policies()[n]), mk, replace(EX, capital=cap))
        co = r.cash_out_years
        out[n] = {
            "lg": lg(r),
            "lg_minus_fractional_nofee": lg(r) - lg(ref),
            "fee_drag_pp": float(np.mean(r.commission)) / cap / r.years,
            "p_cash_exhausted": float(np.mean(~np.isnan(co))),
            "median_years_to_cash_out": float(np.nanmedian(co)) if np.any(~np.isnan(co)) else None,
            "fills_per_year": float(np.mean(r.fills)),
        }
    return out


def sec_capital(workers):
    cells = [
        (e, c, i, f)
        for e in ("B2_growing_value", "D3_slow_decline", "C2_down_trend")
        for c in (1_000.0, 10_000.0, 100_000.0)
        for i, f in ((False, 0.0), (True, 0.0), (True, 1.0))
    ]
    with Pool(workers) as pool:
        res = list(pool.imap_unordered(_cap_cell, cells))
    # capital needed to keep buying through adverse paths: price drawdown quantiles per env
    dd = {}
    for e in (
        "A2_iid_premium",
        "B2_growing_value",
        "C2_down_trend",
        "D3_slow_decline",
        "E1_hidden_mr_trend_distress",
    ):
        mk = E.generate(X.environments()[e], SEED, 1000, with_truth=False)
        c = mk.close[:, 252:]
        mdd = 1 - (c / np.maximum.accumulate(c, axis=1)).min(1)
        q = {f"q{int(x * 100)}": float(np.quantile(mdd, x)) for x in (0.5, 0.9, 0.95, 0.99)}
        # tranches of a 10/20/30% ladder that the q95 drawdown reaches; fixed grid of 5 x 5% levels
        q["dip_tranches_hit_at_q95"] = int(sum(q["q95"] >= t for t in (0.1, 0.2, 0.3)))
        q["p_below_5x5pct_grid"] = float(np.mean(mdd >= 1 - 1.05**-5))
        dd[e] = q
    return {"cells": res, "price_drawdowns": dd}


# ---------------------------------------------------------------- 6.5 inventory impairment
def _impair_cell(L):
    base = dict(f_vol=0.12, states=(st(mu=0.06, x_hl=60, x_vol=0.2),))
    if L == 0:
        spec = E.Env3Spec("imp0", **base)
    else:
        ov = E.Overlay("v", depth=-math.log(1 - L), fall=5, recover=None, start=(0.7, 0.7))
        spec = E.Env3Spec(f"imp{L}", overlays=(ov,), **base)
    mk = E.generate(spec, SEED, 400)
    tb = int(0.7 * mk.close.shape[1]) - 252
    mb = tb // 21  # month index of the break
    out = {"L": L}
    for n in (
        "DIP_peak_dollar",
        "DIP_average_down",
        "GRID_geo_fixed",
        "CORE70_grid",
        "DEV_linear",
        "DIP_invalidate45",
    ):
        p = X.policies()[n]
        w = em_weight(p, E.Env3Spec("imp0", **base))
        r = I.run(X.fresh(p), mk, EX)
        e = I.run(Q.ConstMix(w), mk, EX)
        lr = np.log(r.monthly / e.monthly)
        pre = lr[:, mb - 1]  # accumulated log excess before the break
        jump = lr[:, min(mb + 3, lr.shape[1] - 1)] - lr[:, mb - 1]
        rate = pre / ((mb - 1) / 12)
        out[n] = {
            "w_em": w,
            "pre_break_excess_per_year": float(np.mean(rate)),
            "excess_change_at_break": float(np.mean(jump)),
            "years_of_excess_lost": float(np.mean(jump) / np.mean(rate)) if np.mean(rate) > 0 else None,
            "final_d_lg_vs_em": X.paired(r.log_growth, e.log_growth)[0],
            "final_mean_W": float(np.mean(r.wealth)) / EX.capital,
            "em_mean_W": float(np.mean(e.wealth)) / EX.capital,
            "exp_before_break": None,
            "fills_per_year": float(np.mean(r.fills)),
            "realized_per_fill": float(np.mean(r.realized) / max(1e-9, np.mean(r.fills) * r.years))
            / EX.capital,
        }
    return out


def sec_impair(workers):
    with Pool(workers) as pool:
        rows = list(pool.imap(_impair_cell, [0, 0.2, 0.4, 0.6, 0.8]))
    # break probability that removes the expected gain: E[W] mixes the no-break and break worlds
    base = {r["L"]: r for r in rows}
    be = {}
    for n in rows[0]:
        if n == "L":
            continue
        row = {}
        for L in (0.2, 0.4, 0.6, 0.8):
            g0 = base[0][n]["final_mean_W"] - base[0][n]["em_mean_W"]
            g1 = base[L][n]["final_mean_W"] - base[L][n]["em_mean_W"]
            row[str(L)] = g0 / (g0 - g1) if g0 > 0 and g1 < g0 else None  # p* with (1-p) g0 + p g1 = 0
        be[n] = row
    return {"rows": rows, "breakeven_break_probability_over_10y": be}


# ---------------------------------------------------------------- 6.6 estimation uncertainty
def _estim_env(name):
    spec = X.environments()[name]
    mk = E.generate(spec, SEED, 400)
    pols = {
        "ORACLE_kelly": Q.OracleKelly(),
        "ORACLE_stale_params": Q.OracleKelly(info="stale"),
        "KELLY_estimated": Q.EstKelly(),
        "ORACLE_dev_true_fair": Q.OracleDev(),
        "DEV_estimated_fair": Q.DevTarget(),
        "DEV_slow_fair_estimate": Q.DevTarget(fair_hl=504),
        "DEV_fast_fair_estimate": Q.DevTarget(fair_hl=21),
    }
    out = {}
    for n, p in pols.items():
        out[n] = vs_em(p, spec, mk)
    return name, out


def sec_estim(workers):
    envs = [
        "B2_growing_value",
        "B3_weak_mr",
        "B4_strong_mr",
        "C5_equilibrium_shift",
        "E2_hidden_mr_on_off",
        "A2_iid_premium",
    ]
    with Pool(workers) as pool:
        return dict(pool.imap_unordered(_estim_env, envs))


# ---------------------------------------------------------------- Part 7 invalidation
def _inval_env(name):
    spec = X.environments()[name]
    mk = E.generate(spec, SEED, 400)
    out = {}
    w0 = None
    for thr in (None, 0.25, 0.35, 0.45, 0.60):
        p = Q.DipBuy(invalidate=thr, name=f"inv{thr}")
        r = I.run(p, mk, EX)
        if w0 is None:
            w0 = em_weight(Q.DipBuy(), spec)
        e = I.run(Q.ConstMix(w0), mk, EX)
        out[str(thr)] = {
            "d_lg_vs_em_of_no_invalidation_rule": X.paired(r.log_growth, e.log_growth),
            "mean_W": float(np.mean(r.wealth)) / EX.capital,
            "es5_W": r.summary(EX.capital)["es5_W"],
            "maxdd": float(np.mean(r.maxdd)),
            "p_triggered": float(np.mean(p.n_inval > 0)),
        }
    for gate, lab in ((False, "no_gate"), (True, "trend_gate")):
        r = I.run(Q.DipBuy(trend_gate=gate), mk, EX)
        out[lab] = {
            "mean_W": float(np.mean(r.wealth)) / EX.capital,
            "es5_W": r.summary(EX.capital)["es5_W"],
            "lg": lg(r),
        }
    for lab, g in (
        ("grid_no_inval", Q.Grid(s=0.05, N=5)),
        ("grid_inval10", Q.Grid(s=0.05, N=5, invalidate=0.10, recenter="exit")),
    ):
        r = I.run(g, mk, EX)
        out[lab] = {
            "mean_W": float(np.mean(r.wealth)) / EX.capital,
            "es5_W": r.summary(EX.capital)["es5_W"],
            "lg": lg(r),
        }
    return name, out


def sec_invalid(workers):
    envs = [
        "B2_growing_value",
        "A2_iid_premium",
        "C4_temporary_bear",
        "C6_permanent_impairment",
        "D3_slow_decline",
        "E3_mr_with_rare_impairment",
        "E1_hidden_mr_trend_distress",
        "D4_false_recoveries",
    ]
    with Pool(workers) as pool:
        return dict(pool.imap_unordered(_inval_env, envs))


# ---------------------------------------------------------------- Part 10 boundaries
def _mr_cell(args):
    hl, xv = args
    spec = E.Env3Spec(f"b_{hl}_{xv}", f_vol=0.12, states=(st(mu=0.06, x_hl=hl, x_vol=xv),))
    mk = E.generate(spec, SEED, 300)
    out = {"hl": hl, "x_vol": xv}
    for n in (
        "DIP_peak_dollar",
        "DIP_fair_value",
        "GRID_geo_fixed",
        "CORE70_grid",
        "DEV_linear",
        "ORACLE_kelly",
    ):
        out[n] = vs_em(X.policies()[n], spec, mk)
    return out


def _fvol_cell(fv):
    spec = E.Env3Spec(f"f_{fv}", f_vol=fv, states=(st(mu=0.06, x_hl=60, x_vol=0.20),))
    mk = E.generate(spec, SEED, 300)
    out = {"f_vol": fv}
    for n in ("DIP_peak_dollar", "GRID_geo_fixed", "CORE70_grid", "DEV_linear"):
        out[n] = vs_em(X.policies()[n], spec, mk)
    return out


def _cost_cell(args):
    s, cm = args
    spec = X.environments()["B2_growing_value"]
    mk = E.generate(spec, SEED, 300)
    g = Q.Grid(s=s, N=max(2, round(0.25 / s)), name=f"grid{s}")
    d = Q.DevTarget(band=s)
    out = {"spacing": s, "one_way_bp": 5 * cm}
    out["grid_limit"] = vs_em(g, spec, mk, ex=replace(EX, cost_mult=cm))
    out["grid_close"] = vs_em(replace(g, exec="close"), spec, mk, ex=replace(EX, cost_mult=cm))
    out["dev_band"] = vs_em(d, spec, mk, ex=replace(EX, cost_mult=cm))
    return out


def _core_cell(env):
    spec = X.environments()[env]
    mk = E.generate(spec, SEED, 300)
    out = {"env": env}
    bh = I.run(Q.Hold(1.0), mk, EX)
    for n in (
        "GRID_geo_fixed",
        "CORE50_grid",
        "CORE70_grid",
        "CORE90_grid",
        "CORE70_dip",
        "CM60_monthly",
        "DEV_core80",
        "DCA12",
    ):
        r = I.run(X.fresh(X.policies()[n]), mk, EX)
        out[n] = {
            "d_lg_vs_bh": X.paired(r.log_growth, bh.log_growth),
            "d_lnEW_vs_bh": X.ln_ratio_mean_wealth(r.wealth, bh.wealth, r.years),
            "exp_mean": float(np.mean(r.exp_mean)),
            "maxdd": float(np.mean(r.maxdd)),
            "p_under_bh": float(np.mean(r.wealth < bh.wealth)),
            "vs_em": vs_em(X.policies()[n], spec, mk),
        }
    return out


def sec_bounds(workers):
    with Pool(workers) as pool:
        mr = list(
            pool.imap_unordered(
                _mr_cell, [(h, v) for h in (10, 20, 40, 80, 160, 320, None) for v in (0.10, 0.20, 0.30)]
            )
        )
        fv = list(pool.imap_unordered(_fvol_cell, [0.03, 0.08, 0.15, 0.25, 0.35]))
        cost = list(
            pool.imap_unordered(
                _cost_cell, [(s, c) for s in (0.01, 0.02, 0.05, 0.10) for c in (0.0, 1.0, 2.0, 4.0, 8.0)]
            )
        )
        core = list(
            pool.imap_unordered(
                _core_cell,
                [
                    "A2_iid_premium",
                    "B2_growing_value",
                    "C1_up_momentum",
                    "C4_temporary_bear",
                    "E1_hidden_mr_trend_distress",
                ],
            )
        )
    return {"mr_strength": mr, "fundamental_vol": fv, "cost_spacing": cost, "core_vs_grid": core}


# ---------------------------------------------------------------- Part 11 multiple assets
def multi_gen(n, rho, seed, P=500, T=2772, rel_hl=None, rel_vol=0.15, crisis=False, s=0.20, mu=0.06):
    rng = np.random.default_rng([seed, 11])
    common = rng.standard_normal((P, T))
    idio = rng.standard_normal((P, T, n))
    if crisis:  # correlation jumps to 0.9 in hidden crisis spells (about 10% of sessions)
        u = rng.random((P, T))
        state = np.zeros((P, T), bool)
        cur = np.zeros(P, bool)
        for t in range(T):
            cur = np.where(cur, u[:, t] > 0.02, u[:, t] < 0.0022)
            state[:, t] = cur
        r_ = np.where(state, 0.9, rho)[:, :, None]
        vm = np.where(state, 1.6, 1.0)[:, :, None]
    else:
        r_, vm = rho, 1.0
    sd = s / math.sqrt(252)
    z = (np.sqrt(r_) * common[:, :, None] + np.sqrt(1 - r_) * idio) * sd * vm
    lr = 0.02 / 252 + mu / 252 - 0.5 * (sd * vm) ** 2 + z
    if rel_hl is not None:  # relative mean reversion: each asset's deviation from the average
        phi = 0.5 ** (1 / rel_hl)
        eta = rng.standard_normal((P, T, n)) * rel_vol / math.sqrt(252)
        eta -= eta.mean(2, keepdims=True)
        x = np.zeros((P, n))
        dx = np.zeros((P, T, n))
        for t in range(T):
            xn = phi * x + eta[:, t]
            dx[:, t] = xn - x
            x = xn
        lr = lr + dx
    return lr  # (P, T, n) log returns


def multi_run(lr, policy, cost=0.0005, start=252, w_single=0.6):
    """Close-to-close portfolio, weights decided at the close of t-1, traded at the close of t-1 plus
    a one-session delay (target applies from the next return); proportional cost on traded value."""
    P, T, n = lr.shape
    R = np.exp(lr) - 1
    W = np.ones(P)
    w = np.zeros((P, n))
    lp = np.cumsum(lr, axis=1)
    out_lg = np.zeros(P)
    turn = np.zeros(P)
    rf = 0.02 / 252
    for t in range(start, T):
        tgt = policy(t, w, lp[:, :t], n)
        if tgt is not None:
            tr = np.abs(tgt - w).sum(1)
            W *= 1 - cost * tr
            turn += tr
            w = tgt
        gross = 1 + rf * (1 - w.sum(1)) + (w * R[:, t]).sum(1)
        out_lg += np.log(gross)
        w = w * (1 + R[:, t]) / gross[:, None]
        W *= gross
    yrs = (T - start) / 252
    return {
        "lg": float(np.mean(out_lg / yrs)),
        "mean_W": float(np.mean(W)),
        "lg_paths": out_lg / yrs,
        "turnover": float(np.mean(turn)) / yrs,
    }


def sec_multi(workers):
    cfgs = []
    for n in (1, 2, 5):
        for rho in (0.0, 0.5, 0.9):
            cfgs.append(dict(n=n, rho=rho))
    cfgs += [dict(n=2, rho=0.3, crisis=True), dict(n=5, rho=0.3, crisis=True)]
    cfgs += [dict(n=2, rho=0.5, rel_hl=60), dict(n=5, rho=0.5, rel_hl=60), dict(n=2, rho=0.5, rel_hl=20)]
    # fully invested (no cash): the gap to buy-and-hold is pure cross-asset rebalancing
    cfgs += [dict(n=n, rho=rho, total=1.0) for n in (2, 5) for rho in (0.0, 0.5, 0.9)]
    cfgs += [dict(n=5, rho=0.5, rel_hl=60, total=1.0)]
    with Pool(workers) as pool:
        return list(pool.imap_unordered(_multi_cell, cfgs))


def _multi_cell(cfg):
    cfg = dict(cfg)
    total = cfg.pop("total", 0.6)
    lr = multi_gen(seed=SEED, **cfg)
    cfg["total"] = total

    def bh(t, w, lp, n_):
        return np.full((w.shape[0], n_), total / n_) if t == 252 else None

    def cm(t, w, lp, n_):
        return np.full((w.shape[0], n_), total / n_) if (t - 252) % 21 == 0 else None

    def sleeve(t, w, lp, n_):
        # equalize weights inside the risky sleeve monthly but leave the risky total to drift as
        # buy-and-hold does: isolates cross-asset rebalancing at the buy-and-hold exposure path
        if t == 252:
            return np.full((w.shape[0], n_), total / n_)
        if (t - 252) % 21 != 0:
            return None
        return np.repeat(w.sum(1, keepdims=True) / n_, n_, axis=1)

    def band(t, w, lp, n_):
        tgt = np.full((w.shape[0], n_), total / n_)
        if t == 252:
            return tgt
        go = np.abs(w - tgt).max(1) > 0.05
        return np.where(go[:, None], tgt, w)

    def relval(t, w, lp, n_):
        if (t - 252) % 5 != 0:
            return None
        x = lp[:, -1, :] - lp[:, -126:, :].mean(1)
        x = x - x.mean(1, keepdims=True)
        z = x / (x.std(1, keepdims=True) + 1e-9) if n_ > 1 else x * 0
        tgt = np.clip(total / n_ * (1 - 0.5 * z), 0, None)
        return tgt * total / np.maximum(tgt.sum(1, keepdims=True), 1e-9)

    res = {"cfg": cfg}
    base = None
    for k, f in (
        ("buy_and_hold", bh),
        ("const_monthly", cm),
        ("sleeve_rebalance_monthly", sleeve),
        ("threshold5", band),
        ("relative_value", relval),
    ):
        r = multi_run(lr, f)
        if base is None:
            base = r["lg_paths"]
        res[k] = {
            "lg": r["lg"],
            "mean_W": r["mean_W"],
            "turnover": r["turnover"],
            "d_lg_vs_bh": X.paired(r["lg_paths"], base),
        }
    if cfg.get("rel_hl") is not None:  # same shocks without relative mean reversion
        cfg0 = dict(cfg)
        cfg0.pop("total")
        cfg0["rel_hl"] = None
        lr0 = multi_gen(seed=SEED, **cfg0)
        r0b = multi_run(lr0, bh)
        r0v = multi_run(lr0, relval)
        r0c = multi_run(lr0, cm)
        res["no_rel_mr_same_common_shocks"] = {
            "relval_minus_bh": r0v["lg"] - r0b["lg"],
            "cm_minus_bh": r0c["lg"] - r0b["lg"],
        }
    return res


# ---------------------------------------------------------------- representative trajectories
def sec_traj():
    out = {}
    for env in ("B2_growing_value", "C6_permanent_impairment", "D3_slow_decline", "C1_up_momentum"):
        spec = X.environments()[env]
        mk = E.generate(spec, SEED, 200)
        ex = replace(EX, record_paths=(0, 1, 2, 3, 4, 5))
        bh = I.run(Q.Hold(1.0), mk, ex)
        lab = {}
        for n in ("DIP_peak_dollar", "GRID_geo_fixed", "CORE70_grid", "DEV_linear"):
            r = I.run(X.fresh(X.policies()[n]), mk, ex)
            # pick the best and worst of the six recorded paths relative to buy-and-hold
            rel = r.wealth[:6] / bh.wealth[:6]
            lab[n] = {
                "rel_to_bh": rel.tolist(),
                "realized": (r.realized[:6] / EX.capital).tolist(),
                "unrealized": (r.unrealized[:6] / EX.capital).tolist(),
                "traj": {k: np.asarray(v)[:, ::21].tolist() for k, v in r.traj.items()},
            }
        lab["BH"] = {"traj": {k: np.asarray(v)[:, ::21].tolist() for k, v in bh.traj.items()}}
        out[env] = lab
    return out


# ---------------------------------------------------------------- Part 8 intraday execution bounds
def sec_exec(workers):
    """Limit-order grids under different intraday fill assumptions: conservative (one fill per
    session, price must trade through by the penetration) versus a simulated intraday path that
    allows several fills, with 8 or 64 intraday steps and 0, 10 or 25 bp penetration."""
    out = {}
    cfgs = {
        "conservative_pen10_steps8": replace(EX, intraday_mode="conservative", penetration_bps=10.0),
        "conservative_pen0_steps8": replace(EX, intraday_mode="conservative", penetration_bps=0.0),
        "conservative_pen25_steps8": replace(EX, intraday_mode="conservative", penetration_bps=25.0),
        "path_pen10_steps8": replace(EX, intraday_mode="path", penetration_bps=10.0),
        "path_pen10_steps64": replace(EX, intraday_mode="path", penetration_bps=10.0, intraday_steps=64),
        "path_pen0_steps64": replace(EX, intraday_mode="path", penetration_bps=0.0, intraday_steps=64),
    }
    pols = {
        "GRID_geo_fixed": Q.Grid(s=0.05, N=5),
        "GRID_tight": Q.Grid(s=0.02, N=10),
        "GRID_1pct": Q.Grid(s=0.01, N=20),
        "CORE70_grid": Q.Grid(s=0.05, N=5, grid_w=0.3, base_w=0.7),
        "GRID_geo_close": Q.Grid(s=0.05, N=5, exec="close"),
    }
    for env in ("A2_iid_premium", "B2_growing_value", "B4_strong_mr"):
        spec = X.environments()[env]
        mk = E.generate(spec, SEED, 400)
        row = {}
        for pn, pol in pols.items():
            w = em_weight(pol, spec)
            row[pn] = {}
            for cn, ex in cfgs.items():
                if pn == "GRID_geo_close" and cn != "conservative_pen10_steps8":
                    continue
                v = vs_em(pol, spec, mk, w=w, ex=ex)
                v.pop("pol")
                row[pn][cn] = v
        out[env] = row
    return out


SECTIONS = {
    "order": lambda w: sec_order(),
    "volpred": sec_volpred,
    "freq": sec_freq,
    "capital": sec_capital,
    "impair": sec_impair,
    "estim": sec_estim,
    "invalid": sec_invalid,
    "bounds": sec_bounds,
    "multi": sec_multi,
    "traj": lambda w: sec_traj(),
    "exec": sec_exec,
}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("sections", nargs="*", default=list(SECTIONS))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=None, help="results directory (default: the frozen v1 results)")
    a = ap.parse_args()
    if a.out:
        OUT = Path(a.out)
    OUT.mkdir(parents=True, exist_ok=True)
    for s in a.sections:
        t0 = time.time()
        res = SECTIONS[s](a.workers)
        if s == "multi":
            for r in res:
                for v in r.values():
                    if isinstance(v, dict):
                        v.pop("lg_paths", None)
        (OUT / f"mech_{s}.json").write_text(dumps_strict({"seed": SEED, "seed_cal": SEED_CAL, "result": res}))
        print(f"{s}: {time.time() - t0:.0f}s", flush=True)
