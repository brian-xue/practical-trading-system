"""Synthetic fixtures and engineering experiments for Phase 3 M1-M2.

Everything here is offline and synthetic. The experiments check that the portfolio layer
behaves as specified (accounting, allocation, constraints). They are not evidence that any
strategy makes money, and none of their outputs should be read that way.

Ground-truth parameters (drift, volatility, correlation) are used only to generate prices.
The allocators never receive them; they see prices and eligibility masks only.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from pts.backtest.costs import CostModel
from pts.portfolio.allocation import InverseVolConfig, allocate
from pts.portfolio.constraints import apply_constraints
from pts.portfolio.engine import PortfolioResult, run_portfolio
from pts.portfolio.types import Budget, ConstraintSet, PortfolioTargets

START = "2020-01-01"


def gbm_prices(
    n: int,
    vols: list[float],
    *,
    drift: list[float] | None = None,
    corr: np.ndarray | None = None,
    seed: int = 0,
    t_dof: float | None = None,
    names: list[str] | None = None,
) -> pd.DataFrame:
    """Daily close prices from log-returns with given vols, drifts and correlation.

    ``t_dof`` switches to Student-t shocks (scaled to unit variance) for fat tails."""
    k = len(vols)
    rng = np.random.default_rng(seed)
    corr = np.eye(k) if corr is None else np.asarray(corr, float)
    chol = np.linalg.cholesky(corr + 1e-12 * np.eye(k))
    if t_dof is None:
        z = rng.standard_normal((n, k))
    else:
        z = rng.standard_t(t_dof, (n, k)) / np.sqrt(t_dof / (t_dof - 2))
    r = (z @ chol.T) * np.asarray(vols) + np.asarray(drift if drift is not None else [0.0] * k)
    cols = names or [f"S{i}" for i in range(k)]
    idx = pd.bdate_range(START, periods=n)
    return pd.DataFrame(100.0 * np.exp(np.cumsum(r, axis=0)), index=idx, columns=cols)


@dataclass
class Summary:
    """Engineering summary of one run (not a performance claim)."""

    final_equity: float
    total_return: float
    total_cost: float
    turnover: float  # sum of |external notional| / mean equity
    n_trades: int
    max_drawdown: float
    mean_cash_weight: float

    @classmethod
    def of(cls, r: PortfolioResult) -> Summary:
        eq = r.equity
        dd = float((eq / eq.cummax() - 1.0).min())
        notional = float(r.trades.notional.abs().sum()) if len(r.trades) else 0.0
        return cls(
            final_equity=float(eq.iloc[-1]),
            total_return=float(eq.iloc[-1] / eq.iloc[0] - 1.0),
            total_cost=float(r.costs.sum()),
            turnover=notional / float(eq.mean()),
            n_trades=len(r.trades),
            max_drawdown=dd,
            mean_cash_weight=float((r.cash / eq).mean()),
        )


def schedule_from_allocator(
    close: pd.DataFrame,
    eligible: pd.DataFrame,
    method: str,
    *,
    every: int = 5,
    start: int = 63,
    budget: float = 1.0,
    constraints: ConstraintSet | None = None,
    inverse_vol: InverseVolConfig | None = None,
) -> dict[pd.Timestamp, PortfolioTargets]:
    """One-sleeve schedule: every ``every`` sessions from ``start``, allocate among the
    assets whose mask is True on that date, then apply hard constraints if given."""
    sched: dict[pd.Timestamp, PortfolioTargets] = {}
    for i in range(start, len(close.index), every):
        d = close.index[i]
        mask = eligible.loc[d]
        names = [a for a in close.columns if bool(mask.get(a, False))]
        t = allocate(
            d, close, Budget({"main": budget}), {"main": names}, {"main": method}, inverse_vol=inverse_vol
        )
        if constraints is not None:
            t, _ = apply_constraints(t, constraints)
        sched[d] = t
    return sched


def run(
    close: pd.DataFrame,
    sched: dict[pd.Timestamp, PortfolioTargets],
    *,
    cost_bps: float = 0.0,
    capital: float = 100_000.0,
    open_: pd.DataFrame | None = None,
) -> PortfolioResult:
    """Run the portfolio engine on synthetic prices (fill at next open = this close by default)."""
    o = close.shift(1).fillna(close) if open_ is None else open_
    return run_portfolio(
        o, close, sched, cost_model=CostModel(cost_bps, impact_coef=0.0), initial_cash=capital
    )


def risk_shares(weights: pd.Series, returns: pd.DataFrame) -> pd.Series:
    """Ex-post contribution of each asset to portfolio variance, as shares that sum to 1."""
    cov = returns.cov().to_numpy()
    w = weights.reindex(returns.columns).fillna(0.0).to_numpy()
    rc = w * (cov @ w)
    return pd.Series(rc / rc.sum(), index=returns.columns)
