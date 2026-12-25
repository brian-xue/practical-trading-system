"""Decision-time risk checks for proposed orders, and the halt switch.

Checks, in order (each intervention is recorded in the decision):

1. Universe: orders only in configured symbols (otherwise the decision is rejected).
2. Long only: a sale may not exceed the shares held (cut).
3. Single-name limit: a purchase may not take a name above ``max_weight`` of equity at the
   decision-time close (purchases cut one share at a time). This is a guard against sizing
   errors, not a strategy rule: a holding that drifts above the limit through price moves is
   reported, never sold automatically, because P0 is buy and hold by definition.
4. No leverage: purchases at close x (1 + buffer) plus costs must fit in cash plus sale
   proceeds (purchases cut). The execution model repeats the check with realized prices.
5. Fat-finger limits: one order above ``max_order_fraction`` of equity, or total traded notional
   above ``max_turnover`` x equity, rejects the whole decision and raises an alert.

The halt switch (a file named ``HALT`` in the state directory, or ``halt: true`` in the config)
turns every decision into ``HALTED`` with no orders. It never liquidates anything.
"""

from __future__ import annotations

from pts.ops.book import Book
from pts.ops.execution import fee


class DecisionRejected(Exception):
    def __init__(self, rule: str, detail: str) -> None:
        super().__init__(f"{rule}: {detail}")
        self.rule, self.detail = rule, detail


def check_orders(
    orders: list[dict], book: Book, closes: dict[str, float], universe: list[str], risk: dict, cm
) -> list[dict]:
    """Mutate ``orders`` in place; return interventions. Raises ``DecisionRejected``."""
    iv: list[dict] = []
    eq = book.equity()
    for o in orders:
        if o["symbol"] not in universe:
            raise DecisionRejected("universe", f"{o['symbol']} is not in the configured universe")
    for o in orders:
        if o["side"] == "sell" and o["qty"] > book.shares.get(o["symbol"], 0):
            held = book.shares.get(o["symbol"], 0)
            iv.append(_iv("long_only", o, f"sale cut from {o['qty']} to {held} shares held"))
            o["qty"] = held
    cap = risk.get("max_weight")
    if cap:
        for o in orders:
            if o["side"] != "buy":
                continue
            px = closes[o["symbol"]]
            cur = book.shares.get(o["symbol"], 0)
            before = o["qty"]
            while o["qty"] > 0 and (cur + o["qty"]) * px > cap * eq + 1e-9:
                o["qty"] -= 1
            if o["qty"] < before:
                iv.append(_iv("max_weight", o, f"purchase cut from {before} to {o['qty']} (limit {cap:.0%})"))
        for sym, q in book.shares.items():
            if q and book.marks.get(sym) and q * book.marks[sym] > cap * eq + 1e-9:
                iv.append(
                    {
                        "rule": "max_weight_passive",
                        "symbol": sym,
                        "effect": "reported",
                        "detail": f"holding at {q * book.marks[sym] / eq:.1%} after price moves; not sold",
                    }
                )
    buf = float(risk.get("buy_price_buffer", 0.0))
    cash = book.cash
    for o in orders:
        if o["side"] == "sell" and o["qty"]:
            px = closes[o["symbol"]]
            cash += o["qty"] * px - fee(cm, o["symbol"], o["qty"], px, True)
    for o in sorted((o for o in orders if o["side"] == "buy"), key=lambda o: o["symbol"]):
        pb = closes[o["symbol"]] * (1 + buf)
        before = o["qty"]
        while o["qty"] > 0 and o["qty"] * pb + fee(cm, o["symbol"], o["qty"], pb, False) > cash + 1e-9:
            o["qty"] -= 1
        if o["qty"] < before:
            iv.append(_iv("cash", o, f"purchase cut from {before} to {o['qty']} to avoid leverage"))
        cash -= o["qty"] * pb + fee(cm, o["symbol"], o["qty"], pb, False)
    orders[:] = [o for o in orders if o["qty"] > 0]
    if eq > 0:
        mof = risk.get("max_order_fraction")
        for o in orders:
            n = o["qty"] * closes[o["symbol"]]
            if mof and n > mof * eq + 1e-9:
                raise DecisionRejected(
                    "max_order_fraction", f"{o['symbol']} order ${n:,.2f} > {mof:.0%} of equity"
                )
        mt = risk.get("max_turnover")
        total = sum(o["qty"] * closes[o["symbol"]] for o in orders)
        if mt and total > mt * eq + 1e-9:
            raise DecisionRejected("max_turnover", f"traded notional ${total:,.2f} > {mt:.2f} x equity")
    return iv


def _iv(rule: str, o: dict, detail: str) -> dict:
    return {"rule": rule, "symbol": o["symbol"], "side": o["side"], "effect": "cut", "detail": detail}
