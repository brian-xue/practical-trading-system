"""Before-and-after evidence for Phase 6/7 revision 5.3.

Runs the same small cases through the code of a given source tree, so the revision 5.2 commit and
the current one can be compared:

  git worktree add /tmp/rev52 dc47294
  uv run python -I scripts/p6_rev53_before_after.py /tmp/rev52 > before.json
  uv run python -I scripts/p6_rev53_before_after.py . > after.json

The combined output is in docs/phase6_7/results/p6_rev53_before_after.json. No network; the mock
adapter stands in for a provider and returns a cut-off answer where a case needs one.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, sys.argv[1] + "/src")
from pts.ai_eval import adapters as A
from pts.ai_eval import runner as R
from pts.ai_eval import scoring as s

out = {}


def rows(n, kind, wrong=0, absent=0, absent_hall=0):
    r = [
        {"filing_id": f"c{i}", "kind": kind, "gold_status": "found",
         "outcome": "wrong_value" if i < wrong else "correct"}
        for i in range(n)
    ]  # fmt: skip
    r += [
        {"filing_id": f"n{i}", "kind": kind, "gold_status": "not_stated",
         "outcome": "hallucination" if i < absent_hall else "correct_abstention"}
        for i in range(absent)
    ]  # fmt: skip
    return r


def verdict(rs, kind):
    v = s.x1_verdicts(s.summarise_x1(rs))[kind]
    keep = ("accuracy", "hallucination", "overall", "decidable", "screening_reason")
    return {k: v.get(k, "(not reported)") for k in keep}


# 2. the "fails" rule
out["numeric_45_of_48_vs_0.98"] = verdict(rows(48, "numeric", wrong=3), "numeric")
out["guidance_42_of_48_vs_0.90"] = verdict(rows(48, "guidance_revision", wrong=6), "guidance_revision")
out["numeric_1_of_40_absent_hallucinated_vs_2pct"] = verdict(
    rows(40, "numeric", absent=40, absent_hall=1), "numeric"
)
# 3. what X1 can decide for guidance_revision
out["guidance_30_stated_all_right_10_absent_none_invented"] = verdict(
    rows(30, "guidance_revision", absent=10), "guidance_revision"
)
out["numeric_48_of_48"] = verdict(rows(48, "numeric"), "numeric")

# 1. a cut-off answer
system = R.load_prompt("x1", "system.txt")
template = R.load_prompt("x1", "user.txt")
DOC = "Total revenues were $1,234.5 million for the quarter."
gold = [s.GoldField("revenue", "numeric", "found", 1234.5, "USD_millions", "Q1FY2026")]
good = json.dumps({"fields": {"revenue": {"status": "found", "value": "1234.5", "unit": "USD_millions",
                  "period": "Q1FY2026", "quote": "Total revenues were $1,234.5 million"}}})  # fmt: skip
req = R.x1_request("c0-periodic", DOC, ["revenue"], system=system, template=template)
out["x1_answer_cap_tokens"] = req.max_out
x2_sys, x2_tpl = R.load_prompt("x2", "system.txt"), R.load_prompt("x2", "user.txt")
x2_req = R.x2_request({"item_id": "i", "text": "x"}, system=x2_sys, template=x2_tpl)
out["x2_answer_cap_tokens"] = x2_req.max_out


class CutMock:
    """The same in both trees: the first answer for c0 is cut off at the cap (provider stop value
    "max_tokens"); every other answer is complete."""

    model = "mock"

    def call(self, req, budget=None):
        if req.item_id == "c0-periodic" and getattr(req, "attempt", 1) == 1:
            return A.Response(good[:40], 1, 1, usd=0.0, model="mock", stop="max_tokens")
        return A.Response(good, 1, 1, usd=0.0, model="mock", stop="end_turn")


with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "x1.jsonl"
    filings = [(f"c{i}-periodic", DOC, gold) for i in range(3)]
    res = R.run_x1(filings, CutMock(), None, p, system=system,
                   template=template)  # fmt: skip
    out["cut_off_item_outcomes"] = sorted(
        {r["outcome"] for r in res["rows"] if r["item_id"] == "c0-periodic"}
    )
    out["cut_off_numeric_schema_failure_rate"] = res["summary"]["numeric"]["schema_failure_rate"]
    out["cut_off_listed_in_summary"] = res["summary"].get("truncated_items", "(not reported)")
    rec = json.loads(p.read_text().splitlines()[0])
    out["cut_off_record_keeps_stop"] = rec.get("stop", "(not recorded)")
    out["resend_available"] = hasattr(R, "resend_truncated")

json.dump(out, sys.stdout, indent=1, default=str)
print()
