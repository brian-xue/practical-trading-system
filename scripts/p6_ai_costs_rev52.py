"""Revision 5.2 AI cost schedule (2026-12-30). Same per-run costs as revision 5.1
(``p6_ai_costs_rev51.py``, kept unchanged as its record); only the order of the months changes.

Why: revision 5.1 put X2 on Haiku in month 1, but X2 can run only after the owner has labelled its
items, and X1 can run only after the owner has labelled its manual fields. Month 1 is now X1 alone
(Haiku and Sonnet, Anthropic batch); X2 on Haiku moves to month 3 beside X2 on Sonnet, both paid
from the Anthropic credit left after month 1. The total over four months does not change.

Before any paid call in any month: the free build (build_dataset.py), the owner's labels and hand
checks, make_gold.py, freeze.py, and a one-item smoke run with a cap of a few cents.
  uv run --frozen python scripts/p6_ai_costs_rev52.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "phase6_7" / "results" / "p6_ai_costs_rev52.json"


def _rev51():
    name = "p6_ai_costs_rev51_for_rev52"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "p6_ai_costs_rev51.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclasses look the module up by name
    spec.loader.exec_module(mod)
    return mod


R51 = _rev51()


def months(t: dict) -> list[tuple[str, str, list[dict]]]:
    x1, x2, x6 = t["X1"], t["X2"], t["X6"]
    return [
        ("M1", "X1 only, on Haiku and Sonnet (Anthropic, batch); needs the X1 labels first",
         [x1["claude-haiku-5-5"], x1["claude-sonnet-5-6"]]),
        ("M2", "X1 on Gemini Flash-Lite and Gemini Flash; X2 on Gemini Flash-Lite (Google, standard "
         "price); X2 needs the X2 labels first",
         [x1["gemini-3.5-flash-lite"], x1["gemini-3.8-flash"], x2["gemini-3.5-flash-lite"]]),
        ("M3", "X1 and X2 on gpt-6-luna, X1 on gpt-6.1-terra, X6 quiz (OpenAI); X2 on Haiku and on "
         "Sonnet from the Anthropic credit left",
         [x1["gpt-6-luna"], x1["gpt-6.1-terra"], x2["gpt-6-luna"], x6["quiz:gpt-6.1-terra"],
          x2["claude-haiku-5-5"], x2["claude-sonnet-5-6"]]),
        ("M4", "X1 Opus reference, once, and X6 summaries (Anthropic)",
         [x1["claude-opus-5-6"], x6["summaries:claude-sonnet-5-6"]]),
    ]  # fmt: skip


def schedule(t: dict) -> list[dict]:
    """Same accounting as revision 5.1: the ledger and the cash paid out stay at or under $10 in
    every month even if every call costs its upper bound; prepaid credit is tracked at the upper
    bound so a top-up is never short."""
    credit = {k: 0.0 for k in R51.PREPAY_MIN}
    rows = []
    for label, work, parts in months(t):
        up = {k: sum(p["upper_usd"] for p in parts if p["provider"] == k) for k in R51.PREPAY_MIN}
        typ = {k: sum(p["typical_usd"] for p in parts if p["provider"] == k) for k in R51.PREPAY_MIN}
        cash = 0.0
        for prov, need in up.items():
            if R51.PREPAY_MIN[prov] == 0.0:
                cash += need
                continue
            while credit[prov] < need - 1e-9:
                credit[prov] += R51.PREPAY_MIN[prov]
                cash += R51.PREPAY_MIN[prov]
            credit[prov] -= need
        rows.append(
            {
                "month": label,
                "work": work,
                "typical_token_usd": round(sum(typ.values()), 2),
                "upper_token_usd": round(sum(up.values()), 2),
                "by_provider_typical_usd": {k: round(v, 2) for k, v in typ.items()},
                "cash_paid_upper_usd": round(cash, 2),
                "prepaid_credit_left_at_upper_usd": {k: round(v, 2) for k, v in credit.items()},
                "within_limit": sum(up.values()) <= R51.MONTH_LIMIT and cash <= R51.MONTH_LIMIT,
            }
        )
    return rows


def main() -> dict:
    t = R51.table()
    rows = schedule(t)
    out = {
        "revision": "5.2",
        "date": "2026-12-30",
        "per_run_usd": t,
        "schedule": rows,
        "unscheduled": R51.UNSCHEDULED,
        "totals": {
            "typical_token_usd": round(sum(r["typical_token_usd"] for r in rows), 2),
            "upper_token_usd": round(sum(r["upper_token_usd"] for r in rows), 2),
            "cash_paid_upper_usd": round(sum(r["cash_paid_upper_usd"] for r in rows), 2),
        },
        "before_any_paid_call": [
            "build_dataset.py (free; SEC data only)",
            "the owner's labels and hand checks (X1 before month 1, X2 before month 2)",
            "make_gold.py (checks every label) and freeze.py (seals the protocol)",
            "a one-item smoke run per provider with a cap of a few cents",
        ],
        "never_called": "No provider has been called. Every figure is an estimate from list prices.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(R51.dumps_strict(out, indent=1))
    return out


if __name__ == "__main__":
    import json

    r = main()
    for row in r["schedule"]:
        print(row["month"], row["typical_token_usd"], row["upper_token_usd"], row["cash_paid_upper_usd"])
    print(json.dumps(r["totals"]))
