"""Phase 6/7 analytical calculations (2026-12-29). Illustrative, assumption-driven, no data.

Writes docs/phase6_7/results/p6p7_calcs.json. Every number is a consequence of stated
assumptions, not an estimate from market data. Nothing is fitted to historical returns.

Run: uv run --frozen python scripts/p6p7_calcs.py
"""

from __future__ import annotations

import math
from dataclasses import asdict, replace
from pathlib import Path

from pts.research.options_econ import (
    Costs,
    ThesisWorld,
    bs_delta,
    bs_price,
    evaluate_instruments,
    fair_implied_vol,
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


def instrument_sweep():
    base = ThesisWorld()
    out = []
    p_market = base.market_p()
    for p in (round(p_market, 4), 0.5, 0.6, 0.7):
        for timing in ((0.25, 0.75), (0.5, 2.0)):
            for T in (0.5, 1.0, 2.0):
                w = replace(base, p_right=p, tau_lo=timing[0], tau_hi=timing[1])
                fair = fair_implied_vol(replace(base, tau_lo=timing[0], tau_hi=timing[1]), T)
                for iv_ratio in (0.9, 1.0, 1.2, 1.5):
                    res, diag = evaluate_instruments(w, T, fair * iv_ratio, Costs(), alloc=0.05, n=N)
                    row = {
                        "p_right": p,
                        "catalyst_window": list(timing),
                        "expiry": T,
                        "iv_ratio_to_fair": iv_ratio,
                        "implied_vol": round(fair * iv_ratio, 4),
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
                    rb = {
                        k: v["mean_log_acct_risk_budget"]
                        for k, v in row["instruments"].items()
                        if v["mean_log_acct_risk_budget"] is not None
                    }
                    row["best_at_equal_tail_risk"] = (
                        max(rb, key=rb.get) if rb and max(rb.values()) > 0 else "cash"
                    )
                    out.append(row)
    return {
        "world": asdict(base),
        "market_p": p_market,
        "costs": asdict(Costs()),
        "note": "p_right = market_p means no differentiated view. iv_ratio_to_fair = implied vol / total vol "
        "the jump adds under the market's own probability.",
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
    fair_total = math.sqrt(0.15**2 + 12 * 0.02 * (0.15**2 + 0.07**2))
    cases = {
        "base_iv18_rv15": {},
        "iv_equals_diffusion_vol_15": {"implied_vol": 0.15, "realized_vol": 0.15},
        "iv_equals_total_vol_fair": {"implied_vol": fair_total, "realized_vol": 0.15},
        "iv20_rv15": {"implied_vol": 0.20, "realized_vol": 0.15},
        "otm_95_base": {"moneyness": 0.95},
        "no_jumps_base": {"jump_prob_month": 0.0},
    }
    return {k: short_put_tail(**kw) for k, kw in cases.items()}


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
        "status": "illustrative calculations on stated assumptions; not market estimates",
        "reverse_dcf": reverse_dcf_table(),
        "instrument_sweep": instrument_sweep(),
        "straddle": straddle_table(),
        "short_put": short_put_cases(),
        "contract_feasibility": contract_feasibility(),
        "embedded_leverage": embedded_leverage(),
        "spread_drag": spread_drag(),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(dumps_strict(res, indent=1))
    print("wrote", OUT.relative_to(OUT.parents[3]))


if __name__ == "__main__":
    main()
