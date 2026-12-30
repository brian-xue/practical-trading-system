"""Revision 5.4 regression tests: one per counterexample in the review of revision 5.3, plus the
fixes the owner asked for. 23 of the 25 fail on a8f18c9 (revision 5.3). Two pass there and guard
behaviour that already held: the period check once the gold carries a period, and a partial batch
kept pending across a restart."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from pts.ai_eval.adapters import Request, Response
from pts.ai_eval.schemas import parse, x1_schema
from pts.ai_eval.scoring import (
    GoldField,
    quote_supports,
    score_field,
    summarise_x1,
    x1_verdicts,
)

ROOT = Path(__file__).resolve().parents[1]
AI = ROOT / "experiments" / "ai"


def _load(path: Path, name: str):
    sys.path.insert(0, str(path.parent))
    sys.path.insert(0, str(AI))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RUN = _load(AI / "run.py", "ai_run_rev54")

# ------------------------------------------------------------------ X1 scoring (P0.1)

DOC = "Acme sells widgets. FY2026 revenue was USD 100 million."
BASE = dict(
    status="found",
    value=100,
    unit="USD_millions",
    period="FY2026",
    quote="FY2026 revenue was USD 100 million.",
)


def _ans(**edit):
    text = json.dumps({"fields": {"revenue": {**BASE, **edit}}})
    return parse(text, x1_schema(["revenue"]))["fields"]["revenue"]


def test_required_ceiling_with_no_negatives_is_not_a_pass():
    rows = [
        dict(filing_id=str(i), kind="guidance_revision", gold_status="found", outcome="correct")
        for i in range(40)
    ]
    v = x1_verdicts(summarise_x1(rows))["guidance_revision"]
    assert v["accuracy"] == "meets" and v["hallucination"] == "no_data"
    assert v["overall"] == "not_shown"
    assert any("hallucination ceiling is unmeasured" in w for w in v["screening_reason"])


def test_xbrl_gold_without_period_never_scores_correct():
    gold = GoldField("revenue", "numeric", "found", 100_000_000, "USD", period=None, source="xbrl")
    for edit in ({}, {"period": "FY1999"}):
        assert score_field(gold, _ans(**edit), DOC)["outcome"] == "gold_invalid"
    s = summarise_x1(
        [dict(filing_id="a", kind="numeric", gold_status="found", **score_field(gold, _ans(), DOC))]
    )
    assert s["n_gold_invalid"] == 1 and x1_verdicts(s).get("numeric", {}).get("overall") in (
        None,
        "gold_invalid",
    )


def test_xbrl_period_is_enforced_once_gold_has_it():
    gold = GoldField("revenue", "numeric", "found", 100_000_000, "USD", period="FY2026", source="xbrl")
    assert score_field(gold, _ans(), DOC)["outcome"] == "correct"
    assert score_field(gold, _ans(period="FY1999"), DOC)["outcome"] == "wrong_period"


def test_quote_must_carry_the_value():
    gold = GoldField("revenue", "numeric", "found", 100_000_000, "USD", period="FY2026", source="xbrl")
    r = score_field(gold, _ans(quote="Acme sells widgets."), DOC)
    assert r["outcome"] == "unsupported" and "does not print" in r["reason"]
    # Revision 5.5: a range's midpoint carries only a guidance field, and only in guidance words.
    assert not quote_supports(gold, {**BASE, "quote": "revenue of $95 million to $105 million"})[0]
    guide = GoldField("revenue_guidance_next_period", "numeric", "found", 100_000_000, "USD", source="manual")
    assert quote_supports(guide, {**BASE, "quote": "We expect revenue of $95 million to $105 million"})[0]


def test_unit_dimension_is_checked_before_scale():
    gold = GoldField("revenue", "numeric", "found", 100_000_000, "USD", period="FY2026", source="xbrl")
    for unit in ("shares_millions", "percent", "count"):
        r = score_field(gold, _ans(unit=unit), DOC)
        assert r["outcome"] == "wrong_unit", unit
    assert score_field(gold, _ans(value=100_000, unit="USD_thousands"), DOC)["outcome"] == "correct"


def test_constant_no_on_going_concern_fails_on_recall():
    rows = []
    for i in range(48):
        g = GoldField("going_concern_language", "qualitative", "found", "yes" if i == 0 else "no")
        pred = {"status": "not_stated", "unit": None, "value": None, "period": None, "quote": None}
        doc = "Substantial doubt." if i == 0 else ""
        rows.append(dict(filing_id=str(i), kind=g.kind, gold_status=g.status, **score_field(g, pred, doc)))
    s = summarise_x1(rows)
    lab = s["qualitative"]["labels"]["going_concern_language"]
    assert (lab["tp"], lab["fn"], lab["fp"], lab["tn"]) == (0, 1, 0, 47)
    v = x1_verdicts(s)["qualitative"]
    assert v["recall:going_concern_language"] == "fails" and v["overall"] == "fails"
    assert v["hallucination_measured_on"].startswith("gold negatives")


def test_one_positive_cannot_show_recall():
    rows = []
    for i in range(48):
        lab = "yes" if i == 0 else "no"
        g = GoldField("going_concern_language", "qualitative", "found", lab)
        q = "There is substantial doubt about our ability to continue as a going concern." if i == 0 else None
        pred = {"status": "found", "unit": None, "value": lab, "period": None, "quote": q}
        rows.append(
            dict(filing_id=str(i), kind=g.kind, gold_status=g.status, **score_field(g, pred, q or ""))
        )
    v = x1_verdicts(summarise_x1(rows))["qualitative"]
    assert v["recall:going_concern_language"] == "not_shown" and v["overall"] == "not_shown"
    assert any("positive clusters; has 1" in w for w in v["screening_reason"])


def test_cut_off_repeat_has_no_eligible_pairs():
    a = [dict(item_id="A", field_id=str(i), outcome="correct", answer_key="1|USD|FY2026") for i in range(10)]
    b = [dict(r, item_id="A#r2", outcome="truncated") for r in a]
    rr = RUN.run_to_run(a, b)
    assert rr["eligible_pairs"] == 0 and rr["agreement"] is None and rr["excluded_cut_off_or_invalid"] == 10


def test_consistent_error_is_not_read_as_a_consistent_correct_answer():
    a = [
        dict(item_id="A", field_id="f1", outcome="correct", answer_key="1|USD|FY2026"),
        dict(item_id="A", field_id="f2", outcome="wrong_value", answer_key="7|USD|FY2026"),
        dict(item_id="A", field_id="f3", outcome="wrong_value", answer_key="8|USD|FY2026"),
        dict(item_id="A", field_id="f4", outcome="correct", answer_key="4|USD|FY2026"),
    ]
    b = [
        dict(a[0], item_id="A#r2"),
        dict(a[1], item_id="A#r2"),  # the same wrong answer: reproducible error
        dict(a[2], item_id="A#r2", answer_key="9|USD|FY2026"),  # wrong both times, different answers
        dict(a[3], item_id="A#r2", outcome="wrong_value", answer_key="5|USD|FY2026"),
    ]
    rr = RUN.run_to_run(a, b)
    assert rr["eligible_pairs"] == 4
    assert (rr["same_answer_correct"], rr["same_answer_error"]) == (1, 1)
    assert rr["same_outcome_different_answers"] == 1 and rr["different_outcome"] == 1
    assert rr["agreement"] == 0.5 and rr["agreement_correct"] == 0.25


def test_make_gold_gives_xbrl_fields_their_period():
    mg = _load(AI / "x1" / "make_gold.py", "x1_make_gold_rev54")
    assert mg.xbrl_period({"fy": 2026, "fp": "Q1"}) == "Q1FY2026"
    assert mg.xbrl_period({"fy": 2026, "fp": "FY"}) == "FY2026"
    assert mg.xbrl_period({"fy": None, "fp": "Q1"}) is None


# ------------------------------------------------------------------ spending controls (P0.2)

from pts.ai_eval import budget as budget_mod  # noqa: E402
from pts.ai_eval.budget import Budget, BudgetExceeded  # noqa: E402


def _rows(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def test_two_open_budgets_cannot_both_reserve_under_one_cap(tmp_path):
    path = tmp_path / "l.jsonl"
    a, b = Budget(10, path), Budget(10, path)  # both opened before either wrote
    a.reserve("w1", "X1", 6.0)
    with pytest.raises(BudgetExceeded):
        b.reserve("w2", "X1", 6.0)
    a.dispatch("w1", "X1")
    a.settle("w1", "X1", {"usd": 6.0})
    assert Budget(10, path).spent_usd == pytest.approx(6.0)


def _worker(args):
    path, i, worst = args
    b = Budget(10.0, path)
    try:
        b.reserve(f"c{i}", "X1", worst)
    except BudgetExceeded:
        return 0
    b.dispatch(f"c{i}", "X1")
    b.settle(f"c{i}", "X1", {"usd": worst})
    return 1


def test_concurrent_processes_never_pass_the_cap(tmp_path):
    import multiprocessing as mp

    path = tmp_path / "l.jsonl"
    with mp.get_context("fork").Pool(8) as pool:
        ok = sum(pool.map(_worker, [(path, i, 3.0) for i in range(24)]))
    assert ok == 3  # 3 x 3 = 9 fits under 10; a fourth would be 12
    spent = sum(r["usd"] for r in _rows(path))
    assert spent == pytest.approx(9.0) and spent <= 10.0


def test_crash_after_reserve_keeps_the_worst_case_counted(tmp_path):
    path = tmp_path / "l.jsonl"
    Budget(10, path).reserve("a", "X1", 7.0)  # the process dies here, before dispatch
    b = Budget(10, path)  # restart
    assert b.is_pending("a") and b.remaining_usd == pytest.approx(3.0)
    assert b.already_paid("a")  # no silent repeat without the owner's retry switch
    with pytest.raises(BudgetExceeded):
        b.reserve("b", "X1", 4.0)
    b.release("a", "X1", "never sent")  # the explicit release after checking nothing left
    assert Budget(10, path).remaining_usd == pytest.approx(10.0)


def test_settle_in_a_later_month_stays_in_the_month_of_its_hold(tmp_path, monkeypatch):
    path = tmp_path / "l.jsonl"
    monkeypatch.setattr(budget_mod, "_now", lambda: "2026-12-31T23:59:00Z")
    a = Budget(10, path)
    a.reserve("old", "X1", 8.0)
    a.dispatch("old", "X1")
    monkeypatch.setattr(budget_mod, "_now", lambda: "2027-01-01T00:05:00Z")
    b = Budget(10, path)
    assert b.spent_usd == 0.0 and b.remaining_usd == pytest.approx(2.0)  # December's open hold counts
    b.settle("old", "X1", {"usd": 2.0})
    assert b.spent_usd == 0.0 and b.remaining_usd == pytest.approx(10.0)  # never 16
    dec = sum(r["usd"] for r in _rows(path) if r["month"] == "2026-12")
    assert dec == pytest.approx(2.0) and all(r["month"] == "2026-12" for r in _rows(path))
    monkeypatch.setattr(budget_mod, "_now", lambda: "2026-12-31T23:59:30Z")
    assert Budget(10, path).spent_usd == pytest.approx(2.0)


def test_refund_in_a_later_month_cannot_raise_the_room_above_the_cap(tmp_path, monkeypatch):
    path = tmp_path / "l.jsonl"
    monkeypatch.setattr(budget_mod, "_now", lambda: "2026-12-31T23:59:00Z")
    a = Budget(10, path)
    a.reserve("x", "X1", 6.0)
    a.dispatch("x", "X1")
    monkeypatch.setattr(budget_mod, "_now", lambda: "2027-01-02T10:00:00Z")
    b = Budget(10, path, run_cap_usd=5)
    b.release("x", "X1", "batch errored")
    assert b.remaining_usd <= 5.0 and Budget(10, path).remaining_usd == pytest.approx(10.0)


def test_remaining_never_exceeds_the_caps_even_with_a_stray_credit(tmp_path):
    path = tmp_path / "l.jsonl"
    path.write_text(
        json.dumps({"call_id": "z", "task": "X1", "usd": -50.0, "month": budget_mod._month()}) + "\n"
    )
    assert Budget(10, path).remaining_usd == pytest.approx(10.0)
    assert Budget(10, path, run_cap_usd=4).remaining_usd == pytest.approx(4.0)


def test_partial_batch_completion_keeps_the_rest_pending_across_a_restart(tmp_path):
    path = tmp_path / "l.jsonl"
    a = Budget(10, path)
    for c in ("b1", "b2", "b3"):
        a.reserve(c, "X1", 2.0)
    for c in ("b1", "b2", "b3"):
        a.dispatch(c, "X1", {"batch": True})
    a.settle("b1", "X1", {"usd": 0.5})  # one result came back, then the run stopped
    b = Budget(10, path)
    assert not b.is_pending("b1") and b.is_pending("b2") and b.is_pending("b3")
    assert b.remaining_usd == pytest.approx(10 - 0.5 - 4.0)
    b.settle("b2", "X1", {"usd": 0.4})
    b.release("b3", "X1", "errored")
    assert Budget(10, path).spent_usd == pytest.approx(0.9)


# ------------------------------------------------------------------ X6 stages and seal (P1)


def _x6(tmp_path, stage="both"):
    design = _load(AI / "x6" / "design.py", "rev54_x6_design")
    plan = design.assign(seed=5, per_stratum=2)
    (tmp_path / "assignment.json").write_text(json.dumps(plan))
    mk = _load(AI / "x6" / "make_summaries_and_quiz.py", "rev54_x6_make")
    mk.main(["--data", str(tmp_path), "--mock", "--stage", stage])
    return plan, mk


def test_x6_summaries_and_quiz_run_as_separate_stages(tmp_path):
    plan, mk = _x6(tmp_path, "summaries")
    assert not (tmp_path / "quiz.json").exists() and any((tmp_path / "summaries").iterdir())
    mk.main(["--data", str(tmp_path), "--mock", "--stage", "quiz"])
    assert len(json.loads((tmp_path / "quiz.json").read_text())) == len(plan["documents"])


def test_x6_paid_quiz_stage_needs_no_summary_model(tmp_path, monkeypatch):
    plan, mk = _x6(tmp_path, "summaries")
    (tmp_path / "docs").mkdir()
    for x in plan["documents"]:
        (tmp_path / "docs" / f"{x['ticker']}-{x['filing']}.txt").write_text("filing text")
    seen = []
    monkeypatch.setattr(mk, "provider_adapter", lambda m, live: seen.append(m) or object())
    monkeypatch.setattr(mk, "call_record", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        mk.main(["--data", str(tmp_path), "--live", "--month-cap-usd", "1", "--stage", "quiz",
                 "--summary-model", "not-a-model"])  # fmt: skip
    assert seen == ["gpt-6.1-terra"]


def test_x6_session_grading_and_scoring_refuse_unsealed_or_changed_materials(tmp_path):
    _x6(tmp_path)
    fr = _load(AI / "freeze.py", "rev54_freeze")
    sess = _load(AI / "x6" / "session.py", "rev54_x6_session")
    grade = _load(AI / "x6" / "grade.py", "rev54_x6_grade")
    score = _load(AI / "x6" / "score.py", "rev54_x6_score")
    for main, args in ((sess.main, ["--session", "1"]), (grade.main, []), (score.main, [])):
        with pytest.raises(SystemExit, match="not sealed"):
            main(["--data", str(tmp_path), *args])
    fr.seal_materials(tmp_path)
    assert fr.verify_materials(tmp_path) == []
    with pytest.raises(SystemExit, match="never overwritten"):
        fr.seal_materials(tmp_path)
    q = json.loads((tmp_path / "quiz.json").read_text())
    first = next(iter(q))
    q[first]["questions"][0]["answer"] = "edited after sealing"
    (tmp_path / "quiz.json").write_text(json.dumps(q))
    assert fr.verify_materials(tmp_path) == ["quiz.json"]
    with pytest.raises(SystemExit, match="changed since sealing"):
        sess.main(["--data", str(tmp_path), "--session", "1"])


# ---------------------------------------------------------------- replay binding (P1)


def test_stale_replay_is_refused(tmp_path):
    from pts.ai_eval.adapters import StaleRecord
    from pts.ai_eval.runner import call_record, recorded

    class Echo:
        model = "echo"

        def call(self, req, budget=None):
            return Response(req.user, 0, 0)

    fp = tmp_path / "rec.jsonl"
    with fp.open("a") as h:
        assert (
            call_record(Request("X1", "same", "sys", "version A"), Echo(), None, {}, h)["text"] == "version A"
        )
    for changed in (
        Request("X1", "same", "sys", "version B"),  # another document
        Request("X1", "same", "other system prompt", "version A"),  # another prompt
    ):
        with fp.open("a") as h, pytest.raises(StaleRecord):
            call_record(changed, Echo(), None, recorded(fp), h)

    class Other(Echo):
        model = "other-model"

    with fp.open("a") as h, pytest.raises(StaleRecord):
        call_record(Request("X1", "same", "sys", "version A"), Other(), None, recorded(fp), h)

    class Medium(Echo):
        effort = "medium"

    with fp.open("a") as h, pytest.raises(StaleRecord):
        call_record(Request("X1", "same", "sys", "version A"), Medium(), None, recorded(fp), h)
    # the same request replays without a call; a resend at a larger cap is the same question
    with fp.open("a") as h:
        again = call_record(
            Request("X1", "same", "sys", "version A", max_out=8000), Echo(), None, recorded(fp), h
        )
    assert again["text"] == "version A"


def test_recorded_adapter_checks_binding(tmp_path):
    from pts.ai_eval.adapters import RecordedAdapter, StaleRecord, binding_for

    req = Request("X1", "f1", "sys", "doc v1")
    p = tmp_path / "out.jsonl"
    p.write_text(
        json.dumps({"item_id": "f1", "text": "ok", "binding": binding_for("m", req, "low"), "effort": "low"})
        + "\n"
    )
    assert RecordedAdapter(str(p), "m").call(req).text == "ok"
    with pytest.raises(StaleRecord):
        RecordedAdapter(str(p), "m").call(Request("X1", "f1", "sys", "doc v2"))
    with pytest.raises(StaleRecord):
        RecordedAdapter(str(p), "other").call(req)
    with pytest.raises(StaleRecord):
        RecordedAdapter(str(p), "m", effort="high").call(req)
    q = tmp_path / "old.jsonl"
    q.write_text(json.dumps({"item_id": "f1", "text": "old"}) + "\n")
    with pytest.raises(StaleRecord):
        RecordedAdapter(str(q), "m").call(req)
    assert RecordedAdapter(str(q), "m", allow_unbound=True).call(req).text == "old"


# ---------------------------------------------------------------- X2 incremental value (P1)


def _x2_rows(overlap: bool):
    rows = []
    for i in range(100):
        model = i < 6 or (6 <= i < 26 if overlap else 26 <= i < 46)
        rule = i < 3 or 6 <= i < 26
        rows.append(
            dict(
                item_id=str(i),
                day=str(i % 20),
                gold_severity=3 if i < 6 else 0,
                rule_flag=rule,
                pred_severity=2 if model else 0,
            )
        )
    return rows


def test_x2_counts_flags_beyond_the_rule():
    from pts.ai_eval.scoring import summarise_x2

    same = summarise_x2(_x2_rows(True))
    new = summarise_x2(_x2_rows(False))
    # equal own flag volume (26 per 100), different overlap with the rule (the reviewer's case)
    assert same["flags_per_100_items"] == new["flags_per_100_items"] == 26
    assert same["extra_flags_per_100_items"] == 3 and new["extra_flags_per_100_items"] == 23
    assert same["critical_missed_by_rules_caught_by_model"] == 3
    assert same["incremental_critical_recall"] == 1.0
    assert same["critical_caught_rules_or_model"] == 6


def test_x2_decision_rules():
    from pts.ai_eval.scoring import summarise_x2, x2_decision

    good, noisy = summarise_x2(_x2_rows(True)), summarise_x2(_x2_rows(False))
    assert x2_decision({"cheap": good}, ["cheap"])["decision"] == "add"
    # 23 extra flags per 100: fails the add rule and the "more than 10" abandon rule
    d = x2_decision({"cheap": noisy}, ["cheap"])
    assert d["decision"] == "abandon" and "extra flags" in d["reasons"][0]

    def fake(inc, miss, extra, union, complete=True):
        return {
            "critical_missed_by_rules_caught_by_model": inc,
            "critical_missed_by_rules": miss,
            "extra_flags_per_100_items": extra,
            "critical_caught_rules_or_model": union,
            "complete": complete,
        }

    # within one event: keep the cheaper; two more: escalate
    d = x2_decision({"a": fake(3, 10, 2, 20), "b": fake(4, 10, 2, 21)}, ["a", "b"])
    assert (d["decision"], d["model"]) == ("add", "a")
    d = x2_decision({"a": fake(3, 10, 2, 20), "b": fake(5, 10, 2, 22)}, ["a", "b"])
    assert (d["decision"], d["model"]) == ("add", "b")
    # 3 of 20 misses is 15% (< 25%): no add; 3 >= 2 and 4 extra per 100: no abandon either
    assert x2_decision({"a": fake(3, 20, 4, 20)}, ["a"])["decision"] == "keep_rule_only"
    assert x2_decision({"a": fake(1, 20, 1, 20)}, ["a"])["decision"] == "abandon"
    assert x2_decision({"a": fake(5, 10, 1, 20, complete=False)}, ["a"])["decision"] == "incomplete"


def test_x2_decide_script(tmp_path):
    from pts.ai_eval.scoring import summarise_x2

    mod = _load(AI / "x2" / "decide.py", "rev54_x2_decide")
    f1 = tmp_path / "x2_mock-perfect_claude-haiku-5-5.summary.json"
    f2 = tmp_path / "x2_anthropic_claude-sonnet-5-6.summary.json"
    f1.write_text(json.dumps(summarise_x2(_x2_rows(True))))
    f2.write_text(json.dumps(summarise_x2(_x2_rows(True))))
    res = mod.main([str(f2), str(f1), "--out", str(tmp_path / "d.json")])
    assert res["cost_order"] == ["claude-haiku-5-5", "claude-sonnet-5-6"]
    assert (res["decision"], res["model"]) == ("add", "claude-haiku-5-5")
