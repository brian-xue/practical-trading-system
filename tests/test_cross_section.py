"""H-2: point-in-time stock panel, cross-sectional strategies, delisting handling."""

from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from pts.backtest.costs import CostModel
from pts.backtest.simulator import simulate
from pts.causality import check_causal
from pts.data.checks import expected_sessions
from pts.data.panel import build_member_panel, drop_reused_segments, member_mask
from pts.data.store import write_snapshot
from pts.data.synthetic import make_synthetic, make_synthetic_members
from pts.experiment import run
from pts.strategies.cross_section import (
    equal_weight_eligible,
    long_short_spread,
    momentum_scores,
    momentum_weights,
    select_with_buffer,
)

ROOT = Path(__file__).resolve().parents[1]
SESSIONS = expected_sessions(pd.Timestamp("2016-01-04"), pd.Timestamp("2019-12-31"))


def _members(n=24, seed=5):
    return make_synthetic_members(SESSIONS, n_stocks=n, seed=seed)


def _panel(bars, spells, **kw):
    return build_member_panel(
        bars, spells, start=SESSIONS[0], end=SESSIONS[-1], extra_symbols=["SPY", "RSP"], **kw
    )


def test_reused_ticker_segment_is_dropped():
    bars, spells = _members()
    kept, dropped = drop_reused_segments(bars, spells, SESSIONS, gap_sessions=20)
    reuse = kept[kept["symbol"] == "REUSE"]
    assert reuse["session"].max() < spells.loc[spells["symbol"] == "REUSE", "end"].iloc[0]
    assert [d["symbol"] for d in dropped] == ["REUSE"]
    assert len(kept[kept["symbol"] == "SPY"]) == len(SESSIONS)  # extra symbols kept whole


def test_member_mask_point_in_time_and_current():
    spells = pd.DataFrame(
        {
            "symbol": ["A", "B"],
            "start": [SESSIONS[0], SESSIONS[100]],
            "end": [SESSIONS[50], pd.NaT],
        }
    )
    pit = member_mask(spells, SESSIONS)
    assert pit["A"].iloc[:50].all() and not pit["A"].iloc[50:].any()
    assert not pit["B"].iloc[:100].any() and pit["B"].iloc[100:].all()
    cur = member_mask(spells, SESSIONS, "current")
    assert cur["B"].all() and not cur["A"].any()


def test_eligibility_needs_history_bar_and_membership():
    bars, spells = _members()
    bars = bars.copy()
    bad = (bars["symbol"] == "S002") & (bars["session"] == SESSIONS[400])
    bars.loc[bad, "close"] = 0.0  # a non-positive close is dropped
    p = _panel(bars, spells, min_history=252)
    assert not p.eligible.iloc[:251].any().any()  # nobody has 252 bars yet
    assert not p.eligible.loc[SESSIONS[400], "S002"]
    assert np.isnan(p.close_raw.loc[SESSIONS[400], "S002"])
    assert p.eligible.loc[p.eligible.index[300:]].any(axis=1).all()
    assert not (p.eligible & ~p.member).any().any()
    assert "SPY" not in p.eligible.columns[p.eligible.any()]  # benchmarks are never members


def test_close_is_carried_after_a_stock_stops_trading():
    bars, spells = _members()
    p = _panel(bars, spells)
    leaver = spells.dropna(subset=["end"]).query("symbol != 'REUSE'").iloc[0]
    last = p.close_raw[leaver.symbol].last_valid_index()
    after = p.close.loc[last:, leaver.symbol]
    assert (after == p.close_raw.loc[last, leaver.symbol]).all()
    assert not p.eligible.loc[p.eligible.index > last, leaver.symbol].any()


def test_select_with_buffer_keeps_holdings_inside_the_buffer():
    dates = SESSIONS[[10, 20]]
    cols = [f"X{i}" for i in range(10)]
    scores = pd.DataFrame(0.0, index=SESSIONS, columns=cols)
    scores.loc[dates[0]] = np.arange(10)[::-1]  # X0 best
    second = np.array([7.5, 6.5, 9, 8, 6, 5, 4, 3, 2, 1], dtype=float)  # X0 rank 3, X1 rank 4
    scores.loc[dates[1]] = second
    elig = pd.DataFrame(True, index=SESSIONS, columns=cols)
    w = select_with_buffer(scores, elig, dates, top=0.2, keep=0.3)
    assert set(w.columns[w.loc[dates[0]] > 0]) == {"X0", "X1"}
    # X0 (rank 3) is inside the top 30% and stays; X1 (rank 4) is outside and is replaced
    assert set(w.columns[w.loc[dates[1]] > 0]) == {"X0", "X2"}
    assert np.isclose(w.sum(axis=1), 1.0).all()


def test_momentum_is_causal_and_skips_the_last_month():
    bars, spells = _members()
    p = _panel(bars, spells)

    def strat(close):
        return momentum_weights(close, eligible=p.eligible.loc[close.index])

    probes = list(p.close.index[[400, 600, 800]])
    assert check_causal(strat, p.close, probes) == []
    t = p.close.index[600]
    scores = momentum_scores(p.close)
    bumped = p.close.copy()
    bumped.loc[p.close.index[590:601]] *= 3.0  # inside the skipped month
    assert np.allclose(momentum_scores(bumped).loc[t], scores.loc[t], equal_nan=True)


def test_delisted_holding_is_sold_at_its_last_price():
    idx = SESSIONS[:60]
    close = pd.DataFrame({"A": 100.0, "B": 50.0}, index=idx)
    close.loc[idx[30:], "B"] = np.nan  # B stops trading after session 29
    raw = close.copy()
    close = close.ffill()
    open_ = raw.copy()
    w = pd.DataFrame({"A": [0.5, 1.0], "B": [0.5, 0.0]}, index=[idx[0], idx[40]])
    sim = simulate(open_, close, w, cost_model=CostModel(half_spread_bps=0, impact_coef=0))
    sells = sim.trades[(sim.trades["symbol"] == "B") & (sim.trades["side"] == "sell")]
    assert len(sells) == 1 and sells["price"].iloc[0] == 50.0 and sells["session"].iloc[0] == idx[41]
    assert np.isclose(sim.equity.iloc[35], 100_000)  # valued at its last price, not zero


def test_long_short_spread_has_the_right_sign():
    rng = np.random.default_rng(1)
    idx = SESSIONS[:400]
    cols = [f"X{i}" for i in range(20)]
    drift = np.linspace(-0.002, 0.002, 20)
    close = pd.DataFrame(
        100 * np.exp(np.cumsum(drift + rng.normal(0, 0.001, (400, 20)), axis=0)), index=idx, columns=cols
    )
    scores = pd.DataFrame(np.tile(drift, (400, 1)), index=idx, columns=cols)
    elig = pd.DataFrame(True, index=idx, columns=cols)
    spread = long_short_spread(close, scores, elig)
    assert len(spread) > 10 and (spread > 0).all()
    ew = equal_weight_eligible(elig)
    assert np.isclose(ew.sum(axis=1), 1.0).all()


def test_h2_config_runs_end_to_end_on_synthetic_members(tmp_path):
    bars, spells = _members(n=30)
    _, factors = make_synthetic(SESSIONS, seed=3)
    snap = write_snapshot(
        {"bars": bars, "factors": factors, "membership": spells}, {"synthetic": True}, root=tmp_path / "snaps"
    )
    base = yaml.safe_load((ROOT / "configs/experiments/h2_base.yaml").read_text())
    variants = yaml.safe_load((ROOT / "configs/experiments/h2_large_cap_tilts.yaml").read_text())["variants"]
    for name in ("momentum", "low_vol"):
        cfg = {**base, **variants[name], "name": f"t_{name}"}
        cfg["strategy"] = {**base["strategy"], **variants[name]["strategy"]}
        cfg["strategy"]["params"] = {**base["strategy"]["params"], **variants[name]["strategy"]["params"]}
        cfg["data"] = {
            **base["data"],
            "snapshot": snap.name,
            "end": "2019-12-31",
            "first_decision": "2017-01-31",
        }
        rec = run(
            cfg,
            data_root=tmp_path / "snaps",
            ledger_path=tmp_path / "trials.jsonl",
            runs_root=tmp_path / "runs",
        )
        assert rec["synthetic_data"] is True
        assert set(rec["results"]) == {
            "strategy",
            "equal_weight_members",
            "rsp_buy_and_hold",
            "spy_buy_and_hold",
        }
        assert rec["window"]["start"] == "2017-01-31"
        assert rec["universe"]["reused_segments_dropped"][0]["symbol"] == "REUSE"
        trades = pd.read_parquet(tmp_path / "runs" / rec["run_id"] / "trades.parquet")
        assert not trades["symbol"].isin(["SPY", "RSP"]).any()
        decisions = pd.read_parquet(tmp_path / "runs" / rec["run_id"] / "decisions.parquet")
        assert np.isclose(decisions.sum(axis=1), 1.0).all()
