"""Phase 4 Experiment 4 exploration: capital deployment, DCA and cash-flow-aware management.

Exploratory only (seeds 41xxxx, disjoint from the confirmation seeds in PROTOCOL.md). Writes
docs/phase4/exp4/results/explore_<section>.json. Run from the repository root:

    uv run python scripts/p4e4_explore.py all
    uv run python scripts/p4e4_explore.py delay dip      # selected sections

Sections: delay (Q1), dip (Q2), reserve (Q3, Q4), income (Q7), rebal (Q5, Q6), info (Q8, 4D),
small (small accounts, Part 8), sequence (same terminal price, different ordering), horizon
(accumulation horizons 5-30 years).
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from pts.portfolio.position import cashflow as CF
from pts.portfolio.position import env4 as E4
from pts.portfolio.position import exp4 as X
from pts.portfolio.position import policies4 as PL

OUT = Path(os.environ.get("P4E4_RESULTS", "docs/phase4/exp4/results_v2"))  # v1 results stay in results/
P1 = 2000  # single-asset paths per cell
PM = 1000  # multi-asset paths per cell
CAL = 2000  # calibration paths (4 batches)
if os.environ.get("P4E4_SMOKE"):  # quick wiring check only; never used for reported results
    P1, PM, CAL = 120, 60, 240
    OUT = Path(os.environ["P4E4_SMOKE"])
MARGIN = 0.005


def _r(x):
    if isinstance(x, dict):
        return {k: _r(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_r(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return None if not np.isfinite(x) else round(float(x), 6)
    if isinstance(x, (np.integer,)):
        return int(x)
    return x


def save(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"explore_{name}.json").write_text(json.dumps(_r(obj), indent=1))


def compare(res: dict, base: str, extra: dict | None = None, floor: float = 0.0) -> dict:
    """Summary of every policy plus its paired comparison with ``base``."""
    out = {}
    for k, r in res.items():
        row = {"summary": X.summary(r, floor)}
        if k != base:
            p = X.paired(r, res[base], floor=floor)
            p["verdict_nominal"] = X.verdict(p["d_log"], p["se"], MARGIN, 1.96)[0]
            row["vs_" + base] = p
        out[k] = row
    if extra:
        out.update(extra)
    return out


def emg_block(env, years, flow_fn, fac, seed, res_x, res_base, paths, ex=None, signal=None, target=None):
    """Calibrate an exposure-matched glide for ``fac`` on independent paths and compare."""
    w, parts = X.calibrate(env, years, flow_fn, fac, seed, CAL, ex, signal)
    pol = {"emg": lambda: PL.Glide(w, target=target)}
    for b, wb in enumerate(parts):
        pol[f"emg_b{b}"] = lambda wb=wb: PL.Glide(wb, target=target)
    rr = X.run_cell(env, years, flow_fn, pol, seed, paths, ex, signal)
    cal = [rr[f"emg_b{b}"] for b in range(len(parts))]
    timing = X.paired(res_x, rr["emg"], cal)
    expo = X.paired(rr["emg"], res_base)
    return {
        "mean_exposure_path": w[::3].tolist(),
        "timing_x_vs_emg": timing,
        "exposure_emg_vs_base": expo,
        "emg_summary": X.summary(rr["emg"]),
    }


# ----------------------------------------------------------------------------- Q1


def sec_delay():
    envs = (
        "A1_iid_pos",
        "A2_iid_zero",
        "A3_iid_neg",
        "A5_high_vol",
        "A6_fat_garch",
        "A7_hidden_regimes",
        "T1_up_trend",
        "T2_down_trend",
        "MR1_slow",
        "MR2_fast",
        "C1_early_crash_fast",
        "C2_early_crash_slow",
        "C3_late_crash",
        "C4_sideways",
        "C5_impairment",
        "I2_high_cash_yield",
    )
    pol = {
        "immediate": PL.Immediate,
        "sched3": lambda: PL.Schedule(3),
        "sched6": lambda: PL.Schedule(6),
        "sched12": lambda: PL.Schedule(12),
        "sched24": lambda: PL.Schedule(24),
        "sched12_weekly": lambda: PL.Schedule(12, freq=5),
        "front12": lambda: PL.Schedule(12, shape="front"),
        "back12": lambda: PL.Schedule(12, shape="back"),
        "geom12": lambda: PL.Schedule(12, shape="geom"),
        "hybrid50_12": lambda: PL.Schedule(12, init_frac=0.5),
        "volpace12": lambda: PL.VolPace(12),
    }
    out = {}
    for i, env in enumerate(envs):
        t = time.time()
        for years in (5,) if env != "A1_iid_pos" else (1, 5, 10):
            seed = 411000 + 10 * i + years
            fl = X.flows_lump()
            res = X.run_cell(env, years, fl, pol, seed, P1)
            blk = compare(res, "immediate")
            blk["emg_sched12"] = emg_block(
                env, years, fl, pol["sched12"], seed, res["sched12"], res["immediate"], P1
            )
            out[f"{env}_{years}y"] = blk
        print(f"delay {env} {time.time() - t:.0f}s", flush=True)
    save("delay", out)


# ----------------------------------------------------------------------------- Q2


def sec_dip():
    envs = (
        "A1_iid_pos",
        "A2_iid_zero",
        "A5_high_vol",
        "T1_up_trend",
        "MR1_slow",
        "MR2_fast",
        "C1_early_crash_fast",
        "C4_sideways",
    )
    pol = {"immediate": PL.Immediate}
    for d in (5, 10, 15, 20):
        pol[f"dip{d}_start"] = lambda d=d: PL.WaitDip(d / 100, "start", None)
        pol[f"dip{d}_peak"] = lambda d=d: PL.WaitDip(d / 100, "peak", None)
        pol[f"dip{d}_start_mw12"] = lambda d=d: PL.WaitDip(d / 100, "start", 12)
    out = {}
    for i, env in enumerate(envs):
        t = time.time()
        seed = 412000 + 10 * i
        res = X.run_cell(env, 5, X.flows_lump(), pol, seed, P1)
        blk = compare(res, "immediate")
        mk_rf = 0.05 if env == "I2_high_cash_yield" else X.RF
        for k, r in res.items():
            if not k.startswith("dip"):
                continue
            dg = r.diag
            arr = dg["arrived"].astype(bool)
            bj = dg["buy_j"].astype(float)
            rel = dg["buy_rel_p0"]
            pk = dg["peak_rel_p0"]
            forced = dg.get("forced", np.zeros_like(arr)).astype(bool)
            bought = arr | forced
            blk[k]["dip_diag"] = {
                "p_arrive": float(arr.mean()),
                "p_forced": float(forced.mean()),
                "p_never_invested": float((~bought).mean()),
                "wait_years_mean_if_arrived": float(np.nanmean(np.where(arr, bj, np.nan)) / 252)
                if arr.any()
                else None,
                "wait_years_median_if_arrived": float(np.nanmedian(np.where(arr, bj, np.nan)) / 252)
                if arr.any()
                else None,
                "price_paid_rel_today_mean": float(np.nanmean(np.where(bought, rel, np.nan)))
                if bought.any()
                else None,
                "p_paid_above_today": float(np.nanmean(np.where(bought, rel > 1.0, np.nan)))
                if bought.any()
                else None,
                "pre_dip_high_rel_today_mean": float(np.nanmean(np.where(arr, pk, np.nan)))
                if arr.any()
                else None,
                "p_rally_30_before_dip": float(np.mean(arr & (pk >= 1.3))),
                "price_paid_after_30_rally_mean": float(np.nanmean(np.where(arr & (pk >= 1.3), rel, np.nan)))
                if (arr & (pk >= 1.3)).any()
                else None,
                "interest_over_contrib": float(np.mean(r.a["interest"] / r.a["contrib"])),
                "d_log_if_never_arrived": float(
                    np.mean(np.log(r.a["liquidation"][~arr] / res["immediate"].a["liquidation"][~arr]))
                )
                if (~arr).any()
                else None,
                "d_log_if_arrived": float(
                    np.mean(np.log(r.a["liquidation"][arr] / res["immediate"].a["liquidation"][arr]))
                )
                if arr.any()
                else None,
                "rf": mk_rf,
            }
        out[env] = blk
        print(f"dip {env} {time.time() - t:.0f}s", flush=True)
    save("dip", out)


# ----------------------------------------------------------------------------- Q3, Q4


def reserve_policies(target=None):
    pol = {"immediate": lambda: PL.Immediate(target=target)}
    for r in (0.05, 0.10, 0.20, 0.30):
        pol[f"tactical{int(r * 100)}"] = lambda r=r: PL.Tactical(r, target=target)
    pol["tactical10_sellrefill"] = lambda: PL.Tactical(0.10, refill="sell", target=target)
    pol["buffer10"] = lambda: PL.Tactical(0.10, levels=(), target=target)
    pol["delay_high5"] = lambda: PL.DelayNearHigh(0.05, 6, target=target)
    pol["gate_value"] = lambda: PL.Gate("value", 12, ma=252, thr=0.05, target=target)
    pol["gate_trend"] = lambda: PL.Gate("trend", 12, target=target)
    pol["batch3"] = lambda: PL.Batch(3, target=target)
    return pol


def sec_reserve():
    envs = (
        "A1_iid_pos",
        "A2_iid_zero",
        "A6_fat_garch",
        "A7_hidden_regimes",
        "MR1_slow",
        "MR2_fast",
        "C1_early_crash_fast",
        "C2_early_crash_slow",
        "C4_sideways",
        "C5_impairment",
        "I2_high_cash_yield",
    )
    flows = {"B_1k": X.flows_monthly(1000.0), "C_50k_1k": X.flows_monthly(1000.0, initial=50_000.0)}
    pol = reserve_policies()
    out = {}
    for i, env in enumerate(envs):
        t = time.time()
        for fk, fl in flows.items():
            seed = 413000 + 10 * i + (0 if fk == "B_1k" else 5)
            res = X.run_cell(env, 10, fl, pol, seed, P1)
            blk = compare(res, "immediate")
            if fk == "B_1k" and env in ("A1_iid_pos", "MR1_slow", "C2_early_crash_slow", "A7_hidden_regimes"):
                for k in ("tactical10", "tactical30", "gate_value"):
                    blk["emg_" + k] = emg_block(env, 10, fl, pol[k], seed, res[k], res["immediate"], P1)
            for k, r in res.items():
                if k.startswith("tactical") or k == "buffer10":
                    blk[k]["reserve_diag"] = {
                        kk: float(np.mean(v)) for kk, v in r.diag.items() if np.asarray(v).ndim == 1
                    }
            out[f"{env}_{fk}"] = blk
        print(f"reserve {env} {time.time() - t:.0f}s", flush=True)
    save("reserve", out)


# ----------------------------------------------------------------------------- Q7


def sec_income():
    specs = {
        "steady": E4.IncomeSpec(base=1000.0),
        "variable": E4.IncomeSpec(base=1000.0, pay_sd=0.3),
        "loss_indep": E4.IncomeSpec(base=1000.0, loss_base=0.01),
        "loss_correlated": E4.IncomeSpec(base=1000.0, loss_base=0.005, loss_dd=0.08),
        "loss_corr_shocks": E4.IncomeSpec(base=1000.0, loss_base=0.005, loss_dd=0.08, shock_rate=0.2),
        "loss_corr_shocks_no_ef": E4.IncomeSpec(
            base=1000.0, loss_base=0.005, loss_dd=0.08, shock_rate=0.2, ef_months=0.0
        ),
    }
    envs = ("A1_iid_pos", "A7_hidden_regimes", "C2_early_crash_slow", "MR1_slow")
    pol = reserve_policies()
    out = {}
    for i, env in enumerate(envs):
        t = time.time()
        for j, (sk, sp) in enumerate(specs.items()):
            seed = 414000 + 20 * i + j
            fl = X.flows_income(sp)
            res = X.run_cell(env, 10, fl, pol, seed, P1)
            # withdrawals can drain the account: log measures use a floor of one month's income
            blk = compare(res, "immediate", floor=sp.base)
            fd = {
                kk[5:]: float(np.mean(v)) for kk, v in res["immediate"].diag.items() if kk.startswith("flow_")
            }
            blk["flow_diag"] = fd
            out[f"{env}_{sk}"] = blk
        print(f"income {env} {time.time() - t:.0f}s", flush=True)
    save("income", out)


# ----------------------------------------------------------------------------- Q5, Q6


def rebal_policies(tg):
    F = PL.FixedMix
    return {
        "buyhold": lambda: F(1.0, tg, "none", "prop"),
        "contrib_prop": lambda: F(1.0, tg, "contrib", "prop"),
        "contrib_most_under": lambda: F(1.0, tg, "contrib", "most_under"),
        "contrib_waterfill": lambda: F(1.0, tg, "contrib", "waterfill"),
        "contrib_min_te": lambda: F(1.0, tg, "contrib", "min_te"),
        "contrib_first_band5": lambda: F(1.0, tg, "contrib_first", "waterfill", band=0.05),
        "monthly": lambda: F(1.0, tg, "monthly", "prop"),
        "quarterly": lambda: F(1.0, tg, "quarterly", "prop"),
        "annual": lambda: F(1.0, tg, "annual", "prop"),
        "threshold5": lambda: F(1.0, tg, "threshold", "prop", band=0.05),
        "partial50": lambda: F(1.0, tg, "partial", "prop", frac=0.5),
    }


def sec_rebal():
    out = {}
    # Q5/Q6 main: four-asset, $1,000 a month, existing holdings H (annual contribution / wealth = 12k / H)
    tg = X.target_of("M1_four_asset")
    for i, H in enumerate((12_000, 40_000, 120_000, 400_000, 1_200_000)):
        t = time.time()
        fl = X.flows_holdings(float(H), 1000.0, weights=tg)
        res = X.run_cell("M1_four_asset", 10, fl, rebal_policies(tg), 415000 + i, PM)
        out[f"M1_four_asset_H{H}"] = compare(res, "monthly", {"contrib_over_wealth_initial": 12_000 / H})
        print(f"rebal M1 H={H} {time.time() - t:.0f}s", flush=True)
    # other environments at a middle ratio, and two cost levels
    for i, env in enumerate(("M2_two_asset", "M3_corr_regimes", "M4_dispersion", "M5_crash_jumps")):
        t = time.time()
        tg = X.target_of(env)
        fl = X.flows_holdings(120_000.0, 1000.0, weights=tg)
        res = X.run_cell(env, 10, fl, rebal_policies(tg), 415100 + i, PM)
        out[f"{env}_H120000"] = compare(res, "monthly", {"contrib_over_wealth_initial": 0.1})
        print(f"rebal {env} {time.time() - t:.0f}s", flush=True)
    tg = X.target_of("M1_four_asset")
    ex = CF.CFExec(commission_bps=10.0, half_spread_bps=10.0)
    fl = X.flows_holdings(120_000.0, 1000.0, weights=tg)
    res = X.run_cell("M1_four_asset", 10, fl, rebal_policies(tg), 415200, PM, ex)
    out["M1_four_asset_H120000_cost20bp"] = compare(res, "monthly", {"contrib_over_wealth_initial": 0.1})
    save("rebal", out)


# ----------------------------------------------------------------------------- Q8, 4D


def sec_info():
    out = {}
    # regime environment: lump sum, scaling and gating with a synthetic signal of given daily accuracy
    for i, acc in enumerate((0.5, 0.52, 0.55, 0.6, 0.7)):
        t = time.time()
        sig = {"kind": "regime", "accuracy": acc, "rho": 0.0}
        pol = {
            "immediate": PL.Immediate,
            "scale_sched": lambda: PL.Scale(0.25, "scheduled"),
            "scale_signal": lambda: PL.Scale(0.25, "signal"),
            "scale_favorable": lambda: PL.Scale(0.25, "favorable"),
            "scale_adverse": lambda: PL.Scale(0.25, "adverse"),
            "scale_oracle": lambda: PL.Scale(0.25, "oracle"),
            "gate_signal": lambda: PL.Gate("signal", 12),
            "gate_regime_oracle": lambda: PL.Gate("regime_truth", 12),
        }
        res = X.run_cell("A7_hidden_regimes", 5, X.flows_lump(), pol, 416000 + i, P1, signal=sig)
        out[f"A7_lump_acc{acc}"] = compare(res, "immediate")
        # recurring contributions with a gate that holds new cash in predicted bad regimes
        pol2 = {
            "immediate": PL.Immediate,
            "gate_signal": lambda: PL.Gate("signal", 12),
            "gate_oracle": lambda: PL.Gate("regime_truth", 12),
        }
        res2 = X.run_cell("A7_hidden_regimes", 10, X.flows_monthly(1000.0), pol2, 416100 + i, P1, signal=sig)
        out[f"A7_monthly_acc{acc}"] = compare(res2, "immediate")
        print(f"info regime acc={acc} {time.time() - t:.0f}s", flush=True)
    # persistent errors at a fixed accuracy
    for i, rho in enumerate((0.9, 0.99)):
        sig = {"kind": "regime", "accuracy": 0.6, "rho": rho}
        pol = {
            "immediate": PL.Immediate,
            "scale_signal": lambda: PL.Scale(0.25, "signal"),
            "gate_signal": lambda: PL.Gate("signal", 12),
        }
        res = X.run_cell("A7_hidden_regimes", 5, X.flows_lump(), pol, 416200 + i, P1, signal=sig)
        out[f"A7_lump_acc0.6_rho{rho}"] = compare(res, "immediate")
    # valuation: noisy observation of the hidden deviation in mean-reverting markets
    for env in ("MR1_slow", "MR2_fast", "A1_iid_pos"):
        for i, noise in enumerate((0.0, 0.5, 1.0, 2.0, 5.0)):
            t = time.time()
            if env == "A1_iid_pos" and noise > 0:
                continue
            sig = {"kind": "value", "noise": noise} if env != "A1_iid_pos" else None
            pol = {"immediate": PL.Immediate}
            if sig:
                pol["gate_value_signal"] = lambda: PL.Gate("signal", 12, smooth=1)
            pol["gate_value_price"] = lambda: PL.Gate("value", 12, ma=252, thr=0.05)
            res = X.run_cell(
                env, 10, X.flows_monthly(1000.0), pol, 416300 + 10 * i + len(env), P1, signal=sig
            )
            out[f"{env}_monthly_value_noise{noise}"] = compare(res, "immediate")
            print(f"info value {env} noise={noise} {time.time() - t:.0f}s", flush=True)
    save("info", out)


# ----------------------------------------------------------------------------- small accounts


def sec_small():
    out = {}
    cases = {
        "fractional_nofee": CF.CFExec(),
        "whole_100": CF.CFExec(integer_shares=True, fee_min=1.0),
        "whole_500": CF.CFExec(integer_shares=True, fee_min=1.0),
        "fractional_fee1": CF.CFExec(fee_min=1.0),
    }
    scale = {"whole_500": 5.0}
    pol = {
        "immediate": PL.Immediate,
        "batch2": lambda: PL.Batch(2),
        "batch3": lambda: PL.Batch(3),
        "batch6": lambda: PL.Batch(6),
    }
    for amt in (100.0, 500.0, 2000.0):
        for i, (ck, ex) in enumerate(cases.items()):
            res = X.run_cell(
                "A1_iid_pos", 5, X.flows_monthly(amt), pol, 417000 + i, P1, ex, px_scale=scale.get(ck, 1.0)
            )
            out[f"A1_{int(amt)}_{ck}"] = compare(res, "immediate")
    # four assets, $500 a month, whole shares with a $1 minimum fee
    tg = X.target_of("M1_four_asset")
    F = PL.FixedMix
    polm = {
        "contrib_prop": lambda: F(1.0, tg, "contrib", "prop"),
        "contrib_most_under": lambda: F(1.0, tg, "contrib", "most_under"),
        "contrib_waterfill": lambda: F(1.0, tg, "contrib", "waterfill"),
        "monthly": lambda: F(1.0, tg, "monthly", "prop"),
        "annual": lambda: F(1.0, tg, "annual", "prop"),
    }
    for i, (ck, ex) in enumerate(
        (("fractional_nofee", CF.CFExec()), ("whole_fee1", CF.CFExec(integer_shares=True, fee_min=1.0)))
    ):
        for amt in (250.0, 1000.0):
            res = X.run_cell("M1_four_asset", 5, X.flows_monthly(amt), polm, 417100 + i, PM, ex)
            out[f"M1_{int(amt)}_{ck}"] = compare(res, "monthly")
    save("small", out)


# ----------------------------------------------------------------------------- sequence


def _det_market(paths_close: np.ndarray, rf=X.RF) -> CF.MMarket:
    _P, T = paths_close.shape
    close = paths_close[:, None, :]
    return CF.MMarket(
        open=close.copy(),
        close=close,
        tradable=np.ones_like(close, dtype=bool),
        rf_d=np.full(T, rf / 252),
        cpi=np.ones(T),
        names=("A",),
        seed=0,
        spec_name="deterministic",
        spread_fac=np.ones(1),
    )


def sec_sequence():
    """Three price paths over 10 years with the same start and end price (both +50%): a crash
    early then recovery, a steady rise, a rise then a late crash. Lump sum vs monthly saving."""
    years, warm = 10, X.WARM
    n = years * 252
    t = np.arange(n + 1) / n
    end = np.log(1.5)
    steady = end * t
    early = np.where(t < 0.2, -0.5 * (t / 0.2), -0.5 + (end + 0.5) * (t - 0.2) / 0.8)
    late = np.where(t < 0.8, (end + 0.5) * t / 0.8, (end + 0.5) - 0.5 * (t - 0.8) / 0.2)
    paths = np.stack([early, steady, late])
    full = np.concatenate([np.zeros((3, warm - 1)), paths], axis=1)
    mk = _det_market(100.0 * np.exp(full))
    out = {}
    for fk, fl in (
        ("lump_100k", CF.Flows(contrib=E4.lump(3, n, 100_000.0))),
        ("monthly_1k", CF.Flows(contrib=E4.monthly(3, n, 1000.0))),
    ):
        row = {}
        for pk, fac in (
            ("immediate", PL.Immediate),
            ("sched12", lambda: PL.Schedule(12)),
            ("tactical10", lambda: PL.Tactical(0.10)),
        ):
            r = CF.run(fac(), mk, fl, CF.CFExec())
            row[pk] = {
                name: {
                    "liq": float(r.liquidation[i]),
                    "contrib": float(r.contrib[i]),
                    "twr": float(r.twr[i]),
                    "mwr": float(r.mwr[i]),
                    "nav_maxdd": float(r.nav_maxdd[i]),
                    "wealth_maxdd": float(r.wealth_maxdd[i]),
                }
                for i, name in enumerate(("crash_early", "steady", "crash_late"))
            }
        out[fk] = row
    save("sequence", out)


# ----------------------------------------------------------------------------- horizons


def sec_horizon():
    out = {}
    pol = {
        "immediate": PL.Immediate,
        "tactical10": lambda: PL.Tactical(0.10),
        "buffer10": lambda: PL.Tactical(0.10, levels=()),
        "batch3": lambda: PL.Batch(3),
        "gate_value": lambda: PL.Gate("value", 12, ma=252, thr=0.05),
    }
    for env in ("A1_iid_pos", "MR1_slow"):
        for i, years in enumerate((5, 10, 20, 30)):
            t = time.time()
            paths = P1 if years <= 10 else 1000
            res = X.run_cell(
                env,
                years,
                X.flows_monthly(1000.0),
                pol,
                418000 + 10 * i + len(env),
                paths,
                keep_monthly=("immediate",),
            )
            blk = compare(res, "immediate")
            mW = np.concatenate(res["immediate"].mW)
            blk["immediate_wealth_quantiles_by_year"] = {
                str(q): np.quantile(mW[:, ::12], q, axis=0).tolist() for q in (0.05, 0.5, 0.95)
            }
            out[f"{env}_{years}y"] = blk
            print(f"horizon {env} {years}y {time.time() - t:.0f}s", flush=True)
    save("horizon", out)


SECTIONS = {
    "delay": sec_delay,
    "dip": sec_dip,
    "reserve": sec_reserve,
    "income": sec_income,
    "rebal": sec_rebal,
    "info": sec_info,
    "small": sec_small,
    "sequence": sec_sequence,
    "horizon": sec_horizon,
}


def main(argv):
    names = list(SECTIONS) if not argv or argv == ["all"] else argv
    for nm in names:
        t = time.time()
        SECTIONS[nm]()
        print(f"== {nm} done in {time.time() - t:.0f}s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
