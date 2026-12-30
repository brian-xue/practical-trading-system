"""Revision 5.1 AI costs (2026-12-30): what the experiment code actually does, not what revision 5
assumed. Replaces the X1, X2 and X6 rows and the $10 schedule of ``p6_ai_costs_rev5.py``; that
script and its JSON are kept unchanged as the record of revision 5.

What changed versus revision 5, and why:
- Batch pricing applies to Anthropic only, because only an Anthropic batch runner exists. OpenAI
  and Google calls are priced at the standard rate.
- No prompt caching: the fixed prompts are about 300-500 tokens, under the 1,024-token minimum.
- X1 has one item per document: about 48 periodic reports (up to 72,000 characters, about 18,000
  tokens) plus the earnings releases the builder finds (assumed 40 at about 7,000 tokens).
- Output is bounded by each request's ``max_out``; the cap reserves a worst case per call
  (``adapters.worst_case``) before it is sent, so the cap needs headroom for that, above all when
  a whole batch is reserved at once.

Prices are the code's own table (``pts.ai_eval.prices``, read 2026-12-29). Token counts marked [A]
are assumptions; nothing here is a measured bill. Run:
  uv run --frozen python scripts/p6_ai_costs_rev51.py
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from pts.ai_eval.adapters import ADAPTERS, THINKING_ALLOWANCE, Request, worst_case
from pts.ai_eval.prices import PRICES, call_cost
from pts.strict_json import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "phase6_7" / "results" / "p6_ai_costs_rev51.json"

PREFIX_TOK = {"X1": 500, "X2": 300, "X6_summary": 400, "X6_quiz": 350}  # prompt files, measured / 4 chars


@dataclass(frozen=True)
class Calls:
    label: str
    n: int  # calls per model
    in_tok: int  # document plus prompt
    out_typ: int  # [A] billed output incl. thinking at low effort
    max_out: int  # the request's cap (from the code)


def x1_calls(periodic: int = 48, releases: int = 40, repeat_share: float = 0.2) -> list[Calls]:
    k = 1 + repeat_share
    return [
        Calls("X1 periodic reports", math.ceil(periodic * k), 18_000 + PREFIX_TOK["X1"], 1_000, 1_500),
        Calls("X1 earnings releases", math.ceil(releases * k), 7_000 + PREFIX_TOK["X1"], 900, 1_500),
    ]


def x2_calls(items: int = 700) -> list[Calls]:  # 600 stream items and about 100 anchored ones [A]
    return [Calls("X2 items", items, 1_500 + PREFIX_TOK["X2"], 150, 300)]


X6_SUMMARY = Calls("X6 summaries (AI-condition documents)", 8, 7_000 + PREFIX_TOK["X6_summary"], 900, 1_500)
X6_QUIZ = Calls("X6 quizzes (up to one regeneration each)", 32, 7_000 + PREFIX_TOK["X6_quiz"], 2_000, 3_000)


def cost(model: str, calls: list[Calls], *, batch: bool) -> dict:
    p = PRICES[model]
    use_batch = batch and p.provider == "anthropic"
    typ = sum(c.n * call_cost(model, c.in_tok, c.out_typ, batch=use_batch) for c in calls)
    allowance = THINKING_ALLOWANCE.get(p.provider, 1.0)
    upper = sum(c.n * call_cost(model, c.in_tok, int(c.max_out * allowance), batch=use_batch) for c in calls)
    # The reservation the cap must hold: per call when sequential, the whole run at once in a batch.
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
        "upper_usd": round(upper, 3),
        "peak_reservation_usd": round(held, 3),
    }


def runnable() -> dict:
    """Which models the code can call: a price in the code and a provider adapter."""
    return {
        m: {"provider": p.provider, "adapter": p.provider in ADAPTERS, "batch": p.provider == "anthropic"}
        for m, p in PRICES.items()
        if m != "mock"
    }


NOT_RUNNABLE = {
    "gpt-6.2-sol": "no price in pts.ai_eval.prices (run.py refuses unknown models)",
    "gpt-6.3-astra": "no price in pts.ai_eval.prices",
    "gemini-4-hydrogen": "no price in pts.ai_eval.prices",
    "gemini-4-carbon": "no price in pts.ai_eval.prices",
    "claude-fable-5-2": "reference only in revision 5; no price in pts.ai_eval.prices",
}

X1_MODELS = (
    "claude-haiku-5-5",
    "gpt-6-luna",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "claude-sonnet-5-6",
    "gpt-6.1-terra",
    "claude-opus-5-6",
)
X2_MODELS = (
    "claude-haiku-5-5",
    "gpt-6-luna",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "claude-sonnet-5-6",
)
PREPAY_MIN = {"anthropic": 5.0, "openai": 5.0, "google": 0.0}  # [A] openai minimum; google bills after use


def table() -> dict:
    x1 = {m: cost(m, x1_calls(), batch=True) for m in X1_MODELS}
    x1_opus_once = cost("claude-opus-5-6", x1_calls(repeat_share=0.0), batch=True)  # reference, once
    x1["claude-opus-5-6"] = x1_opus_once
    x2 = {m: cost(m, x2_calls(), batch=True) for m in X2_MODELS}
    x6 = {
        "summaries:claude-sonnet-5-6": cost("claude-sonnet-5-6", [X6_SUMMARY], batch=False),
        "quiz:gpt-6.1-terra": cost("gpt-6.1-terra", [X6_QUIZ], batch=False),
    }
    return {"X1": x1, "X2": x2, "X6": x6}


MONTH_LIMIT = 10.0


def schedule(t: dict) -> list[dict]:
    """A proposal (not spending approval) that keeps the shared ledger AND cash paid out at or under
    $10 in every month even if every call costs its upper bound. Cash counts prepaid credit when it
    is bought; Google bills after use, so its cash is its spend. Each month uses at most one prepaid
    purchase, because two $5 purchases in one month already reach the limit."""
    x1, x2, x6 = t["X1"], t["X2"], t["X6"]
    months = [
        ("M1", "X1 on Haiku and Sonnet; X2 on Haiku (Anthropic, batch)",
         [x1["claude-haiku-5-5"], x1["claude-sonnet-5-6"], x2["claude-haiku-5-5"]]),
        ("M2", "X1 on Gemini Flash-Lite and Gemini Flash; X2 on Gemini Flash-Lite (Google, standard price)",
         [x1["gemini-3.5-flash-lite"], x1["gemini-3.8-flash"], x2["gemini-3.5-flash-lite"]]),
        ("M3", "X1 and X2 on gpt-6-luna, X1 on gpt-6.1-terra, X6 quiz (OpenAI); X2 on Sonnet from the "
         "Anthropic credit left", [x1["gpt-6-luna"], x1["gpt-6.1-terra"], x2["gpt-6-luna"],
         x6["quiz:gpt-6.1-terra"], x2["claude-sonnet-5-6"]]),
        ("M4", "X1 Opus reference, once, and X6 summaries (Anthropic)",
         [x1["claude-opus-5-6"], x6["summaries:claude-sonnet-5-6"]]),
    ]  # fmt: skip
    credit = {k: 0.0 for k in PREPAY_MIN}  # tracked at the upper bound, so a top-up is never short
    rows = []
    for label, work, parts in months:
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
        row = {
            "month": label,
            "work": work,
            "typical_token_usd": round(sum(typ.values()), 2),
            "upper_token_usd": round(sum(up.values()), 2),
            "by_provider_typical_usd": {k: round(v, 2) for k, v in typ.items()},
            "cash_paid_upper_usd": round(cash, 2),
            "prepaid_credit_left_at_upper_usd": {k: round(v, 2) for k, v in credit.items()},
            "within_limit": sum(up.values()) <= MONTH_LIMIT and cash <= MONTH_LIMIT,
        }
        rows.append(row)
    return rows


UNSCHEDULED = {
    "X2 on gemini-3.8-flash": "typical about $2.7, upper about $6.6 (no batch, thinking billed as output); "
    "it fits no month beside other work, so it is optional and needs a month of its own",
}


def main() -> dict:
    t = table()
    rows = schedule(t)
    out = {
        "revision": "5.1",
        "date": "2026-12-30",
        "runnable_models": runnable(),
        "not_runnable": NOT_RUNNABLE,
        "per_run_usd": t,
        "schedule": rows,
        "unscheduled": UNSCHEDULED,
        "totals": {
            "typical_token_usd": round(sum(r["typical_token_usd"] for r in rows), 2),
            "upper_token_usd": round(sum(r["upper_token_usd"] for r in rows), 2),
            "cash_paid_upper_usd": round(sum(r["cash_paid_upper_usd"] for r in rows), 2),
        },
        "assumptions": {
            "x1_documents": "48 periodic at about 18,000 tokens, 40 releases at about 7,000 [A]; "
            "a fifth twice (Opus once)",
            "x2_items": "700 at about 1,800 tokens including the prompt [A]",
            "typical_output": "billed output incl. thinking at low effort [A]; upper = the request cap "
            "(Gemini: 3 x cap, as the reservation assumes)",
            "caching": "none (prompts under the 1,024-token minimum)",
            "batch": "Anthropic Message Batches at 50%; OpenAI and Google at standard price",
            "never_called": "No provider has been called. Request shapes follow the providers' documents "
            "and pass stubbed tests only; the first real call may still be refused (a 4xx is refunded).",
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(dumps_strict(out, indent=1))
    return out


if __name__ == "__main__":
    import json

    print(json.dumps(main(), indent=1))
