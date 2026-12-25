"""A persistent mock broker with fault injection, for offline rehearsals and tests.

State is saved to a JSON file after every change, so a restarted process sees the same
orders and positions, as it would with a real broker. Like Alpaca, it refuses a second order
with the same ``client_order_id``.

Faults (``faults`` dict, all optional):

- ``reject``: client ids (or substrings) the broker rejects on submission.
- ``lost_ack``: client ids whose submission is accepted but the reply is lost
  (``submit_order`` raises ``BrokerTimeout`` after recording the order).
- ``timeout_before``: client ids whose submission never reaches the broker
  (raises ``BrokerTimeout`` without recording).
- ``partial``: ``{client id: fraction}`` filled at the open; the rest of an opening-auction
  order expires.
- ``drift``: ``{symbol: shares}`` added to reported positions (a broker-side change the
  system did not make), to test reconciliation.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

from pts.ops.broker.base import BrokerError, BrokerTimeout, OrderRequest, OrderStatus


class MockBroker:
    name = "mock"

    def __init__(self, state_path: Path, cash: float, faults: dict | None = None) -> None:
        self.path = Path(state_path)
        self.faults = faults or {}
        if self.path.exists():
            st = json.loads(self.path.read_text())
        else:
            st = {"cash": cash, "positions": {}, "orders": {}, "seq": 0}
        self.st = st
        self._save()

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.st, indent=1, sort_keys=True))
        os.replace(tmp, self.path)

    def _hit(self, kind: str, cid: str) -> bool:
        return any(x in cid for x in self.faults.get(kind, ()))

    # -- adapter interface -------------------------------------------------------------------
    def submit_order(self, req: OrderRequest) -> OrderStatus:
        cid = req.client_order_id
        if self._hit("timeout_before", cid):
            raise BrokerTimeout(f"no reply for {cid} (request lost)")
        if cid in self.st["orders"]:
            raise BrokerError(f"client_order_id {cid} already exists")
        self.st["seq"] += 1
        status = "rejected" if self._hit("reject", cid) else "accepted"
        o = OrderStatus(
            cid,
            f"mock-{self.st['seq']:06d}",
            req.symbol,
            req.side,
            int(req.qty),
            status,
            reject_reason="mock rejection" if status == "rejected" else None,
        )
        self.st["orders"][cid] = o.to_dict()
        self._save()
        if self._hit("lost_ack", cid):
            raise BrokerTimeout(f"no reply for {cid} (order recorded by the broker)")
        if status == "rejected":
            raise BrokerError(f"order {cid} rejected: mock rejection")
        return o

    def get_order_by_client_id(self, client_order_id: str) -> OrderStatus | None:
        o = self.st["orders"].get(client_order_id)
        return None if o is None else OrderStatus(**o)

    def get_positions(self) -> dict[str, int]:
        pos = {s: int(q) for s, q in self.st["positions"].items() if q}
        for sym, d in self.faults.get("drift", {}).items():
            pos[sym] = pos.get(sym, 0) + int(d)
        return {s: q for s, q in sorted(pos.items()) if q}

    def get_cash(self) -> float:
        return float(self.st["cash"])

    def cancel_all_orders(self) -> int:
        n = 0
        for o in self.st["orders"].values():
            if o["status"] in ("new", "accepted"):
                o["status"] = "canceled"
                n += 1
        self._save()
        return n

    # -- simulated market (mock only) --------------------------------------------------------
    def simulate_open(self, opens: dict[str, float], fee_fn=None) -> list[dict]:
        """Fill every accepted opening-auction order at ``opens``; sells first."""
        done = []
        pending = [o for o in self.st["orders"].values() if o["status"] == "accepted"]
        for o in sorted(pending, key=lambda o: (o["side"] != "sell", o["client_order_id"])):
            px = opens.get(o["symbol"])
            if px is None:
                o["status"] = "expired"
                done.append(dict(o))
                continue
            frac = 1.0
            for k, f in self.faults.get("partial", {}).items():
                if k in o["client_order_id"]:
                    frac = f
            qty = math.floor(o["qty"] * frac)
            if o["side"] == "sell":
                qty = min(qty, int(self.st["positions"].get(o["symbol"], 0)))
            else:
                fee = fee_fn(o["symbol"], qty, px, False) if fee_fn else 0.0
                while qty > 0 and qty * px + fee > self.st["cash"]:
                    qty -= 1
                    fee = fee_fn(o["symbol"], qty, px, False) if fee_fn else 0.0
            fee = fee_fn(o["symbol"], qty, px, o["side"] == "sell") if (fee_fn and qty) else 0.0
            sign = 1 if o["side"] == "buy" else -1
            self.st["positions"][o["symbol"]] = int(self.st["positions"].get(o["symbol"], 0)) + sign * qty
            self.st["cash"] += -sign * qty * px - fee
            o["filled_qty"] = qty
            o["filled_avg_price"] = px if qty else None
            # an opening-auction remainder expires; filled_qty keeps any partial fill
            o["status"] = "filled" if qty == o["qty"] else "expired"
            done.append(dict(o))
        self._save()
        return done
