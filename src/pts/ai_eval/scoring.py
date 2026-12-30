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
    try:  # "$520", "12%" and "1,234" are read as numbers; the unit field carries the scale
        return float(str(value).replace(",", "").replace("$", "").replace("%", "").strip()) * UNIT_SCALE[unit]
    except ValueError:
        return None


PERIOD_RE = re.compile(r"^(Q[1-4]|H[12])?FY\d{4}(_GUIDANCE)?$")


def norm_period(p) -> str:
    """Canonical period label: no spaces, upper case, and without the "_guidance" suffix, which the
    field already implies ("FY2027", "FY 2027" and "FY2027_guidance" are the same period)."""
    s = re.sub(r"\s+", "", str(p or "")).upper()
    return s[: -len("_GUIDANCE")] if s.endswith("_GUIDANCE") else s


# Qualitative fields whose "no" means the language is absent: nothing can be quoted for it, so a
# "no" needs no quote and an abstention ("not_stated") on such a field is read as "no".
ABSENCE_MEANS_NO = {"going_concern_language"}


def _absence_no(gold: GoldField) -> bool:
    return gold.kind == "qualitative" and gold.field_id in ABSENCE_MEANS_NO and _norm(gold.value) == "no"


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def score_field(gold: GoldField, pred: dict | None, document: str) -> dict:
    """Revision 5.2: periods compare as ``norm_period``; a "no" on going-concern language needs no
    quote, and an abstention on it counts as "no" (``ABSENCE_MEANS_NO``).

    Outcome labels, mutually exclusive:
    correct, wrong_value, wrong_unit, wrong_period, false_abstention, hallucination (value given for a
    not_stated field), correct_abstention, unsupported (right value but quote not in the document),
    schema_failure (no parseable output)."""
    if pred is None:
        return {"outcome": "schema_failure"}
    if gold.status == "not_stated":
        return {"outcome": "correct_abstention" if pred["status"] == "not_stated" else "hallucination"}
    if pred["status"] == "not_stated":
        return {"outcome": "correct" if _absence_no(gold) else "false_abstention"}
    if _absence_no(gold):  # the answer is "no": there is no sentence to quote
        return {"outcome": "correct" if _norm(pred.get("value")) == "no" else "wrong_value"}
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
        if norm_period(pred.get("value")) != norm_period(gold.value):
            return {"outcome": "wrong_value"}
    elif gold.kind in ("guidance_revision", "qualitative"):
        if _norm(pred.get("value")) != _norm(gold.value):
            return {"outcome": "wrong_value"}
    if gold.period and norm_period(pred.get("period")) != norm_period(gold.period):
        return {"outcome": "wrong_period"}
    return {"outcome": "correct" if quote_ok else "unsupported"}


GOOD = {"correct", "correct_abstention"}


def exact_bounds(k: float, n: int, conf: float = 0.95) -> tuple[float, float]:
    """One-sided Clopper-Pearson bounds for k successes in n trials (k may be fractional, as when
    k = rate x number of clusters). Each bound alone holds at ``conf``; together they make a
    two-sided interval at 2 x conf - 1 (90% for the default)."""
    from scipy.stats import beta

    if n <= 0:
        return float("nan"), float("nan")
    a = 1.0 - conf
    lo = 0.0 if k <= 0 else float(beta.ppf(a, k, n - k + 1))
    hi = 1.0 if k >= n else float(beta.ppf(conf, k + 1, n - k))
    return lo, hi


def cluster_bootstrap(
    groups: dict[str, list[int]], reps: int = 2000, seed: int = 0
) -> tuple[float, float, float]:
    """Mean of 0/1 outcomes with a 90% interval over whole clusters (filings or event days).

    Each bound is the more conservative of (a) the percentile bootstrap that resamples clusters and
    (b) the exact one-sided 95% Clopper-Pearson bound with n = the number of clusters and k = the
    observed rate x n. The bootstrap alone gives [1, 1] for a perfect score and [0, 0] for zero
    events whatever the sample size, so 5 of 5 would "pass" a 0.98 floor; the exact bound does not
    let a small sample show more than it can (48 of 48 gives a lower bound of 0.939). Counting
    clusters rather than fields is conservative when fields within a cluster agree."""
    keys = list(groups)
    keys = [k for k in keys if len(groups[k])]
    if not keys:
        return (float("nan"),) * 3
    tot = np.array([sum(groups[k]) for k in keys], float)
    n = np.array([len(groups[k]) for k in keys], float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(keys), size=(reps, len(keys)))
    est = tot[idx].sum(1) / np.maximum(n[idx].sum(1), 1)
    mean = float(tot.sum() / n.sum())
    lo_x, hi_x = exact_bounds(mean * len(keys), len(keys))
    lo = min(float(np.quantile(est, 0.05)), lo_x)
    hi = max(float(np.quantile(est, 0.95)), hi_x)
    return mean, lo, hi


def min_clusters_to_show(floor: float, errors: int = 0, conf: float = 0.95) -> int:
    """Smallest number of clusters for which ``errors`` failures still give an exact lower bound at
    or above ``floor`` (for an upper-bound rule such as hallucination <= 2%, pass 1 - ceiling)."""
    n = errors + 1
    while exact_bounds(n - errors, n, conf)[0] < floor:
        n += 1
        if n > 100_000:
            raise ValueError("floor cannot be shown")
    return n


# X1 decision floors (PROTOCOL.md, "Decision rules"); not weakened in revision 5.2.
X1_FLOORS = {
    "numeric": {"accuracy_lower": 0.98, "hallucination_upper": 0.02},
    "period": {"accuracy_lower": 0.98, "hallucination_upper": 0.02},
    "guidance_revision": {"accuracy_lower": 0.90, "hallucination_upper": 0.02},
    "qualitative": {"accuracy_lower": 0.90, "hallucination_upper": 0.02},
}


def _verdict_low(est: tuple, floor: float) -> str:
    """Revision 5.3, one rule in the protocol, the code and the checklist: "fails" when the point
    estimate is below the floor; "meets" when the conservative lower bound is at or above it;
    otherwise "not_shown". (Revision 5.2's code needed the whole interval below the floor, which let
    45 of 48 against 0.98 read as not_shown while the protocol said fails.)"""
    m, lo, _hi = est
    if m != m:  # nan: no fields of this kind
        return "no_data"
    if m < floor:
        return "fails"
    if lo >= floor:
        return "meets"
    return "not_shown"


def _verdict_high(est: tuple, ceiling: float) -> str:
    """Mirror of ``_verdict_low`` for a ceiling: "fails" when the point estimate is above it."""
    m, _lo, hi = est
    if m != m:
        return "no_data"
    if m > ceiling:
        return "fails"
    if hi <= ceiling:
        return "meets"
    return "not_shown"


def _can_show(n: int, floor: float) -> bool:
    return n >= min_clusters_to_show(floor)


def x1_verdicts(summary: dict, floors: dict | None = None) -> dict:
    """Per field kind: does the accuracy floor hold, and the hallucination ceiling?

    "fails": the point estimate is on the wrong side of the line; "meets": the conservative bound is
    on the right side; "not_shown": neither, so the sample cannot tell (with 48 companies a 0.98
    floor is never "meets", and a 2% ceiling needs 149 clusters without the field: see
    ``min_clusters_to_show``). A kind passes only if both parts meet; "not_shown" is a screening
    result, not a pass.

    Revision 5.3: a kind with any cut-off answer is "incomplete" (no verdict on the model until the
    cut-off items are resent or excluded by the owner), and each kind says whether a pass is even
    possible at this sample size ("decidable": "pass_possible" or "screening_only", with the
    reason). A "fails" is always decidable; a pass may not be."""
    floors = floors or X1_FLOORS
    out = {}
    for kind, f in floors.items():
        s = summary.get(kind)
        if not isinstance(s, dict):
            continue
        acc = _verdict_low(tuple(s["accuracy_found"]), f["accuracy_lower"])
        hal = _verdict_high(tuple(s["hallucination_rate_absent"]), f["hallucination_upper"])
        parts = [v for v in (acc, hal) if v != "no_data"]
        if s.get("n_truncated_fields", 0):
            overall = "incomplete"
        elif not parts:
            overall = "no_data"
        elif "fails" in parts:
            overall = "fails"
        elif all(v == "meets" for v in parts):
            overall = "passes"
        else:
            overall = "not_shown"
        n = s.get("n_filings", 0)
        nf, na = s.get("n_found_clusters", n), s.get("n_absent_clusters", 0)
        need_acc = min_clusters_to_show(f["accuracy_lower"])
        need_cei = min_clusters_to_show(1 - f["hallucination_upper"])
        why = []
        if nf and not _can_show(nf, f["accuracy_lower"]):
            why.append(
                f"accuracy floor {f['accuracy_lower']} needs {need_acc} clusters with the field; has {nf}"
            )
        if na and not _can_show(na, 1 - f["hallucination_upper"]):
            why.append(
                f"hallucination ceiling {f['hallucination_upper']} needs {need_cei} clusters without the "
                f"field; has {na}"
            )
        out[kind] = {
            "accuracy": acc,
            "hallucination": hal,
            "overall": overall,
            "decidable": "screening_only" if why else "pass_possible",
            "screening_reason": why,
            "n_companies_or_documents": n,
            "n_found_clusters": nf,
            "n_absent_clusters": na,
            "n_truncated_fields": s.get("n_truncated_fields", 0),
            "clusters_needed_with_zero_errors": need_acc,
            "clusters_needed_for_ceiling_with_zero_events": need_cei,
        }
    return out


def summarise_x1(rows: list[dict]) -> dict:
    """rows: one dict per (filing_id, field_id) with kind, gold_status and outcome."""
    out = {}
    cut_items = sorted({r.get("item_id", r["filing_id"]) for r in rows if r["outcome"] == "truncated"})
    all_rows, rows = rows, [r for r in rows if r["outcome"] != "truncated"]  # cut off: not the model's
    for kind in sorted({r["kind"] for r in all_rows}):
        rk = [r for r in rows if r["kind"] == kind]
        n_cut = sum(r["kind"] == kind and r["outcome"] == "truncated" for r in all_rows)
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
            "n_found_clusters": len({r["filing_id"] for r in found}),
            "n_absent_clusters": len({r["filing_id"] for r in absent}),
            "n_truncated_fields": n_cut,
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
    out["n_truncated_items"] = len(cut_items)
    out["truncated_items"] = cut_items  # resend with --resend-truncated, or exclude: owner's call
    return out


def summarise_x2(rows: list[dict], *, critical: int = 3, flag_at: int = 2) -> dict:
    """rows: one dict per item with day, gold_severity, pred_severity (None = schema failure),
    rule_flag (deterministic baseline). Recall is over gold critical items; a model "flags" an
    item at pred_severity >= flag_at. Missed-severity weights a missed critical event 3, a missed
    material one 1. Incremental value = critical events the model flags that the rules miss.
    Revision 5.3: items whose answer was cut off by the cap (``truncated``) are left out of every
    rate and listed, and ``complete`` is False until they are resent or excluded."""
    cut = sorted(r["item_id"] for r in rows if r.get("truncated"))
    rows = [r for r in rows if not r.get("truncated")]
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
        "n_truncated_items": len(cut),
        "truncated_items": cut,
        "complete": not cut,
    }
