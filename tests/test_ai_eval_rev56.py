"""Revision 5.6 (review of 5.5, c1defd1): one regression test per reproduced defect group, with a
positive control beside each so a fix cannot pass by refusing everything.

1. Value, unit, scale and period errors are recorded apart; a wrong value never hides the others.
2. A 10-Q's year-to-date cash flow must start on the fiscal-year start, or it is left out.
3. The comparison report runs with missing model records and counts them as missing answers.
4. The built sample keeps exactly 14 companies and 4/4/4 familiarity after substitutions.
5. Evidence: explicit quantity words, printed scales and mixed-unit ranges.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
for p in ("src", "scripts", "experiments/ai"):
    if str(ROOT / p) not in sys.path:
        sys.path.insert(0, str(ROOT / p))

from pts.ai_eval.scoring import GoldField, quote_supports, score_field  # noqa: E402


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


fx = _load(ROOT / "tests" / "test_x1_pilot.py", "rev56_pilot_fixtures")
bd, sel, cmp_ = fx.bd, fx.sel, fx.cmp_
CHEAP = cmp_.CHEAP[0]
FLAG = "worth_confirming_for_routine_fields"

# ------------------------------------------------------- 1. independent error categories

GOLD = GoldField("revenue", "numeric", "found", 120_000_000, "USD", period="Q2FY2026", source="xbrl")
DOC = "Q2FY2026 revenue was $120 million. Q1FY2026 revenue was $100 million."
GOOD = dict(
    status="found",
    value=120,
    unit="USD_millions",
    period="Q2FY2026",
    quote="Q2FY2026 revenue was $120 million.",
)


def _score(**change):
    return score_field(GOLD, dict(GOOD, **change), DOC)


def test_prior_year_answer_records_both_value_and_period_errors():
    r = _score(value=100, period="Q1FY2026", quote="Q1FY2026 revenue was $100 million.")
    assert r["outcome"] == "wrong_value" and set(r["violations"]) == {"value", "period"}


def test_scale_error_against_base_dollar_gold_is_a_unit_error():
    r = _score(unit="USD_thousands")
    assert r["outcome"] == "wrong_unit" and r["violations"] == ["scale"]
    r = _score(unit="USD_thousands", period="Q1FY2026")
    assert set(r["violations"]) == {"scale", "period"}


def test_positive_controls_correct_and_ordinary_value_error():
    assert _score()["outcome"] == "correct"
    r = _score(value=117)
    assert r["outcome"] == "wrong_value" and r["violations"] == ["value"]  # no scale, no period


def _row(i, outcome, violations=()):
    return dict(
        item_id=f"D{i}",
        field_id="revenue",
        source="xbrl",
        doc_kind="periodic",
        kind="numeric",
        outcome=outcome,
        violations=list(violations),
    )


@pytest.mark.parametrize(
    "value,unit,outcome,violations,veto",
    [
        (120, "USD_millions", "correct", [], False),
        (117, "USD_millions", "wrong_value", ["value"], False),
        (120, "USD_thousands", "wrong_unit", ["scale"], True),
        (117, "USD_thousands", "wrong_value", ["value", "scale"], True),
        (120_000, "USD_thousands", "correct", [], False),
        (0.12, "USD_billions", "correct", [], False),
    ],
)
def test_rev57_printed_scale_reaches_screen(value, unit, outcome, violations, veto):
    result = _score(value=value, unit=unit)
    mid = [_row(i, "correct") for i in range(14)]
    low = [{**mid[0], **result}, *mid[1:]]
    screen = cmp_.small_model_screen({cmp_.MID: mid, CHEAP: low})[CHEAP]
    assert screen[FLAG] is (not veto)
    assert screen["unit_or_period_errors"] == int(veto)
    assert result["outcome"] == outcome
    assert result.get("violations", []) == violations


def test_rev57_scale_needs_supporting_evidence_and_preserves_period():
    pred = dict(GOOD, value=117, unit="USD_thousands", period="Q1FY2026")
    assert _score(**pred)["violations"] == ["value", "scale", "period"]
    for quote in ("Revenue 120", "120 million shares", "Other costs were $5 million."):
        assert score_field(GOLD, dict(pred, quote=quote), quote)["violations"] == ["value", "period"]
    assert score_field(GOLD, pred, "No matching quote.")["violations"] == ["value", "period"]


def test_screen_veto_counts_period_and_scale_behind_a_wrong_value_threshold_unchanged():
    mid = [_row(i, "correct") for i in range(14)]
    for viol, vetoed in ((["value"], False), (["value", "period"], True), (["scale"], True)):
        low = [_row(0, "wrong_value" if viol[0] == "value" else "wrong_unit", viol)]
        low += [_row(i, "correct") for i in range(1, 14)]
        s = cmp_.small_model_screen({cmp_.MID: mid, CHEAP: low})[CHEAP]
        assert s["unit_or_period_errors"] == int(vetoed)
        assert s[FLAG] is (not vetoed)  # one error more is still allowed, a veto error is not


# ----------------------------------------------------------- 2. year-to-date cash flow

COMMON = dict(accn="0000123456-26-000002", form="10-Q", fy=2026, fp="Q2", end="2026-06-30")
QTR = dict(COMMON, start="2026-04-01")
YTD = dict(COMMON, start="2026-01-01")


def _select(cash, revenue=None, extra=None):
    rev = revenue if revenue is not None else [dict(QTR, val=120), dict(YTD, val=220)]
    us = {
        "Revenues": {"units": {"USD": rev}},
        "NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": cash}},
    }
    us.update(extra or {})
    with patch.object(bd, "get_json", return_value={"facts": {"us-gaap": us}}):
        return bd.xbrl_select("0000123456", COMMON["accn"], COMMON["end"], "10-Q")


def _ocf_problems(issues):
    return [x for x in issues if x["field_id"].startswith("operating_cash_flow")]


def test_quarter_only_cash_flow_is_left_out_and_reported():
    out, issues = _select([dict(QTR, val=12)])
    assert "operating_cash_flow" not in out
    assert "fiscal-year start 2026-01-01" in _ocf_problems(issues)[0]["reason"]


def test_year_to_date_cash_flow_from_the_fiscal_year_start_is_kept():
    out, issues = _select([dict(QTR, val=12), dict(YTD, val=20)])
    assert out["operating_cash_flow"]["value"] == 20 and not _ocf_problems(issues)


def test_non_calendar_fiscal_year_start_and_a_disagreeing_annual_report():
    c = dict(accn="0000123456-26-000002", form="10-Q", fy=2026, fp="Q2", end="2026-08-01")
    q, ytd = dict(c, start="2026-05-03"), dict(c, start="2026-02-01")
    rev = [dict(q, val=120), dict(ytd, val=220)]
    prior = dict(
        accn="0000123456-26-000001", form="10-K", fy=2025, fp="FY", start="2025-02-02", end="2026-01-31"
    )
    with patch.object(
        bd,
        "get_json",
        return_value={
            "facts": {
                "us-gaap": {
                    "Revenues": {"units": {"USD": [*rev, dict(prior, val=900)]}},
                    "NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": [dict(ytd, val=30)]}},
                }
            }
        },
    ):
        out, _ = bd.xbrl_select("0000123456", c["accn"], c["end"], "10-Q")
    assert out["operating_cash_flow"]["value"] == 30  # positive control: year began Feb 1
    bad_prior = dict(prior, end="2026-01-15", start="2025-01-16")  # year ended two weeks earlier
    with patch.object(
        bd,
        "get_json",
        return_value={
            "facts": {
                "us-gaap": {
                    "Revenues": {"units": {"USD": [*rev, dict(bad_prior, val=900)]}},
                    "NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": [dict(ytd, val=30)]}},
                }
            }
        },
    ):
        out, issues = bd.xbrl_select("0000123456", c["accn"], c["end"], "10-Q")
    assert "operating_cash_flow" not in out
    assert "not the day after" in _ocf_problems(issues)[0]["reason"]


def test_fiscal_year_start_that_does_not_fit_the_quarter_is_unresolved():
    # a Q2 filing whose earliest context is a single quarter: the year-to-date start is unknown
    out, issues = _select([dict(QTR, val=12)], revenue=[dict(QTR, val=120)])
    assert "operating_cash_flow" not in out
    assert "does not fit Q2" in _ocf_problems(issues)[0]["reason"]
    assert out["revenue"]["value"] == 120  # the quarter's own flows are unaffected


# ------------------------------------------------------------ 3. missing model records


def test_report_runs_with_missing_records_and_counts_them_as_missing(tmp_path):
    data, runs = tmp_path / "sample", tmp_path / "out"
    (data / "docs").mkdir(parents=True)
    items, gold = [], {}
    for k in range(6):
        did = f"D{k:02d}-periodic"
        (data / f"docs/{did}.txt").write_text(DOC)
        items.append(
            dict(
                doc_id=did,
                company_id=f"D{k:02d}",
                ticker=f"T{k}",
                file=f"docs/{did}.txt",
                cut=False,
                form="10-Q",
                kind="periodic",
            )
        )
        gold[did] = [
            dict(
                field_id="revenue",
                kind="numeric",
                status="found",
                source="xbrl",
                value=120_000_000,
                unit="USD",
                period="Q2FY2026",
                verified=True,
                ask="for the period from 2026-04-01 to 2026-06-30",
            )
        ]
    (data / "items.json").write_text(json.dumps(items))
    (data / "gold.json").write_text(json.dumps(gold))
    fx.tags.tag(data)
    fx._seal(data)

    def reply(_req):
        return json.dumps({"fields": {"revenue": GOOD}})

    fx._record(data, runs, cmp_.MID, reply)
    rec = fx._record(data, runs, CHEAP, reply)
    lines = rec.read_text().splitlines()
    rec.write_text("\n".join(lines[:-1]) + "\n")  # one document has no saved answer
    rep = cmp_.report(data, runs)
    s = rep["small_model_screen"][CHEAP]
    assert s["routine_coverage"]["candidate_missing"] == 1 and s["routine_errors"] == 1
    assert rep["methods"][CHEAP]["documents_without_saved_answers"] == ["D05-periodic"]
    assert rep["methods"][cmp_.MID]["documents_without_saved_answers"] == []  # positive control
    assert "no saved answer for D05-periodic" in cmp_.markdown(rep)


# ------------------------------------------------------- 4. final size and exact quotas


def _manifest_and_items(tmp):
    pool = sel.read_pool(fx.PILOT / "pool.txt")
    gc = fx._fake_gc()
    meta = fx._fake_meta(pool, gc)
    res = sel.select(pool, meta, gc, seed=sel.SEED)
    sel.write(tmp, res, fx.PILOT / "pool.txt", meta, gc, "offline")
    items = [
        dict(
            doc_id=p["ticker"] + "-periodic",
            ticker=p["ticker"],
            cik=p["cik"],
            kind="periodic",
            accession=p.get("accession") or "acc-" + p["ticker"],
        )
        for p in res["picks"]
    ]
    return res, items, meta, dict(pool)


def test_built_sample_needs_fourteen_and_exact_four_four_four(tmp_path):
    res, items, meta, groups = _manifest_and_items(tmp_path)
    ok = sel.check_built(tmp_path, items, meta)  # positive control
    assert ok["companies"] == 14 and ok["familiarity"] == {"f": 4, "p": 4, "u": 4}
    routine = [i for i in items if groups.get(i["ticker"])]
    drop = routine[0]
    same = next(t for t in res["reserve"] if groups[t] == groups[drop["ticker"]])
    other = next(t for t in res["reserve"] if groups[t] != groups[drop["ticker"]])
    rest = [i for i in items if i is not drop]

    def row(t):
        return dict(
            doc_id=t + "-periodic", ticker=t, cik=meta[t]["cik"], kind="periodic", accession="acc-" + t
        )

    with pytest.raises(SystemExit, match="familiarity counts"):
        sel.check_built(tmp_path, [*rest, row(other)], meta)  # reserve from another group
    with pytest.raises(SystemExit, match="13 companies kept"):
        sel.check_built(tmp_path, rest, meta)  # no substitute
    # a same-group reserve passes, unless it breaks another quota
    try:
        assert sel.check_built(tmp_path, [*rest, row(same)], meta)["familiarity"] == {"f": 4, "p": 4, "u": 4}
    except SystemExit as exc:
        assert "familiarity" not in str(exc) and "companies kept" not in str(exc)


def test_a_kept_company_outside_picks_and_reserves_is_refused(tmp_path):
    _res, items, meta, groups = _manifest_and_items(tmp_path)
    t = next(i for i in items if groups.get(i["ticker"]))
    stranger = dict(t, ticker="ZZZZ", doc_id="ZZZZ-periodic", cik="0009999999", accession="acc-zz")
    with pytest.raises(SystemExit, match="outside the selected picks"):
        sel.check_built(
            tmp_path, [i for i in items if i is not t] + [stranger], {**meta, "ZZZZ": meta[t["ticker"]]}
        )


# -------------------------------------------------------------- 5. evidence validation

REV = GoldField("revenue", "numeric", "found", 120, "USD_millions", period="FY2026", source="xbrl")
GUIDE = GoldField("revenue_guidance_next_period", "numeric", "found", 120, "USD_millions", source="manual")
SHARES = GoldField("shares_outstanding", "numeric", "found", 120, "shares_millions", source="xbrl")


def _q(gold, quote, value=120, unit=None):
    unit = unit or gold.unit
    return quote_supports(
        gold, dict(status="found", value=value, unit=unit, period=gold.period, quote=quote)
    )[0]


@pytest.mark.parametrize(
    "gold, quote",
    [
        (REV, "The company had 120 million shares outstanding."),  # the reviewer's cases
        (REV, "Last year revenue was $120 thousand."),
        (GUIDE, "Between $100 thousand and $140 million."),
        (REV, "We shipped 120 million units."),
        (REV, "Revenue was $120 billion."),
        (GUIDE, "$100 million to 140 million shares"),
        (SHARES, "Revenue was $120 million."),
    ],
)
def test_quantity_words_scales_and_mixed_ranges_do_not_support(gold, quote):
    assert not _q(gold, quote)


@pytest.mark.parametrize(
    "gold, quote, value, unit",
    [
        (REV, "Revenue was $120 million.", 120, None),
        (REV, "Revenue was $120m.", 120, None),
        (REV, "Revenue was $0.12 billion.", 120, None),
        (REV, "Revenue was $120,000 thousand.", 120, None),
        (REV, "Revenue was $120 million.", 120_000_000, "USD"),
        (REV, "Revenue 120", 120, None),  # a table figure with no scale word: the unit check decides
        (GUIDE, "We expect revenue of $110 million to $130 million.", 120, None),
        (GUIDE, "We expect revenue of $110 to $130 million.", 120, None),
        (SHARES, "120 million shares were outstanding.", 120, None),
    ],
)
def test_positive_controls_still_support(gold, quote, value, unit):
    assert _q(gold, quote, value, unit)
