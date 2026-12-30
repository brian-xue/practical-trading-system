"""Score X6 from answers.jsonl, quiz.json and (owner-entered) grades.

Short answers are graded by the owner against the key in grades.csv (doc_id, qid, correct 0/1),
written by grade.py from a blind sheet (revision 5.2), so the condition is never shown; a grade
missing for an answered question stops scoring with a list instead of shrinking the count. A
second pass by a model is allowed only as a check, never
as the grade. Outputs per condition: reading time (log scale, with the design's learning-effect
correction), quiz accuracy, risks recalled out of the risk key, and the forecast Brier score.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import sys as _sys
from collections import defaultdict
from pathlib import Path

_sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from freeze import require_materials

sys.path.insert(0, str(Path(__file__).resolve().parent))
from design import estimate


def summarise(
    plan: dict,
    answers: list[dict],
    grades: dict[tuple[str, str], int],
    risk_hits: dict[str, int],
    risk_n: dict[str, int],
    outcomes: dict[str, int],
) -> dict:
    times = {}
    by = defaultdict(lambda: defaultdict(list))
    for r in answers:
        t, k = r["doc_id"].rsplit("-", 1)
        times[(t, int(k))] = r["seconds"]
        c = r["condition"]
        qs = [grades[(r["doc_id"], q)] for q in r["answers"] if (r["doc_id"], q) in grades]
        by[c]["quiz"].append(sum(qs) / len(qs) if qs else float("nan"))
        by[c]["risk_recall"].append(risk_hits.get(r["doc_id"], 0) / max(risk_n.get(r["doc_id"], 1), 1))
        if r["doc_id"] in outcomes and not r.get("remembers_results"):
            p = float(r["forecast_beat_prob"])
            by[c]["brier"].append((p - outcomes[r["doc_id"]]) ** 2)
    res = {
        c: {k: (sum(v) / len(v) if v else None) for k, v in m.items()} | {"n_docs": len(m["quiz"])}
        for c, m in by.items()
    }
    if len(times) == 2 * len(plan["companies"]):
        res["reading_time"] = estimate(times, plan["companies"])
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x6")
    a = ap.parse_args(argv)
    d = Path(a.data)
    require_materials(d)  # revision 5.4
    plan = json.loads((d / "assignment.json").read_text())
    answers = [json.loads(x) for x in (d / "answers.jsonl").read_text().splitlines() if x.strip()]
    grades, rh, rn = {}, {}, {}
    with (d / "grades.csv").open() as fh:
        rows = list(csv.DictReader(fh))
    bad = [
        f"{r['doc_id']} {r['qid']}: {r.get('correct')!r}"
        for r in rows
        if not str(r.get("correct", "")).strip().isdigit()
    ]
    have = {(r["doc_id"], r["qid"]) for r in rows}
    bad += [
        f"{x['doc_id']} {q}: no grade" for x in answers for q in x["answers"] if (x["doc_id"], q) not in have
    ]
    quiz = json.loads((d / "quiz.json").read_text()) if (d / "quiz.json").exists() else {}
    bad += [
        f"{x['doc_id']} RISKS: no grade"
        for x in answers
        if quiz.get(x["doc_id"], {}).get("risks") and (x["doc_id"], "RISKS") not in have
    ]
    if bad:
        raise SystemExit(
            f"grades.csv has {len(bad)} problems (grade.py --finish checks them):\n  " + "\n  ".join(bad)
        )
    for r in rows:
        if r["qid"] == "RISKS":
            rh[r["doc_id"]], rn[r["doc_id"]] = int(r["correct"]), int(r.get("of", 1) or 1)
        else:
            grades[(r["doc_id"], r["qid"])] = int(r["correct"])
    outcomes = json.loads((d / "outcomes.json").read_text()) if (d / "outcomes.json").exists() else {}
    print(json.dumps(summarise(plan, answers, grades, rh, rn, outcomes), indent=1))


if __name__ == "__main__":
    main()
