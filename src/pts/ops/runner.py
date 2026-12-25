"""One unattended run of the shadow system: catch up every finished session, then stop.

A run is safe to start at any time and any number of times (a timer starts it every 30
minutes). It takes an exclusive lock, opens the append-only ledger, and processes each
finished session in order from the first session that is not yet marked done:

1. ``data:S``: fetch and validate the session's bars. If anything is missing it waits (exit
   75, retry later) until the final data attempt, ``final_data_minutes`` before the next open;
   after that it records what it has, and missing symbols are treated as missing for the
   session (no fills, carried marks, decisions skipped).
2. ``book:P:S`` for each portfolio: corporate actions on the ex-date, fills at the open for
   orders decided at the previous close, marks at the close.
3. ``decision:P:S`` for each portfolio: the strategy's proposal at the close, the risk checks,
   and the final orders for the next open. A decision written after its deadline
   (``decision_deadline_minutes`` before the next open) is recorded as MISSED with no orders,
   because in a real account those orders could no longer reach the opening auction. A halt
   switch records HALTED; missing data records SKIP.
4. ``session_done:S`` and the daily report.

Every record is keyed and immutable: a restart recomputes the same payload and the ledger
skips it; a different payload for an existing key stops the run with an alert instead of
overwriting history. Wall-clock times live only in each record's ``written_at`` so payloads
are reproducible.

Exit codes: 0 done or nothing to do; 75 data not ready yet (retry later); 1 error (alert).
"""

from __future__ import annotations

import copy
import json
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import yaml

from pts.backtest.costs import CostModel
from pts.ops.book import Book
from pts.ops.calendar import MarketCalendar
from pts.ops.data import DataSource, DataSourceError, fetch_window, validate_session
from pts.ops.execution import simulate_fills
from pts.ops.ledger import (
    ImmutableRecordError,
    Ledger,
    LedgerCorruptError,
    LockHeldError,
    RunLock,
    canonical,
    sha256,
)
from pts.ops.risk import DecisionRejected, check_orders
from pts.ops.strategies import STRATEGIES, DecisionContext

STRATEGY_VERSION = "ops-strategies-v1"
EXIT_OK, EXIT_ERROR, EXIT_RETRY = 0, 1, 75
EVALUATED = ("TRADE", "HOLD")


def load_config(path: Path) -> dict:
    cfg = yaml.safe_load(Path(path).read_text())
    w = cfg["weights"]
    if set(w) != set(cfg["universe"]) or abs(sum(w.values()) - 1.0) > 1e-9:
        raise ValueError("weights must cover exactly the universe and sum to 1")
    for p in cfg["portfolios"].values():
        if p["strategy"] not in STRATEGIES:
            raise ValueError(f"unknown strategy {p['strategy']!r}")
    return cfg


def config_sha(cfg: dict) -> str:
    return sha256(canonical(cfg))


class Runner:
    def __init__(
        self,
        cfg: dict,
        state_dir: Path,
        source: DataSource,
        *,
        provenance: str = "forward",
        clock: Callable[[], datetime] | None = None,
        calendar: MarketCalendar | None = None,
        code_version: str = "unknown",
        paper=None,
        log_stream=None,
    ) -> None:
        self.cfg = cfg
        self.state = Path(state_dir)
        self.source = source
        self.provenance = provenance
        self.clock = clock or (lambda: datetime.now(UTC))
        self.cal = calendar or MarketCalendar(cfg.get("calendar", "XNYS"))
        self.code_version = code_version
        self.paper = paper
        self.log_stream = log_stream if log_stream is not None else sys.stdout
        self.universe = list(cfg["universe"])
        self.weights = dict(cfg["weights"])
        self.cm = CostModel.from_dict(cfg.get("costs"))
        self.start = date.fromisoformat(str(cfg["start_session"]))
        self.ready_delay = timedelta(minutes=int(cfg["data"]["ready_delay_minutes"]))
        self.final_margin = timedelta(minutes=int(cfg["data"]["final_data_minutes"]))
        self.decision_margin = timedelta(minutes=int(cfg["decision_deadline_minutes"]))
        self.ledger_path = self.state / "ledger" / f"{cfg['version']}.jsonl"
        self.ledger: Ledger | None = None
        self.retrying: dict | None = None

    # -- logging and alerts -----------------------------------------------------------------
    def log(self, severity: str, event: str, **fields) -> None:
        now = self.clock().astimezone(UTC).isoformat()
        line = {"time": now, "severity": severity, "event": event, "provenance": self.provenance, **fields}
        text = json.dumps(line, sort_keys=True, default=str)
        print(text, file=self.log_stream, flush=True)
        logs = self.state / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        with open(logs / f"{now[:10]}.jsonl", "a") as fh:
            fh.write(text + "\n")

    def alert(self, level: str, code: str, message: str, **fields) -> None:
        """Record an alert in the ledger (when open), alerts.jsonl and the log (PTS_ALERT token)."""
        payload = {"level": level, "code": code, "message": message, **fields}
        if self.ledger is not None:
            try:
                self.ledger.append_event("alert", payload)
            except Exception:  # the alert itself must still reach the log
                pass
        with open(self.state / "alerts.jsonl", "a") as fh:
            fh.write(json.dumps({"time": self.clock().astimezone(UTC).isoformat(), **payload}) + "\n")
        self.log(
            "ERROR" if level in ("error", "critical") else "WARNING", "alert", marker="PTS_ALERT", **payload
        )

    # -- entry point ------------------------------------------------------------------------
    def run(self) -> int:
        self.state.mkdir(parents=True, exist_ok=True)
        try:
            with RunLock(self.state / "run.lock").hold():
                code = self._run()
        except LockHeldError:
            self.log("INFO", "skipped", reason="another run holds the lock")
            return EXIT_OK
        except (LedgerCorruptError, ImmutableRecordError) as exc:
            self.alert("critical", type(exc).__name__, str(exc))
            code = EXIT_ERROR
        except Exception as exc:  # any failure must alert, never pass silently
            self.alert("error", type(exc).__name__, str(exc))
            code = EXIT_ERROR
        self._heartbeat(code)
        return code

    def _run(self) -> int:
        self.ledger = Ledger(self.ledger_path, self.provenance, clock=self.clock)
        for note in self.ledger.recovered:
            self.ledger.append_event("recovery", {"note": note})
            self.alert("warning", "ledger_recovered", note)
        if self.provenance == "forward" and self.source.name == "replay":
            raise ValueError("a forward ledger needs a live data source, not replayed or synthetic data")
        if self.provenance == "rehearsal" and self.source.name != "replay":
            raise ValueError("a rehearsal ledger runs on replayed or synthetic data only")
        if not self.cal.is_session(self.start):
            raise ValueError(f"start_session {self.start} is not a trading session")
        self.ledger.append(
            f"config:{self.cfg['version']}",
            "config",
            {"version": self.cfg["version"], "config": self.cfg, "config_sha256": config_sha(self.cfg)},
        )
        for name, p in sorted(self.cfg["portfolios"].items()):
            self.ledger.append(
                f"init:{name}",
                "init",
                {
                    "portfolio": name,
                    "strategy": p["strategy"],
                    "params": p.get("params", {}),
                    "capital": float(self.cfg["capital"]),
                    "start_session": self.start.isoformat(),
                },
            )
        now = self.clock()
        latest = self.cal.latest_finished(now, self.ready_delay)
        if latest is None or latest < self.start:
            self.log("INFO", "nothing_to_do", latest_finished=str(latest), start=self.start.isoformat())
            self._paper_tick()
            return EXIT_OK
        todo = [s for s in self.cal.sessions_between(self.start, latest) if not self._done(s)]
        for s in todo:
            if not self._process(s):
                self.log("INFO", "waiting_for_data", session=s.isoformat(), **(self.retrying or {}))
                self._paper_tick()
                return EXIT_RETRY
        self._paper_tick()
        self.log("INFO", "run_complete", processed=[s.isoformat() for s in todo])
        return EXIT_OK

    def _paper_tick(self) -> None:
        if self.paper is not None:
            self.paper.tick(self)

    def _done(self, s: date) -> bool:
        return self.ledger.get(f"session_done:{s}") is not None

    # -- one session ------------------------------------------------------------------------
    def _process(self, s: date) -> bool:
        data = self.ledger.payload(f"data:{s}") or self._acquire(s)
        if data is None:
            return False
        decisions = {}
        for name in sorted(self.cfg["portfolios"]):
            book = self._settle(name, s, data)
            decisions[name] = self._decide(name, s, data, book)
        if self.paper is not None:
            self.paper.on_session(self, s, data, decisions)
        self.ledger.append(
            f"session_done:{s}",
            "session_done",
            {
                "session": s.isoformat(),
                "data_status": data["status"],
                "actions": {n: d["action"] for n, d in decisions.items()},
            },
        )
        from pts.ops.report import write_daily_report

        write_daily_report(self, s)
        self.log(
            "INFO",
            "session_done",
            session=s.isoformat(),
            actions={n: d["action"] for n, d in decisions.items()},
        )
        return True

    def _last_closes(self, s: date) -> dict[str, float | None]:
        out: dict[str, float | None] = {sym: None for sym in self.universe}
        d = s
        for _ in range(10):
            if d <= self.start:
                break
            d = self.cal.prev_session(d)
            rec = self.ledger.payload(f"data:{d}")
            if rec is None:
                break
            for sym, bar in rec["bars"].items():
                if out.get(sym) is None:
                    out[sym] = bar["close"]
            if all(v is not None for v in out.values()):
                break
        return out

    def _acquire(self, s: date) -> dict | None:
        now = self.clock()
        final = self.cal.info(self.cal.next_session(s)).open_utc - self.final_margin
        lookback = int(self.cfg["data"].get("lookback_days", 14))
        try:
            rows = fetch_window(self.source, self.universe, s, lookback)
            error = None
        except DataSourceError as exc:
            rows, error = [], str(exc)
        good, problems = validate_session(
            rows, s, self.universe, self._last_closes(s), extreme_move=float(self.cfg["data"]["extreme_move"])
        )
        if error:
            problems = {sym: f"request failed: {error}" for sym in self.universe}
            good = {}
        self._check_revisions(rows, s)
        status = "complete" if not problems else ("partial" if good else "missing")
        if status != "complete" and now < final:
            self.ledger.append_event("data_attempt", {"session": s.isoformat(), "problems": problems})
            if error:
                self.log("WARNING", "data_request_failed", session=s.isoformat(), detail=error)
            self.retrying = {"problems": problems, "final_attempt_utc": final.isoformat()}
            return None
        if status != "complete":
            self.alert(
                "error" if status == "missing" else "warning",  # no price at all: likely a key or outage
                "data_" + status,
                f"{s}: recorded without {sorted(problems)}",
                session=s.isoformat(),
            )
        payload = {
            "session": s.isoformat(),
            "status": status,
            "source": self.source.name,
            "bars": {k: good[k] for k in sorted(good)},
            "problems": {k: problems[k] for k in sorted(problems)},
            "snapshot_id": sha256(canonical({k: good[k] for k in sorted(good)}))[:16],
            "session_close_utc": self.cal.info(s).close_utc.isoformat(),
        }
        self.ledger.append(f"data:{s}", "data", payload)
        return payload

    def _check_revisions(self, rows: list[dict], s: date) -> None:
        """Compare re-served earlier bars with the recorded ones; record each difference once."""
        for r in rows:
            sess = r["session"]
            if sess >= s.isoformat():
                continue
            rec = self.ledger.payload(f"data:{sess}")
            if rec is None:
                continue
            old = rec["bars"].get(r["symbol"])
            fields = ("open", "close", "div_cash", "split_factor")
            if old is not None and all(_close(old.get(f), r.get(f)) for f in fields):
                continue
            new = {f: r.get(f) for f in fields}
            key = f"revision:{sess}:{r['symbol']}:{sha256(canonical(new))[:12]}"
            if self.ledger.get(key):
                continue
            ca = (r.get("div_cash") or 0) != 0 or (r.get("split_factor") or 1) != 1
            self.ledger.append(
                key, "data_revision", {"session": sess, "symbol": r["symbol"], "recorded": old, "served": new}
            )
            level = "error" if (old is None and ca) else "warning"
            if old is None:
                what = "a bar for a session recorded without it" + (", with a corporate action" if ca else "")
            else:
                what = "a changed bar"
            self.alert(
                level,
                "data_revision",
                f"{r['symbol']} {sess}: provider now serves {what}; ledger kept as recorded",
            )

    def _settle(self, name: str, s: date, data: dict) -> Book:
        key = f"book:{name}:{s}"
        rec = self.ledger.payload(key)
        if rec is not None:
            return Book.from_dict(rec["book"])
        if s == self.start:
            prev_book = Book(name, float(self.cfg["capital"]))
            orders, orders_from = [], None
        else:
            prev = self.cal.prev_session(s)
            prev_book = Book.from_dict(self.ledger.payload(f"book:{name}:{prev}")["book"])
            dec = self.ledger.payload(f"decision:{name}:{prev}")
            orders = copy.deepcopy(dec["orders"]) if dec else []
            orders_from = f"decision:{name}:{prev}"
        payload = settle_book(
            prev_book, orders, data, self.universe, self.cm, int(self.cfg["risk"].get("stale_mark_limit", 5))
        )
        payload = {"portfolio": name, "session": s.isoformat(), "orders_from": orders_from, **payload}
        book = Book.from_dict(payload["book"])
        stale, unfilled = payload["stale_marks"], payload["unfilled"]
        limit = int(self.cfg["risk"].get("stale_mark_limit", 5))
        self.ledger.append(key, "book", payload)
        if stale:
            self.alert("warning", "stale_marks", f"{name} {s}: {stale} carried more than {limit} sessions")
        if unfilled:
            self.log("WARNING", "unfilled_orders", portfolio=name, session=s.isoformat(), unfilled=unfilled)
        return book

    def _history(self, name: str, s: date) -> list[dict]:
        out = []
        for rec in self.ledger.of_kind("decision"):
            p = rec["payload"]
            if p["portfolio"] == name and p["session"] < s.isoformat() and p["action"] in EVALUATED:
                out.append(p)
        return out

    def _decide(self, name: str, s: date, data: dict, book: Book) -> dict:
        key = f"decision:{name}:{s}"
        rec = self.ledger.payload(key)
        if rec is not None:
            return rec
        pcfg = self.cfg["portfolios"][name]
        deadline = self.cal.decision_deadline_utc(s, self.decision_margin)
        hist = self._history(name, s)
        base = {
            "portfolio": name,
            "session": s.isoformat(),
            "strategy": pcfg["strategy"],
            "strategy_version": STRATEGY_VERSION,
            "config_version": self.cfg["version"],
            "config_sha256": config_sha(self.cfg),
            "code_version": self.code_version,
            "data_record": f"data:{s}",
            "data_snapshot_id": data["snapshot_id"],
            "data_status": data["status"],
            "decision_deadline_utc": deadline.isoformat(),
            "book_before": book.to_dict(),
            "equity": round(book.equity(), 6),
            "targets": dict(self.weights),
            "proposed_orders": [],
            "risk_interventions": [],
            "orders": [],
            "scheduled": False,
            "tranche": None,
        }
        missing = sorted(set(self.universe) - set(data["bars"]))
        halted = bool(self.cfg.get("halt")) or (self.state / "HALT").exists()
        if self.provenance != "reconstruction" and self.clock() > deadline:
            out = {
                **base,
                "action": "MISSED",
                "reason": "decision would be written after its deadline; no orders",
            }
            self.alert("warning", "decision_missed", f"{name} {s}: past the deadline {deadline.isoformat()}")
        elif halted:
            out = {**base, "action": "HALTED", "reason": "trading halted by the HALT switch; no orders"}
        elif missing:
            out = {**base, "action": "SKIP", "reason": f"missing or rejected data for {missing}; no orders"}
        else:
            prop, orders, iv, action, reason = evaluate(self.cfg, name, s, data, book, hist, self.cm)
            if action == "REJECTED":
                self.alert("error", "decision_rejected", f"{name} {s}: {reason}")
            out = {
                **base,
                "action": action,
                "reason": reason,
                "proposed_orders": prop.orders,
                "risk_interventions": iv,
                "orders": orders,
                "scheduled": prop.scheduled if action in EVALUATED else False,
                "tranche": prop.tranche if action in EVALUATED else None,
                "first_decision": not hist,
            }
        self.ledger.append(key, "decision", out)
        return out

    def _heartbeat(self, code: int) -> None:
        try:
            last = anchor = None
            if self.ledger is not None:
                done = self.ledger.of_kind("session_done")
                last = done[-1]["payload"]["session"] if done else None
                anchor = f"{len(self.ledger.records) - 1}:{self.ledger.head}" if self.ledger.records else None
            hb = {
                "time": self.clock().astimezone(UTC).isoformat(),
                "exit_code": code,
                "last_session_done": last,
                "provenance": self.provenance,
                "code_version": self.code_version,
                "ledger_anchor": anchor,
            }
            (self.state / "heartbeat.json").write_text(json.dumps(hb, indent=1) + "\n")
            self.log("INFO", "heartbeat", **hb)
        except Exception:
            pass


def _close(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)))


def settle_book(
    prev_book: Book, orders: list[dict], data: dict, universe: list[str], cm, stale_limit: int
) -> dict:
    """Pure: corporate actions, fills at the open and marks at the close for one session."""
    orders = copy.deepcopy(orders)
    book = prev_book.copy()
    actions = []
    for sym in universe:
        bar = data["bars"].get(sym)
        if bar is None:
            continue
        split, div = float(bar.get("split_factor") or 1.0), float(bar.get("div_cash") or 0.0)
        ca = book.apply_corporate_action(sym, split, div, bar["close"])
        if split != 1.0:
            if sym in prev_book.marks and not prev_book.shares.get(sym):
                book.marks[sym] = book.marks[sym] / split
            for o in orders:
                if o["symbol"] == sym:
                    o["qty"] = int(o["qty"] * split + 1e-9)
                    o["ref_close"] = o["ref_close"] / split
                    o["split_adjusted"] = split
        if ca:
            actions.append(ca)
    opens = {sym: bar["open"] for sym, bar in data["bars"].items()}
    fills, unfilled = simulate_fills([o for o in orders if o["qty"] > 0], opens, book, cm)
    closes = {sym: bar["close"] for sym, bar in data["bars"].items()}
    carried = book.apply_marks(closes, universe)
    stale = sorted(x for x in universe if book.shares.get(x, 0) and book.mark_age.get(x, 0) > stale_limit)
    return {
        "corporate_actions": actions,
        "fills": fills,
        "unfilled": unfilled,
        "carried_marks": carried,
        "stale_marks": stale,
        "book": book.to_dict(),
        "cash": round(book.cash, 6),
        "equity": round(book.equity(), 6),
    }


def evaluate(cfg: dict, name: str, s: date, data: dict, book: Book, hist: list[dict], cm):
    """Pure: the strategy's proposal and the risk checks for one evaluated decision."""
    universe = list(cfg["universe"])
    pcfg = cfg["portfolios"][name]
    closes = {sym: data["bars"][sym]["close"] for sym in universe}
    month = s.isoformat()[:7]
    ctx = DecisionContext(
        session=s.isoformat(),
        first_decision=not hist,
        scheduled_due=not any(h.get("scheduled") and h["session"][:7] == month for h in hist),
        book=book.copy(),
        closes=closes,
        weights=dict(cfg["weights"]),
        params=pcfg.get("params", {}),
        history=hist,
        cost_model=cm,
        buy_price_buffer=float(cfg["risk"]["buy_price_buffer"]),
        min_trade_notional=float(cfg["min_trade_notional"]),
    )
    prop = STRATEGIES[pcfg["strategy"]](ctx)
    orders = copy.deepcopy(prop.orders)
    try:
        iv = check_orders(orders, book, closes, universe, cfg["risk"], cm)
        return prop, orders, iv, ("TRADE" if orders else "HOLD"), prop.reason
    except DecisionRejected as exc:
        iv = [{"rule": exc.rule, "effect": "rejected", "detail": exc.detail}]
        return prop, [], iv, "REJECTED", f"risk check rejected the decision: {exc}"


def audit(ledger: Ledger, cfg: dict, cal: MarketCalendar) -> list[str]:
    """Recompute every book and every evaluated decision from the recorded data; list differences."""
    problems = list(ledger.verify())
    cm = CostModel.from_dict(cfg.get("costs"))
    universe = list(cfg["universe"])
    start = date.fromisoformat(str(cfg["start_session"]))
    limit = int(cfg["risk"].get("stale_mark_limit", 5))
    for rec in ledger.of_kind("book"):
        p = rec["payload"]
        name, s = p["portfolio"], date.fromisoformat(p["session"])
        data = ledger.payload(f"data:{s}")
        if s == start:
            prev, orders = Book(name, float(cfg["capital"])), []
        else:
            prv = cal.prev_session(s)
            prev = Book.from_dict(ledger.payload(f"book:{name}:{prv}")["book"])
            dec = ledger.payload(f"decision:{name}:{prv}")
            orders = dec["orders"] if dec else []
        again = settle_book(prev, orders, data, universe, cm, limit)
        for k in ("fills", "unfilled", "corporate_actions", "book"):
            if canonical(again[k]) != canonical(p[k]):
                problems.append(f"book:{name}:{s}: recomputed {k} differs")
    for rec in ledger.of_kind("decision"):
        p = rec["payload"]
        if p["action"] not in (*EVALUATED, "REJECTED"):
            if p["orders"]:
                problems.append(f"decision:{p['portfolio']}:{p['session']}: {p['action']} with orders")
            continue
        s = date.fromisoformat(p["session"])
        hist = [
            r["payload"]
            for r in ledger.of_kind("decision")
            if r["payload"]["portfolio"] == p["portfolio"]
            and r["payload"]["session"] < p["session"]
            and r["payload"]["action"] in EVALUATED
        ]
        book = Book.from_dict(p["book_before"])
        _, orders, _, action, _ = evaluate(
            cfg, p["portfolio"], s, ledger.payload(f"data:{s}"), book, hist, cm
        )
        if action != p["action"] or canonical(orders) != canonical(p["orders"]):
            problems.append(f"decision:{p['portfolio']}:{p['session']}: recomputed decision differs")
    return problems
