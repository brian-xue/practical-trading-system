"""Daily multi-sleeve run loop (Phase 3, M1), on the simulator's timing conventions.

``run_portfolio`` is a thin layer next to ``pts.backtest.simulator.simulate``: same
fill timing, same cost inputs (volatility and ADV lagged one day), same cash interest,
same close-of-day valuation. With one sleeve whose budget is 1 it reproduces
``simulate`` (tested in ``tests/test_portfolio_accounting.py``). The simulator itself is
unchanged.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from pts.backtest.costs import CostModel
from pts.portfolio.accounting import (
    AccountingError,
    ExternalBook,
    StepReport,
    accrue_interest,
    check_invariants,
    rebalance,
)
from pts.portfolio.types import PortfolioState, PortfolioTargets, Tolerances


@dataclass
class PortfolioResult:
    equity: pd.Series
    cash: pd.Series
    positions: pd.DataFrame  # portfolio shares at each close
    weights: pd.DataFrame  # portfolio weights at each close (post-execution, after drift)
    trades: pd.DataFrame  # external fills only
    costs: pd.Series
    sleeve_equity: pd.DataFrame  # per sleeve, plus the residual cash column "__cash__"
    sleeve_costs: pd.DataFrame
    reports: list[StepReport] = field(default_factory=list)

    @property
    def returns(self) -> pd.Series:
        return self.equity.pct_change().fillna(0.0)


def lagged_inputs(
    close: pd.DataFrame, volume: pd.DataFrame | None, vol_window: int = 63, adv_window: int = 20
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Daily volatility and ADV dollars known before each session (same as the simulator)."""
    rets = close.pct_change()
    daily_vol = rets.rolling(vol_window, min_periods=20).std().shift(1)
    if volume is not None:
        adv = (
            (volume.reindex(index=close.index, columns=close.columns) * close)
            .rolling(adv_window)
            .mean()
            .shift(1)
        )
    else:
        adv = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    return daily_vol, adv


def run_portfolio(
    open_: pd.DataFrame,
    close: pd.DataFrame,
    schedule: Mapping[pd.Timestamp, PortfolioTargets],
    *,
    cost_model: CostModel | None = None,
    fill: str = "next_open",
    initial_cash: float = 100_000.0,
    band: float = 0.0,
    cash_rate: pd.Series | None = None,
    volume: pd.DataFrame | None = None,
    vol_window: int = 63,
    adv_window: int = 20,
    participation: float | None = None,
    round_shares: bool = False,
    dust: float = 1e-9,
    tol: Tolerances | None = None,
    strict: bool = True,
) -> PortfolioResult:
    """Run decisions in ``schedule`` (keyed by decision date) through the sleeve books.

    Accounting invariants are checked after every session; with ``strict`` a violation
    raises ``AccountingError``.
    """
    if fill not in ("next_open", "next_close"):
        raise ValueError("fill must be 'next_open' or 'next_close'")
    cost_model = cost_model or CostModel()
    tol = tol or Tolerances()
    close = close.sort_index()
    index = close.index
    symbols = list(close.columns)
    open_ = open_.reindex(index=index, columns=symbols)
    unknown = [d for d in schedule if d not in index]
    if unknown:
        raise ValueError(f"decision dates not in price index: {unknown[:3]}")
    daily_vol, adv = lagged_inputs(close, volume, vol_window, adv_window)
    rate = cash_rate.reindex(index).fillna(0.0) if cash_rate is not None else pd.Series(0.0, index=index)

    sleeves = sorted({s for t in schedule.values() for s in t.budgets})
    state = PortfolioState.all_cash(initial_cash, sleeves)
    book = ExternalBook(cash=float(initial_cash))
    pending: PortfolioTargets | None = None
    charged = allocated = 0.0
    eq_out, cash_out, pos_out, cost_out, sleeve_eq, sleeve_cost = [], [], [], [], [], []
    trades: list[dict] = []
    reports: list[StepReport] = []

    for i, day in enumerate(index):
        day_cost = 0.0
        day_sleeve_cost = dict.fromkeys(sleeves, 0.0)
        if pending is not None:
            raw = (open_ if fill == "next_open" else close).loc[day]
            px = raw.where(np.isfinite(raw), close.loc[day]).to_dict()
            rep = rebalance(
                state,
                book,
                pending,
                px,
                session=day,
                cost_model=cost_model,
                daily_vol=daily_vol.loc[day].to_dict(),
                adv=adv.loc[day].to_dict(),
                band=band,
                participation=participation,
                round_shares=round_shares,
                dust=dust,
                assets=symbols,
            )
            trades.extend(rep.fills)
            reports.append(rep)
            day_cost = rep.external_cost
            charged += day_cost
            allocated += sum(rep.sleeve_costs.values())
            for s, c in rep.sleeve_costs.items():
                day_sleeve_cost[s] += c
            pending = None
        if i > 0:
            accrue_interest(state, book, float(rate.iloc[i]))
        marks = close.loc[day].to_dict()
        problems = check_invariants(
            state, book, marks, cost_charged=charged, cost_allocated=allocated, tol=tol
        )
        if problems and strict:
            raise AccountingError(f"{day.date()}: " + "; ".join(problems))
        m = {a: (v if np.isfinite(v) else 0.0) for a, v in marks.items()}
        eq_out.append(book.cash + sum(book.shares.get(a, 0.0) * m[a] for a in symbols))
        cash_out.append(book.cash)
        pos_out.append([book.shares.get(a, 0.0) for a in symbols])
        cost_out.append(day_cost)
        row = {s: state.sleeves[s].value({a: m[a] for a in state.sleeves[s].shares}) for s in sleeves}
        row["__cash__"] = state.residual_cash
        sleeve_eq.append(row)
        sleeve_cost.append(day_sleeve_cost)
        if day in schedule and i + 1 < len(index):
            pending = schedule[day]

    positions = pd.DataFrame(pos_out, index=index, columns=symbols)
    equity = pd.Series(eq_out, index=index, name="equity")
    return PortfolioResult(
        equity=equity,
        cash=pd.Series(cash_out, index=index, name="cash"),
        positions=positions,
        weights=positions.mul(close.fillna(0.0)).div(equity, axis=0),
        trades=pd.DataFrame(
            trades, columns=["session", "symbol", "side", "shares", "price", "notional", "cost"]
        ),
        costs=pd.Series(cost_out, index=index, name="cost"),
        sleeve_equity=pd.DataFrame(sleeve_eq, index=index),
        sleeve_costs=pd.DataFrame(sleeve_cost, index=index, columns=sleeves),
        reports=reports,
    )


def single_sleeve_schedule(
    targets: pd.DataFrame, sleeve: str = "main"
) -> dict[pd.Timestamp, PortfolioTargets]:
    """Wrap a simulator-style target-weight frame as a one-sleeve schedule (budget 1)."""
    t = targets.fillna(0.0)
    return {
        d: PortfolioTargets(
            date=d, weights={sleeve: {a: float(w) for a, w in row.items() if w > 0}}, budgets={sleeve: 1.0}
        )
        for d, row in t.iterrows()
    }


__all__ = ["AccountingError", "PortfolioResult", "lagged_inputs", "run_portfolio", "single_sleeve_schedule"]
