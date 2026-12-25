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


def test_heartbeat_is_about_two_hours():
    policy = json.loads((ROOT / "deploy" / "ops" / "alert_policy_heartbeat.json").read_text())
    absence = _seconds(policy["conditions"][0]["conditionAbsent"]["duration"])
    assert 90 * 60 <= absence <= 150 * 60


def test_error_policy_also_matches_host_alerts():
    policy = json.loads((ROOT / "deploy" / "ops" / "alert_policy_errors.json").read_text())
    flt = policy["conditions"][0]["conditionMatchedLog"]["filter"]
    lib = (ROOT / "scripts" / "cloud" / "ops_shadow_lib.sh").read_text()
    assert "gcloud logging write pts-shadow-host" in lib and "/logs/pts-shadow-host" in flt
    assert "PTS_ALERT" in flt


def test_deploy_installs_every_sourced_script_and_runs_the_ops_tests_in_the_image():
    deploy = (ROOT / "scripts" / "cloud" / "deploy_ops_shadow.sh").read_text()
    cloud = ROOT / "scripts" / "cloud"
    for name in ("ops_shadow_run.sh", "ops_shadow_backup.sh", "ops_shadow_restore.sh"):
        assert f"/tmp/{name}" in deploy
        for sourced in re.findall(r'source "\$\(dirname "\$0"\)/(\S+?)"', (cloud / name).read_text()):
            assert f"$HERE/{sourced}" in deploy and f"/tmp/{sourced}" in deploy, sourced
    for t in sorted((ROOT / "tests").glob("test_ops_*.py")):
        if t.name != "test_ops_deploy.py":  # deploy/ is not copied into the image
            assert f"tests/{t.name}" in deploy, t.name
    dockerfile = (ROOT / "Dockerfile").read_text()
    for d in ("src", "scripts", "configs", "tests"):
        assert f"COPY {d} ./{d}" in dockerfile


def test_scripts_parse():
    import subprocess

    for f in sorted((ROOT / "scripts" / "cloud").glob("*.sh")):
        out = subprocess.run(["bash", "-n", str(f)], capture_output=True, text=True)
        assert out.returncode == 0, (f.name, out.stderr)
