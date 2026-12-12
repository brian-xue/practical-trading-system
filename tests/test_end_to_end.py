"""Whole pipeline on a synthetic snapshot: snapshot -> strategy -> simulator -> ledger."""

import json
from pathlib import Path

import pandas as pd
import yaml

from pts.data.checks import expected_sessions
from pts.data.store import write_snapshot
from pts.data.synthetic import make_synthetic
from pts.experiment import run

ROOT = Path(__file__).resolve().parents[1]


def test_h1_prototype_runs_and_logs(tmp_path):
    sessions = expected_sessions(pd.Timestamp("2016-01-04"), pd.Timestamp("2020-12-31"))
    bars, factors = make_synthetic(sessions, seed=3)
    snap = write_snapshot({"bars": bars, "factors": factors}, {"synthetic": True}, root=tmp_path / "snaps")
    cfg = yaml.safe_load((ROOT / "configs/experiments/h1_trend_v0.yaml").read_text())
    cfg["data"]["snapshot"] = snap.name
    ledger_path = tmp_path / "trials.jsonl"
    synthetic_ledger = tmp_path / "trials_synthetic.jsonl"
    rec = run(cfg, data_root=tmp_path / "snaps", ledger_path=ledger_path, runs_root=tmp_path / "runs")
    assert rec["synthetic_data"] is True
    assert rec["data_snapshot"] == snap.name
    assert set(rec["results"]) == {"strategy", "spy_buy_and_hold", "equal_weight_monthly"}
    s = rec["results"]["strategy"]
    assert s["n_fills"] > 0 and 0 <= s["cost_drag_ann"] < 0.01
    assert rec["results"]["spy_buy_and_hold"]["n_fills"] == 1
    # same evaluation window for strategy and benchmarks
    starts = {r["start"] for r in rec["results"].values()}
    assert len(starts) == 1
    assert not ledger_path.exists()  # synthetic runs stay out of the research ledger
    lines = synthetic_ledger.read_text().splitlines()
    assert len(lines) == 1
    logged = json.loads(lines[0])
    for key in ("trial_id", "git", "config_hash", "data_snapshot", "idea_source"):
        assert key in logged
    assert (tmp_path / "runs" / rec["run_id"] / "equity.parquet").exists()
    # second run counts as trial 2 of H-1
    rec2 = run(cfg, data_root=tmp_path / "snaps", ledger_path=ledger_path, runs_root=tmp_path / "runs")
    assert rec2["trial_number_in_hypothesis"] == 2


def test_ff_rf_without_factors_fails_loudly(tmp_path):
    import pandas as pd
    import pytest

    from pts.data.checks import expected_sessions
    from pts.data.store import write_snapshot
    from pts.data.synthetic import make_synthetic
    from pts.experiment import run

    bars, _factors = make_synthetic(expected_sessions(pd.Timestamp("2018-01-02"), pd.Timestamp("2020-12-31")))
    snap = write_snapshot({"bars": bars}, {"source": "test"}, root=tmp_path)
    config = {
        "name": "t",
        "hypothesis": "H-1",
        "universe": sorted(bars.symbol.unique()),
        "data": {"snapshot": snap.name},
        "strategy": {"name": "trend_vol_target", "params": {}},
        "cash_rate": "ff_rf",
    }
    with pytest.raises(ValueError, match="Ken French"):
        run(config, data_root=tmp_path, log=False)


def test_dirty_check_ignores_ledger_and_reports():
    from pts.ledger import OUTPUT_DIRS

    assert "ledger/" in OUTPUT_DIRS and "reports/" in OUTPUT_DIRS


def test_git_info_uses_commit_baked_into_image(monkeypatch):
    from pts.ledger import git_info

    monkeypatch.setenv("PTS_GIT_COMMIT", "abc123")
    info = git_info()
    assert info["commit"] == "abc123" and info["dirty"] is False and info["source"] == "image"
