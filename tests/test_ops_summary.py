"""ops-summary: a read-only operational summary of a shadow state directory."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime

import test_ops_final_fixes as ff
import test_ops_integrity as integrity
import yaml

from pts.ops.probe import probe_publication
from pts.ops.summary import operational_summary, render

CFG = dict(integrity.CFG, start_session=integrity.START.isoformat(), version="test-v1")
NOW = datetime(2026, 12, 11, 12, tzinfo=UTC)


def _hashes(root):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_summary_reports_runs_ledger_books_and_changes_nothing(tmp_path):
    state = tmp_path / "s"
    integrity.run_through(state, date(2026, 12, 10))
    before = _hashes(state)
    s = operational_summary(state, CFG, days=30, now=NOW)
    assert _hashes(state) == before  # read-only
    assert s["runs"]["runs"] == 9 and s["runs"]["ok"] == 9 and s["runs"]["failed"] == 0
    led = s["ledger"]
    assert led["checked"] and led["problems"] == [] and led["sessions_done"] == 9
    assert led["last_session"] == "2026-12-10" and set(led["portfolios"]) == {"P0", "P1", "P2"}
    assert sum(led["decisions"].values()) == 27 and led["data_status"] == {"complete": 27}
    p1 = led["portfolios"]["P1"]
    assert p1["costs"] > 0 and p1["return_pct"] is not None
    assert s["holds"] == [] and s["alerts"]["count"] == 0
    text = render(s)
    assert "integrity OK" in text and "P1: equity $" in text and "billing console is the record" in text


def test_summary_flags_a_tampered_ledger_and_holds(tmp_path):
    state = tmp_path / "s"
    integrity.run_through(state, date(2026, 12, 3))
    led = state / "ledger" / "test-v1.jsonl"
    lines = led.read_text().splitlines()
    rec = json.loads(lines[-3])
    rec["payload"]["equity"] = 1.0  # a hand edit
    lines[-3] = json.dumps(rec)
    led.write_text("\n".join(lines) + "\n")
    (state / "HALT").write_text("operator stop\n")
    s = operational_summary(state, CFG, days=30, now=NOW)
    assert s["ledger"]["problems"] and s["holds"] == ["HALT"]
    assert "PROBLEMS" in render(s) and "Holds: HALT" in render(s)


def test_summary_before_the_start_shows_probe_latency_and_failures(tmp_path):
    state = tmp_path / "s"
    ff.probe_publication(ff.Flaky(published=set()), ff.CAL, ["SPY", "GLD"], ff._at(30), state)
    probe_publication(ff.Flaky(down={"GLD"}, published={"SPY"}), ff.CAL, ["SPY", "GLD"], ff._at(60), state)
    probe_publication(ff.Flaky(published={"SPY", "GLD"}), ff.CAL, ["SPY", "GLD"], ff._at(90), state)
    cfg = dict(CFG, start_session="2027-01-04")
    s = operational_summary(state, cfg, days=7, now=datetime(2026, 12, 22, 12, tzinfo=UTC))
    p = s["probe"]
    assert not s["forward_recording"] and s["ledger"] == {"exists": False}
    assert p["sessions"] == 1 and p["rows"] == 2 and p["failed_checks"] == 1
    assert p["first_seen_median_minutes"] == 75.0 and p["first_seen_max_minutes"] == 90.0
    assert p["requests_estimate"] == 5  # 2 + 2 + 1 (SPY was not asked again)
    assert "1 failed checks (unknown, not absent)" in render(s)


def test_ops_summary_cli_exit_code(tmp_path):
    import subprocess
    import sys

    def run(*extra):
        out = subprocess.run(
            [sys.executable, str(integrity.ROOT / "scripts" / "ops_run.py"), *args, *extra],
            capture_output=True,
            text=True,
        )
        return out.returncode, out.stdout

    state = tmp_path / "s"
    integrity.run_through(state, date(2026, 12, 3))
    cfg_path = tmp_path / "cfg.yaml"
    cfg_path.write_text(yaml.safe_dump(CFG))
    args = ["ops-summary", "--config", str(cfg_path), "--state", str(state), "--days", "400"]
    code, out = run()
    assert code == 0 and "Shadow operations summary" in out
    code, out = run("--json")
    assert code == 0 and json.loads(out)["ledger"]["problems"] == []
    (state / "INTEGRITY_HOLD").write_text("x\n")
    assert run()[0] == 1
