"""Phase 5 v1.1: corporate actions whose ex-date bar arrives after the decision deadline.

The forward record keeps what was known at each decision. A bar that arrives later can still
carry a split or a dividend that changes what the book holds, so the correction is recorded as a
separate ``ca_correction`` event, applied once to the book of the session in which it was
detected, and never changes an earlier decision.
"""

from __future__ import annotations

import io
from datetime import date, timedelta
from pathlib import Path

import pytest

from pts.ops.calendar import MarketCalendar
from pts.ops.data import ReplaySource
from pts.ops.ledger import Ledger
from pts.ops.rehearsal import SimClock, synthetic_bars
from pts.ops.runner import EXIT_OK, EXIT_RETRY, Runner, audit, load_config

ROOT = Path(__file__).resolve().parents[1]
CAL = MarketCalendar()
CFG = load_config(ROOT / "configs" / "ops" / "shadow_v1.yaml")
START = date(2026, 11, 30)
END = date(2027, 1, 8)
READY = timedelta(minutes=125)


def bars(splits=None, dividends=None):
    return synthetic_bars(
        CAL, START - timedelta(days=21), END + timedelta(days=10), splits=splits, dividends=dividends
    )


def late(*items: tuple[str, str], days: int = 1):
    """Hide each (symbol, session) bar until ``days`` sessions after it."""
    hide = {
        (sym, iso): CAL.sessions_between(
            date.fromisoformat(iso), date.fromisoformat(iso) + timedelta(days=10)
        )[days]
        for sym, iso in items
    }

    def fault(latest: str, rows: list[dict], attempt: int) -> list[dict]:
        out = []
        for r in rows:
            until = hide.get((r["symbol"], r["session"]))
            if until is not None and latest < until.isoformat():
                continue
            out.append(r)
        return out

    return fault


def run(state: Path, rows, fault=None, last: date = END, edit=None):
    cfg = dict(CFG, start_session=START.isoformat(), version="test-v1")
    clock = SimClock(CAL.info(START).close_utc)
    src = ReplaySource(rows, fault=fault)
    r = Runner(
        cfg,
        state,
        src,
        provenance="rehearsal",
        clock=clock,
        calendar=CAL,
        code_version="t",
        log_stream=io.StringIO(),
    )
    for s in CAL.sessions_between(START, last):
        if edit:
            edit(s, src)
        t = CAL.info(s).close_utc + READY
        clock.set(t)
        src.available_through = CAL.latest_finished(t, timedelta(0))
        code = r.run()
        if code == EXIT_RETRY:  # a late bar: the final attempt before the next open records it
            clock.set(CAL.info(CAL.next_session(s)).open_utc - timedelta(minutes=45))
            code = r.run()
        assert code == EXIT_OK
        # a duplicate timer run must change nothing
        n = len(r.ledger.records)
        assert r.run() == EXIT_OK and len(r.ledger.records) == n
    return r


def book(r, name, s):
    return r.ledger.payload(f"book:{name}:{s}")["book"]


def equity(r, name, s):
    return r.ledger.payload(f"book:{name}:{s}")["equity"]


SPLIT = {("GLD", "2026-12-10"): 2.0}


def test_delayed_split_bar_corrects_holdings_and_matches_the_uninterrupted_run(tmp_path):
    rows = bars(splits=SPLIT)
    ref = run(tmp_path / "ref", rows)
    got = run(tmp_path / "late", rows, fault=late(("GLD", "2026-12-10")))
    held = book(got, "P0", "2026-12-09")["shares"]["GLD"]
    # The bug: 27 shares kept after a 2:1 split; once the stale window passed the post-split
    # price was accepted and the book lost about half its GLD value.
    assert book(got, "P0", "2026-12-11")["shares"]["GLD"] == 2 * held
    for name in ("P0", "P1", "P2"):
        for s in CAL.sessions_between(date(2026, 12, 11), END):
            assert book(got, name, s.isoformat()) == book(ref, name, s.isoformat()), (name, s)
    corr = got.ledger.of_kind("ca_correction")
    assert len(corr) == 1 and corr[0]["payload"]["apply_session"] == "2026-12-11"
    # The decision at the ex-date stays as it was made: SKIP, not re-decided with later data.
    assert got.ledger.payload("decision:P1:2026-12-10")["action"] == "SKIP"
    assert ref.ledger.payload("decision:P1:2026-12-10")["action"] in ("HOLD", "TRADE")
    assert audit(got.ledger, got.cfg, CAL) == []


def test_restart_and_repeated_revisions_apply_the_correction_once(tmp_path):
    rows = bars(splits=SPLIT)
    state = tmp_path / "late"
    run(state, rows, fault=late(("GLD", "2026-12-10")), last=date(2026, 12, 14))
    r = run(state, rows, fault=late(("GLD", "2026-12-10")))  # restart over the same sessions
    assert len(r.ledger.of_kind("ca_correction")) == 1
    ref = run(tmp_path / "ref", rows)
    assert book(r, "P0", END.isoformat()) == book(ref, "P0", END.isoformat())


def test_unresolved_price_break_blocks_trading_until_the_split_is_known(tmp_path):
    rows = bars(splits=SPLIT)
    # The provider never serves the ex-date bar: the 50% drop stays unexplained.
    hidden = [r for r in rows if not (r["symbol"] == "GLD" and r["session"] == "2026-12-10")]
    r = run(tmp_path / "s", hidden, last=date(2027, 1, 6))
    after = [s.isoformat() for s in CAL.sessions_between(date(2026, 12, 10), date(2027, 1, 6))]
    acts = {r.ledger.payload(f"decision:P1:{s}")["action"] for s in after}
    assert acts == {"SKIP"}  # also after the stale-mark window
    assert book(r, "P0", "2027-01-06")["shares"]["GLD"] == book(r, "P0", "2026-12-09")["shares"]["GLD"]
    assert book(r, "P0", "2027-01-06")["marks"]["GLD"] == book(r, "P0", "2026-12-09")["marks"]["GLD"]
    assert r.ledger.payload("data:2027-01-06")["problems"]["GLD"].startswith("extreme move")


def test_reverse_split_with_cash_in_lieu(tmp_path):
    rows = bars(splits={("GLD", "2026-12-10"): 0.25})
    ref = run(tmp_path / "ref", rows, last=date(2026, 12, 18))
    got = run(tmp_path / "late", rows, fault=late(("GLD", "2026-12-10")), last=date(2026, 12, 18))
    held = book(got, "P0", "2026-12-09")["shares"]["GLD"]
    assert book(got, "P0", "2026-12-11")["shares"]["GLD"] == held // 4
    for name in ("P0", "P1", "P2"):
        assert book(got, name, "2026-12-18") == book(ref, name, "2026-12-18")
    assert audit(got.ledger, got.cfg, CAL) == []


def test_delayed_dividend_is_credited_once(tmp_path):
    rows = bars(dividends={("IEF", "2026-12-15"): 0.30})
    ref = run(tmp_path / "ref", rows, last=date(2026, 12, 22))
    got = run(tmp_path / "late", rows, fault=late(("IEF", "2026-12-15"), days=2), last=date(2026, 12, 22))
    for name in ("P0", "P1", "P2"):
        assert book(got, name, "2026-12-22") == book(ref, name, "2026-12-22")
    (c,) = got.ledger.of_kind("ca_correction")
    assert c["payload"]["apply_session"] == "2026-12-17"


def test_corrected_dividend_record(tmp_path):
    rows = bars(dividends={("SPY", "2026-12-15"): 1.95})
    fixed = [
        dict(r, div_cash=2.05) if (r["symbol"], r["session"]) == ("SPY", "2026-12-15") else r for r in rows
    ]

    def edit(s, src):  # from 12-16 on, the provider serves the corrected amount
        if s == date(2026, 12, 16):
            src._rows = [dict(r) for r in fixed]

    got = run(tmp_path / "c", rows, edit=edit, last=date(2026, 12, 18))
    ref = run(tmp_path / "ref", fixed, last=date(2026, 12, 18))
    (c,) = got.ledger.of_kind("ca_correction")
    assert c["payload"]["previous"]["div_cash"] == pytest.approx(1.95)
    assert c["payload"]["corrected"]["div_cash"] == pytest.approx(2.05)
    for name in ("P0", "P1", "P2"):
        g, f = book(got, name, "2026-12-18"), book(ref, name, "2026-12-18")
        assert g["shares"] == f["shares"]
        assert g["cash"] == pytest.approx(f["cash"], abs=1e-6)
    # The 12-15 book itself stays as recorded.
    assert Ledger(got.ledger_path, "rehearsal").payload("book:P0:2026-12-15")["corporate_actions"][0][
        "dividend_per_share"
    ] == pytest.approx(1.95)
    assert audit(got.ledger, got.cfg, CAL) == []


def test_month_start_split_differs_only_by_missed_fills_and_rebalance(tmp_path):
    split = {("GLD", "2026-12-01"): 2.0}
    rows = bars(splits=split)
    ref = run(tmp_path / "ref", rows, last=date(2026, 12, 18))
    got = run(tmp_path / "late", rows, fault=late(("GLD", "2026-12-01")), last=date(2026, 12, 18))
    # Legitimate differences: with no GLD bar on 12-01 the orders decided on 11-30 could not be
    # filled in GLD that morning, and the decisions that evening were SKIP instead of the
    # scheduled P1 rebalance and P2 tranche. Those trades happen a session later at other prices.
    # What must not happen is a loss from the split itself.
    assert got.ledger.payload("decision:P1:2026-12-01")["action"] == "SKIP"
    assert ref.ledger.payload("decision:P1:2026-12-01")["action"] == "TRADE"
    assert got.ledger.payload("decision:P1:2026-12-02")["action"] == "TRADE"
    assert book(got, "P0", "2026-12-18")["shares"] == book(ref, "P0", "2026-12-18")["shares"]
    for name in ("P0", "P1", "P2"):
        g, f = equity(got, name, "2026-12-18"), equity(ref, name, "2026-12-18")
        assert abs(g / f - 1) < 0.002, name
    assert audit(got.ledger, got.cfg, CAL) == []
