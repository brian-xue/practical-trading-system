"""Daily multi-sleeve run loop (Phase 3, M1), on the simulator's timing conventions.

``run_portfolio`` is a thin layer next to ``pts.backtest.simulator.simulate``: same
fill timing, same cost inputs (volatility and ADV lagged one day), same cash interest,
same close-of-day valuation. With one sleeve whose budget is 1 and
``price_policy=PricePolicy.legacy()`` it reproduces ``simulate`` (tested in
``tests/test_portfolio_accounting.py``). The simulator itself is unchanged.

Timing contract (enforced, 2026-12-23):

- ``schedule`` maps a decision date (a session in the price index) to a
  ``PortfolioTargets`` whose ``date`` equals that key. The decision may use information
  up to that session's close.
- The decision executes on the next session in the index, at its open (``next_open``)
  or close (``next_close``). Every asset of one rebalance uses the same timestamp: if
  the fill price of an asset is missing, that asset is not traded (recorded), unless the
  legacy policy is selected.
- Valuation is at each session's close, with missing closes handled by ``PricePolicy``.
- Cost inputs (daily volatility, ADV) use data up to the previous close only.
- The price index must be strictly increasing; ``open_`` and ``volume`` must share it.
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
from pts.portfolio.constraints import violations
from pts.portfolio.pricing import Delisting, PricePolicy, StalePriceError, carried_marks, valid_prices
from pts.portfolio.types import ConstraintSet, PortfolioState, PortfolioTargets, Tolerances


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
    mark_age: pd.DataFrame | None = None  # sessions since the close used as mark (0 = fresh)
    stale_value: pd.Series | None = None  # value of positions marked with a carried close
    flags: list[dict] = field(default_factory=list)  # data-quality events (stale, delisting, ...)

    @property
    def returns(self) -> pd.Series:
        return self.equity.pct_change(fill_method=None).fillna(0.0)


def lagged_inputs(
    close: pd.DataFrame, volume: pd.DataFrame | None, vol_window: int = 63, adv_window: int = 20
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Daily volatility and ADV dollars known before each session (same as the simulator).

    No forward filling: a return next to a missing close is missing (``fill_method=None``,
    which is also the pandas 3 default the simulator gets), the rolling volatility uses the
    returns that exist (at least 20), and ADV is missing if any of the last ``adv_window``
    sessions lacks volume or close. Both are shifted one row, so session t sees data up to
    the close of t-1 only.
    """
    rets = close.pct_change(fill_method=None)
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


def _post_trade_check(
    state: PortfolioState,
    px: Mapping[str, float],
    prev_marks: Mapping[str, float],
    cs: ConstraintSet,
    adv: Mapping[str, float],
) -> list[str]:
    """Limits broken by the realized post-trade weights (fill prices, else last marks)."""
    value = {}
    for a in set(px) | set(prev_marks):
        v = px.get(a, float("nan"))
        value[a] = v if np.isfinite(v) and v > 0 else prev_marks.get(a, 0.0)
    eq = state.cash + sum(
        q * value.get(a, 0.0) for st in state.sleeves.values() for a, q in st.shares.items()
    )
    if eq <= 0:
        return []
    w, b = {}, {}
    for s, st in state.sleeves.items():
        w[s] = {a: q * value.get(a, 0.0) / eq for a, q in st.shares.items() if q > 0}
        b[s] = min(1.0, max(0.0, (st.cash + sum(w[s].values()) * eq) / eq))
        tot = sum(w[s].values())
        b[s] = max(b[s], tot)
    k = sum(b.values())
    if k > 1:
        b = {s: v / k for s, v in b.items()}
        w = {s: {a: x / k for a, x in ws.items()} for s, ws in w.items()}
    t = PortfolioTargets(pd.Timestamp(0), w, b)
    return violations(t, cs, equity=eq, adv=adv, tol=1e-9)


def _validate_inputs(
    open_: pd.DataFrame,
    close: pd.DataFrame,
    volume: pd.DataFrame | None,
    schedule: Mapping[pd.Timestamp, PortfolioTargets],
) -> None:
    index = close.index
    if not isinstance(index, pd.DatetimeIndex):
        raise ValueError("price index must be a DatetimeIndex")
    if index.has_duplicates:
        raise ValueError(f"duplicate timestamps in price index: {list(index[index.duplicated()][:3])}")
    if not index.is_monotonic_increasing:
        raise ValueError("price index must be strictly increasing (sort it before the run)")
    if close.columns.has_duplicates:
        raise ValueError("duplicate asset columns")
    if not open_.index.equals(index):
        raise ValueError("open_ and close must share the same index")
    missing = set(close.columns) - set(open_.columns)
    if missing:
        raise ValueError(f"open_ lacks assets {sorted(missing)}")
    if volume is not None and not volume.index.equals(index):
        raise ValueError("volume and close must share the same index")
    for key, t in schedule.items():
        if key not in index:
            raise ValueError(f"decision date {key} not in price index")
        if pd.Timestamp(t.date) != pd.Timestamp(key):
            raise ValueError(
                f"targets dated {pd.Timestamp(t.date).date()} submitted under decision key "
                f"{pd.Timestamp(key).date()}: the dates must match"
            )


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
    price_policy: PricePolicy | None = None,
    delistings: Mapping[str, Delisting] | None = None,
    post_trade_constraints: ConstraintSet | None = None,
    execution_limits: ConstraintSet | None = None,
    budget_headroom: bool = True,
) -> PortfolioResult:
    """Run decisions in ``schedule`` (keyed by decision date) through the sleeve books.

    Accounting invariants are checked after every session; with ``strict`` a violation
    raises ``AccountingError``. Missing prices follow ``price_policy`` (default
    ``PricePolicy()``: carried marks up to 5 sessions, then ``StalePriceError``; no trade
    without a fill price). ``delistings`` are the only way a holding leaves at a value
    other than a market fill (0 = confirmed worthless).

    ``post_trade_constraints``: after each rebalance the realized weights (at the fill
    prices) are checked against these limits. A breach left by execution (for example a
    sale the market could not absorb) is recorded in ``flags`` as ``post_trade_breach``
    together with the session's shortfalls; it is never presented as implemented.

    ``execution_limits``: the same kind of limits enforced at execution on purchases only
    (see ``rebalance``): a buy may not raise gross, single-name or driver exposure above
    ``max(limit, exposure after the session's realized sales)``. ``budget_headroom``
    (default on) does the same for each sleeve's capital. Sales are never blocked, so a
    breach left by a sale that could not fill is recorded but not compounded. Each report's
    ``exposure`` holds gross exposure before trading, as targeted, as executed and, from
    the engine, as realized at the valuation close.
    """
    if fill not in ("next_open", "next_close"):
        raise ValueError("fill must be 'next_open' or 'next_close'")
    cost_model = cost_model or CostModel()
    tol = tol or Tolerances()
    policy = price_policy or PricePolicy()
    delistings = dict(delistings or {})
    _validate_inputs(open_, close, volume, schedule)
    index = close.index
    symbols = list(close.columns)
    open_ = open_.reindex(columns=symbols)
    unknown_del = set(delistings) - set(symbols)
    if unknown_del:
        raise ValueError(f"delistings for unknown assets {sorted(unknown_del)}")
    daily_vol, adv = lagged_inputs(close, volume, vol_window, adv_window)
    rate = cash_rate.reindex(index).fillna(0.0) if cash_rate is not None else pd.Series(0.0, index=index)

    vclose = valid_prices(close)
    vexec = valid_prices(open_) if fill == "next_open" else vclose
    if policy.execution_fallback == "close":
        vexec = vexec.where(vexec.notna(), vclose)
    carried, age = carried_marks(close)
    gone: dict[str, pd.Timestamp] = {}  # asset -> delisting date already applied

    sleeves = sorted({s for t in schedule.values() for s in t.budgets})
    state = PortfolioState.all_cash(initial_cash, sleeves)
    book = ExternalBook(cash=float(initial_cash))
    pending: PortfolioTargets | None = None
    traded_rep: StepReport | None = None
    charged = allocated = 0.0
    eq_out, cash_out, pos_out, cost_out, sleeve_eq, sleeve_cost = [], [], [], [], [], []
    mark_rows, age_rows, stale_out = [], [], []
    trades: list[dict] = []
    reports: list[StepReport] = []
    flags: list[dict] = []
    prev_marks: dict[str, float] = {}

    for i, day in enumerate(index):
        day_cost = 0.0
        day_sleeve_cost = dict.fromkeys(sleeves, 0.0)
        for a, ev in delistings.items():
            if a not in gone and pd.Timestamp(ev.date) <= day:
                q_total = book.shares.get(a, 0.0)
                book.cash += q_total * ev.final_value
                book.shares[a] = 0.0
                for st in state.sleeves.values():
                    q = st.shares.get(a, 0.0)
                    if q:
                        st.cash += q * ev.final_value
                        st.shares[a] = 0.0
                gone[a] = day
                flags.append(
                    {
                        "session": day,
                        "symbol": a,
                        "kind": "delisted",
                        "final_value": ev.final_value,
                        "shares": q_total,
                    }
                )
        if pending is not None:
            row = vexec.loc[day]
            px = {a: (float(row[a]) if a not in gone and pd.notna(row[a]) else float("nan")) for a in symbols}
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
                ref_marks=None if policy.is_legacy else prev_marks,
                limits=execution_limits,
                budget_headroom=budget_headroom,
            )
            traded_rep = rep
            if post_trade_constraints is not None:
                bad = _post_trade_check(state, px, prev_marks, post_trade_constraints, adv.loc[day].to_dict())
                if bad:
                    flags.append(
                        {
                            "session": day,
                            "symbol": None,
                            "kind": "post_trade_breach",
                            "breaches": bad,
                            "shortfalls": list(rep.shortfalls),
                        }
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

        # marks for the close of this session
        marks: dict[str, float] = {}
        ages: dict[str, float] = {}
        stale_val = 0.0
        for a in symbols:
            held = abs(book.shares.get(a, 0.0)) > 0
            fresh = vclose.at[day, a]
            ag = age.at[day, a]
            if a in gone:
                marks[a], ages[a] = 0.0, np.nan  # nothing is held after a delisting
                continue
            if pd.notna(fresh):
                marks[a], ages[a] = float(fresh), 0.0
                continue
            ages[a] = ag
            if policy.is_legacy:
                marks[a] = 0.0
                continue
            last = carried.at[day, a]
            if pd.isna(last):
                marks[a] = float("nan")
                if held:
                    raise StalePriceError(f"{day.date()}: {a} is held but has never had a valid close")
                continue
            if ag > policy.max_stale_sessions and held:
                if policy.on_stale_limit == "raise":
                    raise StalePriceError(
                        f"{day.date()}: {a} held with its last valid close {int(ag)} sessions old "
                        f"(limit {policy.max_stale_sessions}); add a Delisting event or fix the data"
                    )
                flags.append({"session": day, "symbol": a, "kind": "stale_beyond_limit", "age": int(ag)})
            marks[a] = float(last)
            if held:
                stale_val += book.shares[a] * marks[a]
                if ag <= policy.max_stale_sessions:
                    flags.append({"session": day, "symbol": a, "kind": "stale_mark", "age": int(ag)})
        prev_marks = {a: v for a, v in marks.items() if np.isfinite(v) and v > 0}

        problems = check_invariants(
            state, book, marks, cost_charged=charged, cost_allocated=allocated, tol=tol
        )
        if problems and strict:
            raise AccountingError(f"{day.date()}: " + "; ".join(problems))
        m = {a: (v if np.isfinite(v) else 0.0) for a, v in marks.items()}
        eq_out.append(book.cash + sum(book.shares.get(a, 0.0) * m[a] for a in symbols))
        if traded_rep is not None:  # realized exposure at this close, for the session's report
            eq_c = eq_out[-1]
            vals = {
                s: sum(q * m.get(a, 0.0) for a, q in st.shares.items()) for s, st in state.sleeves.items()
            }
            real = {s: v / eq_c for s, v in vals.items()} if eq_c > 0 else {}
            real["total"] = sum(vals.values()) / eq_c if eq_c > 0 else 0.0
            traded_rep.exposure["realized"] = real
            traded_rep = None
        cash_out.append(book.cash)
        pos_out.append([book.shares.get(a, 0.0) for a in symbols])
        cost_out.append(day_cost)
        mark_rows.append(m)
        age_rows.append(ages)
        stale_out.append(stale_val)
        row_eq = {s: state.sleeves[s].value({a: m[a] for a in state.sleeves[s].shares}) for s in sleeves}
        row_eq["__cash__"] = state.residual_cash
        sleeve_eq.append(row_eq)
        sleeve_cost.append(day_sleeve_cost)
        if day in schedule:
            if i + 1 < len(index):
                pending = schedule[day]
            else:
                flags.append(
                    {
                        "session": day,
                        "symbol": None,
                        "kind": "decision_not_executed",
                        "reason": "no later session in the index",
                    }
                )

    positions = pd.DataFrame(pos_out, index=index, columns=symbols)
    equity = pd.Series(eq_out, index=index, name="equity")
    mark_df = pd.DataFrame(mark_rows, index=index, columns=symbols)
    return PortfolioResult(
        equity=equity,
        cash=pd.Series(cash_out, index=index, name="cash"),
        positions=positions,
        weights=positions.mul(mark_df).div(equity, axis=0),
        trades=pd.DataFrame(
            trades, columns=["session", "symbol", "side", "shares", "price", "notional", "cost"]
        ),
        costs=pd.Series(cost_out, index=index, name="cost"),
        sleeve_equity=pd.DataFrame(sleeve_eq, index=index),
        sleeve_costs=pd.DataFrame(sleeve_cost, index=index, columns=sleeves),
        reports=reports,
        mark_age=pd.DataFrame(age_rows, index=index, columns=symbols),
        stale_value=pd.Series(stale_out, index=index, name="stale_value"),
        flags=flags,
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


__all__ = [
    "AccountingError",
    "PortfolioResult",
    "StalePriceError",
    "lagged_inputs",
    "run_portfolio",
    "single_sleeve_schedule",
]
