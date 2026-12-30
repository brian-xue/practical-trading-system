# ruff: noqa: F811  (pytest fixtures imported from test_ai_eval_e2e)
"""Revision 5.3 checks (2026-12-30). Each test here fails on revision 5.2 (dc47294):

1. Truncation: the answer cap covers thinking, and revision 5.2's X1 cap of 1,500 left little room
   for it; a cut-off answer scored every field as schema_failure (so the verdict read "fails"), the
   stop value was not kept with the answer, and nothing could resend just the cut-off items.
2. The "fails" rule: PROTOCOL.md said the point estimate on the wrong side fails; the code needed
   the whole interval on the wrong side (45 of 48 against 0.98 read not_shown).
3. guidance_revision: the summary could not say that a pass is impossible at X1's size (the 2%
   ceiling needs 149 releases without guidance; the 0.90 floor needs 29 with it).

Nothing reaches a network; API keys are dummy strings."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from test_ai_eval_e2e import (  # noqa: F401  (fixtures)
    RUN,
    _ledger,
    _x2_answerer,
    paid_env,
    x2_data,
)
from test_ai_eval_rev52 import FlakyStub, _balanced, _rows, _x2_args

from pts.ai_eval import adapters
from pts.ai_eval.adapters import (
    CAPS,
    MockAdapter,
    Request,
    call_id_for,
    is_truncated,
)
from pts.ai_eval.budget import Budget
from pts.ai_eval.runner import (
    load_prompt,
    prefill_batch,
    recorded,
    resend_truncated,
    run_x1,
    x1_request,
    x2_request,
)
from pts.ai_eval.scoring import GoldField, summarise_x1, summarise_x2, x1_verdicts

ROOT = Path(__file__).resolve().parents[1]
AI = ROOT / "experiments" / "ai"
DOCS = ROOT / "docs" / "phase6_7"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


DOC = "Total revenues were $1,234.5 million for the quarter. Net income was $100.0 million."
GOLD = [
    GoldField("revenue", "numeric", "found", 1234.5, "USD_millions", "Q1FY2026"),
    GoldField("net_income", "numeric", "found", 100.0, "USD_millions", "Q1FY2026"),
]
GOOD = json.dumps(
    {
        "fields": {
            "revenue": {
                "status": "found",
                "value": "1234.5",
                "unit": "USD_millions",
                "period": "Q1FY2026",
                "quote": "Total revenues were $1,234.5 million",
            },
            "net_income": {
                "status": "found",
                "value": "100.0",
                "unit": "USD_millions",
                "period": "Q1FY2026",
                "quote": "Net income was $100.0 million",
            },
        }
    }
)
CUT = GOOD[:90]  # what a cap leaves: JSON broken off mid-field


def _sys_tmpl(exp="x1"):
    return load_prompt(exp, "system.txt"), load_prompt(exp, "user.txt")


# ------------------------------------------------------------------ 1. truncation


def test_caps_leave_room_for_thinking():
    s, t = _sys_tmpl()
    r = x1_request("a", DOC, ["revenue"], system=s, template=t)
    assert r.max_out == CAPS["X1"] >= 4000  # revision 5.2: 1,500, about the answer alone
    s2, t2 = _sys_tmpl("x2")
    assert x2_request({"item_id": "i", "text": "x"}, system=s2, template=t2).max_out == CAPS["X2"] >= 1000
    assert CAPS["X6_summary"] >= 3000 and CAPS["X6_quiz"] >= 6000
    # the longest expected answers (X1 about 1,200 tokens, X6 quiz about 2,500) use under half the cap
    assert CAPS["X1"] >= 3 * 1200 and CAPS["X6_quiz"] >= 2 * 2500


def test_truncation_stop_values_of_all_three_providers():
    a = adapters.AnthropicAdapter.parse(
        {"stop_reason": "max_tokens", "content": [], "usage": {"input_tokens": 1, "output_tokens": 1}}
    )
    o = adapters.OpenAIAdapter.parse(
        {
            "status": "incomplete",
            "incomplete_details": {"reason": "max_output_tokens"},
            "output": [],
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
    )
    g = adapters.GeminiAdapter.parse(
        {
            "candidates": [{"content": {"parts": []}, "finishReason": "MAX_TOKENS"}],
            "usageMetadata": {"promptTokenCount": 1},
        }
    )
    assert all(is_truncated(x[5]) for x in (a, o, g))
    assert not any(is_truncated(s) for s in ("end_turn", "completed", "STOP", None, "refusal"))


def _cut_mock(cut_ids, seen=None):
    def responder(req):
        if seen is not None:
            seen.append((req.item_id, req.max_out, req.attempt))
        if req.item_id in cut_ids and req.attempt == 1:
            return CUT, "max_tokens"
        return GOOD

    return MockAdapter(responder, as_model="claude-haiku-5-5")


def test_cut_off_answer_is_not_scored_as_a_model_failure(tmp_path):
    s, t = _sys_tmpl()
    filings = [(f"c{i}-periodic", DOC, GOLD) for i in range(4)]
    out = tmp_path / "x1.jsonl"
    res = run_x1(filings, _cut_mock({"c0-periodic"}), None, out, system=s, template=t)
    cut_rows = [r for r in res["rows"] if r["item_id"] == "c0-periodic"]
    assert {r["outcome"] for r in cut_rows} == {"truncated"}  # 5.2: schema_failure
    num = res["summary"]["numeric"]
    assert num["schema_failure_rate"] == 0.0 and num["n_truncated_fields"] == 2
    assert num["accuracy_found"][0] == 1.0  # the three complete answers, all right
    assert res["summary"]["truncated_items"] == ["c0-periodic"]
    v = res["summary"]["by_source_and_document"]["manual/periodic"]["verdicts"]["numeric"]
    assert v["overall"] == "incomplete"  # never "fails" because of the cap
    rec = recorded(out)["c0-periodic"]
    assert rec["stop"] == "max_tokens" and rec["max_out"] == CAPS["X1"] and rec["attempt"] == 1


def test_resend_is_capped_doubles_the_cap_and_later_answer_wins(tmp_path):
    s, t = _sys_tmpl()
    filings = [(f"c{i}-periodic", DOC, GOLD) for i in range(4)]
    reqs = [x1_request(f[0], DOC, [g.field_id for g in GOLD], system=s, template=t) for f in filings]
    out = tmp_path / "x1.jsonl"
    seen = []
    mock = _cut_mock({"c0-periodic", "c1-periodic"}, seen)
    run_x1(filings, mock, None, out, system=s, template=t)
    n = len(seen)
    r = resend_truncated(reqs, mock, None, out, max_items=1)  # two qualify: nothing is sent
    assert r["sent"] == [] and "more than max_items=1" in r["refused"] and len(seen) == n
    r = resend_truncated(reqs, mock, None, out, max_items=2)
    assert sorted(x["item_id"] for x in r["sent"]) == ["c0-periodic", "c1-periodic"]
    assert all(x["max_out"] == 2 * CAPS["X1"] and x["attempt"] == 2 for x in r["sent"])
    assert len(seen) == n + 2  # only the cut-off items went out
    res = run_x1(filings, mock, None, out, system=s, template=t)
    assert len(seen) == n + 2  # scored from the recording
    assert res["summary"]["truncated_items"] == []
    assert res["summary"]["by_source_and_document"]["manual/periodic"]["verdicts"]["numeric"]["overall"] in {
        "not_shown",
        "passes",
    }
    assert resend_truncated(reqs, mock, None, out, max_items=5)["sent"] == []  # nothing left to resend


def test_resend_stops_after_two_attempts_and_has_a_new_call_id(tmp_path):
    s, t = _sys_tmpl()
    req = x1_request("c0-periodic", DOC, ["revenue", "net_income"], system=s, template=t)
    always_cut = MockAdapter(lambda r: (CUT, "max_tokens"), as_model="claude-haiku-5-5")
    out = tmp_path / "x1.jsonl"
    run_x1([("c0-periodic", DOC, GOLD)], always_cut, None, out, system=s, template=t)
    caps = [
        resend_truncated([req], always_cut, None, out, max_items=1)["sent"][0]["max_out"] for _ in range(2)
    ]
    assert caps == [8000, 16000]
    last = resend_truncated([req], always_cut, None, out, max_items=1)
    assert last["sent"] == [] and "already resent 2 times" in last["left"]["c0-periodic"]
    from dataclasses import replace

    ids = {call_id_for("claude-haiku-5-5", replace(req, attempt=k)) for k in (1, 2, 3)}
    assert len(ids) == 3 and call_id_for("claude-haiku-5-5", req) == adapters._call_id(
        "claude-haiku-5-5", req
    )


def test_resend_goes_through_the_budget(tmp_path):
    s, t = _sys_tmpl()
    req = x1_request("c0-periodic", DOC, ["revenue", "net_income"], system=s, template=t)
    out = tmp_path / "x1.jsonl"
    budget = Budget(cap_usd=1.0, log_path=tmp_path / "ledger.jsonl")
    mock = _cut_mock({"c0-periodic"})
    run_x1([("c0-periodic", DOC, GOLD)], mock, budget, out, system=s, template=t)
    resend_truncated([req], mock, budget, out, max_items=1)
    items = [json.loads(x).get("item") for x in (tmp_path / "ledger.jsonl").read_text().splitlines()]
    assert items.count("c0-periodic") >= 2  # the resend is on the ledger as its own call


class _CutBatch:
    """Stand-in batch runner: hands every answer to the sink, cut off for the named items."""

    def __init__(self, cut):
        self.cut = cut

    def open_state(self, p):
        return None

    def run(self, reqs, budget, state_path, sink=None):
        for r in reqs:
            stop = "max_tokens" if r.item_id in self.cut else "end_turn"
            sink(r.item_id, adapters.Response(CUT if stop == "max_tokens" else GOOD, 1, 1, stop=stop))


def test_batch_records_keep_the_stop_value(tmp_path):
    s, t = _sys_tmpl()
    filings = [(f"c{i}-periodic", DOC, GOLD) for i in range(3)]
    reqs = [
        x1_request(f[0], DOC, [g.field_id for g in GOLD], system=s, template=t, batch=True) for f in filings
    ]
    out = tmp_path / "x1.jsonl"
    prefill_batch(reqs, _CutBatch({"c2-periodic"}), None, out, tmp_path / "state.json")
    rec = recorded(out)
    assert rec["c2-periodic"]["stop"] == "max_tokens" and rec["c0-periodic"]["stop"] == "end_turn"
    assert rec["c2-periodic"]["max_out"] == CAPS["X1"]

    class Replay:
        records = False

        def call(self, req, budget=None):
            raise AssertionError("nothing should be called")

    res = run_x1(filings, Replay(), None, out, system=s, template=t)
    assert res["summary"]["truncated_items"] == ["c2-periodic"]


def test_x2_cut_off_items_are_listed_not_scored(tmp_path):
    rows = [
        {
            "item_id": "a",
            "day": "d1",
            "gold_severity": 3,
            "rule_flag": False,
            "pred_severity": None,
            "truncated": True,
        },
        {"item_id": "b", "day": "d2", "gold_severity": 3, "rule_flag": False, "pred_severity": 3},
        {"item_id": "c", "day": "d3", "gold_severity": 0, "rule_flag": False, "pred_severity": 0},
    ]
    s = summarise_x2(rows)
    assert s["n_items"] == 2 and s["schema_failure_rate"] == 0.0
    assert s["critical_recall_model"][0] == 1.0 and s["truncated_items"] == ["a"] and s["complete"] is False


def test_x2_batch_cut_off_then_resend_end_to_end(x2_data, paid_env, tmp_path, monkeypatch):
    def cut_first(text):  # the provider stops the first answer at the cap
        lines = text.splitlines()
        r = json.loads(lines[0])
        m = r["result"]["message"]
        m["stop_reason"] = "max_tokens"
        m["content"][0]["text"] = m["content"][0]["text"][:12]
        lines[0] = json.dumps(r)
        return "\n".join(lines)

    stub = FlakyStub("anthropic", _x2_answerer(x2_data), mangle=cut_first)
    monkeypatch.setattr(adapters, "TRANSPORT", stub)
    out = tmp_path / "out"
    res = RUN.main(_x2_args(x2_data, out))
    assert res["summary"]["n_truncated_items"] == 1 and res["summary"]["complete"] is False
    assert res["summary"]["schema_failure_rate"] == 0.0
    cut = res["summary"]["truncated_items"][0]
    args = ["--exp", "x2", "--data", str(x2_data), "--adapter", "anthropic", "--model", "claude-haiku-5-5",
            "--month-cap-usd", "10", "--live", "--out", str(out)]  # fmt: skip
    n = len(stub.calls)
    res = RUN.main([*args, "--resend-truncated", "3"])
    posts = [c for c in stub.calls[n:] if c[1].endswith("/v1/messages")]
    assert len(posts) == 1 and posts[0][2]["max_tokens"] == 2 * CAPS["X2"]
    assert res["summary"]["complete"] is True and res["summary"]["critical_recall_model"][0] == 1.0
    rec = recorded(out / "x2_claude-haiku-5-5.jsonl")[cut]
    assert rec["attempt"] == 2 and rec["stop"] == "end_turn"
    assert _balanced(_ledger(paid_env))


# ------------------------------------------------------------------ 2. one "fails" rule


@pytest.mark.parametrize(
    "n_right,n,kind,expected",
    [(45, 48, "numeric", "fails"), (42, 48, "guidance_revision", "fails"), (48, 48, "numeric", "not_shown")],
)
def test_point_estimate_below_the_floor_fails(n_right, n, kind, expected):
    v = x1_verdicts(summarise_x1(_rows(n, kind=kind, wrong=n - n_right, absent=0)))[kind]
    assert v["accuracy"] == expected  # 5.2: not_shown for the first two


def test_point_estimate_above_the_ceiling_fails():
    v = x1_verdicts(summarise_x1(_rows(40, absent_hall=1)))["numeric"]
    assert v["hallucination"] == "fails"  # 1 of 40 = 2.5% > 2%; 5.2: not_shown
    v = x1_verdicts(summarise_x1(_rows(160)))["numeric"]
    assert v["hallucination"] == "meets" and v["overall"] == "passes"


def test_protocol_and_checklist_state_the_same_rule():
    p = " ".join((AI / "x1" / "PROTOCOL.md").read_text().split())
    rules = p.split("## Decision rules")[1].split("## Cost")[0]
    assert "`fails` when the point estimate is on the wrong side" in rules and "whole interval" not in rules
    ck = (DOCS / "EXECUTION_CHECKLIST_REV5_3.md").read_text()
    assert "point estimate" in ck


# ------------------------------------------------------------------ 3. guidance_revision


def test_guidance_revision_is_screening_only_at_x1_size():
    rows = _rows(30, kind="guidance_revision", absent=0)
    rows += [
        {
            "filing_id": f"n{i}",
            "kind": "guidance_revision",
            "gold_status": "not_stated",
            "outcome": "correct_abstention",
        }
        for i in range(10)
    ]
    v = x1_verdicts(summarise_x1(rows))["guidance_revision"]
    assert v["overall"] == "not_shown" and v["decidable"] == "screening_only"
    assert v["n_found_clusters"] == 30 and v["n_absent_clusters"] == 10
    assert any("149" in w for w in v["screening_reason"])
    few = x1_verdicts(summarise_x1(_rows(28, kind="guidance_revision", absent=0)))["guidance_revision"]
    assert few["decidable"] == "screening_only" and any("29" in w for w in few["screening_reason"])
    bad = rows[:]
    bad[-1] = {**bad[-1], "outcome": "hallucination"}  # 1 of 10 invented: a decidable fail
    assert x1_verdicts(summarise_x1(bad))["guidance_revision"]["overall"] == "fails"
    q = x1_verdicts(summarise_x1(_rows(30, kind="qualitative", absent=0)))["qualitative"]
    # Revision 5.4 (review of 5.3): with no clusters to measure the hallucination ceiling, a kind
    # is not_shown, never passes (5.3 read 30 correct and 0 absent as a pass).
    assert q["overall"] == "not_shown" and q["hallucination"] == "no_data"
    assert any("unmeasured" in w for w in q["screening_reason"])


def test_protocol_no_longer_says_guidance_is_decided_on_x1_alone():
    p = " ".join((AI / "x1" / "PROTOCOL.md").read_text().split())
    rules = p.split("## Decision rules")[1].split("## Cost")[0]
    assert "Guidance and qualitative fields can be decided on X1 alone" not in rules
    assert "guidance_revision: `screening_only`" in rules
    assert "screening" in p and "149" in p and "29" in p


# ------------------------------------------------------------------ 4. costs and the owner's checklist


def test_restated_costs_fit_the_monthly_limit_with_thinking_caps():
    c = _load(ROOT / "scripts" / "p6_ai_costs_rev53.py", "rev53_costs_t")
    t = c.table()
    rows = c.schedule(t)
    assert all(r["within_limit"] for r in rows)
    assert rows[0]["work"].startswith("X1 only")
    saved = json.loads((DOCS / "results" / "p6_ai_costs_rev53.json").read_text())
    assert saved["caps"] == CAPS and saved["schedule"] == rows
    # typical output now counts thinking: above revision 5.2's month 1
    assert rows[0]["typical_token_usd"] > 2.04


def test_checklist_says_who_builds_and_labels_and_that_month_one_is_provisional():
    ck = (DOCS / "EXECUTION_CHECKLIST_REV5_3.md").read_text()
    assert "on his Mac" in ck and "provisional" in ck and "--resend-truncated" in ck


def test_x6_cut_off_summary_is_never_used(tmp_path, monkeypatch, paid_env):
    mk = _load(AI / "x6" / "make_summaries_and_quiz.py", "rev53_x6_make")
    d = tmp_path / "x6"
    (d / "docs").mkdir(parents=True)
    (d / "docs" / "AAA-q.txt").write_text("text")
    (d / "assignment.json").write_text(
        json.dumps({"documents": [{"ticker": "AAA", "filing": "q", "condition": "ai"}]})
    )

    class Cut:
        model = "claude-sonnet-5-6"

        def call(self, req, budget=None):
            return adapters.Response('{"summary": "par', 1, 1, stop="max_tokens")

    monkeypatch.setattr(mk, "provider_adapter", lambda m, live: Cut())
    with pytest.raises(SystemExit, match="cut off"):
        mk.main(["--data", str(d), "--live", "--month-cap-usd", "5"])
    assert not (d / "summaries" / "AAA-q.txt").exists()


def test_request_attempt_survives_batch_rebuild():
    r = Request("X1", "a", "s", "u", 4000, attempt=2)
    from dataclasses import replace

    assert replace(r, batch=True).attempt == 2
