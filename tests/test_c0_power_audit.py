from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import c0_power_audit as audit  # noqa: E402
from test_c0_feasibility import install_fakes  # noqa: E402


def test_power_audit_end_to_end(tmp_path, monkeypatch):
    install_fakes(audit.c0, monkeypatch)
    monkeypatch.setattr(audit, "MIN_REF", 5)
    rc = audit.main(["--skip-form345", "--report-dir", str(tmp_path)])
    assert rc == 0
    rep = json.loads((tmp_path / "power_audit__t.json").read_text())
    t = rep["timestamps"]
    # the fake stamps (16:10, some on weekends) match neither reading: Eastern kept with a warning
    assert t["acceptance_time_reading"]["used"] == "eastern" and "warning" in t["acceptance_time_reading"]
    assert t["hour_profile_new_york"]["after_close_1600_1730"] == 1.0
    assert t["eastern_reading_effect"]["share_first_session_earlier_under_eastern"] == 0.0
    assert set(rep["sue"]["periods"]) == set(audit.PERIODS)
    pooled = rep["sue"]["periods"]["pooled_2009_2021"]
    assert pooled["valid_sue"] > 0 and pooled["n_top"] > 0 and pooled["n_bottom"] > 0
    # the corrected two-sample rule is twice the one-sample number of the first run at equal tails
    if pooled["n_top"] == pooled["n_bottom"]:
        ratio = pooled["written_rule_two_sample_mde"] / pooled["c0_run_one_sample_mde_for_reference"]
        assert abs(ratio - 2.0) < 0.01
    ear = rep["ear"]["periods"]["pooled_2009_2021"]
    assert ear["events"] == 2 * 12 * 4
    assert rep["sue_with_reaction"]["restrictions"]["sue_matched_to_an_earnings_8k"] > 0
    mc = rep["families"]["management_change"]["periods"]["pooled_2009_2021"]
    assert mc["events"] == 24 and mc["gate_written_rule_passes"] is False
    assert "pending" in rep["top_officer_departures"]
    assert rep["restructuring"]["events"] == 0
