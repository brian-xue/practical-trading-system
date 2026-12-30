"""Revision 5.5 (review of 5.4, b790136): one regression test per reproduced defect, with a positive
control beside each so a fix cannot pass by refusing everything.

1. XBRL gold: a prior-year comparative tagged under another concept must not get this period's label.
2. Small-model screen: models are compared on identical document-field pairs.
3. A wrong fiscal_period answer is a period error (the veto), not a value error.
4. Evidence: unrelated numbers, arbitrary pairs and opposite signs do not support a value.
5. Sample: one issuer per CIK and filing; quotas checked again after the build.
6. The comparison report refuses a broken seal or a subset that differs from the main data.
7. A resumed batch never records an old answer for a changed request, and pays nothing twice.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in ("src", "scripts", "experiments/ai"):
    if str(ROOT / p) not in sys.path:
        sys.path.insert(0, str(ROOT / p))

from pts.ai_eval import adapters as api  # noqa: E402
from pts.ai_eval import runner  # noqa: E402
from pts.ai_eval.budget import Budget  # noqa: E402
from pts.ai_eval.scoring import GoldField, quote_supports, score_field  # noqa: E402


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


fx = _load(ROOT / "tests" / "test_x1_pilot.py", "rev55_pilot_fixtures")
bd, sel, cmp_, sub, tags = fx.bd, fx.sel, fx.cmp_, fx.sub, fx.tags
CHEAP = cmp_.CHEAP[0]
FLAG = "worth_confirming_for_routine_fields"


# ----------------------------------------------------------------------- 1. XBRL ground truth


def _facts(**concepts):
    return {"facts": {"us-gaap": {c: {"units": {u: vals}} for c, (u, vals) in concepts.items()}}}


Q1 = dict(accn="0000123456-26-000001", form="10-Q", filed="2026-05-01", fy=2026, fp="Q1")


def _select(facts, report_date="2026-03-31", form="10-Q"):
    with patch.object(bd, "get_json", return_value=facts):
        return bd.xbrl_select("0000123456", Q1["accn"], report_date, form)


def test_prior_year_comparative_under_another_concept_is_not_this_periods_value():
    prior = dict(Q1, start="2025-01-01", end="2025-03-31", val=100_000_000)
    cur = dict(Q1, start="2026-01-01", end="2026-03-31", val=120_000_000)
    out, _ = _select(
        _facts(Revenues=("USD", [prior]), RevenueFromContractWithCustomerExcludingAssessedTax=("USD", [cur]))
    )
    assert out["revenue"]["value"] == 120_000_000 and out["revenue"]["end"] == "2026-03-31"
    # the reviewer's call: no report date or form passed; the period end is the latest end date
    with patch.object(bd, "get_json", return_value=_facts(Revenues=("USD", [prior, cur]))):
        assert bd.xbrl_facts("0000123456", Q1["accn"])["revenue"]["value"] == 120_000_000


def test_only_a_comparative_means_no_gold_and_it_is_reported():
    prior = dict(Q1, start="2025-01-01", end="2025-03-31", val=100_000_000)
    ni = dict(Q1, start="2026-01-01", end="2026-03-31", val=5_000_000)
    out, unresolved = _select(_facts(Revenues=("USD", [prior]), NetIncomeLoss=("USD", [ni])))
    assert "revenue" not in out and out["net_income"]["value"] == 5_000_000
    assert any(u["field_id"] == "revenue" and "no fact" in u["reason"] for u in unresolved)


def test_two_values_for_the_current_context_are_ambiguous_and_left_out():
    a = dict(Q1, start="2026-01-01", end="2026-03-31", val=120_000_000)
    b = dict(a, val=118_000_000)
    out, unresolved = _select(
        _facts(Revenues=("USD", [a]), RevenueFromContractWithCustomerExcludingAssessedTax=("USD", [b]))
    )
    assert "revenue" not in out
    amb = next(u for u in unresolved if u["field_id"] == "revenue")
    assert amb["reason"].startswith("ambiguous") and len(amb["candidates"]) == 2
    # the same value under two concepts is not ambiguous (positive control)
    out, _ = _select(
        _facts(
            Revenues=("USD", [a]),
            RevenueFromContractWithCustomerExcludingAssessedTax=("USD", [dict(b, val=a["val"])]),
        )
    )
    assert out["revenue"]["value"] == 120_000_000


def test_durations_follow_the_form_including_year_to_date_cash_flow():
    q = dict(Q1, fp="Q2", start="2026-04-01", end="2026-06-30", val=30)
    ytd = dict(q, start="2026-01-01", val=55)
    cf_q = dict(q, val=12)
    cf_ytd = dict(ytd, val=20)
    out, _ = _select(
        _facts(
            Revenues=("USD", [ytd, q]), NetCashProvidedByUsedInOperatingActivities=("USD", [cf_q, cf_ytd])
        ),
        report_date="2026-06-30",
    )
    assert out["revenue"]["value"] == 30  # the quarter, not the six months
    assert out["operating_cash_flow"]["value"] == 20  # a 10-Q cash-flow statement is year to date
    fy = dict(accn=Q1["accn"], form="10-K", filed="2027-02-20", fy=2026, fp="FY")
    year = dict(fy, start="2026-01-01", end="2026-12-31", val=400)
    q4 = dict(fy, start="2026-10-01", end="2026-12-31", val=110)
    out, _ = _select(_facts(Revenues=("USD", [q4, year])), report_date="2026-12-31", form="10-K")
    assert out["revenue"]["value"] == 400


def test_non_calendar_fiscal_year_keeps_its_label_and_a_wrong_label_is_dropped():
    # A retailer's fiscal 2025 ends on 2026-01-31: the label is FY2025, one calendar year earlier.
    fy = dict(accn=Q1["accn"], form="10-K", filed="2026-03-20", fy=2025, fp="FY")
    v = dict(fy, start="2025-02-02", end="2026-01-31", val=900)
    out, unresolved = _select(_facts(Revenues=("USD", [v])), report_date="2026-01-31", form="10-K")
    assert (out["revenue"]["fy"], out["revenue"]["fp"]) == (2025, "FY")
    assert not [u for u in unresolved if u["field_id"].startswith("revenue")]
    # Quarter label on a 10-K, or a year two away from the end date: the label is not trusted.
    bad = dict(v, fp="Q4")
    out, unresolved = _select(_facts(Revenues=("USD", [bad])), report_date="2026-01-31", form="10-K")
    assert out["revenue"]["fy"] is None and any(u["field_id"] == "revenue:period" for u in unresolved)
    far = dict(v, fy=2023)
    out, _ = _select(_facts(Revenues=("USD", [far])), report_date="2026-01-31", form="10-K")
    assert out["revenue"]["fp"] is None and bd.fiscal_label(out) is None


# ----------------------------------------------------------------- 2. identical-pair screen


def _row(i, outcome, field="revenue", source="xbrl", doc_kind="periodic"):
    kind = "period" if field == "fiscal_period" else "numeric"
    return dict(item_id=f"D{i}", field_id=field, source=source, doc_kind=doc_kind, kind=kind, outcome=outcome)


def test_a_model_that_answers_fewer_fields_does_not_look_as_good():
    mid = [_row(i, "correct" if i < 12 else "wrong_value") for i in range(14)]
    low = [_row(i, "wrong_value" if i < 3 else "correct") for i in range(12)]  # skips D12, D13
    s = cmp_.small_model_screen({cmp_.MID: mid, CHEAP: low})[CHEAP]
    cov = s["routine_coverage"]
    assert cov["pairs_compared"] == 14 and cov["candidate_missing"] == 2
    assert s["routine_errors"] == 5 and s["mid_tier_routine_errors"] == 2 and s[FLAG] is False
    trunc = [_row(i, "wrong_value" if i < 3 else "correct" if i < 12 else "truncated") for i in range(14)]
    s = cmp_.small_model_screen({cmp_.MID: mid, CHEAP: trunc})[CHEAP]
    assert s["routine_coverage"]["candidate_truncated"] == 2 and s[FLAG] is False


def test_pairs_the_mid_tier_could_not_answer_leave_both_and_extra_rows_are_unmatched():
    mid = [_row(i, "correct") for i in range(10)] + [_row(10, "truncated")]
    low = [_row(i, "correct") for i in range(11)] + [_row(99, "correct")]
    s = cmp_.small_model_screen({cmp_.MID: mid, CHEAP: low})[CHEAP]
    cov = s["routine_coverage"]
    assert cov["pairs_compared"] == 10 and cov["reference_unanswered_left_out"] == 1
    assert cov["candidate_unmatched_rows"] == 1 and s[FLAG] is True  # positive control


def test_threshold_is_unchanged_one_error_more_and_no_unit_or_period_error():
    mid = [_row(i, "correct") for i in range(10)]
    one = [_row(0, "wrong_value")] + [_row(i, "correct") for i in range(1, 10)]
    two = [_row(i, "wrong_value") for i in range(2)] + [_row(i, "correct") for i in range(2, 10)]
    unit = [_row(0, "wrong_unit")] + [_row(i, "correct") for i in range(1, 10)]
    assert cmp_.small_model_screen({cmp_.MID: mid, CHEAP: one})[CHEAP][FLAG] is True
    assert cmp_.small_model_screen({cmp_.MID: mid, CHEAP: two})[CHEAP][FLAG] is False
    assert cmp_.small_model_screen({cmp_.MID: mid, CHEAP: unit})[CHEAP][FLAG] is False


# --------------------------------------------------------------------- 3. period veto


def test_wrong_fiscal_period_answer_is_a_period_error_and_vetoes_the_screen():
    gold = GoldField("fiscal_period", "period", "found", "Q1FY2026", None, source="xbrl")
    doc = "For the quarter ended March 31, 2026 (Q1FY2026)."
    good = dict(status="found", value="Q1FY2026", unit=None, period=None, quote="Q1FY2026")
    bad = dict(good, value="Q2FY2026", quote="For the quarter ended March 31, 2026")
    assert score_field(gold, good, doc)["outcome"] == "correct"
    assert score_field(gold, bad, doc)["outcome"] == "wrong_period"
    mid = [_row(i, "correct", "fiscal_period") for i in range(5)]
    low = [_row(0, "wrong_period", "fiscal_period")] + [
        _row(i, "correct", "fiscal_period") for i in range(1, 5)
    ]
    assert cmp_.small_model_screen({cmp_.MID: mid, CHEAP: low})[CHEAP][FLAG] is False


# ----------------------------------------------------------------- 4. evidence attribution


REV = GoldField("revenue", "numeric", "found", 100, "USD_millions", period="FY2026", source="xbrl")
GUIDE = GoldField("revenue_guidance_next_period", "numeric", "found", 100, "USD_millions", source="manual")
LOSS = GoldField("net_income", "numeric", "found", -5, "USD_millions", period="FY2026", source="xbrl")


def _q(gold, quote, value=None, unit="USD_millions"):
    v = gold.value if value is None else value
    return quote_supports(gold, dict(status="found", value=v, unit=unit, period=gold.period, quote=quote))[0]


@pytest.mark.parametrize(
    "quote",
    [
        "Headcount was 80 employees at the start and 120 employees at the end",  # the reviewer's case
        "Headcount 80 and 120; guidance unchanged",  # two numbers in guidance words are no range
        "revenue of $95 million to $105 million",  # a range, but not a guidance field
        "We had 100 employees",
        "Margin improved to 100%",
        "Founded in 2026",  # the reviewer's year-as-value pattern, scaled
        "Revenue fell (100)",  # the opposite sign
    ],
)
def test_unrelated_numbers_pairs_years_and_signs_do_not_support_revenue(quote):
    value = 2026 if "2026" in quote else None
    assert not _q(REV, quote, value)


def test_printed_values_and_genuine_guidance_ranges_still_support_positive_controls():
    assert _q(REV, "FY2026 revenue was $100 million")
    assert _q(REV, "Revenue 100,000", value=100_000, unit="USD_thousands")
    assert _q(GUIDE, "We expect revenue of $95 million to $105 million")
    assert _q(GUIDE, "Outlook: revenue between 95 and 105 million")
    assert _q(GUIDE, "Guidance 95-105")
    assert not _q(GUIDE, "Guidance 105-95")  # high before low is not a range
    assert _q(GUIDE, "$95 million to $105 million")  # the labelling rule: the range is the quote
    assert not _q(GUIDE, "1,000 to 1,000,000 employees", value=500_500, unit="USD")  # range of a count
    assert not _q(GUIDE, "from 2020 to 2030", value=2025, unit="USD")  # a range of years
    assert _q(LOSS, "Net loss of $5 million") and _q(LOSS, "Net income (5)") and _q(LOSS, "EPS -5")
    assert not _q(LOSS, "Net income was $5 million")
    eps = GoldField("diluted_eps", "numeric", "found", -0.03, "USD", source="xbrl", tolerance=0.01)
    assert _q(eps, "Diluted earnings per share      -0.03        0.70", unit="USD")


def test_the_limits_of_the_quote_check_are_written_down():
    doc = quote_supports.__doc__
    assert "cannot establish" in doc and "comparative" in doc and "adjusted" in doc


# --------------------------------------------------------------- 5. one issuer per company


def _acme_rows(tickers=("ACMB", "ACMBW"), acc="0000123456-26-000005", cik="0000123456"):
    hit = {
        "_source": {
            "form": "10-Q",
            "file_date": "2026-01-10",
            "adsh": acc,
            "display_names": [f"Acme Bio Inc. ({', '.join(tickers)}) (CIK {cik})"],
        }
    }
    return sel.parse_gc_hits({"hits": {"hits": [hit]}})


def _meta_with(pool, rows):
    meta = fx._fake_meta(pool, [])
    for r in rows:
        meta[r["ticker"]] = dict(cik=r["cik"], sic="2834", fiscal_year_end="1231")
    return meta


def test_share_class_and_warrant_of_one_issuer_count_once():
    pool = sel.read_pool(fx.PILOT / "pool.txt")
    rows = _acme_rows()
    with pytest.raises(SystemExit, match="distinct issuers"):
        sel.select(pool, _meta_with(pool, rows), rows, seed=sel.SEED, n_gc=2)
    other = _acme_rows(("ZETA",), "0000999999-26-000001", "0000999999")
    res = sel.select(pool, _meta_with(pool, rows + other), rows + other, seed=sel.SEED, n_gc=2)
    gc = [p for p in res["picks"] if p["case"] == "going_concern"]
    assert len({p["cik"] for p in gc}) == 2 and len({p["accession"] for p in gc}) == 2
    assert any(d["reason"] == "same_issuer_going_concern" for d in res["dropped"])


def test_pool_tickers_of_one_issuer_and_confirmatory_issuers_are_dropped():
    pool = sel.read_pool(fx.PILOT / "pool.txt")
    gc = fx._fake_gc()
    meta = fx._fake_meta(pool, gc)
    a, b = pool[0][0], pool[1][0]
    meta[b] = dict(meta[b], cik=meta[a]["cik"])  # b is another share class of a
    res = sel.select(pool, meta, gc, seed=sel.SEED)
    chosen = {p["ticker"] for p in res["picks"]} | set(res["reserve"])
    assert not {a, b} <= chosen
    assert any(d["ticker"] == max(a, b) and d["reason"].startswith("same_issuer") for d in res["dropped"])
    blocked = {meta[pool[2][0]]["cik"]}
    res = sel.select(pool, meta, gc, seed=sel.SEED, exclude_ciks=blocked)
    assert pool[2][0] not in {p["ticker"] for p in res["picks"]} | set(res["reserve"])
    ciks = [p["cik"] for p in res["picks"]]
    assert len(ciks) == len(set(ciks))


def _built(tmp, sel_res, meta):
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "sample_manifest.json").write_text(
        json.dumps({**sel_res, "rules": {"n_going_concern": 2, "min_divisions": 4, "min_non_december": 3}})
    )
    items = []
    for p in sel_res["picks"]:
        acc = p.get("accession") or f"acc-{p['ticker']}"
        items.append(
            {
                "doc_id": f"{p['ticker']}-periodic",
                "ticker": p["ticker"],
                "cik": p["cik"],
                "kind": "periodic",
                "accession": acc,
            }
        )
    return items


def test_quotas_and_separation_are_checked_again_after_the_build(tmp_path):
    pool = sel.read_pool(fx.PILOT / "pool.txt")
    gc = fx._fake_gc()
    meta = fx._fake_meta(pool, gc)
    res = sel.select(pool, meta, gc, seed=sel.SEED)
    items = _built(tmp_path, res, meta)
    assert sel.check_built(tmp_path, items, meta)["going_concern"] == 2  # positive control
    dup = [*items, dict(items[-1], doc_id="X-periodic", ticker="XW", accession="acc-x")]
    with pytest.raises(SystemExit, match="repeated issuer"):
        sel.check_built(tmp_path, dup, meta)
    with pytest.raises(SystemExit, match="confirmatory issuer"):
        sel.check_built(tmp_path, items, meta, {items[3]["cik"]})
    gc_acc = {p["accession"] for p in res["picks"] if p["case"] == "going_concern"}
    no_gc = [i for i in items if i["accession"] not in gc_acc]
    with pytest.raises(SystemExit, match="going-concern"):
        sel.check_built(tmp_path, no_gc, meta)
    one_div = {k: dict(v, sic="3674") for k, v in meta.items()}
    with pytest.raises(SystemExit, match="divisions"):
        sel.check_built(tmp_path, items, one_div)


# ------------------------------------------------------------ 6. seal and subset consistency


def _sealed_pair(tmp):
    full = fx._dataset(tmp / "fixture", n=4)
    tags.tag(full)
    hard, runs = tmp / "subset", tmp / "runs"
    picked = sub.make(full, hard, 2)
    for folder in (full, hard):
        fx._seal(folder)
    fx._record(full, runs, cmp_.MID, fx._perfect(full))
    fx._record(hard, runs, cmp_.FLAGSHIP, fx._perfect(hard))
    return full, hard, runs, picked


def _reseal(folder):
    (folder / "protocol.lock").unlink()
    fx._seal(folder)


def test_report_refuses_gold_changed_after_the_seal(tmp_path):
    full, hard, runs, picked = _sealed_pair(tmp_path)
    assert cmp_.report(full, runs, hard)["flagship_subset"]  # positive control
    g = json.loads((full / "gold.json").read_text())
    g[picked[0]][0]["value"] = 12345
    (full / "gold.json").write_text(json.dumps(g))
    with pytest.raises(SystemExit, match="seal does not match"):
        cmp_.report(full, runs, hard)


def test_report_refuses_an_unsealed_folder(tmp_path):
    full, hard, runs, _ = _sealed_pair(tmp_path)
    (hard / "protocol.lock").unlink()
    with pytest.raises(SystemExit, match="not sealed"):
        cmp_.report(full, runs, hard)


def test_report_refuses_a_subset_whose_gold_or_text_differs_even_when_both_are_resealed(tmp_path):
    full, hard, runs, picked = _sealed_pair(tmp_path)
    g = json.loads((full / "gold.json").read_text())
    g[picked[0]][0]["value"] = 12345
    (full / "gold.json").write_text(json.dumps(g))
    _reseal(full)
    with pytest.raises(SystemExit, match="gold differs"):
        cmp_.report(full, runs, hard)
    full2, hard2, runs2, picked2 = _sealed_pair(tmp_path / "b")
    doc = hard2 / "docs" / f"{picked2[0]}.txt"
    doc.write_text(doc.read_text() + "\nedited")
    _reseal(hard2)
    with pytest.raises(SystemExit, match="document text differs"):
        cmp_.report(full2, runs2, hard2)


# ------------------------------------------------------------------ 7. batch resume binding


class _Offline:
    """A batch endpoint stub: one submission, then results that answer the submitted call id."""

    def __init__(self, cid, text="10"):
        self.posts, self.cid, self.text = [], cid, text

    def __call__(self, method, url, headers, body, *a, **k):
        if method == "POST":
            self.posts.append(body)
            return json.dumps({"id": f"offline-{len(self.posts)}"})
        if url.startswith("res"):
            msg = dict(
                model=CHEAP,
                stop_reason="end_turn",
                usage=dict(input_tokens=4, output_tokens=1),
                content=[{"type": "text", "text": self.text}],
            )
            cids = [r["custom_id"] for r in self.posts[-1]["requests"]]
            return "\n".join(
                json.dumps({"custom_id": c, "result": {"type": "succeeded", "message": msg}}) for c in cids
            )
        return json.dumps({"processing_status": "ended", "results_url": "res"})


def _interrupted(tmp, first, effort="low"):
    state, out = tmp / "batch.json", tmp / "batch.jsonl"
    ledger = Budget(cap_usd=1, log_path=tmp / "ledger.jsonl")
    stub = _Offline(api.call_id_for(CHEAP, first))
    env = SimpleNamespace(environ={"PTS_AI_EVAL_ALLOW_PAID": "1", "ANTHROPIC_API_KEY": "fake"})
    ctx = (
        patch("socket.socket", side_effect=AssertionError("offline only")),
        patch.object(api, "TRANSPORT", stub),
        patch.object(api, "os", env),
    )
    for c in ctx:
        c.start()
    batch = api.AnthropicBatch(CHEAP, live=True, effort=effort, max_polls=0, poll_seconds=0)
    with pytest.raises(api.BatchNotCollected):
        runner.prefill_batch([first], batch, ledger, out, state)
    return state, out, ledger, stub, ctx


def _stop(ctx):
    for c in ctx:
        c.stop()


def test_changed_request_never_receives_the_old_answer_and_is_sent_once_later(tmp_path):
    old = api.Request("X1", "same-id", "read", "Revenue is 10", max_out=4000)
    new = api.Request("X1", old.item_id, "read", "Revenue is 99", max_out=4000)
    state, out, ledger, stub, ctx = _interrupted(tmp_path, old)
    try:
        b = api.AnthropicBatch(CHEAP, live=True, max_polls=1, poll_seconds=0)
        assert runner.prefill_batch([new], b, ledger, out, state) == 0  # collects, sends nothing
        assert len(stub.posts) == 1 and not runner.recorded(out)
        kept = [json.loads(x) for x in Path(str(state) + ".superseded.jsonl").read_text().splitlines()]
        assert kept[0]["text"] == "10" and kept[0]["binding"] == api.binding_for(CHEAP, old, "low")
        old_cid = api.call_id_for(CHEAP, old)
        assert ledger.is_settled(old_cid) and not ledger.is_pending(old_cid)  # paid once, settled
        stub.text = "99"
        b = api.AnthropicBatch(CHEAP, live=True, max_polls=1, poll_seconds=0)
        assert runner.prefill_batch([new], b, ledger, out, state) == 1  # the changed request, once
        assert len(stub.posts) == 2
        assert api.RecordedAdapter(str(out), CHEAP).call(new).text == "99"
        with pytest.raises(api.StaleRecord):
            api.RecordedAdapter(str(out), CHEAP).call(old)
        b = api.AnthropicBatch(CHEAP, live=True, max_polls=1, poll_seconds=0)
        assert runner.prefill_batch([new], b, ledger, out, state) == 0 and len(stub.posts) == 2
    finally:
        _stop(ctx)


def test_unchanged_request_is_recorded_from_the_resumed_batch_without_a_second_payment(tmp_path):
    req = api.Request("X1", "doc-1", "read", "Revenue is 10", max_out=4000)
    state, out, ledger, stub, ctx = _interrupted(tmp_path, req)
    try:
        b = api.AnthropicBatch(CHEAP, live=True, max_polls=1, poll_seconds=0)
        assert runner.prefill_batch([req], b, ledger, out, state) == 0
        assert len(stub.posts) == 1 and api.RecordedAdapter(str(out), CHEAP).call(req).text == "10"
        assert not Path(str(state) + ".superseded.jsonl").exists()
    finally:
        _stop(ctx)


def test_a_changed_setting_on_resume_is_a_changed_request(tmp_path):
    req = api.Request("X1", "doc-1", "read", "Revenue is 10", max_out=4000)
    state, out, ledger, stub, ctx = _interrupted(tmp_path, req, effort="low")
    try:
        b = api.AnthropicBatch(CHEAP, live=True, effort="high", max_polls=1, poll_seconds=0)
        assert runner.prefill_batch([req], b, ledger, out, state) == 0
        assert not runner.recorded(out) and len(stub.posts) == 1
    finally:
        _stop(ctx)
