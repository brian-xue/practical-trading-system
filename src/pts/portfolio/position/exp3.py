"""Phase 4 Experiment 3 catalog: environments (groups A-E), policies (families 4A-4F), matched
benchmarks and the paired evaluation used by scripts/p4e3_run.py.

Matched benchmarks are calibrated on a separate seed: the exposure-matched constant mix (EM) holds
the policy's average exposure measured on calibration paths, rebalanced monthly; the
volatility-matched one (VM) holds the weight that gives the policy's calibration volatility; the
static benchmark BHw buys that average exposure once and holds it.
"""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from . import env3 as E
from . import inventory as I
from . import policies3 as Q

RF = 0.02
S = 0.18
ZLOG = S * S / 2 - RF  # excess drift of a zero-log-drift price
ON = dict(overnight=True)


def environments() -> dict[str, E.Env3Spec]:
    st = E.State
    ov = E.Overlay
    envs = [
        # Group A: no exploitable predictability (negative controls)
        E.Env3Spec("A1_disc_martingale", states=(st(mu=0.0),)),
        E.Env3Spec("A2_iid_premium", states=(st(mu=0.06),)),
        E.Env3Spec("A3_price_martingale", states=(st(mu=-RF),)),
        E.Env3Spec("A4_zero_log_drift", states=(st(mu=ZLOG),)),
        E.Env3Spec("A5_fat_tails", tails_dof=4.0, states=(st(mu=0.06),)),
        E.Env3Spec("A6_garch", garch=(0.08, 0.88, 0.06), states=(st(mu=0.06),)),
        E.Env3Spec(
            "A7_regime_vol",
            states=(st(mu=0.06, vol=0.7), st(mu=0.06, vol=1.8)),
            trans=((0.996, 0.004), (0.012, 0.988)),
        ),
        # Group B: mean reversion of the price around a fundamental value
        E.Env3Spec("B1_stable_value", f_vol=0.03, states=(st(mu=0.0, x_hl=60, x_vol=0.25),)),
        E.Env3Spec("B2_growing_value", f_vol=0.12, states=(st(mu=0.06, x_hl=60, x_vol=0.20),)),
        E.Env3Spec("B3_weak_mr", f_vol=0.12, states=(st(mu=0.06, x_hl=250, x_vol=0.12),)),
        E.Env3Spec("B4_strong_mr", f_vol=0.12, states=(st(mu=0.06, x_hl=15, x_vol=0.30),)),
        E.Env3Spec(
            "B5_time_varying_mr",
            f_vol=0.12,
            states=(st(mu=0.06, x_hl=40, x_vol=0.20), st(mu=0.06, x_hl=None, x_vol=0.0, vol=1.3)),
            trans=((0.998, 0.002), (0.002, 0.998)),
        ),
        # Group C: trends and structural change
        E.Env3Spec("C1_up_momentum", states=(st(mu=0.06, trend=(0.995, 0.03)),)),
        E.Env3Spec("C2_down_trend", states=(st(mu=-0.12),)),
        E.Env3Spec(
            "C3_momentum_then_reversal",
            f_vol=0.12,
            states=(st(mu=0.06, trend=(0.995, 0.04)), st(mu=0.06, x_hl=60, x_vol=0.2)),
            schedule=((0.5, 1),),
            start_state=0,
        ),
        E.Env3Spec(
            "C4_temporary_bear",
            states=(st(mu=0.06),),
            overlays=(ov("bear", depth=0.45, fall=180, recover=360),),
        ),
        E.Env3Spec(
            "C5_equilibrium_shift",
            f_vol=0.12,
            breaks=(0.25, -0.25, 0.10),
            states=(st(mu=0.06, x_hl=60, x_vol=0.2),),
        ),
        E.Env3Spec(
            "C6_permanent_impairment",
            f_vol=0.12,
            states=(st(mu=0.06, x_hl=60, x_vol=0.2),),
            overlays=(ov("v", depth=0.6, fall=60, recover=None),),
        ),
        E.Env3Spec(
            "C7_repeated_breaks",
            f_vol=0.12,
            breaks=(0.5, -0.15, 0.08),
            states=(st(mu=0.06, x_hl=60, x_vol=0.2),),
        ),
        E.Env3Spec(
            "C8_mr_disappears",
            f_vol=0.12,
            states=(st(mu=0.06, x_hl=40, x_vol=0.2), st(mu=0.06, vol=1.3)),
            schedule=((0.45, 1),),
            start_state=0,
        ),
        E.Env3Spec(
            "C9_mr_to_momentum",
            f_vol=0.12,
            states=(st(mu=0.06, x_hl=40, x_vol=0.2), st(mu=0.0, trend=(0.995, 0.05), vol=1.3)),
            schedule=((0.45, 1),),
            start_state=0,
        ),
        # Group D: extreme and adversarial
        E.Env3Spec(
            "D1_overnight_crash",
            states=(st(mu=0.06),),
            overlays=(ov("v", depth=0.35, fall=1, recover=120, **ON),),
        ),
        E.Env3Spec(
            "D2_intraday_crash", states=(st(mu=0.06),), overlays=(ov("v", depth=0.35, fall=1, recover=120),)
        ),
        E.Env3Spec("D3_slow_decline", states=(st(mu=0.06),), overlays=(ov("slow", depth=0.6, fall=750),)),
        E.Env3Spec(
            "D4_false_recoveries",
            states=(st(mu=0.06),),
            overlays=(ov("false", depth=0.55, fall=360, legs=4, bounce=0.6, recover=None),),
        ),
        E.Env3Spec("D5_vol_expands_in_declines", garch=(0.03, 0.85, 0.20), states=(st(mu=0.06),)),
        E.Env3Spec(
            "D6_suspension_illiquidity",
            states=(st(mu=0.06),),
            suspension=(0.5, 5),
            liquidity=4.0,
            overlays=(ov("v", depth=0.5, fall=20, recover=500, **ON),),
        ),
        E.Env3Spec("D7_delisting", states=(st(mu=0.06),), delist=(0.15, 0.03)),
        # Group E: hidden regimes, the trader does not know which one is in force
        E.Env3Spec(
            "E1_hidden_mr_trend_distress",
            f_vol=0.12,
            states=(
                st(mu=0.06, x_hl=40, x_vol=0.2),
                st(mu=0.08, trend=(0.995, 0.04)),
                st(mu=-0.25, vol=2.0, entry_jump=-0.15),
            ),
            trans=((0.997, 0.002, 0.001), (0.002, 0.997, 0.001), (0.01, 0.0, 0.99)),
        ),
        E.Env3Spec(
            "E2_hidden_mr_on_off",
            f_vol=0.12,
            states=(st(mu=0.06, x_hl=40, x_vol=0.2), st(mu=0.06, vol=1.4)),
            trans=((0.998, 0.002), (0.003, 0.997)),
        ),
        E.Env3Spec(
            "E3_mr_with_rare_impairment",
            f_vol=0.12,
            states=(st(mu=0.06, x_hl=40, x_vol=0.2), st(mu=0.02, vol=1.5, entry_jump=-0.5)),
            trans=((0.9997, 0.0003), (0.0, 1.0)),
            start_state=0,  # the impaired state is absorbing, so its stationary law would start there
        ),
    ]
    return {e.name: e for e in envs}


def policies() -> dict[str, object]:
    pol = [
        # 4A baselines
        Q.Hold(1.0, name="BH"),
        Q.Hold(0.0, name="CASH"),
        Q.ConstMix(0.6, every=21, name="CM60_monthly"),
        Q.ConstMix(0.6, band=0.05, name="CM60_band5"),
        Q.DCA(1.0, 12, name="DCA12"),
        # 4B dip buying (core of base_w held throughout, tactical tranches)
        Q.DipBuy(name="DIP_peak_dollar"),
        Q.DipBuy(size="share", name="DIP_peak_share"),
        Q.DipBuy(size="prop", thresholds=(0.10,), tranche=0.25, name="DIP_proportional"),
        Q.DipBuy(vol_adj=True, name="DIP_vol_adjusted"),
        Q.DipBuy(ref="ma", thresholds=(0.08, 0.15, 0.25), name="DIP_moving_avg"),
        Q.DipBuy(ref="fair", thresholds=(0.08, 0.15, 0.25), name="DIP_fair_value"),
        Q.DipBuy(sell="none", name="DIP_average_down"),
        Q.DipBuy(reserve=0.2, name="DIP_cash_reserve"),
        Q.DipBuy(max_w=0.8, name="DIP_inventory_cap"),
        Q.DipBuy(trend_gate=True, name="DIP_trend_gate"),
        Q.DipBuy(invalidate=0.45, name="DIP_invalidate45"),
        # 4C grids (grid_w of capital in the grid, no core)
        Q.Grid(s=0.05, N=5, name="GRID_geo_fixed"),
        Q.Grid(s=0.05, N=5, kind="arithmetic", name="GRID_arith_fixed"),
        Q.Grid(s=0.05, N=5, exec="close", name="GRID_geo_close"),
        Q.Grid(s=0.05, N=5, recenter="exit", name="GRID_recenter"),
        Q.Grid(s=0.05, N=5, recenter="ema", name="GRID_moving_center"),
        Q.Grid(s=0.05, N=5, vol_scale=True, vol_k=1.0, vol_h=21, recenter="exit", name="GRID_vol_scaled"),
        Q.Grid(s=0.05, N=5, sell_s=0.10, name="GRID_asymmetric"),
        Q.Grid(s=0.05, N=5, max_units=7, name="GRID_inventory_cap"),
        Q.Grid(s=0.05, N=5, invalidate=0.10, recenter="exit", name="GRID_invalidate"),
        Q.Grid(s=0.02, N=10, name="GRID_tight"),
        # 4D core + tactical
        Q.Grid(s=0.05, N=5, grid_w=0.5, base_w=0.5, name="CORE50_grid"),
        Q.Grid(s=0.05, N=5, grid_w=0.3, base_w=0.7, name="CORE70_grid"),
        Q.Grid(s=0.05, N=5, grid_w=0.1, base_w=0.9, name="CORE90_grid"),
        Q.DipBuy(base_w=0.7, tranche=0.1, name="CORE70_dip"),
        # 4E continuous and control
        Q.DevTarget(name="DEV_linear"),
        Q.DevTarget(p=2.0, k=0.1, name="DEV_convex"),
        Q.DevTarget(band=0.15, name="DEV_wide_band"),
        Q.DevTarget(gate=True, name="DEV_gated"),
        Q.DevTarget(w0=0.8, k=0.15, name="DEV_core80"),
        Q.EstKelly(name="KELLY_estimated"),
        # 4F (Man Group strategic rebalancing idea): constant mix whose purchases pause in a downtrend
        Q.DevTarget(k=0.0, gate=True, band=0.05, name="CM60_trend_gated"),
        # oracles (theoretical upper benchmarks, see the hidden state)
        Q.OracleKelly(name="ORACLE_kelly"),
        Q.OracleKelly(info="stale", name="ORACLE_stale_params"),
    ]
    return {p.name: p for p in pol}


def fresh(p):
    """A new, unstarted copy of a policy (policies keep state between reset calls)."""
    return replace(p) if hasattr(p, "__dataclass_fields__") else p


def vol_weight(target_vol: float, bh_vol: float) -> float:
    return float(np.clip(target_vol / max(bh_vol, 1e-9), 0.0, 1.0))


def paired(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    d = np.asarray(a) - np.asarray(b)
    return float(d.mean()), float(d.std(ddof=1) / math.sqrt(len(d)))


def ln_ratio_mean_wealth(wa, wb, years) -> tuple[float, float]:
    """Annualised log of E[W_a] / E[W_b] with a delta-method standard error (paired paths)."""
    ma, mb = wa.mean(), wb.mean()
    n = len(wa)
    za = wa / ma - wb / mb
    se = za.std(ddof=1) / math.sqrt(n)
    return float(math.log(ma / mb) / years), float(se / years)


def evaluate(spec, policy_names, seed, paths, seed_cal, paths_cal, ex=None, gross=True, hl_none=False):
    """Run every named policy and its matched benchmarks on ``spec``. Returns a dict of rows."""
    ex = ex or I.ExecConfig()
    exg = replace(ex, cost_mult=0.0)
    allp = policies()
    mk_cal = E.generate(spec, seed_cal, paths_cal, with_truth=True)
    mk = E.generate(spec, seed, paths, with_truth=True)
    mk0 = (
        E.generate(E.with_hl(spec, None, spec.name + "_noMR"), seed, paths, with_truth=True)
        if hl_none
        else None
    )
    bh = I.run(fresh(allp["BH"]), mk, ex)
    bhg = I.run(fresh(allp["BH"]), mk, exg)
    bh_cal = I.run(fresh(allp["BH"]), mk_cal, ex)
    rows = {}
    yrs = bh.years
    for nm in policy_names:
        pol = allp[nm]
        cal = I.run(fresh(pol), mk_cal, ex)
        w_em = float(np.mean(cal.exp_mean))
        w_vm = vol_weight(float(np.mean(cal.vol)), float(np.mean(bh_cal.vol)))
        r = I.run(fresh(pol), mk, ex)
        em = I.run(Q.ConstMix(w_em, every=21, name="EM"), mk, ex)
        vm = I.run(Q.ConstMix(w_vm, every=21, name="VM"), mk, ex)
        row = {
            "policy": nm,
            "w_em": w_em,
            "w_vm": w_vm,
            "summary": r.summary(ex.capital),
            "em": em.summary(ex.capital),
            "vm": vm.summary(ex.capital),
            "bh": bh.summary(ex.capital),
            "d_lg_vs_em": paired(r.log_growth, em.log_growth),
            "d_lg_vs_vm": paired(r.log_growth, vm.log_growth),
            "d_lg_vs_bh": paired(r.log_growth, bh.log_growth),
            "d_lnEW_vs_em": ln_ratio_mean_wealth(r.wealth, em.wealth, yrs),
            "d_lnEW_vs_bh": ln_ratio_mean_wealth(r.wealth, bh.wealth, yrs),
            "p_under_bh": float(np.mean(r.wealth < bh.wealth)),
            "p_under_em": float(np.mean(r.wealth < em.wealth)),
            "d_liq_vs_em": paired(r.liquidation / ex.capital, em.liquidation / ex.capital),
        }
        if gross:
            rg = I.run(fresh(pol), mk, exg)
            emg = I.run(Q.ConstMix(w_em, every=21, name="EMg"), mk, exg)
            bhw = I.run(Q.Hold(w_em, name="BHw"), mk, exg)
            lg = lambda x: float(np.mean(x.log_growth))  # noqa: E731
            dec = {
                "exposure_and_cash": lg(bhw) - lg(bhg),
                "rebalancing": lg(emg) - lg(bhw),
                "timing": lg(rg) - lg(emg),
                "costs": lg(r) - lg(rg),
                "bh_costs": lg(bhg) - lg(bh),
                "total_vs_bh": lg(r) - lg(bh),
                "inventory_unrealized": float(np.mean(r.unrealized)) / ex.capital,
                "realized": float(np.mean(r.realized)) / ex.capital,
                "tail_es5_vs_em": r.summary(ex.capital)["es5_W"] - em.summary(ex.capital)["es5_W"],
            }
            if mk0 is not None:
                r0 = I.run(fresh(pol), mk0, exg)
                em0 = I.run(Q.ConstMix(w_em, every=21), mk0, exg)
                dec["timing_noMR_same_shocks"] = lg(r0) - lg(em0)
                dec["mean_reversion"] = dec["timing"] - dec["timing_noMR_same_shocks"]
            row["decomp_lg"] = dec
        rows[nm] = row
    return rows
