"""Scoring for X1 (field extraction) and X2 (event triage), clustered by filing or by event day.

X1: every field is scored per item, then summarised per field *type* (numeric, period, guidance
revision, qualitative). Intervals resample whole filings, because fields from one filing share its
layout and its errors. There is no single pooled accuracy threshold.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

UNIT_SCALE = {
    "USD": 1.0,
    "USD_thousands": 1e3,
    "USD_millions": 1e6,
    "USD_billions": 1e9,
    "percent": 1.0,
    "shares": 1.0,
    "shares_millions": 1e6,
    "ratio": 1.0,
    "count": 1.0,
}


@dataclass(frozen=True)
class GoldField:
    field_id: str
    kind: str  # numeric | period | guidance_revision | qualitative
    status: str  # found | not_stated
    value: object = None
    unit: str | None = None
    period: str | None = None
    tolerance: float = 0.005  # relative, numeric only
    quote_contains: str | None = None  # a short span the supporting quote must contain
    source: str = "manual"  # xbrl | manual (who supplied the gold value)
    verified: bool = True  # False: an XBRL field the owner's audit disputed; not used for decisions


def _to_base(value, unit):
    if value is None or unit not in UNIT_SCALE:
        return None
    try:
        return float(str(value).replace(",", "")) * UNIT_SCALE[unit]
    except ValueError:
        return None


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def score_field(gold: GoldField, pred: dict | None, document: str) -> dict:
    """Outcome labels, mutually exclusive:
    correct, wrong_value, wrong_unit, wrong_period, false_abstention, hallucination (value given for a
    not_stated field), correct_abstention, unsupported (right value but quote not in the document),
    schema_failure (no parseable output)."""
    if pred is None:
        return {"outcome": "schema_failure"}
    if gold.status == "not_stated":
        return {"outcome": "correct_abstention" if pred["status"] == "not_stated" else "hallucination"}
    if pred["status"] == "not_stated":
        return {"outcome": "false_abstention"}
    quote_ok = bool(pred.get("quote")) and _norm(pred["quote"]) in _norm(document)
    if gold.quote_contains:
        quote_ok = quote_ok and _norm(gold.quote_contains) in _norm(pred["quote"])
    if gold.kind == "numeric":
        g, p = _to_base(gold.value, gold.unit), _to_base(pred.get("value"), pred.get("unit"))
        if p is None:
            return {"outcome": "wrong_unit"}
        if not math.isclose(p, g, rel_tol=gold.tolerance, abs_tol=1e-9):
            raw = _to_base(pred.get("value"), gold.unit)
            return {
                "outcome": "wrong_unit"
                if raw is not None and math.isclose(raw, g, rel_tol=gold.tolerance)
                else "wrong_value"
            }
    elif gold.kind == "period":  # "Q3 FY2026" and "Q3FY2026" are the same label
        if _norm(pred.get("value")).replace(" ", "") != _norm(gold.value).replace(" ", ""):
            return {"outcome": "wrong_value"}
    elif gold.kind in ("guidance_revision", "qualitative"):
        if _norm(pred.get("value")) != _norm(gold.value):
            return {"outcome": "wrong_value"}
    if gold.period and _norm(pred.get("period")) != _norm(gold.period):
        return {"outcome": "wrong_period"}
    return {"outcome": "correct" if quote_ok else "unsupported"}


GOOD = {"correct", "correct_abstention"}


def cluster_bootstrap(
    groups: dict[str, list[int]], reps: int = 2000, seed: int = 0
) -> tuple[float, float, float]:
    """Mean of 0/1 outcomes with a 90% interval that resamples whole clusters (filings or days)."""
    keys = list(groups)
    if not keys:
        return (float("nan"),) * 3
    tot = np.array([sum(groups[k]) for k in keys], float)
    n = np.array([len(groups[k]) for k in keys], float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(keys), size=(reps, len(keys)))
    est = tot[idx].sum(1) / np.maximum(n[idx].sum(1), 1)
    return float(tot.sum() / n.sum()), float(np.quantile(est, 0.05)), float(np.quantile(est, 0.95))


def summarise_x1(rows: list[dict]) -> dict:
    """rows: one dict per (filing_id, field_id) with kind, gold_status and outcome."""
    out = {}
    for kind in sorted({r["kind"] for r in rows}):
        rk = [r for r in rows if r["kind"] == kind]
        found = [r for r in rk if r["gold_status"] == "found"]
        absent = [r for r in rk if r["gold_status"] == "not_stated"]

        def grp(rs, ok):
            g = defaultdict(list)
            for r in rs:
                g[r["filing_id"]].append(int(ok(r)))
            return g

        out[kind] = {
            "n_fields": len(rk),
            "n_filings": len({r["filing_id"] for r in rk}),
            "accuracy_found": cluster_bootstrap(grp(found, lambda r: r["outcome"] == "correct")),
            "hallucination_rate_absent": cluster_bootstrap(
                grp(absent, lambda r: r["outcome"] == "hallucination")
            ),
            "false_abstention_rate": cluster_bootstrap(
                grp(found, lambda r: r["outcome"] == "false_abstention")
            ),
            "unsupported_rate": cluster_bootstrap(grp(found, lambda r: r["outcome"] == "unsupported")),
            "schema_failure_rate": sum(r["outcome"] == "schema_failure" for r in rk) / max(len(rk), 1),
            "outcomes": {o: sum(r["outcome"] == o for r in rk) for o in sorted({r["outcome"] for r in rk})},
        }
    filings = defaultdict(list)
    for r in rows:
        filings[r["filing_id"]].append(r["outcome"] in GOOD)
    out["filings_all_correct"] = sum(all(v) for v in filings.values()) / max(len(filings), 1)
    return out


def summarise_x2(rows: list[dict], *, critical: int = 3, flag_at: int = 2) -> dict:
    """rows: one dict per item with day, gold_severity, pred_severity (None = schema failure),
    rule_flag (deterministic baseline). Recall is over gold critical items; a model "flags" an
    item at pred_severity >= flag_at. Missed-severity weights a missed critical event 3, a missed
    material one 1. Incremental value = critical events the model flags that the rules miss."""
    crit = [r for r in rows if r["gold_severity"] >= critical]
    neg = [r for r in rows if r["gold_severity"] == 0]
    hard = [r for r in neg if r.get("hard_negative")]

    def flag(r):
        return r["pred_severity"] is not None and r["pred_severity"] >= flag_at

    def g(rs, f):
        d = defaultdict(list)
        for r in rs:
            d[r["day"]].append(int(f(r)))
        return d

    missed_w = sum(
        3 if r["gold_severity"] >= 3 else 1 for r in rows if r["gold_severity"] >= 2 and not flag(r)
    )
    rules_missed = [r for r in crit if not r["rule_flag"]]
    union = [r for r in crit if r["rule_flag"] or flag(r)]
    return {
        "n_items": len(rows),
        "n_critical": len(crit),
        "n_negative": len(neg),
        "n_hard_negative": len(hard),
        "critical_recall_model": cluster_bootstrap(g(crit, flag)),
        "critical_recall_rules": cluster_bootstrap(g(crit, lambda r: r["rule_flag"])),
        "critical_recall_rules_or_model": len(union) / max(len(crit), 1),
        "critical_missed_by_rules_caught_by_model": sum(flag(r) for r in rules_missed),
        "critical_missed_by_rules": len(rules_missed),
        "false_positive_rate_model": cluster_bootstrap(g(neg, flag)),
        "false_positive_rate_hard_negatives": cluster_bootstrap(g(hard, flag)),
        "flags_per_100_items": 100 * sum(flag(r) for r in rows) / max(len(rows), 1),
        "missed_severity_weight": missed_w,
        "schema_failure_rate": sum(r["pred_severity"] is None for r in rows) / max(len(rows), 1),
    }
