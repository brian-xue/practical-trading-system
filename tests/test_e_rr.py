import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import e_rr_pilot as pilot

from pts import ledger
from pts.data.panel import build_member_panel
from pts.data.store import write_snapshot
from pts.data.synthetic import make_synthetic_members
from pts.features import residual


def _returns(n_days=320, n_stocks=40, seed=0):
    rng = np.random.default_rng(seed)
    mkt = rng.normal(0, 0.01, n_days)
    r = mkt[:, None] * rng.uniform(0.5, 1.5, n_stocks) + rng.normal(0, 0.01, (n_days, n_stocks))
    idx = pd.bdate_range("2018-01-01", periods=n_days)
    return pd.DataFrame(r, index=idx, columns=[f"S{i}" for i in range(n_stocks)])


def test_scores_use_only_past_data():
    r = _returns()
    pos = 300
    full = residual.scores_on_day(r, pos, k=5)
    later = r.copy()
    later.iloc[pos + 1 :] = later.iloc[pos + 1 :] * 50 + 1.0  # change only the future
    assert full.equals(residual.scores_on_day(later, pos, k=5))
    assert full["s"].notna().sum() > 0


def test_score_sign_follows_residual_level():
    r = _returns(seed=1)
    pos = 300
    base = residual.scores_on_day(r, pos, k=5)
    bumped = r.copy()
    # a strong idiosyncratic rise over the last few days should push the s-score up (rich)
    bumped.iloc[pos - 3 : pos + 1, 0] += 0.04
    after = residual.scores_on_day(bumped, pos, k=5)
    assert after.loc["S0", "res_5"] > base.loc["S0", "res_5"]
    if np.isfinite(after.loc["S0", "s"]) and np.isfinite(base.loc["S0", "s"]):
        assert after.loc["S0", "s"] > base.loc["S0", "s"]


def test_too_little_history_gives_no_scores():
    r = _returns(n_days=200)
    assert residual.scores_on_day(r, 199).isna().all().all()


def test_position_state_machine():
    s = pd.DataFrame({"A": [-1.3, -1.0, -0.6, -0.4, np.nan], "B": [1.3, 1.0, 0.7, 1.4, 1.4]})
    p = residual.avellaneda_lee_positions(s)
    assert p["A"].tolist() == [1, 1, 1, 0, 0]  # opens long, holds until s > -0.5
    assert p["B"].tolist() == [-1, -1, 0, -1, -1]  # opens short, closes below 0.75, reopens


def test_rolling_beta_recovers_slope():
    rng = np.random.default_rng(2)
    m = pd.Series(rng.normal(0, 0.01, 200))
    r = pd.DataFrame({"x": 1.7 * m + rng.normal(0, 0.001, 200)})
    assert pilot.rolling_beta(r, m).iloc[-1, 0] == pytest.approx(1.7, abs=0.05)


def _panel(sessions):
    bars, spells = make_synthetic_members(sessions, n_stocks=50, seed=4)
    panel = build_member_panel(
        bars, spells, start=sessions[0], end=sessions[-1], extra_symbols=["SPY", "RSP"]
    )
    return bars, spells, panel


def test_fill_conventions_and_costs():
    sessions = pd.bdate_range("2016-01-04", "2018-06-29")
    _, _, panel = _panel(sessions)
    tw = pilot.target_weights(panel, sessions[0], sessions[-1])
    w = tw["weights"]
    assert set(w.abs().drop(columns="SPY").stack().unique()) <= {0.0, 0.01}
    same = pilot.simulate(panel, w, "same_close", 1e5)
    late = pilot.simulate(panel, w, "next_close", 1e5)
    opn = pilot.simulate(panel, w, "next_open", 1e5)
    for d in (same, late, opn):
        assert (d["net"] <= d["gross"] + 1e-15).all()
        assert d.index.min() > w.index.min()
    # next_close holds yesterday's targets: its positions equal same_close's shifted one day
    assert (late["n_long"].iloc[1:].to_numpy() == same["n_long"].iloc[:-1].to_numpy()).all()


def test_pilot_end_to_end(tmp_path):
    sessions = pd.bdate_range("2016-01-04", "2018-06-29")
    bars, spells, _ = _panel(sessions)
    write_snapshot({"bars": bars, "membership": spells}, {"name": "sp500_daily_v1"}, root=tmp_path / "snaps")
    led = tmp_path / "trials.jsonl"
    rc = pilot.main(
        [
            "--data-root",
            str(tmp_path / "snaps"),
            "--ledger",
            str(led),
            "--report-dir",
            str(tmp_path / "rep"),
            "--skip-git-check",
        ]
    )
    assert rc == 0
    rows = ledger.read_trials(led)
    assert [r["config"]["fill"] for r in rows] == list(pilot.CONVENTIONS)
    assert all(r["hypothesis"] == "E-RR" and r["purpose"] == "research" for r in rows)
    assert all(r["window"]["end"] <= "2021-12-31" for r in rows)
    assert len(list((tmp_path / "rep").glob("rr_pilot__*.json"))) == 1


def test_locked_window_refused(tmp_path):
    from pts import locked

    cfg = dict(pilot.CONFIG)
    with pytest.raises(ValueError):
        locked.check(cfg, pd.Timestamp("2022-03-01"), [tmp_path / "t.jsonl"], Path("."))
