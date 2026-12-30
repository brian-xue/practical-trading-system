"""Blind grading sheet for X6 (revision 5.2).

answers.jsonl stores each answer next to its condition ("ai" or "plain"), and a document id tells
the owner which company and filing it was, so grading from that file shows which answers came
after a summary. This tool writes a sheet with neither: every quiz answer and every risk list gets
an opaque row number, the rows are shuffled across documents with a fixed seed, and the mapping
back to document and question is kept in grading_map.json, which the owner does not need to open.

  uv run python experiments/ai/x6/grade.py --data runs/ai/x6            # writes grading_sheet.csv
  # fill the "correct" column: 1 or 0 for a question; for a risk row, how many key risks you named
  uv run python experiments/ai/x6/grade.py --data runs/ai/x6 --finish   # writes grades.csv

The owner read the documents, so memory can still hint at the condition; the sheet removes the
written cue, which is all a tool can do. --finish checks every row before it writes anything and
lists all problems at once (a blank, a value that is not a whole number, a risk count above the
key's size). The sheet is never overwritten once any grade is filled in.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys as _sys
from pathlib import Path

_sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from freeze import require_materials

SEED = 20270104
SHEET = "grading_sheet.csv"
MAP = "grading_map.json"
HEAD = ["row", "question", "key_answer", "your_answer", "correct"]


def _rows(quiz: dict, answers: list[dict]) -> list[dict]:
    out = []
    for rec in answers:
        key = quiz[rec["doc_id"]]
        for q in key["questions"]:
            if q["id"] in rec["answers"]:
                out.append(
                    {
                        "doc_id": rec["doc_id"],
                        "qid": q["id"],
                        "question": q["text"],
                        "key_answer": str(q["answer"]),
                        "your_answer": rec["answers"][q["id"]],
                        "of": 1,
                    }
                )
        risks = key.get("risks", [])
        if risks:
            out.append(
                {
                    "doc_id": rec["doc_id"],
                    "qid": "RISKS",
                    "question": f"Risks named (count how many of these {len(risks)} you named)",
                    "key_answer": "; ".join(r["text"] for r in risks),
                    "your_answer": rec.get("risks", ""),
                    "of": len(risks),
                }
            )
    random.Random(SEED).shuffle(out)
    return out


def write_sheet(d: Path) -> int:
    sheet = d / SHEET
    if sheet.exists():
        with sheet.open() as fh:
            if any((r.get("correct") or "").strip() for r in csv.DictReader(fh)):
                raise SystemExit(f"{sheet} already has grades; it is never overwritten")
    quiz = json.loads((d / "quiz.json").read_text())
    answers = [json.loads(x) for x in (d / "answers.jsonl").read_text().splitlines() if x.strip()]
    rows = _rows(quiz, answers)
    mapping = {}
    with sheet.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEAD)
        for i, r in enumerate(rows, 1):
            w.writerow([i, r["question"], r["key_answer"], r["your_answer"], ""])
            mapping[str(i)] = {"doc_id": r["doc_id"], "qid": r["qid"], "of": r["of"]}
    (d / MAP).write_text(json.dumps(mapping, indent=1))
    print(f"wrote {sheet} ({len(rows)} rows); fill the correct column, then run with --finish")
    return len(rows)


def finish(d: Path) -> int:
    mapping = json.loads((d / MAP).read_text())
    problems, out = [], []
    with (d / SHEET).open() as fh:
        seen = set()
        for r in csv.DictReader(fh):
            m = mapping.get(r["row"])
            if m is None:
                problems.append(f"row {r['row']}: not in {MAP}")
                continue
            seen.add(r["row"])
            v = (r.get("correct") or "").strip()
            if not v.isdigit():
                problems.append(f"row {r['row']}: correct is {v!r}; give a whole number")
            elif int(v) > m["of"]:
                problems.append(f"row {r['row']}: {v} is more than {m['of']}")
            else:
                out.append([m["doc_id"], m["qid"], int(v), m["of"]])
    missing = sorted(set(mapping) - seen, key=int)
    problems += [f"row {x}: missing from the sheet" for x in missing]
    if problems:
        raise SystemExit(
            f"{SHEET} has {len(problems)} problems; nothing was written:\n  " + "\n  ".join(problems)
        )
    with (d / "grades.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["doc_id", "qid", "correct", "of"])
        w.writerows(sorted(out))
    print(f"wrote {d / 'grades.csv'} ({len(out)} rows)")
    return len(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x6")
    ap.add_argument("--finish", action="store_true")
    a = ap.parse_args(argv)
    require_materials(Path(a.data))  # revision 5.4
    return finish(Path(a.data)) if a.finish else write_sheet(Path(a.data))


if __name__ == "__main__":
    main()
