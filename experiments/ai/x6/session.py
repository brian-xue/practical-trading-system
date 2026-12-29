"""Run one X6 reading session in the terminal and save the owner's answers locally.

  uv run python experiments/ai/x6/session.py --data runs/ai/x6 --session 1

For each document in the session it shows the file to open (and the AI summary file in the "ai"
condition), times the reading from Enter to Enter, then asks the sealed quiz questions one by one,
the risk list, and the forecast. Answers go to runs/ai/x6/answers.jsonl, which stays out of git.
Questions are shown only after reading time stops. Pausing mid-document: press p then Enter and the
timer stops until Enter again. From session 2 on, the session opens by asking the first 3 questions
of each document read in the previous session again, without the documents (knowledge kept), saved
to retention.jsonl.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path


def ask(prompt: str) -> str:
    return input(prompt).strip()


def timed_read(label: str) -> float:
    ask(f"\nOpen {label}. Press Enter to start the clock.")
    total, start = 0.0, time.time()
    while True:
        k = ask("Reading... Enter when done, p to pause: ")
        total += time.time() - start
        if k.lower() != "p":
            return total
        ask("Paused. Enter to resume.")
        start = time.time()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x6")
    ap.add_argument("--session", type=int, required=True)
    a = ap.parse_args(argv)
    d = Path(a.data)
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
    for doc in [x for x in plan["documents"] if x["session"] == a.session]:
        doc_id = f"{doc['ticker']}-{doc['filing']}"
        if doc_id in done:
            continue
        files = d / "docs" / f"{doc_id}.txt"
        label = str(files) + (
            f"  and the summary {d / 'summaries' / (doc_id + '.txt')}" if doc["condition"] == "ai" else ""
        )
        seconds = timed_read(label)
        rec = {
            "doc_id": doc_id,
            "condition": doc["condition"],
            "seconds": round(seconds, 1),
            "remembers_results": ask("Did you already know this quarter's results? (y/n) ")
            .lower()
            .startswith("y"),
            "answers": {},
        }
        print("\nClose the document and summary now; answer from memory.")
        for q in quiz[doc_id]["questions"]:
            rec["answers"][q["id"]] = ask(f"{q['id']}. {q['text']}\n> ")
        rec["risks"] = ask("List the material risks or problems you noticed, separated by ';'\n> ")
        rec["forecast_beat_prob"] = ask(quiz[doc_id]["forecast_question"] + " (probability 0-1)\n> ")
        rec["action"] = ask("Your call: research further / watch / pass?\n> ")
        with ans_path.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        print("Saved.")


if __name__ == "__main__":
    main()
