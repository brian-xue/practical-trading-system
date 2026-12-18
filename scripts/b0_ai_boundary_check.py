"""Evidence pack for the AI-assisted review of the B-0 section spot check. Read-only.

Usage:  python scripts/b0_ai_boundary_check.py [--snapshot <id>] [--out data/b0_audit/ai_review]

For each of the 30 spot-check sections it
1. checks the cached primary document against its SHA-256 in data/raw/edgar_text/manifest.jsonl;
2. reproduces the extracted section with the unmodified extractor (pts.text.sections) and checks
   that its first 500 characters equal the START text of spot_check__<snap>.md;
3. converts the raw HTML a second time with an independent stdlib HTMLParser converter (different
   block rules; inline tags joined without a space) and lists every item-heading line in it;
4. re-finds the section independently in that text (the body heading with the most text before
   the next item heading that is followed by its title) and counts its words;
5. writes, per section, the heading inventory and the text around the extracted start and end
   (<out>/NN.txt, public SEC text, not committed) and a summary (<out>/summary.json).

It changes nothing in the extractor, reads no prices or returns, and never writes the label
sheets. The start_ok/end_ok judgements are made by the reviewer from this evidence; the script
only gathers it.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pts.text import sections_v1 as sections  # noqa: E402  (the review judged parser v1)

STORE = ROOT / "data" / "raw" / "edgar_text"
BLOCKS = {
    "p",
    "div",
    "br",
    "tr",
    "li",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "table",
    "section",
    "center",
    "td",
    "th",
    "pre",
    "hr",
    "ul",
    "ol",
    "dt",
    "dd",
    "blockquote",
}
HIDDEN = {"script", "style", "head", "ix:header"}
HEAD = re.compile(r"(?im)^[ \t]*(?:part\s+i{1,2}\W{0,3}\s*)?item\s*\d{1,2}[ab]?\b.*$")
START = {
    ("10-K", "mdna"): "7",
    ("10-Q", "mdna"): "2",
    ("10-K", "risk_factors"): "1a",
    ("10-Q", "risk_factors"): "1a",
}
NEXT = {
    ("10-K", "mdna"): "(7a|8)",
    ("10-Q", "mdna"): "(3|4)",
    ("10-K", "risk_factors"): "(1b|2|3)",
    ("10-Q", "risk_factors"): "(1b|2|3|4|5|6)",
}
TITLE = {"mdna": "management", "risk_factors": "risk"}
NEXT_TITLE = (
    "quantitative|financial|controls|unresolved|properties|legal|unregistered|defaults|mine|"
    "other|exhibits|submission"
)


class _Conv(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        self.skip += t in HIDDEN
        if t in BLOCKS:
            self.out.append("\n")

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in HIDDEN:
            self.skip = max(0, self.skip - 1)
        if t in BLOCKS:
            self.out.append("\n")

    def handle_data(self, d):
        if not self.skip:
            self.out.append(d)


def independent_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(SEC-HEADER|IMS-HEADER)>.*?</\1>", " ", raw)
    if not re.search(r"(?i)<(html|p|div|table)\b", raw):
        return raw
    c = _Conv()
    c.feed(raw)
    s = "".join(c.out).replace("\u00a0", " ").replace("\u200b", "")
    return "\n".join(ln for ln in (re.sub(r"\s+", " ", x).strip() for x in s.split("\n")) if ln)


def independent_span(it: str, form: str, sec: str) -> tuple[int, int]:
    k = (form, sec)
    head = r"(?im)^item\s*" + START[k] + r"\b[\s.:\u2014\u2013-]*\n?\s*" + TITLE[sec]
    nxt = r"(?im)^item\s*" + NEXT[k] + r"\b[\s.:\u2014\u2013-]*\n?\s*(" + NEXT_TITLE + ")"
    best = (0, 0)
    for m in re.finditer(head, it):
        st = m.start()
        en = next((e.start() for e in re.finditer(nxt, it) if e.start() > st + 50), len(it))
        if en - st > best[1] - best[0]:
            best = (st, en)
    return best


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default="20261216-5cad21be81a9")
    ap.add_argument("--out", default=str(ROOT / "data" / "b0_audit" / "ai_review"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    man = {}
    for ln in (STORE / "manifest.jsonl").open():
        r = json.loads(ln)
        man[r["accession"]] = r
    sheet = (ROOT / "reports" / "b0" / f"spot_check__{a.snapshot}.md").read_text()
    blocks = re.split(r"(?m)^## ", sheet)[1:]
    labels = list(csv.DictReader((ROOT / "reports" / "b0" / f"spot_check_labels__{a.snapshot}.csv").open()))
    summary = []
    for lab, blk in zip(labels, blocks, strict=True):
        n, cik, acc, sec = int(lab["n"]), lab["cik"], lab["accession"], lab["section"]
        assert blk.startswith(f"cik {cik} {acc} {sec}"), n
        m = man[acc]
        raw = gzip.decompress((STORE / m["key"]).read_bytes())
        sha_ok = hashlib.sha256(raw).hexdigest() == m["sha256"]
        words_sheet = int(re.search(r"\((\d+) words\)", blk).group(1))
        txt = sections.filing_text(raw)
        doc = m["url"].rsplit("/", 1)[1]
        order = ("10-Q", "10-K") if re.search(r"(?i)10-?v?q", doc) else ("10-K", "10-Q")
        form, rep = None, None
        for f in order:
            r = sections.extract_section(txt, f, sec)
            if len(r["text"].split()) == words_sheet:
                form, rep = f, r
                break
        assert rep is not None, f"sample {n}: extraction not reproduced"
        x = rep["text"]
        xs = txt.find(x)
        xe = xs + len(x)
        sheet_start = blk.split("START: ", 1)[1].split("\n\nEND: ")[0]
        it = independent_text(raw.decode("utf-8", errors="ignore"))
        ist, ien = independent_span(it, form, sec)
        iw = len(it[ist:ien].split())
        summary.append(
            {
                "n": n,
                "cik": cik,
                "accession": acc,
                "section": sec,
                "form": form,
                "url": m["url"],
                "sha256_ok": sha_ok,
                "sheet_start_matches": x[:500] == sheet_start,
                "extracted_words": words_sheet,
                "independent_words": iw,
                "word_ratio": round(words_sheet / iw, 3) if iw else None,
                "start_candidates": rep["candidates"],
                "extracted_start_frac": round(xs / len(txt), 3),
                "extracted_end_frac": round(xe / len(txt), 3),
                "independent_start_frac": round(ist / len(it), 3),
                "independent_end_frac": round(ien / len(it), 3),
            }
        )
        with (out / f"{n:02d}.txt").open("w") as fh:
            fh.write(json.dumps(summary[-1]) + "\n\n## independent heading inventory (position | line)\n")
            for h in HEAD.finditer(it):
                fh.write(f"{h.start() / len(it):.3f} | {h.group(0)[:110]}\n")
            fh.write("\n## extractor text: 800 chars before extracted start\n" + txt[max(0, xs - 800) : xs])
            fh.write("\n\n## extracted: first 1200 chars\n" + x[:1200])
            fh.write("\n\n## extracted: last 1500 chars\n" + x[-1500:])
            fh.write("\n\n## extractor text: 1500 chars after extracted end\n" + txt[xe : xe + 1500])
            fh.write("\n\n## independent parse: section start\n" + it[ist : ist + 600])
            fh.write(
                "\n\n## independent parse: last text before next item, then the next item\n"
                + it[max(ist, ien - 1000) : ien]
                + "\n>>>\n"
                + it[ien : ien + 400]
                + "\n"
            )
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    for s in summary:
        flag = "" if s["word_ratio"] and 0.95 <= s["word_ratio"] <= 1.05 else "  <-- check"
        print(
            f"{s['n']:>2} {s['form']} {s['section']:<13} sha={s['sha256_ok']} "
            f"sheet={s['sheet_start_matches']} "
            f"words {s['extracted_words']:>6} vs {s['independent_words']:>6} ratio {s['word_ratio']}{flag}"
        )
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
