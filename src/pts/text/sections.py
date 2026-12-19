"""Plain text from a filing document, and the sections Track B reads (parser version 3).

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

Version 2 (B-0 Amendment 6, 2026-12-18) fixes two failures found by the B-0 spot check. The
original extractor is kept unchanged in ``sections_v1``.

1. HTML normalisation. Whitespace inside HTML (line breaks of the source file included) is not
   significant, so it is collapsed before block boundaries are marked; only block elements
   (paragraphs, divisions, rows, line breaks, list items, headings) start a new line. Inline
   formatting elements (font, span, b, i, u, a, sup, sub, inline-XBRL ix:* and the like) are
   removed without inserting anything, as a browser renders them, so a heading split inside a
   word by formatting tags ("Ite</font><font>m 7A.") reads whole. Table cells are separated by a
   space, never joined into one word. ``<pre>`` blocks and plain-text filings (which may carry
   SGML table markers such as <TABLE>, <S>, <C>, <PAGE>) keep their own line breaks. Every
   Unicode space is a plain space.
2. End-of-section headings. A line that starts with the next item's number ends the section
   unless there is positive evidence that it is a reference rather than a heading: it continues
   an unfinished sentence on the previous line (a line ending in "see", "and", a comma and so
   on); its heading text carries cross-reference wording ("see", "refer to", "for further
   discussion", "of our annual report" ...); or it is a long line (over 100 characters) without
   the item's own title, which reads as a sentence. Requiring evidence to refuse, rather than a
   title to accept, keeps a real heading with unusual wording ("Item 7A. Market Sensitivity")
   as an end, so the change cannot make a section overrun. If every match after a start is
   refused, version 1's rule applies (``end_rule = "fallback_v1"``). No company, filing or year
   is special-cased.

Version 3 (B-0 Amendment 7, adopted by Brian 2026-12-18) adds two general rules for heading
styles that the fresh validation of version 2 found; version 2 is kept unchanged in
``sections_v2``.

3. Parenthesised item letters. "Item 7(A)", "ITEM 1 (a)" and "Item 7( A )" read as Item 7A and
   Item 1A, for section starts and for end headings alike.
4. A next-item line that points into the item is a reference. When the item's expected title is
   followed on the same line by a dash (en dash, em dash, or a hyphen with a space on either
   side) and further text, the line names a note, a sub-heading or a sentence inside that item
   ("Item 8. Financial Statements and Supplementary Data - Note 26 includes ..."), so it is not
   an end. Unchanged: a heading followed by a dash and nothing else, by more of its own title, or
   by the item's own disposition ("continued", "not applicable", "none", "omitted", "reserved",
   "the information required by this item ...").
   The same test applies to section starts: a start line whose title is followed by a dash and
   further text ("Item 7. Management's Discussion and Analysis ... - Critical Accounting
   Policies", a line of a cross-reference index) points into the section, so it is used only when
   no other start exists. Found by the registered corpus comparison of v2 and v3 before the
   freeze: without it, an index line naming Item 7, no longer closed by the next index line
   naming Item 8, ran through Items 1A to 6 and won as the longest candidate.
   When the section's own start heading is itself written as title, dash and text (a filer that
   puts each item's first sentence on its heading line: "Item 1A. Risk Factors - There are a
   number of factors ..."), the next item's heading is written the same way, so rule 4 is not
   applied to that section's end; version 2's end rule holds. Also found by the corpus check.
"""

from __future__ import annotations

import html
import re

VERSION = "sections-v3"

_HIDDEN = re.compile(r"(?is)<(script|style|head)\b.*?</\1>|<ix:header\b.*?</ix:header>")
_SGML_WRAP = re.compile(r"(?is)<(SEC-HEADER|IMS-HEADER)>.*?</\1>")
_COMMENT = re.compile(r"(?s)<!--.*?-->")
_PRE = re.compile(r"(?is)<pre\b[^>]*>(.*?)</pre>")
_BLOCK_TAGS = (
    "p|div|br|tr|li|ul|ol|dl|dt|dd|h[1-6]|table|thead|tbody|tfoot|section|article|center|"
    "blockquote|hr|title|body|html|caption|page|address|form|header|footer|nav|aside|main"
)
_BLOCK = re.compile(rf"(?i)</?(?:{_BLOCK_TAGS})\b[^>]*>")
_CELL = re.compile(r"(?i)</?(?:td|th)\b[^>]*>")
_TAG = re.compile(r"(?s)<[^>]+>")
_SPACES = re.compile(r"[\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000\t\r\f\v]")
_ZERO_WIDTH = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
_PRE_MARK = "\x00PRE{}\x00"

DASH = r"[\s\-\u2013\u2014:.]*"
ITEM = r"^[ \t]*(?:part\s+i{1,2}\W{0,3}\s*)?item[ \t\u00a0]*"


def _letter(c: str) -> str:
    """An item letter written plain ("7A") or in parentheses ("7(A)", "7 (a)")."""
    return rf"(?:{c}\b|\s*\(\s*{c}\s*\))"


A, B = _letter("a"), _letter("b")
HEADINGS = {
    ("10-K", "risk_factors"): (
        ITEM + r"1" + A + DASH + r"risk\s+factors",
        ITEM + rf"(?:1{B}|2\b|3\b)",
    ),
    ("10-K", "mdna"): (
        ITEM + r"7" + DASH + r"management.{0,3}s\s+discussion",
        ITEM + rf"(?:7{A}|8\b)",
    ),
    ("10-Q", "mdna"): (
        ITEM + r"2" + DASH + r"management.{0,3}s\s+discussion",
        ITEM + r"(?:3|4)\b",
    ),
    ("10-Q", "risk_factors"): (
        ITEM + r"1" + A + DASH + r"risk\s+factors",
        ITEM + rf"(?:1{B}|[2-6]\b)",
    ),
}
SECTIONS = {"10-K": ("risk_factors", "mdna"), "10-Q": ("mdna", "risk_factors")}

# The titles Regulation S-K gives the items that can follow each section, with the common
# variants. Used only to tell a heading from a reference; never to find a start.
_TITLES = {
    "10-K": {
        "1b": r"unresolved\s+staff",
        "2": r"propert",
        "3": r"legal\s+proceed",
        "7a": r"quantitative|qualitative|market\s+risk|disclosures?\s+about",
        "8": r"financial\s+statements|consolidated\s+financial|supplementary\s+data",
    },
    "10-Q": {
        "1b": r"unresolved\s+staff",
        "2": r"unregistered|changes\s+in\s+securities|purchases?\s+of\s+(?:equity|shares)|issuer\s+purchases",
        "3": r"quantitative|qualitative|market\s+risk|defaults",
        "4": r"controls|mine\s+safety|submission\s+of\s+matters|removed|reserved",
        "5": r"other\s+information",
        "6": r"exhibits",
    },
}
_ITEM_NO = re.compile(r"(?i)item[ \t\u00a0]*(\d{1,2})(?:\s*\(\s*([ab])\s*\)|([ab])\b)?")
# rule 4: a dash after the title, then text that is not the item's own disposition
_TITLE_DASH = re.compile(r"\s[\-\u2013\u2014]{1,2}\s*|[\u2013\u2014]\s*")
_DISPOSITION = re.compile(
    r"(?i)^\W*(?:\(?continued\)?|cont\b|not\s+applicable|none\b|omitted|reserved|removed|"
    r"(?:the\s+)?information\s+(?:required|called\s+for)|this\s+item\b)"
)
# A previous line that ends like this is an unfinished sentence, so the next line continues it.
_CONTINUES = re.compile(
    r"(?i)(?:,|\b(?:see|and|or|in|of|to|the|under|also|at|with|refer|including|per|from|by|on|"
    r"within|our|this|its|their|a|an|as|for|into|captioned|entitled|titled))\s*$"
)
_XREF = re.compile(
    r"(?i)\bsee\b|\brefer(?:red)?\s+to\b|\bfor\s+(?:a\s+|more\s+|further\s+|additional\s+)?"
    r"(?:further\s+)?(?:discussion|information|detail)|\bdiscussed\s+(?:in|under|below|above)\b|"
    r"\bdescribed\s+(?:in|under|below|above)\b|\b(?:of|in)\s+(?:this|our|the|its)\s+"
    r"(?:report|annual\s+report|quarterly\s+report|form\s+10)|\bincluded\s+(?:in|under|elsewhere)\b"
)
_HEADING_WINDOW = 160  # characters after the item number in which its title is looked for
_SHORT_LINE = 100  # an untitled line longer than this reads as a sentence, not a heading


def _normalise_html(s: str) -> str:
    pres: list[str] = []

    def keep_pre(m: re.Match) -> str:
        pres.append(_TAG.sub("", m.group(1)))
        return "\n" + _PRE_MARK.format(len(pres) - 1) + "\n"

    s = _COMMENT.sub(" ", s)
    s = _PRE.sub(keep_pre, s)
    s = re.sub(r"[ \t\r\n\f\v]+", " ", s)  # source whitespace is insignificant in HTML
    s = _BLOCK.sub("\n", s)
    s = _CELL.sub(" ", s)
    s = _TAG.sub("", s)  # inline formatting: no space, as rendered
    for i, p in enumerate(pres):
        s = s.replace(_PRE_MARK.format(i), p)
    return s


def filing_text(raw: bytes | str) -> str:
    """Text with one line per block element, so item headings start lines. Works on HTML,
    inline-XBRL HTML (the hidden ix:header is dropped) and old plain-text filings."""
    s = raw.decode("utf-8", errors="ignore") if isinstance(raw, bytes) else raw
    s = _SGML_WRAP.sub(" ", s)
    s = _HIDDEN.sub(" ", s)
    # HTML only if it has HTML text markup; old plain-text filings carry SGML table markers
    # (<TABLE>, <CAPTION>, <S>, <C>, <PAGE>) and must keep their own line breaks
    if re.search(r"(?i)<(?:html|body|p|div|font|br)\b", s):
        s = _normalise_html(s)
    else:
        s = _TAG.sub(" ", s)
    s = html.unescape(s)
    s = _ZERO_WIDTH.sub("", _SPACES.sub(" ", s))
    lines = (re.sub(r" +", " ", ln).strip() for ln in s.split("\n"))
    return "\n".join(ln for ln in lines if ln)


def words(text: str) -> list[str]:
    return re.findall(r"[a-z][a-z'\-]+", text.lower())


def _prev_line(text: str, pos: int) -> str:
    end = text.rfind("\n", 0, pos)
    if end < 0:
        return ""
    start = text.rfind("\n", 0, end)
    return text[start + 1 : end].strip()


def _points_into(text: str, title_end: int) -> bool:
    """Rule 4: after a heading's title, a dash on the same line followed by further text that is
    not the item's own disposition."""
    eol = text.find("\n", title_end)
    line_end = eol if eol >= 0 else len(text)
    d = _TITLE_DASH.search(text, title_end, line_end)
    if not d:
        return False
    after_dash = text[d.end() : line_end]
    return len(re.findall(r"[A-Za-z]{2,}", after_dash)) >= 2 and not _DISPOSITION.match(after_dash)


def heading_check(text: str, pos: int, form: str, rule4: bool = True) -> dict:
    """Does the end-pattern match at ``pos`` look like a section heading? Returns the reasons,
    so diagnostics can report why a candidate was refused."""
    m = _ITEM_NO.search(text, pos, pos + 40)
    item = (m.group(1) + (m.group(2) or m.group(3) or "")).lower() if m else ""
    title_re = _TITLES.get(form, {}).get(item)
    after = text[m.end() : m.end() + _HEADING_WINDOW] if m else ""
    # the title may sit on the next line or two, but not beyond a second line break
    after = "\n".join(after.split("\n")[:3])
    t = re.search(title_re, after, flags=re.I) if title_re else None
    # the heading's own text: from the match to the end of the line holding the title (at most
    # 60 characters past the title word); a heading line that ends mid-sentence takes its next
    # line too, so "Item 7A -- Quantitative and / Qualitative ... for further discussion." is read
    # as the sentence it is
    points_into = False
    if m and t:
        te = m.end() + t.end()
        eol = text.find("\n", te)
        line_end = eol if eol >= 0 else len(text)
        points_into = rule4 and _points_into(text, te)
        head = text[pos : min(te + 60, line_end)]
        if _CONTINUES.search(text[pos:line_end]):
            nxt = text.find("\n", eol + 1) if eol >= 0 else -1
            head += " " + text[eol + 1 : nxt if nxt >= 0 else len(text)][:120]
    else:
        head = text[pos : pos + 120].split("\n")[0]
    prev = _prev_line(text, pos)
    finished = re.search(r"[.:;!?)\]\u201d\"'\d]\s*$", prev)
    continues = bool(prev) and not finished and bool(_CONTINUES.search(prev))
    xref = bool(_XREF.search(head))
    eol = text.find("\n", pos)
    line = text[pos : eol if eol >= 0 else len(text)]
    sentence_like = not t and len(line) > _SHORT_LINE
    return {
        "item": item,
        "titled": bool(t),
        "continues_sentence": continues,
        "cross_reference_wording": xref,
        "untitled_sentence": sentence_like,
        "points_into_item": points_into,
        "heading": not (continues or xref or sentence_like or points_into),
    }


def _title_end(text: str, m: re.Match) -> int:
    """End of the section's full title on the start line: the start pattern matches only its
    first words, so skip the rest of the title (letters, spaces, apostrophes, "&", commas)."""
    t = re.match(r"[A-Za-z \t'\u2019&,]*", text[m.end() : m.end() + 200])
    return m.end() + len(t.group(0).rstrip()) if t else m.end()


def _end_positions(text: str, end_pat: str, form: str, rule4: bool = True) -> tuple[list[int], list[int]]:
    """End candidates: (matches that pass ``heading_check``, every line-start match)."""
    every = [m.start() for m in re.finditer(end_pat, text, flags=re.I | re.M)]
    titled = [p for p in every if heading_check(text, p, form, rule4)["heading"]]
    return titled, every


def extract_section(text: str, form: str, name: str, min_words: int = 250) -> dict:
    start_pat, end_pat = HEADINGS[(form, name)]
    found = list(re.finditer(start_pat, text, flags=re.I | re.M))
    # rule 4 for starts: a start line that continues after its title with a dash and further text
    # points into the section (an index line); used only if there is no other start
    pointer = {m.start(): _points_into(text, _title_end(text, m)) for m in found}
    plain = [p for p, ptr in pointer.items() if not ptr]
    starts = plain or list(pointer)
    if not starts:
        return {"status": "missing", "text": "", "words": 0, "candidates": 0, "end_rule": None}
    ends = {r4: _end_positions(text, end_pat, form, r4) for r4 in {not pointer[s] for s in starts}}
    best, rule = "", None
    for s in starts:
        titled, every = ends[not pointer[s]]  # a "title - text" start heading: no rule 4 at its end
        stop = next((e for e in titled if e > s + 20), None)
        how = "heading"
        if stop is None:  # no accepted heading follows: version 1's rule on every match
            stop = next((e for e in every if e > s + 20), len(text))
            how = "fallback_v1" if stop < len(text) else "document_end"
        body = text[s:stop]
        if len(body) > len(best):
            best, rule = body, how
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
    return {"status": status, "text": best, "words": n, "candidates": len(starts), "end_rule": rule}


def extract_sections(text: str, form: str, min_words: int = 250) -> dict[str, dict]:
    return {name: extract_section(text, form, name, min_words) for name in SECTIONS[form]}
