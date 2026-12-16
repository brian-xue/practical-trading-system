import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from pts import locked
from pts.data.checks import expected_sessions
from pts.data.store import write_snapshot
from pts.data.synthetic import make_synthetic
from pts.experiment import run

ROOT = Path(__file__).resolve().parents[1]


def _cfg(**kw):
    c = {"stage": 2, "purpose": "research", "data": {}}
    c.update(kw)
    return c


def test_stage1_configs_unaffected():
    assert locked.check({"data": {}}, pd.Timestamp("2026-06-01"), [], ROOT) is None


def test_research_cannot_see_locked_period():
    assert locked.check(_cfg(), pd.Timestamp("2021-12-31"), [], ROOT) is None
    with pytest.raises(ValueError, match="past the end of discovery"):
        locked.check(_cfg(), pd.Timestamp("2022-01-03"), [], ROOT)


def test_locked_run_rules_and_reuse(tmp_path):
    pre = tmp_path / "prereg.md"
    pre.write_text("signal X: long top decile, judged on net Sharpe > 0.3\n")
    cfg = _cfg(
        purpose="locked_validation",
        data={"first_decision": "2022-01-03"},
        locked={"signal_id": "X", "prereg_file": str(pre)},
    )
    led = tmp_path / "trials.jsonl"
    info = locked.check(cfg, pd.Timestamp("2026-12-31"), [led], ROOT)
    assert info["reuse_count"] == 0 and len(info["prereg_sha256"]) == 64
    with pytest.raises(ValueError, match="forward record"):
        locked.check(cfg, pd.Timestamp("2027-01-05"), [led], ROOT)
    bad = {**cfg, "data": {"first_decision": "2021-06-01"}}
    with pytest.raises(ValueError, match="first_decision"):
        locked.check(bad, pd.Timestamp("2026-12-31"), [led], ROOT)
    with pytest.raises(ValueError, match="prereg_file"):
        locked.check({**cfg, "locked": {"signal_id": "X"}}, pd.Timestamp("2026-12-31"), [led], ROOT)
    led.write_text(json.dumps({"purpose": "locked_validation", "locked": {"signal_id": "X"}}) + "\n")
    with pytest.raises(ValueError, match="already had 1"):
        locked.check(cfg, pd.Timestamp("2026-12-31"), [led], ROOT)
    again = {**cfg, "locked": {**cfg["locked"], "reuse_reason": "data fix in corporate_actions.yaml"}}
    assert locked.check(again, pd.Timestamp("2026-12-31"), [led], ROOT)["reuse_count"] == 1


def test_runner_enforces_discovery_end(tmp_path):
    sessions = expected_sessions(pd.Timestamp("2019-01-02"), pd.Timestamp("2022-06-30"))
    bars, factors = make_synthetic(sessions, seed=3)
    snap = write_snapshot({"bars": bars, "factors": factors}, {"synthetic": True}, root=tmp_path / "snaps")
    cfg = yaml.safe_load((ROOT / "configs/experiments/h1_trend_v0.yaml").read_text())
    cfg["data"]["snapshot"] = snap.name
    cfg["stage"] = 2
    kw = dict(
        data_root=tmp_path / "snaps", ledger_path=tmp_path / "trials.jsonl", runs_root=tmp_path / "runs"
    )
    with pytest.raises(ValueError, match="discovery"):
        run(cfg, **kw)
    cfg["data"]["end"] = "2021-12-31"
    rec = run(cfg, **kw)
    assert rec["window"]["end"] <= "2021-12-31" and "locked" not in rec
