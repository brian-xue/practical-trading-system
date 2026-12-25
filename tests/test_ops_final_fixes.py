"""Phase 5 v1.3: the three findings closed before GCP deployment.

1. A newest snapshot that is listed but cannot be downloaded never lets an older one be installed
   and resume decisions.
2. The operator HALT is restored even when the local and backup ledgers are identical.
3. The publication probe tells a confirmed missing bar from a failed request.

Each test states what happened before the fix.
"""

from __future__ import annotations

import json
import shutil
from datetime import date, timedelta
from pathlib import Path

import pytest
import test_ops_integrity as integrity

from pts.ops.backup import LISTED_FILE, restore
from pts.ops.calendar import MarketCalendar
from pts.ops.data import DataSourceError, ReplaySource
from pts.ops.ledger import Ledger
from pts.ops.probe import PROBE_FILE, probe_publication, summarize
from pts.ops.rehearsal import synthetic_bars
from pts.ops.runner import EXIT_ERROR, EXIT_OK, resume_halt

CAL = MarketCalendar()
LED = "test-v1.jsonl"


def _two_snapshots(tmp_path):
    state, bucket = tmp_path / "state", tmp_path / "bucket"
    integrity.run_through(state, date(2026, 12, 1))
    m1 = integrity._snap(state, bucket)
    integrity.run_through(state, date(2026, 12, 3), first=date(2026, 12, 2))
    m2 = integrity._snap(state, bucket)
    return state, bucket, m1, m2


# -- 1. snapshot download failure ---------------------------------------------------------
def test_listed_but_undownloaded_newest_snapshot_holds_the_older_restore(tmp_path):
    _, bucket, m1, m2 = _two_snapshots(tmp_path)
    stage = tmp_path / "stage"
    stage.mkdir()
    shutil.copytree(bucket / m1["id"], stage / m1["id"])  # only the older one arrived
    (stage / LISTED_FILE).write_text(f"{m2['id']}\n{m1['id']}\n")
    new_vm = tmp_path / "new"
    # Before the fix: the older snapshot was installed with no hold and no HALT, and the next
    # run recorded decisions for sessions the missing snapshot already held.
    rep = restore(new_vm, stage, apply=True, main_ledger=LED)
    assert rep["action"] == "restore" and rep["chosen"] == m1["id"]
    assert rep["download_failed"] == [m2["id"]]
    assert any("could not be downloaded" in h for h in rep["hold"])
    assert (new_vm / "HALT").exists() and (new_vm / "RESTORE_HOLD").exists()
    r, clock, src = integrity.make(new_vm)
    assert integrity.at(r, clock, src, date(2026, 12, 4)) == EXIT_ERROR
    assert Ledger(new_vm / "ledger" / LED, "rehearsal").get("decision:P0:2026-12-02") is None
    # Decisions resume only after both separate steps.
    with pytest.raises(ValueError):
        resume_halt(new_vm, new_vm / "ledger" / LED, "reviewed")


def test_failed_download_of_an_older_snapshot_does_not_hold_the_newest(tmp_path):
    _, bucket, m1, m2 = _two_snapshots(tmp_path)
    stage = tmp_path / "stage"
    stage.mkdir()
    shutil.copytree(bucket / m2["id"], stage / m2["id"])
    (stage / LISTED_FILE).write_text(f"{m2['id']}\n{m1['id']}\n")  # m1 not staged
    new_vm = tmp_path / "new"
    rep = restore(new_vm, stage, apply=True, main_ledger=LED)
    assert rep["action"] == "restore" and rep["chosen"] == m2["id"] and rep["hold"] == []
    assert not (new_vm / "RESTORE_HOLD").exists()


def _gcloud_stub(tmp_path: Path, bucket: Path, fail_id: str) -> Path:
    """A gcloud stand-in over a local directory; copying ``fail_id`` stops halfway and fails."""
    stub = tmp_path / "bin"
    stub.mkdir()
    (stub / "gcloud").write_text(
        f"""#!/bin/bash
set -u
ROOT="{bucket}"
[[ "$1 $2" == "storage ls" ]] && {{
  p="${{3#gs://offline-stub/t/}}"; d="$ROOT/$p"
  [[ -d "$d" ]] || {{ echo "ERROR: One or more URLs matched no objects." >&2; exit 1; }}
  for x in "$d"*; do echo "gs://offline-stub/t/$p$(basename "$x")/"; done; exit 0; }}
if [[ "$1 $2" == "storage cp" ]]; then
  src="${{@: -2:1}}"; dst="${{@: -1}}"; p="${{src#gs://offline-stub/t/}}"
  if [[ "$p" == "snapshots/{fail_id}" ]]; then
    mkdir -p "$dst/{fail_id}"; cp "$ROOT/$p/manifest.json" "$dst/{fail_id}/"
    echo "ERROR: connection reset" >&2; exit 1
  fi
  cp -r "$ROOT/$p" "$dst"; exit 0
fi
echo "unexpected gcloud call: $*" >&2; exit 2
"""
    )
    (stub / "gcloud").chmod(0o755)
    return stub


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_restore_script_aborts_on_a_failed_download_and_holds_only_when_overridden(tmp_path):
    import yaml

    cfg = dict(integrity.CFG, start_session=integrity.START.isoformat(), version="test-v1")
    cfg_path = tmp_path / "cfg.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg))
    env = integrity._env(tmp_path, cfg_path)
    state = tmp_path / "var" / "state"
    store = tmp_path / "bucket"
    integrity.run_through(state, date(2026, 12, 1))
    assert integrity._sh("ops_shadow_backup.sh", env).returncode == 0
    integrity.run_through(state, date(2026, 12, 3), first=date(2026, 12, 2))
    assert integrity._sh("ops_shadow_backup.sh", env).returncode == 0
    newest = sorted((store / "snapshots").iterdir())[-1].name
    shutil.rmtree(state)  # a new VM

    stub = _gcloud_stub(tmp_path, store, newest)
    genv = dict(env, PTS_BACKUP_URL="gs://offline-stub/t", PATH=f"{stub}:{env['PATH']}")
    # Default: nothing changes at all, the operator keeps the timer stopped and retries.
    out = integrity._sh("ops_shadow_restore.sh", genv, "--apply")
    assert out.returncode != 0 and "Restore aborted" in out.stderr, out.stdout + out.stderr
    assert not state.exists()
    # Only with the explicit override (the newest copy is known to be lost) is the older one
    # installed, under RESTORE_HOLD and HALT, and the script still exits non-zero.
    out = integrity._sh("ops_shadow_restore.sh", dict(genv, PTS_RESTORE_ALLOW_MISSING="1"), "--apply")
    assert out.returncode != 0, out.stdout + out.stderr
    assert "could not download snapshot" in out.stderr
    rep = json.loads(out.stdout[out.stdout.index("{") : out.stdout.rindex("}") + 1])
    assert rep["download_failed"] == [newest] and rep["chosen"] != newest
    assert (state / "HALT").exists() and (state / "RESTORE_HOLD").exists()
    staged = sorted((tmp_path / "var" / "restore-staging").iterdir())[-1]
    assert not (staged / newest).exists()  # the half-downloaded copy was removed
    r, clock, src = integrity.make(state)
    assert integrity.at(r, clock, src, date(2026, 12, 4)) == EXIT_ERROR


# -- 2. HALT with identical ledgers -------------------------------------------------------
def _halted_and_lost(tmp_path):
    state, bucket = tmp_path / "state", tmp_path / "bucket"
    integrity.run_through(state, date(2026, 12, 1))
    (state / "HALT").write_text("operator halt: checking the data feed\n")
    m = integrity._snap(state, bucket)  # halt is on in the snapshot, not yet in the ledger
    assert m["halt"] is True
    (state / "HALT").unlink()
    return state, bucket


def test_halt_is_restored_when_the_ledgers_are_identical(tmp_path):
    state, bucket = _halted_and_lost(tmp_path)
    ledger_before = (state / "ledger" / LED).read_bytes()
    # Before the fix: "already_current" returned before the HALT was looked at.
    dry = restore(state, bucket, apply=False, main_ledger=LED)
    assert dry["action"] == "would_restore" and dry["halt_only"] and not (state / "HALT").exists()
    rep = restore(state, bucket, apply=True, main_ledger=LED)
    assert rep["action"] == "restore" and rep["halt_only"]
    assert (state / "HALT").read_text() == "operator halt: checking the data feed\n"
    assert (state / "ledger" / LED).read_bytes() == ledger_before
    again = restore(state, bucket, apply=True, main_ledger=LED)
    assert again["action"] == "already_current"  # idempotent
    r, clock, src = integrity.make(state)
    assert integrity.at(r, clock, src, date(2026, 12, 2)) == EXIT_OK
    assert integrity.actions(r.ledger_path)[("P1", "2026-12-02")] == "HALTED"


def test_identical_ledgers_without_halt_stay_already_current(tmp_path):
    state, bucket = tmp_path / "state", tmp_path / "bucket"
    integrity.run_through(state, date(2026, 12, 1))
    integrity._snap(state, bucket)
    rep = restore(state, bucket, apply=True, main_ledger=LED)
    assert rep["action"] == "already_current" and not (state / "HALT").exists()


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_restore_script_puts_back_a_lost_halt(tmp_path):
    import yaml

    cfg = dict(integrity.CFG, start_session=integrity.START.isoformat(), version="test-v1")
    cfg_path = tmp_path / "cfg.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg))
    env = integrity._env(tmp_path, cfg_path)
    state = tmp_path / "var" / "state"
    integrity.run_through(state, date(2026, 12, 1))
    (state / "HALT").write_text("operator halt\n")
    assert integrity._sh("ops_shadow_backup.sh", env).returncode == 0
    (state / "HALT").unlink()
    dry = integrity._sh("ops_shadow_restore.sh", env)
    assert dry.returncode == 0 and '"halt_only": true' in dry.stdout and not (state / "HALT").exists()
    out = integrity._sh("ops_shadow_restore.sh", env, "--apply")
    assert out.returncode == 0 and '"halt_only": true' in out.stdout and (state / "HALT").exists()
    out = integrity._sh("ops_shadow_restore.sh", env, "--apply")
    assert out.returncode == 0 and '"already_current"' in out.stdout


# -- 3. publication probe: unknown is not absent ------------------------------------------
S1 = date(2026, 12, 21)
SYMS = ["SPY", "EFA", "IEF", "GLD"]
ROWS = synthetic_bars(CAL, S1 - timedelta(days=5), S1 + timedelta(days=2))


class Flaky(ReplaySource):
    """Fails for the symbols in ``down``; serves bars only for symbols in ``published``."""

    def __init__(self, down=(), published=()):
        super().__init__(ROWS)
        self.down, self.published = set(down), set(published)

    def fetch(self, symbols, start, end):
        if set(symbols) & self.down:
            raise DataSourceError(f"tiingo {symbols[0]}: HTTPError: 401 Unauthorized")
        return [r for r in super().fetch(symbols, start, end) if r["symbol"] in self.published]


def _at(minutes):
    return CAL.info(S1).close_utc + timedelta(minutes=minutes)


def test_one_failed_symbol_leaves_the_others_measured(tmp_path):
    # Before the fix: one failure made every symbol "absent".
    rec = probe_publication(Flaky(down={"GLD"}, published={"SPY"}), CAL, SYMS, _at(30), tmp_path)
    assert rec["present"] == ["SPY"] and rec["absent"] == ["EFA", "IEF"] and rec["unknown"] == ["GLD"]
    assert "401" in rec["errors"]["GLD"] and "401" in rec["error"] and rec["schema"] == 2


def test_failures_never_set_the_lower_bound(tmp_path):
    probe_publication(Flaky(published=set()), CAL, ["SPY"], _at(30), tmp_path)  # confirmed absent
    probe_publication(Flaky(down={"SPY"}), CAL, ["SPY"], _at(60), tmp_path)  # failed
    probe_publication(Flaky(down={"SPY"}), CAL, ["SPY"], _at(90), tmp_path)  # failed
    probe_publication(Flaky(published={"SPY"}), CAL, ["SPY"], _at(120), tmp_path)
    (row,) = summarize(tmp_path)
    assert row["last_absent_minutes"] == 30.0 and row["first_seen_minutes"] == 120.0
    assert row["failed_checks"] == 2 and row["failed_before_seen"] == 2


def test_failed_symbol_is_asked_again_next_time(tmp_path):
    probe_publication(Flaky(down={"GLD"}, published=set(SYMS)), CAL, SYMS, _at(30), tmp_path)
    rec = probe_publication(Flaky(published=set(SYMS)), CAL, SYMS, _at(60), tmp_path)
    assert rec["present"] == ["GLD"] and rec["unknown"] == [] and rec["absent"] == []
    assert probe_publication(Flaky(published=set(SYMS)), CAL, SYMS, _at(90), tmp_path) is None


def test_schema_1_records_with_an_error_are_read_as_unknown(tmp_path):
    p = tmp_path / PROBE_FILE
    p.parent.mkdir(parents=True)
    old = [
        {
            "kind": "publication_probe",
            "session": "2026-12-21",
            "checked_utc": "2026-12-21T16:30:00-05:00",
            "minutes_after_close": 30.0,
            "source": "tiingo",
            "present": [],
            "absent": ["SPY"],
            "error": "tiingo SPY: HTTPError: 503",
        },
        {
            "kind": "publication_probe",
            "session": "2026-12-21",
            "checked_utc": "2026-12-21T17:00:00-05:00",
            "minutes_after_close": 60.0,
            "source": "tiingo",
            "present": [],
            "absent": ["SPY"],
        },
        {
            "kind": "publication_probe",
            "session": "2026-12-21",
            "checked_utc": "2026-12-21T17:30:00-05:00",
            "minutes_after_close": 90.0,
            "source": "tiingo",
            "present": ["SPY"],
            "absent": [],
        },
    ]
    p.write_text("".join(json.dumps(x) + "\n" for x in old))
    (row,) = summarize(tmp_path)
    assert row["last_absent_minutes"] == 60.0 and row["first_seen_minutes"] == 90.0
    assert row["failed_checks"] == 1
    assert p.read_text() == "".join(json.dumps(x) + "\n" for x in old)  # history left as written
