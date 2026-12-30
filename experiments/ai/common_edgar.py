"""Small EDGAR helpers shared by the X1, X2 and X6 dataset builders. They run on the owner's own
machine (SEC hosts are not reachable from cloud sessions). SEC asks automated clients to send a
User-Agent with a contact; set SEC_USER_AGENT in your shell (for example "Name email") before
running. Nothing here stores or prints it. Requests are spaced to stay under SEC's 10 per second."""

from __future__ import annotations

import html
import json
import os
import re
import time
import urllib.request
from html.parser import HTMLParser

TRACK_A_EXCLUDED = {"AVGO", "MSFT", "GOOGL", "GOOG", "AMZN", "META"}  # Track A contamination rule
TRACK_A_NAME_PATTERNS = re.compile(r"\b(broadcom|microsoft|alphabet|google|amazon|meta platforms)\b", re.I)
_LAST = [0.0]


def _ua() -> str:
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua:
        raise SystemExit("Set SEC_USER_AGENT (name and contact email) in your shell first.")
    return ua


def get(url: str, *, binary: bool = False):
    wait = 0.15 - (time.time() - _LAST[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": _ua(), "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    _LAST[0] = time.time()
    return data if binary else data.decode("utf-8", "replace")


def get_json(url: str) -> dict:
    return json.loads(get(url))


class _Text(HTMLParser):
    SKIP = frozenset({"script", "style", "head"})

    def __init__(self):
        super().__init__()
        self.out, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in ("p", "div", "br", "tr", "li", "h1", "h2", "h3", "table"):
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append("  ")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.out.append(data)


def html_to_text(raw: str) -> str:
    p = _Text()
    p.feed(raw)
    t = html.unescape("".join(p.out)).replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n\n", t).strip()


def is_track_a(ticker: str, text: str = "") -> bool:
    """True if the item touches a Track A company. Such items are dropped, not just hidden.
    Revision 5.1: the whole text is scanned (it scanned only the first 20,000 characters), so
    callers pass exactly the text that would be sent to a model."""
    return ticker.upper() in TRACK_A_EXCLUDED or bool(TRACK_A_NAME_PATTERNS.search(text))
