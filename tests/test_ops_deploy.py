"""Offline checks of the Cloud Monitoring alert policies shipped in deploy/ops.

Limits from the Cloud Monitoring docs (read 2026-12-25): a metric-absence condition's absence
time is at most 23.5 hours, and alignment period plus absence time must not exceed 25 hours. The
alignment period is at least 60 seconds and a whole number of minutes.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_ABSENCE_S = int(23.5 * 3600)
MAX_ALIGN_PLUS_ABSENCE_S = 25 * 3600
TIMER_INTERVAL_S = 30 * 60
HEARTBEAT_EVENTS = {"run_complete", "nothing_to_do", "waiting_for_data"}


def _seconds(value: str) -> int:
    assert re.fullmatch(r"\d+s", value), value
    return int(value[:-1])


def _absent_conditions():
    for path in sorted((ROOT / "deploy" / "ops").glob("alert_policy_*.json")):
        policy = json.loads(path.read_text())
        for cond in policy["conditions"]:
            if "conditionAbsent" in cond:
                yield path.name, cond["conditionAbsent"]


def test_absence_conditions_within_google_limits():
    found = list(_absent_conditions())
    assert found, "expected at least one metric-absence policy"
    for name, c in found:
        absence = _seconds(c["duration"])
        for agg in c.get("aggregations", []):
            align = _seconds(agg["alignmentPeriod"])
            assert align >= 60 and align % 60 == 0, name
            assert align + absence <= MAX_ALIGN_PLUS_ABSENCE_S, name
        assert absence <= MAX_ABSENCE_S, name


def test_heartbeat_window_fits_the_timer():
    policy = json.loads((ROOT / "deploy" / "ops" / "alert_policy_heartbeat.json").read_text())
    c = policy["conditions"][0]["conditionAbsent"]
    absence = _seconds(c["duration"])
    align = _seconds(c["aggregations"][0]["alignmentPeriod"])
    # several missed 30-minute runs before an alert, and the window covers whole alignment periods
    assert absence >= 4 * TIMER_INTERVAL_S
    assert absence >= 2 * align
    timer = (ROOT / "deploy" / "ops" / "pts-shadow.timer").read_text()
    assert "*:05,35:00" in timer


def test_heartbeat_metric_counts_every_normal_run_ending():
    script = (ROOT / "scripts" / "cloud" / "setup_ops_alerts.sh").read_text()
    counted = set(re.findall(r'\\"event\\": \\"(\w+)\\"', script))
    assert counted == HEARTBEAT_EVENTS
    runner = (ROOT / "src" / "pts" / "ops" / "runner.py").read_text()
    for event in HEARTBEAT_EVENTS:
        assert f'self.log("INFO", "{event}"' in runner, event
