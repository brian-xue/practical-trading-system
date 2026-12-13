"""H-4 event signals: announcement returns, timing (no lookahead) and the pipeline."""

import numpy as np
import pandas as pd

from pts.data.checks import expected_sessions
from pts.data.store import write_snapshot
from pts.data.synthetic import add_synthetic_edgar, make_synthetic, make_synthetic_members
from pts.experiment import run
from pts.strategies import events as ev

IDX = expected_sessions(pd.Timestamp("2018-01-02"), pd.Timestamp("2018-12-31"))


def _flat(n_names=10):
    close = pd.DataFrame(100.0, index=IDX, columns=[f"S{i}" for i in range(n_names)])
    member = pd.DataFrame(True, index=IDX, columns=close.columns)
    return close, member


def test_announcement_return_is_two_day_market_adjusted_and_known_after():
    close, member = _flat()
    d0 = IDX[50]
    close.loc[d0:, "S0"] = 110.0  # +10% jump on the event day, market flat
    events = pd.DataFrame({"symbol": ["S0"], "event_session": [d0]})
    out = ev.announcement_returns(events, close, member)
    assert abs(out["ear"].iloc[0] - (0.10 - 0.01)) < 1e-9  # minus the equal-weight move (S0 is 1 of 10)
    assert out["known_session"].iloc[0] == IDX[51]


def test_earnings_drift_does_not_trade_before_the_return_is_known():
    close, member = _flat(30)
    rng = np.random.default_rng(0)
    rows = []
    for i, s in enumerate(close.columns):
        for p in range(3 + i, 240, 21):
            rows.append({"symbol": s, "event_session": IDX[p]})
            close.loc[IDX[p] :, s] *= float(np.exp(rng.normal(0, 0.03)))
    events = pd.DataFrame(rows)
    w = ev.earnings_drift_weights(
        close,
        eligible=member,
        close_raw=close,
        earnings_events=events,
        member=member,
        hold=10,
        breakpoint_window=100,
        min_events=50,
        rebalance="D",
    )
    ear = ev.announcement_returns(events, close, member)
    for t in w.index:
        held = w.columns[w.loc[t] > 0]
        for s in held:
            known = ear[(ear["symbol"] == s) & (ear["known_session"] <= t)]
            assert len(known), f"{s} held at {t.date()} before any return was known"
            assert (IDX.get_loc(t) - known["known_pos"].iloc[-1]) < 10  # within the hold window


def test_insider_purchase_known_the_session_after_filing_and_expires():
    close, member = _flat(3)
    purchases = pd.DataFrame(
        {
            "symbol": ["S1", "S2"],
            "filing_date": [IDX[130], IDX[140]],
            "value": [50_000.0, 10_000.0],  # S2 is below the minimum
            "officer": [True, True],
            "director": [False, False],
            "rule_10b5_1": [False, False],
        }
    )
    w = ev.insider_purchase_weights(
        close, eligible=member, insider_purchases=purchases, hold=20, rebalance="D", warmup=0
    )
    assert w.loc[IDX[130], "S1"] == 0.0  # filed that day: not yet known at its close
    assert w.loc[IDX[131], "S1"] == 1.0
    assert w.loc[IDX[150], "S1"] == 1.0 and w.loc[IDX[151], "S1"] == 0.0  # 20 sessions later it expires
    assert w["S2"].sum() == 0.0


def test_event_car_sums_abnormal_returns_after_start():
    ar = pd.DataFrame({"A": [0.0, 0.01, 0.02, 0.03, 0.04]}, index=IDX[:5])
    car = ev.event_car(ar, np.array(["A", "A"]), np.array([1, 3]), [2])
    assert abs(car["car_2"].iloc[0] - 0.05) < 1e-12 and np.isnan(car["car_2"].iloc[1])


def test_h4_pipeline_runs_on_synthetic_snapshot(tmp_path):
    sessions = expected_sessions(pd.Timestamp("2016-01-04"), pd.Timestamp("2019-12-31"))
    _etf, factors = make_synthetic(sessions, seed=5)
    bars, spells = make_synthetic_members(sessions, 40, seed=5)
    bars, issuers, events, purchases = add_synthetic_edgar(bars, spells, sessions, seed=5)
    snap = write_snapshot(
        {
            "bars": bars,
            "factors": factors,
            "membership": spells,
            "issuers": issuers,
            "earnings_events": events,
            "insider_purchases": purchases,
        },
        {"synthetic": True, "config": {"name": "sp500_edgar_synthetic"}},
        root=tmp_path / "snaps",
    )
    base = {
        "name": "t",
        "hypothesis": "H-4",
        "data": {
            "snapshot": snap.name,
            "start": "2016-01-04",
            "end": "2019-12-31",
            "first_decision": "2017-02-01",
        },
        "membership_universe": {"extra_symbols": ["SPY", "RSP"]},
        "costs": {"half_spread_bps": 3.0},
        "benchmarks": {"ew": {"kind": "equal_weight_eligible"}},
    }
    for strat in (
        {"name": "earnings_drift", "params": {"min_events": 50}},
        {"name": "insider_purchases", "params": {"min_value": 1000, "owners": ["officer", "director"]}},
    ):
        rec = run(
            {**base, "strategy": strat},
            data_root=tmp_path / "snaps",
            ledger_path=tmp_path / "trials.jsonl",
            runs_root=tmp_path / "runs",
        )
        assert rec["synthetic_data"] and rec["window"]["start"] >= "2017-02-01"
        assert set(rec["results"]) == {"strategy", "ew"}
