"""Offline tests of the X1 pilot (revision 5.4): sample selection, pinned filings, case tags, the
flagship subset, the comparison report and the pilot cost. No network and no paid call."""

from __future__ import annotations

import importlib.util
import json
import random
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "experiments" / "ai" / "x1_pilot"
for p in (ROOT / "src", PILOT, PILOT.parent, PILOT.parent / "x1"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from pts.ai_eval.adapters import MockAdapter, StaleRecord  # noqa: E402
from pts.ai_eval.runner import load_prompt, run_x1  # noqa: E402
from pts.ai_eval.synthetic import x1_filing  # noqa: E402


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sel = _load(PILOT / "select_sample.py", "x1_pilot_select")
tags = _load(PILOT / "tag_cases.py", "x1_pilot_tags")
sub = _load(PILOT / "make_subset.py", "x1_pilot_subset")
cmp_ = _load(PILOT / "compare.py", "x1_pilot_compare")
bd = _load(PILOT.parent / "x1" / "build_dataset.py", "x1_build_dataset_pilot")
_freeze = _load(PILOT.parent / "freeze.py", "x1_pilot_freeze_t")


# ---------------------------------------------------------------- sample selection


def _fake_meta(pool, gc_rows):
    sics = ["3674", "7372", "6311", "2834", "1311", "3560", "4911", "5961"]
    meta = {}
    for i, (t, _f) in enumerate(pool):
        meta[t] = {
            "cik": f"{1000 + i:010d}",
            "sic": sics[i % len(sics)],
            "fiscal_year_end": "0630" if i % 3 == 0 else "1231",
        }
    for j, r in enumerate(gc_rows):
        meta[r["ticker"]] = {"cik": r["cik"], "sic": "2834" if j % 4 else "6770", "fiscal_year_end": "1231"}
    return meta


def _fake_gc(n=8):
    return [
        {
            "ticker": f"GC{k}",
            "cik": f"{900000 + k:010d}",
            "accession": f"0000000000-26-{k:06d}",
            "form": "10-Q",
            "filed": f"2026-0{1 + k % 6}-15",
        }
        for k in range(n)
    ]


def test_pool_is_disjoint_from_confirmatory_track_a_and_ai_infra():
    pool = sel.read_pool(PILOT / "pool.txt")
    sel.check_pool(pool)  # raises if any name overlaps
    names = {t for t, _ in pool}
    assert not names & sel.confirmatory_tickers()
    assert not names & set(sel.AI_INFRA)
    assert {f for _, f in pool} == set(sel.STRATA)


def test_pool_with_a_confirmatory_name_is_refused():
    conf = sorted(sel.confirmatory_tickers())[0]
    with pytest.raises(SystemExit):
        sel.check_pool([(conf, "f"), ("ZZZZ", "p")])


def test_selection_is_reproducible_and_meets_quotas():
    pool = sel.read_pool(PILOT / "pool.txt")
    gc = _fake_gc()
    meta = _fake_meta(pool, gc)
    a = sel.select(pool, meta, gc, seed=sel.SEED)
    b = sel.select(pool, meta, gc, seed=sel.SEED)
    assert a == b
    assert len(a["primary"]) == 3 * sel.PER_STRATUM + sel.N_GOING_CONCERN
    assert all("=" in t for t in a["primary"][: sel.N_GOING_CONCERN])  # going-concern filings pinned first
    assert len(a["coverage"]["divisions"]) >= sel.MIN_DIVISIONS
    assert len(a["coverage"]["non_december_fiscal_year"]) >= sel.MIN_NON_DECEMBER
    assert not {p["ticker"] for p in a["picks"]} & sel.excluded()
    gc_picks = [p for p in a["picks"] if p["case"] == "going_concern"]
    assert all(meta[p["ticker"]]["sic"] != "6770" for p in gc_picks)  # no blank-cheque shells
    assert not set(a["reserve"]) & {p["ticker"] for p in a["picks"]}
    c = sel.select(pool, meta, gc, seed=sel.SEED + 1)
    assert c["primary"] != a["primary"]


def test_selection_stops_when_going_concern_filings_are_too_few():
    pool = sel.read_pool(PILOT / "pool.txt")
    gc = _fake_gc(1)
    with pytest.raises(SystemExit):
        sel.select(pool, _fake_meta(pool, gc), gc)


def test_selection_runs_offline_from_caches(tmp_path):
    pool = sel.read_pool(PILOT / "pool.txt")
    gc = _fake_gc()
    meta = _fake_meta(pool, gc)
    (tmp_path / "meta.json").write_text(json.dumps(meta))
    (tmp_path / "gc_hits.json").write_text(json.dumps(gc))
    (tmp_path / "ticker_map.json").write_text(json.dumps({}))
    out = sel.main(["--out", str(tmp_path)])
    text = (tmp_path / "pilot_tickers.txt").read_text()
    primary, reserve = bd.ticker_list(tmp_path / "pilot_tickers.txt")
    assert primary == [t.upper() for t in out["primary"]] and reserve == out["reserve"]
    man = json.loads((tmp_path / "sample_manifest.json").read_text())
    assert man["seed"] == sel.SEED and len(man["pool_sha256"]) == 64 and "# reserve" in text


def test_full_text_hits_are_parsed_one_row_per_ticker():
    payload = {
        "hits": {
            "hits": [
                {
                    "_id": "0001-26-000001:d.htm",
                    "_source": {
                        "form": "10-Q",
                        "file_date": "2026-05-01",
                        "display_names": ["Acme Bio Inc.  (ACMB, ACMBW)  (CIK 0000123456)"],
                    },
                },
                {
                    "_id": "0001-26-000002:d.htm",
                    "_source": {"form": "8-K", "display_names": ["X (XX) (CIK 0000000001)"]},
                },
            ]
        }
    }
    rows = sel.parse_gc_hits(payload)
    assert [r["ticker"] for r in rows] == ["ACMB", "ACMBW"]
    assert rows[0]["accession"] == "0001-26-000001" and rows[0]["cik"] == "0000123456"


def test_pinned_accession_overrides_the_seeded_draw(monkeypatch):
    sub_json = {
        "filings": {
            "recent": {
                "form": ["10-Q", "10-Q", "8-K"],
                "filingDate": ["2026-05-01", "2025-11-01", "2026-04-28"],
                "accessionNumber": ["A-1", "A-2", "A-3"],
                "primaryDocument": ["q1.htm", "q2.htm", "r.htm"],
                "items": ["", "", "2.02"],
            }
        }
    }
    monkeypatch.setattr(bd, "get_json", lambda url: sub_json)
    f, rel = bd.pick_filing("0000000001", "2026-01-01", "2026-12-31", random.Random(0), pin="A-2")
    assert f[2] == "A-2" and rel is None  # outside the date window, taken because it is pinned
    f, _ = bd.pick_filing("0000000001", "2026-01-01", "2026-12-31", random.Random(0))
    assert f[2] == "A-1"
    assert bd.pick_filing("0000000001", "2026-01-01", "2026-12-31", random.Random(0), pin="NOPE") == (
        None,
        None,
    )


# ---------------------------------------------------------------- a small synthetic pilot dataset


def _dataset(path: Path, n: int = 6, *, xbrl: bool = True) -> Path:
    (path / "docs").mkdir(parents=True, exist_ok=True)
    items, gold = [], {}
    for i in range(n):
        _fid, text, gfs = x1_filing(i, seed=3)
        did = f"C{i:02d}-periodic"
        if i == 1:
            text = text.replace("in thousands", "in millions") + "\nAmounts in thousands unless noted."
        (path / "docs" / f"{did}.txt").write_text(text)
        items.append(
            {
                "doc_id": did,
                "company_id": f"C{i:02d}",
                "ticker": f"T{i}",
                "kind": "periodic",
                "form": "10-K" if i == 2 else "10-Q",
                "file": f"docs/{did}.txt",
                "cut": False,
            }
        )
        rows = []
        for g in gfs:
            r = asdict(g)
            if xbrl and g.kind == "numeric" and g.status == "found":
                r["source"] = "xbrl"
            rows.append(r)
        gold[did] = rows
    (path / "items.json").write_text(json.dumps(items))
    (path / "gold.json").write_text(json.dumps(gold))
    return path


def _record(data: Path, runs: Path, model: str, responder, name: str | None = None) -> Path:
    from pts.ai_eval.datasets import load_x1

    items, cluster = load_x1(data)
    runs.mkdir(parents=True, exist_ok=True)
    out = runs / (name or f"x1_{model}.jsonl")
    run_x1(
        items,
        MockAdapter(responder, as_model=model),
        None,
        out,
        system=load_prompt("x1", "system.txt"),
        template=load_prompt("x1", "user.txt"),
        cluster=cluster,
    )
    return out


def _perfect(data: Path):
    from pts.ai_eval.datasets import load_x1

    run = _load(PILOT.parent / "run.py", "x1_pilot_runmod")
    by = {d: (t, g) for d, t, g, _a in load_x1(data)[0]}
    return lambda req: run._x1_answer(by[req.item_id][1], by[req.item_id][0], random.Random(0), False)


def _seal(folder: Path) -> None:
    if not (folder / "protocol.lock").exists():
        (folder / "protocol.lock").write_text(json.dumps(_freeze.lock("x1", folder)))


def _report(data: Path, runs: Path, hard: Path | None = None) -> dict:
    """The comparison report on sealed data, as PILOT.md runs it (seal first, then report)."""
    for f in [data] + ([hard] if hard else []):
        _seal(f)
    return cmp_.report(data, runs, hard)


def _unit_slip(data: Path):
    good = _perfect(data)

    def f(req):
        ans = json.loads(good(req))
        for v in ans["fields"].values():
            if v.get("unit") == "USD_thousands":
                v["unit"] = "USD_millions"
        return json.dumps(ans)

    return f


def test_cases_are_tagged_from_the_files(tmp_path):
    data = _dataset(tmp_path / "d")
    man = {"meta": {"T3": {"fiscal_year_end": "0930"}}, "picks": [{"ticker": "T4", "case": "going_concern"}]}
    (data / "sample_manifest.json").write_text(json.dumps(man))
    out = tags.tag(data)
    d = out["docs"]
    assert "unit_change" in d["C01-periodic"]
    assert "period_ambiguity" in d["C02-periodic"] and "period_ambiguity" in d["C03-periodic"]
    assert "going_concern" in d["C04-periodic"]
    assert "conflicting_figures" in out["untested"]  # no earnings release in this sample
    assert json.loads((data / "cases.json").read_text())["coverage"] == out["coverage"]


def test_flagship_subset_takes_going_concern_first_and_is_never_rewritten(tmp_path):
    data = _dataset(tmp_path / "d")
    (data / "sample_manifest.json").write_text(
        json.dumps({"picks": [{"ticker": "T5", "case": "going_concern"}]})
    )
    tags.tag(data)
    out = tmp_path / "hard"
    chosen = sub.make(data, out, 2)
    assert "C05-periodic" in chosen and len(chosen) == 2
    assert sub.make(data, tmp_path / "hard2", 2) == chosen  # seeded, reproducible
    assert set(json.loads((out / "gold.json").read_text())) == set(chosen)
    (out / "protocol.lock").write_text("{}")
    with pytest.raises(SystemExit):
        sub.make(data, out, 2)


def test_freeze_seals_the_pilot_files_when_present(tmp_path):
    fr = _load(PILOT.parent / "freeze.py", "x1_pilot_freeze")
    data = _dataset(tmp_path / "d")
    tags.tag(data)
    (data / "sample_manifest.json").write_text("{}")
    names = set(fr.sealed_files("x1", data))
    assert {"cases.json", "sample_manifest.json", "gold.json", "items.json"} <= names


# ---------------------------------------------------------------- the comparison report


def test_comparison_report_end_to_end(tmp_path):
    data = _dataset(tmp_path / "d")
    tags.tag(data)
    runs = tmp_path / "runs"
    _record(data, runs, "claude-sonnet-5-6", _perfect(data))
    _record(data, runs, "claude-haiku-5-5", _perfect(data))
    _record(data, runs, "gemini-3.5-flash-lite", _unit_slip(data))
    _record(data, runs, "claude-haiku-5-5", _perfect(data), name="x1_mock-perfect_claude-haiku-5-5.jsonl")
    rep = _report(data, runs)
    assert rep["exploratory"] is True
    assert set(rep["methods"]) == {"claude-sonnet-5-6", "claude-haiku-5-5", "gemini-3.5-flash-lite"}
    son = rep["methods"]["claude-sonnet-5-6"]
    assert son["all"]["correct"] == son["all"]["n"] and son["all"]["interval90_by_company"][1] == 1.0
    flash = rep["methods"]["gemini-3.5-flash-lite"]
    assert flash["outcomes"].get("wrong_unit", 0) >= 2
    assert any(s["outcome"] == "wrong_unit" for s in flash["systematic"])
    screen = rep["small_model_screen"]
    assert screen["claude-haiku-5-5"]["worth_confirming_for_routine_fields"] is True
    assert screen["gemini-3.5-flash-lite"]["worth_confirming_for_routine_fields"] is False
    assert rep["xbrl_coverage"]["answered_by_xbrl"] > 0
    md = cmp_.markdown(rep)
    assert md.startswith("# X1 pilot report (exploratory)") and "production" in md


def test_comparison_refuses_answers_recorded_for_another_document(tmp_path):
    data = _dataset(tmp_path / "d")
    runs = tmp_path / "runs"
    _record(data, runs, "claude-haiku-5-5", _perfect(data))
    p = data / "docs" / "C00-periodic.txt"
    p.write_text(p.read_text() + "\nA restated line.")
    with pytest.raises(StaleRecord):
        _report(data, runs)


def test_flagship_is_scored_on_its_subset(tmp_path):
    data = _dataset(tmp_path / "d")
    (data / "sample_manifest.json").write_text(
        json.dumps({"picks": [{"ticker": "T5", "case": "going_concern"}]})
    )
    tags.tag(data)
    hard = tmp_path / "hard"
    chosen = sub.make(data, hard, 2)
    runs = tmp_path / "runs"
    _record(data, runs, "claude-sonnet-5-6", _perfect(data))
    _record(hard, runs, "claude-opus-5-6", _perfect(hard))
    rep = _report(data, runs, hard)
    assert rep["methods"]["claude-opus-5-6"]["data"] == str(hard)
    assert set(rep["flagship_subset"]) == {"claude-sonnet-5-6", "claude-opus-5-6"}
    n_hard = sum(len(json.loads((hard / "gold.json").read_text())[d]) for d in chosen)
    assert rep["flagship_subset"]["claude-opus-5-6"]["n"] <= n_hard


# ---------------------------------------------------------------- cost


def test_checklist_prepaid_cash_and_token_estimates():
    checklist = (ROOT / "docs/phase6_7/EXECUTION_CHECKLIST_REV5_4.md").read_text()
    assert "$5.59" not in checklist and "$45.64" not in checklist
    assert "$10.00 in prepaid cash" in checklist
    tokens = [(2.46, 5.38), (4.39, 8.35), (3.69, 7.23), (3.74, 7.72), (4.11, 9.39)]
    for month, (typical, upper) in enumerate(tokens, start=1):
        row = next(line for line in checklist.splitlines() if line.startswith(f"| M{month} |"))
        assert row.endswith(f"| ${typical:.2f} | ${upper:.2f} | $10.00 |")
    assert "| Total | | $18.39 | $38.07 | $50.00 |" in checklist


def test_pilot_upper_cost_is_under_five_dollars(tmp_path, monkeypatch):
    costs = _load(ROOT / "scripts" / "x1_pilot_costs.py", "x1_pilot_costs_test")
    monkeypatch.setattr(costs, "OUT", tmp_path / "c.json")
    r = costs.main()
    assert r["totals"]["upper_token_usd"] < 5.0 and r["totals"]["upper_within_target"]
    assert r["totals"]["typical_token_usd"] < r["totals"]["upper_token_usd"]
    # revision 5.5: Google is prepaid too, so cash is two $5 minimums, and the four amounts are apart
    t = r["totals"]
    assert t["cash_paid_upper_usd"] == 10.0
    for prov in ("anthropic", "google"):
        assert 0 <= t["credit_left_at_upper_usd"][prov] <= t["credit_left_at_typical_usd"][prov] <= 5.0
    assert set(r["four_amounts"]) == {"token_spend", "prepaid_cash", "credit_left", "enforced_caps"}
    assert r["five_month_plan_cash_with_google_prepay_usd"] == 50.0
    assert {a["model"] for a in r["arms"]} == {
        "claude-haiku-5-5",
        "gemini-3.5-flash-lite",
        "claude-sonnet-5-6",
        "claude-opus-5-6",
    }


# ---------------------------------------------------------------- second review of revision 5.4


def _wrong_everywhere(data: Path, item: str, field: str):
    good = _perfect(data)

    def f(req):
        ans = json.loads(good(req))
        if req.item_id == item and field in ans["fields"]:
            v = ans["fields"][field]
            if isinstance(v.get("value"), (int, float)):
                v["value"] = v["value"] * 3 + 7
        return json.dumps(ans)

    return f


def _numeric_field(data: Path, item: str) -> str:
    gold = json.loads((data / "gold.json").read_text())[item]
    return next(
        g["field_id"]
        for g in gold
        if g["kind"] == "numeric" and g["status"] == "found" and g.get("source") == "xbrl"
    )


def test_every_model_wrong_counts_only_the_models_that_answered(tmp_path):
    """The flagship sees only the hard documents: a row the other three all miss must still be listed
    (before the fix, n == len(llm) counted Opus too and the list came out empty)."""
    data = _dataset(tmp_path / "d")
    (data / "sample_manifest.json").write_text(
        json.dumps({"picks": [{"ticker": "T5", "case": "going_concern"}]})
    )
    tags.tag(data)
    hard = tmp_path / "hard"
    chosen = sub.make(data, hard, 2)
    item = next(d for d in json.loads((data / "gold.json").read_text()) if d not in chosen)
    field = _numeric_field(data, item)
    runs = tmp_path / "runs"
    for m in ("claude-haiku-5-5", "gemini-3.5-flash-lite", "claude-sonnet-5-6"):
        _record(data, runs, m, _wrong_everywhere(data, item, field))
    _record(hard, runs, "claude-opus-5-6", _perfect(hard))
    rep = _report(data, runs, hard)
    assert {"item": item, "field": field, "models": 3} in rep["every_model_wrong"]
    assert f"{item} {field} (3 models)" in cmp_.markdown(rep)


def test_every_model_wrong_needs_two_models_and_ignores_the_rule_baseline():
    def row(item, outcome):
        return {"item_id": item, "field_id": "revenue", "outcome": outcome}

    one = {"claude-haiku-5-5": [row("A", "wrong_value")], "regex": [row("A", "wrong_value")]}
    assert cmp_.every_model_wrong(one) == []  # one model is not "every model"
    mixed = {
        "claude-haiku-5-5": [row("A", "wrong_value"), row("B", "wrong_unit")],
        "claude-sonnet-5-6": [row("A", "correct"), row("B", "wrong_value")],
        "claude-opus-5-6": [row("B", "truncated")],  # a cut-off answer is not an answer
    }
    assert cmp_.every_model_wrong(mixed) == [{"item": "B", "field": "revenue", "models": 2}]


def test_unverified_gold_is_left_out_and_counted(tmp_path):
    """A field the owner's audit disputed (verified: false) is not scored: a model that disagrees
    with disputed gold would otherwise show as wrong in the shares, errors and the screen."""
    data = _dataset(tmp_path / "d")
    gold = json.loads((data / "gold.json").read_text())
    item = sorted(gold)[0]
    field = _numeric_field(data, item)
    for doc in gold.values():
        for g in doc:
            if g["field_id"] == field:
                g["verified"] = False
    (data / "gold.json").write_text(json.dumps(gold))
    n_unv = sum(g["field_id"] == field for doc in gold.values() for g in doc)
    runs = tmp_path / "runs"
    _record(data, runs, "claude-sonnet-5-6", _perfect(data))
    for m in ("claude-haiku-5-5", "gemini-3.5-flash-lite"):
        _record(data, runs, m, _wrong_everywhere(data, item, field))
    rep = _report(data, runs)
    for m, d in rep["methods"].items():
        assert d["unverified_gold_rows"] == n_unv, m
        assert d["all"]["correct"] == d["all"]["n"], m  # the disputed row is not scored
        assert d["outcomes"].get("wrong_value", 0) == 0, m
        assert not d["systematic"], m
    assert {"item": item, "field": field} in rep["unverified_gold"]
    assert rep["every_model_wrong"] == []
    assert rep["small_model_screen"]["claude-haiku-5-5"]["routine_errors"] == 0
    assert "Unverified gold, left out" in cmp_.markdown(rep)


def test_interval_is_clustered_by_company_not_by_field(tmp_path):
    """Fields of one company are not independent: with 6 companies the lower bound for a perfect
    score is the 6-cluster bound, far below what about 60 independent fields would give."""
    from pts.ai_eval.scoring import exact_bounds

    data = _dataset(tmp_path / "d")
    runs = tmp_path / "runs"
    _record(data, runs, "claude-sonnet-5-6", _perfect(data))
    a = _report(data, runs)["methods"]["claude-sonnet-5-6"]["all"]
    assert a["companies"] == 6 and a["n"] > 6
    lo = a["interval90_by_company"][0]
    assert lo == pytest.approx(round(exact_bounds(6, 6)[0], 3))
    assert lo < exact_bounds(a["n"], a["n"], conf=0.975)[0] - 0.2  # the old field-level bound
    assert "clustered by company" in cmp_.markdown(_report(data, runs))


def test_cap_stop_is_one_line_and_keeps_recorded_answers(tmp_path, monkeypatch):
    """The step 9 smoke runs stop at the run cap: one line, exit code 1, no traceback."""
    from pts.ai_eval import runner
    from pts.ai_eval.budget import BudgetExceeded

    run = _load(PILOT.parent / "run.py", "x1_pilot_run_cap")

    def stop(*a, **k):
        raise BudgetExceeded("call X1-abc could cost $0.0042; $0.0001 left under the caps")

    monkeypatch.setattr(run, "run_x1", stop)
    monkeypatch.setattr(runner, "run_x1", stop)
    with pytest.raises(SystemExit) as e:
        run.main(["--exp", "x1", "--synthetic", "--n", "2", "--out", str(tmp_path / "o")])
    msg = str(e.value.code)
    assert msg.startswith("stopped at the cap: call X1-abc") and "\n" not in msg
    assert e.value.__suppress_context__  # no chained traceback


def test_select_sample_reads_x1s_ticker_list_even_when_x2s_module_is_loaded(monkeypatch):
    """Reproduces the order bug: once x2/build_dataset.py is imported as build_dataset, a plain
    import in select_sample.py picked it up. The pilot now loads x1's module by its path."""
    spec = importlib.util.spec_from_file_location("build_dataset", PILOT.parent / "x2" / "build_dataset.py")
    x2 = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "build_dataset", x2)
    spec.loader.exec_module(x2)
    monkeypatch.delitem(sys.modules, "x1_build_dataset_for_pilot", raising=False)
    fresh = _load(PILOT / "select_sample.py", "x1_pilot_select_fresh")
    primary, reserve = bd.ticker_list(PILOT.parent / "x1" / "sample_tickers.txt")
    assert fresh.confirmatory_tickers() == {t.partition("=")[0] for t in primary + reserve}
    assert sys.modules["x1_build_dataset_for_pilot"].__file__.endswith("x1/build_dataset.py")
