"""The three initial shadow portfolios. None uses a forecast.

All three start with the same capital in cash on the same first session, trade the same
universe at the same fixed target weights, pay the same costs and are valued the same way, so
their differences come only from when they invest and whether they rebalance.

- ``buy_and_hold`` (P0): invests once, at the first decision, to the target weights; never
  trades again. Dividends stay in cash. If the first purchase is partly unfilled it buys the
  shortfall at the next decision, once per symbol that was never bought.
- ``fixed_weight`` (P1): invests at the first decision, then rebalances to the target weights
  at the close of the first session of every calendar month (fills at the next open). If that
  session's decision is skipped or missed, the rebalance happens at the next decision that month.
- ``dca`` (P2): splits the capital into ``tranches`` equal parts and invests one part at the
  first decision and at the close of the first session of each following month (or the next
  decision that month if that one is skipped or missed), buying at the target weights;
  the last tranche invests all remaining cash. It never sells.

Order sizing uses the decision-time close. Purchases are sized at the close plus
``buy_price_buffer`` so an overnight rise rarely makes an order unaffordable; the execution
model still cuts any purchase that realized cash cannot pay for.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from pts.backtest.costs import CostModel
from pts.ops.book import Book
from pts.ops.execution import fee


@dataclass(frozen=True)
class DecisionContext:
    session: str
    first_decision: bool
    scheduled_due: bool  # no scheduled rebalance or tranche evaluated yet this calendar month
    book: Book
    closes: dict[str, float]
    weights: dict[str, float]
    params: dict
    history: list[dict]  # this portfolio's earlier decision payloads, oldest first
    cost_model: CostModel
    buy_price_buffer: float
    min_trade_notional: float


@dataclass
class Proposal:
    action: str  # TRADE or HOLD
    reason: str
    orders: list[dict]
    targets: dict[str, float]
    scheduled: bool = False
    tranche: int | None = None


def whole_shares(budget: float, closes: dict, weights: dict) -> dict[str, int]:
    """Whole shares for ``budget`` split by ``weights``: floor first, then add single shares
    where the remaining shortfall is at least half a share, while the budget allows.

    This is rounding to the nearest share within the budget, so small accounts do not keep a
    large idle cash balance from always rounding down.
    """
    q = {s: math.floor(budget * w / closes[s]) for s, w in weights.items()}
    left = budget - sum(q[s] * closes[s] for s in q)
    while True:
        gap = {s: budget * w - q[s] * closes[s] for s, w in weights.items()}
        ok = [s for s in q if closes[s] <= left + 1e-9 and gap[s] >= 0.5 * closes[s]]
        if not ok:
            return q
        best = max(ok, key=lambda s: (gap[s] / closes[s], s))
        q[best] += 1
        left -= closes[best]


def _fit_cash(orders: list[dict], book: Book, ctx: DecisionContext) -> None:
    """Cut purchases (largest notional first, one share at a time) until they fit in cash.

    Cash = current cash + sale proceeds at the close minus costs; purchases at the close plus
    the buffer, plus costs.
    """
    buf = ctx.buy_price_buffer

    def short() -> float:
        cash = book.cash
        for o in orders:
            px = ctx.closes[o["symbol"]]
            if o["side"] == "sell":
                cash += o["qty"] * px - fee(ctx.cost_model, o["symbol"], o["qty"], px, True)
            else:
                pb = px * (1 + buf)
                cash -= o["qty"] * pb + fee(ctx.cost_model, o["symbol"], o["qty"], pb, False)
        return cash

    while short() < -1e-9:
        buys = [o for o in orders if o["side"] == "buy" and o["qty"] > 0]
        if not buys:
            break
        big = max(buys, key=lambda o: (o["qty"] * ctx.closes[o["symbol"]], o["symbol"]))
        big["qty"] -= 1
    orders[:] = [o for o in orders if o["qty"] > 0]


def _orders_to(
    target_shares: dict[str, int], ctx: DecisionContext, *, allow_sells: bool, why: str
) -> list[dict]:
    orders = []
    for sym in sorted(target_shares):
        delta = target_shares[sym] - ctx.book.shares.get(sym, 0)
        if delta == 0 or (delta < 0 and not allow_sells):
            continue
        px = ctx.closes[sym]
        if abs(delta) * px < ctx.min_trade_notional:
            continue
        orders.append(
            {
                "symbol": sym,
                "side": "buy" if delta > 0 else "sell",
                "qty": abs(delta),
                "ref_close": px,
                "reason": why,
            }
        )
    _fit_cash(orders, ctx.book, ctx)
    return orders


def buy_and_hold(ctx: DecisionContext) -> Proposal:
    if ctx.first_decision:
        eq = ctx.book.equity()
        tgt = whole_shares(eq / (1 + ctx.buy_price_buffer), ctx.closes, ctx.weights)
        orders = _orders_to(tgt, ctx, allow_sells=False, why="initial purchase at target weights")
        return Proposal("TRADE" if orders else "HOLD", "initial purchase", orders, dict(ctx.weights))
    held = {s for s, q in ctx.book.shares.items() if q > 0}
    missing = [s for s in sorted(ctx.weights) if s not in held]
    first_orders = ctx.history[0].get("orders", []) if ctx.history else []
    retry = [s for s in missing if any(o["symbol"] == s for o in first_orders)]
    tried = {o["symbol"] for d in ctx.history[1:] for o in d.get("orders", [])}
    retry = [s for s in retry if s not in tried]
    if retry:
        cash_w = sum(ctx.weights[s] for s in retry)
        budget = min(ctx.book.cash, ctx.book.equity() * cash_w) / (1 + ctx.buy_price_buffer)
        tgt = whole_shares(budget, ctx.closes, {s: ctx.weights[s] / cash_w for s in retry})
        orders = _orders_to(
            tgt, ctx, allow_sells=False, why="complete the initial purchase (earlier order unfilled)"
        )
        if orders:
            return Proposal("TRADE", "complete initial purchase", orders, dict(ctx.weights))
    return Proposal("HOLD", "buy and hold: no trading after the initial purchase", [], dict(ctx.weights))


def fixed_weight(ctx: DecisionContext) -> Proposal:
    if not (ctx.first_decision or ctx.scheduled_due):
        return Proposal("HOLD", "rebalance already done this month", [], dict(ctx.weights))
    eq = ctx.book.equity()
    tgt = whole_shares(eq / (1 + ctx.buy_price_buffer), ctx.closes, ctx.weights)
    why = (
        "initial purchase at target weights" if ctx.first_decision else "monthly rebalance to target weights"
    )
    orders = _orders_to(tgt, ctx, allow_sells=True, why=why)
    p = Proposal(
        "TRADE" if orders else "HOLD",
        why if orders else why + ": no trade above the minimum size",
        orders,
        dict(ctx.weights),
    )
    p.scheduled = True
    return p


def dca(ctx: DecisionContext) -> Proposal:
    n = int(ctx.params.get("tranches", 12))
    done = sum(1 for d in ctx.history if d.get("tranche") is not None)
    if done >= n:
        return Proposal("HOLD", f"all {n} tranches invested", [], dict(ctx.weights))
    if not (ctx.first_decision or ctx.scheduled_due):
        return Proposal("HOLD", "tranche already invested this month", [], dict(ctx.weights))
    remaining = n - done
    budget = ctx.book.cash / remaining
    budget /= 1 + ctx.buy_price_buffer
    add = whole_shares(budget, ctx.closes, ctx.weights)
    tgt = {s: ctx.book.shares.get(s, 0) + add[s] for s in ctx.weights}
    orders = _orders_to(tgt, ctx, allow_sells=False, why=f"tranche {done + 1} of {n}")
    p = Proposal("TRADE" if orders else "HOLD", f"tranche {done + 1} of {n}", orders, dict(ctx.weights))
    p.tranche = done + 1
    p.scheduled = True
    return p


STRATEGIES = {"buy_and_hold": buy_and_hold, "fixed_weight": fixed_weight, "dca": dca}
