"""Offline follow-up. Only developer examples and synthetic Mac checkouts."""

from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

import pytest
from test_x1_luna_local import answer, luna, record
from test_x1_luna_local import mac as mac
from test_x1_preflight import checkout as checkout

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/ai/x1_pilot"))

import diagnostics
import reliability_run
from common_edgar import html_to_text
from edgar_cache import load, sha
from x1_reliability import audit, comparison, offline, reader, results, windows
from x1_reliability import fixtures as fx


def test_original_evidence_collisions_and_false_alarms():
    rows = fx.challenges()
    assert len(rows) == 24 and all(r["old_agrees"] for r in rows)
    assert {r["example"] for r in rows if not r["valid"] and not r["new_flags"]} == {
        "footnote redefines scope"
    }
    assert {r["example"] for r in rows if r["valid"] and r["new_flags"]} == {
        "valid repeat across years",
        "valid highlights table",
    }
    assert set().union(*(r["new_flags"] for r in rows)) >= {
        "duration",
        "column_date",
        "amount_or_scale",
        "row_scope",
        "accounting_scope",
        "detached_or_unrelated",
    }


def test_header_spans_prior_column_sign_and_hidden_html():
    raw = (
        f'<ix:hidden><p>Secret</p></ix:hidden><div style="display:none">Secret</div>'
        f"<table><caption>{fx.title(fx.REV)}</caption>"
        '<tr><th rowspan="2">Item</th><th colspan="2">Three months ended</th></tr>'
        "<tr><th>June 30, 2025</th><th>June 30, 2026</th></tr>"
        "<tr><td>Revenue</td><td>444</td><td>(132)</td></tr></table>"
    )
    blocks = windows.parse(raw)
    window = windows.select(raw, blocks, "D")
    assert "Secret" not in window
    cells = reader.read(blocks, window, "10-Q", fx.END)[fx.REV]
    picked = reader.extract(cells)
    assert picked.source[-1] == 2 and picked.value == -132_000_000
    assert "column_date" in cells[0].issues
    assert reader.extract(cells + cells) is None
    assert not reader.extract(reader.read(blocks, window, "10-K", fx.END)[fx.REV])
    assert not reader.extract(reader.read(blocks, window.split("\n")[-1], "10-Q", fx.END)[fx.REV])


@pytest.mark.parametrize(
    ("field", "heading", "fp", "ok"),
    [
        (fx.OCF, fx.DAY, "Q1", True),
        (fx.OCF, fx.DAY, "Q2", False),
        (fx.OCF, fx.YTD, "Q2", True),
        (fx.OCF, fx.YTD, "Q3", False),
        (fx.CASH, fx.DAY, "Q2", False),
        (fx.REV, fx.OLD, "Q2", False),
    ],
)
def test_report_period(field, heading, fp, ok):
    assert (not reader.column_checks(field, heading, "10-Q", fx.END, fp)) == ok


def test_fiscal_label_and_dimension_are_separate():
    raw = fx.table(fx.title(fx.REV), [fx.DAY], "Revenue", ["120"])
    text = html_to_text(raw)
    cells = reader.read(windows.parse(raw), text, "10-Q", fx.END)[fx.REV]
    item = dict(
        status="found",
        quote="Revenue 120",
        header=fx.DAY,
        value=120,
        unit="shares_millions",
        period="Q1FY2026",
        basis="year_to_date",
    )
    assert set(reader.validate(cells, fx.REV, item, text, "10-Q", "Q2FY2026")) >= {
        "basis",
        "unit_dimension",
        "fiscal_label",
    }


def test_bounded_answer_independent_selection():
    raw = fx.padding(100) + fx.table(fx.title(fx.REV), [fx.DAY], "Revenue", ["120"]) + fx.padding(23)
    changed = raw.replace(">120<", ">530<")
    for arm in comparison.ARMS:
        window = windows.select(raw, windows.parse(raw), arm)
        assert len(window) <= 72000 and window
        if arm == "A":
            assert window == diagnostics.build.select_text(html_to_text(raw), 72000)[0]
        assert windows.select(changed, windows.parse(changed), arm) == window.replace("120", "530")


def test_development_gains_losses_and_resource_counts():
    r = results.synthetic()
    assert r["methods"] == load(results.HERE / "methods.json")
    assert [r["windows"][arm]["evidence"] for arm in "ABCD"] == [44, 56, 57, 58]
    assert r["windows"]["B"]["loss_evidence"] == 1
    assert r["windows"]["D"]["gain_evidence"] == 14
    assert all(v["wrong"] == 1 for v in r["windows"].values())
    for a, v in r["windows"].items():
        assert v["questions"] == v["abstain"] + v["correct"] + v["wrong"] == 70
        assert v["max_chars"] <= 72000
        for axis in ("form", "field", "issuer", "doc", "kind"):
            assert (
                sum(x["questions"] for k, x in r["groups"].items() if k.startswith(a + "/" + axis + "/"))
                == 70
            )
    assert len(r["narrative_keywords"]) == 80
    assert r["economics"]["pilot_numeric_targeted"] == 31
    assert [v["issuers"] for v in r["economics"]["quarterly_scenarios"]] == [50, 100, 500, 1000]


def test_exclusions_are_applied_before_comparisons():
    docs = [doc for doc, *_ in fx.documents()][:2]
    views = {d["doc_id"]: {a: {"text": "clean"} for a in "ABCD"} for d in docs}
    views["synthetic0"]["B"]["text"] = "Amazon"
    views["synthetic1"]["D"]["text"] = "Meta Platforms"
    assert comparison.excluded(docs, views) == {
        ("synthetic0", "B"): "track_a",
        ("synthetic1", "B"): "excluded_periodic",
        ("synthetic1", "D"): "track_a",
    }


def audit_world():
    docs, rows = [], []
    for i in range(26):
        kind = "periodic" if i < 14 else "release"
        doc = dict(doc_id=str(i), cik=str(i % 14), kind=kind)
        docs.append(doc)
        for j, f in enumerate(windows.FIELDS):
            # Permute to distribute each stratum across both document types.
            pos = ((i * 7 + j) * 37) % 182
            rows.append(
                dict(
                    doc_id=str(i),
                    field=f,
                    kind=kind,
                    traceable_candidate=pos < 92,
                    issue="no_table_row" if pos < 101 else "truncation",
                    status="found",
                    eligible=pos < 101,
                )
            )
    return rows, docs


def test_panel_probabilities_blinding_reproducibility(tmp_path):
    rows, docs = audit_world()
    seeded = {("0", "revenue")}
    plan = audit.draw(rows, docs, seeded, {"0"})
    assert plan == audit.draw(rows[::-1], docs, seeded, {"0"})
    frame = plan["frame"]
    assert len(frame) == 182
    selected = [r for r in frame if "case" in r]
    assert Counter(r["group"] for r in selected) == {"agreement": 20, "control": 5}
    assert len({audit.stratum(r) for r in selected if r["group"] == "agreement"}) == 14
    assert plan["unique_issuers"] >= 12
    assert sum(r["xbrl_exact"] for r in frame) == 1 and sum(r["xbrl_issuer_field"] for r in frame) == 2
    assert sum(r["included_in_panels"] for r in frame) == 25 * audit.PANELS
    assert all((r["included_in_panels"] > 0) == (r["group"] != "excluded") for r in frame)
    texts = {d["doc_id"]: "Revenue Example\n<script>test</script>" for d in docs}
    audit.prepare(tmp_path, plan, texts)
    reviewer = tmp_path / "reviewer"
    with (reviewer / "review.csv").open() as f:
        sheet = list(csv.DictReader(f))
    assert len(sheet) == 25 and all(not r["status"] and not r["value"] and not r["quote"] for r in sheet)
    for p in reviewer.iterdir():
        assert not any(
            bad in p.read_text()
            for bad in (
                "<script>",
                "traceable_candidate",
                "agreement",
                "control",
                "no_table_row",
                "XBRL",
                "included_in_panels",
            )
        )
    with pytest.raises(FileExistsError):
        audit.prepare(tmp_path, plan, texts)
    with pytest.raises(ValueError):
        audit.draw([*rows, rows[0]], docs, seeded, set())
    with pytest.raises(ValueError):
        audit.draw([r for r in rows if r["traceable_candidate"]], docs, seeded, set())


def test_gates_before_private_inputs(monkeypatch):
    monkeypatch.setattr(offline, "snapshot", lambda: pytest.fail("opened private inputs"))
    for args in (["audit"], ["compare"], ["compare", "--blind-passes-complete"]):
        with pytest.raises(SystemExit, match="Pending blind work"):
            reliability_run.main(args)


def test_mac_replay_private_only(mac, monkeypatch, capsys):
    """Replay existing local test fixtures with simulated receipts, no real labels or SEC requests."""
    root, _ = mac
    work = root / luna.LOCAL
    jobs = load(work / "run.json")["jobs"]
    for j, m in jobs.items():
        answer(work, j, m, inject=True)
    record(*jobs)
    luna.main(["score"])
    body = (work / "aggregate.md").read_bytes()
    (root / luna.PUBLIC).write_bytes(body)
    monkeypatch.setattr(offline, "LUNA_REPORT", sha(body))

    # Fixture has a different frame. Exercise its replay with one neutral dummy case.
    def fixture_design(rows, docs, seeded, repeats):
        assert len(rows) == 248 and len(seeded) == len(repeats) == 10
        return {"frame": [{"case": "R01", "doc_id": docs[0]["doc_id"], "field": "revenue"}]}

    monkeypatch.setattr(audit, "draw", fixture_design)
    before = {p: sha(p.read_bytes()) for p in (root / "runs").rglob("*") if p.is_file()}
    old_open = Path.open

    def check(self, *a, **kw):
        assert self.name not in {"labels.csv", "relabel.csv", "xbrl_audit.csv", "triage.csv"}
        return old_open(self, *a, **kw)

    monkeypatch.setattr(Path, "open", check)
    capsys.readouterr()
    offline.run("audit", True, False)
    dest = root / offline.DEST
    path = dest / "audit/reviewer/review.csv"
    path.write_text("preserve review")
    with pytest.raises(FileExistsError):
        offline.run("audit", True, False)
    offline.run("compare", True, True)
    assert "private-owner" not in capsys.readouterr().out
    assert path.read_text() == "preserve review"
    assert (dest / "compare/relabel/index.html").exists()
    summary = load(dest / "compare/coordinator/summary.json")
    assert summary["groups"]["A/all"]["questions"] == 182
    monkeypatch.setattr(Path, "open", old_open)
    assert all(sha(p.read_bytes()) == h for p, h in before.items())
    doc = load(root / luna.SOURCE / "analysis/manifest.json")["documents"][0]
    with pytest.raises(ValueError, match="Changed SEC"):
        offline.cached(doc, "edited text")
    (work / "receipts/D01.json").write_text("{}")
    with pytest.raises(ValueError, match="Changed response"):
        offline.snapshot()
