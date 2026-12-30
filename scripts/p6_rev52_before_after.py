"""Before-and-after evidence for Phase 6/7 revision 5.2.

Scores the same small cases with the scoring code of a given source tree, so the revision 5.1
commit and the current one can be compared:

  git worktree add /tmp/rev51 a267cb4
  uv run python -I scripts/p6_rev52_before_after.py /tmp/rev51 > before.json
  uv run python -I scripts/p6_rev52_before_after.py . > after.json

The combined output is in docs/phase6_7/results/p6_rev52_before_after.json.
"""

import json
import sys

sys.path.insert(0, sys.argv[1] + "/src")
from pts.ai_eval import scoring as s

G = s.GoldField
out = {}
out["bootstrap_5_of_5"] = s.cluster_bootstrap({f"c{i}": [1] for i in range(5)})
out["bootstrap_48_of_48"] = s.cluster_bootstrap({f"c{i}": [1] for i in range(48)})
out["bootstrap_0_of_3"] = s.cluster_bootstrap({f"c{i}": [0] for i in range(3)})
doc = "The company has sufficient liquidity for the next twelve months."
gc = G("going_concern_language", "qualitative", "found", "no")
out["going_concern_no_null_quote"] = s.score_field(
    gc, {"status": "found", "value": "no", "quote": None}, doc
)["outcome"]
out["going_concern_not_stated"] = s.score_field(gc, {"status": "not_stated"}, doc)["outcome"]
gp = G("revenue_guidance_next_period", "numeric", "found", 520.0, "USD_millions", "FY2026")
d2 = "We expect fiscal 2026 revenue of $515 million to $525 million."
out["guidance_period_FY2026_GUIDANCE"] = s.score_field(
    gp,
    {
        "status": "found",
        "value": 520,
        "unit": "USD_millions",
        "period": "FY2026_guidance",
        "quote": "$515 million to $525 million",
    },
    d2,
)["outcome"]
out["guidance_value_with_dollar"] = s.score_field(
    gp,
    {
        "status": "found",
        "value": "$520",
        "unit": "USD_millions",
        "period": "FY2026",
        "quote": "$515 million to $525 million",
    },
    d2,
)["outcome"]
try:
    gu = G("revenue_guidance_next_period", "numeric", "found", 520.0, "", "FY2026")
    out["blank_unit_scoring"] = s.score_field(
        gu,
        {
            "status": "found",
            "value": 520,
            "unit": "USD_millions",
            "period": "FY2026",
            "quote": "$515 million to $525 million",
        },
        d2,
    )["outcome"]
except Exception as e:
    out["blank_unit_scoring"] = f"raises {type(e).__name__}: {e}"
out["has_verdicts"] = hasattr(s, "x1_verdicts")
print(json.dumps(out, indent=1, default=str))
