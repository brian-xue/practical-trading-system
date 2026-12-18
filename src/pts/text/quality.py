"""Extraction quality flags for Track B sections (B-0 Amendment 6). Diagnostics only.

Nothing here changes or drops a section. Each flag marks something a reviewer should look at:
- ``ends_incomplete``: the last line of text (page numbers and running headers skipped) ends
  without closing punctuation and on a word that cannot end a sentence ("and", "see", a comma);
- ``embedded_next_heading``: a short line inside the section, not at its start, carries the
  title of an item that should follow it ("Quantitative and Qualitative Disclosures About
  Market Risk" inside an MD&A), so the section may have run past its end;
- ``xref_termination``: the line where the section stopped reads as a cross-reference rather
  than a heading (``sections.heading_check``), or the section ended by the fallback rule;
- ``abrupt_length_change``: words differ from the prior comparable filing's by more than a
  factor of ``ABRUPT`` (3);
- ``short_vs_history``: fewer than ``SHORT`` (one third) of the median words of the issuer's
  previous ``HISTORY`` (4) sections of the same form and type;
- ``parse_disagreement``: words differ from an alternative parse (parser version 1) by more than
  ``DISAGREE`` (10%).

The two history flags are point in time: a filing is compared only with the issuer's filings
available before it (``available`` strictly earlier), so adding later filings never changes an
earlier flag. The thresholds are fixed rules, not fitted to anything.
"""

from __future__ import annotations

import math
import re

import pandas as pd

from pts.text import sections

ABRUPT = 3.0
SHORT = 1 / 3
HISTORY = 4
DISAGREE = 0.10

# page numbers, "Table of Contents" and all-capital running headers at the foot of a page
_SKIP_LINE = re.compile(
    r"^(?:\(?[ivxlcIVXLC\d]{1,4}\)?|(?i:page\s+\d+|table\s+of\s+contents)|[A-Z0-9&.,' \-]{2,60})$"
)
_OPEN_END = re.compile(
    r"(?i)(?:,|\b(?:and|or|see|in|of|to|the|under|also|at|with|by|for|from|on|a|an|our|its|their|"
    r"this|that|which|including|refer|such|as))\s*$"
)
_NEXT_TITLES = {
    (
        "10-K",
        "mdna",
    ): r"quantitative\s+and\s+qualitative\s+disclosures?|financial\s+statements\s+and\s+supplementary",
    (
        "10-Q",
        "mdna",
    ): r"quantitative\s+and\s+qualitative\s+disclosures?|^\W*(?:item\s*4\W*)?controls\s+and\s+procedures",
    ("10-K", "risk_factors"): r"unresolved\s+staff\s+comments|^\W*(?:item\s*2\W*)?properties\W*$",
    (
        "10-Q",
        "risk_factors",
    ): r"unregistered\s+sales\s+of\s+equity|defaults\s+upon\s+senior|^\W*(?:item\s*6\W*)?exhibits\W*$",
}


def ends_incomplete(text: str) -> bool:
    lines = [ln.strip() for ln in text.strip().split("\n") if ln.strip()]
    for ln in reversed(lines):
        if _SKIP_LINE.match(ln):
            continue
        return not re.search(r"[.:;!?)\]\u201d\"']\s*$", ln) and bool(_OPEN_END.search(ln))
    return False


def embedded_next_heading(text: str, form: str, name: str) -> bool:
    pat = _NEXT_TITLES.get((form, name))
    if not pat:
        return False
    body = text.split("\n", 2)[-1] if text.count("\n") >= 2 else ""
    for ln in body.split("\n"):
        if len(ln) <= 100 and re.search(pat, ln.strip(), flags=re.I):
            return True
    return False


def xref_termination(full_text: str, section_text: str, form: str, end_rule: str | None = None) -> bool:
    if end_rule in ("fallback_v1",):
        return True
    i = full_text.find(section_text)
    if i < 0 or not section_text:
        return False
    stop = i + len(section_text)
    if stop >= len(full_text):
        return False
    hc = sections.heading_check(full_text, stop, form)
    return hc["continues_sentence"] or hc["cross_reference_wording"] or hc["untitled_sentence"]


def _ratio_flag(a: float, b: float, factor: float) -> bool:
    if not a or not b or a <= 0 or b <= 0:
        return False
    return abs(math.log(a / b)) > math.log(factor)


def history_flags(frame: pd.DataFrame) -> pd.DataFrame:
    """``frame``: one row per (cik, accession, form, section) with ``words``, ``available``
    (timestamp) and ``prior`` (the prior comparable accession or None). Returns the frame with
    ``abrupt_length_change`` and ``short_vs_history``, computed point in time."""
    f = frame.copy()
    words = f.set_index(["accession", "section"])["words"].to_dict()
    f["abrupt_length_change"] = [
        _ratio_flag(w, words.get((p, s)), ABRUPT) if isinstance(p, str) else False
        for w, p, s in zip(f["words"], f["prior"], f["section"], strict=True)
    ]
    short = pd.Series(False, index=f.index)
    for _, g in f.sort_values("available").groupby(["cik", "form", "section"], sort=False):
        hist: list[tuple[pd.Timestamp, float]] = []
        for idx, row in g.iterrows():
            prev = [w for t, w in hist if t < row["available"]][-HISTORY:]
            if len(prev) >= 2 and row["words"] > 0:
                med = float(pd.Series(prev).median())
                short.loc[idx] = row["words"] < SHORT * med
            if row["words"] > 0:
                hist.append((row["available"], float(row["words"])))
    f["short_vs_history"] = short
    return f


def parse_disagreement(words_a: float, words_b: float) -> bool:
    return _ratio_flag(words_a, words_b, 1 + DISAGREE)
