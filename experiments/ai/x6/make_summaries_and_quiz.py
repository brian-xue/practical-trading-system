"""Write the X6 AI summaries and the sealed quiz. Offline by default (--mock writes placeholders so
the session and scoring scripts can be tested); a paid run needs the owner's approval, a cap and
PTS_AI_EVAL_ALLOW_PAID=1, like every other paid step.

Quiz rules, fixed before generation: 10 questions per document, answerable from the document
alone, each with an answer key and a verbatim supporting quote (checked against the text; a
question whose quote is not found is dropped and regenerated). At least 4 of the 10 come from the
notes and the liquidity section rather than the MD&A overview, so the quiz does not only reward
what a summary is likely to cover. A risk key of 3 to 6 material risks per document, each with a
quote, scores "missed risks". The forecast question for each document: "Will revenue in the next
quarter be above this quarter's?" resolved from the next 10-Q (docs_meta.json).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

QUIZ_SPEC = (
    "Write 10 short-answer questions about this filing for a reader who has just read it. Each must be "
    "answerable from the text alone and have a short exact answer (a number with its unit, a name, yes/no "
    "or a short phrase). At least 4 must come from the notes or the liquidity section. Then list 3-6 "
    "material risks the filing discloses. For every question and risk give a verbatim supporting quote. "
    'Reply as JSON: {"questions":[{"id":"Q1","text":...,"answer":...,"quote":...}],'
    '"risks":[{"text":...,"quote":...}]}'
)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x6")
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args(argv)
    d = Path(a.data)
    plan = json.loads((d / "assignment.json").read_text())
    if not a.mock:
        raise SystemExit(
            "paid generation is not wired to run from here until the owner approves X6; use --mock"
        )
    (d / "summaries").mkdir(parents=True, exist_ok=True)
    quiz = {}
    for doc in plan["documents"]:
        doc_id = f"{doc['ticker']}-{doc['filing']}"
        if doc["condition"] == "ai":
            (d / "summaries" / f"{doc_id}.txt").write_text(f"[mock summary for {doc_id}]")
        quiz[doc_id] = {
            "questions": [
                {"id": f"Q{i}", "text": f"[mock question {i}]", "answer": "x", "quote": ""}
                for i in range(1, 11)
            ],
            "risks": [{"text": "[mock risk]", "quote": ""}],
            "forecast_question": "Will revenue next quarter be above this quarter's?",
        }
    (d / "quiz.json").write_text(json.dumps(quiz, indent=1))
    print(f"mock materials for {len(quiz)} documents")


if __name__ == "__main__":
    main()
