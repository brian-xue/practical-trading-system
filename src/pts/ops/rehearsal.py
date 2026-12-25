"""Synthetic market data and a simulated clock for offline rehearsals and tests.

Nothing here is market data. Bars come from a seeded random walk, are labelled with
``source="synthetic-rehearsal"``, and the runner accepts them only into a ledger whose
provenance is ``rehearsal``.
"""

from __future__ import annotations

import math
import random
from datetime import UTC, date, datetime, timedelta

from pts.ops.calendar import MarketCalendar

BASE = {"SPY": 600.0, "EFA": 90.0, "IEF": 95.0, "GLD": 380.0}
VOL = {"SPY": 0.011, "EFA": 0.012, "IEF": 0.004, "GLD": 0.010}


def synthetic_bars(
    cal: MarketCalendar,
    start: date,
    end: date,
    *,
    seed: int = 20270104,
    dividends: dict[tuple[str, str], float] | None = None,
    splits: dict[tuple[str, str], float] | None = None,
) -> list[dict]:
    rng = random.Random(seed)
    dividends = dividends or {}
    splits = splits or {}
    rows = []
    close = dict(BASE)
    for s in cal.sessions_between(start, end):
        iso = s.isoformat()
        for sym in sorted(BASE):
            split = splits.get((sym, iso), 1.0)
            prev = close[sym] / split
            o = prev * math.exp(rng.gauss(0, VOL[sym] * 0.3))
            c = o * math.exp(rng.gauss(0.0002, VOL[sym]))
            hi = max(o, c) * (1 + abs(rng.gauss(0, VOL[sym] * 0.3)))
            lo = min(o, c) * (1 - abs(rng.gauss(0, VOL[sym] * 0.3)))
            div = dividends.get((sym, iso), 0.0)
            rows.append(
                {
                    "symbol": sym,
                    "session": iso,
                    "open": round(o, 4),
                    "high": round(hi, 4),
                    "low": round(lo, 4),
                    "close": round(c, 4),
                    "volume": 1_000_000 + rng.randrange(500_000),
                    "div_cash": div,
                    "split_factor": split,
                    "source": "synthetic-rehearsal",
                }
            )
            close[sym] = round(c, 4)
    return rows


class SimClock:
    def __init__(self, t: datetime) -> None:
        self.t = t.astimezone(UTC)

    def __call__(self) -> datetime:
        return self.t

    def set(self, t: datetime) -> None:
        self.t = t.astimezone(UTC)


def run_times(cal: MarketCalendar, s: date, ready: timedelta, final: timedelta) -> list[datetime]:
    """Timer runs that matter for session ``s``: first data attempt, a later retry, just before
    and just after the final data attempt."""
    close = cal.info(s).close_utc
    nxt = cal.info(cal.next_session(s)).open_utc
    return [
        close + ready + timedelta(minutes=5),
        close + ready + timedelta(minutes=65),
        nxt - final - timedelta(minutes=5),
        nxt - final + timedelta(minutes=5),
    ]


# -- end-to-end scenario ----------------------------------------------------------------------
REHEARSAL_START = date(2026, 11, 16)
REHEARSAL_END = date(2027, 1, 8)
DIVIDENDS = {("IEF", "2026-12-01"): 0.30, ("SPY", "2026-12-18"): 1.95, ("EFA", "2026-12-18"): 1.10}
SPLITS = {("GLD", "2026-12-10"): 2.0}


def _at(cal: MarketCalendar, iso: str, minutes_after_close: int) -> datetime:
    return cal.info(date.fromisoformat(iso)).close_utc + timedelta(minutes=minutes_after_close)


def data_faults(cal: MarketCalendar, clock: SimClock):
    """Data-availability faults keyed by simulated time, so extra runs do not change them."""
    from pts.ops.data import DataSourceError

    def drop(rows, iso, sym):
        return [r for r in rows if not (r["session"] == iso and r["symbol"] == sym)]

    def fault(latest: str, rows: list[dict], attempt: int) -> list[dict]:
        now = clock()
        # 11-18: EFA bar late (arrives 2h30 after the close; the first attempt waits).
        if latest == "2026-11-18" and now < _at(cal, latest, 150):
            rows = drop(rows, latest, "EFA")
        # 11-19: the provider fails (HTTP error) for the first ~90 minutes.
        if latest == "2026-11-19" and now < _at(cal, latest, 210):
            raise DataSourceError("synthetic HTTP 503")
        # 11-20: GLD never arrives before the final attempt (it appears a day later).
        if now < _at(cal, "2026-11-23", 0):
            rows = drop(rows, "2026-11-20", "GLD")
        # 11-24: IEF served stale (yesterday's bar only) for the first attempt.
        if latest == "2026-11-24" and now < _at(cal, latest, 150):
            rows = drop(rows, latest, "IEF")
        # 12-16: EFA close garbled (negative) at first, corrected later.
        if latest == "2026-12-16" and now < _at(cal, latest, 150):
            rows = [
                dict(r, close=-1.0) if (r["session"] == latest and r["symbol"] == "EFA") else r for r in rows
            ]
        # 2027-01-04: SPY missing until after the final attempt (P1, P2 skip their first January
        # decision and catch up the next session).
        if latest == "2027-01-04" and now < _at(cal, "2027-01-05", 0):
            rows = drop(rows, latest, "SPY")
        return rows

    return fault


def run_scenario(state_dir, *, process_faults: bool, paper: bool = True, cfg: dict | None = None) -> dict:
    """Run the rehearsal; return a summary. ``process_faults`` adds crash, torn write,
    duplicate and concurrent runs on top of the data faults and downtime both runs share."""
    import io
    from pathlib import Path

    from pts.ops.broker.mock import MockBroker
    from pts.ops.broker.order_manager import OrderManager, PaperMirror
    from pts.ops.data import ReplaySource
    from pts.ops.ledger import Ledger, RunLock
    from pts.ops.runner import Runner, load_config

    state = Path(state_dir)
    cal = MarketCalendar()
    if cfg is None:
        cfg = load_config(Path(__file__).resolve().parents[3] / "configs" / "ops" / "shadow_v1.yaml")
    cfg = dict(cfg, start_session=REHEARSAL_START.isoformat(), version=cfg["version"] + "-rehearsal")
    rows = synthetic_bars(
        cal,
        REHEARSAL_START - timedelta(days=21),
        REHEARSAL_END + timedelta(days=7),
        dividends=DIVIDENDS,
        splits=SPLITS,
    )
    clock = SimClock(cal.info(REHEARSAL_START).close_utc)
    src = ReplaySource(rows, fault=data_faults(cal, clock))
    broker = MockBroker(
        state / "mock_broker.json",
        cash=float(cfg["capital"]),
        faults={
            "reject": ["-20261201-EFA-"],
            "lost_ack": ["-20270105-IEF-"],
            "partial": {"-20270105-EFA-": 0.5},
        },
    )
    mirror = (
        PaperMirror(
            broker, state / "ledger" / "paper_P1.jsonl", env="paper", portfolio="P1", halt_path=state / "HALT"
        )
        if paper
        else None
    )
    log = io.StringIO()

    class Crashing(Runner):
        crash_at: str | None = None

        def _decide(self, name, s, data, book):
            if self.crash_at == s.isoformat() and name == "P1":
                self.crash_at = None
                raise SystemExit("simulated process kill between records")
            return super()._decide(name, s, data, book)

    runner = Crashing(
        cfg,
        state,
        src,
        provenance="rehearsal",
        clock=clock,
        calendar=cal,
        code_version="rehearsal",
        paper=mirror,
        log_stream=log,
    )
    codes: dict[str, list[int]] = {}
    events: list[str] = []
    ready, final = timedelta(minutes=120), timedelta(minutes=60)
    down_from, down_to = _at(cal, "2026-12-08", 0), _at(cal, "2026-12-10", 100)
    for s in cal.sessions_between(REHEARSAL_START, REHEARSAL_END):
        iso = s.isoformat()
        for t in run_times(cal, s, ready, final):
            if down_from <= t <= down_to:
                continue  # host down: no runs at all
            clock.set(t)
            src.available_through = cal.latest_finished(t, timedelta(0))
            if iso == "2026-12-15" and t == run_times(cal, s, ready, final)[0]:
                (state / "HALT").write_text("rehearsal: operator halt\n")
                events.append("halt switch on before the 2026-12-15 decision")
            if iso == "2026-12-16" and t == run_times(cal, s, ready, final)[0]:
                from pts.ops.runner import resume_halt

                resume_halt(
                    state,
                    state / "ledger" / f"{cfg['version']}.jsonl",
                    "rehearsal: operator resume",
                    clock=clock,
                )
                events.append("halt switch off (ops_run.py resume)")
            if paper and iso == "2026-12-17" and t == run_times(cal, s, ready, final)[0]:
                broker.faults["drift"] = {"IEF": 5}
                events.append("broker-side position drift injected (IEF +5)")
            if paper and iso == "2026-12-22" and t == run_times(cal, s, ready, final)[0]:
                broker.faults.pop("drift", None)
                led = Ledger(state / "ledger" / "paper_P1.jsonl", "rehearsal", clock=clock)
                OrderManager(broker, led, env="paper", portfolio="P1", halt_path=state / "HALT").unblock(
                    "rehearsal: drift explained and corrected by the operator"
                )
                events.append("drift removed and an operator unblock recorded")
            if process_faults and iso == "2026-12-01" and t == run_times(cal, s, ready, final)[0]:
                runner.crash_at = iso
            try:
                code = runner.run()
            except SystemExit as exc:
                code = -9
                events.append(f"{iso}: {exc}")
            codes.setdefault(iso, []).append(code)
            if process_faults and iso == "2026-12-02" and t == run_times(cal, s, ready, final)[1]:
                with open(state / "ledger" / f"{cfg['version']}.jsonl", "ab") as fh:
                    fh.write(b'{"seq": 99999, "key": "decision:P9:2026-12-02", "kind": "deci')
                events.append("2026-12-02: torn ledger write appended (simulated kill mid-write)")
            if process_faults and iso == "2026-12-03" and t == run_times(cal, s, ready, final)[0]:
                codes[iso].append(runner.run())  # duplicate scheduled run at the same time
                with RunLock(state / "run.lock").hold():
                    codes[iso].append(runner.run())  # concurrent run while another holds the lock
                events.append("2026-12-03: duplicate run and a concurrent run while the lock was held")
    return {"codes": codes, "events": events, "cfg": cfg, "log": log.getvalue(), "broker": broker}
