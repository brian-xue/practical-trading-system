"""Value-blind selection. The only input is source HTML. No per-document fitting."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from html.parser import HTMLParser

import diagnostics
import evidence
from common_edgar import html_to_text

CAP = 72_000
GAP = "\n[...]\n"
FIELDS = tuple(evidence.ROWS)
TERMS = {
    "revenue": r"revenues?|sales",
    "net_income": r"net (?:income|loss|earnings)",
    "diluted_eps": r"diluted|per share",
    "operating_cash_flow": r"operating activities|operating cash",
    "cash_and_equivalents": r"cash (?:and |& )?cash equivalents",
    "total_debt_long_term": r"long[- ]term debt|maturities|noncurrent debt",
    "shares_outstanding": r"shares (?:of .*? )?outstanding|outstanding shares",
    **evidence.MANUAL,
}
KEYS = {k: re.compile(v, re.I) for k, v in TERMS.items()}
NOTE = re.compile(r"(?i)\b(?:note \d+|definition|accounting polic|footnote|continued|maturities|excludes)")
SCALE = re.compile(r"(?i)\b(?:million|thousand|billion|in dollars|in usd|per.share)")
NUMBER = re.compile(r"^\(?\s*[$€£]?\s*[-\u2212]?\d[\d,]*(?:\.\d+)?\s*\)?%?$")


def norm(text):
    return " ".join(text.split())


@dataclass(frozen=True)
class Block:
    index: int
    title: str
    grid: tuple = ()
    start: int = 0
    uncertain: bool = False

    @property
    def head(self):
        return self.grid[: self.start]

    @property
    def body(self):
        return self.grid[self.start :]

    def render(self, body=None):
        rows = self.grid if body is None else self.head + tuple(body)
        return "\n".join(filter(None, [self.title, *(norm(" ".join(r)) for r in rows)]))


class Layout(HTMLParser):
    """Expand header spans. Never infer a numeric cell across a span or nested layout."""

    skip = frozenset({"script", "style", "head", "ix:header", "ix:hidden", "noscript"})
    breaks = frozenset({"p", "div", "br", "h1", "h2", "h3", "h4", "li", "hr"})

    def __init__(self):
        super().__init__()
        self.blocks = []
        self.buf = []
        self.hidden = []
        self.depth = 0

    def paragraph(self):
        text = norm("".join(self.buf))
        self.buf = []
        for pos in range(0, len(text), 1200):
            self.blocks.append(Block(len(self.blocks), text[pos : pos + 1200]))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        style = re.sub(r"\s", "", (a.get("style") or "").lower())
        if tag in self.skip or "hidden" in a or "display:none" in style or "visibility:hidden" in style:
            if tag not in {"br", "hr", "input", "img", "meta", "link", "col"}:
                self.hidden.append(tag)
            return
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.append(tag)
            return
        if tag == "table":
            self.depth += 1
            if self.depth > 1:
                self.bad = True
                return
            self.paragraph()
            self.grid, self.spans, self.cell, self.caption = [], {}, None, []
            self.bad = False
        elif not self.depth:
            if tag in self.breaks:
                self.paragraph()
        elif tag == "tr":
            self.finish_cell()
            self.grid.append([])
        elif tag in {"td", "th"}:
            self.finish_cell()
            if not self.grid:
                self.grid.append([])
                self.bad = True
            self.cell = []
            spans = []
            for k in ("rowspan", "colspan"):
                v = a.get(k, "1") or ""
                if not re.fullmatch(r"[1-9]\d?", v):
                    self.bad = True
                    v = "1"
                spans.append(int(v))
            self.height, self.width = spans
        elif tag in self.breaks and self.cell is not None:
            self.cell.append(" ")

    def handle_data(self, data):
        if self.hidden:
            return
        if not self.depth:
            self.buf.append(data)
        elif self.cell is not None:
            self.cell.append(data)
        elif data.strip():
            self.caption.append(data)

    def finish_cell(self):
        if self.cell is None:
            return
        row, i = self.grid[-1], len(self.grid) - 1
        while (i, len(row)) in self.spans:
            row.append(self.spans.pop((i, len(row))))
        value = norm("".join(self.cell))
        if (
            (self.height > 1 or self.width > 1)
            and NUMBER.fullmatch(value)
            and not re.fullmatch(r"(?:19|20)\d\d", value)
        ):
            self.bad = True
        for _ in range(self.width):
            for offset in range(1, self.height):
                self.spans[i + offset, len(row)] = value
            row.append(value)
        self.cell = None

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
            return
        if not self.depth:
            if tag in self.breaks:
                self.paragraph()
            return
        if tag in {"th", "td", "tr", "table"}:
            self.finish_cell()
        if tag != "table":
            return
        self.depth -= 1
        if self.depth:
            return
        prior = []
        for b in reversed(self.blocks[-3:]):
            if (
                b.grid
                or len(b.title) > 240
                or not (
                    evidence.TABLE.search(b.title)
                    or SCALE.search(b.title)
                    or evidence.ADJUSTED.search(b.title)
                    or evidence.DATE.search(b.title)
                )
            ):
                break
            prior.insert(0, b.title)
        title = norm(" ".join(prior + self.caption))
        grid = tuple(tuple(r) for r in self.grid if any(r))
        # Require a stub and a numeric cell. Header-only pages cannot authorize the next table.
        start = next(
            (
                i
                for i, r in enumerate(grid)
                if r[0]
                and any(NUMBER.fullmatch(c) and not re.fullmatch(r"(19|20)\d\d", c) for c in r[1:])
                and not re.search(r"(?i)months? ended|as of|years? ended", r[0])
            ),
            len(grid),
        )
        if grid:
            self.blocks.append(Block(len(self.blocks), title, grid, start, self.bad or bool(self.spans)))


def parse(raw):
    p = Layout()
    p.feed(raw)
    p.close()
    if p.depth:
        p.bad = True
        while p.depth and not p.hidden:
            p.handle_endtag("table")
    p.paragraph()
    return p.blocks


def hits(b):
    labels = " ".join(r[0] for r in b.body) if b.body else b.title
    return {k for k, pat in KEYS.items() if pat.search(labels)}


def priority(b):
    text = b.render([])
    return (
        bool(b.grid and evidence.TABLE.search(text)),
        bool(b.grid and SCALE.search(text)),
        len(hits(b)),
        bool(NOTE.search(text)),
        -b.index,
    )


def order(blocks, arm):
    """Return priority order. Keep field queues balanced before taking second hits."""
    if arm == "B":
        return sorted(blocks, key=priority, reverse=True)
    ranked = blocks if arm == "C" else sorted(blocks, key=priority, reverse=True)
    queues = defaultdict(list)
    for b in ranked:
        for field in hits(b):
            queues[field].append(b)
    result = {}
    for i in range(max(map(len, queues.values()), default=0)):
        for field in KEYS:
            if i < len(queues[field]):
                b = queues[field][i]
                result[b.index] = b
                if arm == "D":
                    for j in (b.index - 1, b.index + 1):
                        if 0 <= j < len(blocks) and (
                            NOTE.search(blocks[j].title) or (blocks[j].grid and not blocks[j].head)
                        ):
                            result[j] = blocks[j]
    for b in ranked:
        result[b.index] = b
    return list(result.values())


def select(raw, blocks, arm, budget=CAP):
    if arm == "A":
        return diagnostics.build.select_text(html_to_text(raw), budget)[0]
    if arm not in "BCD" or len(arm) != 1:
        raise ValueError("Unknown arm")
    chosen, seen = {}, set()
    left = budget
    for b in order(blocks, arm):
        full = b.render()
        if full in seen:
            continue
        seen.add(full)
        room = left - (len(GAP) if chosen else 0)
        if room <= 0:
            break
        part = full
        if arm == "C" and b.body:
            # One row either side of each hit, with the original header and explicit gaps.
            keep = set()
            for i, row in enumerate(b.body):
                if any(p.search(row[0]) for p in KEYS.values()):
                    keep.update((i - 1, i, i + 1))
            if keep:
                part = b.render([])
                last = -1
                for i, row in enumerate(b.body):
                    if i in keep:
                        more = (GAP if last + 1 != i else "\n") + norm(" ".join(row))
                        if len(part) + len(more) <= room:
                            part += more
                            last = i
                if last < 0:
                    continue
        if arm == "D" and len(full) > room and b.body:
            # Only fragment an oversized table at row boundaries. Repeat dated headers.
            parts = []
            remaining = room
            last = -2
            for i, row in enumerate(b.body):
                if not any(p.search(row[0]) for p in KEYS.values()):
                    continue
                chunk = b.render([row]) if i != last + 1 else norm(" ".join(row))
                chunk = (("" if not parts else GAP) if i != last + 1 else "\n") + chunk
                if len(chunk) <= remaining:
                    parts.append(chunk)
                    remaining -= len(chunk)
                    last = i
            part = "".join(parts)
        if part and len(part) <= room:
            chosen[b.index] = part
            left = room - len(part)
    return GAP.join(chosen[i] for i in sorted(chosen))
