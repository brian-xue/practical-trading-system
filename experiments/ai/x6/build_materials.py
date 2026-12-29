"""Fetch the 16 X6 documents and the filing after each (to resolve the forecast), on the owner's
machine. For each assigned company it takes the two most recent consecutive 10-Q filings filed
before --before, keeps MD&A plus the notes on liquidity, debt and contingencies, and trims each to
about --max-words words so reading takes 15 to 25 minutes.

  SEC_USER_AGENT="Your Name you@example.com" uv run python experiments/ai/x6/build_materials.py \
      --data runs/ai/x6 --before 2026-01-01

Then, with approval, make_summaries_and_quiz.py writes the AI summaries (one model) and the quiz
(a model from a different provider, so the quiz is not written by the summariser), and freeze.py
seals assignment.json and quiz.json before session 1.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common_edgar import get, get_json, html_to_text, is_track_a

SECTIONS = (
    r"management.s discussion and analysis",
    r"liquidity and capital resources",
    r"commitments and contingencies",
    r"debt",
)


def trim(text: str, max_words: int) -> str:
    parts = []
    for s in SECTIONS:
        m = re.search(s, text, re.I)
        if m:
            parts.append(text[m.start() : m.start() + 20000])
    words = " ".join(parts or [text]).split()
    return " ".join(words[:max_words])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x6")
    ap.add_argument("--before", default="2026-01-01")
    ap.add_argument("--max-words", type=int, default=5000)
    a = ap.parse_args(argv)
    d = Path(a.data)
    plan = json.loads((d / "assignment.json").read_text())
    tmap = {
        v["ticker"].upper(): int(v["cik_str"])
        for v in get_json("https://www.sec.gov/files/company_tickers.json").values()
    }
    (d / "docs").mkdir(parents=True, exist_ok=True)
    meta = {}
    for c in plan["companies"]:
        t = c["ticker"]
        if is_track_a(t):
            raise SystemExit(f"{t} is a Track A company")
        cik = tmap[t]
        sub = get_json(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")["filings"]["recent"]
        qs = sorted(
            [
                (dt, acc, doc)
                for f, dt, acc, doc in zip(
                    sub["form"],
                    sub["filingDate"],
                    sub["accessionNumber"],
                    sub["primaryDocument"],
                    strict=False,
                )
                if f == "10-Q"
            ]
        )
        before = [q for q in qs if q[0] < a.before]
        if len(before) < 2:
            raise SystemExit(
                f"{t}: fewer than two 10-Q filings before {a.before}; re-run design.py with another seed"
            )
        picked = before[-2:]
        after = [q for q in qs if q[0] > picked[-1][0]][:1]
        for k, (dt, acc, doc) in enumerate(picked, start=1):
            url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"
            text = trim(html_to_text(get(url)), a.max_words)
            if is_track_a(t, text):
                raise SystemExit(f"{t}: document names a Track A company; pick another company")
            (d / "docs" / f"{t}-{k}.txt").write_text(text)
            meta[f"{t}-{k}"] = {
                "filed": dt,
                "accession": acc,
                "resolves_with": (picked[1][1] if k == 1 else (after[0][1] if after else None)),
            }
    (d / "docs_meta.json").write_text(json.dumps(meta, indent=1))
    print(f"{len(meta)} documents written")


if __name__ == "__main__":
    main()
