"""Phase 5 v1.2: cases next to the seven in test_phase5_review.py (2026-12-25 review of 19e5f6f).

Rollback recovery, real-data acceptance, withdrawn corporate-action revisions and the backup
listing, each checked one step past the reviewed case.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest
import test_ops_corporate_actions as ca
import test_ops_integrity as integrity
import test_ops_real_data as market

from pts.ops.backup import make_snapshot, restore
from pts.ops.ledger import Ledger
from pts.ops.runner import EXIT_ERROR, EXIT_OK, INTEGRITY_HOLD, audit, resume_halt

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "scripts" / "cloud" / "ops_shadow_lib.sh"


# -- 1. rollback recovery ---------------------------------------------------------------------
def _rolled_back(tmp_path):
    state, bucket = tmp_path / "state", tmp_path / "snapshots"
    integrity.run_through(state, date(2026, 12, 1))
    old = {p.name: p.read_bytes() for p in (state / "ledger").iterdir()}
    runner = integrity.run_through(state, date(2026, 12, 3), first=date(2026, 12, 2))
    trusted = json.loads((state / "heartbeat.json").read_text())["ledger_anchor"]
    make_snapshot(state, bucket)
    for name, data in old.items():
        (state / "ledger" / name).write_bytes(data)
    return state, bucket, trusted, runner.ledger_path


def _tick(state, day=date(2026, 12, 4)):
    r, clock, src = integrity.make(state)
    return integrity.at(r, clock, src, day)


def test_integrity_hold_keeps_the_trusted_anchor_and_blocks_resume(tmp_path):
    state, _, trusted, ledger = _rolled_back(tmp_path)
    before = ledger.read_bytes()
    assert _tick(state) == EXIT_ERROR
    hold = json.loads((state / INTEGRITY_HOLD).read_text())
    assert hold["trusted_anchor"] == trusted
    hb = json.loads((state / "heartbeat.json").read_text())
    assert hb["ledger_anchor"] == trusted and hb["integrity_hold"] is True
    assert ledger.read_bytes() == before  # no alert, decision or halt record appended
    with pytest.raises(ValueError, match="INTEGRITY_HOLD"):
        resume_halt(state, ledger, "try to resume")
    assert ledger.read_bytes() == before
    # Rolling the anchor files back too, or deleting heartbeat.json, does not clear the hold.
    (state / "heartbeat.json").unlink()
    assert _tick(state) == EXIT_ERROR and ledger.read_bytes() == before


def test_restore_after_integrity_hold_keeps_decisions_and_needs_resume(tmp_path):
    state, bucket, _, ledger = _rolled_back(tmp_path)
    assert _tick(state) == EXIT_ERROR
    rep = restore(state, bucket, apply=True)
    assert rep["action"] == "restore" and rep["hold"] == [], rep
    assert not (state / INTEGRITY_HOLD).exists() and not (state / "RESTORE_HOLD").exists()
    assert (state / "HALT").exists()
    assert integrity.actions(ledger)[("P0", "2026-12-02")] == "HOLD"
    resume_halt(state, ledger, "reviewed the rollback incident")
    assert _tick(state) == EXIT_OK
    acts = integrity.actions(ledger)
    assert acts[("P0", "2026-12-02")] == "HOLD" and acts[("P0", "2026-12-04")] != "MISSED"
    cfg = dict(integrity.CFG, start_session=integrity.START.isoformat(), version="test-v1")
    assert audit(Ledger(ledger, "rehearsal"), cfg, integrity.CAL) == []


def test_restore_refuses_a_snapshot_older_than_the_trusted_anchor(tmp_path):
    state, bucket = tmp_path / "state", tmp_path / "snapshots"
    integrity.run_through(state, date(2026, 12, 1))
    make_snapshot(state, bucket)  # only the first two sessions are in the bucket
    old = {p.name: p.read_bytes() for p in (state / "ledger").iterdir()}
    integrity.run_through(state, date(2026, 12, 3), first=date(2026, 12, 2))
    for name, data in old.items():
        (state / "ledger" / name).write_bytes(data)
    assert _tick(state) == EXIT_ERROR
    rep = restore(state, bucket, apply=True)
    # It may be installed only as a fall-back: RESTORE_HOLD and HALT stay on.
    assert (state / "RESTORE_HOLD").exists() and (state / "HALT").exists(), rep
    assert _tick(state) == EXIT_ERROR


# -- 2. real-data acceptance ------------------------------------------------------------------
def _validate(tmp_path, rows):
    return market.validate(
        market.FakeClient(rows),
        market.CFG,
        tmp_path / "v",
        n_sessions=25,
        now=lambda: market.NOW,
        cal=market.CAL,
    )


def test_full_window_still_passes(tmp_path):
    rep = _validate(tmp_path, market.ROWS)
    assert rep["passed"], rep["acceptance_failures"]


def test_too_few_complete_sessions_fails_with_the_reason(tmp_path):
    sessions = sorted({r["session"] for r in market.ROWS})[-8:-2]
    rows = [r for r in market.ROWS if not (r["symbol"] == "EFA" and r["session"] in sessions)]
    rep = _validate(tmp_path, rows)
    assert not rep["passed"]
    text = " ".join(rep["acceptance_failures"])
    assert "EFA" in text and "complete sessions" in text
    assert "Why it failed" in (tmp_path / "v" / "SUMMARY.md").read_text()


def test_stale_latest_bar_fails(tmp_path):
    last = sorted({r["session"] for r in market.ROWS})[-3:]
    rows = [r for r in market.ROWS if not (r["symbol"] == "GLD" and r["session"] in last)]
    rep = _validate(tmp_path, rows)
    assert not rep["passed"]
    assert any("GLD" in f and "behind" in f for f in rep["acceptance_failures"])


# -- 3. corporate-action revisions --------------------------------------------------------------
def test_revision_reapplied_after_withdrawal_and_restart_counts_once(tmp_path):
    ex = "2026-12-15"
    rows = ca.bars(dividends={("SPY", ex): 1.95})
    seq = {"2026-12-16": 2.05, "2026-12-17": 1.95, "2026-12-18": 2.05}

    def edit(s, src):
        if s.isoformat() in seq:
            for row in src._rows:
                if (row["symbol"], row["session"]) == ("SPY", ex):
                    row["div_cash"] = seq[s.isoformat()]

    end = date(2026, 12, 21)
    ref_rows = ca.bars(dividends={("SPY", ex): 2.05})
    ref = ca.run(tmp_path / "reference", ref_rows, last=end)
    got = ca.run(tmp_path / "revised", rows, edit=edit, last=end)
    assert audit(got.ledger, got.cfg, ca.CAL) == []
    assert len(got.ledger.of_kind("ca_correction")) == 3
    assert got.ledger.payload(f"data:{ex}")["bars"]["SPY"]["div_cash"] == 1.95  # original kept
    for p in ("P0", "P1", "P2"):
        assert abs(ca.book(got, p, str(end))["cash"] - ca.book(ref, p, str(end))["cash"]) < 1e-6
    # A restart with the same state adds nothing.
    n = len(got.ledger.records)
    again = ca.run(tmp_path / "revised", rows, last=end)
    assert len(again.ledger.records) == n


# -- 4. backup listing ------------------------------------------------------------------------
def _lib(tmp_path, gcloud_body: str, call: str):
    etc = tmp_path / "etc"
    etc.mkdir(exist_ok=True)
    (etc / "config.env").write_text("BUCKET=offline-stub\n")
    (etc / "shadow.env").write_text("SHADOW_IMAGE=unused\n")
    return subprocess.run(
        [
            "bash",
            "-c",
            f'set -euo pipefail\ngcloud() {{ {gcloud_body}; }}\nsource "$1"\n{call}\n',
            "t",
            str(LIB),
        ],
        env=dict(os.environ, PTS_ETC=str(etc), PTS_BACKUP_URL="gs://offline-stub/t"),
        capture_output=True,
        text=True,
    )


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize(
    "body",
    [
        'echo "ERROR: (gcloud.storage.ls) HTTPError 403: no storage.objects.list" >&2; return 1',
        'echo "ERROR: (gcloud.storage.ls) Could not reach storage.googleapis.com" >&2; return 1',
        "return 2",
    ],
)
def test_any_failed_listing_exits_non_zero(tmp_path, body):
    out = _lib(tmp_path, body, "remote_ls snapshots")
    assert out.returncode != 0 and out.stdout == ""


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_empty_prefix_and_normal_listing(tmp_path):
    empty = _lib(
        tmp_path,
        'echo "ERROR: (gcloud.storage.ls) One or more URLs matched no objects." >&2; return 1',
        "remote_ls snapshots",
    )
    assert empty.returncode == 0 and empty.stdout == ""
    full = _lib(
        tmp_path,
        'printf "gs://offline-stub/t/snapshots/a/\\ngs://offline-stub/t/snapshots/b/\\n"',
        "remote_ls snapshots",
    )
    assert full.returncode == 0 and full.stdout.split() == ["a", "b"]


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_backup_aborts_on_failed_listing_and_on_an_emptied_bucket(tmp_path):
    import yaml

    cfg = dict(integrity.CFG, start_session=integrity.START.isoformat(), version="test-v1")
    cfg_path = tmp_path / "cfg.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg))
    env = integrity._env(tmp_path, cfg_path)
    state = tmp_path / "var" / "state"
    bucket = tmp_path / "bucket"
    integrity.run_through(state, date(2026, 12, 1))
    assert integrity._sh("ops_shadow_backup.sh", env).returncode == 0
    beats = sorted((bucket / "heartbeats").rglob("*.json"))
    assert len(beats) == 1
    first_beat = beats[0].read_bytes()

    # The next run's heartbeat is a new object; the earlier one is never replaced.
    integrity.run_through(state, date(2026, 12, 2), first=date(2026, 12, 2))
    assert integrity._sh("ops_shadow_backup.sh", env).returncode == 0
    beats = sorted((bucket / "heartbeats").rglob("*.json"))
    assert len(beats) == 2 and beats[0].read_bytes() == first_beat

    # The bucket answers "empty" after this VM uploaded to it: refused, nothing uploaded.
    shutil.move(str(bucket / "snapshots"), str(tmp_path / "moved"))
    integrity.run_through(state, date(2026, 12, 3), first=date(2026, 12, 3))
    out = integrity._sh("ops_shadow_backup.sh", env)
    assert out.returncode != 0 and "PTS_ALERT" in out.stderr
    assert not (bucket / "snapshots").exists()

    # A listing that fails (here: unreadable directory stand-in) is not an empty bucket either.
    shutil.move(str(tmp_path / "moved"), str(bucket / "snapshots"))
    env_fail = dict(env, PTS_BACKUP_URL="gs://offline-stub/t")
    stub = tmp_path / "bin"
    stub.mkdir()
    (stub / "gcloud").write_text('#!/bin/bash\necho "HTTPError 403: permission denied" >&2\nexit 1\n')
    (stub / "gcloud").chmod(0o755)
    env_fail["PATH"] = f"{stub}:{env['PATH']}"
    n = len(list((bucket / "snapshots").iterdir()))
    out = integrity._sh("ops_shadow_backup.sh", env_fail)
    assert out.returncode != 0 and "could not list" in out.stderr
    assert len(list((bucket / "snapshots").iterdir())) == n


def test_vm_account_has_no_delete_permission():
    ident = (ROOT / "scripts" / "cloud" / "setup_ops_identity.sh").read_text()
    vm = (ROOT / "scripts" / "cloud" / "create_ops_vm.sh").read_text()
    assert "roles/storage.objectCreator" in ident and "roles/storage.objectViewer" in ident
    for role in ("objectAdmin", "objectUser", "storage.admin", "roles/editor"):
        assert role not in ident
    assert "--service-account=" in vm and "pts-ops-vm@" in vm
    # Nothing the VM runs overwrites a bucket object.
    for name in ("ops_shadow_backup.sh", "ops_shadow_lib.sh", "ops_daily.sh"):
        for line in (ROOT / "scripts" / "cloud" / name).read_text().splitlines():
            words = line.split()
            if "gcloud storage cp" in line and ("REMOTE" in words[-1] or "gs://" in words[-1]):
                assert "--no-clobber" in line, (name, line)


def test_backup_uploads_each_log_day_once_and_complete(tmp_path):
    """A day's log grows on every run; only finished days go up, so the bucket copy is whole."""
    import yaml

    cfg = dict(integrity.CFG, start_session=integrity.START.isoformat(), version="test-v1")
    cfg_path = tmp_path / "cfg.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg))
    env = integrity._env(tmp_path, cfg_path)
    state = tmp_path / "var" / "state"
    bucket = tmp_path / "bucket"
    integrity.run_through(state, date(2026, 12, 1))
    logs = state / "logs"
    day = "2026-12-01"
    (logs / f"{day}.jsonl").write_text('{"event": "first"}\n')

    # Backup during that day: the growing file is not uploaded yet.
    assert integrity._sh("ops_shadow_backup.sh", dict(env, PTS_BACKUP_UTC_DAY=day)).returncode == 0
    assert not (bucket / "logs" / f"{day}.jsonl").exists()

    # More runs append to it; the next day's backup uploads every line.
    with open(logs / f"{day}.jsonl", "a") as fh:
        fh.write('{"event": "second"}\n')
    assert integrity._sh("ops_shadow_backup.sh", dict(env, PTS_BACKUP_UTC_DAY="2026-12-02")).returncode == 0
    assert (bucket / "logs" / f"{day}.jsonl").read_text() == (logs / f"{day}.jsonl").read_text()
    assert "second" in (bucket / "logs" / f"{day}.jsonl").read_text()


RUNBOOK = ROOT / "docs" / "phase5" / "DEPLOY_RUNBOOK_MAC.md"


@pytest.mark.skipif(not RUNBOOK.exists(), reason="docs/ is not copied into the image")
def test_runbook_commands_carry_no_trailing_comments():
    """zsh on a Mac does not treat # as a comment interactively, so none may follow a command."""
    import re

    text = RUNBOOK.read_text()
    blocks = re.findall(r"```(?:bash|sh|zsh)?\n(.*?)```", text, flags=re.S)
    bad = [
        line
        for block in blocks
        for line in block.splitlines()
        if re.search(r"\s#", line) and not line.lstrip().startswith("#")
    ]
    assert not bad, bad
