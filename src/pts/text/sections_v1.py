"""Parser version 1, frozen (B-0 Amendment 6). Kept unchanged so earlier results reproduce;
C-0 and the B-0 v1 spot-check review use it. New B-0/B-1 work uses pts.text.sections (v2).

Plain text from a filing document, and the sections Track B reads.

Sections (fixed before any text measure is computed):
- 10-K: Item 1A Risk Factors (required from fiscal 2005 on) and Item 7 MD&A.
- 10-Q: Part I Item 2 MD&A and Part II Item 1A Risk Factors (often only "no material changes").

A heading also appears in the table of contents, so every place a section heading starts is a
candidate, and the candidate with the longest text up to the next heading wins. The result
carries a status a feasibility report can count:
- ``ok``: at least ``min_words`` words;
- ``by_reference``: short and says it is incorporated by reference (an MD&A in Exhibit 13);
- ``no_material_change``: short and says there are no material changes (10-Q risk factors);
- ``not_applicable``: short and says not applicable (smaller reporting companies);
- ``short``: found but short for another reason; ``missing``: no heading found.
"""

from __future__ import annotations

import html
import re

_BLOCK = re.compile(r"(?i)</?(p|div|br|tr|li|h[1-6]|table|section|center|font)\b[^>]*>")
_HIDDEN = re.compile(r"(?is)<(script|style|head)\b.*?</\1>|<ix:header\b.*?</ix:header>")
_TAG = re.compile(r"(?s)<[^>]+>")
_SGML_WRAP = re.compile(r"(?is)<(SEC-HEADER|IMS-HEADER)>.*?</\1>")

DASH = r"[\s\-\u2013\u2014:.]*"
ITEM = r"^[ \t]*(?:part\s+i{1,2}\W{0,3}\s*)?item[ \t\u00a0]*"
HEADINGS = {
    ("10-K", "risk_factors"): (ITEM + r"1a" + DASH + r"risk\s+factors", ITEM + r"(?:1b|2|3)\b"),
    ("10-K", "mdna"): (
        ITEM + r"7" + DASH + r"management.{0,3}s\s+discussion",
        ITEM + r"(?:7a|8)\b",
    ),
    ("10-Q", "mdna"): (
        ITEM + r"2" + DASH + r"management.{0,3}s\s+discussion",
        ITEM + r"(?:3|4)\b",
    ),
    ("10-Q", "risk_factors"): (ITEM + r"1a" + DASH + r"risk\s+factors", ITEM + r"(?:1b|2|3|4|5|6)\b"),
}
SECTIONS = {"10-K": ("risk_factors", "mdna"), "10-Q": ("mdna", "risk_factors")}


def filing_text(raw: bytes | str) -> str:
    """Text with one line per block element, so item headings start lines. Works on HTML,
    inline-XBRL HTML (the hidden ix:header is dropped) and old plain-text filings."""
    s = raw.decode("utf-8", errors="ignore") if isinstance(raw, bytes) else raw
    s = _SGML_WRAP.sub(" ", s)
    s = _HIDDEN.sub(" ", s)
    s = _BLOCK.sub("\n", s)
    s = _TAG.sub(" ", s)
    s = html.unescape(s).replace("\u00a0", " ").replace("\u200b", "")
    lines = (re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in s.split("\n"))
    return "\n".join(ln for ln in lines if ln)


def words(text: str) -> list[str]:
    return re.findall(r"[a-z][a-z'\-]+", text.lower())


def extract_section(text: str, form: str, name: str, min_words: int = 250) -> dict:
    start_pat, end_pat = HEADINGS[(form, name)]
    starts = [m.start() for m in re.finditer(start_pat, text, flags=re.I | re.M)]
    if not starts:
        return {"status": "missing", "text": "", "words": 0, "candidates": 0}
    ends = [m.start() for m in re.finditer(end_pat, text, flags=re.I | re.M)]
    best = ""
    for s in starts:
        stop = next((e for e in ends if e > s + 20), len(text))
        body = text[s:stop]
        if len(body) > len(best):
            best = body
    n = len(words(best))
    status = "ok"
    if n < min_words:
        low = best.lower()
        if "incorporated" in low and "reference" in low:
            status = "by_reference"
        elif re.search(r"no\s+material\s+change", low):
            status = "no_material_change"
        elif re.search(r"not\s+applicable|smaller\s+reporting\s+compan", low):
            status = "not_applicable"
        else:
            status = "short"
    return {"status": status, "text": best, "words": n, "candidates": len(starts)}


def extract_sections(text: str, form: str, min_words: int = 250) -> dict[str, dict]:
    return {name: extract_section(text, form, name, min_words) for name in SECTIONS[form]}
