"""B-0 Amendment 7 regression: parser v3 on all 60 development fixtures.

Usage:  python scripts/b0_parser_v3_regression.py

Fixtures (none is evidence that the fix generalises):
- the 30 pilot spot-check sections (reports/b0/spot_check__20261216-5cad21be81a9.md), compared with
  the boundaries established independently in the AI review (scripts/b0_ai_boundary_check.py);
- the 30 sections of the fresh validation of v2 (reports/b0/fresh_validation/sample.csv). For the
  28 that passed, v3 must give the same section as v2 (letters and digits identical). Samples 6
  and 14 failed under v2 and must now end at their filing boundaries: sample 6 immediately before
  its "ITEM 7(A)." heading, sample 14 immediately before the real "Item 7A" heading, keeping the
  "Item 8 ... - Note 26 includes" paragraph.

Writes reports/b0/parser_v3_regression__20261216-5cad21be81a9.json. No price or return is read.
"""

from __future__ import annotations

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
from b0_parser_regression import compare  # noqa: E402

from pts.text import sections, sections_v2  # noqa: E402

STORE = ROOT / "data" / "raw" / "edgar_text"
SNAP = "20261216-5cad21be81a9"
# filing boundaries of the two fresh failures, from the AI-assisted review of v2
FRESH_EXPECTED_NEXT = {6: r"^ITEM\s*7\s*\(A\)", 14: r"^ITEM\s*7A\.?\s*QUANTITATIVE"}


def alnum(s: str) -> str:
    return re.sub(r"[^0-9a-z]", "", s.lower())


def _run(mod, raw: bytes, form: str, name: str) -> tuple[dict, str, int]:
    t = mod.filing_text(raw)
    r = mod.extract_section(t, form, name)
    end = t.find(r["text"]) + len(r["text"])
    return r, t, end


def main() -> int:
    man = {json.loads(ln)["accession"]: json.loads(ln) for ln in (STORE / "manifest.jsonl").open()}
    summ = {int(s["n"]): s for s in json.loads((ROOT / "data/b0_audit/ai_review/summary.json").read_text())}
    rows = []
    for n in sorted(summ):  # pilot 30
        s = summ[n]
        raw = gzip.decompress((STORE / man[s["accession"]]["key"]).read_bytes())
        v2, _, _ = _run(sections_v2, raw, s["form"], s["section"])
        v3, _, _ = _run(sections, raw, s["form"], s["section"])
        it = chk.independent_text(raw.decode("utf-8", errors="ignore"))
        ist, ien = chk.independent_span(it, s["form"], s["section"])
        c = compare(v3["text"], it[ist:ien])
        rows.append(
            {
                "set": "pilot",
                "n": n,
                "accession": s["accession"],
                "form": s["form"],
                "section": s["section"],
                "words_v2": v2["words"],
                "words_v3": v3["words"],
                "v3_same_as_v2": alnum(v2["text"]) == alnum(v3["text"]),
                "v3_start_ok": c["start_match"],
                "v3_end_ok": c["end_match"],
                "check": "independent boundaries",
            }
        )
    for r in csv.DictReader((ROOT / "reports/b0/fresh_validation/sample.csv").open()):  # fresh 30
        n = int(r["n"])
        raw = gzip.decompress((STORE / man[r["accession"]]["key"]).read_bytes())
        v2, _, _ = _run(sections_v2, raw, r["form"], r["section"])
        v3, t3, e3 = _run(sections, raw, r["form"], r["section"])
        same = alnum(v2["text"]) == alnum(v3["text"])
        row = {
            "set": "fresh",
            "n": n,
            "accession": r["accession"],
            "form": r["form"],
            "section": r["section"],
            "words_v2": v2["words"],
            "words_v3": v3["words"],
            "v3_same_as_v2": same,
        }
        if n in FRESH_EXPECTED_NEXT:
            nxt = t3[e3 : e3 + 200]
            row.update(
                {
                    "v3_start_ok": alnum(v3["text"])[:200] == alnum(v2["text"])[:200],
                    "v3_end_ok": bool(re.match(FRESH_EXPECTED_NEXT[n], nxt, flags=re.I)),
                    "next_after_v3_end": nxt[:80],
                    "check": "filing boundary from the AI review of v2",
                }
            )
            if n == 14:
                row["keeps_item8_pointer"] = "Note 26 includes" in v3["text"]
        else:
            row.update({"v3_start_ok": same, "v3_end_ok": same, "check": "identical to v2 (passed review)"})
        rows.append(row)
    ok = [r for r in rows if r["v3_start_ok"] and r["v3_end_ok"]]
    rep = {
        "purpose": "B-0 Amendment 7: parser v3 regression on the 60 development fixtures (30 pilot, 30 "
        "fresh). Not evidence of generalisation. No prices or returns read.",
        "parser": sections.VERSION,
        "pass": len(ok),
        "of": len(rows),
        "pilot_pass": sum(r["set"] == "pilot" for r in ok),
        "fresh_pass": sum(r["set"] == "fresh" for r in ok),
        "changed_vs_v2": [(r["set"], r["n"]) for r in rows if not r["v3_same_as_v2"]],
        "failures": [(r["set"], r["n"]) for r in rows if r not in ok],
        "rows": rows,
    }
    dest = ROOT / "reports" / "b0" / f"parser_v3_regression__{SNAP}.json"
    dest.write_text(json.dumps(rep, indent=1))
    for r in rows:
        if not r["v3_same_as_v2"] or r not in ok:
            print(r)
    print({k: rep[k] for k in ("pass", "of", "pilot_pass", "fresh_pass", "changed_vs_v2", "failures")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
