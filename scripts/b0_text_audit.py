"""B-0 audit (Brian's brief of 2026-12-17 07:32Z, items 2 and 4). Text and timestamps only: no
price or return is read, so nothing here is a trial. Fixed in docs/prereg/B0_TEXT_FEASIBILITY.md,
Amendment 3, before the first run.

Usage:  python scripts/b0_text_audit.py [--companies 60]

Uses the same 60 companies (same seed) and the documents already cached by
scripts/b0_text_feasibility.py, and writes reports/b0/text_audit__<snapshot>.json with:
- storage on disk: gzip bytes of each stored document beside its raw size, extracted sections and
  a feature table, and the projection to the full S&P 500 against the 50 GB gate;
- time: parse and point-in-time boilerplate time measured at 15, 30, 45 and 60 companies, with the
  growth rate, and the projection to the full S&P 500 against the 12-hour gate;
- timestamps: which reading of the acceptance time matches EDGAR's filing dates, and the first
  tradable and first executable sessions with early closes;
- why the median year-over-year cosine is about 0.99: the same pairs measured several ways
  (stopwords removed, point-in-time TF-IDF, identical and number-only-changed sentences, the
  changed text only) beside unrelated-company and same-company-other-year baselines;
- whether 60 companies show full-scale boilerplate: the boilerplate share at 15-60 companies;
- the hand-read label file for the 30-section spot check (written once, never overwritten).
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b0_text_feasibility as b0
import numpy as np
import pandas as pd
from _env import load_env

from pts.data import edgar
from pts.data.checks import expected_sessions
from pts.data.store import load_snapshot, resolve_snapshot
from pts.text import filings, measures, pit, sections

ROOT = b0.ROOT
OUT = b0.OUT
SIZES = (15, 30, 45, 60)
FULL_FIRMS = 650  # S&P 500 companies with any membership 2009-2021 (projection only)
GATE_GB = 50.0
GATE_HOURS = 12.0
FETCH_SECONDS = 0.2  # 5 requests a second, the SEC's fair-access limit (one request per document)
# A fixed list of English function words. Not fitted to anything; used only to show how much of
# the raw cosine comes from words that carry no disclosure content.
STOPWORDS = frozenset(
    "the of and to in a or for by on is be as are with that this its our we any at from an which "
    "such not other have has may will been these their it these also if than into all were was "
    "could would should can under each more no those there they them but upon only including".split()
)


def cos(a: Counter, b: Counter) -> float:
    return measures.cosine(a, b)


def pair_diagnostics(cur: str, old: str, df_index, group, asof) -> dict:
    wc, wp = sections.words(cur), sections.words(old)
    sc, sp = measures.sentences(cur), measures.sentences(old)
    raw_c, raw_p = set(sc), set(sp)
    key_c = {measures.sentence_key(s): s for s in sc}
    key_p = {measures.sentence_key(s): s for s in sp}
    same_key = set(key_c) & set(key_p)
    number_only = sum(1 for k in same_key if key_c[k] not in raw_p)
    changed_c = [s for k, s in key_c.items() if k not in key_p]
    changed_p = [s for k, s in key_p.items() if k not in key_c]
    digits = sum(1 for t in cur.split() if any(ch.isdigit() for ch in t))
    return {
        "cosine_raw_tf": cos(Counter(wc), Counter(wp)),
        "cosine_no_stopwords": cos(
            Counter(w for w in wc if w not in STOPWORDS), Counter(w for w in wp if w not in STOPWORDS)
        ),
        "cosine_pit_tfidf": cos(df_index.tfidf(group, cur, asof), df_index.tfidf(group, old, asof)),
        "identical_sentence_share_exact": len(raw_c & raw_p) / max(1, len(raw_c)),
        "identical_sentence_share_numbers_masked": len(same_key) / max(1, len(key_c)),
        "number_only_change_share": number_only / max(1, len(key_c)),
        "cosine_changed_text_only": cos(
            Counter(sections.words(" ".join(changed_c))), Counter(sections.words(" ".join(changed_p)))
        ),
        "numeric_token_share": digits / max(1, len(cur.split())),
        "length_ratio": len(wc) / max(1, len(wp)),
    }


def summarise(frame: pd.DataFrame, cols) -> dict:
    return {c: measures.summary(frame[c]) for c in cols if c in frame}


def gz_size(text: str) -> int:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as fh:
        fh.write(text.encode())
    return buf.tell()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--companies", type=int, default=60)
    ap.add_argument("--seed", type=int, default=b0.SEED)
    ap.add_argument("--store", default=str(b0.STORE))
    ap.add_argument("--report-dir", default=str(OUT))
    ap.add_argument("--sizes", default=",".join(map(str, SIZES)), help="company counts for the scale curve")
    a = ap.parse_args(argv)
    sizes = tuple(int(x) for x in a.sizes.split(","))
    load_env()
    client = edgar.SecClient(os.getenv("SEC_USER_AGENT", ""), b0.RAW, per_second=5.0)
    store = filings.TextStore(Path(a.store))
    fman, fds = load_snapshot(resolve_snapshot(a.facts_snapshot))
    snap = fman["snapshot_id"]
    cmap = fds["xbrl_cik_map"]
    for c in ("start", "end"):
        cmap[c] = pd.to_datetime(cmap[c])
    ciks = b0.sample_ciks(cmap, a.companies, a.seed)
    sessions = expected_sessions(b0.FETCH_START, b0.FETCH_END + pd.Timedelta(days=15))
    print(f"{len(ciks)} companies (seed {a.seed}) from {snap}", flush=True)
    t0 = time.monotonic()
    rows, texts, failures = b0.collect(client, store, ciks)
    df = pd.DataFrame(rows)
    df = df[df["fetch"] != "failed"].copy()
    df["year"] = df["filing_date"].dt.year
    report = {
        "purpose": "B-0 audit (no prices or returns read; not a trial)",
        "prereg": "docs/prereg/B0_TEXT_FEASIBILITY.md (Amendment 3)",
        "facts_snapshot": snap,
        "companies": len(ciks),
        "documents": len(df),
        "fetch_failures": len(failures),
    }

    # ---- parse time on cached documents
    parse_s = []
    for r in df.sample(min(200, len(df)), random_state=a.seed).itertuples(index=False):
        raw = store.get(r.cik, r.accession, r.ext)
        t1 = time.monotonic()
        sections.extract_sections(sections.filing_text(raw), r.base_form)
        parse_s.append(time.monotonic() - t1)

    # ---- storage on disk
    gz, rawb = [], []
    for r in df.itertuples(index=False):
        p = store.path(r.cik, r.accession, r.ext)
        if p.exists():
            gz.append(p.stat().st_size)
            rawb.append(r.bytes if pd.notna(r.bytes) else np.nan)
    gz, rawb = np.array(gz, float), np.array(rawb, float)
    sec_raw = sum(len(t.encode()) for t in texts.values())
    sec_gz = sum(gz_size(t) for t in texts.values())
    subs_dir = b0.RAW / "submissions"
    subs_bytes = (
        sum(f.stat().st_size for c in ciks for f in subs_dir.glob(f"*{int(c):010d}*") if f.is_file())
        if subs_dir.exists()
        else 0
    )

    # ---- timestamps
    bdays = edgar.edgar_business_days(
        b0.FETCH_START - pd.Timedelta(days=10), b0.FETCH_END + pd.Timedelta(days=30)
    )
    chosen, match = edgar.choose_acceptance_reading(df["acceptance_raw"].fillna(""), df["filing_date"], bdays)
    used = chosen or "eastern"
    local = edgar.acceptance_local(df["acceptance_raw"].fillna(""), used)
    closes = edgar.session_close_hours(sessions)
    first = edgar.first_tradable_session(local, sessions, close_hours=closes)
    first_east = edgar.first_tradable_session(
        edgar.acceptance_local(df["acceptance_raw"].fillna(""), "eastern"), sessions
    )
    exe = edgar.executable_session(local, sessions, 30)
    h = local.dt.hour + local.dt.minute / 60
    sess = pd.DatetimeIndex(sessions).normalize()
    gap = pd.Series(sess.searchsorted(exe.dropna()), index=exe.dropna().index) - pd.Series(
        sess.searchsorted(first.loc[exe.dropna().index]), index=exe.dropna().index
    )
    report["timestamps"] = {
        "acceptance_time_reading": {"used": used, "filing_date_match": match, "min_match": 0.95},
        "first_run_reading": "eastern (times 4-5 hours late; conservative, no look-ahead)",
        "hour_profile_new_york": {
            "pre_open_before_0930": round(float((h < 9.5).mean()), 4),
            "regular_0930_1600": round(float(((h >= 9.5) & (h < 16)).mean()), 4),
            "after_close_1600_1730": round(float(((h >= 16) & (h < 17.5)).mean()), 4),
            "late_after_1730": round(float((h >= 17.5).mean()), 4),
            "median_hour": round(float(h.median()), 2),
        },
        "after_close_share_corrected": round(float((first.dt.normalize() > local.dt.normalize()).mean()), 4),
        "first_session_earlier_under_corrected_reading_share": round(float((first < first_east).mean()), 4),
        "first_session_later_under_corrected_reading_share": round(float((first > first_east).mean()), 4),
        "executable_minus_first_tradable_sessions": {
            str(k): round(float(v), 4) for k, v in gap.value_counts(normalize=True).sort_index().items()
        },
        "amendments": {
            "share": round(float(df["is_amendment"].mean()), 4),
            "rule": "10-K/A and 10-Q/A never replace the original's text or date; they are counted only",
        },
    }

    # ---- why the cosine is about 0.99, and the boilerplate curve at 15-60 companies
    df["available"] = local.fillna(df["filing_date"] + pd.Timedelta(hours=17, minutes=30))
    meta = df.set_index("accession")
    rng = np.random.default_rng(a.seed)
    order = list(rng.permutation(ciks))
    curve = {}
    for k in sizes:
        if k > len(ciks):
            continue
        keep = set(order[:k])
        sub = {key: t for key, t in texts.items() if key[0] in keep}
        t1 = time.monotonic()
        tab = b0.change_table(sub, meta, b0.PRIMARY_WINDOW, None)
        curve[k] = {
            "sections": len(sub),
            "seconds": round(time.monotonic() - t1, 2),
            "boilerplate_share_median": round(float(tab["boilerplate_share"].median()), 4)
            if len(tab)
            else None,
            "boilerplate_share_p90": round(float(tab["boilerplate_share"].quantile(0.9)), 4)
            if len(tab)
            else None,
            "boilerplate_share_mean": round(float(tab["boilerplate_share"].mean()), 4) if len(tab) else None,
        }
    ks = [k for k in curve if curve[k]["seconds"] > 0]
    slope = (
        float(
            np.polyfit(
                np.log([curve[k]["sections"] for k in ks]), np.log([curve[k]["seconds"] for k in ks]), 1
            )[0]
        )
        if len(ks) >= 2
        else 1.0
    )
    report["boilerplate_scale"] = {
        "by_companies": curve,
        "time_growth_exponent_in_sections": round(slope, 3),
        "note": "the boilerplate share grows with the number of companies (a 5-company threshold is"
        " easier to reach in a larger corpus); the 60-company figure is a lower bound for the full"
        " S&P 500",
    }

    bp = pit.BoilerplateIndex(b0.MIN_FIRMS_BOILERPLATE, b0.PRIMARY_WINDOW, b0.LOOKBACK_DAYS)
    dfi = pit.DocFreqIndex("expanding")
    for (cik, acc, name), t in texts.items():
        bp.add((meta.loc[acc, "base_form"], name), cik, meta.loc[acc, "available"], t)
        dfi.add((meta.loc[acc, "base_form"], name), cik, meta.loc[acc, "available"], t)
    by_firm_sec = {}
    for (cik, acc, name), t in texts.items():
        by_firm_sec.setdefault((meta.loc[acc, "base_form"], name, int(meta.loc[acc, "year"])), []).append(
            (cik, acc, t)
        )
    pairs = []
    for (cik, acc, name), t in texts.items():
        r = meta.loc[acc]
        prior = r["prior"]
        if not prior or (cik, prior, name) not in texts:
            continue
        group, asof = (r["base_form"], name), r["available"]
        cur, _ = bp.strip(group, t, asof)
        old, _ = bp.strip(group, texts[(cik, prior, name)], asof)
        if not cur or not old:
            continue
        rec = {"cik": cik, "accession": acc, "form": r["base_form"], "section": name}
        rec.update(pair_diagnostics(cur, old, dfi, group, asof))
        # unrelated company, same form, section and year (seeded), stripped the same way
        others = [x for x in by_firm_sec.get((r["base_form"], name, int(r["year"])), []) if x[0] != cik]
        if others:
            o = others[int(rng.integers(len(others)))]
            ot, _ = bp.strip(group, o[2], asof)
            rec["cosine_raw_tf_other_company"] = cos(
                Counter(sections.words(cur)), Counter(sections.words(ot))
            )
            rec["cosine_no_stopwords_other_company"] = cos(
                Counter(w for w in sections.words(cur) if w not in STOPWORDS),
                Counter(w for w in sections.words(ot) if w not in STOPWORDS),
            )
        pairs.append(rec)
    pr = pd.DataFrame(pairs)
    cols = [c for c in pr.columns if c not in ("cik", "accession", "form", "section")]
    report["cosine_decomposition"] = {
        "pairs": len(pr),
        "all": summarise(pr, cols),
        "by_section": {f"{f}:{s}": summarise(g, cols) for (f, s), g in pr.groupby(["form", "section"])}
        if len(pr)
        else {},
        "exactly_identical_share": round(float((pr["identical_sentence_share_exact"] >= 0.999).mean()), 4)
        if len(pr)
        else None,
        "spearman_raw_vs_no_stopwords": round(
            float(pr["cosine_raw_tf"].corr(pr["cosine_no_stopwords"], method="spearman")), 4
        )
        if len(pr) > 2
        else None,
        "spearman_raw_vs_pit_tfidf": round(
            float(pr["cosine_raw_tf"].corr(pr["cosine_pit_tfidf"], method="spearman")), 4
        )
        if len(pr) > 2
        else None,
    }

    # ---- capacity projection
    docs_full = int(len(df) / max(1, len(ciks)) * FULL_FIRMS * 13 / 14)
    per_doc_gz = float(np.nanmean(gz)) if len(gz) else np.nan
    feature_bytes = 0
    if len(pr):
        buf = io.BytesIO()
        pr.to_parquet(buf)
        feature_bytes = buf.tell()
    per_doc_sections = sec_gz / max(1, len(df))
    per_doc_features = feature_bytes / max(1, len(df))
    projected_gb = docs_full * (per_doc_gz + per_doc_sections + per_doc_features) / 1e9
    projected_gb += subs_bytes / max(1, len(ciks)) * FULL_FIRMS / 1e9
    full_sections = len(texts) / max(1, len(df)) * docs_full
    bp_hours = (
        curve[max(curve)]["seconds"]
        * (full_sections / max(1, curve[max(curve)]["sections"])) ** max(1.0, slope)
        / 3600
        if curve
        else None
    )
    parse_hours = docs_full * float(np.median(parse_s) if parse_s else 0) / 3600
    fetch_hours = docs_full * FETCH_SECONDS / 3600
    total_hours = fetch_hours + parse_hours + (bp_hours or 0)
    report["capacity"] = {
        "measured_60_companies": {
            "documents_on_disk": len(gz),
            "raw_bytes": int(np.nansum(rawb)),
            "gzip_bytes_on_disk": int(gz.sum()),
            "compression_ratio": round(float(np.nansum(rawb) / gz.sum()), 2) if gz.sum() else None,
            "median_gzip_bytes": float(np.median(gz)) if len(gz) else None,
            "sections_raw_bytes": sec_raw,
            "sections_gzip_bytes": sec_gz,
            "feature_table_parquet_bytes": feature_bytes,
            "submissions_json_bytes": subs_bytes,
            "parse_seconds_per_document_median": round(float(np.median(parse_s)), 3) if parse_s else None,
            "first_run_bytes_field": "len(raw) (uncompressed), not disk",
        },
        "projection_full_sp500_2009_2021": {
            "documents": docs_full,
            "stored_gb": round(projected_gb, 2),
            "gate_gb": GATE_GB,
            "passes_storage": bool(projected_gb < GATE_GB),
            "fetch_hours_at_5_per_second": round(fetch_hours, 2),
            "parse_hours": round(parse_hours, 2),
            "boilerplate_hours_extrapolated": round(bp_hours, 2) if bp_hours is not None else None,
            "total_hours": round(total_hours, 2),
            "gate_hours": GATE_HOURS,
            "passes_time": bool(total_hours < GATE_HOURS),
            "note": "boilerplate time extrapolated with the measured growth exponent (at least linear);"
            " parse time from 200 cached documents on this machine",
        },
    }
    report["industry_classification"] = {
        "b0_uses": "none (B-0 measures no industry-relative quantity)",
        "b1_rule": "industry-relative text measures must use pts.data.sic.pit_sic, the SIC code as"
        " filed at or before each filing; the current SIC from the submissions JSON is never used",
    }

    # ---- spot-check label file (30 sections, same seed and order as b0_text_feasibility.py)
    rng2 = np.random.default_rng(a.seed)
    picks = rng2.choice(len(texts), size=min(30, len(texts)), replace=False) if texts else []
    items = list(texts.items())
    out = Path(a.report_dir)
    out.mkdir(parents=True, exist_ok=True)
    lab = out / f"spot_check_labels__{snap}.csv"
    if not lab.exists():
        lines = ["n,cik,accession,section,start_ok,end_ok,notes"]
        for n, k in enumerate(sorted(int(p) for p in picks), 1):
            (cik, acc, name), _t = items[k]
            lines.append(f"{n},{cik},{acc},{name},,,")
        lab.write_text("\n".join(lines) + "\n")
    report["spot_check"] = {
        "sheet": f"spot_check__{snap}.md (written by b0_text_feasibility.py)",
        "labels": lab.name,
        "gate": "at least 27 of 30 sections start at their own heading and end before the next item",
    }
    report["seconds"] = round(time.monotonic() - t0, 1)
    path = out / f"text_audit__{snap}.json"
    path.write_text(json.dumps(report, indent=1, default=str))
    show = {k: report[k] for k in ("timestamps", "boilerplate_scale", "capacity")}
    show["cosine_medians"] = {c: v.get("median") for c, v in report["cosine_decomposition"]["all"].items()}
    print(json.dumps(show, indent=1, default=str))
    print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
