"""Write the X6 AI summaries and the sealed quiz. Offline by default (--mock writes placeholders so
the session and scoring scripts can be tested); a paid run needs the owner's approval, a monthly cap,
--live and PTS_AI_EVAL_ALLOW_PAID=1, like every other paid step, and goes through the same shared
ledger as X1 and X2 (revision 5.1; revision 5 refused every paid run here).

The summary model and the quiz model must come from different providers, so the summariser does not
set the test. Answers are appended to <data>/x6_calls.jsonl, so a rerun replays them and pays nothing.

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
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from pts.ai_eval.adapters import CAPS, RESEND_CAP_MAX, Request, is_truncated, provider_adapter  # noqa: E402
from pts.ai_eval.budget import Budget, default_ledger  # noqa: E402
from pts.ai_eval.prices import PRICES  # noqa: E402
from pts.ai_eval.runner import call_record, recorded  # noqa: E402

QUIZ_SPEC = (
    "Write 10 short-answer questions about this filing for a reader who has just read it. Each must be "
    "answerable from the text alone and have a short exact answer (a number with its unit, a name, yes/no "
    "or a short phrase). At least 4 must come from the notes or the liquidity section. Then list 3-6 "
    "material risks the filing discloses. For every question and risk give a verbatim supporting quote. "
    'Reply as JSON: {"questions":[{"id":"Q1","text":...,"answer":...,"quote":...}],'
    '"risks":[{"text":...,"quote":...}]}'
)


SUMMARY_SYSTEM = "You summarise SEC filings for an individual investor. Reply only with JSON."
QUIZ_SYSTEM = "You write reading-comprehension tests on SEC filings. Reply only with JSON."
FORECAST_Q = "Will revenue next quarter be above this quarter's?"


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", str(t or "")).strip().lower()


def _json(text: str):
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1].rsplit("```", 1)[0]
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        return None


def check_quiz(obj, doc: str) -> tuple[list[dict], list[dict]]:
    """Questions and risks whose quote is found in the document (others are dropped)."""
    if not isinstance(obj, dict):
        return [], []
    nd = _norm(doc)
    ok = lambda x: isinstance(x, dict) and x.get("quote") and _norm(x["quote"]) in nd  # noqa: E731
    qs = [q for q in obj.get("questions", []) if ok(q) and q.get("answer") not in (None, "")]
    return qs, [r for r in obj.get("risks", []) if ok(r)]


def paid(a, d: Path, plan: dict) -> None:
    do_sum, do_quiz = a.stage in ("summaries", "both"), a.stage in ("quiz", "both")
    for m in [a.summary_model] * do_sum + [a.quiz_model] * do_quiz:
        if m not in PRICES:
            raise SystemExit(f"{m} has no price in pts.ai_eval.prices")
    both = a.summary_model in PRICES and a.quiz_model in PRICES
    if both and PRICES[a.summary_model].provider == PRICES[a.quiz_model].provider:
        raise SystemExit("the quiz model must come from a different provider than the summary model")
    if a.month_cap_usd is None:
        raise SystemExit("a paid run needs --month-cap-usd (the owner's monthly cap)")
    budget = Budget(
        a.month_cap_usd, default_ledger(), run_cap_usd=a.cap_usd, retry_uncertain=a.retry_uncertain
    )
    summ = provider_adapter(a.summary_model, live=a.live) if do_sum else None
    quizzer = provider_adapter(a.quiz_model, live=a.live) if do_quiz else None
    prompt = (Path(__file__).parent / "materials" / "summary_prompt.txt").read_text()
    out = d / "x6_calls.jsonl"
    done = recorded(out)
    (d / "summaries").mkdir(parents=True, exist_ok=True)
    quiz, short = {}, []
    with out.open("a") as fh:
        for doc in plan["documents"]:
            doc_id = f"{doc['ticker']}-{doc['filing']}"
            text = (d / "docs" / f"{doc_id}.txt").read_text()
            if do_sum and doc["condition"] == "ai":
                user = f'{prompt}\nReply as JSON: {{"summary": "..."}}\n\nFILING:\n{text}'
                req = Request("X6", f"summary:{doc_id}", SUMMARY_SYSTEM, user, max_out=CAPS["X6_summary"])
                rec = call_record(req, summ, budget, done, fh)
                if is_truncated(rec.get("stop")):  # revision 5.3: a cut-off summary is never used
                    raise SystemExit(
                        f"summary for {doc_id} was cut off at the {req.max_out}-token cap; nothing written. "
                        "Raise CAPS['X6_summary'] (the owner's decision) and rerun."
                    )
                obj = _json(rec["text"])
                if not isinstance(obj, dict) or not obj.get("summary"):
                    raise SystemExit(f"summary for {doc_id} is not usable JSON; nothing written")
                (d / "summaries" / f"{doc_id}.txt").write_text(obj["summary"])
            if not do_quiz:
                continue
            qs, rs, cut = [], [], False
            cap = CAPS["X6_quiz"]
            for attempt in (1, 2):  # one regeneration if quotes fail, then stop and report
                suffix = "" if attempt == 1 else "#r2"
                req = Request(
                    "X6",
                    f"quiz:{doc_id}{suffix}",
                    QUIZ_SYSTEM,
                    f"{QUIZ_SPEC}\n\nFILING:\n{text}",
                    max_out=cap,
                )
                rec = call_record(req, quizzer, budget, done, fh)
                cut = is_truncated(rec.get("stop"))
                qs, rs = ([], []) if cut else check_quiz(_json(rec["text"]), text)
                if len(qs) >= 10 and len(rs) >= 3:
                    break
                if cut:  # revision 5.3: the regeneration of a cut-off quiz gets twice the cap
                    cap = min(2 * cap, RESEND_CAP_MAX)
            if len(qs) < 10 or len(rs) < 3:
                short.append({"doc_id": doc_id, "questions": len(qs), "risks": len(rs), "cut_off": cut})
            quiz[doc_id] = {
                "questions": [{**q, "id": f"Q{i}"} for i, q in enumerate(qs[:10], 1)],
                "risks": rs[:6],
                "forecast_question": FORECAST_Q,
            }
    if do_quiz:
        (d / "quiz.json").write_text(json.dumps(quiz, indent=1))
    if short:
        (d / "quiz_shortfall.json").write_text(json.dumps(short, indent=1))
        print(
            f"{len(short)} documents have fewer than 10 checked questions or 3 risks: see quiz_shortfall.json"
        )
    print(
        f"this run ${budget.run_spent_usd:.4f}; "
        f"ledger this month ${budget.spent_usd:.4f} of ${a.month_cap_usd:.2f}"
    )


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x6")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--summary-model", default="claude-sonnet-5-6")
    ap.add_argument("--quiz-model", default="gpt-6.1-terra")
    ap.add_argument("--month-cap-usd", type=float)
    ap.add_argument("--cap-usd", type=float)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--retry-uncertain", action="store_true")
    # Revision 5.4: the summaries (one provider) and the quiz (another) can be made in separate runs,
    # e.g. in different months; each stage is resumable and needs only its own model and key.
    ap.add_argument("--stage", choices=["summaries", "quiz", "both"], default="both")
    a = ap.parse_args(argv)
    d = Path(a.data)
    plan = json.loads((d / "assignment.json").read_text())
    if not a.mock:
        if not a.live:
            raise SystemExit("use --mock, or --live with the owner's approval (paid calls)")
        return paid(a, d, plan)
    (d / "summaries").mkdir(parents=True, exist_ok=True)
    quiz = {}
    for doc in plan["documents"]:
        doc_id = f"{doc['ticker']}-{doc['filing']}"
        if a.stage != "quiz" and doc["condition"] == "ai":
            (d / "summaries" / f"{doc_id}.txt").write_text(f"[mock summary for {doc_id}]")
        quiz[doc_id] = {
            "questions": [
                {"id": f"Q{i}", "text": f"[mock question {i}]", "answer": "x", "quote": ""}
                for i in range(1, 11)
            ],
            "risks": [{"text": "[mock risk]", "quote": ""}],
            "forecast_question": "Will revenue next quarter be above this quarter's?",
        }
    if a.stage != "summaries":
        (d / "quiz.json").write_text(json.dumps(quiz, indent=1))
    print(f"mock materials ({a.stage}) for {len(quiz)} documents")


if __name__ == "__main__":
    main()
