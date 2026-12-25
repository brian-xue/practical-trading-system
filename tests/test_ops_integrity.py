"""Phase 5 v1.1: ledger anchors, newline handling, staged backup and restore, halt persistence.

Each failure from the 2026-12-25 review is reproduced first (the test states what happened
before the fix) and then checked against the fixed behaviour.
"""

from __future__ import annotations

import gzip
import io
import json
import os
import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

from pts.ops.backup import check_extends, make_snapshot, restore
from pts.ops.calendar import MarketCalendar
from pts.ops.data import ReplaySource
from pts.ops.ledger import Ledger, LedgerCorruptError, canonical
from pts.ops.rehearsal import SimClock, synthetic_bars
from pts.ops.runner import EXIT_ERROR, EXIT_OK, Runner, audit, load_config

ROOT = Path(__file__).resolve().parents[1]
CAL = MarketCalendar()
CFG = load_config(ROOT / "configs" / "ops" / "shadow_v1.yaml")
START = date(2026, 11, 30)
READY = timedelta(minutes=125)
ROWS = synthetic_bars(CAL, START - timedelta(days=21), START + timedelta(days=60))


def make(state: Path, cfg=None):
    cfg = dict(cfg or CFG, start_session=START.isoformat(), version="test-v1")
    clock = SimClock(CAL.info(START).close_utc)
    src = ReplaySource(ROWS)
    r = Runner(
        cfg,
        state,
        src,
        provenance="rehearsal",
        clock=clock,
        calendar=CAL,
        code_version="t",
        log_stream=io.StringIO(),
    )
    return r, clock, src


def at(r, clock, src, s: date):
    t = CAL.info(s).close_utc + READY
    clock.set(t)
    src.available_through = CAL.latest_finished(t, timedelta(0))
    return r.run()


def run_through(state: Path, last: date, first: date = START):
    r, clock, src = make(state)
    for s in CAL.sessions_between(first, last):
        assert at(r, clock, src, s) == EXIT_OK
    return r


def actions(path: Path) -> dict:
    led = Ledger(path, "rehearsal")
    return {
        (x["payload"]["portfolio"], x["payload"]["session"]): x["payload"]["action"]
        for x in led.of_kind("decision")
    }


# -- 1. truncation, rollback and divergence --------------------------------------------------
def test_truncated_ledger_is_refused_and_no_decision_is_replaced(tmp_path):
    r = run_through(tmp_path, date(2026, 12, 2))
    lines = r.ledger_path.read_text().splitlines()
    assert len(lines) == 28
    # Before the fix: a ledger cut to 20 complete records verified, and the next run recorded
    # the 2026-12-02 decisions again as MISSED (they had been HOLD).
    r.ledger_path.write_text("\n".join(lines[:20]) + "\n")
    cut = r.ledger_path.read_bytes()
    with pytest.raises(LedgerCorruptError, match="truncated or rolled back"):
        Ledger(r.ledger_path, "rehearsal")
    r2, c2, s2 = make(tmp_path)
    assert at(r2, c2, s2, date(2026, 12, 3)) == EXIT_ERROR
    assert r.ledger_path.read_bytes() == cut  # nothing appended, nothing re-decided
    assert (tmp_path / "HALT").read_text().startswith("fail closed")
    alerts = [json.loads(x) for x in (tmp_path / "alerts.jsonl").read_text().splitlines()]
    assert alerts[-1]["level"] == "critical" and "truncated" in alerts[-1]["message"]


def test_whole_ledger_rollback_is_caught_by_the_heartbeat_anchor(tmp_path):
    r = run_through(tmp_path, date(2026, 12, 1))
    old = {p.name: p.read_bytes() for p in (tmp_path / "ledger").iterdir()}
    r = run_through(tmp_path, date(2026, 12, 3), first=date(2026, 12, 2))
    for name, data in old.items():  # ledger and its anchors both rolled back to an older copy
        (tmp_path / "ledger" / name).write_bytes(data)
    r2, c2, s2 = make(tmp_path)
    assert at(r2, c2, s2, date(2026, 12, 4)) == EXIT_ERROR
    msg = json.loads((tmp_path / "alerts.jsonl").read_text().splitlines()[-1])["message"]
    assert "heartbeat" in msg
    assert Ledger(r.ledger_path, "rehearsal").get("decision:P0:2026-12-02") is None  # not re-decided


def test_divergent_history_of_the_same_length_is_refused(tmp_path):
    r = run_through(tmp_path, date(2026, 12, 1))
    other = tmp_path / "other"
    led = Ledger(other / "l.jsonl", "rehearsal")
    for rec in Ledger(r.ledger_path, "rehearsal").records:
        led.append(
            rec["key"], rec["kind"], dict(rec["payload"], note="x") if rec["seq"] == 3 else rec["payload"]
        )
    shutil.copy(other / "l.jsonl", r.ledger_path)  # a different, internally valid chain
    with pytest.raises(LedgerCorruptError, match="different history"):
        Ledger(r.ledger_path, "rehearsal")


def test_missing_anchor_file_fails_closed_and_adopt_needs_explicit_call(tmp_path):
    r = run_through(tmp_path, START)
    anchors = r.ledger_path.with_name(r.ledger_path.name + ".anchors")
    anchors.unlink()
    with pytest.raises(LedgerCorruptError, match="no anchor file"):
        Ledger(r.ledger_path, "rehearsal")
    anchors.write_text("")
    led = Ledger(r.ledger_path, "rehearsal")  # an empty anchor file proves nothing; chain still checked
    led.adopt_anchors()
    assert len(anchors.read_text().splitlines()) == len(led.records)


# -- 2. complete records without a trailing newline -------------------------------------------
def test_complete_last_record_without_newline_is_kept(tmp_path):
    r = run_through(tmp_path, START)
    n = len(Ledger(r.ledger_path, "rehearsal").records)
    # Before the fix: the next append was glued to this line, and the run after that moved
    # both valid records to a .torn file.
    r.ledger_path.write_bytes(r.ledger_path.read_bytes().rstrip(b"\n"))
    r2, c2, s2 = make(tmp_path)
    assert at(r2, c2, s2, date(2026, 12, 1)) == EXIT_OK
    r3, c3, s3 = make(tmp_path)
    assert at(r3, c3, s3, date(2026, 12, 2)) == EXIT_OK
    led = Ledger(r.ledger_path, "rehearsal")
    assert not list((tmp_path / "ledger").glob("*.torn.*"))
    assert len(led.records) > n and led.get("decision:P2:2026-11-30") is not None
    assert any("newline added" in x["payload"]["note"] for x in led.of_kind("recovery"))
    assert audit(led, r.cfg, CAL) == []


def test_append_after_an_external_edit_left_no_newline(tmp_path):
    p = tmp_path / "l.jsonl"
    led = Ledger(p, "rehearsal")
    led.append("a", "x", {"i": 0})
    p.write_bytes(p.read_bytes().rstrip(b"\n"))  # after the ledger was opened
    led.append("b", "x", {"i": 1})
    assert [x["key"] for x in Ledger(p, "rehearsal").records] == ["a", "b"]


def test_torn_line_is_quarantined_but_an_anchored_record_is_not_torn(tmp_path):
    p = tmp_path / "l.jsonl"
    led = Ledger(p, "rehearsal")
    for i in range(3):
        led.append(f"k{i}", "x", {"i": i})
    lines = p.read_bytes().split(b"\n")
    p.write_bytes(b"\n".join(lines[:2]) + b"\n" + lines[2][:40])  # record 2 cut mid-line
    with pytest.raises(LedgerCorruptError, match="truncated"):
        Ledger(p, "rehearsal")  # record 2 was anchored, so this is loss, not a torn write
    q = tmp_path / "m.jsonl"
    led = Ledger(q, "rehearsal")
    led.append("k0", "x", {})
    with open(q, "a") as fh:
        fh.write('{"seq": 1, "key": "k1"')
    with open(q.with_name("m.jsonl.anchors"), "a") as fh:
        fh.write('{"seq": 1, "ha')  # the anchor line was cut too
    led = Ledger(q, "rehearsal")
    assert len(led.records) == 1 and led.recovered
    led.append("k1", "x", {})
    assert len(Ledger(q, "rehearsal").records) == 2


# -- 3. halt state ----------------------------------------------------------------------------
def test_lost_halt_file_is_recreated_and_only_resume_clears_it(tmp_path):
    r, clock, src = make(tmp_path)
    assert at(r, clock, src, START) == EXIT_OK
    (tmp_path / "HALT").write_text("operator halt\n")
    assert at(r, clock, src, date(2026, 12, 1)) == EXIT_OK
    (tmp_path / "HALT").unlink()  # lost (crash, restore, manual delete)
    assert at(r, clock, src, date(2026, 12, 2)) == EXIT_OK
    assert (tmp_path / "HALT").exists()
    assert actions(r.ledger_path)[("P1", "2026-12-02")] == "HALTED"
    cfg_file = tmp_path / "cfg.yaml"
    import yaml

    cfg_file.write_text(yaml.safe_dump(r.cfg))
    out = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "ops_run.py"),
            "resume",
            "--reason",
            "checked",
            "--config",
            str(cfg_file),
            "--state",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert out.returncode == 0, out.stderr
    assert not (tmp_path / "HALT").exists()
    assert at(r, clock, src, date(2026, 12, 3)) == EXIT_OK
    assert actions(r.ledger_path)[("P1", "2026-12-03")] in ("HOLD", "TRADE")
    states = [x["payload"]["state"] for x in Ledger(r.ledger_path, "rehearsal").of_kind("halt_state")]
    assert states == ["on", "off"]


# -- 4. staged restore (Python level) -----------------------------------------------------------
def _snap(state, out):
    return make_snapshot(state, out)


def test_restore_never_replaces_healthy_local_with_a_corrupt_snapshot(tmp_path):
    state, bucket = tmp_path / "state", tmp_path / "bucket"
    run_through(state, date(2026, 12, 1))
    m1 = _snap(state, bucket)
    run_through(state, date(2026, 12, 3), first=date(2026, 12, 2))
    m2 = _snap(state, bucket)
    # Before the fix: the restore script copied the newest bucket object over the local ledger
    # first and verified afterwards, so a corrupt copy replaced healthy local history.
    bad = bucket / m2["id"] / "test-v1.jsonl.gz"
    data = gzip.decompress(bad.read_bytes()).replace(b'"HOLD"', b'"TRADE"', 1)
    bad.write_bytes(gzip.compress(data))
    before = (state / "ledger" / "test-v1.jsonl").read_bytes()
    rep = restore(state, bucket, apply=True, main_ledger="test-v1.jsonl")
    assert rep["action"] == "kept_local"
    assert {x["id"] for x in rep["rejected"]} == {m1["id"], m2["id"]}  # corrupt, and shorter
    assert (state / "ledger" / "test-v1.jsonl").read_bytes() == before


def test_restore_falls_back_to_an_older_valid_snapshot_and_holds(tmp_path):
    state, bucket = tmp_path / "state", tmp_path / "bucket"
    run_through(state, date(2026, 12, 1))
    (state / "HALT").write_text("operator halt\n")
    m1 = _snap(state, bucket)
    run_through(state, date(2026, 12, 3), first=date(2026, 12, 2))
    m2 = _snap(state, bucket)
    (bucket / m2["id"] / "manifest.json").write_text("{")  # newest snapshot unreadable
    new_vm = tmp_path / "new"
    rep = restore(new_vm, bucket, apply=True, main_ledger="test-v1.jsonl")
    assert rep["action"] == "restore" and rep["chosen"] == m1["id"] and rep["hold"]
    assert (new_vm / "HALT").exists() and (new_vm / "RESTORE_HOLD").exists()
    r, clock, src = make(new_vm)
    assert at(r, clock, src, date(2026, 12, 4)) == EXIT_ERROR  # no run until the hold is accepted
    assert Ledger(new_vm / "ledger" / "test-v1.jsonl", "rehearsal").get("decision:P0:2026-12-02") is None


def test_check_extends_detects_shorter_and_divergent_local(tmp_path):
    state, bucket = tmp_path / "state", tmp_path / "bucket"
    run_through(state, date(2026, 12, 2))
    m = _snap(state, bucket)
    assert check_extends(state, m) == []
    other = tmp_path / "other"
    run_through(other, date(2026, 12, 1))
    probs = check_extends(other, m)
    assert probs and "bucket already has" in probs[0]


# -- 5. end to end with the real backup and restore scripts -----------------------------------
def _env(tmp_path: Path, cfg_path: Path) -> dict:
    etc = tmp_path / "etc"
    etc.mkdir(exist_ok=True)
    (etc / "config.env").write_text("BUCKET=unused\n")
    (etc / "shadow.env").write_text(f"SHADOW_IMAGE=unused\nSHADOW_CONFIG={cfg_path}\n")
    return dict(
        os.environ,
        PTS_ETC=str(etc),
        PTS_ROOT=str(tmp_path / "var"),
        PTS_BACKUP_URL=str(tmp_path / "bucket"),
        PTS_PY=f"{sys.executable} {ROOT / 'scripts' / 'ops_run.py'}",
    )


def _sh(script: str, env: dict, *args) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(ROOT / "scripts" / "cloud" / script), *args],
        env=env,
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_halt_only_preview_and_repeated_restore_preserve_history(tmp_path):
    state, snapshots = tmp_path / "state", tmp_path / "bucket"
    runner = run_through(state, date(2026, 12, 1))
    original = runner.ledger_path.read_bytes()
    heartbeat = (state / "heartbeat.json").read_bytes()
    halt = state / "HALT"
    halt.write_text("paused by operator\n")
    make_snapshot(state, snapshots)
    halt.unlink()
    preview = restore(state, snapshots, apply=False)
    assert preview["action"] == "would_restore" and preview["halt_only"]
    assert not halt.exists()
    assert restore(state, snapshots, apply=True)["halt_only"]
    assert halt.read_text() == "paused by operator\n"
    halt.write_text("newer local reason\n")
    assert restore(state, snapshots, apply=True)["action"] == "already_current"
    assert halt.read_text() == "newer local reason\n"
    assert (state / "heartbeat.json").read_bytes() == heartbeat
    assert runner.ledger_path.read_bytes() == original
    r, clock, src = make(state)
    assert at(r, clock, src, date(2026, 12, 2)) == EXIT_OK
    assert actions(r.ledger_path)["P0", "2026-12-02"] == "HALTED"


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_backup_and_restore_rehearsal_with_isolated_storage(tmp_path):
    import yaml

    cfg = dict(CFG, start_session=START.isoformat(), version="test-v1")
    cfg_path = tmp_path / "cfg.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg))
    env = _env(tmp_path, cfg_path)
    state = tmp_path / "var" / "state"
    bucket = tmp_path / "bucket" / "snapshots"
    # sessions 1-2, backup, unchanged backup, sessions 3-4 with HALT on, backup
    run_through(state, date(2026, 12, 1))
    assert _sh("ops_shadow_backup.sh", env).returncode == 0
    assert _sh("ops_shadow_backup.sh", env).returncode == 0
    assert len(list(bucket.iterdir())) == 1  # no new snapshot without a ledger change
    first = sorted(bucket.iterdir())[0]
    first_bytes = {p.name: p.read_bytes() for p in first.iterdir()}
    (state / "HALT").write_text("operator halt\n")
    run_through(state, date(2026, 12, 3), first=date(2026, 12, 2))
    assert _sh("ops_shadow_backup.sh", env).returncode == 0
    snaps = sorted(bucket.iterdir())
    assert len(snaps) == 2
    assert {p.name: p.read_bytes() for p in first.iterdir()} == first_bytes  # earlier copy untouched
    full = (state / "ledger" / "test-v1.jsonl").read_bytes()

    # A new VM: empty state, restore from the bucket, then the timer resumes the work.
    shutil.move(str(state), str(tmp_path / "old_state"))
    dry = _sh("ops_shadow_restore.sh", env)
    assert dry.returncode == 0 and '"would_restore"' in dry.stdout and not (state / "ledger").exists()
    out = _sh("ops_shadow_restore.sh", env, "--apply")
    assert out.returncode == 0, out.stdout + out.stderr
    assert (state / "ledger" / "test-v1.jsonl").read_bytes() == full
    assert (state / "HALT").exists() and not (state / "RESTORE_HOLD").exists()  # halt survived
    r, clock, src = make(state)
    assert at(r, clock, src, date(2026, 12, 4)) == EXIT_OK
    assert actions(r.ledger_path)[("P1", "2026-12-04")] == "HALTED"
    assert audit(Ledger(r.ledger_path, "rehearsal"), r.cfg, CAL) == []

    # The bucket's newest copy is corrupted; a healthy local ledger is kept, not replaced.
    assert _sh("ops_shadow_backup.sh", env).returncode == 0
    newest = sorted(bucket.iterdir())[-1]
    gz = newest / "test-v1.jsonl.gz"
    gz.write_bytes(gzip.compress(gzip.decompress(gz.read_bytes())[:-200]))
    local = (state / "ledger" / "test-v1.jsonl").read_bytes()
    out = _sh("ops_shadow_restore.sh", env, "--apply")
    assert '"kept_local"' in out.stdout
    assert (state / "ledger" / "test-v1.jsonl").read_bytes() == local

    # A rolled-back local state is never uploaded over the bucket's history.
    shutil.rmtree(state)
    shutil.copytree(tmp_path / "old_state", state)
    lines = (state / "ledger" / "test-v1.jsonl").read_text().splitlines()
    (state / "ledger" / "test-v1.jsonl").write_text("\n".join(lines[:-3]) + "\n")
    (state / "ledger" / "test-v1.jsonl.anchors").write_text(
        "".join(canonical({"seq": i, "hash": json.loads(x)["hash"]}) + "\n" for i, x in enumerate(lines[:-3]))
    )
    (state / "backup_last.json").unlink()
    (state / "HALT").unlink()
    out = _sh("ops_shadow_backup.sh", env)
    assert out.returncode != 0 and "PTS_ALERT" in out.stderr
    assert (state / "HALT").exists()
    assert len(list(bucket.iterdir())) == 3
