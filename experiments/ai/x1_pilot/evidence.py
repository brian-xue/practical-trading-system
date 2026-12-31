"""Text-only diagnostics. No companyfacts, selected field list or owner labels enter prediction."""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal

from pts.ai_eval.baselines import regex_x1

ROWS = {
    "revenue": r"(?:total |net )?(?:revenues?|sales)",
    "net_income": r"net (?:income|loss)(?: \((?:loss|income)\))?",
    "diluted_eps": r"(?:diluted (?:earnings|loss) per (?:common )?share|diluted eps)",
    "operating_cash_flow": r"net cash (?:provided by|used in|provided by \(used in\)) operating activities",
    "cash_and_equivalents": r"cash and cash equivalents",
    "total_debt_long_term": r"long[- ]term debt(?:,? (?:noncurrent|net of current (?:portion|maturities)))?",
    "shares_outstanding": r"(?:common )?shares outstanding",
}
MANUAL = {
    "largest_customer_share": r"\b(?:customers?|concentration of (?:sales|credit|revenue))\b",
    "going_concern_language": r"\b(?:substantial doubt|going concern)\b",
    "revenue_guidance_next_period": r"\b(?:guidance|outlook|forecast|expects?)\b",
    "guidance_revision": r"\b(?:rais\w*|lower\w*|reaffirm\w*|withdraw\w*|maintain\w*|prior guidance)\b",
}
SCALES = {"thousands": 1000, "millions": 1000000, "billions": 1000000000}
DURATIONS = {
    "three months": 3,
    "six months": 6,
    "nine months": 9,
    "twelve months": 12,
    "quarter": 3,
    "year": 12,
    "years": 12,
}
TABLE = re.compile(
    r"(?i)\b(?:statements? of (?:consolidated )?(?:operations|income|earnings|cash flows?)"
    r"|balance sheets?|statements? of financial position)\b"
)
DATE = re.compile(r"(?i)\b([a-z]{3,9})\.? +(\d{1,2}),? +((?:19|20)\d\d)\b")
DURATION = re.compile(r"(?i)\b(three months|six months|nine months|twelve months|quarter|years?)\b")
ADJUSTED = re.compile(r"(?i)\b(?:adjusted|non[- ]?gaap|pro forma|reconciliation)\b")


def extract(text, manual):
    """Use all applicable fields regardless of whether the builder found a candidate."""
    fields = [*ROWS, "fiscal_period", *manual] if "largest_customer_share" in manual else [*ROWS, *manual]
    try:
        regex = json.loads(regex_x1(text, fields))["fields"]
    except (ValueError, OverflowError) as e:
        # An invalid token in any row can abort the old regex for the entire document.
        regex = {f: {"status": "extraction_failure", "error": type(e).__name__} for f in fields}
    return regex, read_tables(text)


def read_tables(text):
    """Independent of the numeric targets. Retain uncertainty instead of matching a desired digit."""
    found = {f: [] for f in ROWS}
    for fid, label in ROWS.items():
        pat = (
            r"^[ \t]*(?P<label>" + label + r")[: \t]+(?:\$\s*)?"
            r"(?P<num>(?:\(\s*|-)?\d[\d,]*(?:\.\d+)?(?:[ \t]*\))?)(?![\d.%])"
        )
        for m in re.finditer(pat, text, re.I | re.M):
            before = text[max(0, m.start() - 3000) : m.start()].split("[...]")[-1]
            tables = list(TABLE.finditer(before))
            header = before[tables[-1].start() :] if tables else before[-350:]
            compact = " ".join(header.split())
            issues = []
            if not tables:
                issues.append("no_statement_heading")
            if ADJUSTED.search(header):
                issues.append("possible_non_gaap")
            if fid == "total_debt_long_term" and not re.search("noncurrent|current ", m["label"], re.I):
                issues.append("debt_scope")
            dates = DATE.search(compact)
            end = None
            if dates:
                try:
                    end = (
                        datetime.strptime(f"{dates[1][:3]} {dates[2]} {dates[3]}", "%b %d %Y")
                        .date()
                        .isoformat()
                    )
                except ValueError:
                    pass
            if not end:
                issues.append("no_column_date")
            durations = DURATION.findall(compact[: dates.start()] if dates else compact)
            lengths = {DURATIONS[d.lower()] for d in durations}
            if fid in ("cash_and_equivalents", "total_debt_long_term", "shares_outstanding"):
                if lengths or (tables and not re.search("balance sheet|financial position", header, re.I)):
                    issues.append("instant_context_uncertain")
                months = None
            else:
                months = next(iter(lengths)) if len(lengths) == 1 else None
                if not months:
                    issues.append("unclear_duration")
                if tables and ("cash flow" in tables[-1][0].lower()) != (fid == "operating_cash_flow"):
                    issues.append("wrong_statement")
            scales = set(re.findall(r"\bin (thousands|millions|billions)\b", compact.lower()))
            factor = SCALES[next(iter(scales))] if len(scales) == 1 else None
            if fid == "diluted_eps":
                factor = 1
            if fid == "shares_outstanding":
                # Amounts tables often explicitly exempt share counts.
                issues.append("check_share_scale")
            if not factor:
                issues.append("unclear_scale")
            token = m["num"].strip()
            if token.startswith("(") != token.endswith(")"):
                issues.append("broken_sign")
            num = Decimal(token.strip("() ").replace(",", "")) * (-1 if token.startswith("(") else 1)
            found[fid].append(
                {
                    "offset": m.start(),
                    "row": m[0],
                    "end": end,
                    "months": months,
                    "scale": factor,
                    "value": float(num * factor) if factor else None,
                    "issues": issues,
                    "header": compact[:350],
                }
            )
    return found


def compare(rows, fact):
    """Require one unambiguous, scaled first column for the correct duration and date."""
    if not rows:
        return "no_table_row"
    if not fact:
        return "no_structured_reference"
    months = None
    if fact.get("start"):
        span = (date.fromisoformat(fact["end"]) - date.fromisoformat(fact["start"])).days + 1
        months = round(span / 30.44)
    aligned = [r for r in rows if not r["issues"] and r["end"] == fact["end"] and r["months"] == months]
    if not aligned:
        return "unclear_table" if any(r["issues"] for r in rows) else "period_mismatch"
    values = {r["value"] for r in aligned}
    if len(values) > 1:
        return "ambiguous_table"
    v = values.pop()
    if v == fact["value"]:
        return "exact_table_match"
    if v and any(v * 10**power == fact["value"] for power in (-9, -6, -3, 3, 6, 9)):
        return "possible_scale_error"
    return "table_disagreement"


def snippet(text, offset, width=150):
    start = max(0, offset - width)
    return {"start": start, "offset": offset, "excerpt": text[start : offset + width]}


def locate(text, pattern):
    return [snippet(text, m.start()) for m in re.finditer(pattern, text, re.I)][:5]


def matching_rendering(text, renderings):
    if not renderings:
        return None
    p = "|".join(re.escape(x) for x in sorted(renderings, key=len, reverse=True))
    return re.search(rf"(?<![\d.,])(?:{p})(?![\d]|,\d)", text)
