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
# Revision 5.4: each unit's dimension. A value converts only within its dimension, so 100
# shares_millions is never 100 USD_millions although both scale by 1e6.
UNIT_DIM = {
    "USD": "currency",
    "USD_thousands": "currency",
    "USD_millions": "currency",
    "USD_billions": "currency",
    "percent": "percent",
    "shares": "shares",
    "shares_millions": "shares",
    "ratio": "ratio",
    "count": "count",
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


_NUM_RE = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")


def _numbers(text: str) -> list[float]:
    """Numbers printed in a quote, thousands separators removed ("1,234.5" -> 1234.5)."""
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", str(text or ""))
    return [float(m.group()) for m in _NUM_RE.finditer(t)]


def _close(a: float, b: float, rel: float = 1e-6) -> bool:
    return math.isclose(a, b, rel_tol=rel, abs_tol=1e-9)


# Revision 5.5: what a printed number is. A number is read with its sign (a minus sign or
# accounting parentheses make it negative), with the word after it, and as a year when it is a bare
# four-digit 1900-2100 with no currency sign: "fiscal 2026" does not carry a value of 2,026.
_PRINTED_RE = re.compile(
    r"(?P<paren>\()?\s*(?P<minus>[-\u2212])?\s*(?P<cur>\$)?\s*"
    r"(?P<num>(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.,])\d+(?:\.\d+)?)"
    r"(?![\d,]\d)\s*(?P<close>\))?\s*"
    r"(?:(?P<scale>(?i:thousand|million|billion|mn|bn|k|m|b))\b\s*)?(?P<word>%|[A-Za-z]+)?"
)
# Revision 5.6: a scale word printed with a number fixes its size, and the word after the scale
# word says what kind of quantity it is ("120 million shares" is a share count, not money).
_SCALE_OF = {
    "thousand": 1e3,
    "k": 1e3,
    "million": 1e6,
    "mn": 1e6,
    "m": 1e6,
    "billion": 1e9,
    "bn": 1e9,
    "b": 1e9,
}
# Words after a number that make it something other than money or a share count.
COUNT_WORDS = {
    "people",
    "employees",
    "persons",
    "staff",
    "customers",
    "clients",
    "stores",
    "locations",
    "sites",
    "offices",
    "units",
    "days",
    "weeks",
    "months",
    "years",
    "quarters",
    "basis",
    "bps",
    "times",
    "x",
    "patients",
    "users",
    "subscribers",
    "members",
    "countries",
    "states",
}
SHARE_WORDS = {"shares", "share"}
SCALE_WORDS = {"thousand", "million", "billion", "mn", "bn", "k", "m", "b"}
NEGATIVE_WORDS = ("loss", "used in", "decrease", "decline", "deficit", "negative", "outflow")
# Fields whose gold is a guidance range's midpoint when the company gives a range.
GUIDANCE_FIELDS = {"revenue_guidance_next_period"}
_RANGE_RE = re.compile(
    r"(?:between\s+)?\$?\s*(?P<a>\d[\d,]*(?:\.\d+)?)\s*(?:thousand|million|billion)?\s*"
    r"(?:to|-|\u2013|\u2014|and)\s*\$?\s*(?P<b>\d[\d,]*(?:\.\d+)?)",
    re.I,
)
GUIDANCE_WORDS = ("guidance", "outlook", "expect", "anticipate", "forecast", "project", "range")


def _printed(text: str) -> list[dict]:
    """Each number printed in ``text`` with its sign, the word after it, and whether it is a year."""
    out = []
    for m in _PRINTED_RE.finditer(str(text or "")):
        raw = m.group("num")
        v = float(raw.replace(",", ""))
        before = str(text)[: m.start("minus")].rstrip()[-1:] if m.group("minus") else ""
        minus = bool(m.group("minus")) and not (before.isdigit() or before in ")%")  # "95-105" is a range
        neg = minus or bool(m.group("paren") and m.group("close"))
        word = (m.group("word") or "").lower()
        year = bool(re.fullmatch(r"(19|20)\d{2}", raw)) and not m.group("cur")
        scale = _SCALE_OF.get((m.group("scale") or "").lower())
        out.append(
            {
                "value": -v if neg else v,
                "abs": v,
                "neg": neg,
                "word": word,
                "year": year and not scale,
                "scale": scale,
                "cur": bool(m.group("cur")),
            }
        )
    return out


def _kind_ok(n: dict, unit: str | None) -> bool:
    """A printed number may carry a value of ``unit`` only if nothing printed with it says it is
    another kind of quantity (a percentage, a head count, a period of time, a share count)."""
    dim = UNIT_DIM.get(unit)
    word = n["word"]
    if n["year"]:
        return False
    if n.get("cur") and dim not in ("currency", None):
        return False  # "$120 million" is money, never a share count or a percentage
    if word in ("%", "percent"):
        return dim == "percent"
    if word in COUNT_WORDS:
        return dim == "count"
    if word in SHARE_WORDS:
        return dim == "shares"
    return dim != "percent" or word in ("%", "percent")


def _sign_ok(n: dict, value: float, quote: str) -> bool:
    """The printed sign matches the value: a positive value is not carried by "(100)" or "-100",
    and a negative one only by a signed number or a quote that says loss, outflow or decrease."""
    if value >= 0:
        return not n["neg"]
    return n["neg"] or any(w in _norm(quote) for w in NEGATIVE_WORDS)


def _genuine_range(gold: GoldField, quote: str, value: float, tol: float, unit: str | None = None) -> bool:
    """Revision 5.5: a midpoint carries a value only for a guidance field, and only from a range the
    quote states ("$95 million to $105 million", "between 1.2 and 1.3 billion", "95-105"): low below
    high, and both ends amounts of the answer's kind (not years, percentages, head counts or share
    counts). Any two numbers in a sentence no longer make a range. The guidance words may stand
    outside the quoted range ("We expect revenue of" before it), so they are not required in it."""
    if gold.field_id not in GUIDANCE_FIELDS:
        return False
    for m in _RANGE_RE.finditer(quote):
        a, b = (float(x.replace(",", "")) for x in (m.group("a"), m.group("b")))
        text = m.group(0).lower()
        if not a < b or (" and " in text and not text.lstrip().startswith("between")):
            continue  # "80 and 120" is two numbers; "between 80 and 120" is a range
        ends = _printed(quote[m.start() : m.end() + 24])[:2]
        if len(ends) < 2 or not all(_kind_ok(n, unit) and not n["neg"] for n in ends):
            continue  # "1,200 to 1,300 employees" is a range of the wrong kind
        sa, sb = ends[0]["scale"], ends[1]["scale"]
        if sa and sb and sa != sb:
            continue  # revision 5.6: "$100 thousand to $140 million" mixes two scales
        if ends[0]["cur"] != ends[1]["cur"] and ends[0]["word"] != ends[1]["word"]:
            continue  # revision 5.6: "$100 million to 140 million shares" mixes two kinds
        mid, scale, base = (a + b) / 2, sb or sa, _to_base(value, unit)
        if scale and base is not None:
            if _close(mid * scale, base, tol):
                return True
        elif any(_close(mid * 10.0**k, value, tol) for k in (0, 3, -3, 6, -6, 9, -9)):
            return True
    return False


def quote_supports(gold: GoldField, pred: dict) -> tuple[bool, str]:
    """Revision 5.4: does the quote carry the value it is offered for? (The quote must also be in
    the document; ``score_field`` checks that.) Deterministic where it can be:

    - numeric: the quote prints the predicted value as given (the prompt asks for "the number as
      printed", at any power-of-1000 scale) with the same sign, not as a year, a percentage, a
      head count or another kind of quantity; for a guidance field only, the midpoint of a range
      the quote states, both ends of the same kind (revision 5.5; before, any two numbers in it);
    - period: the quote names the label itself or a year within one of the label's fiscal year
      (a fiscal year ending in January is named after the earlier calendar year);
    - going-concern "yes": the quote says "substantial doubt" or "going concern";
    - guidance_revision: the quote uses a guidance word (a weak check, reported as such; the
      human verification sample covers it).
    What this cannot establish (revision 5.5): that the number printed is the quantity the field
    names. "Revenue was 100" and "R&D was 100" both carry 100; only the field's wording in the
    prompt, the document check and the human verification sample guard that. Nor can it tell a
    current-period figure from a comparative printed in the same quote, or a GAAP figure from an
    adjusted one; the period field and the gold's own context carry those.
    Returns (supported, reason)."""
    q = pred.get("quote") or ""
    if gold.kind == "numeric":
        try:
            signed = float(str(pred.get("value")).replace(",", "").replace("$", "").replace("%", ""))
        except ValueError:
            return False, "value is not a number"
        v = abs(signed)
        tol = max(1e-6, gold.tolerance)  # a printed "351" carries 351.49 within the field's tolerance
        unit = pred.get("unit")
        # The same printed number at another scale also carries it ("1,234 million" for 1234000
        # thousands): the unit check, not the quote check, decides whether the scale is right.
        opposite = False
        base = _to_base(v, unit)
        for n in _printed(q):
            if n["scale"] and base is not None:
                # Revision 5.6: "$120 thousand" never carries 120 million; a printed scale must
                # give the answer's size exactly.
                if not _close(n["abs"] * n["scale"], base, tol):
                    continue
            elif not any(_close(n["abs"] * 10.0**k, v, tol) for k in (0, 3, -3, 6, -6, 9, -9)):
                continue
            if not _kind_ok(n, unit):
                continue
            if not _sign_ok(n, signed, q):
                opposite = True
                continue
            return True, "value printed in quote"
        if _genuine_range(gold, q, v, tol, unit):
            return True, "value is the midpoint of a guidance range in quote"
        if opposite:
            return False, "quote prints the value with the opposite sign"
        return False, "quote does not print the value"
    if gold.kind == "period":
        lab = norm_period(pred.get("value"))
        if lab and lab.lower() in _norm(q).replace(" ", ""):
            return True, "label in quote"
        m = re.search(r"FY(\d{4})", lab)
        if m:
            fy = int(m.group(1))
            years = {int(y) for y in re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", q)}
            if years & {fy - 1, fy, fy + 1}:
                return True, "fiscal year named in quote"
        return False, "quote does not name the period"
    if gold.kind == "qualitative" and gold.field_id in ABSENCE_MEANS_NO:
        ok = any(w in _norm(q) for w in ("substantial doubt", "going concern"))
        return ok, "going-concern wording in quote" if ok else "quote lacks going-concern wording"
    if gold.kind == "guidance_revision":
        words = (
            "guidance",
            "outlook",
            "expect",
            "range",
            "forecast",
            "raise",
            "lower",
            "reaffirm",
            "maintain",
            "withdraw",
            "introduc",
            "updat",
            "now anticipate",
            "previously",
        )
        ok = any(w in _norm(q) for w in words)
        return ok, "guidance wording in quote (weak check)" if ok else "quote lacks guidance wording"
    return bool(q), "quote present"


def answer_key(pred: dict | None) -> str:
    """A normalised form of one answer, for run-to-run comparison of answers (not just outcomes)."""
    if pred is None:
        return "schema_failure"
    if pred.get("status") == "not_stated":
        return "not_stated"
    v = pred.get("value")
    try:
        v = f"{float(str(v).replace(',', '').replace('$', '').replace('%', '')):.10g}"
    except ValueError:
        v = _norm(v)
    return f"{v}|{pred.get('unit')}|{norm_period(pred.get('period'))}"


BINARY_LABELS = {"going_concern_language": ("yes", "no")}  # positive class first


def _label_extra(gold: GoldField, pred: dict | None) -> dict:
    """For a binary label (going concern), the gold and predicted labels, so the summary can count
    true and false positives; an abstention on an absence-means-no field reads as "no"."""
    if gold.field_id not in BINARY_LABELS or gold.status != "found":
        return {}
    if pred is None:
        p = None
    elif pred.get("status") == "not_stated":
        p = "no" if gold.field_id in ABSENCE_MEANS_NO else None
    else:
        p = _norm(pred.get("value"))
    return {"label_field": gold.field_id, "gold_label": _norm(gold.value), "pred_label": p}


def score_field(gold: GoldField, pred: dict | None, document: str) -> dict:
    """Outcome labels, mutually exclusive:
    correct, wrong_value, wrong_unit, wrong_period, false_abstention, hallucination (value given for a
    not_stated field), correct_abstention, unsupported (right value but the quote is not in the
    document, or does not carry the value), schema_failure (no parseable output), gold_invalid (the
    gold field itself is incomplete: an XBRL value without its period).

    Revision 5.2: periods compare as ``norm_period``; a "no" on going-concern language needs no
    quote, and an abstention on it counts as "no" (``ABSENCE_MEANS_NO``).
    Revision 5.4: units must share a dimension (``UNIT_DIM``) before values are compared; an XBRL
    value is always checked against its period, and an XBRL gold field without one is
    ``gold_invalid`` (never scored correct); the quote must carry the value (``quote_supports``);
    every result carries ``answer_key`` for run-to-run comparison, and binary labels carry the gold
    and predicted label for positive-class recall."""
    extra = {"answer_key": answer_key(pred), **_label_extra(gold, pred)}
    if gold.source == "xbrl" and gold.status == "found" and gold.kind == "numeric" and not gold.period:
        return {"outcome": "gold_invalid", "reason": "XBRL gold without its period", **extra}
    if pred is None:
        return {"outcome": "schema_failure", **extra}
    if gold.status == "not_stated":
        out = "correct_abstention" if pred["status"] == "not_stated" else "hallucination"
        return {"outcome": out, **extra}
    if pred["status"] == "not_stated":
        return {"outcome": "correct" if _absence_no(gold) else "false_abstention", **extra}
    if _absence_no(gold):  # the answer is "no": there is no sentence to quote
        return {"outcome": "correct" if _norm(pred.get("value")) == "no" else "wrong_value", **extra}
    quote_ok = bool(pred.get("quote")) and _norm(pred["quote"]) in _norm(document)
    why = "quote in document" if quote_ok else "quote missing or not in document"
    if gold.quote_contains:
        quote_ok = quote_ok and _norm(gold.quote_contains) in _norm(pred["quote"])
    # Revision 5.6: value, unit, scale and period errors are recorded apart ("violations"), so a
    # wrong number never hides a wrong unit, scale or period; the outcome keeps one label per row.
    period_wrong = bool(gold.period) and norm_period(pred.get("period")) != norm_period(gold.period)
    if gold.kind == "numeric":
        gdim, pdim = UNIT_DIM.get(gold.unit), UNIT_DIM.get(pred.get("unit"))
        viol = ["period"] if period_wrong else []
        if pdim is None or pdim != gdim:
            return {
                "outcome": "wrong_unit",
                "reason": f"unit dimension {pdim} vs {gdim}",
                "violations": ["unit", *viol],
                **extra,
            }
        g, p = _to_base(gold.value, gold.unit), _to_base(pred.get("value"), pred.get("unit"))
        if p is None:
            return {"outcome": "wrong_unit", "violations": ["unit", *viol], **extra}
        if not math.isclose(p, g, rel_tol=gold.tolerance, abs_tol=1e-9):
            # The same digits at another power of 1000 are a scale error, whether the gold is in
            # base dollars or in millions (before 5.6 only the gold's own unit was tried).
            scaled = any(
                math.isclose(p * 10.0**k, g, rel_tol=gold.tolerance, abs_tol=1e-9)
                for k in (3, -3, 6, -6, 9, -9)
            )
            if scaled:
                return {
                    "outcome": "wrong_unit",
                    "reason": "wrong scale",
                    "violations": ["scale", *viol],
                    **extra,
                }
            # Rev 5.7: wrong digits can also carry the wrong scale. Only use explicit
            # scales attached to the gold amount, after accepting equivalent conversions.
            if quote_ok:
                quote = pred["quote"]
                scales = {
                    n["scale"]
                    for n in _printed(quote)
                    if n["scale"]
                    and _kind_ok(n, gold.unit)
                    and _sign_ok(n, g, quote)
                    and _close(n["abs"] * n["scale"], abs(g), gold.tolerance)
                }
                if scales and UNIT_SCALE[pred["unit"]] not in scales:
                    viol.insert(0, "scale")
            return {"outcome": "wrong_value", "violations": ["value", *viol], **extra}
    elif gold.kind == "period":  # "Q3 FY2026" and "Q3FY2026" are the same label
        if norm_period(pred.get("value")) != norm_period(gold.value):
            # Revision 5.5: a wrong fiscal_period answer is a period error, so it reaches the
            # period veto like any other answer from the wrong period.
            return {
                "outcome": "wrong_period",
                "reason": "wrong fiscal period label",
                "violations": ["period"],
                **extra,
            }
    elif gold.kind in ("guidance_revision", "qualitative"):
        if _norm(pred.get("value")) != _norm(gold.value):
            return {
                "outcome": "wrong_value",
                "violations": ["value", *(["period"] if period_wrong else [])],
                **extra,
            }
    if period_wrong:
        return {"outcome": "wrong_period", "violations": ["period"], **extra}
    if quote_ok:
        quote_ok, why = quote_supports(gold, pred)
    return {"outcome": "correct" if quote_ok else "unsupported", "reason": why, **extra}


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
    ``min_clusters_to_show``). A kind passes only if every required part meets; "not_shown" is a
    screening result, not a pass.

    Revision 5.3: a kind with any cut-off answer is "incomplete"; each kind says whether a pass is
    possible at this sample size ("decidable").
    Revision 5.4: every part is required. A part with nothing to measure (no clusters without the
    field, so the hallucination ceiling is unmeasured; no positive examples of a rare label) makes
    the kind "not_shown", never "passes". For a binary label such as going-concern language, where
    the field is always answered, the ceiling is read on the gold negatives (false "yes") and a
    third part, recall on the gold positives, must meet the accuracy floor; a classifier that never
    says "yes" fails it. A kind with an incomplete gold field (``gold_invalid``) has no verdict."""
    floors = floors or X1_FLOORS
    out = {}
    for kind, f in floors.items():
        s = summary.get(kind)
        if not isinstance(s, dict):
            continue
        labels = s.get("labels") or {}
        acc = _verdict_low(tuple(s["accuracy_found"]), f["accuracy_lower"])
        hal_est = tuple(s["hallucination_rate_absent"])
        na = s.get("n_absent_clusters", 0)
        hal_source = "gold not_stated fields"
        if na == 0 and labels:  # always-answered labels: false "yes" on gold "no"
            neg = [lab for lab in labels.values() if lab["n_negative_clusters"]]
            if neg:
                hal_est = tuple(neg[0]["false_positive_rate"])
                na = neg[0]["n_negative_clusters"]
                hal_source = "gold negatives of " + ", ".join(labels)
        hal = _verdict_high(hal_est, f["hallucination_upper"])
        parts = {"accuracy": acc, "hallucination": hal}
        missing = []
        if acc == "no_data":
            missing.append("no clusters where the field is stated, so accuracy is unmeasured")
        if hal == "no_data":
            missing.append("no clusters without the field, so the hallucination ceiling is unmeasured")
        for name, lab in labels.items():
            rv = _verdict_low(tuple(lab["recall"]), f["accuracy_lower"])
            parts[f"recall:{name}"] = rv
            if rv == "no_data":
                missing.append(f"no positive examples of {name}, so its recall is unmeasured")
        vals = list(parts.values())
        if s.get("n_gold_invalid", 0):
            overall = "gold_invalid"
        elif s.get("n_truncated_fields", 0):
            overall = "incomplete"
        elif all(v == "no_data" for v in vals):
            overall = "no_data"
        elif "fails" in vals:
            overall = "fails"
        elif all(v == "meets" for v in vals):
            overall = "passes"
        else:
            overall = "not_shown"
        n = s.get("n_filings", 0)
        nf = s.get("n_found_clusters", n)
        need_acc = min_clusters_to_show(f["accuracy_lower"])
        need_cei = min_clusters_to_show(1 - f["hallucination_upper"])
        why = list(missing)
        if nf and not _can_show(nf, f["accuracy_lower"]):
            why.append(
                f"accuracy floor {f['accuracy_lower']} needs {need_acc} clusters with the field; has {nf}"
            )
        if na and not _can_show(na, 1 - f["hallucination_upper"]):
            why.append(
                f"hallucination ceiling {f['hallucination_upper']} needs {need_cei} clusters without the "
                f"field; has {na}"
            )
        for name, lab in labels.items():
            npos = lab["n_positive_clusters"]
            if npos and not _can_show(npos, f["accuracy_lower"]):
                why.append(f"recall on {name} needs {need_acc} positive clusters; has {npos}")
        out[kind] = {
            **parts,
            "hallucination_measured_on": hal_source,
            "overall": overall,
            "decidable": "screening_only" if why else "pass_possible",
            "screening_reason": why,
            "n_companies_or_documents": n,
            "n_found_clusters": nf,
            "n_absent_clusters": na,
            "n_truncated_fields": s.get("n_truncated_fields", 0),
            "n_gold_invalid": s.get("n_gold_invalid", 0),
            "clusters_needed_with_zero_errors": need_acc,
            "clusters_needed_for_ceiling_with_zero_events": need_cei,
        }
    return out


def _label_metrics(rows: list[dict]) -> dict:
    """Confusion counts and rates for each binary label (positive class first in BINARY_LABELS),
    clustered by filing. Recall is over gold positives, precision over predicted positives, the
    false-positive rate over gold negatives. A schema failure counts as a miss on a positive and
    as no false positive on a negative (it is counted separately as a schema failure)."""
    out = {}
    for name in sorted({r["label_field"] for r in rows if r.get("label_field")}):
        pos_lab = BINARY_LABELS[name][0]
        rs = [r for r in rows if r.get("label_field") == name]
        pos = [r for r in rs if r["gold_label"] == pos_lab]
        neg = [r for r in rs if r["gold_label"] != pos_lab]
        said = [r for r in rs if r.get("pred_label") == pos_lab]

        def grp(sub, ok):
            g = defaultdict(list)
            for r in sub:
                g[r["filing_id"]].append(int(ok(r)))
            return g

        def is_pos(r, pos_lab=pos_lab):
            return r.get("pred_label") == pos_lab

        tp = sum(map(is_pos, pos))
        fp = sum(map(is_pos, neg))
        out[name] = {
            "positive_class": pos_lab,
            "n_positive": len(pos),
            "n_negative": len(neg),
            "n_positive_clusters": len({r["filing_id"] for r in pos}),
            "n_negative_clusters": len({r["filing_id"] for r in neg}),
            "tp": tp,
            "fn": len(pos) - tp,
            "fp": fp,
            "tn": len(neg) - fp,
            "recall": cluster_bootstrap(grp(pos, is_pos)),
            "precision": tp / len(said) if said else float("nan"),
            "false_positive_rate": cluster_bootstrap(grp(neg, is_pos)),
            # Rare events: a total miss is visible as recall 0 of n, and the exact upper bound on
            # recall shows how little a few positives can say.
            "recall_exact_bounds": exact_bounds(tp, len(pos)) if pos else (float("nan"), float("nan")),
        }
    return out


def summarise_x1(rows: list[dict]) -> dict:
    """rows: one dict per (filing_id, field_id) with kind, gold_status and outcome.

    Revision 5.4: ``gold_invalid`` rows are counted and left out of every rate (the kind then has
    no verdict); binary labels get confusion counts, positive-class recall and the false-positive
    rate (``labels``)."""
    out = {}
    cut_items = sorted({r.get("item_id", r["filing_id"]) for r in rows if r["outcome"] == "truncated"})
    all_rows = rows
    rows = [r for r in rows if r["outcome"] not in ("truncated", "gold_invalid")]
    for kind in sorted({r["kind"] for r in all_rows}):
        rk = [r for r in rows if r["kind"] == kind]
        n_cut = sum(r["kind"] == kind and r["outcome"] == "truncated" for r in all_rows)
        n_bad = sum(r["kind"] == kind and r["outcome"] == "gold_invalid" for r in all_rows)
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
            "n_gold_invalid": n_bad,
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
            "labels": _label_metrics(rk),
        }
    filings = defaultdict(list)
    for r in rows:
        filings[r["filing_id"]].append(r["outcome"] in GOOD)
    out["filings_all_correct"] = sum(all(v) for v in filings.values()) / max(len(filings), 1)
    out["n_truncated_items"] = len(cut_items)
    out["truncated_items"] = cut_items  # resend with --resend-truncated, or exclude: owner's call
    out["n_gold_invalid"] = sum(r["outcome"] == "gold_invalid" for r in all_rows)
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
    caught_extra = sum(flag(r) for r in rules_missed)
    # Revision 5.4 (review of 5.3): the decision rules limit the flags the model ADDS to the rule,
    # not the model's own flag volume. A model that repeats 20 of the rule's flags and adds 3 new
    # ones adds 3 per 100, not 23.
    extra = [r for r in rows if flag(r) and not r["rule_flag"]]
    return {
        "n_items": len(rows),
        "n_critical": len(crit),
        "n_negative": len(neg),
        "n_hard_negative": len(hard),
        "critical_recall_model": cluster_bootstrap(g(crit, flag)),
        "critical_recall_rules": cluster_bootstrap(g(crit, lambda r: r["rule_flag"])),
        "critical_recall_rules_or_model": len(union) / max(len(crit), 1),
        "critical_missed_by_rules_caught_by_model": caught_extra,
        "critical_missed_by_rules": len(rules_missed),
        "critical_caught_rules_or_model": len(union),
        "incremental_critical_recall": (caught_extra / len(rules_missed)) if rules_missed else None,
        "extra_flags_beyond_rules": len(extra),
        "extra_flags_per_100_items": 100 * len(extra) / max(len(rows), 1),
        "false_positive_rate_model": cluster_bootstrap(g(neg, flag)),
        "false_positive_rate_hard_negatives": cluster_bootstrap(g(hard, flag)),
        "flags_per_100_items": 100 * sum(flag(r) for r in rows) / max(len(rows), 1),
        "missed_severity_weight": missed_w,
        "schema_failure_rate": sum(r["pred_severity"] is None for r in rows) / max(len(rows), 1),
        "n_truncated_items": len(cut),
        "truncated_items": cut,
        "complete": not cut,
    }


def x2_decision(summaries: dict[str, dict], cost_order: list[str]) -> dict:
    """Revision 5.4: the X2 protocol's decision rules applied in code (x2/PROTOCOL.md, fixed before
    any run). ``summaries`` maps a model to its ``summarise_x2`` result on the held-out set;
    ``cost_order`` lists the models cheapest first. Counts only, as the protocol says.

    - A model qualifies when it catches at least 3 critical events the rule misses, at least 25% of
      them, and adds no more than 5 flags per 100 items beyond the rule.
    - The cheapest qualifying model is chosen; a stronger qualifying model replaces it only when its
      "rule or model" count is at least 2 events higher (within one event, the cheaper one stays).
    - Abandon when the best model catches fewer than 2 critical events the rule misses, or needs
      more than 10 extra flags per 100 items to catch its most.
    - Otherwise no model is added and the rule stays (the AI component is not shown to help).
    An incomplete summary (a cut-off answer not resent) gives no decision."""
    order = [m for m in cost_order if m in summaries]
    missing = [m for m in summaries if m not in order]
    if missing:
        raise ValueError(f"models without a cost rank: {missing}")
    if not order:
        return {"decision": "no_data", "reasons": ["no model summaries"]}
    incomplete = [m for m in order if not summaries[m].get("complete", True)]
    if incomplete:
        return {"decision": "incomplete", "reasons": [f"cut-off answers not resent: {incomplete}"]}
    per = {}
    for m in order:
        s = summaries[m]
        inc, miss = s["critical_missed_by_rules_caught_by_model"], s["critical_missed_by_rules"]
        share = inc / miss if miss else 0.0
        extra = s["extra_flags_per_100_items"]
        per[m] = {
            "caught_beyond_rule": inc,
            "share_of_rule_misses": share,
            "extra_flags_per_100": extra,
            "rule_or_model": s["critical_caught_rules_or_model"],
            "qualifies": inc >= 3 and share >= 0.25 and extra <= 5,
        }
    best = max(order, key=lambda m: (per[m]["caught_beyond_rule"], -order.index(m)))
    reasons = []
    qual = [m for m in order if per[m]["qualifies"]]
    if qual:
        chosen = qual[0]
        for m in qual[1:]:
            gain = per[m]["rule_or_model"] - per[chosen]["rule_or_model"]
            if gain >= 2:
                reasons.append(f"{m} adds {gain} critical events beyond {chosen}: escalate")
                chosen = m
            else:
                reasons.append(f"{m} is within one event of {chosen}: keep the cheaper")
        return {"decision": "add", "model": chosen, "per_model": per, "reasons": reasons}
    if per[best]["caught_beyond_rule"] < 2:
        reasons.append(
            f"best model {best} catches {per[best]['caught_beyond_rule']} events the rule misses (< 2)"
        )
        return {"decision": "abandon", "per_model": per, "reasons": reasons}
    if per[best]["extra_flags_per_100"] > 10:
        reasons.append(
            f"best model {best} needs {per[best]['extra_flags_per_100']:.1f} extra flags per 100 (> 10)"
        )
        return {"decision": "abandon", "per_model": per, "reasons": reasons}
    reasons.append("no model meets the add rule and the abandon rule does not apply; keep the rule")
    return {"decision": "keep_rule_only", "per_model": per, "reasons": reasons}
