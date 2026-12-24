"""Phase 4 constructed demonstrations (synthetic; not empirical evidence).

Each demo is a small, deterministic numerical example that tests a common intuition about
dynamic trading. Every economic comparison uses marked-to-market total wealth.

Run:  uv run --frozen python scripts/p4_demos.py [--out docs/phase4/demos/p4_demos.json]
          [--figdir DIR] [--paths 20000]

Conventions
- Daily steps, 252 per year. Fills at the daily close used as the only observed price
  (no intraday path; see docs/phase4/EXECUTION_REALISM_AUDIT.md for why this matters).
- Cash earns ``rf`` per year (0 unless stated). No taxes. Costs stated per demo.
- Seeds are fixed; results are reproducible to the last digit on the same numpy version.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
from pathlib import Path

import numpy as np

D = 252
SEED = 20261224


# ---------------------------------------------------------------------------------------
# price paths
# ---------------------------------------------------------------------------------------
def gbm(n_paths: int, n_days: int, mu: float, sigma: float, seed: int) -> np.ndarray:
    """Prices with arithmetic drift ``mu`` per year (E[S_t] = exp(mu t)), S_0 = 1.

    Shape (n_paths, n_days + 1). ``mu = 0`` is a martingale; ``mu = sigma**2 / 2`` has zero
    expected log growth (the median price stays at 1).
    """
    rng = np.random.default_rng(seed)
    dt = 1.0 / D
    z = rng.standard_normal((n_paths, n_days))
    lr = (mu - 0.5 * sigma**2) * dt + sigma * math.sqrt(dt) * z
    out = np.ones((n_paths, n_days + 1))
    out[:, 1:] = np.exp(np.cumsum(lr, axis=1))
    return out


def regime_paths(
    n_paths: int,
    n_days: int,
    seed: int,
    bull=(0.15, 0.15),
    bear=(-0.25, 0.35),
    p_stay_bull=0.995,
    p_stay_bear=0.98,
) -> tuple[np.ndarray, np.ndarray]:
    """Two-state Markov regime GBM (persistent bull and bear). Returns prices, regime ids."""
    rng = np.random.default_rng(seed)
    dt = 1.0 / D
    reg = np.zeros((n_paths, n_days), dtype=np.int8)
    state = (rng.random(n_paths) < (1 - p_stay_bull) / (2 - p_stay_bull - p_stay_bear)).astype(np.int8)
    u = rng.random((n_paths, n_days))
    for t in range(n_days):
        stay = np.where(state == 0, p_stay_bull, p_stay_bear)
        state = np.where(u[:, t] < stay, state, 1 - state).astype(np.int8)
        reg[:, t] = state
    mu = np.where(reg == 0, bull[0], bear[0])
    sg = np.where(reg == 0, bull[1], bear[1])
    z = rng.standard_normal((n_paths, n_days))
    lr = (mu - 0.5 * sg**2) * dt + sg * math.sqrt(dt) * z
    out = np.ones((n_paths, n_days + 1))
    out[:, 1:] = np.exp(np.cumsum(lr, axis=1))
    return out, reg


def declining_oscillation(n_days: int) -> np.ndarray:
    """Constructed path: price halves over ``n_days`` with a +-5% oscillation every 15 days."""
    t = np.arange(n_days + 1)
    return (np.exp(np.log(0.5) * t / n_days) * np.exp(0.05 * np.sin(2 * np.pi * t / 15.0)))[None, :]


def ou_log_paths(
    n_paths: int, n_days: int, seed: int, sigma=0.30, half_life_days=20.0, center_drift=0.0
) -> np.ndarray:
    """log S_t = m_t + x_t with x an OU deviation and m_t = center_drift * t (per year).

    Prices stay positive by construction. ``center_drift < 0`` is a slowly falling
    equilibrium: the deviations mean-revert but the level they revert to keeps moving.
    """
    rng = np.random.default_rng(seed)
    k = math.log(2.0) / half_life_days
    phi = math.exp(-k)
    # stationary sd of x chosen so that daily shocks have vol sigma/sqrt(252)
    eps_sd = sigma / math.sqrt(D)
    x = np.zeros((n_paths, n_days + 1))
    z = rng.standard_normal((n_paths, n_days))
    for t in range(n_days):
        x[:, t + 1] = phi * x[:, t] + eps_sd * z[:, t]
    m = center_drift * np.arange(n_days + 1) / D
    return np.exp(m[None, :] + x)


# ---------------------------------------------------------------------------------------
# strategies (all long-only, unlevered, fill at close, wealth marked to market)
# ---------------------------------------------------------------------------------------
def buy_hold(S: np.ndarray, w0: float = 1.0, rf: float = 0.0) -> np.ndarray:
    n = S.shape[1]
    cash = (1 - w0) * np.exp(rf * np.arange(n) / D)
    return cash[None, :] + w0 * S


def constant_mix(
    S: np.ndarray, w: float, every: int = 1, rf: float = 0.0, cost: float = 0.0, band: float = 0.0
) -> tuple[np.ndarray, np.ndarray]:
    """Rebalance to weight ``w`` every ``every`` days if |weight - w| > band. Returns wealth, turnover."""
    P, T = S.shape[0], S.shape[1] - 1
    g = math.exp(rf / D)
    W = np.ones((P, T + 1))
    sh = w / S[:, 0]
    cash = np.full(P, 1 - w)
    turn = np.zeros(P)
    for t in range(1, T + 1):
        cash = cash * g
        val = sh * S[:, t]
        wealth = cash + val
        if t % every == 0 and t < T:
            cur = val / wealth
            do = np.abs(cur - w) > band
            dv = np.where(do, w * wealth - val, 0.0)
            c = cost * np.abs(dv)
            sh = sh + dv / S[:, t]
            cash = cash - dv - c
            turn += np.abs(dv) / wealth
            wealth = cash + sh * S[:, t]
        W[:, t] = wealth
    return W, turn


def grid(
    S: np.ndarray, spacing: float = 0.05, levels: int = 10, rf: float = 0.0, cost: float = 0.0
) -> dict[str, np.ndarray]:
    """Long-only geometric grid that starts in cash.

    Level k (k = 1..levels) sits at S0 * (1 - spacing)**k. When the close is at or below an
    empty level, buy 1/levels of initial capital at the close. A held lot is sold when the
    close is at or above its buy level / (1 - spacing) (one grid step up). When every level
    is held the grid has no cash left to buy with (cash exhaustion).
    """
    P, T = S.shape[0], S.shape[1] - 1
    g = math.exp(rf / D)
    lot = 1.0 / levels
    lv = S[:, :1] * (1 - spacing) ** np.arange(1, levels + 1)[None, :]  # (P, K)
    held = np.zeros((P, levels), dtype=bool)
    sh = np.zeros((P, levels))
    basis = np.zeros((P, levels))
    cash = np.ones(P)
    realized = np.zeros(P)
    exhausted = np.zeros(P, dtype=bool)
    W = np.ones((P, T + 1))
    expo = np.zeros((P, T + 1))
    max_inv = np.zeros(P)
    n_round = np.zeros(P)
    for t in range(1, T + 1):
        cash = cash * g
        px = S[:, t][:, None]
        sell = held & (px >= lv / (1 - spacing))
        proceeds = (sh * px * sell).sum(1)
        realized += proceeds * (1 - cost) - (basis * sell).sum(1)
        cash += proceeds * (1 - cost)
        n_round += sell.sum(1)
        held &= ~sell
        sh = np.where(sell, 0.0, sh)
        basis = np.where(sell, 0.0, basis)
        buy = (~held) & (px <= lv)
        # cash is enough for every lot by construction unless costs or rf < 0 bite
        nb = buy.sum(1)
        afford = cash >= nb * lot * (1 + cost) - 1e-12
        buy &= afford[:, None]
        sh = np.where(buy, lot / px, sh)
        basis = np.where(buy, lot * (1 + cost), basis)
        cash -= (buy.sum(1)) * lot * (1 + cost)
        held |= buy
        exhausted |= held.all(1)
        inv = (sh * px).sum(1)
        W[:, t] = cash + inv
        expo[:, t] = inv / W[:, t]
        max_inv = np.maximum(max_inv, held.sum(1) / levels)
    unreal = W[:, -1] - 1.0 - realized
    return {
        "W": W,
        "realized": realized,
        "unrealized": unreal,
        "exposure": expo,
        "exhausted": exhausted,
        "max_inventory": max_inv,
        "round_trips": n_round,
    }


def trailing_stop(
    S: np.ndarray, stop: float, cooldown: int, rf: float = 0.0, cost: float = 0.0
) -> dict[str, np.ndarray]:
    """Fully invested; exit to cash at the close when price <= (1 - stop) * running peak since
    entry; re-enter at the close ``cooldown`` days later (peak resets at re-entry).

    The fill is the close that breaches the trigger, so a gap through the trigger is filled
    below it (the stop price is not an execution guarantee).
    """
    P, T = S.shape[0], S.shape[1] - 1
    g = math.exp(rf / D)
    inv = np.ones(P, dtype=bool)
    sh = 1.0 / S[:, 0]
    cash = np.zeros(P)
    peak = S[:, 0].copy()
    wait = np.zeros(P, dtype=int)
    W = np.ones((P, T + 1))
    expo = np.ones((P, T + 1))
    n_stop = np.zeros(P)
    for t in range(1, T + 1):
        cash = cash * g
        px = S[:, t]
        peak = np.where(inv, np.maximum(peak, px), peak)
        trig = inv & (px <= (1 - stop) * peak) & (t < T)
        # exits
        val = sh * px
        cash = np.where(trig, cash + val * (1 - cost), cash)
        sh = np.where(trig, 0.0, sh)
        n_stop += trig
        inv = inv & ~trig
        wait = np.where(trig, cooldown, wait)
        # re-entries (not on the exit day)
        wait = np.where(~inv & ~trig, wait - 1, wait)
        reent = (~inv) & (~trig) & (wait <= 0) & (t < T)
        sh = np.where(reent, cash * (1 - cost) / px, sh)
        cash = np.where(reent, 0.0, cash)
        peak = np.where(reent, px, peak)
        inv = inv | reent
        W[:, t] = cash + sh * px
        expo[:, t] = inv
    return {"W": W, "exposure": expo, "stops": n_stop}


def constant_exposure(S: np.ndarray, w: float, rf: float = 0.0) -> np.ndarray:
    """Daily-rebalanced fixed weight ``w`` (exposure-matched benchmark, no costs).

    ``w`` must be one number for the whole ensemble (the strategy's average exposure across
    all paths and days). Matching each path to its own realized average exposure would use
    hindsight: a grid holds more stock on the paths that fell, so a path-wise match loads
    the benchmark into exactly the losing paths and makes the strategy look better.
    """
    r = S[:, 1:] / S[:, :-1] - 1
    g = math.exp(rf / D) - 1
    growth = 1 + w * r + (1 - w) * g
    out = np.ones(S.shape)
    out[:, 1:] = np.cumprod(growth, axis=1)
    return out


# ---------------------------------------------------------------------------------------
# metrics
# ---------------------------------------------------------------------------------------
def mdd(W: np.ndarray) -> np.ndarray:
    peak = np.maximum.accumulate(W, axis=1)
    return 1 - (W / peak).min(axis=1)


def summ(W: np.ndarray, years: float) -> dict:
    wt = W[:, -1]
    lg = np.log(wt) / years
    dd = mdd(W)
    n = len(wt)
    return {
        "mean_terminal": float(wt.mean()),
        "se_mean_terminal": float(wt.std(ddof=1) / math.sqrt(n)),
        "median_terminal": float(np.median(wt)),
        "q05_terminal": float(np.quantile(wt, 0.05)),
        "q01_terminal": float(np.quantile(wt, 0.01)),
        "mean_ann_log_growth": float(lg.mean()),
        "se_ann_log_growth": float(lg.std(ddof=1) / math.sqrt(n)),
        "median_mdd": float(np.median(dd)),
        "p_mdd_ge_30": float((dd >= 0.30).mean()),
    }


def r(x, k=4):
    if isinstance(x, dict):
        return {a: r(b, k) for a, b in x.items()}
    if isinstance(x, (list, tuple)):
        return [r(b, k) for b in x]
    if isinstance(x, (float, np.floating)):
        return round(float(x), k)
    return x


# ---------------------------------------------------------------------------------------
# demos
# ---------------------------------------------------------------------------------------
def demo_one_cycle() -> dict:
    """D1. One down-and-back cycle: closed form vs direct simulation, plus non-recovery."""
    rows = []
    for w in (0.5, 0.8):
        for x in (0.1, 0.2, 0.3, 0.5, -0.2):
            formula = 1 + w * (1 - w) * x**2 / (1 - x)
            # direct: down by x, rebalance, back to 1
            w1 = 1 - w * x
            direct = w1 * ((1 - w) + w / (1 - x))
            # no recovery: the same move repeats instead of reversing (a further fall of x, or a further
            # rise when x < 0); rebalancing then does worse than buy-and-hold
            reb_fall = w1 * ((1 - w) + w * (1 - x))
            bh_fall = (1 - w) + w * (1 - x) ** 2
            rows.append(
                {
                    "w": w,
                    "x": x,
                    "formula": formula,
                    "direct_simulation": direct,
                    "buy_hold_recovery": 1.0,
                    "rebalanced_repeat_move": reb_fall,
                    "buy_hold_repeat_move": bh_fall,
                }
            )
    return {
        "rows": rows,
        "max_abs_formula_error": max(abs(a["formula"] - a["direct_simulation"]) for a in rows),
    }


def demo_martingale(n: int) -> dict:
    """D0. Under a martingale with zero cash rate, every self-financing strategy has
    E[terminal wealth] = initial wealth. Strategies differ only in how they redistribute it."""
    S = gbm(n, D, mu=0.0, sigma=0.30, seed=SEED)
    cm, _ = constant_mix(S, 0.5)
    gr = grid(S, 0.05, 10)
    st = trailing_stop(S, 0.15, 21)
    dca_W = dca(S, tranches=12)
    out = {
        name: summ(W, 1.0)
        for name, W in [
            ("buy_hold", buy_hold(S)),
            ("constant_mix_50", cm),
            ("grid_5pct_10", gr["W"]),
            ("trailing_stop_15_cool21", st["W"]),
            ("dca_12_monthly", dca_W),
        ]
    }
    out["grid_5pct_10"].update(
        {
            "p_realized_positive": float((gr["realized"] > 0).mean()),
            "mean_realized": float(gr["realized"].mean()),
            "mean_unrealized": float(gr["unrealized"].mean()),
            "p_total_below_initial": float((gr["W"][:, -1] < 1).mean()),
            "p_cash_exhausted": float(gr["exhausted"].mean()),
        }
    )
    out["setup"] = "GBM mu=0 (martingale), sigma=30%/yr, 1 year daily, rf=0, no costs"
    return out


def dca(S: np.ndarray, tranches: int = 12, rf: float = 0.0) -> np.ndarray:
    """Invest an existing lump sum in equal tranches at the close every D/tranches days."""
    P, T = S.shape[0], S.shape[1] - 1
    step = T // tranches
    g = math.exp(rf / D)
    cash = np.ones(P)
    sh = np.zeros(P)
    W = np.ones((P, T + 1))
    left = tranches
    for t in range(0, T + 1):
        if t > 0:
            cash = cash * g
        if t % step == 0 and left > 0 and t < T:
            amt = cash / left
            sh = sh + amt / S[:, t]
            cash = cash - amt
            left -= 1
        W[:, t] = cash + sh * S[:, t]
    return W


def demo_constant_mix(n: int) -> dict:
    """D2. Constant mix vs buy-and-hold: oscillation, trends, and the mean-for-median trade."""
    T = D
    t = np.arange(T + 1)
    paths = {
        "oscillation_pm10pct_monthly": np.exp(0.10 * np.sin(2 * np.pi * t / 21.0))[None, :],
        "trend_up_50pct": np.exp(np.log(1.5) * t / T)[None, :],
        "trend_down_40pct": np.exp(np.log(0.6) * t / T)[None, :],
        "trend_up_with_oscillation": (
            np.exp(np.log(1.5) * t / T) * np.exp(0.10 * np.sin(2 * np.pi * t / 21.0))
        )[None, :],
    }
    det = {}
    for k, S in paths.items():
        cm, _ = constant_mix(S, 0.5)
        det[k] = {
            "constant_mix_50_daily": float(cm[0, -1]),
            "buy_hold_50_50": float(buy_hold(S, 0.5)[0, -1]),
            "asset_only": float(S[0, -1]),
        }
    # stochastic: zero log drift asset (median stays flat) over 10 years
    yrs = 10
    sig = 0.40
    S = gbm(n, D * yrs, mu=sig**2 / 2, sigma=sig, seed=SEED + 2)
    cm, _ = constant_mix(S, 0.5, every=21)
    bh = buy_hold(S, 0.5)
    sto = {
        "setup": "GBM sigma=40%, mu=sigma^2/2 (zero expected log growth), 10 years, monthly rebalance",
        "constant_mix_50": summ(cm, yrs),
        "buy_hold_50_50": summ(bh, yrs),
        "theory_constant_mix_log_growth": 0.5 * (sig**2 / 2) - 0.25 * sig**2 / 2,
        "theory_constant_mix_mean_terminal": math.exp(0.5 * sig**2 / 2 * yrs),
        "theory_buy_hold_mean_terminal": 0.5 + 0.5 * math.exp(sig**2 / 2 * yrs),
    }
    return {"deterministic": det, "stochastic_zero_log_drift": sto}


def demo_grid(n: int) -> dict:
    """D3. Grid trading: realized profit vs marked-to-market wealth under four environments."""
    yrs = 2
    T = D * yrs
    envs = {
        "martingale_sigma40": gbm(n, T, 0.0, 0.40, SEED + 3),
        "equity_premium_6pct_sigma40": gbm(n, T, 0.06, 0.40, SEED + 4),
        "ou_fixed_center_hl20": ou_log_paths(n, T, SEED + 5, sigma=0.40, half_life_days=20, center_drift=0.0),
        "ou_falling_center_minus30pct_yr": ou_log_paths(
            n, T, SEED + 6, sigma=0.40, half_life_days=20, center_drift=-0.30
        ),
    }
    out = {}
    for k, S in envs.items():
        g = grid(S, 0.05, 10)
        avg_expo = g["exposure"][:, 1:].mean(1)
        bench = constant_exposure(S, float(avg_expo.mean()))
        diff = np.log(g["W"][:, -1]) - np.log(bench[:, -1])
        tot = g["W"][:, -1] - 1
        out[k] = {
            "grid": summ(g["W"], yrs),
            "exposure_matched_constant_mix": summ(bench, yrs),
            "mean_log_wealth_diff_vs_matched": float(diff.mean()),
            "se_log_wealth_diff": float(diff.std(ddof=1) / math.sqrt(n)),
            "p_realized_positive": float((g["realized"] > 0).mean()),
            "mean_realized": float(g["realized"].mean()),
            "mean_unrealized": float(g["unrealized"].mean()),
            "p_realized_pos_and_total_neg": float(((g["realized"] > 0) & (tot < 0)).mean()),
            "p_cash_exhausted": float(g["exhausted"].mean()),
            "mean_round_trips": float(g["round_trips"].mean()),
            "mean_exposure": float(avg_expo.mean()),
            "worst_1pct_total_over_mean_realized": float(
                np.quantile(tot, 0.01) / max(g["realized"].mean(), 1e-12)
            ),
        }
    # one constructed path: steady decline with oscillation; realized up, wealth down
    path = declining_oscillation(T)
    g = grid(path, 0.05, 10)
    out["constructed_declining_oscillation"] = {
        "asset_terminal": float(path[0, -1]),
        "realized": float(g["realized"][0]),
        "unrealized": float(g["unrealized"][0]),
        "total_wealth": float(g["W"][0, -1]),
        "round_trips": float(g["round_trips"][0]),
        "cash_exhausted": bool(g["exhausted"][0]),
    }
    out["setup"] = (
        "geometric grid 5% spacing, 10 levels, starts in cash, close fills, rf=0, no costs, 2 years"
    )
    return out


def demo_stops(n: int) -> dict:
    """D4. Trailing stops under i.i.d. returns vs persistent regimes, against exposure-matched benchmarks."""
    yrs = 10
    T = D * yrs
    out = {}
    worlds = {
        "iid_premium6_sigma20": gbm(n, T, 0.06, 0.20, SEED + 7),
        "iid_premium6_sigma40": gbm(n, T, 0.06, 0.40, SEED + 8),
        "regime_switching": regime_paths(n, T, SEED + 9)[0],
    }
    for k, S in worlds.items():
        res = {"buy_hold": summ(buy_hold(S), yrs)}
        for stop in (0.10, 0.20):
            st = trailing_stop(S, stop, 21, cost=0.001)
            avg = st["exposure"][:, 1:].mean(1)
            bench = constant_exposure(S, float(avg.mean()))
            diff = np.log(st["W"][:, -1]) - np.log(bench[:, -1])
            dbh = np.log(st["W"][:, -1]) - np.log(S[:, -1])
            res[f"trailing_{int(stop * 100)}_cool21"] = {
                **summ(st["W"], yrs),
                "mean_exposure": float(avg.mean()),
                "stops_per_year": float(st["stops"].mean() / yrs),
                "exposure_matched": summ(bench, yrs),
                "ann_log_diff_vs_matched": float(diff.mean() / yrs),
                "se_ann_log_diff_vs_matched": float(diff.std(ddof=1) / math.sqrt(n) / yrs),
                "ann_log_diff_vs_buy_hold": float(dbh.mean() / yrs),
                "se_ann_log_diff_vs_buy_hold": float(dbh.std(ddof=1) / math.sqrt(n) / yrs),
            }
        out[k] = res
    out["setup"] = (
        "10 years daily, rf=0, trailing stop on close from peak since entry, 21-day cooldown "
        "then re-entry, 10 bp per side; regime: bull mu 15% sd 15%, bear mu -25% sd 35%, "
        "mean durations 200 and 50 days"
    )
    return out


def demo_partial_adjustment(n: int) -> dict:
    """D5. Adjustment speed toward a forecast-based target under linear costs.

    Asset excess return r_t = s_{t-1} + e_t, s AR(1) with half-life h, IC set by the
    signal's share of daily variance. Target weight = s / (gamma * var_e), capped at
    [0, 1]. Policy: w <- w + alpha (target - w), optionally only if |target - w| > band.
    Report net annual mean return and turnover per year (synthetic, small edge).
    """
    T = D * 10
    sig_e = 0.20 / math.sqrt(D)
    out = {}
    rng = np.random.default_rng(SEED + 10)
    P = min(n, 2000)
    for hl in (5, 60):
        phi = 0.5 ** (1 / hl)
        # unconditional sd of s chosen for a daily R^2 of 0.5% (IC about 0.07)
        sd_s = math.sqrt(0.005 / 0.995) * sig_e
        u = rng.standard_normal((P, T)) * sd_s * math.sqrt(1 - phi**2)
        s = np.zeros((P, T))
        s[:, 0] = rng.standard_normal(P) * sd_s
        for t in range(1, T):
            s[:, t] = phi * s[:, t - 1] + u[:, t]
        e = rng.standard_normal((P, T)) * sig_e
        ret = np.zeros((P, T))
        ret[:, 1:] = s[:, :-1] + e[:, 1:]
        gamma = 3.0
        tgt = np.clip(0.5 + s / (gamma * sig_e**2), 0.0, 1.0)
        rows = {}
        for cost in (0.0005, 0.0020):
            for alpha in (1.0, 0.5, 0.2, 0.1, 0.05, 0.02):
                for band in (0.0, 0.10):
                    w = np.full(P, 0.5)
                    pnl = np.zeros(P)
                    turn = np.zeros(P)
                    for t in range(1, T):
                        pnl += w * ret[:, t]
                        gap = tgt[:, t] - w
                        dw = np.where(np.abs(gap) > band, alpha * gap, 0.0)
                        pnl -= cost * np.abs(dw)
                        turn += np.abs(dw)
                        w = w + dw
                    key = f"cost{int(cost * 1e4)}bp_alpha{alpha}_band{band}"
                    rows[key] = {
                        "net_mean_ann": float(pnl.mean() / 10),
                        "turnover_ann": float(turn.mean() / 10),
                        "se_net_mean_ann": float(pnl.std(ddof=1) / math.sqrt(P) / 10),
                    }
            # passive 50% reference
            rows[f"cost{int(cost * 1e4)}bp_static_50"] = {
                "net_mean_ann": float((0.5 * ret[:, 1:]).sum(1).mean() / 10),
                "turnover_ann": 0.0,
            }
        out[f"half_life_{hl}"] = rows
    out["setup"] = (
        "10 years daily, 2000 paths, sigma 20%, signal R^2 0.5%/day, gamma 3, target clipped to "
        "[0,1] around 0.5; reported net mean is the arithmetic excess return of the position, "
        "not log growth"
    )
    return out


def demo_dca(n: int) -> dict:
    """D6. Lump sum vs 12 monthly tranches of an existing lump sum, 1 year."""
    out = {}
    for name, mu, sig in (("premium6_sigma16", 0.06, 0.16), ("martingale_sigma16", 0.0, 0.16)):
        S = gbm(n, D, mu, sig, SEED + 11)
        ls = buy_hold(S)
        dc = dca(S, 12)
        out[name] = {
            "lump_sum": summ(ls, 1.0),
            "dca_12": summ(dc, 1.0),
            "p_lump_sum_beats_dca": float((ls[:, -1] > dc[:, -1]).mean()),
        }
    out["setup"] = "rf=0, no costs, 1 year, DCA invests 1/12 of the remaining cash every 21 sessions"
    return out


def figures(res: dict, figdir: Path, n: int) -> list[str]:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:  # pragma: no cover
        return []
    figdir.mkdir(parents=True, exist_ok=True)
    made = []
    blue, orange, gray = "#257de0", "#f47230", "#8a8f98"
    # grid on the constructed declining path
    T = D * 2
    t = np.arange(T + 1)
    path = declining_oscillation(T)
    g = grid(path, 0.05, 10)
    real_path = np.zeros(T + 1)
    # recompute realized over time by rerunning on prefixes is costly; approximate by tracking
    # realized through a second pass
    lv = path[0, 0] * 0.95 ** np.arange(1, 11)
    held = np.zeros(10, bool)
    sh = np.zeros(10)
    basis = np.zeros(10)
    rz = 0.0
    for k in range(1, T + 1):
        px = path[0, k]
        sell = held & (px >= lv / 0.95)
        rz += (sh[sell] * px).sum() - basis[sell].sum()
        held[sell] = False
        sh[sell] = 0
        basis[sell] = 0
        buy = (~held) & (px <= lv)
        sh[buy] = 0.1 / px
        basis[buy] = 0.1
        held |= buy
        real_path[k] = rz
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.plot(t, real_path * 100, color=blue, lw=2, label="cumulative realized profit")
    ax.plot(t, (g["W"][0] - 1) * 100, color=orange, lw=2, label="total wealth change (marked to market)")
    ax.axhline(0, color=gray, lw=1)
    ax.set_xlabel("trading day")
    ax.set_ylabel("% of initial capital")
    ax.set_title("Constructed path (not data): a grid books gains while wealth falls")
    ax.legend(frameon=False, loc="lower left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    p = figdir / "p4_grid_realized_vs_wealth.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    made.append(p.name)
    # stops: growth difference vs matched, by world
    st = res["stops"]
    worlds = ["iid_premium6_sigma20", "iid_premium6_sigma40", "regime_switching"]
    labels = ["i.i.d., sd 20%", "i.i.d., sd 40%", "regime switching"]
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    xs = np.arange(len(worlds))
    for j, (stop, col) in enumerate(((10, blue), (20, orange))):
        vals = [st[w][f"trailing_{stop}_cool21"]["ann_log_diff_vs_matched"] * 100 for w in worlds]
        ses = [st[w][f"trailing_{stop}_cool21"]["se_ann_log_diff_vs_matched"] * 100 for w in worlds]
        ax.bar(
            xs + (j - 0.5) * 0.36,
            vals,
            0.34,
            yerr=[1.96 * s for s in ses],
            color=col,
            label=f"{stop}% trailing stop",
            capsize=3,
        )
    ax.axhline(0, color=gray, lw=1)
    ax.set_xticks(xs, labels)
    ax.set_ylabel("annual log growth vs exposure-matched (pp)")
    ax.set_title("Synthetic: stops lose growth under i.i.d. returns, gain under persistent regimes")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    p = figdir / "p4_stops_vs_matched.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    made.append(p.name)
    return made


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/phase4/demos/p4_demos.json")
    ap.add_argument("--figdir", default=None)
    ap.add_argument("--paths", type=int, default=20000)
    a = ap.parse_args()
    n = a.paths
    res = {
        "about": "Phase 4 constructed demonstrations. Synthetic only; not empirical evidence.",
        "seed": SEED,
        "paths": n,
        "numpy": np.__version__,
        "python": platform.python_version(),
        "one_cycle": demo_one_cycle(),
        "martingale": demo_martingale(n),
        "constant_mix": demo_constant_mix(min(n, 5000)),
        "grid": demo_grid(min(n, 10000)),
        "stops": demo_stops(min(n, 5000)),
        "partial_adjustment": demo_partial_adjustment(n),
        "dca": demo_dca(n),
    }
    res = r(res, 5)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1, sort_keys=False) + "\n")
    print(f"wrote {out}")
    if a.figdir:
        print("figures:", figures(res, Path(a.figdir), n))


if __name__ == "__main__":
    main()
