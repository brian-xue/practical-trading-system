"""Offline tests for the X1/X2/X6 experiment harness. Nothing here calls a provider."""

from __future__ import annotations

import importlib.util
import json
import math
import random
import sys
from pathlib import Path

import pytest

from pts.ai_eval import adapters, prices
from pts.ai_eval.adapters import AnthropicAdapter, LiveCallRefused, MockAdapter, RecordedAdapter, Request
from pts.ai_eval.baselines import regex_x1
from pts.ai_eval.budget import Budget, BudgetExceeded
from pts.ai_eval.runner import load_prompt, run_x1, run_x2
from pts.ai_eval.schemas import X2_SCHEMA, SchemaError, parse, x1_schema
from pts.ai_eval.scoring import GoldField, cluster_bootstrap, score_field, summarise_x1, summarise_x2
from pts.ai_eval.synthetic import X1_FIELDS, rule_flag, x1_filing, x2_items

ROOT = Path(__file__).resolve().parents[1]


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(path.parent))
    return mod


# ---------------------------------------------------------------- budget


def test_budget_refuses_a_call_that_could_pass_the_cap(tmp_path):
    b = Budget(1.00, tmp_path / "log.jsonl")
    b.reserve("a", "X1", 0.60)
    with pytest.raises(BudgetExceeded):
        b.reserve("b", "X1", 0.50)  # 0.60 reserved + 0.50 > 1.00
    b.settle("a", "X1", {"usd": 0.20})
    b.reserve("b", "X1", 0.50)  # now 0.20 spent + 0.50 fits
    assert math.isclose(b.remaining_usd, 0.30)


def test_budget_per_task_cap(tmp_path):
    b = Budget(10.0, tmp_path / "log.jsonl", per_task_cap_usd={"X2": 0.5})
    b.reserve("a", "X2", 0.4)
    b.settle("a", "X2", {"usd": 0.4})
    with pytest.raises(BudgetExceeded):
        b.reserve("b", "X2", 0.2)
    b.reserve("c", "X1", 5.0)  # other tasks are unaffected


def test_budget_rebuilds_spend_from_its_log(tmp_path):
    log = tmp_path / "log.jsonl"
    b = Budget(1.0, log)
    b.reserve("a", "X1", 0.3)
    b.settle("a", "X1", {"usd": 0.3, "model": "m"})
    b2 = Budget(1.0, log)  # a restarted run cannot forget what it spent
    assert math.isclose(b2.spent_usd, 0.3) and math.isclose(b2.by_task["X1"], 0.3)
    lines = [json.loads(x) for x in log.read_text().splitlines()]
    # Revision 5.4: the reservation is on the ledger first (pending), then the reconcile line.
    assert lines[0]["pending"] and lines[0]["usd"] == 0.3
    assert {"ts", "month", "call_id", "task", "usd", "model"} <= set(lines[-1])


def test_budget_release_drops_reservation(tmp_path):
    b = Budget(1.0, tmp_path / "l.jsonl")
    b.reserve("a", "X1", 0.9)
    b.release("a")
    assert math.isclose(b.remaining_usd, 1.0)


def test_negative_cap_rejected(tmp_path):
    with pytest.raises(ValueError):
        Budget(-1, tmp_path / "l.jsonl")


# ---------------------------------------------------------------- adapters


def _req():
    return Request("X1", "f1", "sys", "user text " * 100, max_out=500)


def test_live_adapter_refuses_without_every_switch(tmp_path, monkeypatch):
    monkeypatch.delenv("PTS_AI_EVAL_ALLOW_PAID", raising=False)
    b = Budget(5.0, tmp_path / "l.jsonl")
    with pytest.raises(LiveCallRefused):
        AnthropicAdapter("claude-haiku-5-5", live=False).call(_req(), b)
    with pytest.raises(LiveCallRefused):
        AnthropicAdapter("claude-haiku-5-5", live=True).call(_req(), b)  # env switch missing
    monkeypatch.setenv("PTS_AI_EVAL_ALLOW_PAID", "1")
    with pytest.raises(LiveCallRefused):
        AnthropicAdapter("claude-haiku-5-5", live=True).call(_req(), None)  # no budget
    # With every switch on but a cap too small, the budget refuses before any SDK import.
    with pytest.raises(BudgetExceeded):
        AnthropicAdapter("claude-opus-5-6", live=True).call(_req(), Budget(0.0, tmp_path / "z.jsonl"))
    assert not (tmp_path / "z.jsonl").exists()


def test_guard_reserves_worst_case(tmp_path, monkeypatch):
    monkeypatch.setenv("PTS_AI_EVAL_ALLOW_PAID", "1")
    b = Budget(5.0, tmp_path / "l.jsonl")
    cid = adapters._guard("claude-sonnet-5-6", _req(), b, live=True)
    req = _req()
    worst = prices.worst_case_cost(
        "claude-sonnet-5-6", adapters.approx_tokens(req.system + req.user) * 2, 500
    )
    assert math.isclose(b._reserved[cid], worst)


def test_mock_spends_nothing_but_logs_would_cost(tmp_path):
    b = Budget(0.0, tmp_path / "l.jsonl")
    r = MockAdapter(lambda req: "{}", as_model="claude-sonnet-5-6").call(_req(), b)
    assert r.usd == 0.0 and b.spent_usd == 0.0
    rec = json.loads((tmp_path / "l.jsonl").read_text())
    assert rec["usd"] == 0.0 and rec["would_cost_usd"] > 0


def test_recorded_adapter_replays(tmp_path):
    p = tmp_path / "out.jsonl"
    p.write_text(json.dumps({"item_id": "f1", "text": "hello", "model": "m"}) + "\n")
    # revision 5.4: a line saved without a binding replays only on request
    assert RecordedAdapter(str(p), "m", allow_unbound=True).call(_req()).text == "hello"


# ---------------------------------------------------------------- prices


def test_prices_match_cost_script():
    costs = _load(ROOT / "scripts" / "p6_ai_costs_rev5.py", "p6_ai_costs_rev5_t")
    for name, p in prices.PRICES.items():
        if name == "mock":
            continue
        m = costs.MODELS[name]
        assert (p.p_in, p.p_out, p.p_cache_read) == (m.p_in, m.p_out, m.p_cache_read), name


def test_call_cost_batch_and_cache():
    full = prices.call_cost("claude-sonnet-5-6", 1_000_000, 0)
    assert math.isclose(full, 2.0)
    assert math.isclose(prices.call_cost("claude-sonnet-5-6", 1_000_000, 0, batch=True), 1.0)
    assert math.isclose(prices.call_cost("claude-sonnet-5-6", 0, 0, cache_read=1_000_000), 0.10)
    assert math.isclose(prices.call_cost("claude-sonnet-5-6", 0, 0, cache_write=1_000_000), 2.5)


# ---------------------------------------------------------------- schemas and scoring


def test_parse_strips_fence_and_validates():
    ok = parse('```json\n{"severity": 2, "category": "x", "reason": "r", "quote": "q"}\n```', X2_SCHEMA)
    assert ok["severity"] == 2
    with pytest.raises(SchemaError):
        parse('{"severity": 7, "category": "x", "reason": "r", "quote": "q"}', X2_SCHEMA)
    with pytest.raises(SchemaError):
        parse("not json", X2_SCHEMA)
    with pytest.raises(SchemaError):
        parse('{"fields": {}}', x1_schema(["revenue"]))


DOC = "Total revenue was $1,234 million for the three months ended March 31, 2026."


@pytest.mark.parametrize(
    "pred,outcome",
    [
        (
            {
                "status": "found",
                "value": 1234,
                "unit": "USD_millions",
                "period": "Q1 2026",
                "quote": "Total revenue was $1,234 million",
            },
            "correct",
        ),
        (
            {
                "status": "found",
                "value": 1234000,
                "unit": "USD_thousands",
                "period": "Q1 2026",
                "quote": "Total revenue was $1,234 million",
            },
            "correct",
        ),
        (
            {
                "status": "found",
                "value": 1234,
                "unit": "USD_thousands",
                "period": "Q1 2026",
                "quote": "Total revenue",
            },
            "wrong_unit",
        ),
        (
            {
                "status": "found",
                "value": 1300,
                "unit": "USD_millions",
                "period": "Q1 2026",
                "quote": "Total revenue",
            },
            "wrong_value",
        ),
        (
            {
                "status": "found",
                "value": 1234,
                "unit": "USD_millions",
                "period": "Q1 2025",
                "quote": "Total revenue",
            },
            "wrong_period",
        ),
        (
            {
                "status": "found",
                "value": 1234,
                "unit": "USD_millions",
                "period": "Q1 2026",
                "quote": "made up words",
            },
            "unsupported",
        ),
        (
            {"status": "not_stated", "value": None, "unit": None, "period": None, "quote": None},
            "false_abstention",
        ),
        (None, "schema_failure"),
    ],
)
def test_score_numeric_outcomes(pred, outcome):
    g = GoldField("revenue", "numeric", "found", 1234, "USD_millions", "Q1 2026")
    assert score_field(g, pred, DOC)["outcome"] == outcome


def test_score_absent_field():
    g = GoldField("customer_share", "numeric", "not_stated")
    hall = {"status": "found", "value": 12, "unit": "percent", "period": None, "quote": "x"}
    assert score_field(g, hall, DOC)["outcome"] == "hallucination"
    absn = {"status": "not_stated", "value": None, "unit": None, "period": None, "quote": None}
    assert score_field(g, absn, DOC)["outcome"] == "correct_abstention"


def test_cluster_bootstrap_is_wider_than_naive_when_filings_are_correlated():
    # 20 filings, each all right or all wrong: 10 fields per filing are one observation, not ten.
    groups = {f"f{i}": [1 if i % 2 else 0] * 10 for i in range(20)}
    mean, lo, hi = cluster_bootstrap(groups, reps=4000, seed=1)
    naive_se = math.sqrt(0.25 / 200)
    assert mean == 0.5 and (hi - lo) > 3 * 1.645 * naive_se


def test_summarise_x1_reports_each_field_kind_separately():
    rows = [
        {
            "filing_id": "a",
            "field_id": "rev",
            "kind": "numeric",
            "gold_status": "found",
            "outcome": "correct",
        },
        {
            "filing_id": "a",
            "field_id": "g",
            "kind": "guidance_revision",
            "gold_status": "found",
            "outcome": "wrong_value",
        },
        {
            "filing_id": "b",
            "field_id": "rev",
            "kind": "numeric",
            "gold_status": "found",
            "outcome": "correct",
        },
        {
            "filing_id": "b",
            "field_id": "cs",
            "kind": "numeric",
            "gold_status": "not_stated",
            "outcome": "hallucination",
        },
    ]
    s = summarise_x1(rows)
    assert s["numeric"]["accuracy_found"][0] == 1.0
    assert s["numeric"]["hallucination_rate_absent"][0] == 1.0
    assert s["guidance_revision"]["accuracy_found"][0] == 0.0
    assert s["filings_all_correct"] == 0.0


def test_summarise_x2_counts_critical_events_rules_miss():
    rows = [
        {"item_id": "1", "day": "d1", "gold_severity": 3, "rule_flag": True, "pred_severity": 3},
        {"item_id": "2", "day": "d1", "gold_severity": 3, "rule_flag": False, "pred_severity": 2},
        {"item_id": "3", "day": "d2", "gold_severity": 3, "rule_flag": False, "pred_severity": 0},
        {
            "item_id": "4",
            "day": "d2",
            "gold_severity": 0,
            "rule_flag": False,
            "pred_severity": 2,
            "hard_negative": True,
        },
        {"item_id": "5", "day": "d3", "gold_severity": 0, "rule_flag": False, "pred_severity": 0},
    ]
    s = summarise_x2(rows)
    assert s["critical_missed_by_rules_caught_by_model"] == 1 and s["critical_missed_by_rules"] == 2
    assert math.isclose(s["critical_recall_rules"][0], 1 / 3)
    assert math.isclose(s["critical_recall_rules_or_model"], 2 / 3)
    assert s["missed_severity_weight"] == 3


# ---------------------------------------------------------------- synthetic dry runs


def test_synthetic_x1_dry_run_perfect_and_regex(tmp_path):
    filings = [x1_filing(i, seed=3) for i in range(12)]
    sysm, tmpl = load_prompt("x1", "system.txt"), load_prompt("x1", "user.txt")
    run = _load(ROOT / "experiments" / "ai" / "run.py", "ai_run_t")

    def perfect(req):
        fid = req.item_id
        gold = next(g for f, _, g in filings if f == fid)
        doc = next(d for f, d, _ in filings if f == fid)
        return run._x1_answer(gold, doc, random.Random(0), noisy=False)

    res = run_x1(
        filings,
        MockAdapter(perfect),
        Budget(0.0, tmp_path / "l.jsonl"),
        tmp_path / "o.jsonl",
        system=sysm,
        template=tmpl,
    )
    assert all(r["outcome"] in ("correct", "correct_abstention") for r in res["rows"])
    reg = run_x1(
        filings,
        MockAdapter(
            lambda req: regex_x1(
                next(d for f, d, _ in filings if f == req.item_id), [f for f, _ in X1_FIELDS]
            )
        ),
        None,
        tmp_path / "r.jsonl",
        system=sysm,
        template=tmpl,
    )
    # The deterministic parser never hallucinates on absent fields.
    assert reg["summary"]["numeric"]["hallucination_rate_absent"][0] == 0.0


def test_synthetic_x2_has_criticals_that_rules_miss_and_hard_negatives():
    items = x2_items(200, seed=4)
    crit = [i for i in items if i["gold_severity"] == 3]
    assert any(not i["rule_flag"] for i in crit) and any(i["rule_flag"] for i in crit)
    hn = [i for i in items if i.get("hard_negative")]
    assert hn and all(i["gold_severity"] <= 1 for i in hn)
    assert any(rule_flag(i["text"]) for i in hn)  # some hard negatives trip a keyword rule


def test_x2_dry_run_perfect(tmp_path):
    items = x2_items(60, seed=2)
    by = {i["item_id"]: i for i in items}

    def ans(req):
        return json.dumps(
            {"severity": by[req.item_id]["gold_severity"], "category": "c", "reason": "r", "quote": "q"}
        )

    res = run_x2(items, MockAdapter(ans), None, tmp_path / "o.jsonl", system="s", template="{ITEM}")
    assert res["summary"]["critical_recall_model"][0] == 1.0


# ---------------------------------------------------------------- experiments scripts


def test_freeze_detects_a_changed_file(tmp_path, monkeypatch):
    fr = _load(ROOT / "experiments" / "ai" / "freeze.py", "ai_freeze_t")
    (tmp_path / "gold.json").write_text("{}")
    monkeypatch.setattr(
        fr, "lock", lambda exp, data: {"sha256": {k: fr._h(v) for k, v in fr.sealed_files(exp, data).items()}}
    )
    (tmp_path / "protocol.lock").write_text(json.dumps(fr.lock("x1", tmp_path)))
    assert fr.verify("x1", tmp_path) == []
    (tmp_path / "gold.json").write_text('{"changed": 1}')
    assert fr.verify("x1", tmp_path) == ["gold.json"]


def test_x6_design_is_balanced_and_estimate_recovers_effects():
    d = _load(ROOT / "experiments" / "ai" / "x6" / "design.py", "x6_design_t")
    plan = d.assign(seed=11, per_stratum=4)
    assert len(plan["documents"]) == 16 and {x["session"] for x in plan["documents"]} == {1, 2, 3, 4}
    for s in ("familiar", "unfamiliar"):
        cs = [c for c in plan["companies"] if c["stratum"] == s]
        assert sum(c["order"] == "ai_first" for c in cs) == 2
    for c in plan["companies"]:
        conds = {x["filing"]: x["condition"] for x in plan["documents"] if x["ticker"] == c["ticker"]}
        assert sorted(conds.values()) == ["ai", "plain"]  # each company read once with AI, once without
    tau, lam = -0.3, -0.2  # AI saves 26% of time; second reading 18% faster
    times = {}
    for c in plan["companies"]:
        for k in (1, 2):
            ai = (c["order"] == "ai_first") == (k == 1)
            times[(c["ticker"], k)] = 1200 * math.exp(tau * ai + lam * (k == 2))
    est = d.estimate(times, plan["companies"])
    assert math.isclose(est["tau"], tau, abs_tol=1e-9) and math.isclose(est["lam"], lam, abs_tol=1e-9)
    with pytest.raises(ValueError):
        d.assign(per_stratum=3)


def test_x6_score_and_mock_materials(tmp_path):
    d = _load(ROOT / "experiments" / "ai" / "x6" / "design.py", "x6_design_t2")
    plan = d.assign(seed=5, per_stratum=2)
    (tmp_path / "assignment.json").write_text(json.dumps(plan))
    mk = _load(ROOT / "experiments" / "ai" / "x6" / "make_summaries_and_quiz.py", "x6_mk_t")
    with pytest.raises(SystemExit):
        mk.main(["--data", str(tmp_path)])  # paid generation refused without --live
    mk.main(["--data", str(tmp_path), "--mock"])
    quiz = json.loads((tmp_path / "quiz.json").read_text())
    assert len(quiz) == len(plan["documents"])
    sc = _load(ROOT / "experiments" / "ai" / "x6" / "score.py", "x6_score_t")
    answers = [
        {
            "doc_id": f"{x['ticker']}-{x['filing']}",
            "condition": x["condition"],
            "seconds": 1000.0 if x["condition"] == "ai" else 1300.0,
            "answers": {"Q1": "x"},
            "forecast_beat_prob": 0.6,
            "remembers_results": False,
        }
        for x in plan["documents"]
    ]
    grades = {(a["doc_id"], "Q1"): 1 for a in answers}
    res = sc.summarise(plan, answers, grades, {}, {}, {a["doc_id"]: 1 for a in answers})
    assert res["reading_time"]["time_ratio_ai"] < 1 and math.isclose(res["ai"]["brier"], 0.16)


def test_track_a_names_are_excluded_from_sample_lists():
    ce = _load(ROOT / "experiments" / "ai" / "common_edgar.py", "ai_common_t")
    tickers = [
        t
        for line in (ROOT / "experiments" / "ai" / "x1" / "sample_tickers.txt").read_text().splitlines()
        if line.strip() and not line.startswith("#")
        for t in line.split()
    ]
    assert tickers and not any(ce.is_track_a(t) for t in tickers)
    d = _load(ROOT / "experiments" / "ai" / "x6" / "design.py", "x6_design_t3")
    assert not any(ce.is_track_a(t) for t in d.FAMILIAR + d.UNFAMILIAR)
    assert ce.is_track_a("AVGO") and ce.is_track_a("XYZ", "Broadcom is a supplier")


def test_ten_dollar_schedule_fits_every_month():
    costs = _load(ROOT / "scripts" / "p6_ai_costs_rev5.py", "p6_ai_costs_rev5_t2")
    for free in (False, True):
        s = costs.schedule_10(free)
        assert s["fits_10_every_month"]
        assert all(r["cash_paid_usd"] <= 10 and r["token_usd"] <= 10 for r in s["months"])
