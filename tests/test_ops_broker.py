"""Phase 5 paper path, offline: isolation guards, order lifecycle, reconciliation, halt."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from pts.ops.broker import alpaca_paper
from pts.ops.broker.alpaca_paper import PAPER_URL, AlpacaPaperBroker, check_isolation
from pts.ops.broker.base import TradingDisabled
from pts.ops.broker.mock import MockBroker
from pts.ops.broker.order_manager import OrderManager, client_order_id
from pts.ops.ledger import Ledger

PAPER_ENV = {"PTS_ENV": "paper"}


# -- isolation ---------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("enabled", "env", "match"),
    [
        (True, {}, "PTS_ENV"),
        (True, {"PTS_ENV": "live"}, "PTS_ENV"),
        (False, PAPER_ENV, "not enabled"),
        (True, {**PAPER_ENV, "APCA_API_BASE_URL": "https://api.alpaca.markets"}, "paper endpoint"),
    ],
)
def test_isolation_guards(enabled, env, match):
    with pytest.raises(TradingDisabled, match=match):
        check_isolation(enabled, env)


def test_isolation_accepts_paper_only(monkeypatch):
    check_isolation(True, {**PAPER_ENV, "APCA_API_BASE_URL": PAPER_URL + "/"})
    live = SimpleNamespace(_base_url=SimpleNamespace(value="https://api.alpaca.markets"))
    with pytest.raises(TradingDisabled, match="not the paper endpoint"):
        AlpacaPaperBroker(enabled=True, env=PAPER_ENV, client=live)
    ok = SimpleNamespace(_base_url=SimpleNamespace(value=PAPER_URL))
    assert AlpacaPaperBroker(enabled=True, env=PAPER_ENV, client=ok).client is ok
    monkeypatch.setattr(alpaca_paper, "LIVE_TRADING_ENABLED", True)
    with pytest.raises(TradingDisabled, match="live trading"):
        check_isolation(True, PAPER_ENV)


def test_alpaca_paper_client_points_at_paper():
    from alpaca.trading.client import TradingClient

    c = TradingClient("k", "s", paper=True)
    assert str(c._base_url.value).rstrip("/") == PAPER_URL
    assert AlpacaPaperBroker(enabled=True, env=PAPER_ENV, client=c).client is c  # no network call


# -- order lifecycle ---------------------------------------------------------------------------
ORDERS = [{"symbol": "SPY", "side": "buy", "qty": 10}, {"symbol": "IEF", "side": "buy", "qty": 20}]


def mgr(tmp_path, faults=None, cash=100_000.0):
    broker = MockBroker(tmp_path / "broker.json", cash, faults)
    led = Ledger(tmp_path / "paper.jsonl", "rehearsal")
    return OrderManager(broker, led, env="paper", portfolio="P1", halt_path=tmp_path / "HALT"), broker


def test_client_order_id_is_deterministic():
    assert client_order_id("paper", "P1", "2027-01-05", "SPY", "buy") == "paper-P1-20270105-SPY-buy-0"


def test_submit_twice_never_duplicates(tmp_path):
    m, _broker = mgr(tmp_path)
    m.submit("2027-01-05", ORDERS)
    res = m.submit("2027-01-05", ORDERS)  # duplicate run
    assert all(r["result"] == "already recorded" for r in res)
    m2, broker2 = mgr(tmp_path)  # restart: new objects over the same state
    m2.submit("2027-01-05", ORDERS)
    assert len(broker2.st["orders"]) == 2


def test_lost_reply_is_found_by_query(tmp_path):
    m, broker = mgr(tmp_path, {"lost_ack": ["-SPY-"]})
    res = m.submit("2027-01-05", ORDERS)
    assert "found by query" in res[0]["result"] and len(broker.st["orders"]) == 2
    assert m.ledger.get("paper_submit:paper-P1-20270105-SPY-buy-0")["payload"]["via"] == "query"


def test_timeout_before_broker_then_safe_retry(tmp_path):
    m, broker = mgr(tmp_path, {"timeout_before": ["-SPY-"]})
    res = m.submit("2027-01-05", ORDERS)
    assert "query again" in res[0]["result"] and "paper-P1-20270105-SPY-buy-0" not in broker.st["orders"]
    broker.faults.clear()
    res = m.submit("2027-01-05", ORDERS)
    assert res[0]["result"] == "accepted" and m.ledger.of_kind("resubmit_after_query")
    assert len(broker.st["orders"]) == 2


def test_rejection_is_final_and_not_retried(tmp_path):
    m, _broker = mgr(tmp_path, {"reject": ["-IEF-"]})
    res = m.submit("2027-01-05", ORDERS)
    assert res[1]["result"].startswith("rejected")
    assert m.ledger.payload("paper_final:paper-P1-20270105-IEF-buy-0")["status"] == "rejected"
    assert m.submit("2027-01-05", ORDERS)[1]["result"] == "already recorded"


def test_partial_fill_reconciles_to_filled_quantity(tmp_path):
    m, broker = mgr(tmp_path, {"partial": {"-SPY-": 0.5}})
    m.submit("2027-01-05", ORDERS)
    broker.simulate_open({"SPY": 600.0, "IEF": 95.0})
    m.settle()
    assert m.expected_positions() == {"IEF": 20, "SPY": 5}
    assert m.reconcile("2027-01-06")["difference"] == {}


def test_drift_blocks_until_unblocked_with_reason(tmp_path):
    m, broker = mgr(tmp_path)
    m.submit("2027-01-05", ORDERS)
    broker.simulate_open({"SPY": 600.0, "IEF": 95.0})
    m.settle()
    broker.faults["drift"] = {"IEF": 5}
    assert m.reconcile("2027-01-06")["difference"] == {"IEF": 5}
    with pytest.raises(TradingDisabled, match="reconciliation"):
        m.submit("2027-01-06", [{"symbol": "SPY", "side": "buy", "qty": 1}])
    with pytest.raises(ValueError):
        m.unblock("  ")
    broker.faults.clear()
    m.unblock("operator checked the account")
    assert m.blocked() is None
    assert m.submit("2027-01-06", [{"symbol": "SPY", "side": "buy", "qty": 1}])[0]["result"] == "accepted"


def test_halt_cancels_open_orders_and_blocks(tmp_path):
    m, broker = mgr(tmp_path)
    m.submit("2027-01-05", ORDERS)
    assert m.halt("emergency") == 2 and (tmp_path / "HALT").exists()
    assert all(o["status"] == "canceled" for o in broker.st["orders"].values())
    with pytest.raises(TradingDisabled, match="HALT"):
        m.submit("2027-01-06", ORDERS)
    assert broker.get_positions() == {}  # a halt never liquidates
