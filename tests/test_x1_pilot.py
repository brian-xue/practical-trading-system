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
    rep = cmp_.report(data, runs)
    assert rep["exploratory"] is True
    assert set(rep["methods"]) == {"claude-sonnet-5-6", "claude-haiku-5-5", "gemini-3.5-flash-lite"}
    son = rep["methods"]["claude-sonnet-5-6"]
    assert son["all"]["correct"] == son["all"]["n"] and son["all"]["interval95"][1] == 1.0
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
        cmp_.report(data, runs)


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
    rep = cmp_.report(data, runs, hard)
    assert rep["methods"]["claude-opus-5-6"]["data"] == str(hard)
    assert set(rep["flagship_subset"]) == {"claude-sonnet-5-6", "claude-opus-5-6"}
    n_hard = sum(len(json.loads((hard / "gold.json").read_text())[d]) for d in chosen)
    assert rep["flagship_subset"]["claude-opus-5-6"]["n"] <= n_hard


# ---------------------------------------------------------------- cost


def test_pilot_upper_cost_is_under_five_dollars(tmp_path, monkeypatch):
    costs = _load(ROOT / "scripts" / "x1_pilot_costs.py", "x1_pilot_costs_test")
    monkeypatch.setattr(costs, "OUT", tmp_path / "c.json")
    r = costs.main()
    assert r["totals"]["upper_token_usd"] < 5.0 and r["totals"]["upper_within_target"]
    assert r["totals"]["typical_token_usd"] < r["totals"]["upper_token_usd"]
    assert {a["model"] for a in r["arms"]} == {
        "claude-haiku-5-5",
        "gemini-3.5-flash-lite",
        "claude-sonnet-5-6",
        "claude-opus-5-6",
    }
