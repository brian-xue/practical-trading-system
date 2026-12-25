"""Simulated execution for shadow books: orders decided at close t fill at the open of t+1.

- Quantities were fixed at decision time from the close; they are not resized with the open
  (the open is unknown when an opening-auction order must be sent). The only execution-time
  changes are reductions: a sale is capped at the shares held, and purchases are cut share by
  share when realized cash (including the session's realized sale proceeds) cannot pay for
  them at the actual open plus costs.
- Sales execute before purchases, as in an opening auction where both are submitted; this is
  the only sequencing in which sale proceeds fund purchases.
- A symbol without a valid open that session does not trade; the order is recorded as
  unfilled and expires (the next decision starts from the actual book).
- Costs use ``pts.backtest.costs.CostModel`` (half spread, commission, sell fees); market impact
  is off for these small orders in liquid ETFs.
"""

from __future__ import annotations

import math

from pts.backtest.costs import CostModel
from pts.ops.book import Book


def fee(cm: CostModel, sym: str, qty: int, px: float, is_sell: bool) -> float:
    return cm.cost(sym, qty * px, px, is_sell=is_sell) if qty else 0.0


def simulate_fills(
    orders: list[dict], opens: dict[str, float], book: Book, cm: CostModel
) -> tuple[list, list]:
    """Apply orders to ``book`` at ``opens``; return (fills, unfilled)."""
    fills, unfilled = [], []
    for o in sorted((o for o in orders if o["side"] == "sell"), key=lambda o: o["symbol"]):
        sym, want = o["symbol"], int(o["qty"])
        px = opens.get(sym)
        if px is None:
            unfilled.append({**_ref(o), "unfilled_qty": want, "reason": "no valid open price"})
            continue
        qty = min(want, book.shares.get(sym, 0))
        if qty > 0:
            f = {
                "symbol": sym,
                "side": "sell",
                "qty": qty,
                "price": px,
                "fee": round(fee(cm, sym, qty, px, True), 6),
            }
            book.apply_fill(f)
            fills.append(f)
        if qty < want:
            unfilled.append(
                {**_ref(o), "unfilled_qty": want - qty, "reason": "fewer shares held than ordered"}
            )
    for o in sorted((o for o in orders if o["side"] == "buy"), key=lambda o: o["symbol"]):
        sym, want = o["symbol"], int(o["qty"])
        px = opens.get(sym)
        if px is None:
            unfilled.append({**_ref(o), "unfilled_qty": want, "reason": "no valid open price"})
            continue
        qty = want
        while qty > 0 and qty * px + fee(cm, sym, qty, px, False) > book.cash + 1e-9:
            qty = min(qty - 1, math.floor(book.cash / px))
        if qty > 0:
            f = {
                "symbol": sym,
                "side": "buy",
                "qty": qty,
                "price": px,
                "fee": round(fee(cm, sym, qty, px, False), 6),
            }
            book.apply_fill(f)
            fills.append(f)
        if qty < want:
            unfilled.append(
                {**_ref(o), "unfilled_qty": want - qty, "reason": "insufficient cash at the open"}
            )
    return fills, unfilled


def _ref(o: dict) -> dict:
    return {"symbol": o["symbol"], "side": o["side"], "ordered_qty": int(o["qty"])}
