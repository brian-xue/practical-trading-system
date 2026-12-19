"""B-1 full text corpus and its readiness checks (text only; no price or return is read).

Usage:  python scripts/b1_corpus.py [--limit N] [--no-fetch]

Needs SEC_USER_AGENT in .env. Lists every 10-K and 10-Q filed 2012-01-01 to 2021-12-31 by the
companies that were S&P 500 members at any time from 2010 to 2021 (the B-0 frame), fetches each
primary document once into the immutable store (data/raw/edgar_text/, shared with B-0, never
committed), parses it with the frozen parser v3 (and v2 for the sensitivity), builds the
point-in-time corpora and measures every comparable pair. 2012 onward is fetched so a 2016 prior
filing already has a full 3-year boilerplate window behind it; nothing from 2022 on is read.

Writes:
- snapshot b1_text_corpus_v1 (data/snapshots/): filings (every listed filing, with fetch and
  parse status, hashes, timestamps), section_pairs (one row per pair and section, with the reason
  when no measure exists) and filing_features (one row per original filing);
- reports/b1/corpus_readiness__<snapshot>.json and .md (aggregates only).
Parsed sections are cached under data/b1_corpus/parsed/ (local only) so a rerun parses nothing
twice. --limit N runs the first N companies only, for a quick check.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
from _env import load_env, redact
from b0_text_feasibility import eligible_ciks, report_dates

from pts.data import edgar, sic
from pts.data.checks import expected_sessions
from pts.data.sec_events import submissions_frame
from pts.data.store import load_snapshot, resolve_snapshot, write_snapshot
from pts.text import b1_corpus, filings, sections

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "edgar"
STORE = ROOT / "data" / "raw" / "edgar_text"
CACHE = ROOT / "data" / "b1_corpus" / "parsed"
OUT = ROOT / "reports" / "b1"
FETCH_START = pd.Timestamp("2012-01-01")
FETCH_END = pd.Timestamp("2021-12-31")  # nothing from the locked 2022-2026 window, not even text
PARSER_FREEZE = ROOT / "reports" / "b0" / "parser_v3_freeze.json"
BUDGET = {"stored_gb": 50.0, "hours": 12.0}


def parser_sha() -> str:
    return hashlib.sha256(Path(sections.__file__).read_bytes()).hexdigest()


def frozen_parser_sha() -> str:
    rec = json.loads(PARSER_FREEZE.read_text())
    for k in ("sha256", "sections_py_sha256", "file_sha256"):
        if k in rec:
            return rec[k]
    raise KeyError(f"no parser hash in {PARSER_FREEZE.name}")


class ParsedCache:
    def __init__(self, root: Path, sha: str):
        self.root, self.sha = root, sha

    def path(self, cik: int, acc: str) -> Path:
        return self.root / str(int(cik)) / f"{acc.replace('-', '')}.json.gz"

    def get(self, cik: int, acc: str) -> dict | None:
        p = self.path(cik, acc)
        if not p.exists():
            return None
        rec = json.loads(gzip.decompress(p.read_bytes()))
        return rec if rec.get("parser_v3_sha256") == self.sha else None

    def put(self, cik: int, acc: str, rec: dict) -> None:
        p = self.path(cik, acc)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(gzip.compress(json.dumps({**rec, "parser_v3_sha256": self.sha}).encode(), 6))


def list_filings(client, ciks: list[int], failures: list) -> pd.DataFrame:
    frames = []
    for i, cik in enumerate(ciks, 1):
        try:
            objs = client.submissions(cik)
        except Exception as exc:
            failures.append({"cik": cik, "stage": "submissions", "error": type(exc).__name__})
            continue
        rd = report_dates(objs)
        f = filings.periodic_filings(submissions_frame(objs).assign(cik=cik))
        f = f[(f["filing_date"] >= FETCH_START) & (f["filing_date"] <= FETCH_END)].copy()
        f["report_date"] = pd.to_datetime(f["accessionNumber"].map(rd), errors="coerce")
        f["prior"] = filings.prior_comparable(f).to_numpy()
        frames.append(f)
        if i % 50 == 0:
            print(f"  listed {i}/{len(ciks)} companies", flush=True)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def fetch_and_parse(
    client, store, cache: ParsedCache, f: pd.DataFrame, fetch: bool, failures: list
) -> pd.DataFrame:
    rows = []
    t0 = time.monotonic()
    for i, row in enumerate(f.itertuples(index=False), 1):
        rec = {"accession": row.accessionNumber, "fetch": "skipped_amendment" if row.is_amendment else None}
        if not row.is_amendment:
            raw = store.get(row.cik, row.accessionNumber, row.doc_ext)
            how = "cached"
            if raw is None and fetch:
                try:
                    url = filings.document_url(row.cik, row.accessionNumber, row.primaryDocument)
                    raw = client.get(url).content
                    store.put(row.cik, row.accessionNumber, row.doc_ext, raw, url)
                    how = "fetched"
                except Exception as exc:
                    failures.append(
                        {
                            "cik": int(row.cik),
                            "accession": row.accessionNumber,
                            "stage": "fetch",
                            "error": type(exc).__name__,
                            "detail": redact(str(exc))[:120],
                        }
                    )
                    raw, how = None, "failed"
            elif raw is None:
                how = "not_in_store"
            rec["fetch"] = how
            if raw is not None:
                rec["doc_sha256"] = hashlib.sha256(raw).hexdigest()
                rec["doc_bytes"] = len(raw)
                parsed = cache.get(int(row.cik), row.accessionNumber)
                if parsed is None:
                    parsed = b1_corpus.parse_record(raw, row.base_form)
                    cache.put(int(row.cik), row.accessionNumber, parsed)
                for tag in ("v3", "v2"):
                    for name, sec in parsed[tag].items():
                        rec[f"{tag}_{name}_status"] = sec["status"]
                        rec[f"{tag}_{name}_words"] = sec["words"]
                rec["full_words"] = parsed.get("full_words")
        rows.append(rec)
        if i % 1000 == 0:
            print(
                f"  fetched/parsed {i}/{len(f)} documents ({(time.monotonic() - t0) / 60:.1f} min)",
                flush=True,
            )
    # rows line up one to one with f; a merge on the accession would multiply a filing that is
    # listed under two companies (a combined filing) into four rows
    extra = pd.DataFrame(rows, index=f.index).drop(columns=["accession"], errors="ignore")
    return pd.concat([f, extra], axis=1)


def dir_bytes(p: Path) -> int:
    return sum(x.stat().st_size for x in p.rglob("*") if x.is_file()) if p.exists() else 0


def write_md(path: Path, snap: str, rep: dict) -> None:
    r = rep
    lines = [
        f"# B-1 corpus readiness, snapshot {snap}",
        "",
        "Text only: no price, return or volatility was read. Parser v3 frozen sha256 "
        f"`{r['parser']['v3_sha256']}` (matches freeze: {r['parser']['matches_freeze']}).",
        "",
        "## Scale",
        f"- companies {r['companies']}, filings listed {r['filings']['listed']}, "
        f"originals {r['filings']['originals']}",
        f"- fetch status {r['filings']['fetch_status']}",
        f"- stored GB {r['capacity']['stored_gb']} (budget {BUDGET['stored_gb']}), "
        f"hours {r['capacity']['hours']} (budget {BUDGET['hours']}); "
        f"within budget: {r['capacity']['within_budget']}",
        "",
        "## Pair outcomes (reason counts)",
    ]
    for k, v in r["pair_reasons"].items():
        lines.append(f"- {k}: {v}")
    lines += ["", "## Point in time versus retrospective boilerplate (median rank correlation by cohort)"]
    for k, v in r.get("pit_vs_retrospective", {}).items():
        lines.append(f"- {k}: {v['median_rank_corr']} (mean abs diff {v['mean_abs_diff']})")
    lines += ["", "## Distributions"]
    for k, v in r["distributions"].items():
        lines.append(f"- {k}: {v}")
    lines += ["", "Full detail in the JSON beside this file."]
    path.write_text("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--aux-snapshot", default="latest:xbrl_pit_aux_v1")
    ap.add_argument("--limit", type=int, default=None, help="first N companies only (quick check)")
    ap.add_argument("--no-fetch", action="store_true", help="use only documents already in the store")
    a = ap.parse_args(argv)
    t_start = time.monotonic()
    sha = parser_sha()
    if sha != frozen_parser_sha():
        print(
            "refused: src/pts/text/sections.py no longer matches the parser v3 freeze record", file=sys.stderr
        )
        return 2
    load_env()
    client = edgar.SecClient(os.getenv("SEC_USER_AGENT", ""), RAW, per_second=5.0)
    store = filings.TextStore(STORE)
    cache = ParsedCache(CACHE, sha)
    fman, fds = load_snapshot(resolve_snapshot(a.facts_snapshot))
    cmap = fds["xbrl_cik_map"]
    for c in ("start", "end"):
        cmap[c] = pd.to_datetime(cmap[c])
    ciks = eligible_ciks(cmap)
    if a.limit:
        ciks = ciks[: a.limit]
    print(f"{len(ciks)} companies from {fman['snapshot_id']}", flush=True)
    failures: list[dict] = []

    f = list_filings(client, ciks, failures)
    f = fetch_and_parse(client, store, cache, f, not a.no_fetch, failures)

    sessions = expected_sessions(FETCH_START, FETCH_END + pd.Timedelta(days=30))
    bdays = edgar.edgar_business_days(FETCH_START - pd.Timedelta(days=10), FETCH_END + pd.Timedelta(days=30))
    chosen, match = edgar.choose_acceptance_reading(
        f["acceptanceDateTime"].fillna(""), f["filing_date"], bdays
    )
    reading = chosen or "eastern"
    local = edgar.acceptance_local(f["acceptanceDateTime"].fillna(""), reading)
    exe = edgar.executable_session(local, sessions, 30.0)
    exe = exe.fillna(edgar.date_only_executable(f["filing_date"], sessions))
    f["accepted_local"] = local
    f["available"] = local.fillna(f["filing_date"] + pd.Timedelta(hours=17, minutes=30))
    f["executable_session"] = exe
    f["usable_session"] = edgar.shift_sessions(exe, sessions, 1)
    f["acceptance_missing"] = local.isna()

    aman, aux = load_snapshot(resolve_snapshot(a.aux_snapshot))
    hist = aux["sic_history"].assign(filed=lambda d: pd.to_datetime(d["filed"]))
    f["pit_sic"] = sic.pit_sic(hist, f[["cik"]].assign(date=f["filing_date"]))
    f["division"] = f["pit_sic"].map(lambda s: sic.division(s) if pd.notna(s) else None)

    orig = f[(~f["is_amendment"]) & f["doc_sha256"].notna()].rename(columns={"accessionNumber": "acc"})
    orig, combined = b1_corpus.one_row_per_filing(orig, cmap)
    if len(combined):
        print(
            f"  {len(combined)} filing rows listed under a second company dropped (combined filings)",
            flush=True,
        )
    meta = orig.assign(accession=orig["acc"])[["cik", "accession", "base_form", "available", "prior"]]
    print(f"building point-in-time corpora over {len(meta)} parsed originals", flush=True)
    corpora = b1_corpus.build_corpora(meta.sort_values("available"), cache.get)
    print("measuring comparable pairs", flush=True)
    pairs = b1_corpus.pair_rows(meta, cache.get, corpora)
    full = b1_corpus.full_document_cosine(meta, cache.get)
    fmeta = orig.assign(accession=orig["acc"])[
        [
            "cik",
            "accession",
            "form",
            "base_form",
            "filing_date",
            "report_date",
            "acceptanceDateTime",
            "accepted_local",
            "available",
            "executable_session",
            "usable_session",
            "prior",
            "pit_sic",
            "division",
            "doc_sha256",
        ]
    ]
    feats = b1_corpus.filing_table(fmeta, pairs, full)
    fc = fmeta.set_index("accession")[["report_date"]]
    prior_rd = feats["prior"].map(fc["report_date"])
    feats["fiscal_change"] = (
        (pd.to_datetime(feats["report_date"]) - pd.to_datetime(prior_rd)).dt.days - 365
    ).abs() > 45

    filings_tbl = f.drop(columns=["accession"], errors="ignore").rename(
        columns={"accessionNumber": "accession"}
    )
    filings_tbl = filings_tbl.astype(
        {c: "string" for c in filings_tbl.columns if filings_tbl[c].dtype == object}
    )
    snap_path = write_snapshot(
        {"filings": filings_tbl, "section_pairs": pairs, "filing_features": feats},
        {
            "name": "b1_text_corpus_v1",
            "facts_snapshot": fman["snapshot_id"],
            "aux_snapshot": aman["snapshot_id"],
            "parser_v3_sha256": sha,
            "acceptance_reading": reading,
            "fetch_window": [str(FETCH_START.date()), str(FETCH_END.date())],
            "companies": len(ciks),
            "limit": a.limit,
            "config": {
                "boilerplate": "rolling 3y, >=5 companies, per (form, section), per parser",
                "tfidf": "quarterly document frequency, quarters q-12..q-1",
                "sentence_min_words": 6,
                "processing_minutes": 30,
                "usable_delay_sessions": 1,
            },
        },
    )
    snap = snap_path.name
    rep = b1_corpus.readiness(filings_tbl.assign(is_amendment=f["is_amendment"].to_numpy()), pairs, feats)
    hours = (time.monotonic() - t_start) / 3600
    stored = (dir_bytes(STORE) + dir_bytes(CACHE) + dir_bytes(snap_path)) / 1e9
    rep.update(
        purpose="B-1 full-corpus readiness (text only)",
        snapshot=snap,
        companies=len(ciks),
        limit=a.limit,
        parser={"v3_sha256": sha, "matches_freeze": True},
        acceptance_reading={"used": reading, "filing_date_match": match},
        corpus={"boilerplate_candidates": {k: v.candidate_sentences for k, v in corpora["bp"].items()}},
        capacity={
            "stored_gb": round(stored, 2),
            "hours": round(hours, 2),
            "within_budget": stored <= BUDGET["stored_gb"] and hours <= BUDGET["hours"],
            "note": "hours include fetching; a rerun with a full store measures processing alone",
        },
        combined_filings={
            "rows_dropped": len(combined),
            "note": "one document listed under two companies is kept once: S&P member at filing, "
            "then more original filings before that date, then lower CIK (point in time only)",
            "decided_by": combined["decided_by"].value_counts().to_dict() if len(combined) else {},
            "examples": combined.head(20).to_dict("records"),
        },
        failures={
            "count": len(failures),
            "by_stage": pd.Series([x["stage"] for x in failures]).value_counts().to_dict(),
        },
    )
    OUT.mkdir(parents=True, exist_ok=True)
    jp = OUT / f"corpus_readiness__{snap}.json"
    jp.write_text(json.dumps(rep, indent=1, default=str))
    write_md(OUT / f"corpus_readiness__{snap}.md", snap, rep)
    print(f"snapshot {snap}; wrote {jp.relative_to(ROOT)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
