"""Offline acceptance checks for practical-trading-system at 2aff9f8.

Copy into tests/ and run from the repository root with
    uv run python -m pytest -q tests/test_phase5_restore_probe.py

One control passes and three regressions fail on the reviewed revision. These
tests use temporary directories, synthetic data and a local gcloud substitute.
They never call GCP, Tiingo or a broker. Keep the existing seven review cases.
"""

from __future__ import annotations

import shutil
from datetime import date, timedelta

import pytest
import test_ops_integrity as ops
import yaml

from pts.ops.backup import make_snapshot, restore
from pts.ops.data import DataSourceError, ReplaySource
from pts.ops.probe import probe_publication, summarize

# The newest snapshot is listed but a download can fail before the destination
# directory is created. The older snapshot is always downloadable.
_GCLOUD = """#!/usr/bin/env bash
set -eu
if [[ "$1 $2" == "storage ls" ]]; then
    for name in "$SNAPSHOTS"/*; do echo "$3${name##*/}/"; done
elif [[ "$1 $2" == "storage cp" ]]; then
    src="${@: -2:1}"
    dst="${@: -1}"
    sid="${src##*/}"
    if [[ "$sid" == "$FAILED_ID" ]]; then
        echo "simulated download failure for $sid" >&2
        touch "$FAILURE_SEEN"
        exit 1
    fi
    cp -r "$SNAPSHOTS/$sid" "$dst"
else
    echo "unexpected gcloud command" >&2
    exit 2
fi
"""


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize("fail_newest", [False, True], ids=["control", "download-failed"])
def test_new_vm_cannot_silently_resume_an_older_snapshot(tmp_path, fail_newest):
    cfg = dict(ops.CFG, start_session=ops.START.isoformat(), version="test-v1")
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(cfg))
    env = ops._env(tmp_path, path)
    snapshots = tmp_path / "bucket" / "snapshots"
    original = tmp_path / "original"
    runner = ops.run_through(original, date(2026, 12, 1))
    old = make_snapshot(original, snapshots)
    ops.run_through(original, date(2026, 12, 3), first=date(2026, 12, 2))
    latest = make_snapshot(original, snapshots)
    assert latest["id"] > old["id"]
    key = ("P0", "2026-12-02")
    assert ops.actions(runner.ledger_path)[key] == "HOLD"

    stub = tmp_path / "bin" / "gcloud"
    stub.parent.mkdir()
    stub.write_text(_GCLOUD)
    stub.chmod(0o755)
    failure_seen = tmp_path / "failure-seen"
    env.update(
        PATH=f"{stub.parent}:{env['PATH']}",
        PTS_BACKUP_URL="gs://offline-test/shadow",
        PTS_RESTORE_CANDIDATES="5",
        SNAPSHOTS=str(snapshots),
        FAILED_ID=latest["id"] if fail_newest else "",
        FAILURE_SEEN=str(failure_seen),
    )
    out = ops._sh("ops_shadow_restore.sh", env, "--apply")
    fresh = tmp_path / "var" / "state"
    ledger = fresh / "ledger" / runner.ledger_path.name
    if not fail_newest:
        assert out.returncode == 0, out.stdout + out.stderr
        assert ledger.read_bytes() == runner.ledger_path.read_bytes()
        assert not (fresh / "RESTORE_HOLD").exists()
        return

    assert failure_seen.exists(), out.stdout + out.stderr
    # Either abort without installing anything or require explicit review AND resume.
    if not ledger.exists():
        assert out.returncode != 0, out.stdout + out.stderr
        return
    if (fresh / "RESTORE_HOLD").exists() and (fresh / "HALT").exists():
        return
    # Show the operational consequence of an unguarded fallback on this revision.
    r, clock, src = ops.make(fresh)
    status = ops.at(r, clock, src, date(2026, 12, 4))
    action = ops.actions(ledger).get(key)
    pytest.fail(
        f"Unguarded restore after download failure. Restore exit={out.returncode}, "
        f"next timer exit={status}, original P0 Dec 2 HOLD now {action}.\n{out.stdout}"
    )


def test_same_ledger_still_restores_operator_halt(tmp_path):
    state, snapshots = tmp_path / "state", tmp_path / "snapshots"
    runner = ops.run_through(state, date(2026, 12, 1))
    original = runner.ledger_path.read_bytes()
    # The operator halted after the last timer run. No halt_state event exists yet.
    halt = state / "HALT"
    halt.write_text("operator stop before the next tick\n")
    assert make_snapshot(state, snapshots)["halt"]
    halt.unlink()  # local machine lost the flag but still has the same ledger
    report = restore(state, snapshots, apply=True, main_ledger=runner.ledger_path.name)
    assert report["halt"] and halt.is_file(), report
    assert runner.ledger_path.read_bytes() == original


def test_probe_errors_are_unknown_not_confirmed_absences(tmp_path):
    class Unreachable:
        name = "simulated-outage"

        def fetch(self, symbols, start, end):
            raise DataSourceError("HTTP 503")

    day = date(2026, 12, 1)
    close = ops.CAL.info(day).close_utc
    syms = ["SPY", "EFA", "IEF", "GLD"]
    available = ReplaySource(ops.ROWS)
    available.available_through = day
    assert {r["symbol"] for r in available.fetch(syms, day, day)} == set(syms)
    for minute in (5, 35):
        probe_publication(Unreachable(), ops.CAL, syms, close + timedelta(minutes=minute), tmp_path)
    probe_publication(available, ops.CAL, syms, close + timedelta(minutes=65), tmp_path)
    results = summarize(tmp_path)
    assert {row["symbol"] for row in results} == set(syms)
    assert all(row["first_seen_minutes"] == 65 for row in results)
    # No successful query reported a missing bar. Also ignore legacy rows with "error".
    assert all(row.get("last_absent_minutes") is None for row in results), results
