"""B-0 Amendment 7: the independent 15-section 10-K MD&A check of frozen parser v3.

Usage:
    python scripts/b0_amendment7_check.py draw       # fix the sample (after the v3 freeze, before review)
    python scripts/b0_amendment7_check.py evidence   # boundary evidence for the AI-assisted review

``draw`` follows the procedure fixed in Amendment 7 before the draw: the frame is every 10-K MD&A
section with status ok in an original filing of the 150-company corpus under v3
(scripts/b0_parser_impact.py extract --versions v3), minus every accession used in the 60 earlier
sections (the 30 pilot and 30 fresh-validation samples). The order is a permutation with seed
20261221; sections are taken in that order subject to one section per company, at most 2 per
filing year and at most 6 (40% of 15) per SIC division, the caps of Amendment 6. A cap is relaxed
only if the stratum cannot be filled, and any relaxation is recorded. The optional blind human
audit subset of 5 uses seed 20261222. Writes reports/b0/amendment7_check/sample.csv (identifiers
only) and draw.json.

``evidence`` re-reads each sampled document from the SHA-256-verified store, extracts the section
with frozen v3, finds the section boundaries with the independent stdlib converter of
scripts/b0_ai_boundary_check.py, and writes a review pack per section to
data/b0_audit/amendment7_check/ (local, never committed). Because v2's fresh review showed the
independent span shares the extractor's heading patterns, each pack also lists every item-like
line of the independent text with a wider pattern (parenthesised letters, dashes, pointer lines)
and the v2 section for comparison. No price or return is read.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import b0_ai_boundary_check as chk  # noqa: E402

from pts.text import sections, sections_v2  # noqa: E402

EXTRACT = ROOT / "data" / "b0_audit" / "extraction"
STORE = ROOT / "data" / "raw" / "edgar_text"
OUT = ROOT / "reports" / "b0" / "amendment7_check"
PACK = ROOT / "data" / "b0_audit" / "amendment7_check"
PILOT_LABELS = ROOT / "reports" / "b0" / "spot_check_labels__20261216-5cad21be81a9.csv"
FRESH_SAMPLE = ROOT / "reports" / "b0" / "fresh_validation" / "sample.csv"
SEED, AUDIT_SEED, AUDIT_N = 20261221, 20261222, 5
SIZE, YEAR_CAP, INDUSTRY_CAP = 15, 2, 0.40
WIDE = re.compile(r"(?im)^.{0,25}?\bitem\s*\d{1,2}\s*(?:\(\s*[a-z]\s*\)|[a-z]\b)?.*$")


def _frame() -> pd.DataFrame:
    meta = pd.read_parquet(EXTRACT / "filings.parquet")
    sec = pd.read_parquet(EXTRACT / "v3" / "sections.parquet")
    f = sec[
        (sec["status"] == "ok") & ~sec["is_amendment"] & (sec["form"] == "10-K") & (sec["section"] == "mdna")
    ]
    f = f.merge(meta[["accession", "filing_date", "ext", "sic_division"]], on="accession")
    f["year"] = f["filing_date"].dt.year
    used = set(pd.read_csv(PILOT_LABELS, dtype=str)["accession"]) | set(
        pd.read_csv(FRESH_SAMPLE, dtype=str)["accession"]
    )
    return f[~f["accession"].isin(used)].copy(), len(used)


def draw(_a) -> int:
    f, n_used = _frame()
    pool = f.sort_values("accession")
    order = pool.iloc[np.random.default_rng(SEED).permutation(len(pool))]
    icap = math.floor(INDUSTRY_CAP * SIZE)
    got: list[dict] = []
    relaxed: list[str] = []
    for caps in (("year", "industry"), ("industry",), ()):
        for r in order.itertuples(index=False):
            if len(got) == SIZE:
                break
            if any(g["cik"] == r.cik for g in got):
                continue
            if "year" in caps and sum(g["year"] == r.year for g in got) >= YEAR_CAP:
                continue
            if "industry" in caps and sum(g["sic_division"] == r.sic_division for g in got) >= icap:
                continue
            got.append(r._asdict())
        if len(got) == SIZE:
            break
        relaxed.append(f"dropped caps after {caps}")
    s = pd.DataFrame(got)
    s.insert(0, "n", range(1, len(s) + 1))
    s["stratum"] = "10-K mdna"
    audit = set(
        np.random.default_rng(AUDIT_SEED).choice(s["n"].to_numpy(), size=AUDIT_N, replace=False).tolist()
    )
    s["audit"] = ["yes" if n in audit else "" for n in s["n"]]
    keep = [
        "n",
        "stratum",
        "cik",
        "accession",
        "form",
        "section",
        "year",
        "sic_division",
        "ext",
        "words",
        "audit",
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    s[keep].to_csv(OUT / "sample.csv", index=False)
    info = {
        "procedure": "B-0 Amendment 7 (fixed before the draw); frame = v3 ok 10-K MD&A sections of "
        "original filings of the 150 companies, minus the accessions of the 60 earlier sections",
        "parser": sections.VERSION,
        "parser_sha256": hashlib.sha256((ROOT / "src/pts/text/sections.py").read_bytes()).hexdigest(),
        "seed": SEED,
        "audit_seed": AUDIT_SEED,
        "frame_size": len(f),
        "excluded_accessions": n_used,
        "caps": {
            "per_company": 1,
            "per_year": YEAR_CAP,
            "industry_share": INDUSTRY_CAP,
            "industry_cap_sections": icap,
        },
        "relaxed": relaxed,
        "distinct_companies": int(s["cik"].nunique()),
        "years": s["year"].value_counts().sort_index().to_dict(),
        "industries": s["sic_division"].value_counts().to_dict(),
        "formats": s["ext"].value_counts().to_dict(),
        "audit_rows": sorted(audit),
    }
    (OUT / "draw.json").write_text(json.dumps(info, indent=1, default=int))
    print(json.dumps(info, indent=1, default=int))
    return 0


def _norm_pos(src: str, pos: int) -> int:
    return sum(1 for ch in src[:pos] if ch.isalnum())


def evidence(_a) -> int:
    s = pd.read_csv(OUT / "sample.csv", dtype={"accession": str})
    man = {json.loads(ln)["accession"]: json.loads(ln) for ln in (STORE / "manifest.jsonl").open()}
    PACK.mkdir(parents=True, exist_ok=True)
    summary = []
    for r in s.itertuples(index=False):
        m = man[r.accession]
        raw = gzip.decompress((STORE / m["key"]).read_bytes())
        txt = sections.filing_text(raw)
        rep = sections.extract_section(txt, r.form, r.section)
        x = rep["text"]
        xs = txt.find(x)
        xe = xs + len(x)
        old = sections_v2.extract_section(sections_v2.filing_text(raw), r.form, r.section)
        it = chk.independent_text(raw.decode("utf-8", errors="ignore"))
        ist, ien = chk.independent_span(it, r.form, r.section)
        xw, iw = len(x.split()), len(it[ist:ien].split())
        rec = {
            "n": int(r.n),
            "cik": int(r.cik),
            "accession": r.accession,
            "url": m["url"],
            "sha256_ok": hashlib.sha256(raw).hexdigest() == m["sha256"],
            "status": rep["status"],
            "end_rule": rep.get("end_rule"),
            "start_candidates": rep["candidates"],
            "extracted_words": xw,
            "independent_words": iw,
            "v2_words": len(old["text"].split()),
            "v2_same": re.sub(r"\W", "", old["text"]) == re.sub(r"\W", "", x),
            "word_ratio": round(xw / iw, 3) if iw else None,
            "d_start_alnum": _norm_pos(txt, xs) - _norm_pos(it, ist),
            "d_end_alnum": _norm_pos(txt, xe) - _norm_pos(it, ien),
        }
        summary.append(rec)
        with (PACK / f"{r.n:02d}.txt").open("w") as fh:
            fh.write(
                json.dumps(rec) + "\n\n## every item-like line of the independent text (position | line)\n"
            )
            for h in WIDE.finditer(it):
                mark = (
                    " <== independent start"
                    if h.start() == ist
                    else (" <== independent end" if h.start() == ien else "")
                )
                fh.write(f"{h.start() / max(1, len(it)):.4f} | {h.group(0)[:130]}{mark}\n")
            fh.write(
                f"\n## extracted section spans {xs / len(txt):.4f} to {xe / len(txt):.4f}"
                " of the extractor text\n"
            )
            fh.write("\n## extractor text: 600 chars before extracted start\n" + txt[max(0, xs - 600) : xs])
            fh.write("\n\n## extracted: first 1000 chars\n" + x[:1000])
            fh.write("\n\n## extracted: last 1200 chars\n" + x[-1200:])
            fh.write("\n\n## extractor text: 1200 chars after extracted end\n" + txt[xe : xe + 1200])
            fh.write("\n\n## independent parse: section start\n" + it[ist : ist + 500])
            fh.write(
                "\n\n## independent parse: before its end, then >>> the next item\n"
                + it[max(ist, ien - 800) : ien]
            )
            fh.write("\n>>>\n" + it[ien : ien + 400] + "\n")
    (PACK / "summary.json").write_text(json.dumps(summary, indent=1))
    for e in summary:
        flag = "" if e["word_ratio"] and 0.95 <= e["word_ratio"] <= 1.05 else "  <-- check"
        print(
            f"{e['n']:>2} {e['extracted_words']:>6} vs ind {e['independent_words']:>6} v2 {e['v2_words']:>6} "
            f"ratio {e['word_ratio']} d_start {e['d_start_alnum']:>7} d_end {e['d_end_alnum']:>7} "
            f"cand {e['start_candidates']} {e['end_rule']}{flag}"
        )
    print(f"wrote {PACK}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["draw", "evidence"])
    a = ap.parse_args(argv)
    return draw(a) if a.step == "draw" else evidence(a)


if __name__ == "__main__":
    raise SystemExit(main())
