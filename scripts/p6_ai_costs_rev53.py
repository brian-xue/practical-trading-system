"""Revision 5.3 AI costs (2026-12-30): answer caps sized for thinking. Replaces the per-run costs and
the schedule of ``p6_ai_costs_rev52.py``; that script, ``p6_ai_costs_rev51.py`` and their JSON are kept
unchanged as the record of revisions 5.1 and 5.2.

What changed, and why: on every model the experiments use, the answer cap (``max_out``) covers the
model's thinking as well as the visible answer, and thinking is on by default (Claude Sonnet 5.6
cannot turn it off; Gemini 3.8 Flash's lowest level is "low"; Google's thinking guide says
maxOutputTokens includes thought tokens). Revision 5.2's caps (X1 1,500, X2 300, X6 1,500 / 3,000)
left little or no room for thinking, so typical output was understated and a cut-off answer would
have scored as a model failure. The caps are now ``pts.ai_eval.adapters.CAPS`` (X1 4,000, X2 1,000,
X6 3,000 / 6,000), typical output counts thinking at low effort [A], and each run carries a reserve
for a capped resend of cut-off answers (at most ``RESEND_ITEMS`` items at twice the cap, single
calls at standard price).

upper = every call uses its whole cap (the cap includes thinking on all three providers), plus the
resend reserve. The pre-call reservation (``adapters.worst_case``) still holds 3 x the cap for a
Gemini call as extra caution; Gemini runs one call at a time, so that is one call's worth.
Token counts marked [A] are assumptions; nothing here is a measured bill. Run:
  uv run --frozen python scripts/p6_ai_costs_rev53.py
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from pts.ai_eval.adapters import CAPS, Request, worst_case
from pts.ai_eval.prices import PRICES, call_cost
from pts.strict_json import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "phase6_7" / "results" / "p6_ai_costs_rev53.json"

PREFIX_TOK = {"X1": 500, "X2": 300, "X6_summary": 400, "X6_quiz": 350}
RESEND_ITEMS = {"X1": 5, "X2": 10}  # the --resend-truncated limit the checklist proposes per run
MONTH_LIMIT = 10.0
PREPAY_MIN = {"anthropic": 5.0, "openai": 5.0, "google": 0.0}  # [A] openai minimum; google bills after use


@dataclass(frozen=True)
class Calls:
    label: str
    n: int
    in_tok: int
    out_typ: int  # [A] billed output: answer + thinking at low effort
    max_out: int


def x1_calls(periodic: int = 48, releases: int = 40, repeat_share: float = 0.2) -> list[Calls]:
    k = 1 + repeat_share
    cap = CAPS["X1"]
    return [
        Calls("X1 periodic reports", math.ceil(periodic * k), 18_000 + PREFIX_TOK["X1"], 1_000 + 800, cap),
        Calls("X1 earnings releases", math.ceil(releases * k), 7_000 + PREFIX_TOK["X1"], 900 + 700, cap),
    ]


def x2_calls(items: int = 700) -> list[Calls]:
    return [Calls("X2 items", items, 1_500 + PREFIX_TOK["X2"], 150 + 250, CAPS["X2"])]


X6_SUMMARY = Calls("X6 summaries", 8, 7_000 + PREFIX_TOK["X6_summary"], 900 + 500, CAPS["X6_summary"])
X6_QUIZ = Calls(
    "X6 quizzes (up to one regeneration)", 32, 7_000 + PREFIX_TOK["X6_quiz"], 2_000 + 1_000, CAPS["X6_quiz"]
)


def cost(model: str, calls: list[Calls], *, batch: bool, resend: int = 0) -> dict:
    p = PRICES[model]
    use_batch = batch and p.provider == "anthropic"
    typ = sum(c.n * call_cost(model, c.in_tok, c.out_typ, batch=use_batch) for c in calls)
    upper = sum(c.n * call_cost(model, c.in_tok, c.max_out, batch=use_batch) for c in calls)
    big = max(calls, key=lambda c: c.in_tok)  # resends are single calls at standard price
    reserve = resend * call_cost(model, big.in_tok, 2 * big.max_out, batch=False)
    res = [
        worst_case(model, Request("t", "i", "", "x" * (4 * c.in_tok), c.max_out, batch=use_batch))
        for c in calls
    ]
    held = sum(c.n * r for c, r in zip(calls, res, strict=True)) if use_batch else max(res)
    return {
        "model": model,
        "provider": p.provider,
        "batch": use_batch,
        "typical_usd": round(typ, 3),
        "upper_usd": round(upper + reserve, 3),
        "resend_reserve_usd": round(reserve, 3),
        "peak_reservation_usd": round(held, 3),
    }


X1_MODELS = (
    "claude-haiku-5-5",
    "gpt-6-luna",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "claude-sonnet-5-6",
    "gpt-6.1-terra",
)
X2_MODELS = ("claude-haiku-5-5", "gpt-6-luna", "gemini-3.5-flash-lite", "claude-sonnet-5-6")


def table() -> dict:
    x1 = {m: cost(m, x1_calls(), batch=True, resend=RESEND_ITEMS["X1"]) for m in X1_MODELS}
    x1["claude-opus-5-6"] = cost(
        "claude-opus-5-6", x1_calls(repeat_share=0.0), batch=True, resend=RESEND_ITEMS["X1"]
    )
    x2 = {m: cost(m, x2_calls(), batch=True, resend=RESEND_ITEMS["X2"]) for m in X2_MODELS}
    x6 = {
        "summaries:claude-sonnet-5-6": cost("claude-sonnet-5-6", [X6_SUMMARY], batch=False),
        "quiz:gpt-6.1-terra": cost("gpt-6.1-terra", [X6_QUIZ], batch=False),
    }
    return {"X1": x1, "X2": x2, "X6": x6}


def months(t: dict) -> list[tuple[str, str, list[dict]]]:
    """Five months, not four: with thinking-sized caps and the resend reserve, the revision 5.2
    months 3 and 4 no longer fit the $10 limit at the upper bound."""
    x1, x2, x6 = t["X1"], t["X2"], t["X6"]
    return [
        ("M1", "X1 only, on Haiku and Sonnet (Anthropic, batch); needs the X1 labels first",
         [x1["claude-haiku-5-5"], x1["claude-sonnet-5-6"]]),
        ("M2", "X1 on Gemini Flash-Lite and Gemini Flash (Google, standard price)",
         [x1["gemini-3.5-flash-lite"], x1["gemini-3.8-flash"]]),
        ("M3", "X1 and X2 on gpt-6-luna, X1 on gpt-6.1-terra, X6 quiz (OpenAI); X2 on Haiku (Anthropic "
         "credit left); X2 needs the X2 labels first",
         [x1["gpt-6-luna"], x1["gpt-6.1-terra"], x2["gpt-6-luna"], x6["quiz:gpt-6.1-terra"],
          x2["claude-haiku-5-5"]]),
        ("M4", "X2 on Sonnet (Anthropic) and on Gemini Flash-Lite (Google)",
         [x2["claude-sonnet-5-6"], x2["gemini-3.5-flash-lite"]]),
        ("M5", "X1 Opus reference, once, and X6 summaries (Anthropic)",
         [x1["claude-opus-5-6"], x6["summaries:claude-sonnet-5-6"]]),
    ]  # fmt: skip


def schedule(t: dict) -> list[dict]:
    """Same accounting as revisions 5.1 and 5.2: the ledger and the cash paid out stay at or under
    $10 in every month even if every call uses its whole cap and the resend reserve; prepaid credit
    is tracked at the upper bound so a top-up is never short."""
    credit = {k: 0.0 for k in PREPAY_MIN}
    rows = []
    for label, work, parts in months(t):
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
                "peak_batch_reservation_usd": round(
                    max((p["peak_reservation_usd"] for p in parts if p["batch"]), default=0.0), 2
                ),
                "within_limit": sum(up.values()) <= MONTH_LIMIT and cash <= MONTH_LIMIT,
            }
        )
    return rows


UNSCHEDULED = {
    "X2 on gemini-3.8-flash": "optional; no batch and thinking billed as output make it the most "
    "expensive X2 run, and it fits no month beside other work",
}


def main() -> dict:
    t = table()
    rows = schedule(t)
    out = {
        "revision": "5.3",
        "date": "2026-12-30",
        "caps": dict(CAPS),
        "resend_items_per_run": RESEND_ITEMS,
        "per_run_usd": t,
        "schedule": rows,
        "unscheduled": UNSCHEDULED,
        "totals": {
            "typical_token_usd": round(sum(r["typical_token_usd"] for r in rows), 2),
            "upper_token_usd": round(sum(r["upper_token_usd"] for r in rows), 2),
            "cash_paid_upper_usd": round(sum(r["cash_paid_upper_usd"] for r in rows), 2),
        },
        "assumptions": {
            "x1_documents": "48 periodic at about 18,000 tokens, 40 releases at about 7,000 [A]; a fifth "
            "twice (Opus once)",
            "x2_items": "700 at about 1,800 tokens including the prompt [A]",
            "typical_output": "answer plus thinking at low effort [A]: X1 1,800 / 1,600, X2 400, X6 1,400 "
            "/ 3,000 tokens",
            "upper": "every call at its whole cap (the cap covers thinking on all three providers) plus "
            "the resend reserve",
            "caching": "none (prompts under the 1,024-token minimum)",
            "batch": "Anthropic Message Batches at 50%; OpenAI and Google at standard price; resends are "
            "single calls at standard price",
        },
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
            row["peak_batch_reservation_usd"],
            row["within_limit"],
            row["by_provider_upper_usd"],
        )
    print(json.dumps(r["totals"]))
    for k, v in r["per_run_usd"].items():
        for m, c in v.items():
            print(k, m, c["typical_usd"], c["upper_usd"], c["peak_reservation_usd"])
