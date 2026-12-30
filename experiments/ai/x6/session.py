"""Run one X6 reading session in the terminal and save the owner's answers locally.

  uv run python experiments/ai/x6/session.py --data runs/ai/x6 --session 1

For each document in the session it shows the file to open (and the AI summary file in the "ai"
condition), times the reading from Enter to Enter, then asks the sealed quiz questions one by one,
the risk list, and the forecast. Answers go to runs/ai/x6/answers.jsonl, which stays out of git.
Questions are shown only after reading time stops. Pausing mid-document: press p then Enter and the
timer stops until Enter again. From session 2 on, the session opens by asking the first 3 questions
of each document read in the previous session again, without the documents (knowledge kept), saved
to retention.jsonl.

Each answer is saved as it is typed (in_progress.json), so if the session stops mid-quiz, running
the same command again resumes at the next question without timing the reading again (revision
5.2; revision 5.1 saved a document only after its last answer, so a stop lost the reading time and
re-reading would have spoiled it). The forecast must be a number from 0 to 1.
"""

from __future__ import annotations

import argparse
import json
import os
import sys as _sys
import time
from pathlib import Path

_sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from freeze import require_materials


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ask_prob(prompt: str) -> float:
    """A probability from 0 to 1; asks again until it gets one, so scoring never meets a typo."""
    while True:
        v = ask(prompt).rstrip("%")
        try:
            p = float(v)
        except ValueError:
            p = -1.0
        if 0.0 <= p <= 1.0:
            return p
        print("Please give a number from 0 to 1, for example 0.6.")


def _save(path: Path, rec: dict) -> None:
    """Write the document's answers so far, so a stop mid-quiz keeps the reading time."""
    tmp = path.with_suffix(".tmp")
    with tmp.open("w") as fh:
        fh.write(json.dumps(rec))
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


MIN_SECONDS = 60


def timed_read(label: str) -> float:
    """Seconds of reading. Under a minute is almost always a stray Enter (and a zero would break the
    log-time estimate at scoring), so it asks to start again before anything is saved."""
    while True:
        ask(f"\nOpen {label}. Press Enter to start the clock.")
        total, start = 0.0, time.time()
        while True:
            k = ask("Reading... Enter when done, p to pause: ")
            total += time.time() - start
            if k.lower() != "p":
                break
            ask("Paused. Enter to resume.")
            start = time.time()
        if total >= MIN_SECONDS:
            return total
        print(f"That was {total:.0f} seconds, which looks like a stray Enter; the clock starts again.")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x6")
    ap.add_argument("--session", type=int, required=True)
    a = ap.parse_args(argv)
    d = Path(a.data)
    require_materials(d)  # revision 5.4: the quiz, summaries and assignment must match their seal
    plan = json.loads((d / "assignment.json").read_text())
    quiz = json.loads((d / "quiz.json").read_text())  # sealed by freeze.py before the first session
    done = set()
    ans_path = d / "answers.jsonl"
    if ans_path.exists():
        done = {json.loads(x)["doc_id"] for x in ans_path.read_text().splitlines() if x.strip()}
    ret_path = d / "retention.jsonl"
    asked = set()
    if ret_path.exists():
        asked = {json.loads(x)["doc_id"] for x in ret_path.read_text().splitlines() if x.strip()}
    for doc in [x for x in plan["documents"] if x["session"] == a.session - 1]:
        doc_id = f"{doc['ticker']}-{doc['filing']}"
        if doc_id in asked:
            continue
        print(f"\nFrom last session, {doc['ticker']} filing {doc['filing']}, answer from memory:")
        rec = {"doc_id": doc_id, "condition": doc["condition"], "answers": {}}
        for q in quiz[doc_id]["questions"][:3]:
            rec["answers"][q["id"]] = ask(f"{q['id']}. {q['text']}\n> ")
        with ret_path.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
    prog_path = d / "in_progress.json"
    prog = json.loads(prog_path.read_text()) if prog_path.exists() else None
    for doc in [x for x in plan["documents"] if x["session"] == a.session]:
        doc_id = f"{doc['ticker']}-{doc['filing']}"
        if doc_id in done:
            continue
        if prog and prog.get("doc_id") == doc_id:
            rec = prog
            print(f"\nResuming {doc_id}: the reading time is already recorded; answer from memory.")
        else:
            files = d / "docs" / f"{doc_id}.txt"
            label = str(files) + (
                f"  and the summary {d / 'summaries' / (doc_id + '.txt')}" if doc["condition"] == "ai" else ""
            )
            seconds = timed_read(label)
            rec = {
                "doc_id": doc_id,
                "condition": doc["condition"],
                "seconds": round(seconds, 1),
                "answers": {},
            }
            _save(prog_path, rec)
            print("\nClose the document and summary now; answer from memory.")
        if "remembers_results" not in rec:
            rec["remembers_results"] = (
                ask("Did you already know this quarter's results? (y/n) ").lower().startswith("y")
            )
            _save(prog_path, rec)
        for q in quiz[doc_id]["questions"]:
            if q["id"] not in rec["answers"]:
                rec["answers"][q["id"]] = ask(f"{q['id']}. {q['text']}\n> ")
                _save(prog_path, rec)
        if "risks" not in rec:
            rec["risks"] = ask("List the material risks or problems you noticed, separated by ';'\n> ")
            _save(prog_path, rec)
        if "forecast_beat_prob" not in rec:
            rec["forecast_beat_prob"] = ask_prob(quiz[doc_id]["forecast_question"] + " (probability 0-1)\n> ")
            _save(prog_path, rec)
        if "action" not in rec:
            rec["action"] = ask("Your call: research further / watch / pass?\n> ")
        with ans_path.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        prog_path.unlink(missing_ok=True)
        prog = None
        print("Saved.")


if __name__ == "__main__":
    main()
