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


def _row(tid, dataset, end, **kw):
    return json.dumps(
        {
            "trial_id": tid,
            "config": {"membership_universe": {"dataset": dataset}},
            "window": {"end": end},
            **kw,
        }
    )


def test_exploratory_reuse_needs_a_window_already_seen(tmp_path):
    led = tmp_path / "trials.jsonl"
    led.write_text(
        _row("H-7-0003", "membership_iwm", "2026-12-11", purpose="research")
        + "\n"
        + _row("H-2-0001", "membership", "2026-12-11", purpose="research")
        + "\n"
        + _row("H-9-0001", "membership_ijh", "2021-12-31", purpose="research")
        + "\n"
    )
    base = _cfg(
        purpose="exploratory_reuse",
        membership_universe={"dataset": "membership_iwm"},
        locked={"signal_id": "E1-gbm-rank", "reason": "E-1 on the H-7 window", "seen_in": ["H-7-0003"]},
    )
    info = locked.check(base, pd.Timestamp("2026-12-11"), [led], ROOT)
    assert info["access"] == "exploratory_reuse" and info["confirmatory"] is False
    assert info["access_number"] == 2 and info["signal_prior_accesses"] == 0
    # a trial on another universe, or one that stopped at discovery, cannot vouch for the window
    for tid in ("H-2-0001", "H-9-0001", "H-404"):
        bad = {**base, "locked": {**base["locked"], "seen_in": [tid]}}
        with pytest.raises(ValueError, match=r"did not see|not in the ledger"):
            locked.check(bad, pd.Timestamp("2026-12-11"), [led], ROOT)
    with pytest.raises(ValueError, match=r"needs locked\.signal_id"):
        locked.check({**base, "locked": {"signal_id": "x"}}, pd.Timestamp("2026-12-11"), [led], ROOT)
    with pytest.raises(ValueError, match="forward record"):
        locked.check(base, pd.Timestamp("2027-01-05"), [led], ROOT)


def test_validation_after_exploration_is_not_confirmatory(tmp_path):
    pre = tmp_path / "prereg.md"
    pre.write_text("E1 gbm rank: confirm on mid caps\n")
    led = tmp_path / "trials.jsonl"
    led.write_text(
        _row(
            "E-1-0001",
            "membership_iwm",
            "2026-12-11",
            purpose="exploratory_reuse",
            locked={"signal_id": "S", "confirmatory": False},
        )
        + "\n"
    )

    def cfg(dataset):
        return _cfg(
            purpose="locked_validation",
            membership_universe={"dataset": dataset},
            data={"first_decision": "2022-01-31"},
            locked={"signal_id": "S", "prereg_file": str(pre)},
        )

    same = locked.check(cfg("membership_iwm"), pd.Timestamp("2026-12-11"), [led], ROOT)
    assert same["confirmatory"] is False and "E-1-0001" in same["not_confirmatory_because"]
    other = locked.check(cfg("membership_ijh"), pd.Timestamp("2026-12-11"), [led], ROOT)
    assert other["confirmatory"] is True and other["universe_prior_accesses"] == 0


def test_reuse_report_lists_every_access(tmp_path):
    import importlib.util

    spec = importlib.util.spec_from_file_location("rr", ROOT / "scripts" / "locked_reuse_report.py")
    rr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rr)
    led = tmp_path / "trials.jsonl"
    led.write_text(
        _row("H-7-0003", "membership_iwm", "2026-12-11", purpose="research")
        + "\n"
        + _row(
            "E-1-0001",
            "membership_iwm",
            "2026-12-11",
            purpose="exploratory_reuse",
            locked={"signal_id": "S", "universe": "membership_iwm", "confirmatory": False},
        )
        + "\n"
    )
    rep = rr.build([led])
    assert rep["signals"]["S"]["exploratory_accesses"] == 1 and rep["signals"]["S"]["confirmatory_runs"] == 0
    assert rep["universe_window_accesses"]["membership_iwm"] == {"research": 1, "exploratory_reuse": 1}


def test_diagnostic_reuse_rules(tmp_path):
    led = tmp_path / "trials.jsonl"
    mu = {"dataset": "membership"}
    look = {
        "trial_id": "A-3-0013",
        "purpose": "locked_validation",
        "config": {"membership_universe": mu},
        "window": {"end": "2026-12-11"},
        "locked": {"signal_id": "X"},
    }
    led.write_text(json.dumps(look) + "\n")
    base = _cfg(
        purpose="diagnostic_reuse",
        membership_universe=mu,
        locked={"signal_id": "X", "reason": "complete months only", "diagnostic_of": ["A-3-0013"]},
    )
    info = locked.check(base, pd.Timestamp("2026-12-11"), [led], ROOT)
    assert info["access"] == "diagnostic_reuse" and info["confirmatory"] is False
    assert info["diagnostic_number"] == 1
    with pytest.raises(ValueError, match="diagnostic_of"):
        locked.check(
            {**base, "locked": {"signal_id": "X", "reason": "r"}}, pd.Timestamp("2026-12-11"), [led], ROOT
        )
    other = {**base, "locked": {**base["locked"], "diagnostic_of": ["A-3-0099"]}}
    with pytest.raises(ValueError, match="re-examines a look"):
        locked.check(other, pd.Timestamp("2026-12-11"), [led], ROOT)
    # a diagnostic is not a look, but a later look of the same signal is no longer confirmatory
    diag = {
        "trial_id": "A-3-0025",
        "purpose": "diagnostic_reuse",
        "config": {"membership_universe": mu},
        "window": {"end": "2026-12-11"},
        "locked": {"signal_id": "X"},
    }
    with led.open("a") as f:
        f.write(json.dumps(diag) + "\n")
    assert locked.check(base, pd.Timestamp("2026-12-11"), [led], ROOT)["diagnostic_number"] == 2
    pre = tmp_path / "prereg.md"
    pre.write_text("x\n")
    again = _cfg(
        purpose="locked_validation",
        membership_universe=mu,
        data={"first_decision": "2022-01-31"},
        locked={"signal_id": "X", "prereg_file": str(pre), "reuse_reason": "test"},
    )
    info = locked.check(again, pd.Timestamp("2026-12-11"), [led], ROOT)
    assert info["reuse_count"] == 1 and info["confirmatory"] is False
