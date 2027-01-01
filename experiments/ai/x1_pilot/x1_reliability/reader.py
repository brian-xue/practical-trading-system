"""Experimental table reader and citation checks. No XBRL amounts enter either path."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from itertools import groupby

import diagnostics
import evidence

from pts.ai_eval.scoring import UNIT_DIM, UNIT_SCALE, norm_period

from .windows import FIELDS, GAP, KEYS, NUMBER, norm

LABELS = {
    **evidence.ROWS,
    "net_income": r"net (?:income|loss)(?: \((?:loss|income)\))? attributable to "
    r"(?:the parent|parent|the company|the registrant|common shareholders of the parent)",
    "total_debt_long_term": r"(?:non[- ]?current long[- ]term debt|long[- ]term debt,? "
    r"(?:non[- ]?current|net of current (?:portion|maturities)))",
    "shares_outstanding": r"(?:(?:actual )?common )?shares outstanding(?: at (?:period|year) end)?",
}
DURATIONS = {"three": 3, "six": 6, "nine": 9, "twelve": 12, "3": 3, "6": 6, "9": 9, "12": 12}
BAD = re.compile(r"(?i)adjusted|non[- ]?gaap|pro forma|reconciliation|segment|parent.only|discontinued")
SCALES = {"thousand": 1000, "million": 10**6, "billion": 10**9, "dollar": 1, "usd": 1, "unit": 1}


def dates(text):
    result = set()
    for m in evidence.DATE.finditer(text):
        try:
            result.add(datetime.strptime(f"{m[1][:3]} {m[2]} {m[3]}", "%b %d %Y").date().isoformat())
        except ValueError:
            result.add("invalid")
    for iso in re.findall(r"\b\d{4}-\d\d-\d\d\b", text):
        try:
            result.add(date.fromisoformat(iso).isoformat())
        except ValueError:
            result.add("invalid")
    return result


def months(text):
    s = text.lower()
    result = {DURATIONS[m] for m in re.findall(r"\b(three|six|nine|twelve|3|6|9|12)[ -]months?\b", s)}
    for pattern, n in ((r"\bquarter(?:s)? ended", 3), (r"\byears? ended", 12)):
        if re.search(pattern, s):
            result.add(n)
    return result


def expected(field, form):
    if field in diagnostics.build.INSTANT:
        return "instant"
    if form == "10-K":
        return "fiscal_year"
    return "year_to_date" if field == "operating_cash_flow" else "quarter"


def units(field, heading, raw):
    s = heading.lower()
    if re.search(r"€|£|(?i:\beur\b|\bgbp\b|\bcad\b)", heading + raw):
        return None
    if field == "diluted_eps":
        return 1
    if field != "shares_outstanding" and "shares in " in s and "dollars" not in s:
        return None
    if field == "shares_outstanding" and ("$" in raw or re.search(r"except.*\bshares?\b(?!\s*data)", s)):
        return None
    scales = {
        SCALES[x]
        for x in re.findall(r"\bin (?:usd |dollars |[$] )?(million|billion|thousand|unit|dollar|usd)s?\b", s)
    }
    if field == "shares_outstanding" and not re.search(r"\bshares? (?:are )?in |(?:and |&)shares", s):
        return None
    return next(iter(scales)) if len(scales) == 1 else None


def amount(raw):
    if not NUMBER.fullmatch(raw) or "%" in raw:
        return None
    s = re.sub(r"[$£€,\s]", "", raw).replace("\u2212", "-")
    if s.startswith("(") != s.endswith(")") or s.startswith("(-"):
        return None
    return Decimal("-" + s[1:-1] if s.startswith("(") else s)


@dataclass(frozen=True)
class Cell:
    field: str
    source: tuple
    row: str
    heading: str
    column: str
    raw: str
    value: Decimal | None
    issues: tuple


def column_checks(field, col, form, end, fp):
    issues = []
    if not end or dates(col) != {end}:
        issues.append("column_date")
    basis = expected(field, form)
    span = months(col)
    if basis == "instant":
        good = not span and bool(re.search(r"(?i)\bas of\b|balance sheets?|financial position", col))
    elif basis == "year_to_date":
        n = {"Q1": 3, "Q2": 6, "Q3": 9}.get(fp)
        good = (span == {n} if n else (span in ({6}, {9}))) and "quarter ended" not in col.lower()
    else:
        good = span == {12 if basis == "fiscal_year" else 3}
    if not good:
        issues.append("duration")
    return issues


def read(blocks, text, form, end, fp=None):
    """Select evidence only where the actual header and row survived the same window."""
    result = {f: [] for f in FIELDS}
    pieces = [norm(x) for x in text.split(GAP)]
    for b in blocks:
        if not b.body:
            continue
        heading = norm(b.render([]))
        # The historical converter wrote spanning header cells once.
        collapsed = norm(" ".join([b.title, *(" ".join(k for k, _ in groupby(r)) for r in b.head)]))
        heads = [h for h in dict.fromkeys((heading, collapsed)) if h]
        sections = [(h, p) for p in pieces for h in heads if h in p]
        for i, row in enumerate(b.body, b.start):
            label = row[0].strip(" :")
            if not any(KEYS[f].search(label) for f in FIELDS):
                continue
            line = norm(" ".join(row))
            if not line or not any(
                line in p
                and any(
                    not evidence.TABLE.search(chunk.partition(line)[0])
                    for chunk in p.split(h)[1:]
                    if line in chunk
                )
                for h, p in sections
            ):
                continue
            for field in FIELDS:
                if not KEYS[field].search(label):
                    continue
                common = []
                if not re.fullmatch(LABELS[field], label, re.I):
                    common.append("row_scope")
                if BAD.search(heading + " " + label):
                    common.append("accounting_scope")
                section = (
                    r"balance sheets?|financial position"
                    if field in diagnostics.build.INSTANT
                    else "cash flows?"
                    if field == "operating_cash_flow"
                    else "operations|income|earnings"
                )
                if not (
                    evidence.TABLE.search(heading)
                    and re.search(section, heading, re.I)
                    and re.search(r"\bconsolidated\b", heading, re.I)
                ):
                    common.append("statement_scope")
                if b.uncertain or not b.head or any(len(h) != len(row) for h in b.head):
                    common.append("layout")
                for j, raw in enumerate(row[1:], 1):
                    number = amount(raw)
                    if number is None:
                        continue
                    column = norm(" ".join([b.title, *(h[j] for h in b.head if j < len(h))]))
                    issues = common + column_checks(field, column, form, end, fp)
                    scale = units(field, heading, raw)
                    if not scale:
                        issues.append("unit_or_scale")
                    if row[j - 1].strip() in ("(", "-", "\u2212") or row[j + 1 : j + 2] == (")",):
                        issues.append("split_sign")
                    result[field].append(
                        Cell(
                            field,
                            (b.index, i, j),
                            line,
                            heading,
                            column,
                            raw,
                            number * scale if scale else None,
                            tuple(issues),
                        )
                    )
    return result


def extract(cells):
    """One unique qualified cell, otherwise abstain. Never select by value."""
    usable = [c for c in cells if not c.issues]
    return usable[0] if len(usable) == 1 else None


def validate(cells, field, item, text, form, period):
    """Require a locally grounded, unambiguous citation. Flags only, never an acceptance rule."""
    if item["status"] != "found":
        return ["no_answer"]
    quote, header = (norm(item.get(k) or "") for k in ("quote", "header"))
    issues = []
    if not period or norm_period(item.get("period")) != norm_period(period):
        issues.append("fiscal_label_unresolved" if not period else "fiscal_label")
    if item.get("basis") != expected(field, form):
        issues.append("basis")
    dim = "shares" if field == "shares_outstanding" else "currency"
    if UNIT_DIM.get(item.get("unit")) != dim:
        issues.append("unit_dimension")
    if not quote or not header or any(s not in norm(text) for s in (quote, header)):
        return [*issues, "missing_citation"]
    # A detached header, repeated line, or repeated amount cannot localize a cell.
    matched = [
        c
        for c in cells
        if quote in c.row
        and re.search(r"(?<![\d,.])" + re.escape(c.raw) + r"(?![\d,.])", quote)
        and header in c.heading
        and KEYS[field].search(quote)
    ]
    if not matched:
        return [*issues, "detached_or_unrelated"]
    if len({c.source[:2] for c in matched}) != 1 or norm(text).count(quote) != 1:
        issues.append("ambiguous_row")
    wanted = Decimal(str(item["value"])) * Decimal(str(UNIT_SCALE.get(item["unit"], 0)))
    same = [c for c in matched if c.value == wanted]
    if not same:
        return [*issues, "amount_or_scale"]
    if len(same) != 1:
        return [*issues, "ambiguous_column"]
    cell = same[0]
    if field == "operating_cash_flow" and form == "10-Q" and period:
        n = {"Q1": 3, "Q2": 6, "Q3": 9}.get(norm_period(period)[:2])
        if not n or months(cell.column) != {n}:
            issues.append("ytd_span")
    if header not in cell.column or not (
        dates(header)
        or months(header)
        or evidence.TABLE.search(header)
        or re.search(r"(?i)in (?:thousand|million|billion)", header)
    ):
        issues.append("unlinked_header")
    return issues + list(cell.issues)
