"""Offline acceptance tests for feat/phase5-shadow-ops at 19e5f6f.

Place this file in the repository's tests/ directory and run
    uv run python -m pytest -q tests/test_phase5_review.py

These tests express expected behavior. Failures on the reviewed revision
reproduce the issues. All inputs are synthetic and writes use pytest's
temporary directories. No broker, external data provider or cloud is used.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import date, timedelta

import pytest
import test_ops_corporate_actions as ca
import test_ops_integrity as integrity
import test_ops_real_data as market

from pts.ops.backup import make_snapshot, restore
from pts.ops.runner import EXIT_ERROR, audit


def _rolled_back(tmp_path):
    """Restore the first two days locally while the heartbeat still remembers four."""
    state, bucket = tmp_path / "state", tmp_path / "snapshots"
    integrity.run_through(state, date(2026, 12, 1))
    old = {p.name: p.read_bytes() for p in (state / "ledger").iterdir()}
    runner = integrity.run_through(state, date(2026, 12, 3), first=date(2026, 12, 2))
    assert integrity.actions(runner.ledger_path)["P0", "2026-12-02"] == "HOLD"
    manifest = make_snapshot(state, bucket)
    for name, data in old.items():
        (state / "ledger" / name).write_bytes(data)
    return state, bucket, manifest, runner.ledger_path


def _timer_tick(state, offset):
    # A fresh Runner instance each time, using the same persistent state.
    runner, clock, src = integrity.make(state)
    day = date(2026, 12, 4)
    clock.set(integrity.CAL.info(day).close_utc + integrity.READY + timedelta(minutes=offset))
    src.available_through = day
    return runner.run()


def test_joint_rollback_stays_blocked_across_timer_ticks(tmp_path):
    state, _, _, ledger_path = _rolled_back(tmp_path)
    before = ledger_path.read_bytes()
    codes = [_timer_tick(state, n) for n in (0, 30, 60)]
    action = integrity.actions(ledger_path).get(("P0", "2026-12-02"))
    assert action is None, f"original HOLD was re-decided as {action}, run exit codes {codes}"
    assert codes == [EXIT_ERROR] * 3
    assert ledger_path.read_bytes() == before, "write alerts outside the untrusted ledger"


def test_clean_backup_restores_after_joint_rollback_detection(tmp_path):
    state, bucket, manifest, path = _rolled_back(tmp_path)
    assert _timer_tick(state, 0) == EXIT_ERROR
    result = restore(state, bucket, apply=True, main_ledger=path.name)
    assert result.get("chosen") == manifest["id"], result
    assert integrity.actions(path)["P0", "2026-12-02"] == "HOLD"
    assert (state / "HALT").exists(), "a restore must not clear the incident halt"


def test_accept_older_snapshot_still_requires_separate_resume(tmp_path):
    # Neither original snapshot carries an operator halt.
    state, bucket = tmp_path / "original", tmp_path / "snapshots"
    runner = integrity.run_through(state, date(2026, 12, 1))
    older = make_snapshot(state, bucket)
    integrity.run_through(state, date(2026, 12, 3), first=date(2026, 12, 2))
    newer = make_snapshot(state, bucket)
    (bucket / newer["id"] / "manifest.json").write_text("{")
    fresh = tmp_path / "fresh"
    report = restore(fresh, bucket, apply=True, main_ledger=runner.ledger_path.name)
    assert report.get("chosen") == older["id"] and (fresh / "RESTORE_HOLD").exists()
    subprocess.run(
        [
            sys.executable,
            str(integrity.ROOT / "scripts" / "ops_run.py"),
            "accept-restore",
            "--state",
            str(fresh),
            "--reason",
            "Offline test of fallback acknowledgement",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert (fresh / "HALT").exists(), "accept-restore must not implicitly resume decisions"


@pytest.mark.parametrize("absent", ["GLD", "ALL"])
def test_preflight_cannot_pass_an_entirely_skipped_window(tmp_path, absent):
    # Valid HTTP response with no rows for one symbol or for all four.
    rows = [r for r in market.ROWS if absent != "ALL" and r["symbol"] != absent]
    report = market.validate(
        market.FakeClient(rows),
        market.CFG,
        tmp_path / "validation",
        n_sessions=25,
        now=lambda: market.NOW,
        cal=market.CAL,
    )
    assert not report["passed"], report["replay"]["decisions"]


def test_withdrawn_dividend_revision_reverses_the_cash_adjustment(tmp_path):
    ex = "2026-12-15"
    rows = ca.bars(dividends={("SPY", ex): 1.95})

    def edit(s, src):
        overrides = {"2026-12-16": 2.05, "2026-12-17": 1.95}
        if s.isoformat() in overrides:
            for row in src._rows:
                if (row["symbol"], row["session"]) == ("SPY", ex):
                    row["div_cash"] = overrides[s.isoformat()]

    end = date(2026, 12, 18)
    ref = ca.run(tmp_path / "reference", rows, last=end)
    got = ca.run(tmp_path / "revised", rows, edit=edit, last=end)
    assert audit(got.ledger, got.cfg, ca.CAL) == []
    assert got.ledger.payload(f"data:{ex}")["bars"]["SPY"]["div_cash"] == 1.95
    # No scheduled orders occur between the corrections, so the final books should match.
    deltas = {
        p: round(ca.book(got, p, str(end))["cash"] - ca.book(ref, p, str(end))["cash"], 6)
        for p in ("P0", "P1", "P2")
    }
    assert all(abs(v) < 1e-6 for v in deltas.values()), deltas
    assert len(got.ledger.of_kind("ca_correction")) == 2


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_failed_remote_listing_is_not_an_empty_bucket(tmp_path):
    # Exercise the shell helper with a local gcloud stub that denies listing.
    etc = tmp_path / "etc"
    etc.mkdir()
    (etc / "config.env").write_text("BUCKET=offline-stub\n")
    (etc / "shadow.env").write_text("SHADOW_IMAGE=unused\n")

    script = integrity.ROOT / "scripts" / "cloud" / "ops_shadow_lib.sh"
    out = subprocess.run(
        [
            "bash",
            "-c",
            "set -euo pipefail\n"
            'gcloud() { echo "403 permission denied" >&2; return 1; }\n'
            'source "$1"\n'
            "remote_ls snapshots\n",
            "review",
            str(script),
        ],
        env=dict(os.environ, PTS_ETC=str(etc), PTS_BACKUP_URL="gs://offline-stub/review"),
        capture_output=True,
        text=True,
    )
    assert out.returncode != 0, "failed listing must stop the upload before it skips check-extends"
