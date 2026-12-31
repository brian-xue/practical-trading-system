"""Compare every method in the X1 pilot from the saved answers, at no cost (run after the runs).

  uv run python experiments/ai/x1_pilot/compare.py --data runs/ai/x1_pilot \
      --hard-data runs/ai/x1_pilot_hard --runs runs/ai/out_pilot

Revision 5.4 (2026-12-30). The pilot is exploratory: this script describes, it decides nothing. With
about 14 companies every interval is wide, so no line here is a pass, a fail or evidence that a model
is fit for production. It replays each saved answer file (``x1_<model>.jsonl`` from a paid run,
``x1_regex_<model>.jsonl`` from the rule baseline) through the same scorer the confirmatory study
uses; a saved answer is replayed only for the document and prompt it answered (revision 5.4 binding),
so an answer from another dataset cannot be scored here. It writes pilot_report.json and
pilot_report.md next to the runs:

- per method: correct share with a 90% interval clustered by company (the confirmatory scorer's
  ``cluster_bootstrap``: fields of one company are not independent), by gold source and document kind, by
  difficult case (cases.json), outcome counts (wrong value, unit, period, unsupported quote, false
  abstention, invented value), truncated answers, going-concern recall, cost from the saved records;
- XBRL coverage: how many of the asked fields XBRL can answer at all (the deterministic baseline);
- systematic errors: a (field, outcome) pair seen at least twice for a method, and fields that every
  model which answered them got wrong (at least two models), which point at the gold or the prompt
  before they point at the models;
- unverified gold: XBRL fields the owner's audit disputed (``verified: false``) are left out of every
  share, error count and screen, and counted and listed instead, as the confirmatory scorer does;
- the flagship subset: every method on the same hard documents as the flagship;
- the small-model question: on routine fields (XBRL-tagged, periodic reports), does a cheap model make
  at most one error more than the mid-tier model and no unit or period error? Revision 5.5: both are
  counted on identical document-field pairs; the cheap model's cut-off and missing answers count as
  errors, and pairs the mid-tier model could not answer are left out of both and counted. The answer
  is a "worth confirming" flag for the larger study, never a verdict.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "src"))

from pts.ai_eval.adapters import PRICES, RecordedAdapter  # noqa: E402
from pts.ai_eval.datasets import load_x1  # noqa: E402
from pts.ai_eval.runner import load_prompt, run_x1  # noqa: E402
from pts.ai_eval.scoring import cluster_bootstrap  # noqa: E402


def _load_freeze():
    """experiments/ai/freeze.py, loaded by its path so no other module named freeze is picked up."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("x1_pilot_freeze", HERE.parent / "freeze.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_inputs(data: Path, hard: Path | None) -> None:
    """Revision 5.5: refuse (SystemExit) a report on data whose seal no longer matches, and a
    flagship subset that is not a faithful copy of the main data. Every hard document must be in
    the main item list with the same entry, the same text and the same gold, so a shared
    observation is the same observation in both folders."""
    fr = _load_freeze()
    for folder in [data] + ([hard] if hard else []):
        bad = fr.verify("x1", Path(folder))
        if bad:
            raise SystemExit(f"{folder}: seal does not match ({', '.join(bad)}); no report written")
    if not hard:
        return
    items = {i["doc_id"]: i for i in json.loads((data / "items.json").read_text())}
    gold = json.loads((data / "gold.json").read_text())
    h_gold = json.loads((hard / "gold.json").read_text())
    problems = []
    for it in json.loads((hard / "items.json").read_text()):
        d = it["doc_id"]
        if items.get(d) != it:
            problems.append(f"{d}: item entry differs or is missing")
            continue
        if (hard / it["file"]).read_bytes() != (data / items[d]["file"]).read_bytes():
            problems.append(f"{d}: document text differs")
        if h_gold.get(d) != gold.get(d):
            problems.append(f"{d}: gold differs")
    extra = set(h_gold) - {i["doc_id"] for i in json.loads((hard / "items.json").read_text())}
    if extra:
        problems.append(f"gold for documents not in the subset: {sorted(extra)}")
    if problems:
        raise SystemExit("flagship subset does not match the main data: " + "; ".join(problems))


GOOD = {"correct", "correct_abstention"}
SKIP = {"truncated", "gold_invalid"}
ERRORS = (
    "wrong_value",
    "wrong_unit",
    "wrong_period",
    "unsupported",
    "false_abstention",
    "hallucination",
    "schema_failure",
)
CHEAP = ("claude-haiku-5-5", "gemini-3.5-flash-lite", "gpt-6-luna")
MID = "claude-sonnet-5-6"
FLAGSHIP = "claude-opus-5-6"
FILE = re.compile(r"^x1_(regex_)?(.+)\.jsonl$")


def methods(runs: Path) -> list[tuple[str, str, Path]]:
    """(method name, model used for the binding, file) for every saved answer file."""
    out = []
    for p in sorted(Path(runs).glob("x1_*.jsonl")):
        m = FILE.match(p.name)
        if not m or p.name.endswith("_cost_log.jsonl") or m.group(2) not in PRICES:
            continue  # mock runs and logs are not methods
        out.append(("regex" if m.group(1) else m.group(2), m.group(2), p))
    return out


def replay(data: Path, model: str, path: Path) -> tuple[list[dict], list[str]]:
    """Scores a saved answer file again. Revision 5.6: a document with no saved answer is left out
    and returned in the second list, so the report names it; the paired screen counts its fields
    as missing answers, which is the existing missing-answer penalty."""
    items, cluster = load_x1(Path(data))
    saved = set()
    for line in Path(path).read_text().splitlines():
        if line.strip():
            saved.add(json.loads(line)["item_id"])
    missing = sorted(it[0] for it in items if it[0] not in saved)
    items = [it for it in items if it[0] in saved]
    if not items:
        return [], missing
    sysmsg, tmpl = load_prompt("x1", "system.txt"), load_prompt("x1", "user.txt")
    with tempfile.TemporaryDirectory() as tmp:
        res = run_x1(
            items,
            RecordedAdapter(str(path), model),
            None,
            Path(tmp) / "replay.jsonl",
            system=sysmsg,
            template=tmpl,
            cluster=cluster,
        )
    return res["rows"], missing


def share(rows: list[dict]) -> dict:
    """Correct share with the confirmatory scorer's 90% interval over whole companies (rows carry the
    company as ``filing_id``), so ten fields of one company count as one cluster, not ten trials."""
    rs = [r for r in rows if r["outcome"] not in SKIP]
    k = sum(r["outcome"] in GOOD for r in rs)
    groups: dict[str, list[int]] = {}
    for r in rs:
        groups.setdefault(str(r.get("filing_id", r["item_id"])), []).append(int(r["outcome"] in GOOD))
    _m, lo, hi = cluster_bootstrap(groups) if rs else (None, None, None)
    return {
        "n": len(rs),
        "correct": k,
        "companies": len(groups),
        "share": round(k / len(rs), 3) if rs else None,
        "interval90_by_company": [round(lo, 3), round(hi, 3)] if rs else None,
    }


def going_concern(rows: list[dict]) -> dict:
    gc = [r for r in rows if r["field_id"] == "going_concern_language" and r["outcome"] not in SKIP]
    pos = [r for r in gc if str(r.get("gold_label")).lower() == "yes"]
    neg = [r for r in gc if str(r.get("gold_label")).lower() == "no"]
    return {
        "positives": len(pos),
        "recall": round(sum(r["outcome"] == "correct" for r in pos) / len(pos), 3) if pos else None,
        "negatives": len(neg),
        "false_positives": sum(str(r.get("pred_label")).lower() == "yes" for r in neg),
    }


def describe(rows: list[dict], cases: dict) -> dict:
    out = {"all": share(rows), "outcomes": dict(Counter(r["outcome"] for r in rows))}
    out["by_group"] = {}
    for g in sorted({f"{r['source']}/{r['doc_kind']}" for r in rows}):
        out["by_group"][g] = share([r for r in rows if f"{r['source']}/{r['doc_kind']}" == g])
    tags = sorted({t for ts in cases.values() for t in ts})
    out["by_case"] = {t: share([r for r in rows if t in cases.get(r["item_id"], [])]) for t in tags}
    errs = Counter((r["field_id"], r["outcome"]) for r in rows if r["outcome"] in ERRORS)
    out["systematic"] = [
        {"field": f, "outcome": o, "count": n} for (f, o), n in sorted(errs.items()) if n >= 2
    ]
    out["going_concern"] = going_concern(rows)
    out["truncated_items"] = sorted({r["item_id"] for r in rows if r["outcome"] == "truncated"})
    return out


def cost(path: Path) -> float:
    return round(sum(json.loads(x).get("usd") or 0.0 for x in path.read_text().splitlines() if x.strip()), 4)


def routine(rows: list[dict]) -> list[dict]:
    return [
        r for r in rows if r["source"] == "xbrl" and r["doc_kind"] == "periodic" and r["outcome"] not in SKIP
    ]


def _is_routine(r: dict) -> bool:
    return r["source"] == "xbrl" and r["doc_kind"] == "periodic"


def _paired(ref: list[dict], cand: list[dict], keep) -> dict:
    """Revision 5.5: the two models on identical (document, field) pairs. The reference's scorable
    answers define the pairs; a pair the reference could not answer is left out of both and counted.
    On each pair the candidate either answered (scored), was cut off (truncated) or has no row
    (missing); both count as errors for the candidate, because a field it did not answer is not a
    field it got right. Rows the candidate has outside the reference's pairs are counted as
    unmatched and never scored."""
    ref_rows = {(r["item_id"], r["field_id"]): r for r in ref if keep(r) and r["outcome"] != "gold_invalid"}
    cand_rows = {(r["item_id"], r["field_id"]): r for r in cand if keep(r) and r["outcome"] != "gold_invalid"}
    pairs = sorted(k for k, r in ref_rows.items() if r["outcome"] not in SKIP)
    ref_unanswered = sorted(k for k, r in ref_rows.items() if r["outcome"] in SKIP)
    truncated = [k for k in pairs if k in cand_rows and cand_rows[k]["outcome"] in SKIP]
    missing = [k for k in pairs if k not in cand_rows]
    answered = [k for k in pairs if k in cand_rows and cand_rows[k]["outcome"] not in SKIP]
    wrong_answered = [k for k in answered if cand_rows[k]["outcome"] not in GOOD]
    return {
        "pairs_compared": len(pairs),
        "candidate_answered": len(answered),
        "candidate_truncated": len(truncated),
        "candidate_missing": len(missing),
        "candidate_errors_when_answered": len(wrong_answered),
        "candidate_errors": len(wrong_answered) + len(truncated) + len(missing),
        "reference_errors": sum(ref_rows[k]["outcome"] not in GOOD for k in pairs),
        "reference_errors_where_both_answered": sum(ref_rows[k]["outcome"] not in GOOD for k in answered),
        "reference_unanswered_left_out": len(ref_unanswered),
        "candidate_unmatched_rows": len(set(cand_rows) - set(ref_rows)),
        "unit_or_period_errors": sum(_unit_or_period(cand_rows[k]) for k in answered),
    }


VETO = {"unit", "scale", "period"}


def _unit_or_period(r: dict) -> bool:
    """Revision 5.6: a unit, scale or period error counts for the veto even when the value is also
    wrong (a prior-year figure, or the right digits at the wrong scale)."""
    return r["outcome"] in ("wrong_unit", "wrong_period") or bool(VETO & set(r.get("violations", ())))


def small_model_screen(by_method: dict[str, list[dict]]) -> dict:
    """Does a cheap model make at most one error more than the mid-tier model on routine fields,
    and no unit or period error? Revision 5.5: counted on identical document-field pairs, with the
    cheap model's truncated and missing answers counted as errors, so a model cannot look as good by
    answering fewer fields. The threshold (one error more, no unit or period error) is unchanged."""
    if MID not in by_method:
        return {"note": f"no {MID} run; the screen needs the mid-tier model"}
    out = {}
    for m in CHEAP:
        if m not in by_method:
            continue
        rt = _paired(by_method[MID], by_method[m], _is_routine)
        man = _paired(by_method[MID], by_method[m], lambda r: r["source"] == "manual")
        out[m] = {
            "routine_fields": rt["pairs_compared"],
            "routine_errors": rt["candidate_errors"],
            "mid_tier_routine_errors": rt["reference_errors"],
            "unit_or_period_errors": rt["unit_or_period_errors"],
            "worth_confirming_for_routine_fields": rt["pairs_compared"] > 0
            and rt["candidate_errors"] <= rt["reference_errors"] + 1
            and rt["unit_or_period_errors"] == 0,
            "routine_coverage": rt,
            "manual_field_errors": man["candidate_errors"],
            "mid_tier_manual_field_errors": man["reference_errors"],
            "manual_coverage": man,
        }
    return out


def xbrl_coverage(data: Path) -> dict:
    gold = json.loads((Path(data) / "gold.json").read_text())
    rows = [r for rs in gold.values() for r in rs]
    gx = (
        json.loads((Path(data) / "gold_xbrl.json").read_text())
        if (Path(data) / "gold_xbrl.json").exists()
        else {}
    )
    not_in_text = sum(not v.get("in_text") for g in gx.values() for v in g.values())
    n_xbrl = sum(r.get("source") == "xbrl" for r in rows)
    return {
        "fields_scored": len(rows),
        "answered_by_xbrl": n_xbrl,
        "need_text_reading": len(rows) - n_xbrl,
        "xbrl_values_not_in_text_sent": not_in_text,
    }


def report(data: Path, runs: Path, hard: Path | None = None) -> dict:
    data, runs = Path(data), Path(runs)
    hard = Path(hard) if hard else None
    check_inputs(data, hard)
    cases = json.loads((data / "cases.json").read_text())["docs"] if (data / "cases.json").exists() else {}
    hard_ids = (
        set(json.loads((hard / "cases.json").read_text())["docs"])
        if hard and (hard / "cases.json").exists()
        else set()
    )
    by_method, out = {}, {"exploratory": True, "methods": {}}
    unverified: set[tuple[str, str]] = set()
    for name, model, path in methods(runs):
        src = hard if (name == FLAGSHIP and hard) else data
        replayed, missing_docs = replay(src, model, path)
        # Disputed XBRL gold is reported, not scored: it would count a right answer as wrong.
        rows = [r for r in replayed if r.get("verified", True)]
        unverified |= {(r["item_id"], r["field_id"]) for r in replayed if not r.get("verified", True)}
        by_method[name] = rows
        d = describe(rows, cases)
        d["unverified_gold_rows"] = len(replayed) - len(rows)
        d["documents_without_saved_answers"] = missing_docs
        d["cost_usd"] = cost(path)
        d["data"] = str(src)
        summ = path.with_suffix(".summary.json")
        if summ.exists():
            d["run_to_run"] = json.loads(summ.read_text()).get("run_to_run")
        out["methods"][name] = d
    out["xbrl_coverage"] = xbrl_coverage(data)
    out["unverified_gold"] = [{"item": i, "field": f} for i, f in sorted(unverified)]
    out["every_model_wrong"] = every_model_wrong(by_method)
    if hard_ids:
        out["flagship_subset"] = {
            m: share([r for r in rows if r["item_id"] in hard_ids]) for m, rows in sorted(by_method.items())
        }
    out["small_model_screen"] = small_model_screen(by_method)
    out["untested_cases"] = json.loads((data / "cases.json").read_text()).get("untested", []) if cases else []
    return out


def every_model_wrong(by_method: dict[str, list[dict]]) -> list[dict]:
    """Rows that every model which answered them got wrong, where at least two models answered. The
    flagship sees only the hard documents, so the count is per row, over the models that scored it
    (a truncated or invalid-gold row is not an answer); the rule baseline is not a model."""
    answered, wrong = Counter(), Counter()
    for m, rows in by_method.items():
        if m == "regex":
            continue
        for r in rows:
            if r["outcome"] in SKIP:
                continue
            key = (r["item_id"], r["field_id"])
            answered[key] += 1
            wrong[key] += r["outcome"] not in GOOD
    return [
        {"item": i, "field": f, "models": answered[(i, f)]}
        for (i, f) in sorted(answered)
        if answered[(i, f)] >= 2 and wrong[(i, f)] == answered[(i, f)]
    ]


def markdown(rep: dict) -> str:
    lines = [
        "# X1 pilot report (exploratory)",
        "",
        "About 14 companies: every interval below is wide. Nothing here is a pass, a fail or a sign of "
        "production readiness; it points at errors to fix and questions for the larger study.",
        "",
        "Intervals are 90%, clustered by company (fields of one company are not independent).",
        "",
        "| Method | Correct | Companies | 90% interval | Truncated | Unverified gold left out | Cost (USD) |",
        "|---|---|---|---|---|---|---|",
    ]
    for m, d in rep["methods"].items():
        a = d["all"]
        iv = a["interval90_by_company"]
        iv = f"{iv[0]:.2f} to {iv[1]:.2f}" if iv else "n/a"
        lines.append(
            f"| {m} | {a['correct']} of {a['n']} | {a['companies']} | {iv} | {len(d['truncated_items'])} "
            f"| {d['unverified_gold_rows']} | {d['cost_usd']:.4f} |"
        )
    for m, d in rep["methods"].items():
        if d.get("documents_without_saved_answers"):
            lines.append(
                f"\n{m} has no saved answer for {', '.join(d['documents_without_saved_answers'])}; "
                "the screen counts those fields as missing answers (errors)."
            )
    c = rep["xbrl_coverage"]
    lines += [
        "",
        f"XBRL answers {c['answered_by_xbrl']} of {c['fields_scored']} scored fields; "
        f"{c['need_text_reading']} need reading the text.",
        "",
    ]
    for m, d in rep["methods"].items():
        lines.append(f"## {m}")
        lines.append(
            "By case: " + ", ".join(f"{t} {v['correct']}/{v['n']}" for t, v in d["by_case"].items() if v["n"])
        )
        lines.append(
            "Errors: " + ", ".join(f"{k} {v}" for k, v in sorted(d["outcomes"].items()) if k in ERRORS)
        )
        if d["systematic"]:
            lines.append(
                "Repeated: "
                + ", ".join(f"{s['field']} {s['outcome']} x{s['count']}" for s in d["systematic"])
            )
        gc = d["going_concern"]
        lines.append(
            f"Going concern: {gc['positives']} positive(s), recall {gc['recall']}, "
            f"{gc['false_positives']} false positive(s) of {gc['negatives']}"
        )
        lines.append("")
    if rep.get("every_model_wrong"):
        lines.append(
            "Every model that answered got it wrong (check the gold first): "
            + ", ".join(f"{x['item']} {x['field']} ({x['models']} models)" for x in rep["every_model_wrong"])
        )
    if rep.get("unverified_gold"):
        lines.append(
            "Unverified gold, left out of every figure above: "
            + ", ".join(f"{x['item']} {x['field']}" for x in rep["unverified_gold"])
        )
    if rep.get("untested_cases"):
        lines.append("Difficult cases the sample did not reach: " + ", ".join(rep["untested_cases"]))
    lines.append("")
    lines.append("Small-model screen (routine fields; worth confirming, not a verdict):")
    for m, s in rep["small_model_screen"].items():
        lines.append(f"- {m}: {s}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x1_pilot")
    ap.add_argument("--hard-data", default="runs/ai/x1_pilot_hard")
    ap.add_argument("--runs", default="runs/ai/out_pilot")
    a = ap.parse_args(argv)
    hard = Path(a.hard_data) if Path(a.hard_data).exists() else None
    rep = report(Path(a.data), Path(a.runs), hard)
    (Path(a.runs) / "pilot_report.json").write_text(json.dumps(rep, indent=1, default=str))
    (Path(a.runs) / "pilot_report.md").write_text(markdown(rep))
    print(markdown(rep))
    return rep


if __name__ == "__main__":
    main()
