"""Phase 6/7 analytical calculations (2026-12-29, revision 2). Illustrative, assumption-driven.

Writes docs/phase6_7/results/p6p7_calcs.json (revision 1 is kept beside it as
p6p7_calcs_rev1.json). Revision 2 prices options at the thesis world's own risk-neutral price per
strike (``model_fair_iv``) instead of one variance-matched vol, adds the model-consistent fair
put for the index put-writing case, and adds the experiment false-pass and power table. Every
number is a consequence of stated assumptions, not an estimate from market data. Nothing is
fitted to historical returns.

Run: uv run --frozen python scripts/p6p7_calcs.py
"""

from __future__ import annotations

import math
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from pts.research.options_econ import (
    Costs,
    ThesisWorld,
    bs_delta,
    bs_price,
    evaluate_instruments,
    fair_implied_vol,
    jump_index_put_price,
    model_fair_iv,
    reverse_dcf_growth,
    short_put_tail,
    straddle_edge,
)
from pts.strict_json import dumps_strict

OUT = Path(__file__).resolve().parents[1] / "docs" / "phase6_7" / "results" / "p6p7_calcs.json"
N = 100_000


def reverse_dcf_table():
    rows = []
    for m in (10, 15, 20, 25, 30, 40, 60, 80):
        rows.append(
            {
                "price_to_fcf": m,
                **{
                    f"g10y_at_r{int(r * 100)}": round(reverse_dcf_growth(m, r), 4) for r in (0.08, 0.09, 0.10)
                },
            }
        )
    return {
        "model": "10 years of constant FCF growth g, then 2.5% forever; solve g for the multiple",
        "rows": rows,
    }


STRIKES = ((100.0, "call"), (120.0, "call"), (130.0, "call"), (90.0, "put"))


def _rb_best(instruments):
    rb = {
        k: v["mean_log_acct_risk_budget"]
        for k, v in instruments.items()
        if v["mean_log_acct_risk_budget"] is not None
    }
    return max(rb, key=rb.get) if rb and max(rb.values()) > 0 else "cash"


def instrument_sweep():
    base = ThesisWorld()
    out = []
    p_market = base.market_p()
    smiles = {}
    for timing in ((0.25, 0.75), (0.5, 2.0)):
        for T in (0.5, 1.0, 2.0):
            wm = replace(base, tau_lo=timing[0], tau_hi=timing[1])
            smiles[(timing, T)] = {
                "variance_matched_vol": fair_implied_vol(wm, T),
                "model_iv": {f"{int(K)}{kind[0]}": model_fair_iv(wm, T, K, kind) for K, kind in STRIKES},
            }
    for p in (round(p_market, 4), 0.5, 0.6, 0.7):
        for timing in ((0.25, 0.75), (0.5, 2.0)):
            for T in (0.5, 1.0, 2.0):
                w = replace(base, p_right=p, tau_lo=timing[0], tau_hi=timing[1])
                sm = smiles[(timing, T)]
                flat = sm["variance_matched_vol"]
                for iv_ratio in (0.9, 1.0, 1.2, 1.5):
                    ivs = {k: v * iv_ratio for k, v in sm["model_iv"].items()}

                    def vol_at(K, kind, ivs=ivs):
                        return ivs[f"{int(K)}{kind[0]}"]

                    res, diag = evaluate_instruments(w, T, vol_at, Costs(), alloc=0.05, n=N)
                    res_flat, _ = evaluate_instruments(w, T, flat * iv_ratio, Costs(), alloc=0.05, n=N)
                    row = {
                        "p_right": p,
                        "catalyst_window": list(timing),
                        "expiry": T,
                        "iv_ratio_to_fair": iv_ratio,
                        "implied_vol_by_strike": {k: round(v, 4) for k, v in ivs.items()},
                        "diag": diag,
                        "instruments": {
                            k: {
                                "mean_ret": v.mean_ret,
                                "median_ret": v.median_ret,
                                "p_loss": v.p_loss,
                                "p_lose_90pct": v.p_lose_90pct,
                                "cvar5": v.cvar5,
                                "mean_log_acct_5pct": v.mean_log_account,
                                "risk_budget_alloc": v.extra.get("risk_budget_alloc"),
                                "mean_log_acct_risk_budget": v.extra.get("mean_log_account_risk_budget"),
                            }
                            for k, v in res.items()
                        },
                    }
                    row["best_at_equal_tail_risk"] = _rb_best(row["instruments"])
                    row["best_with_flat_variance_matched_iv"] = _rb_best(
                        {
                            k: {"mean_log_acct_risk_budget": v.extra.get("mean_log_account_risk_budget")}
                            for k, v in res_flat.items()
                        }
                    )
                    out.append(row)
    return {
        "world": asdict(base),
        "market_p": p_market,
        "costs": asdict(Costs()),
        "pricing": "revision 2: each strike priced by Black-Scholes at iv_ratio x the model's own "
        "risk-neutral implied "
        "vol for that strike (model_fair_iv: jump at market_p, drift r). "
        "best_with_flat_variance_matched_iv repeats "
        "the revision 1 pricing (one variance-matched vol for every strike) for comparison.",
        "fair_smiles": [{"catalyst_window": list(k[0]), "expiry": k[1], **v} for k, v in smiles.items()],
        "note": "p_right = market_p means no differentiated view. iv_ratio_to_fair = implied vol / "
        "model-fair vol at "
        "the same strike; below 1 the option is cheap, which is a volatility view, not a stock view.",
        "rows": out,
    }


def straddle_table():
    rows = []
    for tail in (None, 4.0):
        for hs in (0.02, 0.05, 0.10):
            for ratio in (0.8, 0.9, 1.0, 1.1, 1.2, 1.5):
                r = straddle_edge(0.06, 0.06 * ratio, half_spread_pct=hs, tail_df=tail, n=200_000)
                rows.append({"tail_df": tail, "half_spread_pct": hs, "forecast_to_implied": ratio, **r})
    return {"note": "implied move 6% of spot (straddle mid); breakeven ratio = (1+h)/(1-h)", "rows": rows}


def short_put_cases():
    # Total annual vol including the default jump component (p=2%/month, mean -15%, sd 7%):
    # sqrt(0.15^2 + 12 * 0.02 * (0.15^2 + 0.07^2)) = about 0.1705. IV at that level sells no
    # premium beyond the variance actually delivered (ignoring skew), so it is the "fair" case.
    # Revision 2: that variance-matched vol overprices the one-month ATM put in this jump model.
    # The model-consistent fair put (Monte Carlo, drift r, same jump law) has an implied vol of
    # about 16.0%; "iv_model_fair" uses it. The variance-matched case is kept, relabelled.
    fair_total = math.sqrt(0.15**2 + 12 * 0.02 * (0.15**2 + 0.07**2))
    fair = jump_index_put_price()
    cases = {
        "base_iv18_rv15": {},
        "iv_equals_diffusion_vol_15": {"implied_vol": 0.15, "realized_vol": 0.15},
        "iv_model_fair": {"implied_vol": fair["implied_vol"], "realized_vol": 0.15},
        "iv_variance_matched_overpriced": {"implied_vol": fair_total, "realized_vol": 0.15},
        "iv20_rv15": {"implied_vol": 0.20, "realized_vol": 0.15},
        "otm_95_base": {"moneyness": 0.95},
        "no_jumps_base": {"jump_prob_month": 0.0},
    }
    out = {k: short_put_tail(**kw) for k, kw in cases.items()}
    out["fair_put_pricing"] = fair
    out["note"] = (
        "worst_month is the single worst of paths x months (960,000) simulated months; cvar1_month (mean "
        "of the "
        "worst 1%) is the stable tail figure. The index's own worst month in the same run is "
        "index_full.worst_month."
    )
    return out


def experiment_gates():
    """False-pass rates and power for the doc 12 pass marks (revision 1 and revision 2)."""
    from scipy.stats import binom, norm

    def bpass(n, k, p):
        return float(binom.sf(k - 1, n, p))

    rng = np.random.default_rng(20261229)
    e63 = []
    for n in (15, 25, 40):
        for sd in (0.35, 0.5):
            x = rng.normal(0.0, sd, (100_000, n))
            coh = x.mean(1) > 0.03
            h = n // 2
            sel = x[:, :h].mean(1) - x[:, h:].mean(1) > 0.05
            se = sd / math.sqrt(n)
            e63.append(
                {
                    "n_spinoffs": n,
                    "sd_12m_relative": sd,
                    "rev1_false_pass_either": float((coh | sel).mean()),
                    "cohort_se": se,
                    "threshold_for_5pct_false_pass": norm.ppf(0.95) * se,
                    "mde_80pct_power": (norm.ppf(0.95) + norm.ppf(0.8)) * se,
                    "picked_half_diff_se": sd * 2 / math.sqrt(n),
                }
            )
    return {
        "E6_1_rev1": {
            "rule": ">= 18 of 30 cards closer than price-implied (60%)",
            "false_pass_no_skill": bpass(30, 18, 0.5),
            "power_true_0_6": bpass(30, 18, 0.6),
        },
        "E6_1_rev2": {
            "rule": ">= 20 of 30 effective cards (exact one-sided binomial p < 0.05)",
            "false_pass_no_skill": bpass(30, 20, 0.5),
            "power": {str(p): bpass(30, 20, p) for p in (0.6, 0.65, 0.7, 0.75, 0.8)},
            "mde_hit_rate_80pct": next(p / 100 for p in range(50, 100) if bpass(30, 20, p / 100) >= 0.8),
            "abandon_rev1_wrong_stop_if_true_0_6": float(binom.cdf(9, 20, 0.6)),
            "continuous_mde_sd_units_n30": (norm.ppf(0.95) + norm.ppf(0.8)) / math.sqrt(30),
        },
        "E6_2_rev1": {"rule": ">= 65% of >= 8 differing calls", "false_pass_no_skill_n8": bpass(8, 6, 0.5)},
        "E6_2_rev2": {
            "rule": "descriptive below 20 differing calls; at 20, >= 15 correct (p = 0.021)",
            "false_pass_n20": bpass(20, 15, 0.5),
            "power_n20": {str(p): bpass(20, 15, p) for p in (0.7, 0.8)},
            "n8_needs_7_correct_false_pass": bpass(8, 7, 0.5),
        },
        "E6_3": {
            "rule_rev1": "cohort > +3% vs ETFs or picked half > rest by 5%",
            "rows": e63,
            "spinoffs_needed_for_5pct_mde_sd_0_42": math.ceil(
                ((norm.ppf(0.95) + norm.ppf(0.8)) * 0.42 / 0.05) ** 2
            ),
        },
        "E7_2": {
            "rule": "paired per-event log-score difference, name-clustered, one-sided p < 0.05",
            "mde_sd_units": {str(n): (norm.ppf(0.95) + norm.ppf(0.8)) / math.sqrt(n) for n in (40, 80, 120)},
            "superseded": "revision 3: assumes independent events; see E7_2_rev3",
        },
        "E7_2_rev3": e7_2_season_gate(),
    }


def e7_2_season_gate(m=27, reps=40_000, rhos=(0.0, 0.05, 0.1, 0.2)):
    """E7-2 gate when events in one earnings season share a shock (revision 3).

    Paired differences d = a_season + e_event, var(a) = rho, var(e) = 1 - rho (unit total variance),
    no skill (mean 0). rho values are assumptions, not measurements.
    """
    from scipy.stats import nct, norm
    from scipy.stats import t as tdist

    rng = np.random.default_rng(20261230)

    def company_clustered(rho, g=3):
        a = rng.normal(0.0, math.sqrt(rho), (reps, g, 1))
        d = a + rng.normal(0.0, math.sqrt(1.0 - rho), (reps, g, m))
        n = g * m
        mean = d.mean((1, 2))
        cs = (d - mean[:, None, None]).sum(1)
        se = np.sqrt((cs**2).sum(1) / n**2 * m / (m - 1))
        return float((mean / se > tdist.ppf(0.95, m - 1)).mean())

    def season_means(rho, g):
        sm = rng.normal(0.0, math.sqrt(rho), (reps, g)) + rng.normal(0.0, math.sqrt((1 - rho) / m), (reps, g))
        tt = sm.mean(1) / (sm.std(1, ddof=1) / math.sqrt(g))
        return float((tt > tdist.ppf(0.95, g - 1)).mean())

    def sd_season(rho):
        return math.sqrt(rho + (1.0 - rho) / m)

    def mde(g, rho, power=0.8):
        s, c, lo, hi = sd_season(rho), tdist.ppf(0.95, g - 1), 0.0, 5.0
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if nct.sf(c, g - 1, mid / s * math.sqrt(g)) >= power else (mid, hi)
        return hi

    def power(g, rho, delta):
        return float(nct.sf(tdist.ppf(0.95, g - 1), g - 1, delta / sd_season(rho) * math.sqrt(g)))

    return {
        "model": f"{m} companies per season, unit-variance paired differences, shared season shock rho",
        "rev2_company_clustered_81_events_false_pass": {str(r): company_clustered(r) for r in rhos},
        "rev3_rule": "mean of season means > 0, one-sided t-test across seasons (df = G - 1), G = 12",
        "rev3_false_pass": {str(g): {str(r): season_means(r, g) for r in rhos} for g in (4, 8, 12)},
        "rev3_mde_sd_units": {str(g): {str(r): mde(g, r) for r in rhos} for g in (4, 8, 12, 16)},
        "rev3_power_at_0_28sd_g12": {str(r): power(12, r, 0.28) for r in rhos},
        "rev3_futility_g8_wrong_stop_at_mde12": {
            str(r): float(norm.cdf(-mde(12, r) * math.sqrt(8) / sd_season(r))) for r in rhos
        },
    }


def instrument_claim_counts(sweep):
    """Counts behind the doc 08 / doc 11 / memo instrument sentences (risk-budget log growth)."""
    k = "mean_log_acct_risk_budget"
    out = {}
    for ratio in (0.9, 1.0, 1.2, 1.5):
        for view in ("no_view", "view"):
            rows = [
                r
                for r in sweep["rows"]
                if r["iv_ratio_to_fair"] == ratio and ((r["p_right"] == 0.4167) == (view == "no_view"))
            ]
            best, call_beats_stock, cells = {}, [], []
            for r in rows:
                v = {n: x[k] for n, x in r["instruments"].items() if x.get(k) is not None}
                b = max(v, key=v.get)
                best[b] = best.get(b, 0) + 1
                calls = [n for n in v if n.startswith("call") and v[n] > v["stock"]]
                if calls:
                    call_beats_stock.append(1)
                    cells.append(
                        {
                            "p": r["p_right"],
                            "window": r["catalyst_window"],
                            "expiry": r["expiry"],
                            "calls": calls,
                        }
                    )
            out[f"ratio_{ratio}_{view}"] = {
                "cells": len(rows),
                "best_instrument_counts": best,
                "cells_where_a_call_beats_stock": len(call_beats_stock),
                "those_cells": cells if ratio == 1.0 and view == "no_view" else None,
            }
    return out


def contract_feasibility():
    accounts = (5_000, 10_000, 25_000, 50_000, 100_000)
    prices = (20, 50, 150, 400, 900)
    rows = []
    for a in accounts:
        for s in prices:
            notional = 100 * s
            atm_call_1y = float(bs_price(s, s, 1.0, 0.04, 0.35)) * 100
            rows.append(
                {
                    "account": a,
                    "underlying_price": s,
                    "contract_notional": notional,
                    "csp_collateral_pct_account": notional / a,
                    "one_atm_1y_call_premium_pct_account_iv35": atm_call_1y / a,
                    "contracts_for_5pct_premium_budget": math.floor(0.05 * a / atm_call_1y),
                }
            )
    return {
        "note": "illustrative prices; XSP = SPX/10, so at SPX 6,000 one XSP contract is $60,000 notional",
        "rows": rows,
    }


def embedded_leverage():
    rows = []
    for iv in (0.2, 0.35, 0.6):
        for T in (0.25, 1.0, 2.0):
            c = float(bs_price(100, 100, T, 0.04, iv))
            p = float(bs_price(100, 100, T, 0.04, iv, kind="put"))
            d = float(bs_delta(100, 100, T, 0.04, iv))
            rows.append(
                {
                    "iv": iv,
                    "T": T,
                    "atm_call_pct_spot": c / 100,
                    "atm_put_pct_spot": p / 100,
                    "call_delta": d,
                    "embedded_leverage": d * 100 / c,
                    "time_value_per_year_pct_spot": (c - (100 - 100 * math.exp(-0.04 * T))) / 100 / T,
                }
            )
    return {
        "note": "call = stock + put - PV(K): the time value above carry is the put (insurance) bought",
        "rows": rows,
    }


def spread_drag():
    rows = []
    for prem in (0.5, 1.0, 2.0, 5.0, 10.0):
        for half in (0.025, 0.05, 0.10):
            rows.append(
                {
                    "premium": prem,
                    "half_spread_dollars": half,
                    "round_trip_pct_of_premium": 2 * half / prem,
                    "with_commissions_pct": (2 * half + 2 * 0.0065) / prem,
                }
            )
    return {"note": "commission $0.65 per contract = $0.0065 per share each way", "rows": rows}


def main():
    res = {
        "generated": "2026-12-29",
        "revision": 3,
        "status": "illustrative calculations on stated assumptions; not market estimates",
        "reverse_dcf": reverse_dcf_table(),
        "instrument_sweep": instrument_sweep(),
        "straddle": straddle_table(),
        "short_put": short_put_cases(),
        "contract_feasibility": contract_feasibility(),
        "embedded_leverage": embedded_leverage(),
        "spread_drag": spread_drag(),
        "experiment_gates": experiment_gates(),
    }
    res["instrument_claim_counts"] = instrument_claim_counts(res["instrument_sweep"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(dumps_strict(res, indent=1))
    print("wrote", OUT.relative_to(OUT.parents[3]))


if __name__ == "__main__":
    main()
