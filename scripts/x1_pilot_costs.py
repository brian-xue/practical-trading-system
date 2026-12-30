"""Cost of the X1 pilot (revision 5.4, 2026-12-30), with the same worst-case method as
``p6_ai_costs_rev54.py``: every call at its whole output cap, every permitted resend at its larger cap,
and the batch reservation the ledger holds before a batch is sent.

The pilot is one-off and exploratory: about 14 companies (12 drawn from the pilot pool plus 2
going-concern filings), so about 14 periodic reports and [A] 11 earnings releases, the same document
budget as the confirmatory X1 (about 18,000 tokens a report). Arms:
- rule baseline (regex) and XBRL coverage: free;
- inexpensive: claude-haiku-5-5 (batch) and gemini-3.5-flash-lite (standard), each with a quarter
  of the documents sent twice for run-to-run agreement;
- mid-tier: claude-sonnet-5-6 (batch);
- flagship reference: claude-opus-5-6 (batch) on the 8 hardest documents only;
- optional: gemini-3.8-flash (standard), a larger Flash-class model, if the owner wants a second
  Google point. It is costed apart and left out of the base total.
Token counts marked [A] are assumptions (as revision 5.3). Nothing here is a measured bill. Run:
  uv run --frozen python scripts/x1_pilot_costs.py
"""

from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path

from pts.ai_eval.adapters import CAPS
from pts.strict_json import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "phase6_7" / "results" / "x1_pilot_costs.json"

_spec = importlib.util.spec_from_file_location("p6_ai_costs_rev54", ROOT / "scripts" / "p6_ai_costs_rev54.py")
r54 = importlib.util.module_from_spec(_spec)
sys.modules["p6_ai_costs_rev54"] = r54
_spec.loader.exec_module(r54)
r53 = r54.r53

PERIODIC, RELEASES, HARD_DOCS = 14, 11, 8  # [A] releases: about 0.8 per company, as revision 5.3
HARD_PERIODIC = 5  # [A] of the 8 hardest documents
TARGET_USD = 5.0
RESEND = {"cheap": 2, "mid": 2, "flagship": 1}  # the --resend-truncated limit per run in the checklist
ARMS = (
    ("claude-haiku-5-5", "cheap", 0.25, "all"),
    ("gemini-3.5-flash-lite", "cheap", 0.25, "all"),
    ("claude-sonnet-5-6", "mid", 0.0, "all"),
    ("claude-opus-5-6", "flagship", 0.0, "hard"),
)
OPTIONAL = (("gemini-3.8-flash", "mid", 0.0, "all"),)


def calls(scope: str, repeat_share: float) -> list:
    if scope == "hard":
        per, rel = HARD_PERIODIC, HARD_DOCS - HARD_PERIODIC
    else:
        per, rel = PERIODIC, RELEASES
    k = 1 + repeat_share
    pre = r53.PREFIX_TOK["X1"]
    return [
        r53.Calls("X1 pilot periodic reports", math.ceil(per * k), 18_000 + pre, 1_800, CAPS["X1"]),
        r53.Calls("X1 pilot earnings releases", math.ceil(rel * k), 7_000 + pre, 1_600, CAPS["X1"]),
    ]


def arm(model: str, tier: str, repeat: float, scope: str) -> dict:
    c = r54.cost(model, calls(scope, repeat), batch=True, resend=RESEND[tier])
    return {**c, "tier": tier, "repeat_share": repeat, "documents": scope}


def main() -> dict:
    base = [arm(*a) for a in ARMS]
    opt = [arm(*a) for a in OPTIONAL]
    typ = round(sum(a["typical_usd"] for a in base), 2)
    upper = round(sum(a["upper_usd"] for a in base), 2)
    by_prov = {}
    for a in base:
        by_prov.setdefault(a["provider"], 0.0)
        by_prov[a["provider"]] += a["upper_usd"]
    cash = 0.0
    for prov, up in by_prov.items():
        pre = r53.PREPAY_MIN.get(prov, 0.0)
        cash += max(pre, up) if pre else up
    peak = max(a["peak_batch_reservation_usd"] + a["resend_reserve_usd"] for a in base)
    out = {
        "revision": "5.4",
        "date": "2026-12-30",
        "documents": {"periodic": PERIODIC, "releases": RELEASES, "flagship_subset": HARD_DOCS},
        "resend_items_per_run": RESEND,
        "arms": base,
        "optional_arms": opt,
        "totals": {
            "typical_token_usd": typ,
            "upper_token_usd": upper,
            "upper_with_optional_usd": round(upper + sum(a["upper_usd"] for a in opt), 2),
            "cash_paid_upper_usd": round(cash, 2),
            "largest_reservation_usd": round(peak, 2),
            "target_usd": TARGET_USD,
            "upper_within_target": upper <= TARGET_USD,
        },
        "cash_note": "Anthropic needs a $5 prepayment; whatever the pilot does not use stays as credit "
        "for later runs. Google bills after use. The cash figure is the prepayment plus Google's upper.",
        "never_called": "No provider has been called. Every figure is an estimate from list prices.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(dumps_strict(out, indent=1))
    return out


if __name__ == "__main__":
    r = main()
    for a in r["arms"] + r["optional_arms"]:
        print(
            a["model"],
            a["documents"],
            a["typical_usd"],
            a["upper_usd"],
            a["resend_reserve_usd"],
            a["peak_batch_reservation_usd"],
        )
    print(json.dumps(r["totals"]))
