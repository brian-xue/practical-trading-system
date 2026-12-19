"""B-0 parser regression on the 30 spot-check sections: version 1 against version 2.

Usage:  python scripts/b0_parser_regression.py [--snapshot <id>]

The 30 sections of reports/b0/spot_check__<snap>.md are development and regression fixtures now
(B-0 Amendment 6): their post-fix accuracy is not evidence that the fix generalises. For each
section this runs both parsers on the cached primary document and compares the version-2 section
with the boundaries established independently in the AI review (scripts/b0_ai_boundary_check.py:
a separate stdlib HTML parse, body heading to next item heading). The comparison is on letters
and digits only, so it ignores whitespace and markup differences between the two converters:
start_match / end_match say whether the first / last 200 such characters agree exactly.
Writes reports/b0/parser_regression__<snap>.json. No price or return is read.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import b0_ai_boundary_check as chk  # noqa: E402

from pts.text import sections_v1  # noqa: E402
from pts.text import sections_v2 as sections  # noqa: E402  (pinned: this report compares v1 with v2)

STORE = ROOT / "data" / "raw" / "edgar_text"
K = 200


def alnum(s: str) -> str:
    return re.sub(r"[^0-9a-z]", "", s.lower())


def compare(sec: str, ref: str) -> dict:
    a, b = alnum(sec), alnum(ref)
    out = {"start_match": a[:K] == b[:K], "end_match": a[-K:] == b[-K:], "identical": a == b}
    if not out["end_match"]:
        # how far apart are the ends? positive: version 2 runs past the reference end
        tail = b[-K:]
        j = a.find(tail)
        out["end_offset_chars"] = (len(a) - (j + K)) if j >= 0 else None
        if j < 0:
            k = b.find(a[-K:])
            out["end_offset_chars"] = -(len(b) - (k + K)) if k >= 0 else None
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default="20261216-5cad21be81a9")
    a = ap.parse_args(argv)
    man = {json.loads(ln)["accession"]: json.loads(ln) for ln in (STORE / "manifest.jsonl").open()}
    summ = {int(s["n"]): s for s in json.loads((ROOT / "data/b0_audit/ai_review/summary.json").read_text())}
    ai = {
        int(r["n"]): r
        for r in csv.DictReader(
            (ROOT / f"reports/b0/ai_review/spot_check_ai_labels__{a.snapshot}.csv").open()
        )
    }
    rows = []
    for n in sorted(summ):
        s = summ[n]
        raw = gzip.decompress((STORE / man[s["accession"]]["key"]).read_bytes())
        v1 = sections_v1.extract_section(sections_v1.filing_text(raw), s["form"], s["section"])
        v2 = sections.extract_section(sections.filing_text(raw), s["form"], s["section"])
        it = chk.independent_text(raw.decode("utf-8", errors="ignore"))
        ist, ien = chk.independent_span(it, s["form"], s["section"])
        ref = it[ist:ien]
        c1, c2 = compare(v1["text"], ref), compare(v2["text"], ref)
        rows.append(
            {
                "n": n,
                "cik": s["cik"],
                "accession": s["accession"],
                "form": s["form"],
                "section": s["section"],
                "ai_review_v1": {"start_ok": ai[n]["start_ok"], "end_ok": ai[n]["end_ok"]},
                "words_v1": v1["words"],
                "words_v2": v2["words"],
                "words_reference": len(sections.words(ref)),
                "status_v1": v1["status"],
                "status_v2": v2["status"],
                "end_rule_v2": v2["end_rule"],
                "v1_vs_reference": c1,
                "v2_vs_reference": c2,
                "v2_start_ok": c2["start_match"],
                "v2_end_ok": c2["end_match"],
            }
        )
    passed = sum(r["v2_start_ok"] and r["v2_end_ok"] for r in rows)
    changed = [
        r["n"]
        for r in rows
        if (r["ai_review_v1"]["start_ok"] == "yes" and r["ai_review_v1"]["end_ok"] == "yes")
        != (r["v2_start_ok"] and r["v2_end_ok"])
    ]
    rep = {
        "purpose": "B-0 parser regression, v1 vs v2, on the 30 spot-check sections (development "
        "fixtures; not evidence of generalisation). No prices or returns read.",
        "parser_v2": sections.VERSION,
        "reference": "independent boundaries from scripts/b0_ai_boundary_check.py; compared on "
        f"letters and digits, first/last {K} characters",
        "v1_pass_ai_review": sum(
            r["ai_review_v1"]["start_ok"] == "yes" and r["ai_review_v1"]["end_ok"] == "yes" for r in rows
        ),
        "v2_pass_vs_reference": passed,
        "v1_identical_to_reference": sum(r["v1_vs_reference"]["identical"] for r in rows),
        "v2_identical_to_reference": sum(r["v2_vs_reference"]["identical"] for r in rows),
        "classification_changed": changed,
        "rows": rows,
    }
    dest = ROOT / "reports" / "b0" / f"parser_regression__{a.snapshot}.json"
    dest.write_text(json.dumps(rep, indent=1))
    for r in rows:
        print(
            f"{r['n']:>2} {r['form']} {r['section']:<13} v1 {r['words_v1']:>6} v2 {r['words_v2']:>6} "
            f"ref {r['words_reference']:>6} v2 start={r['v2_start_ok']} end={r['v2_end_ok']} "
            f"identical={r['v2_vs_reference']['identical']} rule={r['end_rule_v2']}"
        )
    print(f"v2 {passed}/30 match the reference; classification changed: {changed}; wrote {dest.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
