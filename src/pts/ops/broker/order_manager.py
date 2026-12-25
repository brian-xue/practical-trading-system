"""Order lifecycle for the paper path: duplicate prevention, halt, reconciliation.

``OrderManager`` sends one portfolio's decided orders to a broker and records every step in a
separate append-only ledger (``paper_<portfolio>.jsonl``):

- Each order gets a deterministic client id
  ``<env>-<portfolio>-<decision date>-<symbol>-<side>-<seq>``. The broker refuses a second
  order with the same id, and the manager queries by id before every submission, so a restart,
  a duplicate timer run or a lost reply can never create a second order.
- After a timeout the manager does not resubmit at once; it queries. If the broker has the
  order it is recorded; if not, the next run queries again and only then submits (the same
  client id makes that safe).
- Before every submission it checks the halt switch and the reconciliation block.
  ``halt()`` cancels open orders and writes the ``HALT`` file; it never liquidates.
- ``reconcile()`` compares the broker's positions with the positions implied by the recorded
  fills. Any difference records a mismatch and blocks new orders until an operator records an
  ``unblock`` event with a reason.

``PaperMirror`` connects the manager to the shadow runner: on every run it settles the fills
of the last open, reconciles, and submits the newest decision's orders inside the
opening-auction window (Alpaca rejects opening-auction orders sent 09:28-19:00 ET).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pts.ops.broker.base import BrokerError, BrokerTimeout, OrderRequest, TradingDisabled
from pts.ops.ledger import Ledger

NY = ZoneInfo("America/New_York")
WINDOW_OPENS = time(19, 0)  # opening-auction orders accepted from 19:00 ET ...
WINDOW_CUTOFF = timedelta(minutes=2)  # ... until 09:28 ET (two minutes before the open)


def client_order_id(env: str, portfolio: str, session: str, symbol: str, side: str, seq: int = 0) -> str:
    return f"{env}-{portfolio}-{session.replace('-', '')}-{symbol}-{side}-{seq}"


class OrderManager:
    def __init__(self, broker, ledger: Ledger, *, env: str, portfolio: str, halt_path: Path) -> None:
        self.broker, self.ledger = broker, ledger
        self.env, self.portfolio = env, portfolio
        self.halt_path = Path(halt_path)

    # -- state -------------------------------------------------------------------------------
    def blocked(self) -> str | None:
        last = None
        for rec in self.ledger.records:
            if rec["kind"] in ("reconcile_mismatch", "unblock"):
                last = rec
        return last["payload"]["detail"] if last and last["kind"] == "reconcile_mismatch" else None

    def expected_positions(self) -> dict[str, int]:
        pos: dict[str, int] = {}
        for rec in self.ledger.of_kind("paper_final"):
            p = rec["payload"]
            sign = 1 if p["side"] == "buy" else -1
            pos[p["symbol"]] = pos.get(p["symbol"], 0) + sign * int(p["filled_qty"])
        return {s: q for s, q in sorted(pos.items()) if q}

    # -- actions -----------------------------------------------------------------------------
    def submit(self, session: str, orders: list[dict]) -> list[dict]:
        """Submit a decision's orders. Safe to call again after any failure or restart."""
        results = []
        for o in orders:
            cid = client_order_id(self.env, self.portfolio, session, o["symbol"], o["side"])
            if self.ledger.get(f"paper_submit:{cid}") or self.ledger.get(f"paper_final:{cid}"):
                results.append({"client_order_id": cid, "result": "already recorded"})
                continue
            if self.halt_path.exists():
                raise TradingDisabled("HALT switch is on")
            why = self.blocked()
            if why:
                raise TradingDisabled(f"trading blocked by reconciliation: {why}")
            existing = self.broker.get_order_by_client_id(cid)
            if existing is not None:
                self.ledger.append(
                    f"paper_submit:{cid}", "paper_submit", {**existing.to_dict(), "via": "query"}
                )
                results.append({"client_order_id": cid, "result": "found at broker"})
                continue
            if any(r["payload"].get("client_order_id") == cid for r in self.ledger.of_kind("submit_timeout")):
                self.ledger.append_event("resubmit_after_query", {"client_order_id": cid})
            req = OrderRequest(cid, o["symbol"], o["side"], int(o["qty"]))
            try:
                st = self.broker.submit_order(req)
            except BrokerTimeout as exc:
                self.ledger.append_event("submit_timeout", {"client_order_id": cid, "detail": str(exc)})
                found = self.broker.get_order_by_client_id(cid)
                if found is not None:
                    self.ledger.append(
                        f"paper_submit:{cid}", "paper_submit", {**found.to_dict(), "via": "query"}
                    )
                    results.append(
                        {"client_order_id": cid, "result": "accepted (reply lost, found by query)"}
                    )
                else:
                    results.append({"client_order_id": cid, "result": "unknown; will query again next run"})
                continue
            except BrokerError as exc:
                rec = self.broker.get_order_by_client_id(cid)
                payload = {
                    "client_order_id": cid,
                    "symbol": o["symbol"],
                    "side": o["side"],
                    "qty": int(o["qty"]),
                    "status": "rejected",
                    "filled_qty": 0,
                    "filled_avg_price": None,
                    "detail": str(exc),
                }
                if rec is not None:
                    payload.update(rec.to_dict())
                self.ledger.append(f"paper_final:{cid}", "paper_final", payload)
                results.append({"client_order_id": cid, "result": f"rejected: {exc}"})
                continue
            self.ledger.append(f"paper_submit:{cid}", "paper_submit", {**st.to_dict(), "via": "submit"})
            results.append({"client_order_id": cid, "result": "accepted"})
        return results

    def settle(self) -> list[dict]:
        """Record final status for every submitted order the broker has finished."""
        out = []
        for rec in self.ledger.of_kind("paper_submit"):
            cid = rec["payload"]["client_order_id"]
            if self.ledger.get(f"paper_final:{cid}"):
                continue
            st = self.broker.get_order_by_client_id(cid)
            if st is not None and st.status in ("filled", "canceled", "expired", "rejected"):
                self.ledger.append(f"paper_final:{cid}", "paper_final", st.to_dict())
                out.append(st.to_dict())
        return out

    def reconcile(self, session: str) -> dict:
        expected = self.expected_positions()
        actual = self.broker.get_positions()
        diff = {s: actual.get(s, 0) - expected.get(s, 0) for s in sorted(set(expected) | set(actual))}
        diff = {s: d for s, d in diff.items() if d}
        payload = {"session": session, "expected": expected, "broker": actual, "difference": diff}
        self.ledger.append(f"reconcile:{session}", "reconcile", payload)
        if diff:
            self.ledger.append(
                f"reconcile_mismatch:{session}",
                "reconcile_mismatch",
                {"session": session, "detail": f"positions differ by {diff}"},
            )
        return payload

    def unblock(self, reason: str) -> None:
        if not reason.strip():
            raise ValueError("an unblock needs a reason")
        self.ledger.append_event("unblock", {"detail": reason})

    def halt(self, reason: str) -> int:
        self.halt_path.parent.mkdir(parents=True, exist_ok=True)
        self.halt_path.write_text(reason + "\n")
        n = self.broker.cancel_all_orders()
        self.ledger.append_event("halt", {"detail": reason, "orders_canceled": n})
        return n


class PaperMirror:
    """Runner hook: mirror one shadow portfolio's decisions through a broker."""

    def __init__(self, broker, ledger_path: Path, *, env: str, portfolio: str, halt_path: Path) -> None:
        self.broker = broker
        self.ledger_path = Path(ledger_path)
        self.env, self.portfolio, self.halt_path = env, portfolio, Path(halt_path)

    def _manager(self, runner) -> OrderManager:
        led = Ledger(self.ledger_path, runner.provenance, clock=runner.clock)
        return OrderManager(
            self.broker, led, env=self.env, portfolio=self.portfolio, halt_path=self.halt_path
        )

    def on_session(self, runner, s: date, data: dict, decisions: dict) -> None:
        """Called once per processed session, after the decisions are recorded."""
        m = self._manager(runner)
        iso = s.isoformat()
        if s != runner.start:
            prev = runner.ledger.payload(f"decision:{self.portfolio}:{runner.cal.prev_session(s)}")
            if prev and prev["action"] == "TRADE":
                cids = [
                    client_order_id(self.env, self.portfolio, prev["session"], o["symbol"], o["side"])
                    for o in prev["orders"]
                ]
                missing = [
                    c
                    for c in cids
                    if not (m.ledger.get(f"paper_submit:{c}") or m.ledger.get(f"paper_final:{c}"))
                ]
                key = f"paper_not_sent:{prev['session']}"
                if missing and m.ledger.get(key) is None:
                    m.ledger.append(key, "paper_not_sent", {"session": prev["session"], "orders": missing})
                    runner.alert(
                        "error",
                        "paper_not_sent",
                        f"{self.portfolio} {prev['session']}: {len(missing)} not sent",
                    )
        if hasattr(self.broker, "simulate_open"):  # mock only: the market fills at this open
            key = f"mock_open:{iso}"
            if m.ledger.get(key) is None:
                opens = {sym: bar["open"] for sym, bar in data["bars"].items()}
                fills = self.broker.simulate_open(opens, fee_fn=lambda *a: _fee(runner, *a))
                m.ledger.append(key, "mock_open", {"session": iso, "orders": fills})
        m.settle()
        rec = m.ledger.get(f"reconcile:{iso}")
        rec = rec["payload"] if rec else m.reconcile(iso)
        if rec["difference"]:
            runner.alert(
                "critical",
                "paper_reconciliation",
                f"{self.portfolio} {iso}: {rec['difference']}; orders blocked",
            )

    def tick(self, runner) -> None:
        """Called on every run: submit the newest decision's orders inside the auction window."""
        now = runner.clock()
        dec = None
        for r in runner.ledger.of_kind("decision"):
            if r["payload"]["portfolio"] == self.portfolio:
                dec = r["payload"]
        if dec is None or dec["action"] != "TRADE":
            return
        s = date.fromisoformat(dec["session"])
        nxt_open = runner.cal.info(runner.cal.next_session(s)).open_utc
        # The evening window opens at 19:00 ET also after an early close.
        start = datetime.combine(s, WINDOW_OPENS, tzinfo=NY).astimezone(UTC)
        end = nxt_open - WINDOW_CUTOFF
        m = self._manager(runner)
        if now < start:
            runner.log("INFO", "paper_deferred", portfolio=self.portfolio, until=start.isoformat())
            return
        if now >= end:
            cids = [
                client_order_id(self.env, self.portfolio, dec["session"], o["symbol"], o["side"])
                for o in dec["orders"]
            ]
            if any(
                m.ledger.get(f"paper_submit:{c}") is None and m.ledger.get(f"paper_final:{c}") is None
                for c in cids
            ):
                key = f"paper_not_sent:{dec['session']}"
                if m.ledger.get(key) is None:
                    m.ledger.append(
                        key, "paper_not_sent", {"session": dec["session"], "reason": "window closed"}
                    )
                    runner.alert(
                        "error", "paper_not_sent", f"{self.portfolio} {dec['session']}: window closed"
                    )
            return
        try:
            res = m.submit(dec["session"], dec["orders"])
            runner.log("INFO", "paper_submit", portfolio=self.portfolio, results=res)
        except TradingDisabled as exc:
            key = f"paper_blocked:{dec['session']}"
            if m.ledger.get(key) is None:
                m.ledger.append(key, "paper_blocked", {"session": dec["session"], "reason": str(exc)})
                runner.alert("error", "paper_blocked", f"{self.portfolio} {dec['session']}: {exc}")


def _fee(runner, sym, qty, px, is_sell):
    from pts.ops.execution import fee

    return fee(runner.cm, sym, qty, px, is_sell)
