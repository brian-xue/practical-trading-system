"""Phase 5 shadow operation: ledger, calendar, data validation, books, execution, strategies, risk."""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime

import pytest

from pts.backtest.costs import CostModel
from pts.ops.book import Book
from pts.ops.calendar import MarketCalendar
from pts.ops.data import validate_session
from pts.ops.execution import simulate_fills
from pts.ops.ledger import (
    ImmutableRecordError,
    Ledger,
    LedgerCorruptError,
    LockHeldError,
    RunLock,
    canonical,
)
from pts.ops.risk import DecisionRejected, check_orders
from pts.ops.strategies import DecisionContext, buy_and_hold, dca, fixed_weight, whole_shares

CM = CostModel(half_spread_bps=2.0, impact_coef=0.0)
CAL = MarketCalendar()


# -- ledger ------------------------------------------------------------------------------------
def test_ledger_append_is_idempotent_and_immutable(tmp_path):
    led = Ledger(tmp_path / "l.jsonl", "rehearsal")
    rec, created = led.append("decision:P0:2027-01-04", "decision", {"a": 1})
    assert created
    rec2, created2 = led.append("decision:P0:2027-01-04", "decision", {"a": 1})
    assert not created2 and rec2 == rec
    with pytest.raises(ImmutableRecordError):
        led.append("decision:P0:2027-01-04", "decision", {"a": 2})
    assert len(Ledger(tmp_path / "l.jsonl", "rehearsal").records) == 1


def test_ledger_detects_edit_and_chain_break(tmp_path):
    p = tmp_path / "l.jsonl"
    led = Ledger(p, "rehearsal")
    for i in range(3):
        led.append(f"k{i}", "x", {"i": i})
    lines = p.read_text().splitlines()
    rec = json.loads(lines[1])
    rec["payload"]["i"] = 99
    lines[1] = canonical(rec)
    p.write_text("\n".join(lines) + "\n")
    with pytest.raises(LedgerCorruptError, match="payload hash"):
        Ledger(p, "rehearsal")
    p.write_text("\n".join([lines[0], lines[2]]) + "\n")  # a deleted record breaks the chain
    with pytest.raises(LedgerCorruptError, match=r"chain|seq"):
        Ledger(p, "rehearsal")


def test_ledger_recovers_torn_last_line_only(tmp_path):
    p = tmp_path / "l.jsonl"
    led = Ledger(p, "rehearsal")
    led.append("k0", "x", {"i": 0})
    with open(p, "a") as fh:
        fh.write('{"seq": 1, "key": "k1", "ki')
    led2 = Ledger(p, "rehearsal")
    assert len(led2.records) == 1 and led2.recovered
    assert list(tmp_path.glob("l.jsonl.torn.*"))
    led2.append("k1", "x", {"i": 1})
    assert not Ledger(p, "rehearsal").verify()
    # an unreadable line that is not the last one is corruption, not a torn write
    text = p.read_text().splitlines()
    p.write_text("\n".join([text[0], "garbage", text[1]]) + "\n")
    with pytest.raises(LedgerCorruptError):
        Ledger(p, "rehearsal")


def test_ledger_provenance_is_fixed(tmp_path):
    Ledger(tmp_path / "l.jsonl", "rehearsal").append("k", "x", {})
    with pytest.raises(LedgerCorruptError, match="provenance"):
        Ledger(tmp_path / "l.jsonl", "forward")
    with pytest.raises(ValueError):
        Ledger(tmp_path / "m.jsonl", "guess")


def test_canonical_rejects_nan():
    with pytest.raises(ValueError):
        canonical({"x": math.nan})


def test_run_lock_is_exclusive(tmp_path):
    lock = RunLock(tmp_path / "run.lock")
    with lock.hold():
        with pytest.raises(LockHeldError):
            with RunLock(tmp_path / "run.lock").hold():
                pass
    with lock.hold():
        pass


# -- calendar ----------------------------------------------------------------------------------
def test_calendar_holidays_and_early_closes():
    assert not CAL.is_session(date(2026, 11, 26))
    assert not CAL.is_session(date(2026, 12, 25))
    assert not CAL.is_session(date(2027, 1, 1))
    assert CAL.info(date(2026, 11, 27)).early_close
    assert CAL.info(date(2026, 12, 24)).early_close
    assert not CAL.info(date(2026, 12, 23)).early_close
    assert CAL.next_session(date(2026, 12, 24)) == date(2026, 12, 28)
    assert CAL.info(date(2027, 1, 4)).open_utc == datetime(2027, 1, 4, 14, 30, tzinfo=UTC)


def test_calendar_latest_finished_and_deadline():
    from datetime import timedelta

    d = timedelta(minutes=120)
    # Christmas Day: the latest finished session is the early close on the 24th.
    assert CAL.latest_finished(datetime(2026, 12, 25, 12, tzinfo=UTC), d) == date(2026, 12, 24)
    # Before data is ready the previous session is the latest.
    assert CAL.latest_finished(datetime(2027, 1, 5, 22, 0, tzinfo=UTC), d) == date(2027, 1, 4)
    assert CAL.decision_deadline_utc(date(2026, 12, 24), timedelta(minutes=30)) == datetime(
        2026, 12, 28, 14, 0, tzinfo=UTC
    )
    with pytest.raises(ValueError):
        CAL.latest_finished(datetime(2027, 1, 5, 22, 0), d)


# -- data validation ---------------------------------------------------------------------------
def bar(sym, iso, c=100.0, **kw):
    b = {
        "symbol": sym,
        "session": iso,
        "open": c,
        "high": c * 1.01,
        "low": c * 0.99,
        "close": c,
        "volume": 1000,
        "div_cash": 0.0,
        "split_factor": 1.0,
        "source": "t",
    }
    b.update(kw)
    return b


def test_validate_session_reasons():
    s = date(2027, 1, 5)
    rows = [
        bar("A", "2027-01-05"),
        bar("B", "2027-01-04"),  # stale
        bar("C", "2027-01-05", c=-1.0, low=-2, high=1),
        bar("D", "2027-01-05", c=150.0),  # extreme move
        bar("E", "2027-01-05", c=50.0, split_factor=2.0),  # split explains the move
        bar("F", "2027-01-05"),
        bar("F", "2027-01-05"),  # duplicate
        bar("G", "2027-01-05", high=90.0),  # OHLC order
    ]
    good, prob = validate_session(rows, s, list("ABCDEFGH"), {k: 100.0 for k in "ABCDEFGH"})
    assert set(good) == {"A", "E"}
    assert prob["B"].startswith("stale") and "bad" in prob["C"] and "extreme" in prob["D"]
    assert "duplicate" in prob["F"] and "OHLC" in prob["G"] and prob["H"] == "no bar"


# -- books and execution -----------------------------------------------------------------------
def test_book_split_with_cash_in_lieu_and_dividend():
    b = Book("P", 0.0, {"X": 5}, {"X": 100.0}, {"X": 0})
    out = b.apply_corporate_action("X", 1.5, 0.0, 70.0)
    assert b.shares["X"] == 7 and math.isclose(b.cash, 0.5 * 70.0) and out["cash_in_lieu"] == 35.0
    assert math.isclose(b.marks["X"], 100.0 / 1.5)
    b.apply_corporate_action("X", 1.0, 0.25, 70.0)
    assert math.isclose(b.cash, 35.0 + 7 * 0.25)


def test_book_carries_marks_never_zero():
    b = Book("P", 0.0, {"X": 2}, {"X": 10.0}, {"X": 0})
    carried = b.apply_marks({}, ["X"])
    assert carried == ["X"] and b.marks["X"] == 10.0 and b.mark_age["X"] == 1 and b.equity() == 20.0


def test_fills_sell_first_cash_cut_and_missing_open():
    b = Book("P", 100.0, {"X": 10}, {"X": 10.0, "Y": 50.0}, {})
    orders = [
        {"symbol": "Y", "side": "buy", "qty": 3, "ref_close": 50.0},
        {"symbol": "X", "side": "sell", "qty": 12, "ref_close": 10.0},
        {"symbol": "Z", "side": "buy", "qty": 1, "ref_close": 5.0},
    ]
    fills, unfilled = simulate_fills(orders, {"X": 10.0, "Y": 50.0}, b, CM)
    assert [f["side"] for f in fills] == ["sell", "buy"]
    assert fills[0]["qty"] == 10  # capped at shares held
    assert fills[1]["qty"] == 3  # sale proceeds fund the purchase
    reasons = {u["symbol"]: u["reason"] for u in unfilled}
    assert "fewer shares" in reasons["X"] and "no valid open" in reasons["Z"]
    assert b.cash >= 0
    b2 = Book("P", 120.0, {}, {}, {})
    fills, unfilled = simulate_fills(
        [{"symbol": "Y", "side": "buy", "qty": 3, "ref_close": 50.0}], {"Y": 55.0}, b2, CM
    )
    assert fills[0]["qty"] == 2 and unfilled[0]["unfilled_qty"] == 1 and b2.cash >= 0


# -- strategies --------------------------------------------------------------------------------
W = {"A": 0.5, "B": 0.5}


def ctx(book, closes, *, first=False, due=False, hist=(), params=None):
    return DecisionContext("2027-02-01", first, due, book, closes, W, params or {}, list(hist), CM, 0.0, 25.0)


def test_whole_shares_rounds_to_nearest_within_budget():
    q = whole_shares(1000.0, {"A": 300.0, "B": 300.0}, W)  # 500 each: 1.67 shares
    assert q == {"A": 2, "B": 1} or q == {"A": 1, "B": 2}
    assert sum(q[s] * 300.0 for s in q) <= 1000.0
    assert whole_shares(1000.0, {"A": 400.0, "B": 400.0}, W) == {"A": 1, "B": 1}


def test_buy_and_hold_buys_once():
    b = Book("P0", 10_100.0)
    p = buy_and_hold(ctx(b, {"A": 100.0, "B": 50.0}, first=True))
    assert p.action == "TRADE" and {o["symbol"]: o["qty"] for o in p.orders} == {"A": 50, "B": 101}
    tight = buy_and_hold(ctx(Book("P0", 10_000.0), {"A": 100.0, "B": 50.0}, first=True))
    assert (
        sum(o["qty"] * (100.0 if o["symbol"] == "A" else 50.0) for o in tight.orders) < 10_000.0
    )  # costs fit
    held = Book("P0", 0.0, {"A": 50, "B": 100}, {"A": 100.0, "B": 50.0}, {})
    assert (
        buy_and_hold(ctx(held, {"A": 200.0, "B": 50.0}, due=True, hist=[{"orders": p.orders}])).action
        == "HOLD"
    )


def test_fixed_weight_rebalances_once_per_month():
    b = Book("P1", 0.0, {"A": 50, "B": 100}, {"A": 200.0, "B": 50.0}, {})
    closes = {"A": 200.0, "B": 50.0}
    p = fixed_weight(ctx(b, closes, due=True, hist=[{"orders": []}]))
    o = {x["symbol"]: (x["side"], x["qty"]) for x in p.orders}
    assert o == {"A": ("sell", 13), "B": ("buy", 50)} and p.scheduled  # 37 A: 38 would not fit
    assert fixed_weight(ctx(b, closes, due=False, hist=[{"orders": []}])).action == "HOLD"


def test_dca_tranches_never_sell_and_finish():
    b = Book("P2", 12_000.0)
    p = dca(ctx(b, {"A": 100.0, "B": 100.0}, first=True, params={"tranches": 12}))
    assert (
        p.tranche == 1 and sum(o["qty"] for o in p.orders) == 10 and all(o["side"] == "buy" for o in p.orders)
    )
    hist = [{"tranche": i + 1} for i in range(11)]
    last = Book("P2", 1_000.0, {"A": 60}, {"A": 100.0, "B": 100.0}, {})
    p = dca(ctx(last, {"A": 300.0, "B": 100.0}, due=True, hist=hist, params={"tranches": 12}))
    assert p.tranche == 12 and all(o["side"] == "buy" for o in p.orders)
    assert dca(ctx(last, {"A": 300.0, "B": 100.0}, due=True, hist=[*hist, {"tranche": 12}])).action == "HOLD"


# -- risk --------------------------------------------------------------------------------------
RISK = {"max_weight": 0.6, "max_order_fraction": 0.6, "max_turnover": 1.05, "buy_price_buffer": 0.0}


def test_risk_cuts_and_reports():
    b = Book("P", 10_000.0, {"A": 50}, {"A": 100.0}, {})  # equity 15,000; A at 33%
    orders = [{"symbol": "A", "side": "buy", "qty": 60, "ref_close": 100.0}]
    iv = check_orders(orders, b, {"A": 100.0}, ["A", "B"], RISK, CM)
    assert orders[0]["qty"] == 40 and iv[0]["rule"] == "max_weight"  # (50 + 40) x 100 = 60%
    drift = Book("P", 0.0, {"A": 70, "B": 30}, {"A": 100.0, "B": 100.0}, {})
    iv = check_orders([], drift, {"A": 100.0, "B": 100.0}, ["A", "B"], RISK, CM)
    assert iv[0]["rule"] == "max_weight_passive" and iv[0]["effect"] == "reported"


def test_risk_rejects_fat_finger_and_unknown_symbol():
    b = Book("P", 10_000.0)
    with pytest.raises(DecisionRejected):
        check_orders(
            [{"symbol": "A", "side": "buy", "qty": 70, "ref_close": 100.0}],
            b,
            {"A": 100.0},
            ["A"],
            dict(RISK, max_weight=1.0),
            CM,
        )
    with pytest.raises(DecisionRejected, match="universe"):
        check_orders(
            [{"symbol": "Q", "side": "buy", "qty": 1, "ref_close": 1.0}], b, {"Q": 1.0}, ["A"], RISK, CM
        )


def test_risk_prevents_leverage():
    b = Book("P", 1_000.0)
    orders = [{"symbol": "A", "side": "buy", "qty": 10, "ref_close": 100.0}]
    iv = check_orders(orders, b, {"A": 100.0}, ["A"], dict(RISK, max_weight=1.0, max_order_fraction=1.0), CM)
    assert orders[0]["qty"] == 9 and iv[-1]["rule"] == "cash"  # 10 shares + costs exceed cash
