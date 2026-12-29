"""Phase 6/7 revision 4 calculations (2026-12-29). Illustrative, assumption-driven, synthetic.

Writes docs/phase6_7/results/p6p7_rev4.json. The revision 3 results (p6p7_calcs.json) and the
script that wrote them (scripts/p6p7_calcs.py) are left unchanged, so every earlier number stays
reproducible.

Sections:

* ``reproduction``: the independent review's findings, recomputed with this project's own code
  (not the reviewer's script, and no reviewer number is typed in here).
* ``p0_1_benchmark``: why a 12-month forecast compared with one reverse-DCF path proves nothing,
  the family of growth paths a price is compatible with, and a simulation of the revised E6-1
  business-forecast gate against horizon-matched benchmarks.
* ``p0_2_e7_2``: the revised E7-2 gate under null, mechanical and informative forecasters.
* ``p1_1_contracts``: whole-contract sizing across account sizes, against the continuous results.
* ``p1_2_dependence``: pass rates of the thesis-journal gates when forecasts share drivers, and
  the corrected gates.

Run: uv run --frozen python scripts/p6p7_rev4.py [--quick]
"""

from __future__ import annotations

import argparse
import math
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.optimize import brentq
from scipy.stats import binom, norm

from pts.research.e72_gate import Forecaster, World, simulate
from pts.research.options_econ import (
    Costs,
    ThesisWorld,
    bs_price,
    evaluate_instruments,
    model_fair_iv,
)
from pts.strict_json import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "phase6_7" / "results" / "p6p7_rev4.json"
OUT_QUICK = Path(tempfile.gettempdir()) / "p6p7_rev4_quick.json"
REV3 = ROOT / "docs" / "phase6_7" / "results" / "p6p7_calcs.json"
ACCOUNTS = (5_000, 10_000, 25_000, 50_000, 100_000)


# --------------------------------------------------------------------------- valuation helpers


def dcf_multiple_path(growths, r: float, g_term: float = 0.025) -> float:
    """Value / current FCF for a list of yearly FCF growth rates, then ``g_term`` forever."""
    pv, f = 0.0, 1.0
    for t, g in enumerate(growths, start=1):
        f *= 1.0 + g
        pv += f / (1.0 + r) ** t
    n = len(growths)
    return pv + f * (1.0 + g_term) / (r - g_term) / (1.0 + r) ** n


def later_growth_for(g1: float, multiple: float, r: float, g_term: float = 0.025, years: int = 10) -> float:
    """Constant growth in years 2..years that makes the value equal ``multiple`` given year-1 ``g1``."""

    def f(g):
        return dcf_multiple_path([g1] + [g] * (years - 1), r, g_term) - multiple

    return brentq(f, -0.5, 1.5)


def fade_start_for(multiple: float, r: float, g_term: float = 0.025, years: int = 10) -> float:
    """Year-1 growth of a path that fades linearly to ``g_term`` by year ``years``."""

    def path(g0):
        return [g0 + (g_term - g0) * (t / (years - 1)) for t in range(years)]

    return brentq(lambda g: dcf_multiple_path(path(g), r, g_term) - multiple, -0.5, 2.0)


def constant_growth_for(multiple: float, r: float, g_term: float = 0.025, years: int = 10) -> float:
    return brentq(lambda g: dcf_multiple_path([g] * years, r, g_term) - multiple, -0.5, 1.5)


# --------------------------------------------------------------------------- reproduction


def reproduce_valuation():
    m, r, gt = 40.0, 0.09, 0.025
    g = constant_growth_for(m, r, gt)
    rows = [{"year1": round(g, 4), "years2_10": round(g, 4), "multiple": dcf_multiple_path([g] * 10, r, gt)}]
    for g1 in (0.0, 0.30):
        g2 = later_growth_for(g1, m, r, gt)
        rows.append(
            {"year1": g1, "years2_10": round(g2, 4), "multiple": dcf_multiple_path([g1] + [g2] * 9, r, gt)}
        )
    return {"assumptions": {"price_to_fcf": m, "discount": r, "terminal_growth": gt}, "paths": rows}


def betabin_pmf(m: int, p: float, rho: float) -> np.ndarray:
    """Hits among ``m`` exchangeable forecasts with hit rate ``p`` and pairwise correlation ``rho``."""
    k = np.arange(m + 1)
    if rho <= 0:
        return binom.pmf(k, m, p)
    from scipy.special import betaln, gammaln

    s = 1.0 / rho - 1.0
    a, b = p * s, (1 - p) * s
    logc = gammaln(m + 1) - gammaln(k + 1) - gammaln(m - k + 1)
    return np.exp(logc + betaln(k + a, m - k + b) - betaln(a, b))


def clustered_pmf(sizes, p: float, rho: float) -> np.ndarray:
    pmf = np.array([1.0])
    for m in sizes:
        pmf = np.convolve(pmf, betabin_pmf(m, p, rho))
    return pmf


def pass_prob(sizes, p: float, rho: float, threshold: int) -> float:
    return float(clustered_pmf(sizes, p, rho)[threshold:].sum())


def simulate_clustered_pass(sizes, p, rho, threshold, reps, rng):
    """Monte Carlo check of ``pass_prob`` (hit rate per driver drawn from a beta)."""
    hits = np.zeros(reps)
    for m in sizes:
        if rho > 0:
            s = 1 / rho - 1
            q = rng.beta(p * s, (1 - p) * s, reps)
        else:
            q = np.full(reps, p)
        hits += rng.binomial(m, q)
    return float((hits >= threshold).mean())


def reproduce_dependence(reps: int):
    rng = np.random.default_rng(20261229)
    out = {"independent_30_at_20": pass_prob([1] * 30, 0.5, 0.0, 20), "cases": []}
    for drivers, per in ((10, 3), (6, 5), (3, 10)):
        for rho in (0.1, 0.2):
            sizes = [per] * drivers
            out["cases"].append(
                {
                    "drivers": drivers,
                    "per_driver": per,
                    "rho": rho,
                    "exact": pass_prob(sizes, 0.5, rho, 20),
                    "monte_carlo": simulate_clustered_pass(sizes, 0.5, rho, 20, reps, rng),
                }
            )
    return out


def reproduce_e7_2(reps: int):
    rows = []
    for c0, c in ((0.8, 0.8), (0.8, 0.85), (0.85, 0.8), (0.9, 0.9), (1.0, 0.8)):
        r = simulate(World(c0=c0), Forecaster("fixed", c=c), reps=reps, burn=0, seed=7)
        rows.append({"true_ratio": c0, "fixed_forecast_ratio": c, **r})
    return {
        "note": "t4 moves, 12 scored seasons x 27 names, no season or name effects, no burn-in",
        "rows": rows,
    }


def _rev3_otm_call_cells():
    import json

    d = json.loads(REV3.read_text())
    cells = []
    for row in d["instrument_sweep"]["rows"]:
        if row["p_right"] >= 0.5 and row["iv_ratio_to_fair"] == 1.0:
            if row["best_at_equal_tail_risk"] == "call_otm_120":
                cells.append(row)
    return cells


def reproduce_contracts():
    """One 120-strike call vs the revision 3 continuous risk-budget allocation, per account."""
    cells = _rev3_otm_call_cells()
    costs = Costs()
    out = {"cells": len(cells), "executable_by_account": {}}
    detail = []
    for row in cells:
        iv = row["implied_vol_by_strike"]["120c"]
        T = row["expiry"]
        mid = float(bs_price(100.0, 120.0, T, 0.04, iv))
        one = (mid * (1 + costs.option_half_spread_pct) + costs.commission_per_contract / 100) * 100
        frac = row["instruments"]["call_otm_120"]["risk_budget_alloc"]
        detail.append(
            {"expiry": T, "p_right": row["p_right"], "one_contract_cost": one, "allowed_frac": frac}
        )
    for a in ACCOUNTS:
        out["executable_by_account"][str(a)] = sum(
            d["one_contract_cost"] <= d["allowed_frac"] * a for d in detail
        )
    out["min_account_needed"] = sorted(round(d["one_contract_cost"] / d["allowed_frac"]) for d in detail)
    return out


# --------------------------------------------------------------------------- P0.1


def rdcf_family():
    rows = []
    for m in (20.0, 40.0):
        for r in (0.08, 0.09, 0.10):
            for gt in (0.02, 0.025, 0.03):
                rec = {
                    "price_to_fcf": m,
                    "discount": r,
                    "terminal_growth": gt,
                    "constant_10y": constant_growth_for(m, r, gt),
                    "linear_fade_start": fade_start_for(m, r, gt),
                }
                for g1 in (-0.10, 0.0, 0.10, 0.20, 0.30):
                    rec[f"later_if_year1_{round(g1 * 100)}"] = later_growth_for(g1, m, r, gt)
                rows.append(rec)
    # sensitivity: value change per 1 point of year-1 growth with the later path fixed
    g = constant_growth_for(40.0, 0.09, 0.025)
    base = dcf_multiple_path([g] * 10, 0.09)
    bump = dcf_multiple_path([g + 0.01] + [g] * 9, 0.09)
    later = dcf_multiple_path([g] + [g + 0.01] * 9, 0.09)
    return {
        "rows": rows,
        "value_change_pct_per_point_year1": (bump / base - 1) * 100,
        "value_change_pct_per_point_years2_10": (later / base - 1) * 100,
        "constant_10y_range_at_40x_over_assumptions": [
            min(r["constant_10y"] for r in rows if r["price_to_fcf"] == 40.0),
            max(r["constant_10y"] for r in rows if r["price_to_fcf"] == 40.0),
        ],
        "linear_fade_start_range_at_40x_over_assumptions": [
            min(r["linear_fade_start"] for r in rows if r["price_to_fcf"] == 40.0),
            max(r["linear_fade_start"] for r in rows if r["price_to_fcf"] == 40.0),
        ],
    }


def benchmark_simulation(reps: int):
    """Revision 3 E6-1 comparison vs the revision 4 horizon-matched gate, on synthetic companies.

    Per company: actual next-year growth a = c + beat + e, with c the consensus, a positive average
    beat (companies usually report above consensus) and noise e. Guidance sits below consensus.
    The reverse-DCF 'implied' number is the constant 10-year growth of the price, which mixes
    near and far years. Forecasters: consensus itself, consensus + the average beat (mechanical),
    and an informed forecaster that sees part of e.
    """
    rng = np.random.default_rng(61)
    n, gate = 30, 20
    res = {}
    beat, sd_e, sd_gap = 0.02, 0.06, 0.06
    for name in ("consensus", "consensus_plus_avg_beat", "informed_q25", "informed_q50"):
        p_rev3 = p_rev4 = 0
        for _ in range(reps):
            c = rng.normal(0.10, 0.06, n)
            e = rng.normal(0, sd_e, n)
            a = c + beat + e
            implied = c + rng.normal(0.03, sd_gap, n)  # long-run path: not a 12-month forecast
            past_beat = beat + rng.normal(0, 0.01, n)  # trailing 8-quarter average surprise
            bench_adj = c + past_beat
            guidance = c - 0.01
            if name == "consensus":
                f = c
            elif name == "consensus_plus_avg_beat":
                f = c + beat
            else:
                q = 0.25 if name.endswith("25") else 0.5
                f = c + beat + q * e + rng.normal(0, sd_e * math.sqrt(q * (1 - q)), n)
            ae = np.abs(f - a)
            p_rev3 += int((ae < np.abs(implied - a)).sum() >= gate)
            benches = [c, bench_adj, guidance]
            best = min(benches, key=lambda b: np.abs(b - a).sum())  # ex post best of the set
            p_rev4 += int((ae < np.abs(best - a)).sum() >= gate)
        res[name] = {"rev3_vs_reverse_dcf_pass": p_rev3 / reps, "rev4_vs_best_benchmark_pass": p_rev4 / reps}
    return {
        "assumptions": {
            "beat_mean": beat,
            "noise_sd": sd_e,
            "implied_minus_consensus_mean_sd": [0.03, sd_gap],
            "forecasts": n,
            "gate": gate,
        },
        "results": res,
    }


# --------------------------------------------------------------------------- P0.2


def _seed(label: str) -> int:
    import zlib

    return zlib.crc32(label.encode())


def e7_2_scenarios(reps: int):
    scen = []

    def add(label, world, fc, cls, scored=12, names=27):
        r = simulate(
            world, fc, reps=reps, scored=scored, names=names, seed=_seed(f"{label}|{scored}|{names}")
        )
        scen.append({"label": label, "class": cls, "names": names, **r})

    base = World(c0=0.85, sd_a=0.10, phi=0.0, sd_b=0.08)
    add("raw implied, VRP 0.85", base, Forecaster("raw"), "null")
    for c in (0.8, 0.85, 0.9):
        add(f"fixed haircut {c}, truth 0.85", base, Forecaster("fixed", c=c), "mechanical")
    add("rolling common haircut", base, Forecaster("rolling"), "mechanical")
    add("name rolling k=2 (not in benchmark set)", base, Forecaster("name_rolling", k=2.0), "mechanical")
    add("blend w=0.6 haircut 0.9", base, Forecaster("blend", w=0.6, c=0.9), "mechanical")
    add("oracle season level", base, Forecaster("oracle_season"), "level only")
    add("fixed 0.8, heavy tails t3", replace(base, nu=3.0), Forecaster("fixed", c=0.8), "mechanical")
    add("fixed 0.8, normal moves", replace(base, nu=math.inf), Forecaster("fixed", c=0.8), "mechanical")
    add(
        "fixed 0.8, persistent season error phi 0.8",
        replace(base, sd_a=0.2, phi=0.8),
        Forecaster("fixed", c=0.8),
        "mechanical",
    )
    add(
        "name rolling k=2, large name effects",
        replace(base, sd_b=0.25),
        Forecaster("name_rolling", k=2.0),
        "mechanical",
    )
    add(
        "oracle name effect (company-specific)",
        replace(base, sd_b=0.25),
        Forecaster("oracle_name"),
        "company",
    )
    for tau in (0.2, 0.3, 0.4):
        for q in (0.25, 0.5):
            for G in (12, 16, 20):
                add(
                    f"informative tau {tau} q {q}",
                    replace(base, tau=tau),
                    Forecaster("informative", q=q),
                    "event",
                    scored=G,
                )
    for G in (12, 16):
        add(
            "informative tau 0.3 q 0.5, 50 names",
            replace(base, tau=0.3),
            Forecaster("informative", q=0.5),
            "event",
            G,
            50,
        )
    add(
        "informative tau 0.3 q 0.5, t3 tails",
        replace(base, tau=0.3, nu=3.0),
        Forecaster("informative", q=0.5),
        "event",
    )
    return scen


# --------------------------------------------------------------------------- P1.1


STRIKES = ((100.0, "call"), (120.0, "call"), (130.0, "call"), (90.0, "put"))


def _cvar5(ret):
    q = np.quantile(ret, 0.05)
    return float(ret[ret <= q].mean())


def integer_sizing(n_paths: int, budgets=(0.01, 0.025)):
    """Rerun the revision 3 instrument sweep at whole units for each account size."""
    base = ThesisWorld()
    p_market = base.market_p()
    smiles = {}
    for timing in ((0.25, 0.75), (0.5, 2.0)):
        for T in (0.5, 1.0, 2.0):
            wm = replace(base, tau_lo=timing[0], tau_hi=timing[1])
            smiles[(timing, T)] = {f"{int(K)}{k[0]}": model_fair_iv(wm, T, K, k) for K, k in STRIKES}
    cells = []
    for S0 in (25.0, 50.0, 100.0, 200.0):
        for p in (round(p_market, 4), 0.5, 0.6, 0.7):
            for timing in ((0.25, 0.75), (0.5, 2.0)):
                for T in (0.5, 1.0, 2.0):
                    for iv_ratio in (0.9, 1.0, 1.2, 1.5) if S0 == 100.0 else (1.0,):
                        w = replace(base, p_right=p, tau_lo=timing[0], tau_hi=timing[1])
                        ivs = {k: v * iv_ratio for k, v in smiles[(timing, T)].items()}

                        def vol_at(K, kind, ivs=ivs, S0=S0):
                            return ivs[f"{round(K / S0 * 100)}{kind[0]}"]

                        paths = {}
                        evaluate_instruments(w, T, vol_at, Costs(), alloc=0.05, n=n_paths, S0=S0, paths=paths)
                        cells.append(((S0, p, timing, T, iv_ratio), paths))
    out = {}
    for budget in budgets:
        rows = []
        for key, paths in cells:
            S0, p, timing, T, iv_ratio = key
            cont = {}
            info = {}
            for name, d in paths.items():
                ret = d["ret"]
                cv = _cvar5(ret)
                a = min(1.0, budget / abs(cv)) if cv < 0 else 1.0
                cont[name] = float(np.log(np.maximum(1 + a * ret, 1e-12)).mean())
                info[name] = (a, d["unit_cost"], ret)
            cbest = max(cont, key=cont.get)
            if cont[cbest] <= 0:
                cbest = "cash"
            row = {
                "S0": S0,
                "p_right": p,
                "window": list(timing),
                "expiry": T,
                "iv_ratio": iv_ratio,
                "continuous_best": cbest,
                "continuous_best_mlg": max(cont[cbest], 0.0) if cbest != "cash" else 0.0,
                "by_account": {},
            }
            for A in ACCOUNTS:
                ex = {}
                units = {}
                for name, (a, uc, ret) in info.items():
                    nunit = math.floor(min(a, 1.0) * A / uc + 1e-9)
                    units[name] = nunit
                    if nunit >= 1:
                        f = nunit * uc / A
                        ex[name] = float(np.log(np.maximum(1 + f * ret, 1e-12)).mean())
                ebest = max(ex, key=ex.get) if ex else "cash"
                if not ex or ex[ebest] <= 0:
                    ebest = "cash"
                row["by_account"][str(A)] = {
                    "best": ebest,
                    "mlg": ex.get(ebest, 0.0) if ebest != "cash" else 0.0,
                    "units_of_continuous_best": units.get(cbest),
                    "continuous_best_executable": cbest == "cash" or units.get(cbest, 0) >= 1,
                }
            rows.append(row)
        out[str(budget)] = {"rows": rows, "summary": _sizing_summary(rows)}
    return out


def _sizing_summary(rows):
    opt = {"call_atm", "call_otm_120", "call_spread_100_130", "protective_put_90", "collar_90_120"}
    s = {}
    for A in ACCOUNTS:
        k = str(A)
        sub = [r for r in rows if r["S0"] == 100.0]
        opt_best = [r for r in sub if r["continuous_best"] in opt]
        s[k] = {
            "cells_S0_100": len(sub),
            "continuous_best_is_option": len(opt_best),
            "of_those_executable": sum(r["by_account"][k]["continuous_best_executable"] for r in opt_best),
            "executable_best_is_option": sum(r["by_account"][k]["best"] in opt for r in sub),
            "executable_best_is_cash": sum(r["by_account"][k]["best"] == "cash" for r in sub),
            "best_changed": sum(r["by_account"][k]["best"] != r["continuous_best"] for r in sub),
            "mean_mlg_loss_vs_continuous": float(
                np.mean([r["continuous_best_mlg"] - r["by_account"][k]["mlg"] for r in sub])
            ),
            "otm_call_cells_executable_by_S0": {
                str(S0): [
                    sum(
                        r["by_account"][k]["continuous_best_executable"]
                        for r in rows
                        if r["S0"] == S0 and r["continuous_best"] == "call_otm_120"
                    ),
                    sum(1 for r in rows if r["S0"] == S0 and r["continuous_best"] == "call_otm_120"),
                ]
                for S0 in (25.0, 50.0, 100.0, 200.0)
            },
        }
    return s


# --------------------------------------------------------------------------- P1.2


def smallest_threshold(sizes, p0, rho, alpha=0.05):
    n = sum(sizes)
    pmf = clustered_pmf(sizes, p0, rho)
    tail = np.cumsum(pmf[::-1])[::-1]
    for t in range(n + 1):
        if tail[t] <= alpha:
            return t, float(tail[t])
    return None, 0.0


def dependence_study():
    structures = {
        "independent 30": [1] * 30,
        "10 drivers x 3": [3] * 10,
        "6 drivers x 5": [5] * 6,
        "3 drivers x 10": [10] * 3,
        "cap 3 per driver, 12 drivers (36 cards)": [3] * 12,
    }
    rows = []
    for label, sizes in structures.items():
        n = sum(sizes)
        m = max(sizes)
        for rho in (0.0, 0.1, 0.2, 0.3):
            thr, fp = smallest_threshold(sizes, 0.5, rho)
            row = {
                "structure": label,
                "n": n,
                "rho": rho,
                "design_effect": 1 + (m - 1) * rho,
                "n_effective": n / (1 + (m - 1) * rho),
                "pass_at_two_thirds": pass_prob(sizes, 0.5, rho, math.ceil(2 * n / 3)),
                "threshold_for_5pct": thr,
                "threshold_share": thr / n if thr is not None else None,
                "false_pass_at_threshold": fp,
            }
            for p1 in (0.6, 0.7, 0.75, 0.8):
                row[f"power_p{int(p1 * 100)}"] = pass_prob(sizes, p1, rho, thr) if thr is not None else 0.0
            rows.append(row)
    # driver-level sign test: a driver 'wins' if a majority of its cards hit; n = number of drivers
    sign = []
    for d in (6, 8, 10, 12, 15):
        thr = int(binom.isf(0.05, d, 0.5)) + 1
        while binom.sf(thr - 1, d, 0.5) > 0.05:
            thr += 1
        sign.append({"drivers": d, "wins_needed": thr, "false_pass": float(binom.sf(thr - 1, d, 0.5))})
    # E6-2 (20 calls, gate 15/20) and E6-1 interim (stop at <= 9/20)
    e62 = []
    for label, sizes in (
        ("independent 20", [1] * 20),
        ("5 drivers x 4", [4] * 5),
        ("4 drivers x 5", [5] * 4),
    ):
        for rho in (0.0, 0.1, 0.2):
            e62.append({"structure": label, "rho": rho, "pass_15_of_20": pass_prob(sizes, 0.5, rho, 15)})
    # smallest true hit rate detectable with 80% power, cap-3 design, rho 0.2 worst case
    sizes = [3] * 12
    thr, _ = smallest_threshold(sizes, 0.5, 0.2)
    mde = brentq(lambda p: pass_prob(sizes, p, 0.2, thr) - 0.8, 0.5001, 0.999)
    return {
        "rows": rows,
        "driver_sign_test": sign,
        "e6_2": e62,
        "cap3_12_drivers_rho0.2": {"threshold": thr, "hit_rate_for_80pct_power": mde},
        "normal_approx_note": "n_eff = n / (1 + (m - 1) rho) for equal clusters of size m",
        "z_check_two_thirds_at_n_eff_10": float(norm.sf((20 / 30 - 0.5) / math.sqrt(0.25 / 10))),
    }


# --------------------------------------------------------------------------- main


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="small replication counts, for a smoke run")
    args = ap.parse_args()
    q = args.quick
    res = {
        "generated": "2026-12-29",
        "revision": 4,
        "status": "synthetic stress tests on stated assumptions; not market estimates",
        "reproduction": {
            "valuation": reproduce_valuation(),
            "dependence": reproduce_dependence(20_000 if q else 200_000),
            "e7_2_rev3_rule": reproduce_e7_2(2_000 if q else 40_000),
            "contracts": reproduce_contracts(),
        },
        "p0_1_benchmark": {
            "reverse_dcf_family": rdcf_family(),
            "gate_simulation": benchmark_simulation(500 if q else 20_000),
        },
        "p0_2_e7_2": e7_2_scenarios(1_000 if q else 10_000),
        "p1_1_contracts": integer_sizing(5_000 if q else 40_000),
        "p1_2_dependence": dependence_study(),
    }
    out = OUT_QUICK if q else OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps_strict(res, indent=1))
    print("wrote", out)


if __name__ == "__main__":
    main()
