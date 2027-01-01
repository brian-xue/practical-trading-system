"""Follow-up studies to the main sizing comparison (protocol section "Follow-up studies").

python scripts/ps_followups.py window wrong_corr leverage exposure events accounts ai costs concentration
"""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np  # noqa: E402
from scipy import stats  # noqa: E402

from pts.research.position_sizing import ai_sizing, engine, envs, policies, small_account, summary, theory  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "docs/position_sizing/results"
SEED = 730000
IX = summary.IX
WORKERS = 4


def _map(fn, jobs):
    with ProcessPoolExecutor(WORKERS) as ex:
        return list(ex.map(fn, jobs))


# ---- 1. estimation window against change in the mean (one basket of stocks)
def _window(args):
    kind, size, seed = args
    rng = np.random.default_rng([SEED, seed])
    P, hist, ev, s = 4000, 480, 240, 0.16
    M = hist + ev
    mu = np.full((P, M), 0.05)
    if kind == "drift":
        mu = 0.05 + np.cumsum(rng.standard_normal((P, M)) * size / np.sqrt(12), 1)
        mu += 0.05 - mu[:, [hist]]  # start the evaluation at 5% on every path
    elif kind == "break":
        mu[:, hist + 60 :] += size  # a break five years into the evaluation
    r = mu / 12 + s / np.sqrt(12) * rng.standard_normal((P, M))
    c = np.concatenate([np.zeros((P, 1)), np.cumsum(r, 1)], 1)
    t = np.arange(hist, M)
    row = {}
    rules = {f"half Kelly, {y} years": (c[:, t] - c[:, t - 12 * y]) / y for y in (3, 5, 10, 20, 40)}
    for k, m in rules.items():
        f = np.clip(0.5 * m / s**2, 0, 1)
        row[k] = f
    for g in (0.5, 0.75, 1.0):
        row[f"fixed {g:.0%}"] = np.full((P, ev), g)
    row["true mean, half Kelly"] = np.clip(0.5 * mu[:, hist:] / s**2, 0, 1)
    out = {}
    for k, f in row.items():
        g = (f * mu[:, hist:] - 0.5 * f**2 * s**2).mean(1)
        out[k] = {
            "excess_growth": float(g.mean()),
            "p5": float(np.quantile(g, 0.05)),
            "exposure": float(f.mean()),
        }
    return {"change": kind, "size": size, "rules": out}


def window():
    jobs = [
        ("none", 0.0, 0),
        ("drift", 0.01, 1),
        ("drift", 0.02, 2),
        ("drift", 0.04, 3),
        ("break", -0.05, 4),
        ("break", -0.10, 5),
    ]
    return {
        "market_vol": 0.16,
        "start_mean": 0.05,
        "cells": _map(_window, jobs),
        "best_window_years": {str(q): theory.best_window(0.16, q * q)[0] for q in (0.01, 0.02, 0.04)},
    }


# ---- 2. wrong correlations (exact, no simulation)
def wrong_corr():
    n, sharpe, vol = 10, 0.30, 0.30
    rows = []
    for assumed in (0.0, 0.2, 0.4, 0.6, 0.8):
        for true in (0.0, 0.2, 0.4, 0.6, 0.8):
            over = theory.correlation_oversize(n, assumed, true)
            best = n * sharpe**2 / (2 * (1 + (n - 1) * true))
            rows.append(
                {
                    "assumed": assumed,
                    "true": true,
                    "times_kelly": over,
                    "growth_full": best * theory.relative_growth(over),
                    "growth_half": best * theory.relative_growth(over / 2),
                    "growth_best": best,
                    "vol_half": 0.5
                    * n
                    * sharpe
                    / (1 + (n - 1) * assumed)
                    * np.sqrt((1 + (n - 1) * true) / n),
                }
            )
    themes = []
    w = np.full(10, 0.1)
    for rho_in in (0.3, 0.5, 0.7, 0.9):
        c = np.full((10, 10), 0.3)
        c[:6, :6] = rho_in
        np.fill_diagonal(c, 1)
        v = float(np.sqrt(w @ c @ w) * vol)
        themes.append(
            {
                "theme_correlation": rho_in,
                "portfolio_vol": v,
                "theme_risk_share": float(w[:6] @ (c @ w)[:6] / (w @ c @ w)),
            }
        )
    return {"names": n, "sharpe_each": sharpe, "vol_each": vol, "grid": rows, "six_names_one_theme": themes}


# ---- 3. borrowing
LEV_RULES = ["ew", "kelly100", "kelly50", "kelly25", "bayes100", "bayes50", "oracle100", "oracle50"]


def _lev(args):
    gross, i = args
    p = envs.generate(envs.MIXED, SEED + 100 + i, 50)
    t = policies.targets(p, LEV_RULES, gross=gross, cap=0.25 * gross)
    t["ew"] = t["ew"] * gross
    return gross, {k: engine.run(p, v) for k, v in t.items()}


def leverage():
    jobs = [(g, i) for g in (1.0, 1.5, 2.0, 3.0) for i in range(16)]
    got = _map(_lev, jobs)
    out = {}
    for g in (1.0, 1.5, 2.0, 3.0):
        res = {k: np.concatenate([r[k] for x, r in got if x == g]) for k in LEV_RULES}
        ew1 = np.concatenate([r["ew"] for x, r in got if x == 1.0])
        out[f"{g:.1f}"] = {
            k: {
                "median_growth": float(np.median(a[:, IX["log_growth"]])),
                "w_mean": float(a[:, IX["terminal"]].mean()),
                "w_median": float(np.median(a[:, IX["terminal"]])),
                "p_half": float((a[:, IX["min_wealth"]] < 0.5).mean()),
                "p_lose_90": float((a[:, IX["min_wealth"]] < 0.1).mean()),
                "max_dd": float(a[:, IX["max_dd"]].mean()),
                "exposure": float(a[:, IX["exposure"]].mean()),
                "beats_unlevered_ew": float((a[:, IX["log_growth"]] > ew1[:, IX["log_growth"]]).mean()),
            }
            for k, a in res.items()
        }
    return {"paths": 800, "max_gross": out}


# ---- 4. total exposure when the premium is unknown (numerical integration)
def exposure():
    s = 0.17
    prem = np.round(np.arange(-0.02, 0.0801, 0.01), 3)
    z = stats.norm.ppf((np.arange(2001) + 0.5) / 2001)
    out = {"vol": s, "premiums": prem.tolist(), "risk_aversion": {}}

    def ce(f, m, g):
        return np.mean(f * m - 0.5 * g * (f * s) ** 2)

    for g in (1, 2, 4):
        best = np.array([ce(np.clip(m / (g * s * s), 0, 1), m, g) for m in prem])
        rules = {f"fixed {x:.0%}": (lambda m, x=x: np.array([x])) for x in (0, 0.25, 0.5, 0.75, 1.0)}
        for T in (10, 30, 100):
            rules[f"plug-in, {T} years"] = lambda m, T=T, g=g: np.clip(
                (m + s / np.sqrt(T) * z) / (g * s * s), 0, 1
            )
            rules[f"half plug-in, {T} years"] = lambda m, T=T, g=g: np.clip(
                0.5 * (m + s / np.sqrt(T) * z) / (g * s * s), 0, 1
            )

        def bayes(m, T=30, g=g):
            v = s * s / T
            w = policies.PRIOR_SD**2 / (policies.PRIOR_SD**2 + v)
            return np.clip((0.04 + w * (m + np.sqrt(v) * z - 0.04)) / (g * s * s), 0, 1)

        rules["prior 4% and 30 years"] = bayes
        lo, hi = 0.0, 0.06
        rules["halfway between the best for 0% and 6%"] = lambda m, g=g, lo=lo, hi=hi: np.array(
            [0.5 * (np.clip(lo / (g * s * s), 0, 1) + np.clip(hi / (g * s * s), 0, 1))]
        )
        tab = {}
        for k, f in rules.items():
            v = np.array([ce(f(m), m, g) for m in prem])
            inside = (prem >= 0) & (prem <= 0.06)
            tab[k] = {
                "value": v.tolist(),
                "worst_regret_0_6": float((best - v)[inside].max()),
                "mean_regret_0_6": float((best - v)[inside].mean()),
                "exposure_at_4": float(np.mean(f(0.04))),
            }
        out["risk_aversion"][str(g)] = {"best": best.tolist(), "rules": tab}
    return out


# ---- 5. events
def events():
    rng = np.random.default_rng(SEED + 5)
    t4 = rng.standard_t(4, 400_000) / np.sqrt(2)
    grid = []
    for w in (0.05, 0.10, 0.20, 0.30, 0.50):
        for j in (0.04, 0.08, 0.12):
            jump = np.maximum(j * t4, -0.95)
            keep = min(1.0, 0.01 / (w * 1.65 * j))
            grow = {k: float(np.log1p(k * w * jump).mean() * 4) for k in (1.0, keep)}
            cost = 4 * 2 * 0.0005 * w * (1 - keep)
            loss = -w * jump
            k = int(0.01 * len(loss))
            tail = np.sort(loss)[-k:]
            grid.append(
                {
                    "weight": w,
                    "move": j,
                    "kept": keep,
                    "growth_cost_of_full_position": -grow[1.0],
                    "net_gain_from_trimming": grow[keep] - grow[1.0] - cost,
                    "over_budget_full": float((loss > 0.01).mean()),
                    "over_budget_trimmed": float((keep * loss > 0.01).mean()),
                    "es99_full": float(tail.mean()),
                    "es99_trimmed": float(keep * tail.mean()),
                }
            )
    same_day = []
    for names in (1, 2, 4, 6):
        for rho in (0.0, 0.3, 0.6):
            c = np.sqrt(rho) * rng.standard_t(4, (200_000, 1)) / np.sqrt(2)
            e = np.sqrt(1 - rho) * rng.standard_t(4, (200_000, names)) / np.sqrt(2)
            loss = -(0.01 / 1.65 * (c + e)).sum(1)  # each name uses a full 1% budget
            same_day.append(
                {
                    "names": names,
                    "correlation": rho,
                    "loss_1_in_20": float(np.quantile(loss, 0.95)),
                    "loss_1_in_100": float(np.quantile(loss, 0.99)),
                    "over_1pct": float((loss > 0.01).mean()),
                    "shrink_to_hold_1pct": float(min(1, 1 / np.sqrt(names + names * (names - 1) * rho))),
                }
            )
    binary = []
    up, down = 0.60, -0.50  # a yes-or-no decision, such as a regulator's
    for p in (0.45, 0.50, 0.55, 0.60, 0.70):
        f = float(np.clip((p * up + (1 - p) * down) / (up * -down), 0, 1))

        def g(x, q):
            return float(q * np.log1p(x * up) + (1 - q) * np.log1p(x * down))

        binary.append(
            {
                "believed_p": p,
                "full_kelly": f,
                "growth_if_right": g(f, p),
                "growth_if_p_is_10_lower": g(f, p - 0.10),
                "half_kelly_if_10_lower": g(f / 2, p - 0.10),
                "quarter_kelly_if_10_lower": g(f / 4, p - 0.10),
                "loss_if_no_full": f * down,
            }
        )
    gaps = [
        {"weight": w, "gap": x, "portfolio_loss": w * x, "loss_with_10pct_stop_if_no_gap": w * 0.10}
        for w in (0.05, 0.10, 0.20)
        for x in (0.20, 0.40, 0.60)
    ]
    return {
        "budget": 0.01,
        "single": grid,
        "same_day": same_day,
        "binary": binary,
        "stop_orders_and_gaps": gaps,
    }


# ---- 6. small accounts
def accounts():
    rows = [small_account.study(c, n, SEED + 6) for c in small_account.SIZES for n in (5, 10, 20)]
    value = []
    for c in small_account.SIZES:
        value.append(
            {
                "capital": c,
                "quarter_point": 0.0025 * c,
                "cash_drag_2pct": 0.02 * 0.04 * c,
                "cost_ew_monthly_10bp": 0.001 * 0.86 * c,
                "cost_forecast_kelly_10bp": 0.001 * 12.0 * c,
                "monthly_hours_2_at_20_dollars": 480.0,
                "gain_needed_to_pay_480": 480 / c,
            }
        )
    return {"gross": 0.75, "price_median": 120, "whole_shares": rows, "value": value}


# ---- 7. AI and human forecasts
def ai():
    worlds = {}
    for w in ai_sizing.WORLDS:
        res = ai_sizing.simulate(w, SEED + 7)
        worlds[w.name] = {
            k: {
                "gain": float(v[:, 0].mean()),
                "se": float(v[:, 0].std() / np.sqrt(len(v))),
                "p5": float(np.quantile(v[:, 0], 0.05)),
                "largest_weight": float(v[:, 1].mean()),
                "names_dropped": float(v[:, 2].mean()),
            }
            for k, v in res.items()
        }
    many = []
    for m in (1, 2, 5, 10, 20, 50):
        for rho in (0.0, 0.5, 0.8):
            w = ai_sizing.World("x", rho=rho, sources=m)
            believed = ai_sizing.TAU**2 / (ai_sizing.TAU**2 + w.noise**2 / m)
            many.append(
                {
                    "sources": m,
                    "rho": rho,
                    "worth": ai_sizing.true_slope(w),
                    "believed": believed,
                    "oversize": believed / ai_sizing.true_slope(w),
                }
            )
    gate = []
    rng = np.random.default_rng(SEED + 71)
    for slope in (-0.5, 0.0, 1.0):
        w = ai_sizing.World("g", slope=slope, rho=0.8)
        for c in (25, 50, 100, 200, 500, 1000, 2000):
            b, t = ai_sizing.slope_from_history(w, rng, 4000, c)
            gate.append(
                {
                    "skill": slope,
                    "forecasts": c,
                    "passes": float((t > 1.645).mean()),
                    "slope_sd": float(b.std()),
                    "true_slope": ai_sizing.true_slope(w),
                }
            )
    return {
        "paths": 20000,
        "tau": ai_sizing.TAU,
        "idio": ai_sizing.IDIO,
        "worlds": worlds,
        "agreement": many,
        "gate": gate,
    }


def ai_caps():
    """Post hoc: does the name cap, not calibration, hide the harm of overconfidence?"""
    rows = []
    for w in (ai_sizing.WORLDS[1], ai_sizing.WORLDS[2], ai_sizing.WORLDS[4], ai_sizing.WORLDS[5]):
        for cap in (0.15, 0.25, 0.50, 1.00):
            res = ai_sizing.simulate(w, SEED + 72, cap=cap, paths=5000)
            rows.append({"world": w.name, "cap": cap, **{k: float(v[:, 0].mean()) for k, v in res.items()}})
    return {"label": "post hoc", "paths": 5000, "rows": rows}


# ---- 8. trading costs
COST_RULES = ["ew", "voltarget", "erc", "kelly50", "bayes50", "linear_sig", "kelly_sig"]
COST_CALL = ["buyhold", "simple", "cap15", "ddcontrol"]


def _cost(i):
    p = envs.generate(envs.MIXED, SEED + 800 + i, 50)
    t = {**policies.targets(p, COST_RULES), **{k: policies.CALLBACKS[k] for k in COST_CALL}}
    return {
        c: {k: engine.run(p, v, cost_bp=c)[:, IX["log_growth"]] for k, v in t.items()} for c in (0, 5, 20, 50)
    }


def costs():
    got = _map(_cost, range(16))
    out = {}
    for c in (0, 5, 20, 50):
        res = {k: np.concatenate([r[c][k] for r in got]) for k in COST_RULES + COST_CALL}
        out[str(c)] = {
            k: {"growth": float(v.mean()), "vs_ew": summary.paired(v, res["ew"])} for k, v in res.items()
        }
    return {"paths": 800, "cost_bp": out}


# ---- 9. number of holdings
def _conc(args):
    n, i, env = args
    p = envs.generate(env, SEED + 900 + i, 50, hist_years=0, eval_years=20, n=n)
    M = p.n_m
    return (
        env.name,
        n,
        engine.run(p, np.full((50, M, n), 1 / n)),
        engine.run(p, policies.CALLBACKS["buyhold"]),
    )


def concentration():
    es = [envs.MIXED, envs.Env("impairment", impair_rate=0.02)]
    got = _map(_conc, [(n, i, e) for e in es for n in (1, 3, 5, 10, 20, 40) for i in range(16)])
    out = []
    for e in es:
        for n in (1, 3, 5, 10, 20, 40):
            for label, col in (("equal weight", 2), ("buy and hold", 3)):
                a = np.concatenate([r[col] for r in got if r[0] == e.name and r[1] == n])
                w = a[:, IX["terminal"]]
                out.append(
                    {
                        "env": e.name,
                        "names": n,
                        "rule": label,
                        "growth": float(a[:, IX["log_growth"]].mean()),
                        "w_mean": float(w.mean()),
                        "w_median": float(np.median(w)),
                        "w_p5": float(np.quantile(w, 0.05)),
                        "vol": float(a[:, IX["vol"]].mean()),
                        "max_dd": float(a[:, IX["max_dd"]].mean()),
                        "p_loss": float((w < 1).mean()),
                        "p_half": float((a[:, IX["min_wealth"]] < 0.5).mean()),
                    }
                )
    return {"paths": 800, "rows": out}


STUDIES = {
    f.__name__: f
    for f in (window, wrong_corr, leverage, exposure, events, accounts, ai, ai_caps, costs, concentration)
}


def main() -> None:
    global WORKERS
    ap = argparse.ArgumentParser()
    ap.add_argument("studies", nargs="*", default=list(STUDIES))
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    WORKERS = a.workers
    OUT.mkdir(parents=True, exist_ok=True)
    for s in a.studies:
        (OUT / f"followup_{s}.json").write_text(json.dumps(STUDIES[s](), indent=1, default=float) + "\n")
        print(s, flush=True)


if __name__ == "__main__":
    main()
