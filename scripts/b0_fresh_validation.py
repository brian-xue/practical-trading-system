"""B-0 fresh validation of parser v2 (Amendments 5 and 6): draw, then gather review evidence.

Usage:
    python scripts/b0_fresh_validation.py draw       # fix the 30-section sample (before review)
    python scripts/b0_fresh_validation.py evidence   # boundary evidence for the AI review

``draw`` follows the procedure fixed in Amendment 6 before any section was looked at. The frame
is the v2 extraction of the 150-company corpus (scripts/b0_parser_impact.py extract): original
filings whose section status is ok, minus every accession of the 30 pilot samples. Strata, seed
20261219 and the company, year and industry caps are as written in the amendment. The blind audit
subset of 5 uses seed 20261220. It writes reports/b0/fresh_validation/sample.csv (identifiers
only) and draw.json (procedure, caps relaxed, spread).

``evidence`` re-reads each sampled document from the SHA-256-verified store, extracts the section
with the frozen v2 parser, finds the section's own boundaries with the independent converter of
scripts/b0_ai_boundary_check.py, and writes a review pack per section to
data/b0_audit/fresh_validation/ (local, never committed): heading inventory, text around both
extracted boundaries and both independent boundaries, word counts, and a readable full copy with
boundary markers. No price or return is read.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import b0_ai_boundary_check as chk  # noqa: E402

from pts.text import sections_v2 as sections  # noqa: E402  (pinned: the fresh validation judged parser v2)

EXTRACT = ROOT / "data" / "b0_audit" / "extraction"
STORE = ROOT / "data" / "raw" / "edgar_text"
OUT = ROOT / "reports" / "b0" / "fresh_validation"
PACK = ROOT / "data" / "b0_audit" / "fresh_validation"
PILOT_LABELS = ROOT / "reports" / "b0" / "spot_check_labels__20261216-5cad21be81a9.csv"
SEED, AUDIT_SEED, AUDIT_N = 20261219, 20261220, 5
# stratum name, form, section, size, per-year cap
STRATA = [
    ("10-K mdna", "10-K", "mdna", 15, 2),
    ("10-Q mdna", "10-Q", "mdna", 8, 1),
    ("10-K risk_factors", "10-K", "risk_factors", 5, 1),
    ("10-Q risk_factors", "10-Q", "risk_factors", 2, 1),
]
INDUSTRY_CAP = 0.40


def _frame() -> pd.DataFrame:
    meta = pd.read_parquet(EXTRACT / "filings.parquet")
    sec = pd.read_parquet(EXTRACT / "v2" / "sections.parquet")
    f = sec[(sec["status"] == "ok") & ~sec["is_amendment"]].merge(
        meta[["accession", "filing_date", "ext", "sic_division"]], on="accession"
    )
    f["year"] = f["filing_date"].dt.year
    pilot = set(pd.read_csv(PILOT_LABELS, dtype=str)["accession"])
    return f[~f["accession"].isin(pilot)].copy()


def draw(_a) -> int:
    f = _frame()
    rng = np.random.default_rng(SEED)
    chosen: list[dict] = []
    used_ciks: set[int] = set()
    relaxed: dict[str, list[str]] = {}
    for name, form, section, size, ycap in STRATA:
        pool = f[(f["form"] == form) & (f["section"] == section)].sort_values("accession")
        order = pool.iloc[rng.permutation(len(pool))]
        icap = math.floor(INDUSTRY_CAP * size) or 1
        got: list[dict] = []
        for caps in (("year", "industry"), ("industry",), ()):
            for r in order.itertuples(index=False):
                if len(got) == size:
                    break
                if r.cik in used_ciks or any(g["accession"] == r.accession for g in got):
                    continue
                if "year" in caps and sum(g["year"] == r.year for g in got) >= ycap:
                    continue
                if "industry" in caps and sum(g["sic_division"] == r.sic_division for g in got) >= icap:
                    continue
                got.append(r._asdict())
                used_ciks.add(r.cik)
            if len(got) == size:
                break
            relaxed.setdefault(name, []).append(f"dropped caps after {caps}")
        for g in got:
            g["stratum"] = name
        chosen += got
    s = pd.DataFrame(chosen)
    s.insert(0, "n", range(1, len(s) + 1))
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
        "procedure": "B-0 Amendment 6 (fixed before the draw); frame = v2 ok sections of original "
        "filings of the 150 companies, pilot accessions excluded",
        "parser": sections.VERSION,
        "seed": SEED,
        "audit_seed": AUDIT_SEED,
        "frame_sizes": {
            n: int(((f["form"] == fm) & (f["section"] == sc)).sum()) for n, fm, sc, _, _ in STRATA
        },
        "caps": {
            "per_year": {n: c for n, _, _, _, c in STRATA},
            "industry_share": INDUSTRY_CAP,
            "industry_cap_sections": {n: math.floor(INDUSTRY_CAP * z) or 1 for n, _, _, z, _ in STRATA},
            "note": "the industry cap is at least one section, so a stratum of 2 allows 1 per division",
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
    man = {}
    for ln in (STORE / "manifest.jsonl").open():
        r = json.loads(ln)
        man[r["accession"]] = r
    PACK.mkdir(parents=True, exist_ok=True)
    summary = []
    for r in s.itertuples(index=False):
        m = man[r.accession]
        raw = gzip.decompress((STORE / m["key"]).read_bytes())
        sha_ok = hashlib.sha256(raw).hexdigest() == m["sha256"]
        txt = sections.filing_text(raw)
        rep = sections.extract_section(txt, r.form, r.section)
        x = rep["text"]
        xs = txt.find(x)
        xe = xs + len(x)
        html = raw.decode("utf-8", errors="ignore")
        it = chk.independent_text(html)
        ist, ien = chk.independent_span(it, r.form, r.section)
        iw = len(it[ist:ien].split())
        xw = len(x.split())
        # boundary agreement on letters and digits: where each parse starts and ends, counted in
        # alphanumeric characters from the start of the document (markup-independent)
        a_txt, a_it = _norm_pos(txt, len(txt)), _norm_pos(it, len(it))
        rec = {
            "n": int(r.n),
            "stratum": r.stratum,
            "cik": int(r.cik),
            "accession": r.accession,
            "form": r.form,
            "section": r.section,
            "url": m["url"],
            "sha256_ok": sha_ok,
            "status": rep["status"],
            "end_rule": rep.get("end_rule"),
            "start_candidates": rep["candidates"],
            "extracted_words": xw,
            "independent_words": iw,
            "word_ratio": round(xw / iw, 3) if iw else None,
            "alnum_total_extractor": a_txt,
            "alnum_total_independent": a_it,
            "start_alnum_extractor": _norm_pos(txt, xs),
            "start_alnum_independent": _norm_pos(it, ist),
            "end_alnum_extractor": _norm_pos(txt, xe),
            "end_alnum_independent": _norm_pos(it, ien),
        }
        summary.append(rec)
        with (PACK / f"{r.n:02d}.txt").open("w") as fh:
            fh.write(json.dumps(rec) + "\n\n## independent heading inventory (position | line)\n")
            for h in chk.HEAD.finditer(it):
                fh.write(f"{h.start() / max(1, len(it)):.3f} | {h.group(0)[:110]}\n")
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
    (PACK / "summary.json").write_text(json.dumps(summary, indent=1))
    for e in summary:
        ds = e["start_alnum_extractor"] - e["start_alnum_independent"]
        de = e["end_alnum_extractor"] - e["end_alnum_independent"]
        flag = "" if e["word_ratio"] and 0.95 <= e["word_ratio"] <= 1.05 else "  <-- check"
        print(
            f"{e['n']:>2} {e['stratum']:<18} {e['extracted_words']:>6} vs {e['independent_words']:>6} "
            f"ratio {e['word_ratio']} d_start {ds:>7} d_end {de:>7} cand {e['start_candidates']} "
            f"{e['end_rule']}{flag}"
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
