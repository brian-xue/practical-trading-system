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
    tests = ROOT / "tests"
    for t in sorted([*tests.glob("test_ops_*.py"), *tests.glob("test_phase5_*.py")]):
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


MUTATING = re.compile(
    r"\b(create|delete|update|patch|add-iam-policy-binding|remove-iam-policy-binding|link|unlink|"
    r"enable|disable|scp|ssh|cp|rsync|write|start|stop|deploy|configure-docker)\b"
)


def _cloud_copy(tmp_path, config_env=None):
    """scripts/cloud, deploy/ops and the shadow config copied into an isolated tree."""
    import shutil

    shutil.copytree(ROOT / "scripts" / "cloud", tmp_path / "scripts" / "cloud")
    shutil.copytree(ROOT / "deploy" / "ops", tmp_path / "deploy" / "ops")
    (tmp_path / "configs" / "ops").mkdir(parents=True)
    shutil.copyfile(
        ROOT / "configs" / "ops" / "shadow_v1.yaml", tmp_path / "configs" / "ops" / "shadow_v1.yaml"
    )
    (tmp_path / "scripts" / "cloud" / "config.env").write_text(
        config_env
        or "PROJECT_ID=demo\nREGION=test\nZONE=test-a\nBUCKET=demo-data\n"
        "OPS_MACHINE=e2-small\nBILLING_ACCOUNT=fake\n"
    )
    return tmp_path / "scripts" / "cloud"


def _stubs(tmp_path, body):
    tools = tmp_path / "bin"
    tools.mkdir(exist_ok=True)
    for name in ("git", "docker", "gcloud"):
        (tools / name).write_text("#!/bin/bash\n" + 'echo "${0##*/} $*" >> "$TRACE"\n' + body)
        (tools / name).chmod(0o755)
    return tools


PREFLIGHT_STUB = r"""
case "${0##*/} $*" in
  "git rev-parse --abbrev-ref HEAD") echo feat/phase5-shadow-ops ;;
  "git rev-parse --verify HEAD"|"git rev-parse @{u}") echo 0123456789abcdef ;;
  "git status --porcelain") if [[ "$MODE" == dirty ]]; then echo " M src/x.py"; fi ;;
  "docker info"|"docker buildx version") ;;
  "gcloud components list"*) printf 'alpha\nbeta\n' ;;
  "gcloud auth list"*) echo fake-account ;;
  "gcloud config get-value project") echo "$ACTIVE_PROJECT" ;;
  "gcloud billing projects describe"*) printf 'True\tbillingAccounts/fake\n' ;;
  "gcloud services list"*)
    printf '%s.googleapis.com\n' compute storage artifactregistry logging monitoring iam billingbudgets ;;
  "gcloud compute firewall-rules list"*) printf 'allow-ssh-from-iap\tINGRESS\t35.235.240.0/20\tFalse\n' ;;
  "gcloud compute instances list"*)
    if [[ "$MODE" == error ]]; then echo "ERROR: permission" >&2; exit 17; fi
    if [[ "$MODE" == existing ]]; then printf 'pts-ops\ttest-a\tRUNNING\te2-small\n'; fi ;;
  "gcloud compute disks list"*) ;;
  "gcloud storage buckets list"*) echo demo-data ;;
  "gcloud storage ls gs://demo-data/ops/shadow/")
    if [[ "$MODE" == prior ]]; then echo gs://demo-data/ops/shadow/snapshots/; exit 0; fi
    echo "ERROR: (gcloud.storage.ls) One or more URLs matched no objects." >&2; exit 1 ;;
  "gcloud storage buckets get-iam-policy"*)
    # Like gcloud 570: this command takes no --filter.
    if [[ "$*" == *--filter* ]]; then
      echo "ERROR: (gcloud.storage.buckets.get-iam-policy) unrecognized arguments: --filter" >&2; exit 2
    fi
    sa=serviceAccount:pts-ops-vm@demo.iam.gserviceaccount.com
    printf 'roles/storage.objectCreator\t%s\nroles/storage.objectViewer\t%s\n' "$sa" "$sa"
    printf 'roles/storage.legacyBucketOwner\tprojectOwner:demo\n'
    printf 'roles/storage.admin\tserviceAccount:other@demo.iam.gserviceaccount.com\n'
    if [[ "$MODE" == bucketextra ]]; then printf 'roles/storage.objectAdmin\t%s\n' "$sa"; fi ;;
  "gcloud artifacts repositories list"*) echo pts ;;
  "gcloud iam service-accounts list"*) echo pts-ops-vm@demo.iam.gserviceaccount.com ;;
  "gcloud projects get-iam-policy"*)
    printf 'roles/logging.logWriter\nroles/monitoring.metricWriter\n'
    if [[ "$MODE" == extra ]]; then echo roles/editor; fi ;;
  "gcloud logging metrics list"*|"gcloud alpha monitoring policies list"*) ;;
  "gcloud billing budgets list"*) echo pts-research-scope ;;
  *) echo "unexpected ${0##*/} $*" >> "$TRACE"; exit 99 ;;
esac
"""


def test_preflight_is_read_only_and_stops_on_conflicts_and_unknowns(tmp_path):
    import os
    import subprocess

    cloud = _cloud_copy(tmp_path)
    fake_key = "offline-fixture-never-print"
    (tmp_path / ".env").write_text(f"TIINGO_API_KEY={fake_key}\nALPACA_API_KEY=other-never-print\n")
    tools = _stubs(tmp_path, PREFLIGHT_STUB)
    trace = tmp_path / "calls"
    env = dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}", TRACE=str(trace), ACTIVE_PROJECT="demo")

    def run(mode, *args):
        trace.write_text("")
        r = subprocess.run(
            ["bash", str(cloud / "preflight_ops_shadow.sh"), *args],
            env=dict(env, MODE=mode),
            capture_output=True,
            text=True,
            cwd=tmp_path,
        )
        calls = trace.read_text()
        assert fake_key not in r.stdout + r.stderr + calls and "other-never-print" not in r.stdout + calls
        assert "unexpected" not in calls, calls
        for line in calls.splitlines():
            if line.startswith("gcloud"):
                assert not MUTATING.search(line), line
        return r.returncode, r.stdout

    code, out = run("ok")
    assert code == 0 and "  STOP  " not in out and "no STOP lines" in out, out
    assert "shadow_v1.yaml unchanged" in out and "no earlier shadow backups" in out
    # Brian's preflight 2026-12-26: the bucket policy read failed because of --filter.
    assert "bucket roles of the VM account: roles/storage.objectCreator roles/storage.objectViewer" in out
    for mode, needle in [
        ("existing", "a pts-ops VM already exists"),
        ("error", "could not list instances (unknown)"),
        ("prior", "already holds backups"),
        ("extra", "extra project roles: roles/editor"),
        ("bucketextra", "more than create and read on the bucket: roles/storage.objectAdmin"),
        ("dirty", "working tree has changes"),
    ]:
        code, out = run(mode)
        assert code == 1 and needle in out, (mode, out)
    assert run("ok", "--apply")[0] == 2 and not trace.read_text()
    cfg = tmp_path / "configs" / "ops" / "shadow_v1.yaml"
    original = cfg.read_text()
    cfg.write_text(original.replace("2027-01-04", "2027-01-05"))
    code, out = run("ok")
    assert code == 1 and "differs from the reviewed file" in out
    cfg.write_text(original)
    env["ACTIVE_PROJECT"] = "other"
    code, out = run("ok")
    assert code == 1 and "gcloud compute" not in trace.read_text()
    env["ACTIVE_PROJECT"] = "demo"
    (tmp_path / ".env").write_text(f"TIINGO_API_KEY={fake_key}\nTIINGO_API_KEY=duplicate\n")
    code, out = run("ok")
    assert code == 1 and "gcloud auth" not in trace.read_text()


def test_preflight_pins_the_reviewed_shadow_config():
    import hashlib

    script = (ROOT / "scripts" / "cloud" / "preflight_ops_shadow.sh").read_text()
    want = re.search(r"EXPECTED_CONFIG_SHA=([0-9a-f]{64})", script).group(1)
    got = hashlib.sha256((ROOT / "configs" / "ops" / "shadow_v1.yaml").read_bytes()).hexdigest()
    assert want == got


def test_ops_vm_installs_no_unrelated_scheduled_job_by_default(tmp_path):
    import os
    import subprocess

    cloud = _cloud_copy(tmp_path)
    tools = _stubs(
        tmp_path,
        'case "$*" in "iam service-accounts describe"*) exit 0 ;; '
        '"compute instances describe"*) exit 1 ;; esac\n',
    )
    env = dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}", TRACE=str(tmp_path / "calls"))

    def startup(*args):
        r = subprocess.run(
            ["bash", str(cloud / "create_ops_vm.sh"), *args], env=env, capture_output=True, text=True
        )
        assert r.returncode == 0, r.stderr
        path = re.search(r"startup-script=(\S+)", r.stdout).group(1)
        return open(path).read(), r.stdout

    text, out = startup()
    assert "cron" not in text and "ops_daily.sh" not in out
    assert "--service-account=pts-ops-vm@demo" in out and "--machine-type=e2-small" in out
    text, out = startup("--with-daily-collector")
    assert "/etc/cron.d/pts" in text and "ops_daily.sh" in out


ALERTS_STUB = r"""
S="$STUBSTATE"; mkdir -p "$S"
fail() { [[ ",$MODE," == *",$1,"* ]] && { echo "ERROR: $1" >&2; exit 3; }; true; }
case "$*" in
  "logging metrics list"*) fail listmetrics; if [[ -f "$S/metric" ]]; then echo pts_shadow_runs; fi ;;
  "logging metrics create"*) fail createmetric; touch "$S/metric" ;;
  "beta monitoring channels list"*) fail listchannels; cat "$S/channel" 2>/dev/null; true ;;
  "beta monitoring channels create"*)
    fail createchannel; echo projects/demo/notificationChannels/1 | tee "$S/channel" ;;
  "alpha monitoring policies list"*) fail listpolicies; cat "$S/policies" 2>/dev/null; true ;;
  "alpha monitoring policies create"*)
    f="${!#}"; f="${f#--policy-from-file=}"
    grep -q "notificationChannels/1" "$f" || { echo "ERROR: no channel in policy" >&2; exit 4; }
    if grep -q "no timer run logged" "$f"; then fail createheartbeat; fi
    if [[ "$MODE" == metriclag ]]; then
      n=$(( $(cat "$S/lag" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$S/lag"
      if [[ $n -le 2 ]]; then
        echo 'ERROR: Cannot find metric(s) that match type = "logging.googleapis.com/user/x".' >&2
        exit 1
      fi
    fi
    sed -n 's/^  "displayName": "\(.*\)",$/\1/p' "$f" | head -n 1 >> "$S/policies" ;;
  "billing budgets list"*) fail listbudgets; cat "$S/budgets" 2>/dev/null; true ;;
  "billing budgets create"*) fail createbudget; echo "PTS monthly" >> "$S/budgets" ;;
  *) echo "unexpected $*" >> "$TRACE"; exit 99 ;;
esac
"""


def test_alert_setup_can_be_rerun_without_duplicates(tmp_path):
    import os
    import subprocess

    cloud = _cloud_copy(tmp_path)
    tools = _stubs(tmp_path, ALERTS_STUB)
    trace = tmp_path / "calls"
    env = dict(
        os.environ,
        PATH=f"{tools}:{os.environ['PATH']}",
        TRACE=str(trace),
        STUBSTATE=str(tmp_path / "gcp"),
        MODE="ok",
    )

    def run(*args, **extra):
        trace.write_text("")
        r = subprocess.run(
            ["bash", str(cloud / "setup_ops_alerts.sh"), "me@example.com", *args],
            env=dict(env, **extra),
            capture_output=True,
            text=True,
        )
        assert "unexpected" not in trace.read_text(), trace.read_text()
        return r, trace.read_text()

    r, calls = run()  # dry run: listings only
    assert r.returncode == 0 and " create" not in calls, r.stderr
    r, calls = run("--apply")
    assert r.returncode == 0, r.stderr
    assert calls.count(" create") == 5  # metric, channel, 2 policies, budget
    assert "--filter-projects=projects/demo" in calls
    assert (tmp_path / "gcp" / "policies").read_text().count("\n") == 2
    r, calls = run("--apply")
    assert r.returncode == 0 and " create" not in calls and r.stdout.count("already done") == 5, r.stdout
    (tmp_path / "gcp" / "policies").unlink()
    r, calls = run("--apply", MODE="listpolicies")
    assert (
        r.returncode != 0 and "policies create" not in calls and "could not list alert policies" in r.stderr
    )


IDENTITY_STUB = r"""
echo "gcloud $*" >> "$TRACE"
case "$*" in
  "iam service-accounts describe"*) exit "${DESCRIBE_RC:-1}" ;;
  "iam service-accounts create"*) exit 0 ;;
  *add-iam-policy-binding*)
    n=$(( $(cat "$COUNT" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$COUNT"
    if [[ "$MODE" == lag && $n -le 2 ]]; then
      echo "ERROR: HTTPError 400: Service account pts-ops-vm@demo does not exist." >&2; exit 1
    fi
    if [[ "$MODE" == denied ]]; then echo "ERROR: HTTPError 403: permission denied" >&2; exit 1; fi
    exit 0 ;;
  *) echo "unexpected $*" >> "$TRACE"; exit 99 ;;
esac
"""


def test_identity_bindings_wait_for_a_new_service_account(tmp_path):
    """Brian's first run (2026-12-26): the first binding failed because the new account was not
    visible yet. The script retries only that error and stops on any other."""
    import os
    import subprocess

    cloud = _cloud_copy(tmp_path)
    tools = tmp_path / "bin"
    tools.mkdir()
    (tools / "gcloud").write_text("#!/bin/bash\n" + IDENTITY_STUB)
    (tools / "gcloud").chmod(0o755)
    (tools / "sleep").write_text("#!/bin/bash\nexit 0\n")
    (tools / "sleep").chmod(0o755)
    trace, count = tmp_path / "calls", tmp_path / "count"

    def run(mode, *args):
        trace.write_text("")
        count.unlink(missing_ok=True)
        env = dict(
            os.environ, PATH=f"{tools}:{os.environ['PATH']}", TRACE=str(trace), COUNT=str(count), MODE=mode
        )
        return subprocess.run(
            ["bash", str(cloud / "setup_ops_identity.sh"), *args], env=env, capture_output=True, text=True
        )

    r = run("ok")
    assert r.returncode == 0 and "add-iam-policy-binding" not in trace.read_text()
    assert r.stdout.count("[dry run]") == 6
    r = run("lag", "--apply")
    calls = trace.read_text()
    assert r.returncode == 0, r.stderr
    assert "unexpected" not in calls and calls.count("add-iam-policy-binding") == 7  # 2 retries + 5
    assert r.stdout.count("not visible yet") == 2 and r.stdout.count("  bound") == 5
    r = run("denied", "--apply")
    assert r.returncode != 0 and "permission denied" in r.stderr
    assert trace.read_text().count("add-iam-policy-binding") == 1


def test_alert_policies_wait_for_a_new_log_metric(tmp_path):
    """Brian's first --apply: the policy create failed while the new metric was not yet visible."""
    import os
    import subprocess

    cloud = _cloud_copy(tmp_path)
    tools = _stubs(tmp_path, ALERTS_STUB)
    trace = tmp_path / "calls"
    trace.write_text("")
    env = dict(
        os.environ,
        PATH=f"{tools}:{os.environ['PATH']}",
        TRACE=str(trace),
        STUBSTATE=str(tmp_path / "gcp"),
        MODE="metriclag",
        PTS_RETRY_SECONDS="0",
    )
    r = subprocess.run(
        ["bash", str(cloud / "setup_ops_alerts.sh"), "me@example.com", "--apply"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stderr
    assert r.stdout.count("not visible to Monitoring yet") == 2
    assert (tmp_path / "gcp" / "policies").read_text().count("\n") == 2
    assert "Created: metric channel policy:0 policy:1 budget." in r.stdout
