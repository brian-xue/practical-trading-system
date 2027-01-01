"""Runs sizing rules on shared paths and measures each path.

One cash rate, one cost rate and one trading calendar apply to every rule. Decisions are
made at the start of a month from data up to the previous close.
"""

from __future__ import annotations

import numpy as np

from pts.research.position_sizing.envs import MONTH, Panel
from pts.research.position_sizing.policies import CALLBACKS, State, estimate, targets

METRICS = [
    "log_growth",
    "arith",
    "vol",
    "sharpe",
    "sortino",
    "max_dd",
    "dd_years",
    "es5_month",
    "es1_day",
    "turnover",
    "cost",
    "exposure",
    "terminal",
    "min_wealth",
    "recovered",
]
BORROW_SPREAD = 0.015
EVENT_BUDGET = 0.005  # loss budget per report used by the event rule (a scenario)
GRID = np.round(np.arange(0, 1.01, 0.1), 2)


def path_metrics(nav: np.ndarray, rf_d: float, turnover, cost, exposure) -> np.ndarray:
    """``nav`` is ``(P, days + 1)`` and starts at one. Returns ``(P, len(METRICS))``."""
    _P, D = nav.shape[0], nav.shape[1] - 1
    years = D / 252
    r = nav[:, 1:] / np.maximum(nav[:, :-1], 1e-12) - 1
    ex = r - rf_d
    sd = r.std(1, ddof=1)
    down = np.sqrt((np.minimum(ex, 0) ** 2).mean(1))
    peak = np.maximum.accumulate(nav, 1)
    dd = nav / peak - 1
    under = dd < -1e-9
    idx = np.arange(D + 1)
    last = np.maximum.accumulate(np.where(under, 0, idx), 1)
    longest = (idx - last).max(1)
    mr = nav[:, MONTH::MONTH] / np.maximum(nav[:, :-MONTH:MONTH], 1e-12) - 1
    k = max(1, round(mr.shape[1] * 0.05))
    es = np.sort(mr, 1)[:, :k].mean(1)
    k1 = max(1, round(D * 0.01))
    es1 = np.partition(r, k1, 1)[:, :k1].mean(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        sharpe = np.where(sd > 1e-9, ex.mean(1) / sd * np.sqrt(252), 0.0)
        sortino = np.where(down > 1e-9, ex.mean(1) / down * np.sqrt(252), 0.0)
    return np.column_stack(
        [
            np.log(np.maximum(nav[:, -1], 1e-12)) / years,
            r.mean(1) * 252,
            sd * np.sqrt(252),
            sharpe,
            sortino,
            dd.min(1),
            longest / 252,
            es,
            es1,
            turnover / years,
            cost / years,
            exposure,
            nav[:, -1],
            nav.min(1),
            (dd[:, -1] > -1e-9).astype(float),
        ]
    )


def recovery(nav: np.ndarray) -> np.ndarray:
    """The largest fall on each path: ``(years down, years back up, recovered)``.

    When the old peak isn't regained, the second number is the time left after the trough.
    (The ``recovered`` metric above is narrower: it says whether the last day is a new peak.)
    """
    D = nav.shape[1] - 1
    peak = np.maximum.accumulate(nav, 1)
    low = (nav / peak).argmin(1)
    i = np.arange(len(nav))
    top = peak[i, low]
    start = np.where(nav >= top[:, None] * (1 - 1e-12), np.arange(D + 1), D + 1).min(1)
    after = (nav >= top[:, None] * (1 - 1e-12)) & (np.arange(D + 1) > low[:, None])
    back = after.any(1)
    end = np.where(back, after.argmax(1), D)
    return np.column_stack([(low - start) / 252, (end - low) / 252, back.astype(float)])


def run(panel: Panel, target, cost_bp: float = 5.0, event_budget: float | None = None) -> np.ndarray:
    """Navs for one rule. ``target`` is an array ``(P, M, N)`` or a callback on ``State``.

    With ``event_budget`` a holding is cut before each earnings report so that
    ``weight * 1.65 * gap_sd`` stays within the budget, and restored after it.
    """
    P, _, N = panel.ret.shape
    M, c = panel.n_m, cost_bp / 1e4
    R = panel.ret[:, panel.hist_m * MONTH :].reshape(P, M, MONTH, N)
    full = panel.ret.reshape(P, -1, MONTH, N)
    nav = np.ones((P, M * MONTH + 1))
    wealth, peak = np.ones(P), np.ones(P)
    w = np.zeros((P, N))
    turn, paid, expo = np.zeros(P), np.zeros(P), np.zeros(P)
    call = callable(target)
    for m in range(M):
        if call:
            yr = None
            if target is CALLBACKS["noadd"]:
                h = panel.hist_m + m
                yr = np.prod(1 + full[:, h - 12 : h].reshape(P, -1, N), 1) - 1
            new = target(State(m, wealth, peak, w, yr))
        else:
            new = target[:, m]
        if new is None:
            new = w
        traded = np.abs(new - w).sum(1)
        fee = traded * c
        turn += traded
        paid += fee
        wealth = wealth * (1 - fee)
        r = R[:, m]
        if event_budget is not None and panel.gap_sd:
            day = panel.earn_day[:, panel.hist_m + m]
            keep = np.minimum(1, event_budget / np.maximum(new * 1.65 * panel.gap_sd, 1e-12))
            p, i = np.nonzero((day >= 0) & (keep < 1))
            if p.size:
                r = r.copy()
                d, k = day[p, i], keep[p, i]
                r[p, d, i] = k * r[p, d, i] + (1 - k) * panel.rf_d - 2 * (1 - k) * c
                extra = np.zeros((P, N))
                extra[p, i] = 2 * (1 - k) * new[p, i]
                turn += extra.sum(1)
                paid += extra.sum(1) * c
        cash = 1 - new.sum(1)
        cash_d = np.where(cash >= 0, panel.rf_d, panel.rf_d + BORROW_SPREAD / 252)
        grow = np.cumprod(1 + r, 1)
        days = np.arange(1, MONTH + 1)
        value = np.einsum("pdi,pi->pd", grow, new) + cash[:, None] * (1 + cash_d[:, None]) ** days
        value = np.maximum(value, 1e-9)
        nav[:, m * MONTH + 1 : (m + 1) * MONTH + 1] = wealth[:, None] * value
        expo += new.sum(1)
        w = new * grow[:, -1] / value[:, -1:]
        wealth = wealth * value[:, -1]
        peak = np.maximum(peak, nav[:, m * MONTH + 1 : (m + 1) * MONTH + 1].max(1))
    return path_metrics(nav, panel.rf_d, turn, paid, expo / M)


def evaluate(
    panel: Panel, names: list[str], cost_bp: float = 5.0, event_budget: float = EVENT_BUDGET
) -> dict[str, np.ndarray]:
    """Metrics for every rule plus the equal-weight exposure grid on the same paths."""
    pre = [s for s in names if s not in CALLBACKS and s not in ("event", "cash")]
    tg = targets(panel, pre, estimate(panel))
    out = {}
    for s in names:
        if s in CALLBACKS:
            out[s] = run(panel, CALLBACKS[s], cost_bp)
        elif s == "event":
            eq = np.full((panel.ret.shape[0], panel.n_m, panel.ret.shape[2]), 1 / panel.ret.shape[2])
            out[s] = run(panel, eq, cost_bp, event_budget=event_budget)
        elif s != "cash":
            out[s] = run(panel, tg[s], cost_bp)
    N = panel.ret.shape[2]
    for g in GRID:
        out[f"grid{g:.1f}"] = run(panel, np.full((panel.ret.shape[0], panel.n_m, N), g / N), cost_bp)
    out["cash"] = out["grid0.0"]
    return out


def matched(res: dict[str, np.ndarray], g) -> np.ndarray:
    """Equal-weight metrics at exposure ``g`` (a number or one per path), from the grid."""
    stack = np.stack([res[f"grid{x:.1f}"] for x in GRID])
    g = np.broadcast_to(np.asarray(g, float), stack.shape[1:2])
    pos = np.clip(g, 0, 1) / 0.1
    lo = np.minimum(np.floor(pos + 1e-9).astype(int), len(GRID) - 2)
    f = (pos - lo)[:, None]
    i = np.arange(stack.shape[1])
    return (1 - f) * stack[lo, i] + f * stack[lo + 1, i]
