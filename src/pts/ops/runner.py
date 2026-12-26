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
from pts.ops.corrections import apply_corrections, build_correction, ca_of, effective_ca, same_ca
from pts.ops.data import DataSource, DataSourceError, _bar_problem, validate_session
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
LAST_CLOSE_SESSIONS = 260  # how far back a reference close is looked for
REVISION_SESSIONS = 40  # how far back a session recorded without a bar is fetched again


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


INTEGRITY_HOLD = "INTEGRITY_HOLD"


class HoldError(LedgerCorruptError):
    """A recorded hold (restore or integrity) blocks the run; the ledger is not opened."""


def read_integrity_hold(state: Path) -> dict | None:
    p = Path(state) / INTEGRITY_HOLD
    if not p.exists():
        return None
    try:
        body = json.loads(p.read_text())
        return body if isinstance(body, dict) else {"reason": str(body)}
    except (OSError, ValueError):
        return {"reason": "unreadable INTEGRITY_HOLD file", "trusted_anchor": None}


def heartbeat_anchor_problem(state: Path, ledger: Ledger, provenance: str) -> str | None:
    """The check a run makes before it touches the ledger: the ledger head that the previous
    heartbeat saw must still be in it. Read-only; also used by ``ops-summary``."""
    hb = Path(state) / "heartbeat.json"
    if not hb.exists():
        return None
    try:
        prev = json.loads(hb.read_text())
    except (OSError, ValueError):
        return None
    anchor = prev.get("ledger_anchor")
    if not anchor or prev.get("provenance") != provenance:
        return None
    seq, _, h = str(anchor).partition(":")
    if not ledger.holds(int(seq), h):
        return (
            f"the last heartbeat saw record {seq} ({h[:12]}), which is not in the ledger: "
            "truncated, rolled back or replaced"
        )
    return None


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
        probe_publication: bool | None = None,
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
        # Read-only publication-time probe before start_session (forward runs only by default).
        self.probe_publication = provenance == "forward" if probe_publication is None else probe_publication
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
            if isinstance(exc, LedgerCorruptError):
                # The local ledger is untrusted: nothing more is written to it, and the failure
                # is persisted with the last trusted anchor so later runs stay blocked.
                self.ledger = None
                if not isinstance(exc, HoldError):
                    self._hold_integrity(f"{type(exc).__name__}: {exc}")
            self.alert("critical", type(exc).__name__, str(exc))
            self._fail_closed(f"{type(exc).__name__}: {exc}")
            code = EXIT_ERROR
        except Exception as exc:  # any failure must alert, never pass silently
            self.alert("error", type(exc).__name__, str(exc))
            code = EXIT_ERROR
        self._heartbeat(code)
        return code

    def _hold_integrity(self, reason: str) -> None:
        """Record an integrity failure once, with the anchor of the last trusted history.

        The anchor comes from the previous heartbeat, which was written while the ledger still
        verified. Until a restore installs a snapshot holding it, every run stops here."""
        if read_integrity_hold(self.state) is not None:
            return
        anchor = None
        try:
            prev = json.loads((self.state / "heartbeat.json").read_text())
            if prev.get("provenance") == self.provenance:
                anchor = prev.get("ledger_anchor")
        except (OSError, ValueError):
            pass
        body = {
            "detected_utc": self.clock().astimezone(UTC).isoformat(),
            "reason": reason[:1000],
            "ledger": self.ledger_path.name,
            "trusted_anchor": anchor,
        }
        tmp = self.state / (INTEGRITY_HOLD + ".tmp")
        tmp.write_text(json.dumps(body, indent=1) + "\n")
        tmp.replace(self.state / INTEGRITY_HOLD)

    def _fail_closed(self, reason: str) -> None:
        """Turn the HALT switch on (if off) so nothing trades until an operator resumes."""
        halt = self.state / "HALT"
        try:
            if not halt.exists():
                halt.write_text(f"fail closed: {reason}\n")
        except OSError:
            pass

    def _check_heartbeat_anchor(self) -> None:
        """The previous heartbeat names the ledger head it saw; it must still be in the ledger."""
        problem = heartbeat_anchor_problem(self.state, self.ledger, self.provenance)
        if problem:
            raise LedgerCorruptError(problem)

    def _sync_halt(self) -> None:
        """Record HALT switch changes in the ledger, and recreate a HALT file that went missing.

        Only ``ops_run.py resume`` records the switch as off; a HALT file lost in a crash or a
        restore therefore comes back instead of silently re-enabling trading."""
        halt = self.state / "HALT"
        states = self.ledger.of_kind("halt_state")
        last = states[-1]["payload"]["state"] if states else "off"
        if halt.exists() and last != "on":
            self.ledger.append_event("halt_state", {"state": "on", "reason": halt.read_text().strip()[:500]})
        elif not halt.exists() and last == "on":
            reason = states[-1]["payload"].get("reason", "")
            halt.write_text(f"recreated: the ledger records the halt switch as on ({reason})\n")
            self.alert(
                "critical",
                "halt_state_restored",
                "the ledger records HALT as on but the HALT file was missing; recreated it. "
                "Use `ops_run.py resume --reason ...` to turn it off.",
            )

    def _run(self) -> int:
        hold = self.state / "RESTORE_HOLD"
        if hold.exists():
            raise HoldError(
                "RESTORE_HOLD: the state was restored from a snapshot older than history known to "
                f"have existed ({hold.read_text().strip()[:400]}); no run until `ops_run.py accept-restore`"
            )
        ihold = read_integrity_hold(self.state)
        if ihold is not None:
            raise HoldError(
                f"INTEGRITY_HOLD since {ihold.get('detected_utc')}: {str(ihold.get('reason'))[:300]}. "
                "The local ledger is untrusted; restore a snapshot that holds the trusted anchor "
                f"{ihold.get('trusted_anchor')} (scripts/cloud/ops_shadow_restore.sh)"
            )
        self.ledger = Ledger(self.ledger_path, self.provenance, clock=self.clock)
        self._check_heartbeat_anchor()
        for note in self.ledger.recovered:
            self.ledger.append_event("recovery", {"note": note})
            self.alert("warning", "ledger_recovered", note)
        if self.provenance == "forward" and not getattr(self.source, "live", False):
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
        self._sync_halt()
        now = self.clock()
        latest = self.cal.latest_finished(now, self.ready_delay)
        if latest is None or latest < self.start:
            self.log("INFO", "nothing_to_do", latest_finished=str(latest), start=self.start.isoformat())
            if self.probe_publication:
                self._probe(now)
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

    def _probe(self, now) -> None:
        from pts.ops.probe import probe_publication

        try:
            rec = probe_publication(self.source, self.cal, self.universe, now, self.state)
        except Exception as exc:  # the probe is informational; it never fails or blocks a run
            self.log("WARNING", "publication_probe_failed", error=f"{type(exc).__name__}: {exc}"[:200])
            return
        if rec is not None:
            self.log(
                "INFO",
                "publication_probe",
                session=rec["session"],
                minutes_after_close=rec["minutes_after_close"],
                present=rec["present"],
                absent=rec["absent"],
                unknown=rec.get("unknown", []),
            )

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
        """Each symbol's latest recorded close before ``s``, divided by any split that took
        effect after it (known only from a correction, since no bar was recorded since). There is
        no age limit: an unexplained price break keeps being rejected until a split is known."""
        out: dict[str, float | None] = {}
        for sym in self.universe:
            factor, d, close = 1.0, s, None
            for _ in range(LAST_CLOSE_SESSIONS):
                if d <= self.start:
                    break
                d = self.cal.prev_session(d)
                rec = self.ledger.payload(f"data:{d}")
                if rec is None:
                    break
                bar = rec["bars"].get(sym)
                if bar is not None:
                    close = float(bar["close"]) / factor
                    break
                factor *= effective_ca(self.ledger, sym, d.isoformat())[0]
            out[sym] = close
        return out

    def _window_start(self, s: date) -> date:
        """Fetch far enough back to see a late bar for any recent session recorded without it."""
        lookback = int(self.cfg["data"].get("lookback_days", 14))
        first = s - timedelta(days=lookback)
        seen = {
            (r["payload"]["session"], r["payload"]["symbol"]) for r in self.ledger.of_kind("data_revision")
        }
        d = s
        for _ in range(REVISION_SESSIONS):
            if d <= self.start:
                break
            d = self.cal.prev_session(d)
            rec = self.ledger.payload(f"data:{d}")
            if rec and any((d.isoformat(), sym) not in seen for sym in rec["problems"]):
                first = min(first, d)
        return first

    def _acquire(self, s: date) -> dict | None:
        now = self.clock()
        final = self.cal.info(self.cal.next_session(s)).open_utc - self.final_margin
        try:
            rows = self.source.fetch(self.universe, self._window_start(s), s)
            error = None
        except DataSourceError as exc:
            rows, error = [], str(exc)
        self._check_revisions(rows, s)  # before validation: a late split changes the reference close
        good, problems = validate_session(
            rows, s, self.universe, self._last_closes(s), extreme_move=float(self.cfg["data"]["extreme_move"])
        )
        if error:
            problems = {sym: f"request failed: {error}" for sym in self.universe}
            good = {}
        status = "complete" if not problems else ("partial" if good else "missing")
        if status != "complete" and now < final:
            self.ledger.append_event("data_attempt", {"session": s.isoformat(), "problems": problems})
            if error:
                self.log("WARNING", "data_request_failed", session=s.isoformat(), detail=error)
            self.retrying = {"problems": problems, "final_attempt_utc": final.isoformat()}
            return None
        for sym, why in sorted(problems.items()):
            if why.startswith("extreme move"):
                self.alert(
                    "error",
                    "price_break",
                    f"{sym} {s}: {why}; no trading until a split or a price correction is recorded",
                    session=s.isoformat(),
                )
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
            withdrawn = False
            if old is not None and all(_close(old.get(f), r.get(f)) for f in fields):
                # Same as first recorded. That is still news if a later correction changed the
                # effective corporate action and the provider has now gone back (a withdrawal).
                if same_ca(effective_ca(self.ledger, r["symbol"], sess), ca_of(r)):
                    continue
                withdrawn = True
            new = {f: r.get(f) for f in fields}
            key = f"revision:{sess}:{r['symbol']}:{sha256(canonical(new))[:12]}"
            if self.ledger.get(key):
                self._correct(r, s, key)  # a restart after the revision was recorded
                continue
            ca = (r.get("div_cash") or 0) != 0 or (r.get("split_factor") or 1) != 1
            self.ledger.append(
                key, "data_revision", {"session": sess, "symbol": r["symbol"], "recorded": old, "served": new}
            )
            self._correct(r, s, key)
            level = "error" if (old is None and ca) else "warning"
            if old is None:
                what = "a bar for a session recorded without it" + (", with a corporate action" if ca else "")
            elif withdrawn:
                what = "the originally recorded corporate action again (an earlier revision was withdrawn)"
            else:
                what = "a changed bar"
            self.alert(
                level,
                "data_revision",
                f"{r['symbol']} {sess}: provider now serves {what}; ledger kept as recorded",
            )

    def _correct(self, served: dict, s: date, revision_key: str) -> None:
        """Record an accounting correction when a served bar's corporate action differs from the
        one the books applied for that session (see ``pts.ops.corrections``)."""
        sym, ex = served["symbol"], served["session"]
        if date.fromisoformat(ex) < self.start or _bar_problem(served, None, float("inf")):
            return
        corr = build_correction(
            self.ledger, self.cal, list(self.cfg["portfolios"]), self.start, sym, ex, served, s, revision_key
        )
        if corr is None:
            return
        n = sum(
            1
            for r in self.ledger.of_kind("ca_correction")
            if r["payload"]["symbol"] == sym and r["payload"]["ex_session"] == ex
        )
        self.ledger.append(f"ca_correction:{sym}:{ex}:{n}", "ca_correction", corr)
        self.alert(
            "error",
            "ca_correction",
            f"{sym} {ex}: corporate action now {corr['corrected']} (was {corr['previous']}); books corrected "
            f"in {s}, earlier decisions unchanged",
            session=s.isoformat(),
        )

    def _corrections(self, name: str, s: date) -> list[dict]:
        return corrections_to_apply(self.ledger, name, s)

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
            prev_book,
            orders,
            data,
            self.universe,
            self.cm,
            int(self.cfg["risk"].get("stale_mark_limit", 5)),
            corrections=self._corrections(name, s),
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
            ihold = read_integrity_hold(self.state)
            if ihold is not None:
                # Keep pointing at the last trusted history, never at the untrusted ledger.
                anchor = ihold.get("trusted_anchor")
            hb = {
                "integrity_hold": ihold is not None,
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


def resume_halt(
    state: Path, ledger_path: Path, reason: str, clock: Callable[[], datetime] | None = None
) -> None:
    """Turn the HALT switch off: record it in the ledger first, then remove the file. Removing the
    file alone does not resume trading, because the next run restores a halt the ledger records."""
    if not reason.strip():
        raise ValueError("a reason is required")
    if (state / "RESTORE_HOLD").exists():
        raise ValueError("RESTORE_HOLD is set: review the restore and run accept-restore first")
    if (state / INTEGRITY_HOLD).exists():
        raise ValueError(
            "INTEGRITY_HOLD is set: the local ledger is untrusted; restore a verified snapshot first"
        )
    with RunLock(state / "run.lock").hold():
        if ledger_path.exists():
            prov = json.loads(ledger_path.read_text().splitlines()[0])["provenance"]
            led = Ledger(ledger_path, prov, clock=clock) if clock else Ledger(ledger_path, prov)
            on = led.of_kind("halt_state")
            if on and on[-1]["payload"]["state"] == "on":
                led.append_event("halt_state", {"state": "off", "reason": reason.strip()[:500]})
        halt = state / "HALT"
        if halt.exists():
            halt.unlink()


def _close(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)))


def corrections_to_apply(ledger: Ledger, name: str, s: date) -> list[dict]:
    return [
        {
            "key": r["key"],
            "symbol": r["payload"]["symbol"],
            "portfolio_entry": r["payload"]["portfolios"][name],
        }
        for r in ledger.of_kind("ca_correction")
        if r["payload"]["apply_session"] == s.isoformat()
    ]


def settle_book(
    prev_book: Book,
    orders: list[dict],
    data: dict,
    universe: list[str],
    cm,
    stale_limit: int,
    corrections: list[dict] | None = None,
) -> dict:
    """Pure: late corporate-action corrections, then the session's corporate actions, fills at
    the open and marks at the close."""
    orders = copy.deepcopy(orders)
    book = prev_book.copy()
    applied = apply_corrections(book, orders, corrections or [])
    prev_book = book.copy()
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
    out = {"ca_corrections": applied} if applied else {}
    return {
        **out,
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
        again = settle_book(prev, orders, data, universe, cm, limit, corrections_to_apply(ledger, name, s))
        for k in ("fills", "unfilled", "corporate_actions", "book", "ca_corrections"):
            if canonical(again.get(k)) != canonical(p.get(k)):
                problems.append(f"book:{name}:{s}: recomputed {k} differs")
    for rec in ledger.of_kind("ca_correction"):
        c = rec["payload"]
        rev = ledger.payload(c["source_revision"])
        served = dict(rev["served"], symbol=c["symbol"], session=c["ex_session"]) if rev else None
        again = (
            build_correction(
                ledger,
                cal,
                list(cfg["portfolios"]),
                start,
                c["symbol"],
                c["ex_session"],
                served,
                date.fromisoformat(c["apply_session"]),
                c["source_revision"],
                before_seq=rec["seq"],
            )
            if served
            else None
        )
        if again is None or canonical(again) != canonical(c):
            problems.append(f"{rec['key']}: recomputed correction differs")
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
