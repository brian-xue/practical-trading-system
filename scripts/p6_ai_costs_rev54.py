"""Revision 5.4 AI costs (2026-12-30): worst cases that include every permitted resend. Replaces the
upper bounds of ``p6_ai_costs_rev53.py``; that script and its JSON are kept unchanged as the record of
revision 5.3. Typical costs, caps, documents and the five-month plan are unchanged.

What the review of revision 5.3 found, and what changed:
- The resend reserve covered one resend at twice the cap. ``runner.resend_truncated`` allows two per
  item (attempts 2 and 3), each doubling the previous cap up to ``RESEND_CAP_MAX``: X1 4,000 -> 8,000
  -> 16,000, X2 1,000 -> 2,000 -> 4,000. The reserve is now ``RESEND_ITEMS`` items x (one call at the
  second cap + one call at the third cap), single calls at standard price.
- The X6 quiz counted 32 calls at the 6,000 cap. The protocol allows one regeneration per quiz, at
  twice the cap when the first answer was cut off: 16 quizzes x (one call at 6,000 + one at 12,000).
- A batch reserves every request's worst case before it is sent (``adapters._guard``), so a month's
  peak reservation is the largest batch plus the resend reserve held at the same time. Each month now
  checks that this peak, as well as the month's upper bound and the cash paid, is within $10.
upper = every call at its whole cap, every permitted resend at its larger cap, every quiz regenerated.
Token counts marked [A] are assumptions; nothing here is a measured bill. Run:
  uv run --frozen python scripts/p6_ai_costs_rev54.py
"""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import replace
from pathlib import Path

from pts.ai_eval.adapters import CAPS, MAX_ATTEMPTS, RESEND_CAP_MAX, Request, worst_case
from pts.ai_eval.prices import PRICES, call_cost
from pts.strict_json import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "phase6_7" / "results" / "p6_ai_costs_rev54.json"

_spec = importlib.util.spec_from_file_location("p6_ai_costs_rev53", ROOT / "scripts" / "p6_ai_costs_rev53.py")
r53 = importlib.util.module_from_spec(_spec)
sys.modules["p6_ai_costs_rev53"] = r53  # a dataclass needs its module registered
_spec.loader.exec_module(r53)

RESEND_ITEMS = r53.RESEND_ITEMS
MONTH_LIMIT = r53.MONTH_LIMIT
PREPAY_MIN = r53.PREPAY_MIN
Calls = r53.Calls


def resend_caps(cap: int) -> list[int]:
    """The caps of the permitted resends of one cut-off answer (attempts 2..MAX_ATTEMPTS)."""
    caps, c = [], cap
    for _ in range(MAX_ATTEMPTS - 1):
        if c >= RESEND_CAP_MAX:
            break
        c = min(2 * c, RESEND_CAP_MAX)
        caps.append(c)
    return caps


X6_QUIZ_FIRST = Calls(
    "X6 quizzes, first answer", 16, 7_000 + r53.PREFIX_TOK["X6_quiz"], 3_000, CAPS["X6_quiz"]
)
X6_QUIZ_REGEN = Calls(
    "X6 quizzes, one regeneration at twice the cap",
    16,
    7_000 + r53.PREFIX_TOK["X6_quiz"],
    3_000,
    2 * CAPS["X6_quiz"],
)


def cost(model: str, calls: list[Calls], *, batch: bool, resend: int = 0, regen: list[Calls] = ()) -> dict:
    p = PRICES[model]
    use_batch = batch and p.provider == "anthropic"
    typ = sum(c.n * call_cost(model, c.in_tok, c.out_typ, batch=use_batch) for c in calls)
    upper_calls = sum(c.n * call_cost(model, c.in_tok, c.max_out, batch=use_batch) for c in calls)
    upper_regen = sum(c.n * call_cost(model, c.in_tok, c.max_out) for c in regen)
    big = max(calls, key=lambda c: c.in_tok)  # resends are single calls at standard price
    per_item = [call_cost(model, big.in_tok, cap) for cap in resend_caps(big.max_out)]
    reserve = resend * sum(per_item)
    res = [
        worst_case(model, Request("t", "i", "", "x" * (4 * c.in_tok), c.max_out, batch=use_batch))
        for c in calls
    ]
    held_batch = sum(c.n * r for c, r in zip(calls, res, strict=True)) if use_batch else 0.0
    # single calls are reserved one at a time; the largest single reservation is a resend at the top cap
    singles = [max(res)] if not use_batch else []
    singles += [
        worst_case(model, Request("t", "i", "", "x" * (4 * big.in_tok), cap, attempt=2))
        for cap in resend_caps(big.max_out)
    ]
    singles += [worst_case(model, Request("t", "i", "", "x" * (4 * c.in_tok), c.max_out)) for c in regen]
    return {
        "model": model,
        "provider": p.provider,
        "batch": use_batch,
        "typical_usd": round(typ, 3),
        "upper_usd": round(upper_calls + upper_regen + reserve, 3),
        "resend_caps": resend_caps(big.max_out),
        "resend_reserve_usd": round(reserve, 3),
        "regeneration_upper_usd": round(upper_regen, 3),
        "peak_batch_reservation_usd": round(held_batch, 3),
        "largest_single_reservation_usd": round(max(singles, default=0.0), 3),
        "rev53_upper_usd": None,
    }


def table() -> dict:
    x1 = {m: cost(m, r53.x1_calls(), batch=True, resend=RESEND_ITEMS["X1"]) for m in r53.X1_MODELS}
    x1["claude-opus-5-6"] = cost(
        "claude-opus-5-6", r53.x1_calls(repeat_share=0.0), batch=True, resend=RESEND_ITEMS["X1"]
    )
    x2 = {m: cost(m, r53.x2_calls(), batch=True, resend=RESEND_ITEMS["X2"]) for m in r53.X2_MODELS}
    x6 = {
        "summaries:claude-sonnet-5-6": cost("claude-sonnet-5-6", [r53.X6_SUMMARY], batch=False),
        "quiz:gpt-6.1-terra": cost(
            "gpt-6.1-terra", [replace(X6_QUIZ_FIRST, out_typ=3_000)], batch=False, regen=[X6_QUIZ_REGEN]
        ),
    }
    old = r53.table()
    for exp, d in (("X1", x1), ("X2", x2), ("X6", x6)):
        for k, v in d.items():
            v["rev53_upper_usd"] = old[exp][k]["upper_usd"]
    # typical stays revision 5.3's (32 answers at 3,000, a regeneration assumed every time)
    x6["quiz:gpt-6.1-terra"]["typical_usd"] = old["X6"]["quiz:gpt-6.1-terra"]["typical_usd"]
    return {"X1": x1, "X2": x2, "X6": x6}


def schedule(t: dict) -> list[dict]:
    """Revision 5.3's accounting, plus the reservation check: the month's peak reservation (its largest
    batch plus the largest single call reserved beside it) must also fit the $10 limit and the run cap."""
    credit = {k: 0.0 for k in PREPAY_MIN}
    rows = []
    for label, work, parts in r53.months(t):
        up = {k: sum(p["upper_usd"] for p in parts if p["provider"] == k) for k in PREPAY_MIN}
        typ = {k: sum(p["typical_usd"] for p in parts if p["provider"] == k) for k in PREPAY_MIN}
        cash = 0.0
        for prov, need in up.items():
            if PREPAY_MIN[prov] == 0.0:
                cash += need
                continue
            while credit[prov] < need - 1e-9:
                credit[prov] += PREPAY_MIN[prov]
                cash += PREPAY_MIN[prov]
            credit[prov] -= need
        peak_batch = max((p["peak_batch_reservation_usd"] for p in parts), default=0.0)
        peak_single = max((p["largest_single_reservation_usd"] for p in parts), default=0.0)
        peak = peak_batch + peak_single
        rows.append(
            {
                "month": label,
                "work": work,
                "typical_token_usd": round(sum(typ.values()), 2),
                "upper_token_usd": round(sum(up.values()), 2),
                "by_provider_typical_usd": {k: round(v, 2) for k, v in typ.items()},
                "by_provider_upper_usd": {k: round(v, 2) for k, v in up.items()},
                "cash_paid_upper_usd": round(cash, 2),
                "prepaid_credit_left_at_upper_usd": {k: round(v, 2) for k, v in credit.items()},
                "peak_batch_reservation_usd": round(peak_batch, 2),
                "peak_reservation_usd": round(peak, 2),
                "within_limit": sum(up.values()) <= MONTH_LIMIT
                and cash <= MONTH_LIMIT
                and peak <= MONTH_LIMIT,
            }
        )
    return rows


def main() -> dict:
    t = table()
    rows = schedule(t)
    old = r53.schedule(r53.table())
    out = {
        "revision": "5.4",
        "date": "2026-12-30",
        "caps": dict(CAPS),
        "resend_cap_max": RESEND_CAP_MAX,
        "max_attempts": MAX_ATTEMPTS,
        "resend_items_per_run": RESEND_ITEMS,
        "per_run_usd": t,
        "schedule": rows,
        "totals": {
            "typical_token_usd": round(sum(r["typical_token_usd"] for r in rows), 2),
            "upper_token_usd": round(sum(r["upper_token_usd"] for r in rows), 2),
            "cash_paid_upper_usd": round(sum(r["cash_paid_upper_usd"] for r in rows), 2),
        },
        "rev53_totals": {
            "typical_token_usd": round(sum(r["typical_token_usd"] for r in old), 2),
            "upper_token_usd": round(sum(r["upper_token_usd"] for r in old), 2),
            "cash_paid_upper_usd": round(sum(r["cash_paid_upper_usd"] for r in old), 2),
        },
        "assumptions": "as revision 5.3 (see p6_ai_costs_rev53.json); upper adds the second resend and "
        "the X6 quiz regeneration at twice the cap",
        "never_called": "No provider has been called. Every figure is an estimate from list prices.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(dumps_strict(out, indent=1))
    return out


if __name__ == "__main__":
    import json

    r = main()
    for row in r["schedule"]:
        print(
            row["month"],
            row["typical_token_usd"],
            row["upper_token_usd"],
            row["cash_paid_upper_usd"],
            row["peak_reservation_usd"],
            row["within_limit"],
        )
    print("rev54", json.dumps(r["totals"]), "rev53", json.dumps(r["rev53_totals"]))
    for k, v in r["per_run_usd"].items():
        for m, c in v.items():
            print(
                k, m, c["typical_usd"], c["upper_usd"], c["rev53_upper_usd"], c["peak_batch_reservation_usd"]
            )
