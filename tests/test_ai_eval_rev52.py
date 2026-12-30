# ruff: noqa: F811  (pytest fixtures imported from test_ai_eval_e2e)
"""Revision 5.2 checks (2026-12-30). Each test here fails on revision 5.1 (a267cb4):

- the X1 interval could show a 0.98 floor with a handful of documents;
- an interrupted batch could not be collected without paying again;
- a correct "no" on going-concern language scored as wrong;
- a blank or unknown unit, a bad label or a bad period passed make_gold and freeze;
- "FY2027" did not match a gold period written "FY2027_guidance", and "$520" did not read;
- X2 labelling meant opening items.jsonl next to the rule flag and the source;
- month 1 needed the X2 labels.

Plus a walk through the owner's manual path with a model that reads the documents (not one that
copies the gold). Nothing reaches a network; the API key is a dummy string."""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from test_ai_eval_e2e import (  # noqa: F401  (fixtures)
    EDGAR,
    FRZ,
    RUN,
    X1B,
    X1G,
    X2G,
    Stub,
    _ledger,
    _x2_answerer,
    paid_env,
    x1_edgar,
    x2_data,
)

from pts.ai_eval import adapters
from pts.ai_eval.adapters import TransportError
from pts.ai_eval.budget import Budget
from pts.ai_eval.scoring import (
    GoldField,
    cluster_bootstrap,
    exact_bounds,
    min_clusters_to_show,
    score_field,
    summarise_x1,
    x1_verdicts,
)

ROOT = Path(__file__).resolve().parents[1]
AI = ROOT / "experiments" / "ai"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


LABEL = _load(AI / "x2" / "label.py", "rev52_x2_label")


# ------------------------------------------------------------------ 1. the X1 pass rule


def test_small_perfect_sample_does_not_show_a_high_floor():
    m, lo, hi = cluster_bootstrap({f"c{i}": [1, 1, 1] for i in range(5)})
    assert m == 1.0 and hi == 1.0
    assert lo == pytest.approx(0.05 ** (1 / 5), abs=1e-6)  # 0.549, not 1.0
    m, lo, hi = cluster_bootstrap({f"c{i}": [0] for i in range(3)})
    assert m == 0.0 and lo == 0.0 and hi == pytest.approx(1 - 0.05 ** (1 / 3), abs=1e-6)


def test_what_48_companies_can_show():
    assert exact_bounds(48, 48)[0] == pytest.approx(0.9395, abs=1e-4)
    assert min_clusters_to_show(0.98) == 149
    assert min_clusters_to_show(0.98, errors=1) == 236
    assert min_clusters_to_show(0.90) == 29
    assert min_clusters_to_show(0.90, errors=2) == 61


def _rows(n, kind="numeric", wrong=0, absent_hall=0, absent=1):
    rows = []
    for i in range(n):
        rows.append(
            {
                "filing_id": f"c{i}",
                "kind": kind,
                "gold_status": "found",
                "outcome": "wrong_value" if i < wrong else "correct",
            }
        )
        for _ in range(absent):
            rows.append(
                {
                    "filing_id": f"c{i}",
                    "kind": kind,
                    "gold_status": "not_stated",
                    "outcome": "hallucination" if i < absent_hall else "correct_abstention",
                }
            )
    return rows  # fmt: skip


def test_verdicts_separate_not_shown_from_passes_and_fails():
    v = x1_verdicts(summarise_x1(_rows(48)))["numeric"]
    assert v["accuracy"] == "not_shown" and v["hallucination"] == "not_shown"
    assert v["overall"] == "not_shown" and v["clusters_needed_with_zero_errors"] == 149
    assert x1_verdicts(summarise_x1(_rows(160)))["numeric"]["overall"] == "passes"
    assert x1_verdicts(summarise_x1(_rows(48, wrong=10)))["numeric"]["accuracy"] == "fails"
    q = x1_verdicts(summarise_x1(_rows(48, kind="qualitative")))["qualitative"]
    assert q["accuracy"] == "meets" and q["hallucination"] == "not_shown"


# ------------------------------------------------------------------ 3, 5. scoring


def test_going_concern_no_needs_no_quote_and_abstention_counts_as_no():
    g = GoldField("going_concern_language", "qualitative", "found", "no")
    doc = "Nothing about doubt here."
    assert score_field(g, {"status": "found", "value": "no", "quote": None}, doc)["outcome"] == "correct"
    assert score_field(g, {"status": "not_stated", "value": None}, doc)["outcome"] == "correct"
    assert score_field(g, {"status": "found", "value": "yes", "quote": None}, doc)["outcome"] == "wrong_value"
    yes = GoldField("going_concern_language", "qualitative", "found", "yes")
    d2 = "There is substantial doubt about our ability to continue as a going concern."
    p = {"status": "found", "value": "yes", "quote": "substantial doubt about our ability"}
    assert score_field(yes, p, d2)["outcome"] == "correct"
    assert score_field(yes, {**p, "quote": None}, d2)["outcome"] == "unsupported"
    assert score_field(yes, {"status": "not_stated", "value": None}, d2)["outcome"] == "false_abstention"


def test_guidance_period_suffix_dollar_sign_and_range_midpoint():
    doc = "We now expect full-year revenue of $515 million to $525 million."
    g = GoldField(
        "revenue_guidance_next_period", "numeric", "found", 520.0, "USD_millions", "FY2027_guidance"
    )
    p = {"status": "found", "value": "$520", "unit": "USD_millions", "period": "FY2027",
         "quote": "$515 million to $525 million"}  # fmt: skip
    assert score_field(g, p, doc)["outcome"] == "correct"
    assert score_field(g, {**p, "period": "fy 2027"}, doc)["outcome"] == "correct"
    assert score_field(g, {**p, "period": "Q1FY2027"}, doc)["outcome"] == "wrong_period"
    share = GoldField("largest_customer_share", "numeric", "found", 12.0, "percent")
    q = {"status": "found", "value": "12%", "unit": "percent", "quote": "12% of revenue"}
    assert score_field(share, q, "One customer was 12% of revenue.")["outcome"] == "correct"


# ------------------------------------------------------------------ 4, 5. labels checked before sealing


def _x1_build(tmp_path, monkeypatch, release: str | None = None):
    js, pages = x1_edgar()
    if release is not None:
        for u in list(pages):
            if u.endswith("ex99-1.htm"):
                pages[u] = release
    monkeypatch.setattr(X1B, "get_json", lambda u: js[u])
    monkeypatch.setattr(X1B, "get", lambda u, **k: pages[u])
    tick = tmp_path / "tickers.txt"
    tick.write_text("AAA BBB CCC\n# reserve\nDDD EEE\n")
    d = tmp_path / "x1"
    X1B.main(["--tickers", str(tick), "--out", str(d), "--max-chars", "40000", "--target", "3"])
    return d


def _fill(path: Path, fill: dict, extra=None):
    rows = list(csv.DictReader(path.open()))
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            st, v, u, p = fill[r["field_id"]]
            w.writerow({**r, "status": st, "value": v, "unit": u, "period": p, **(extra or {})})


def _audit_yes(d: Path):
    au = list(csv.DictReader((d / "xbrl_audit.csv").open()))
    with (d / "xbrl_audit.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(au[0]))
        w.writeheader()
        for r in au:
            w.writerow({**r, "matches(yes|no)": "yes"})


GOOD = {
    "largest_customer_share": ("not_stated", "", "", ""),
    "going_concern_language": ("found", "No", "", ""),  # typed with a capital, as a person would
    "revenue_guidance_next_period": ("found", "$520", "USD_millions", "fy2026"),
    "guidance_revision": ("found", "raised", "", ""),
}


@pytest.mark.parametrize(
    "field,row,msg",
    [
        ("revenue_guidance_next_period", ("found", "520", "", "FY2026"), "unit ''"),
        ("revenue_guidance_next_period", ("found", "520", "millions", "FY2026"), "unit 'millions'"),
        ("revenue_guidance_next_period", ("found", "520", "USD_millions", ""), "give the period"),
        ("revenue_guidance_next_period", ("found", "520", "USD_millions", "2026"), "should read like"),
        ("revenue_guidance_next_period", ("found", "515-525", "USD_millions", "FY2026"), "not a number"),
        ("largest_customer_share", ("found", "12", "%", ""), "unit '%'"),
        ("largest_customer_share", ("found", "12", "USD", ""), "should be one of"),
        ("going_concern_language", ("not_stated", "", "", ""), "always found"),
        ("guidance_revision", ("found", "up", "", ""), "is not one of"),
        ("largest_customer_share", ("not_stated", "12", "", ""), "leave value"),
    ],
)
def test_make_gold_refuses_bad_labels_before_writing(tmp_path, monkeypatch, field, row, msg):
    d = _x1_build(tmp_path, monkeypatch)
    _audit_yes(d)
    _fill(d / "labels.csv", {**GOOD, field: row})
    with pytest.raises(SystemExit, match="problems; nothing was written") as e:
        X1G.main(["--data", str(d)])
    assert msg in str(e.value)
    assert not (d / "gold.json").exists()


# ------------------------------------------------------------------ the manual walk, sensible model

RANGE_RELEASE = """<html><body><p>EXHIBIT 99.1 AAA reports first quarter results.</p>
<p>First quarter revenue was $123.5 million, net income was $12.3 million and diluted EPS was $0.62.</p>
<p>AAA raised its full-year revenue outlook to a range of $515 million to $525 million.</p>
</body></html>"""


def _sensible(system: str, user: str) -> str:
    """Answers from the document text by reading it, as a careful model would: units from the
    header, a range's midpoint, the fiscal period as the company states it, no quote for "no"."""
    import re

    fields = re.findall(r"^- ([a-z_]+)", user.split("Document:")[0], re.M)
    doc = user.split("<document>")[1].split("</document>")[0]
    thousands = "in thousands" in doc.lower()

    def num(pat, unit):
        m = re.search(pat, doc)
        if not m:
            return {"status": "not_stated", "value": None, "unit": None, "period": None, "quote": None}
        return {"status": "found", "value": m.group(1), "unit": unit, "period": "Q1FY2026",
                "quote": m.group(0)}  # fmt: skip

    t_or_m = "USD_thousands" if thousands else "USD_millions"
    pats = {
        "revenue": (r"(?:Total revenue\W+([\d,]+))|(?:revenue was \$([\d.]*\d) million)", t_or_m),
        "net_income": (r"(?:Net income\W+([\d,]+))|(?:net income was \$([\d.]*\d) million)", t_or_m),
        "diluted_eps": (
            r"(?:Diluted earnings per share\W+(\d+\.\d+))|(?:diluted EPS was \$(\d+\.\d+))",
            "USD",
        ),
        "cash_and_equivalents": (r"Cash and cash equivalents\W+([\d,]+)", "USD_thousands"),
        "shares_outstanding": (r"([\d,]+) shares of common stock were outstanding", "shares"),
        "largest_customer_share": (r"(\d+)% of (?:total )?revenue", "percent"),
    }
    out = {}
    for f in fields:
        if f in pats:
            pat, unit = pats[f]
            m = re.search(pat, doc)
            if m:
                v = next(g for g in m.groups() if g)
                out[f] = {
                    "status": "found",
                    "value": v,
                    "unit": unit,
                    "period": "Q1FY2026",
                    "quote": m.group(0),
                }
            else:
                out[f] = num(r"(?!x)x", None)
        elif f == "fiscal_period":
            m = re.search(r"quarterly period ended March 31, 2026", doc)
            out[f] = {"status": "found", "value": "Q1FY2026", "unit": None, "period": None,
                      "quote": m.group(0)} if m else num(r"(?!x)x", None)  # fmt: skip
        elif f == "going_concern_language":
            m = re.search(r"[^.]*substantial doubt[^.]*", doc)
            out[f] = {"status": "found", "value": "yes" if m else "no", "unit": None, "period": None,
                      "quote": m.group(0) if m else None}  # fmt: skip
        elif f == "revenue_guidance_next_period":
            m = re.search(r"\$([\d.]+) million to \$([\d.]+) million", doc)
            mid = (float(m.group(1)) + float(m.group(2))) / 2
            out[f] = {"status": "found", "value": f"${mid:g}", "unit": "USD_millions", "period": "FY2026",
                      "quote": m.group(0)}  # fmt: skip
        elif f == "guidance_revision":
            m = re.search(r"raised its full-year revenue outlook", doc)
            out[f] = {"status": "found", "value": "raised", "unit": None, "period": None, "quote": m.group(0)}
        else:
            out[f] = num(r"(?!x)x", None)
    return json.dumps({"fields": out})


def test_manual_walk_build_to_decision_with_a_sensible_model(tmp_path, monkeypatch, paid_env):
    d = _x1_build(tmp_path, monkeypatch, release=RANGE_RELEASE)
    labels = list(csv.DictReader((d / "labels.csv").open()))
    assert {r["field_id"] for r in labels} >= set(GOOD)
    ask = {r["field_id"]: r["ask"] for r in labels}
    assert (
        "midpoint" in ask["revenue_guidance_next_period"] and "FY2027" in ask["revenue_guidance_next_period"]
    )
    assert "unit percent" in ask["largest_customer_share"] and "always found" in ask["going_concern_language"]
    _audit_yes(d)
    human = {**GOOD, "revenue_guidance_next_period": ("found", "520", "USD_millions", "FY 2026")}
    _fill(d / "labels.csv", human)
    _fill(d / "relabel.csv", human)
    X1G.main(["--data", str(d)])
    gold = json.loads((d / "gold.json").read_text())
    rel = {g["field_id"]: g for g in gold["AAA-2026-05-05-release"]}
    assert rel["revenue_guidance_next_period"]["period"] == "FY2026"
    assert rel["going_concern_language"]["value"] == "no" if "going_concern_language" in rel else True
    FRZ.main(["--exp", "x1", "--data", str(d)])

    stub = Stub("anthropic", _sensible)
    monkeypatch.setattr(adapters, "TRANSPORT", stub)
    res = RUN.main(["--exp", "x1", "--data", str(d), "--adapter", "anthropic", "--model", "claude-haiku-5-5",
                    "--batch", "--month-cap-usd", "1", "--live", "--out", str(tmp_path / "out")])  # fmt: skip
    s = res["summary"]
    bad = [r for r in res["rows"] if r["outcome"] not in ("correct", "correct_abstention")]
    assert bad == [], bad
    assert "missing_batch_results" not in s
    for kind in ("numeric", "period", "qualitative", "guidance_revision"):
        assert s[kind]["accuracy_found"][0] == 1.0
    # Three companies are a screening result, never a pass.
    for g in s["by_source_and_document"].values():
        for v in g["verdicts"].values():
            assert v["overall"] in ("not_shown", "no_data")


# ------------------------------------------------------------------ 2. batches that stop part-way


class FlakyStub(Stub):
    """A batch provider whose GETs fail while ``down`` is set; ``mangle`` edits the results text."""

    def __init__(self, *a, mangle=None, **k):
        super().__init__(*a, **k)
        self.down, self.mangle = False, mangle

    def __call__(self, method, url, headers, body):
        if self.down and method == "GET":
            self.calls.append((method, url, body))
            raise TransportError(None, "connection reset")
        out = super().__call__(method, url, headers, body)
        if self.mangle and url.endswith("/b1/results"):
            out = self.mangle(out)
        return out

    @property
    def posts(self):
        return sum(1 for m, u, _ in self.calls if m == "POST")


def _x2_args(d, out, *extra):
    return ["--exp", "x2", "--data", str(d), "--adapter", "anthropic", "--model", "claude-haiku-5-5",
            "--batch", "--month-cap-usd", "10", "--live", "--out", str(out), *extra]  # fmt: skip


def _balanced(led):
    return sum(r["usd"] for r in led) == pytest.approx(
        sum(r["usd_actual"] for r in led if r.get("reconcile"))
    )


@pytest.mark.parametrize("retry_flag", [False, True])
def test_interrupted_batch_is_collected_on_rerun_without_paying_again(
    x2_data, paid_env, tmp_path, monkeypatch, retry_flag
):
    stub = FlakyStub("anthropic", _x2_answerer(x2_data))
    monkeypatch.setattr(adapters, "TRANSPORT", stub)
    orig = stub.__call__

    def after_post(method, url, headers, body):  # the line drops right after the batch is accepted
        r = orig(method, url, headers, body)
        if method == "POST":
            stub.down = True
        return r

    monkeypatch.setattr(adapters, "TRANSPORT", after_post)
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="not collected yet"):
        RUN.main(_x2_args(x2_data, out))
    state = json.loads((out / "x2_claude-haiku-5-5_batch.json").read_text())
    assert state["collected"] is False and len(state["calls"]) == 3
    led = _ledger(paid_env)
    assert len(led) == 3 and all(r["pending"] for r in led)
    stub.down = False
    res = RUN.main(_x2_args(x2_data, out, *(["--retry-uncertain"] if retry_flag else [])))
    assert stub.posts == 1  # collected the same batch; nothing submitted again
    assert res["summary"]["critical_recall_model"][0] == 1.0
    assert "missing_batch_results" not in res["summary"]
    led = _ledger(paid_env)
    assert sum(1 for r in led if r.get("reconcile")) == 3 and _balanced(led)
    assert json.loads((out / "x2_claude-haiku-5-5_batch.json").read_text())["collected"] is True
    n = len(stub.calls)
    RUN.main(_x2_args(x2_data, out))
    assert len(stub.calls) == n


def test_crash_while_collecting_keeps_answers_and_rerun_settles_once(
    x2_data, paid_env, tmp_path, monkeypatch
):
    stub = FlakyStub("anthropic", _x2_answerer(x2_data))
    monkeypatch.setattr(adapters, "TRANSPORT", stub)
    real, n = Budget.settle, {"k": 0}

    def flaky_settle(self, *a, **k):
        n["k"] += 1
        if n["k"] == 2:
            raise RuntimeError("disk full")
        return real(self, *a, **k)

    monkeypatch.setattr(Budget, "settle", flaky_settle)
    out = tmp_path / "out"
    with pytest.raises(RuntimeError, match="disk full"):
        RUN.main(_x2_args(x2_data, out))
    rec = [json.loads(x) for x in (out / "x2_claude-haiku-5-5.jsonl").read_text().splitlines()]
    assert len(rec) == 2  # written as read, before the ledger line, not after the whole loop
    monkeypatch.setattr(Budget, "settle", real)
    RUN.main(_x2_args(x2_data, out))
    assert stub.posts == 1
    rec = [json.loads(x) for x in (out / "x2_claude-haiku-5-5.jsonl").read_text().splitlines()]
    assert sorted(r["item_id"] for r in rec) == sorted({r["item_id"] for r in rec}) and len(rec) == 3
    led = _ledger(paid_env)
    assert sum(1 for r in led if r.get("reconcile")) == 3 and _balanced(led)


def test_unreadable_result_lines_do_not_stop_the_run(x2_data, paid_env, tmp_path, monkeypatch):
    def mangle(text):
        lines = text.splitlines()
        bad = json.loads(lines[1])
        bad["result"]["message"]["content"] = "not a list"
        return "\n".join(["{not json", json.dumps(bad), *lines[2:]])

    stub = FlakyStub("anthropic", _x2_answerer(x2_data), mangle=mangle)
    monkeypatch.setattr(adapters, "TRANSPORT", stub)
    out = tmp_path / "out"
    res = RUN.main(_x2_args(x2_data, out))
    missing = res["summary"]["missing_batch_results"]
    assert len(missing) == 2
    side = (out / "x2_claude-haiku-5-5_batch.json.unreadable.jsonl").read_text().splitlines()
    assert len(side) == 2
    led = _ledger(paid_env)
    assert sum(1 for r in led if r.get("reconcile")) == 1
    assert sum(1 for r in led if r.get("uncertain")) == 1  # answered but unreadable: worst case kept
    # No placeholder is recorded for a missing answer, so a later run can still collect it.
    rec = [json.loads(x) for x in (out / "x2_claude-haiku-5-5.jsonl").read_text().splitlines()]
    assert {r["item_id"] for r in rec}.isdisjoint(missing) and all(r["text"] for r in rec)


def test_budget_reloads_pending_charges(tmp_path):
    b = Budget(5, tmp_path / "l.jsonl")
    b.reserve("c1", "X2", 0.5)
    b.dispatch("c1", "X2")
    b2 = Budget(5, tmp_path / "l.jsonl")
    assert b2.is_pending("c1") and not b2.is_settled("c1")
    b2.settle("c1", "X2", {"usd": 0.1})
    b3 = Budget(5, tmp_path / "l.jsonl")
    assert b3.is_settled("c1") and not b3.is_pending("c1")
    assert b3.spent_usd == pytest.approx(0.1)


# ------------------------------------------------------------------ 6. blind X2 labelling


def test_labels_sheet_and_viewer_are_blind(x2_data):
    head = (x2_data / "labels.csv").read_text().splitlines()[0]
    assert head == "item_id,severity(0-3),category,note"
    assert all(len(x.split(",")) == 4 for x in (x2_data / "relabel.csv").read_text().splitlines())
    items = [json.loads(x) for x in (x2_data / "items.jsonl").read_text().splitlines()]
    for it in items:
        v = LABEL.blind_view(it, 1, len(items))
        assert it["text"] in v and it["item_id"] in v
        for word in ("rule", "anchor", "stream", "heldout", "dev", "source", "split"):
            assert word not in v.replace(it["text"], "").lower()


def test_label_tool_saves_each_answer_and_resumes(x2_data, tmp_path):
    p = x2_data / "labels.csv"
    with p.open("w", newline="") as fh:  # a fresh, empty sheet in the builder's order
        rows = [json.loads(x)["item_id"] for x in (x2_data / "items.jsonl").read_text().splitlines()]
        w = csv.writer(fh)
        w.writerow(["item_id", "severity(0-3)", "category", "note"])
        w.writerows([[r, "", "", ""] for r in rows])
    shown = []
    answers = iter(["7", "2", "liquidity", "", "", "q"])  # bad value, a label, a skip, then quit
    n = LABEL.label(x2_data, "labels", ask=lambda _: next(answers), show=shown.append)
    assert n == 1
    sheet = list(csv.DictReader(p.open()))
    assert sheet[0]["severity(0-3)"] == "2" and sheet[0]["category"] == "liquidity"
    assert all(not r["severity(0-3)"] for r in sheet[1:])
    answers = iter(["0", "", "", "3", "", "", "1", "", ""])
    LABEL.label(x2_data, "labels", ask=lambda _: next(answers), show=lambda s: None)
    assert [r["severity(0-3)"] for r in csv.DictReader(p.open())] == ["2", "0", "3", "1"]
    files = (
        sorted((tmp_path / "exp").glob("*.txt")) if LABEL.export(x2_data, "labels", tmp_path / "exp") else []
    )
    assert len(files) == 4 and "rule_flag" not in files[0].read_text()


def test_cause_pass_waits_for_severities_and_feeds_gold(x2_data):
    items = {
        json.loads(x)["item_id"]: json.loads(x) for x in (x2_data / "items.jsonl").read_text().splitlines()
    }
    sheet = list(csv.DictReader((x2_data / "labels.csv").open()))
    held_blank = next(r for r in sheet if items[r["item_id"]]["split"] == "heldout")
    saved = held_blank["severity(0-3)"]
    held_blank["severity(0-3)"] = ""
    with (x2_data / "labels.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(sheet[0]))
        w.writeheader()
        w.writerows(sheet)
    with pytest.raises(SystemExit, match="no severity yet"):
        LABEL.cause(x2_data, ask=lambda _: "yes", show=lambda s: None)
    held_blank["severity(0-3)"] = saved
    with (x2_data / "labels.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(sheet[0]))
        w.writeheader()
        w.writerows(sheet)
    seen = []
    assert LABEL.cause(x2_data, ask=lambda _: "yes", show=seen.append) == 1  # AAA-a1 is the anchor
    assert any("moved" in s for s in seen)
    X2G.main(["--data", str(x2_data)])
    gold = json.loads((x2_data / "gold.json").read_text())
    assert gold["AAA-a1"]["is_cause_of_move"] == "yes"
    assert gold["BBB-b1"]["is_cause_of_move"] == "n/a"
    (
        x2_data / "protocol.lock"
    ).unlink()  # the fixture sealed before the cause pass; the real order seals after
    FRZ.main(["--exp", "x2", "--data", str(x2_data)])
    res = RUN.main(["--exp", "x2", "--data", str(x2_data), "--adapter", "regex", "--out", str(x2_data / "o")])
    assert res["summary"]["n_items"] == 3


# ------------------------------------------------------------------ 7. month 1 cost


def test_month_one_is_x1_only():
    r52 = _load(ROOT / "scripts" / "p6_ai_costs_rev52.py", "rev52_costs_t")
    r51 = r52.R51
    t = r51.table()
    rows52 = r52.schedule(t)
    rows51 = r51.schedule(t)
    m1 = rows52[0]
    x1_only = t["X1"]["claude-haiku-5-5"]["typical_usd"] + t["X1"]["claude-sonnet-5-6"]["typical_usd"]
    assert m1["typical_token_usd"] == pytest.approx(x1_only, abs=0.01)
    assert "X2" not in m1["work"].split(";")[0] and m1["typical_token_usd"] < rows51[0]["typical_token_usd"]
    assert all(r["within_limit"] for r in rows52)
    total = lambda rows, k: sum(r[k] for r in rows)  # noqa: E731
    assert total(rows52, "typical_token_usd") == pytest.approx(total(rows51, "typical_token_usd"), abs=0.03)
    assert total(rows52, "upper_token_usd") == pytest.approx(total(rows51, "upper_token_usd"), abs=0.03)


# ---------------------------------------------------------------- X6: the same walk by hand


def _x6_setup(tmp_path):
    design = _load(AI / "x6" / "design.py", "rev52_x6_design")
    plan = design.assign(seed=5, per_stratum=2)
    (tmp_path / "assignment.json").write_text(json.dumps(plan))
    mk = _load(AI / "x6" / "make_summaries_and_quiz.py", "rev52_x6_make")
    mk.main(["--data", str(tmp_path), "--mock"])
    # Revision 5.4: sessions, grading and scoring need the sealed X6 materials.
    _load(AI / "freeze.py", "rev52_x6_freeze").seal_materials(tmp_path)
    return plan


class _Clock:
    """Each reading takes 20 minutes."""

    def __init__(self):
        self.t = 0.0

    def time(self):
        self.t += 600.0
        return self.t


def _session_answers(stop_after=None):
    """Answers a person would type; raises KeyboardInterrupt after `stop_after` quiz answers."""
    state = {"opens": 0, "quiz": 0}

    def ask(prompt):
        if prompt.startswith("\nOpen"):
            state["opens"] += 1
            return ""
        if prompt.startswith("Reading"):
            return ""
        if prompt.startswith("Did you already know"):
            return "n"
        if prompt.startswith("Q"):
            state["quiz"] += 1
            if stop_after is not None and state["quiz"] > stop_after:
                raise KeyboardInterrupt
            return "x" if state["quiz"] % 2 else "a wrong answer"
        if prompt.startswith("List the material risks"):
            return "a risk"
        if "probability" in prompt:
            return "seventy" if state.get("typo") is None and not state.update(typo=1) else "0.7"
        return "watch"

    return ask, state


def test_x6_interrupted_session_keeps_reading_time_and_resumes(tmp_path, monkeypatch):
    plan = _x6_setup(tmp_path)
    sess = _load(AI / "x6" / "session.py", "rev52_x6_session")
    ask, state = _session_answers(stop_after=3)
    monkeypatch.setattr(sess, "ask", ask)
    monkeypatch.setattr(sess, "time", _Clock())
    with pytest.raises(KeyboardInterrupt):
        sess.main(["--data", str(tmp_path), "--session", "1"])
    assert state["opens"] == 1
    prog = json.loads((tmp_path / "in_progress.json").read_text())
    assert len(prog["answers"]) == 3 and prog["seconds"] >= 0
    ask2, state2 = _session_answers()
    monkeypatch.setattr(sess, "ask", ask2)
    sess.main(["--data", str(tmp_path), "--session", "1"])
    first = [x for x in plan["documents"] if x["session"] == 1]
    assert state2["opens"] == len(first) - 1  # the interrupted document is not timed again
    recs = [json.loads(x) for x in (tmp_path / "answers.jsonl").read_text().splitlines()]
    assert [r["doc_id"] for r in recs] == [f"{x['ticker']}-{x['filing']}" for x in first]
    assert all(len(r["answers"]) == 10 for r in recs)
    assert all(isinstance(r["forecast_beat_prob"], float) for r in recs)  # the typo was asked again
    assert not (tmp_path / "in_progress.json").exists()


def test_x6_stray_enter_restarts_the_clock(tmp_path, monkeypatch):
    sess = _load(AI / "x6" / "session.py", "rev52_x6_session3")
    ticks = iter([0.0, 2.0, 100.0, 1300.0])
    monkeypatch.setattr(sess, "time", type("T", (), {"time": staticmethod(lambda: next(ticks))}))
    opens = []
    monkeypatch.setattr(sess, "ask", lambda p: opens.append(p) or "")
    assert sess.timed_read("doc") == 1200.0
    assert sum(p.startswith("\nOpen") for p in opens) == 2


def test_x6_grading_sheet_is_blind_and_finish_checks_before_writing(tmp_path, monkeypatch):
    plan = _x6_setup(tmp_path)
    sess = _load(AI / "x6" / "session.py", "rev52_x6_session2")
    grade = _load(AI / "x6" / "grade.py", "rev52_x6_grade")
    monkeypatch.setattr(sess, "time", _Clock())
    score = _load(AI / "x6" / "score.py", "rev52_x6_score")
    for k in sorted({x["session"] for x in plan["documents"]}):
        ask, _ = _session_answers()
        monkeypatch.setattr(sess, "ask", ask)
        sess.main(["--data", str(tmp_path), "--session", str(k)])
    n = grade.main(["--data", str(tmp_path)])
    sheet = (tmp_path / "grading_sheet.csv").read_text()
    head = sheet.splitlines()[0]
    assert "condition" not in head and "doc_id" not in head
    for x in plan["documents"]:
        assert x["ticker"] not in sheet and f"{x['ticker']}-{x['filing']}" not in sheet
    assert "summar" not in sheet.lower() and ",ai," not in sheet and "plain" not in sheet
    with pytest.raises(SystemExit, match="problems; nothing was written"):
        grade.main(["--data", str(tmp_path), "--finish"])  # every row still blank
    assert not (tmp_path / "grades.csv").exists()
    rows = list(csv.DictReader((tmp_path / "grading_sheet.csv").open()))
    for r in rows:  # grade as a person would: the key says "x"; a risk row counts names found
        r["correct"] = "1" if r["your_answer"] == r["key_answer"] else "0"
        if r["question"].startswith("Risks"):
            r["correct"] = "9"
    with (tmp_path / "grading_sheet.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with pytest.raises(SystemExit, match="more than"):
        grade.main(["--data", str(tmp_path), "--finish"])
    for r in rows:
        if r["question"].startswith("Risks"):
            r["correct"] = "1"
    with (tmp_path / "grading_sheet.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with pytest.raises(SystemExit, match="already has grades"):
        grade.main(["--data", str(tmp_path)])
    assert grade.main(["--data", str(tmp_path), "--finish"]) == n
    score.main(["--data", str(tmp_path)])  # runs end to end on the owner's grades
    g = list(csv.DictReader((tmp_path / "grades.csv").open()))
    assert {r["qid"] for r in g} >= {"Q1", "RISKS"} and {r["correct"] for r in g} <= {"0", "1"}
    # a grade removed by hand stops scoring with a list, instead of silently shrinking the count
    lines = (tmp_path / "grades.csv").read_text().splitlines()
    (tmp_path / "grades.csv").write_text("\n".join(lines[:-1]) + "\n")
    with pytest.raises(SystemExit, match="no grade"):
        score.main(["--data", str(tmp_path)])
