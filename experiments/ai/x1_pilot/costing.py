"""Projection only, using the pilot's price and cap settings. No client or model calls."""

from __future__ import annotations

import random

from pts.ai_eval.adapters import CAPS, MAX_ATTEMPTS, RESEND_CAP_MAX, Request, approx_tokens, worst_case
from pts.ai_eval.prices import PRICES, call_cost
from pts.ai_eval.runner import load_prompt, x1_request

CHEAP, FLASH, MID, STRONG, OPTIONAL = (
    "claude-haiku-5-5",
    "gemini-3.5-flash-lite",
    "claude-sonnet-5-6",
    "claude-opus-5-6",
    "gemini-3.8-flash",
)


def message(doc_id, text, asks):
    r = x1_request(
        doc_id,
        text,
        list(asks),
        asks=asks,
        system=load_prompt("x1", "system.txt"),
        template=load_prompt("x1", "user.txt"),
    )
    n = len(r.system + r.user)
    return {
        "prompt_chars": n,
        "est_input_tokens": approx_tokens(r.system + r.user),
        "dense_input_tokens": (n + 1) // 2,
    }


def model_cost(model, docs, *, repeat=False, dense=False):
    """Upper assumes fixed input density and capped completions. Show ledger holds separately."""
    batch = PRICES[model].provider == "anthropic"
    attempts = 1 if model == STRONG else 2
    items = list(docs)
    reps = []
    if repeat and items:
        reps = random.Random(20270104).sample(items, max(1, round(len(items) * 0.25)))  # run.py
    cap = CAPS["X1"]
    token_key = "dense_input_tokens" if dense else "est_input_tokens"
    typ = upper = retry = held = single = 0.0
    for doc in items + reps:
        n = doc[token_key]
        typ += call_cost(model, n, 1800 if doc["kind"] == "periodic" else 1600, batch=batch)
        upper += call_cost(model, n, cap, batch=batch)
        # Match the pre-call guard with the actual message length even in the dense sensitivity.
        req = Request("X1", doc["doc_id"], "", "x" * doc["prompt_chars"], cap, batch=batch)
        reserve = worst_case(model, req)
        if batch:
            held += reserve
        else:
            single = max(single, reserve)
    for doc in sorted(items, key=lambda d: d[token_key], reverse=True)[:attempts]:
        for i in range(1, MAX_ATTEMPTS):
            out = min(RESEND_CAP_MAX, cap * 2**i)
            retry += call_cost(model, doc[token_key], out)
            request = Request("X1", doc["doc_id"], "", "x" * doc["prompt_chars"], out, attempt=i + 1)
            single = max(single, worst_case(model, request))
    return {
        "model": model,
        "docs": len(items),
        "repeats": len(reps),
        "batch": batch,
        "est_input_tokens": sum(d[token_key] for d in items + reps),
        "typical_usd": round(typ, 6),
        "capped_with_retries_usd": round(upper + retry, 6),
        "retry_part_usd": round(retry, 6),
        "batch_holds_sum_usd": round(held, 6),
        "peak_single_hold_usd": round(single, 6),
    }


def economics(docs, hard_ids, audits, exceptions):
    hard = [d for d in docs if d["doc_id"] in hard_ids]
    releases = [d for d in docs if d["kind"] == "release"]
    firms = len(docs) - len(releases)
    variants = {
        "A rules only": [],
        "B cheap on all": [(CHEAP, docs)],
        "B cheap on releases only": [(CHEAP, releases)],
        "C cheap then mid on hard": [(CHEAP, docs), (MID, hard)],
        "C cheap then flagship on hard": [(CHEAP, docs), (STRONG, hard)],
        "D flagship on all": [(STRONG, docs)],
    }
    scenarios = {}
    for name, arms in variants.items():
        regular = [model_cost(m, ds) for m, ds in arms]
        dense = [model_cost(m, ds, dense=True) for m, ds in arms]
        scenarios[name] = {
            "calls": sum(a["docs"] for a in regular),
            "typical_usd": round(sum(a["typical_usd"] for a in regular), 6),
            "capped_with_retries_usd": round(sum(a["capped_with_retries_usd"] for a in regular), 6),
            "dense_capped_usd": round(sum(a["capped_with_retries_usd"] for a in dense), 6),
        }
    arms = [
        model_cost(m, hard if m == STRONG else docs, repeat=m in (CHEAP, FLASH))
        for m in (CHEAP, FLASH, MID, STRONG, OPTIONAL)
    ]
    manual = 2 * len(docs)
    redo = 2 * min(10, len(docs))
    minutes = (manual + redo) * 1.2 + audits * 1.5 + exceptions * 2 + 60
    return {
        "pilot_arms_last_optional": arms,
        "projected_hard_ids": sorted(hard_ids),
        "base_typical_usd": round(sum(a["typical_usd"] for a in arms[:-1]), 6),
        "base_capped_usd": round(sum(a["capped_with_retries_usd"] for a in arms[:-1]), 6),
        "scenarios": scenarios,
        "release_only_typical_savings_usd": round(
            scenarios["B cheap on all"]["typical_usd"] - scenarios["B cheap on releases only"]["typical_usd"],
            6,
        ),
        "assumptions": {
            "chars_per_token": [4, 2],
            "typical_output_periodic_release": [1800, 1600],
            "max_output": CAPS["X1"],
            "resend_limits": {"flagship": 1, "other": 2},
            "max_attempts": MAX_ATTEMPTS,
            "minutes_per_manual_or_redo": 1.2,
            "minutes_per_audit": 1.5,
            "minutes_per_additional_exception": 2,
            "fixed_read_minutes": 60,
        },
        "work": {
            "manual_rows": manual,
            "relabel_rows": redo,
            "audit_rows": audits,
            "extra_checks": exceptions,
            "projected_minutes": round(minutes, 1),
            "hours_at_double_row_time": round((2 * minutes - 60) / 60, 2),
        },
        "linear_sensitivity_fixed_mix": {
            n: {
                "hours": round(((minutes - 60) * n / firms + 60) / 60, 2),
                "typical_usd": {s: round(v["typical_usd"] * n / firms, 3) for s, v in scenarios.items()},
            }
            for n in (48, 100)
        },
    }
