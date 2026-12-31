"""Offline replay on 14 fixture issuers. All pushes go only to a disposable bare repository."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/ai/x1_pilot"))

import luna_local as luna
import luna_score
import preflight as pf
import publish_summary as pub
import pytest
from edgar_cache import Archive, load, sha
from test_x1_preflight import checkout as checkout
from test_x1_preflight import transport

PRIVATE = "private-owner@example.invalid"
ABSTAIN = {"status": "not_stated", "value": None, "unit": None, "period": None, "quote": None}


@pytest.fixture
def mac(checkout, monkeypatch):
    root, remote = checkout
    download = transport()
    skipped = set()

    def fetch(self, url):
        if url.endswith("-index.html") and len(skipped) < 2:
            skipped.add(url)
            return 200, b"<tr><td>EX-99.2</td></tr>"
        return download(self, url)

    monkeypatch.setattr(Archive, "download", fetch)
    pf.run(pf.WORK)
    monkeypatch.setattr(Archive, "download", lambda *_: pytest.fail("No network"))
    source = root / luna.SOURCE
    (source / "pilot/labels.csv").write_text(PRIVATE)
    (source / "analysis/REPORT.md").write_text(PRIVATE)
    snapshot = pub.report(source / "analysis")
    (root / pub.REPORT).parent.mkdir(parents=True)
    (root / pub.REPORT).write_text(snapshot)
    monkeypatch.setattr(luna, "SNAPSHOT", sha(snapshot.encode()))
    monkeypatch.setattr(luna, "ROOT", root)
    luna.main(["prepare"])
    return root, remote


def answer(work, key, meta, *, inject=False):
    fields = {fid: ABSTAIN.copy() for fid in meta["fields"]}
    fields["revenue"] = {
        "status": "found",
        "value": 123,
        "unit": "USD",
        "period": "Q1FY2026",
        "quote": PRIVATE,
        "header": PRIVATE,
        "basis": "quarter",
    }
    if "going_concern_language" in fields:
        fields["going_concern_language"] = {**ABSTAIN, "status": "found", "value": "no"}
    if key == "D01":
        fields["net_income"] = {"bad": PRIVATE}
    path = work / "jobs" / key / "response.json"
    if inject:
        path.write_text(json.dumps({"job": meta["job"], "fields": fields}))
    else:
        result = subprocess.run(
            [sys.executable, "submit.py"],
            cwd=path.parent,
            input=json.dumps(fields),
            check=True,
            capture_output=True,
            text=True,
        )
        assert result.stdout.strip() == meta["job"] + " saved" and not result.stderr
    return path


def record(*keys):
    luna.main(["record", "--model", "gpt-6-luna", *keys])


def test_full_local_flow_resume_and_publication(mac, capsys):
    root, remote = mac
    work = root / luna.LOCAL
    jobs = load(work / "run.json")["jobs"]
    assert len(jobs) == 26 and sum(len(m["fields"]) for m in jobs.values()) == 248
    for key, meta in jobs.items():
        directory = work / "jobs" / key
        assert {p.name for p in directory.iterdir()} == {"document.txt", "task.md", "submit.py"}
        prompt = (directory / "task.md").read_text()
        assert meta["job"] in prompt
        assert not any(
            x in prompt for x in (PRIVATE, "provisional_match", "gold_xbrl", "GC1", "companyfacts")
        )
        assert ("- fiscal_period —" in prompt) == ("fiscal_period" in meta["fields"])
        answer(work, key, meta)
    record("D01")
    luna.main(["prepare"])
    assert "Recorded 1/26" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="Incomplete Luna"):
        luna.main(["publish"])
    assert not (root / luna.PUBLIC).exists() and not (work / "evaluation.json").exists()
    record(*jobs)
    (root / "unrelated").write_text(PRIVATE)
    pub.git(root, "add", "unrelated")
    luna.main(["score"])
    assert not (root / luna.PUBLIC).exists()
    rows = load(work / "evaluation.json")
    assert len(rows) == 248
    assert sum(r["status"] == "schema_failure" for r in rows) == 1
    assert sum(r["outcome"] != "unscored" for r in rows) == 42
    assert all(not r["carries"] for r in rows)
    luna.main(["publish"])
    head = pub.remote_head(root)
    assert pub.git(remote, "ls-tree", "--name-only", "-r", head).splitlines() == [str(luna.PUBLIC)]
    public = pub.git(remote, "show", head + ":" + str(luna.PUBLIC))
    assert public == (work / "aggregate.md").read_text()
    assert "| All | 182 |" in public and "| Luna | 42 |" in public
    for word in (PRIVATE, "GC1", "D01-", str(work), "We expect improved demand"):
        assert word not in public
    assert pub.git(root, "diff", "--cached", "--name-only").strip() == "unrelated"
    assert (root / luna.SOURCE / "pilot/labels.csv").read_text() == PRIVATE
    luna.main(["publish"])
    assert pub.remote_head(root) == head
    output = capsys.readouterr().out
    assert "X1 summary on GitHub" in output and PRIVATE not in output and "| Luna |" not in output


def test_swapped_malformed_or_changed_response(mac):
    root, _ = mac
    work = root / luna.LOCAL
    jobs = load(work / "run.json")["jobs"]
    path = answer(work, "D01", jobs["D02"], inject=True)
    with pytest.raises(SystemExit, match="job token"):
        record("D01")
    path.write_text('{"job":"a","job":"b"}')
    with pytest.raises(SystemExit, match="malformed"):
        record("D01")
    answer(work, "D01", jobs["D01"], inject=True)
    record("D01")
    path.write_text(path.read_text() + " ")
    with pytest.raises(SystemExit, match="changed after recording"):
        luna.main(["prepare"])


def test_wrong_snapshot_changed_packet_or_input(mac):
    root, _ = mac
    work = root / luna.LOCAL
    packet = work / "jobs/D04/document.txt"
    packet.write_text(PRIVATE)
    with pytest.raises(SystemExit, match="packet changed"):
        luna.main(["status"])
    next((root / luna.SOURCE / "pilot/docs").glob("*.txt")).write_text(PRIVATE)
    with pytest.raises(SystemExit, match="differs"):
        luna.main(["prepare"])
    (root / pub.REPORT).write_text("another preflight")
    with pytest.raises(SystemExit, match="062d8dc"):
        luna.main(["prepare"])


def test_provisional_scoring_preserves_period_scale_and_quote_checks():
    text = "Quarter ended March 31, 2026 in millions\nCash and cash equivalents 123"
    row = {
        "doc_id": "example",
        "field_id": "cash_and_equivalents",
        "kind": "periodic",
        "review": "auto_candidate",
        "issue": "provisional_match",
        "eligible": True,
        "candidate": {"value": 123000000, "unit": "USD", "fy": 2026, "fp": "Q1"},
        "prediction": ABSTAIN,
        "regex_score": {"outcome": "false_abstention"},
    }
    correct = {
        "status": "found",
        "value": 123,
        "unit": "USD_millions",
        "period": "Q1FY2026",
        "quote": "Cash and cash equivalents 123",
        "header": "March 31, 2026 in millions",
        "basis": "instant",
    }

    def evaluate(item):
        return luna_score.assess(row, item, text, " ".join(text.split()))

    res = evaluate(correct)
    assert res["outcome"] == "correct" and res["header_present"] and res["carries"]
    assert evaluate(ABSTAIN)["outcome"] == "false_abstention"
    assert evaluate({**correct, "period": None})["outcome"] == "wrong_period"
    assert "scale" in evaluate({**correct, "unit": "USD_thousands"})["violations"]
    assert evaluate({**correct, "quote": "missing 123"})["outcome"] == "unsupported"
    assert evaluate({**correct, "value": True})["outcome"] == "schema_failure"
    row["review"] = "verify"
    row["issue"] = "unclear_table"
    assert evaluate(correct)["outcome"] == "unscored" and evaluate(correct)["traceable_candidate"]
    for change in ({"unit": "USD"}, {"header": "fabricated"}, {"basis": "quarter"}, {"period": None}):
        assert not evaluate({**correct, **change})["traceable_candidate"]


def test_worker_helper_only_accepts_one_complete_map(mac):
    root, _ = mac
    job = root / luna.LOCAL / "jobs/D01"

    def send(raw):
        return subprocess.run(
            [sys.executable, "submit.py"], cwd=job, input=raw, text=True, capture_output=True
        )

    for invalid in ("{}", '{"a":0,"a":2}', "not JSON"):
        assert send(invalid).returncode != 0 and not (job / "response.json").exists()
    meta = load(root / luna.LOCAL / "run.json")["jobs"]["D01"]
    answer(root / luna.LOCAL, "D01", meta)
    saved = (job / "response.json").read_bytes()
    assert send(json.dumps(dict.fromkeys(meta["fields"], ABSTAIN))).returncode != 0
    assert (job / "response.json").read_bytes() == saved
