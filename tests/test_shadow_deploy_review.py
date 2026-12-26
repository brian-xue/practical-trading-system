"""Review of e4753d4: read-only ops-summary, alert setup that checks everything before it
creates anything, and a billing check that never plans a link from an unknown state."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import UTC, date, datetime

import test_ops_deploy as deploy
import test_ops_integrity as integrity

from pts.ops.backup import make_snapshot
from pts.ops.ledger import Ledger
from pts.ops.summary import operational_summary, render

CFG = dict(integrity.CFG, start_session=integrity.START.isoformat(), version="test-v1")
NOW = datetime(2026, 12, 31, 12, tzinfo=UTC)


def _hashes(root):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _ledger(state):
    return state / "ledger" / "test-v1.jsonl"


# -- 1. ops-summary is read-only and checks what a run checks -------------------------------
def test_summary_leaves_a_torn_record_for_the_run_to_recover(tmp_path):
    state = tmp_path / "s"
    r, clock, src = integrity.make(state)
    for s in integrity.CAL.sessions_between(integrity.START, date(2026, 12, 4)):
        integrity.at(r, clock, src, s)
    with open(_ledger(state), "ab") as fh:
        fh.write(b'{"seq": 999, "kind": "decis')  # a crash mid-write
    before = _hashes(state)
    s = operational_summary(state, CFG, days=60, now=NOW)
    # Before the fix: the summary moved the line to a .torn file and rewrote the ledger, so the
    # run that came next found nothing to recover and recorded no recovery event.
    assert _hashes(state) == before
    led = s["ledger"]
    assert led["problems"] == [] and len(led["pending_recovery"]) == 1
    assert "incomplete last record" in led["pending_recovery"][0]
    assert "Pending recovery" in render(s)
    # The run still sees the torn record, moves it aside and records the recovery itself.
    r2, clock2, src2 = integrity.make(state)
    integrity.at(r2, clock2, src2, date(2026, 12, 7))
    assert list(_ledger(state).parent.glob("test-v1.jsonl.torn.*"))
    events = Ledger(_ledger(state), "rehearsal").of_kind("recovery")
    assert events and "torn last line" in events[-1]["payload"]["note"]


def test_summary_reports_a_missing_newline_without_adding_it(tmp_path):
    state = tmp_path / "s"
    integrity.run_through(state, date(2026, 12, 2))
    path = _ledger(state)
    path.write_bytes(path.read_bytes().rstrip(b"\n"))
    anchors = path.with_name(path.name + ".anchors")
    anchors.write_bytes(anchors.read_bytes().rstrip(b"\n"))
    before = _hashes(state)
    s = operational_summary(state, CFG, days=60, now=NOW)
    assert _hashes(state) == before
    notes = " ".join(s["ledger"]["pending_recovery"])
    assert "no newline" in notes and "anchor file" in notes and s["ledger"]["problems"] == []


def test_summary_rejects_a_rollback_that_the_heartbeat_contradicts(tmp_path):
    state = tmp_path / "s"
    integrity.run_through(state, date(2026, 12, 4))
    path = _ledger(state)
    anchors = path.with_name(path.name + ".anchors")
    lines = path.read_text().splitlines()
    assert len(lines) > 20
    # Ledger and anchor file rolled back together; the heartbeat still names the newer head.
    path.write_text("\n".join(lines[:20]) + "\n")
    anchors.write_text("\n".join(anchors.read_text().splitlines()[:20]) + "\n")
    before = _hashes(state)
    s = operational_summary(state, CFG, days=60, now=NOW)
    assert _hashes(state) == before
    probs = s["ledger"]["problems"]
    assert probs and "last heartbeat saw record" in probs[0], probs
    assert "PROBLEMS" in render(s)
    # The command exits non-zero, like the run that refuses the same ledger.
    assert _cli_summary(state).returncode == 1


def test_summary_reports_integrity_and_restore_holds_and_a_missing_ledger(tmp_path):
    state = tmp_path / "s"
    integrity.run_through(state, date(2026, 12, 2))
    (state / "INTEGRITY_HOLD").write_text(
        json.dumps(
            {"reason": "rolled back", "detected_utc": "2026-12-03T00:00:00Z", "trusted_anchor": "27:ab"}
        )
    )
    s = operational_summary(state, CFG, days=60, now=NOW)
    assert any("INTEGRITY_HOLD" in p for p in s["ledger"]["problems"])
    (state / "INTEGRITY_HOLD").unlink()
    _ledger(state).unlink()
    before = _hashes(state)
    s = operational_summary(state, CFG, days=60, now=NOW)
    assert _hashes(state) == before
    assert s["ledger"]["problems"] and "Ledger: missing" in render(s)
    assert _cli_summary(state).returncode == 1


def test_summary_of_a_healthy_ledger_still_exits_zero(tmp_path):
    state = tmp_path / "s"
    integrity.run_through(state, date(2026, 12, 2))
    s = operational_summary(state, CFG, days=60, now=NOW)
    assert s["ledger"]["problems"] == [] and s["ledger"]["pending_recovery"] == []
    assert _cli_summary(state).returncode == 0


def test_backup_and_verify_do_not_consume_a_torn_record(tmp_path):
    state = tmp_path / "s"
    integrity.run_through(state, date(2026, 12, 2))
    with open(_ledger(state), "ab") as fh:
        fh.write(b'{"seq": 28, "ki')
    before = _hashes(state)
    try:
        make_snapshot(state, tmp_path / "out")
        raise AssertionError("snapshot of a ledger that needs recovery")
    except Exception as exc:  # the error type is LedgerCorruptError
        assert "needs recovery" in str(exc)
    r = _cli(state, "verify")
    assert _hashes(state) == before, r.stdout + r.stderr


def _cli(state, *args):
    cfg = state.parent / "cfg.yaml"
    import yaml

    cfg.write_text(yaml.safe_dump(CFG))
    return subprocess.run(
        [
            "python",
            str(deploy.ROOT / "scripts" / "ops_run.py"),
            *args,
            "--config",
            str(cfg),
            "--state",
            str(state),
        ],
        capture_output=True,
        text=True,
        cwd=deploy.ROOT,
        env=dict(os.environ),
    )


def _cli_summary(state):
    return _cli(state, "ops-summary", "--days", "3650")


# -- 2. alert setup lists everything before it creates anything ---------------------------------
def _alerts(tmp_path, *args, mode="ok", gcp=None):
    cloud = tmp_path / "scripts" / "cloud"
    if not cloud.exists():
        cloud = deploy._cloud_copy(tmp_path)
    tools = deploy._stubs(tmp_path, deploy.ALERTS_STUB)
    trace = tmp_path / "calls"
    trace.write_text("")
    env = dict(
        os.environ,
        PATH=f"{tools}:{os.environ['PATH']}",
        TRACE=str(trace),
        STUBSTATE=str(gcp or tmp_path / "gcp"),
        MODE=mode,
    )
    r = subprocess.run(
        ["bash", str(cloud / "setup_ops_alerts.sh"), "me@example.com", *args],
        env=env,
        capture_output=True,
        text=True,
    )
    calls = trace.read_text()
    assert "unexpected" not in calls, calls
    return r, [c for c in calls.splitlines() if " create" in c]


def test_alerts_fresh_init_plans_then_creates_all_five(tmp_path):
    r, creates = _alerts(tmp_path)
    assert r.returncode == 0 and creates == [] and r.stdout.count("plan: create") == 5, r.stdout
    r, creates = _alerts(tmp_path, "--apply")
    assert r.returncode == 0 and len(creates) == 5, r.stderr
    r, creates = _alerts(tmp_path, "--apply")
    assert r.returncode == 0 and creates == [] and "nothing to create" in r.stdout


def test_alerts_a_failed_listing_creates_nothing(tmp_path):
    # Before the fix: a failed policy listing came after 2 creates, a failed budget listing after 4.
    for mode, what in (
        ("listmetrics", "log metrics"),
        ("listchannels", "notification channels"),
        ("listpolicies", "alert policies"),
        ("listbudgets", "budgets"),
    ):
        gcp = tmp_path / f"gcp-{mode}"
        for args in ((), ("--apply",)):
            r, creates = _alerts(tmp_path, *args, mode=mode, gcp=gcp)
            assert r.returncode == 1 and creates == [], (mode, creates)
            assert f"could not list {what}" in r.stderr and "Nothing was created" in r.stderr
            assert "plan:" not in r.stdout
        assert not gcp.exists() or not any(gcp.iterdir())


def test_alerts_listing_failure_after_a_partial_setup_changes_nothing(tmp_path):
    r, _ = _alerts(tmp_path, "--apply", mode="createheartbeat")  # metric, channel, 1 policy made
    assert r.returncode == 1
    r, creates = _alerts(tmp_path, "--apply", mode="listbudgets")
    assert r.returncode == 1 and creates == []


def test_alerts_a_failed_create_reports_what_was_made_and_a_rerun_finishes(tmp_path):
    r, creates = _alerts(tmp_path, "--apply", mode="createheartbeat")
    assert r.returncode == 1 and len(creates) == 4  # the fourth is the one that failed
    assert "Created in this run: metric channel policy:0." in r.stderr, r.stderr
    assert "Not created: policy:1 budget." in r.stderr
    r, creates = _alerts(tmp_path, "--apply")
    assert r.returncode == 0 and len(creates) == 2, (r.stdout, creates)
    assert r.stdout.count("already done") == 3
    assert (tmp_path / "gcp" / "policies").read_text().count("\n") == 2
    r, creates = _alerts(tmp_path, "--apply")
    assert creates == [] and r.stdout.count("already done") == 5


def test_alerts_a_failed_channel_create_creates_no_policy(tmp_path):
    r, creates = _alerts(tmp_path, "--apply", mode="createchannel")
    assert r.returncode == 1 and [c.split()[1:4] for c in creates] == [
        ["logging", "metrics", "create"],
        ["beta", "monitoring", "channels"],
    ]
    assert "Not created: channel policy:0 policy:1 budget." in r.stderr


def test_alerts_reject_a_bad_email_before_any_create(tmp_path):
    cloud = deploy._cloud_copy(tmp_path)
    tools = deploy._stubs(tmp_path, deploy.ALERTS_STUB)
    (tmp_path / "calls").write_text("")
    env = dict(
        os.environ,
        PATH=f"{tools}:{os.environ['PATH']}",
        TRACE=str(tmp_path / "calls"),
        STUBSTATE=str(tmp_path / "gcp"),
        MODE="ok",
    )
    r = subprocess.run(
        ["bash", str(cloud / "setup_ops_alerts.sh"), "not-an-address", "--apply"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 1 and " create" not in (tmp_path / "calls").read_text()


# -- 3. setup_project never links billing from an unknown or different state ---------------------
PROJECT_STUB = r"""
S="$STUBSTATE"; mkdir -p "$S"
fail() { [[ ",$MODE," == *",$1,"* ]] && { echo "ERROR: $1" >&2; exit 3; }; true; }
case "$*" in
  "projects describe"*) [[ -f "$S/project" ]] || { echo "ERROR: not found" >&2; exit 1; }; echo demo ;;
  "projects create"*) touch "$S/project" ;;
  "billing projects describe"*)
    fail billingquery
    case "$BILLING" in
      linked) printf 'True\tbillingAccounts/fake\n' ;;
      other) printf 'True\tbillingAccounts/someone-else\n' ;;
      disabled) printf 'False\tbillingAccounts/fake\n' ;;
      *) printf 'False\t\n' ;;
    esac ;;
  "billing projects link"*) echo linked > "$S/link" ;;
  "services enable"*) ;;
  "billing budgets list"*) fail budgetlist; cat "$S/budgets" 2>/dev/null; true ;;
  "billing budgets create"*) echo pts-research-scope >> "$S/budgets" ;;
  "compute firewall-rules list"*) echo allow-ssh-from-iap ;;
  "compute firewall-rules"*|"compute networks subnets update"*) ;;
  *) echo "unexpected $*" >> "$TRACE"; exit 99 ;;
esac
"""

PROJECT_ENV = (
    "PROJECT_ID=demo\nREGION=test\nZONE=test-a\nBUCKET=demo-data\n"
    "OPS_MACHINE=e2-small\nBILLING_ACCOUNT=fake\nSCOPE_SPEND_USD=200\n"
)


def _project(tmp_path, *args, mode="ok", billing="", exists=True):
    cloud = tmp_path / "scripts" / "cloud"
    if not cloud.exists():
        cloud = deploy._cloud_copy(tmp_path, PROJECT_ENV)
        (tmp_path / "gcp").mkdir()
        if exists:
            (tmp_path / "gcp" / "project").touch()
    tools = deploy._stubs(tmp_path, PROJECT_STUB)
    trace = tmp_path / "calls"
    trace.write_text("")
    env = dict(
        os.environ,
        PATH=f"{tools}:{os.environ['PATH']}",
        TRACE=str(trace),
        STUBSTATE=str(tmp_path / "gcp"),
        MODE=mode,
        BILLING=billing,
    )
    r = subprocess.run(
        ["bash", str(cloud / "setup_project.sh"), *args], env=env, capture_output=True, text=True
    )
    calls = trace.read_text()
    assert "unexpected" not in calls, calls
    mutating = [
        c
        for c in calls.splitlines()
        if any(w in c for w in (" create", " link", " enable", " delete", " update"))
    ]
    return r, mutating


def test_project_failed_billing_query_stops_without_planning_a_link(tmp_path):
    # Before the fix: the failed query read as "not linked" and the link ran under --apply.
    for args in ((), ("--apply",)):
        r, mutating = _project(tmp_path, *args, mode="billingquery")
        assert r.returncode == 1 and mutating == [], mutating
        assert "could not read the billing link" in r.stderr
        assert "billing projects link" not in r.stdout
    assert not (tmp_path / "gcp" / "link").exists()


def test_project_linked_to_another_account_is_never_switched(tmp_path):
    for args in ((), ("--apply",)):
        r, mutating = _project(tmp_path, *args, billing="other")
        assert r.returncode == 1 and mutating == []
        assert "never switches billing accounts" in r.stderr and "billing projects link" not in r.stdout


def test_project_linked_but_disabled_stops(tmp_path):
    r, mutating = _project(tmp_path, "--apply", billing="disabled")
    assert r.returncode == 1 and mutating == [] and "billing is not enabled" in r.stderr


def test_project_correctly_linked_skips_the_link_and_reruns_cleanly(tmp_path):
    r, mutating = _project(tmp_path, "--apply", billing="linked")
    assert r.returncode == 0, r.stderr
    assert "already done: billing linked to fake" in r.stdout
    assert not any(" link" in c for c in mutating)
    assert any("budgets create" in c for c in mutating)
    r, mutating = _project(tmp_path, "--apply", billing="linked")
    assert r.returncode == 0 and not any("budgets create" in c for c in mutating)
    assert "already done: budget pts-research-scope exists" in r.stdout


def test_project_confirmed_unlinked_plans_the_link(tmp_path):
    r, mutating = _project(tmp_path, billing="")
    assert r.returncode == 0 and mutating == []
    assert "[dry run] gcloud billing projects link demo --billing-account=fake" in r.stdout
    r, mutating = _project(tmp_path, "--apply", billing="")
    assert r.returncode == 0 and any("billing projects link demo" in c for c in mutating)


def test_project_new_project_dry_run_plans_create_and_link(tmp_path):
    r, mutating = _project(tmp_path, exists=False)
    assert r.returncode == 0 and mutating == [], r.stderr
    assert "[dry run] gcloud projects create demo" in r.stdout
    assert "[dry run] gcloud billing projects link demo" in r.stdout


def test_project_failed_budget_listing_stops_before_any_change(tmp_path):
    for args in ((), ("--apply",)):
        r, mutating = _project(tmp_path, *args, mode="budgetlist", billing="linked")
        assert r.returncode == 1 and mutating == [] and "could not list budgets" in r.stderr
