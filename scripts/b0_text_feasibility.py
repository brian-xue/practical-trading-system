"""Track B feasibility (B-0): can we fetch, date and parse 10-K and 10-Q text reliably?

Pipeline measurements only. No price or return is read, so nothing here is a trial. Fixed in
docs/prereg/B0_TEXT_FEASIBILITY.md before the first run.

Usage:  python scripts/b0_text_feasibility.py [--companies 60]
Needs SEC_USER_AGENT in .env. Samples S&P 500 member companies (fixed seed) from the XBRL CIK
map, lists their 10-K and 10-Q filings filed 2008-01-01 to 2021-12-31 (nothing from the locked
2022-2026 window), fetches each primary document once into data/raw/edgar_text/ (immutable,
SHA-256 manifest; never committed), extracts the sections, removes boilerplate point in time
(src/pts/text/pit.py), computes the year-over-year change measures, and writes counts and distributions to
reports/b0/text_feasibility__<snapshot>.json. A spot-check sample of section openings and
endings goes to data/b0_audit/ (local only).
At 5 requests a second about 3,000 documents take roughly 15-30 minutes the first time.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
from _env import load_env, redact

from pts.data import edgar
from pts.data.checks import expected_sessions
from pts.data.sec_events import submissions_frame
from pts.data.store import load_snapshot, resolve_snapshot
from pts.text import filings, measures, pit, sections

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "edgar"
STORE = ROOT / "data" / "raw" / "edgar_text"
AUDIT = ROOT / "data" / "b0_audit"
OUT = ROOT / "reports" / "b0"
FETCH_START = pd.Timestamp("2008-01-01")
FETCH_END = pd.Timestamp("2021-12-31")  # the locked window is never read, not even as text
SEED = 20261217
MIN_FIRMS_BOILERPLATE = 5
PIT_WINDOWS = ("rolling", "expanding", "prior_year")
PRIMARY_WINDOW = "rolling"  # 3-year rolling corpus, fixed in amendment 1 before any run
LOOKBACK_DAYS = 3 * 365


def eligible_ciks(cmap: pd.DataFrame) -> list[int]:
    """S&P 500 companies with membership overlapping 2010-2021 (the B-0 sampling frame)."""
    m = cmap[(cmap["universe"] == "sp500") & cmap["cik"].notna()].copy()
    m = m[(m["end"].isna() | (m["end"] >= "2010-01-01")) & (m["start"] <= "2021-12-31")]
    return sorted(set(int(c) for c in m["cik"]))


def sample_ciks(cmap: pd.DataFrame, n: int, seed: int) -> list[int]:
    ciks = np.array(eligible_ciks(cmap))
    rng = np.random.default_rng(seed)
    return sorted(int(c) for c in rng.choice(ciks, size=min(n, len(ciks)), replace=False))


def stratified_extension(strata: dict[int, str], pilot: list[int], target: int, seed: int) -> list[int]:
    """Companies to add to the pilot so the sample reaches ``target`` (B-0 Amendment 4).

    The pilot is kept as drawn. The added companies are allocated across strata in proportion
    to each stratum's share of the companies not already in the pilot (largest remainder, ties
    broken by stratum name), then drawn at random within each stratum with a fixed seed.
    ``strata`` maps every eligible company to its stratum (the SIC division); it is used for
    sampling only and never as a feature."""
    rest = sorted(c for c in strata if c not in set(pilot))
    need = max(0, min(target - len(pilot), len(rest)))
    if need == 0:
        return []
    groups: dict[str, list[int]] = defaultdict(list)
    for c in rest:
        groups[strata[c]].append(c)
    names = sorted(groups)
    quota = {g: need * len(groups[g]) / len(rest) for g in names}
    alloc = {g: int(np.floor(quota[g])) for g in names}
    left = need - sum(alloc.values())
    for g in sorted(names, key=lambda g: (-(quota[g] - alloc[g]), g))[:left]:
        alloc[g] += 1
    rng = np.random.default_rng(seed + 1)
    out: list[int] = []
    for g in names:
        if alloc[g]:
            out += [int(c) for c in rng.choice(groups[g], size=alloc[g], replace=False)]
    return sorted(out)


def report_dates(objs: list[dict]) -> dict[str, str]:
    out = {}
    for obj in objs:
        cols = obj["filings"]["recent"] if "filings" in obj else obj
        for acc, rd in zip(cols.get("accessionNumber", []), cols.get("reportDate", []), strict=False):
            out[acc] = rd
    return out


def fetch(client, store, row) -> tuple[bytes | None, float, str]:
    t0 = time.monotonic()
    raw = store.get(row.cik, row.accessionNumber, row.doc_ext)
    if raw is not None:
        return raw, 0.0, "cached"
    url = filings.document_url(row.cik, row.accessionNumber, row.primaryDocument)
    raw = client.get(url).content
    store.put(row.cik, row.accessionNumber, row.doc_ext, raw, url)
    return raw, time.monotonic() - t0, "fetched"


def rate(frame: pd.DataFrame, col: str) -> dict:
    c = frame[col].value_counts(normalize=True)
    return {k: round(float(v), 4) for k, v in c.items()}


def change_table(texts: dict, meta: pd.DataFrame, mode: str, lm) -> pd.DataFrame:
    """Boilerplate share, tone and year-over-year change for every extracted section."""
    if mode == "calendar_year_lookahead":
        by_group = defaultdict(list)
        for (cik, acc, name), t in texts.items():
            r = meta.loc[acc]
            by_group[(int(r["year"]), r["base_form"], name)].append((cik, t))
        keys = {g: measures.boilerplate_keys(d, MIN_FIRMS_BOILERPLATE) for g, d in by_group.items()}

        def strip(acc, name, t, asof_acc):
            r = meta.loc[asof_acc]
            return measures.strip_boilerplate(t, keys[(int(r["year"]), r["base_form"], name)])

    else:
        bp = pit.BoilerplateIndex(MIN_FIRMS_BOILERPLATE, mode, LOOKBACK_DAYS)
        for (cik, acc, name), t in texts.items():
            bp.add((meta.loc[acc, "base_form"], name), cik, meta.loc[acc, "available"], t)

        def strip(acc, name, t, asof_acc):
            r = meta.loc[asof_acc]
            return bp.strip((r["base_form"], name), t, r["available"])

    rows = []
    for (cik, acc, name), t in texts.items():
        r = meta.loc[acc]
        cur, bshare = strip(acc, name, t, acc)
        rec = {
            "cik": cik,
            "accession": acc,
            "year": int(r["year"]),
            "form": r["base_form"],
            "section": name,
            "boilerplate_share": bshare,
        }
        rec.update(measures.tone_measures(cur, lm))
        prior = r["prior"]
        if prior and (cik, prior, name) in texts:
            # the prior filing is transformed with the corpus as of the current filing
            old, _ = strip(prior, name, texts[(cik, prior, name)], acc)
            rec.update(measures.change_measures(cur, old))
        rows.append(rec)
    return pd.DataFrame(rows)


def compare_modes(tables: dict[str, pd.DataFrame], seconds: dict[str, float]) -> dict:
    """How much the corpus window, and the old look-ahead grouping, change the measures."""
    out = {"seconds": seconds, "by_mode": {}, "cosine_spearman_vs_primary": {}}
    base = tables[PRIMARY_WINDOW].set_index(["accession", "section"])
    for mode, t in tables.items():
        if t.empty:
            continue
        out["by_mode"][mode] = {
            "boilerplate_share_median": round(float(t["boilerplate_share"].median()), 4),
            "boilerplate_share_p90": round(float(t["boilerplate_share"].quantile(0.9)), 4),
            "change_coverage_share": round(float(t["cosine"].notna().mean()), 4) if "cosine" in t else 0.0,
            "median_cosine": round(float(t["cosine"].median()), 4) if "cosine" in t else None,
        }
        if "cosine" in t and "cosine" in base:
            j = (
                base[["cosine"]]
                .join(
                    t.set_index(["accession", "section"])[["cosine"]].rename(columns={"cosine": "cosine_m"})
                )
                .dropna()
            )
            if len(j) > 2:
                out["cosine_spearman_vs_primary"][mode] = round(
                    float(j["cosine"].corr(j["cosine_m"], method="spearman")), 4
                )
                out.setdefault("abs_cosine_diff_p90_vs_primary", {})[mode] = round(
                    float((j["cosine"] - j["cosine_m"]).abs().quantile(0.9)), 4
                )
    return out


def collect(client, store, ciks: list[int]) -> tuple[list[dict], dict, list[dict]]:
    """List each sampled company's 10-K and 10-Q filings (2008-2021), fetch each document once
    (cached in the immutable store) and extract its sections. Returns per-filing rows, the
    extracted original-filing section texts keyed by (cik, accession, section), and failures."""
    rows, texts, failures = [], {}, []
    for i, cik in enumerate(ciks, 1):
        try:
            objs = client.submissions(cik)
        except Exception as exc:
            failures.append({"cik": cik, "stage": "submissions", "error": type(exc).__name__})
            continue
        rd = report_dates(objs)
        f = filings.periodic_filings(submissions_frame(objs).assign(cik=cik))
        f = f[(f["filing_date"] >= FETCH_START) & (f["filing_date"] <= FETCH_END)]
        f["prior"] = filings.prior_comparable(f).to_numpy()
        for row in f.itertuples(index=False):
            rec = {
                "cik": cik,
                "accession": row.accessionNumber,
                "form": row.form,
                "base_form": row.base_form,
                "is_amendment": bool(row.is_amendment),
                "ext": row.doc_ext,
                "filing_date": row.filing_date,
                "report_date": pd.to_datetime(rd.get(row.accessionNumber) or None, errors="coerce"),
                "acceptance_raw": row.acceptanceDateTime,
                "prior": row.prior if isinstance(row.prior, str) else None,
            }
            try:
                raw, secs, how = fetch(client, store, row)
            except Exception as exc:
                failures.append(
                    {
                        "cik": cik,
                        "accession": row.accessionNumber,
                        "stage": "fetch",
                        "error": type(exc).__name__,
                        "detail": redact(str(exc))[:120],
                    }
                )
                rec["fetch"] = "failed"
                rows.append(rec)
                continue
            text = sections.filing_text(raw)
            rec.update(
                fetch=how,
                seconds=secs,
                bytes=len(raw),
                text_chars=len(text),
                inline_xbrl=b"ix:header" in raw[:400000],
            )
            for name, sec in sections.extract_sections(text, row.base_form).items():
                rec[f"{name}_status"] = sec["status"]
                rec[f"{name}_words"] = sec["words"]
                rec[f"{name}_candidates"] = sec["candidates"]
                if sec["status"] == "ok" and not row.is_amendment:
                    texts[(cik, row.accessionNumber, name)] = sec["text"]
            rows.append(rec)
        print(f"  {i}/{len(ciks)} cik {cik}: {len(f)} filings", flush=True)

    return rows, texts, failures


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--companies", type=int, default=60)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--lm", default=None, help="optional Loughran-McDonald CSV you supply (not committed)")
    ap.add_argument("--store", default=str(STORE))
    ap.add_argument("--report-dir", default=str(OUT))
    ap.add_argument("--audit-dir", default=str(AUDIT))
    a = ap.parse_args(argv)
    load_env()
    client = edgar.SecClient(os.getenv("SEC_USER_AGENT", ""), RAW, per_second=5.0)
    store = filings.TextStore(Path(a.store))
    fman, fds = load_snapshot(resolve_snapshot(a.facts_snapshot))
    cmap = fds["xbrl_cik_map"]
    for c in ("start", "end"):
        cmap[c] = pd.to_datetime(cmap[c])
    ciks = sample_ciks(cmap, a.companies, a.seed)
    lm = measures.load_lm_dictionary(Path(a.lm)) if a.lm else None
    sessions = expected_sessions(FETCH_START, FETCH_END + pd.Timedelta(days=15))
    print(f"{len(ciks)} companies sampled (seed {a.seed}) from {fman['snapshot_id']}", flush=True)

    rows, texts, failures = collect(client, store, ciks)

    df = pd.DataFrame(rows)
    df["year"] = df["filing_date"].dt.year
    # Amendment 3: read the acceptance time the way that matches EDGAR's filing dates (the first
    # run read it as Eastern, which made times 4-5 hours late) and use each session's own close.
    bdays = edgar.edgar_business_days(FETCH_START - pd.Timedelta(days=10), FETCH_END + pd.Timedelta(days=30))
    chosen, match = edgar.choose_acceptance_reading(df["acceptance_raw"].fillna(""), df["filing_date"], bdays)
    reading = {"used": chosen or "eastern", "filing_date_match": match, "min_match": 0.95}
    local = edgar.acceptance_local(df["acceptance_raw"].fillna(""), reading["used"])
    first = edgar.first_tradable_session(local, sessions, close_hours=edgar.session_close_hours(sessions))
    df["accepted_hour"] = local.dt.hour + local.dt.minute / 60
    df["after_close"] = first.dt.normalize() > local.dt.normalize()
    df["acceptance_missing"] = local.isna()
    df["acceptance_after_filing_date"] = local.dt.normalize() > df["filing_date"]
    df["lag_days"] = (df["filing_date"] - df["report_date"]).dt.days

    # Boilerplate and change measures, point in time (docs/prereg/B0_TEXT_FEASIBILITY.md,
    # amendment 1). Each filing is transformed with the corpus visible at its own acceptance time;
    # its prior comparable filing is transformed with the same corpus state. The calendar-year
    # grouping of the first version is kept only as a labelled comparison of how much it leaked.
    df["available"] = local.fillna(df["filing_date"] + pd.Timedelta(hours=17, minutes=30))
    meta = df.set_index("accession")
    tables, mode_seconds = {}, {}
    for mode in (*PIT_WINDOWS, "calendar_year_lookahead"):
        t0 = time.monotonic()
        tables[mode] = change_table(texts, meta, mode, lm)
        mode_seconds[mode] = round(time.monotonic() - t0, 2)
    ch = tables[PRIMARY_WINDOW]
    mode_comparison = compare_modes(tables, mode_seconds)

    # spot-check sample: 30 sections as the pre-registration says (revision 1 wrote 24). Public
    # SEC text, so the sheet is written beside the report for the hand read.
    audit_dir = Path(a.audit_dir)
    audit_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    picks = rng.choice(len(texts), size=min(30, len(texts)), replace=False) if texts else []
    items = list(texts.items())
    with (audit_dir / "spot_check.md").open("w") as fh:
        for k in sorted(int(p) for p in picks):
            (cik, acc, name), t = items[k]
            fh.write(
                f"## cik {cik} {acc} {name} ({len(t.split())} words)\n\n"
                f"START: {t[:500]}\n\nEND: {t[-400:]}\n\n"
            )

    orig = df[(~df["is_amendment"]) & (df["fetch"] != "failed")]
    extraction = {}
    for form, secs in sections.SECTIONS.items():
        g = orig[orig["base_form"] == form]
        for name in secs:
            col = f"{name}_status"
            if col not in g:
                continue
            extraction[f"{form}:{name}"] = {
                "all_years": rate(g, col),
                "by_year_ok": {
                    int(y): round(float((gy[col] == "ok").mean()), 3) for y, gy in g.groupby("year")
                },
                "median_words_ok": float(g.loc[g[col] == "ok", f"{name}_words"].median())
                if (g[col] == "ok").any()
                else None,
            }
    fetched = df[df["fetch"] == "fetched"]
    per_doc = float(fetched["seconds"].median()) if len(fetched) else None
    docs_per_firm_year = len(orig) / max(1, len(ciks)) / (FETCH_END.year - FETCH_START.year + 1)
    measures_cols = [c for c in ("cosine", "jaccard", "new_share", "removed_share", "log_len") if c in ch]
    report = {
        "purpose": "feasibility (no prices or returns read; not a trial)",
        "prereg": "docs/prereg/B0_TEXT_FEASIBILITY.md",
        "facts_snapshot": fman["snapshot_id"],
        "sample": {
            "companies": len(ciks),
            "seed": a.seed,
            "window": [str(FETCH_START.date()), str(FETCH_END.date())],
        },
        "filings": {
            "total": len(df),
            "by_form": df["form"].value_counts().to_dict(),
            "amendment_share": round(float(df["is_amendment"].mean()), 4),
            "doc_ext": df["ext"].value_counts().to_dict(),
            "inline_xbrl_share_by_year": {
                int(y): round(float(g["inline_xbrl"].fillna(False).mean()), 3) for y, g in df.groupby("year")
            },
            "fetch_failures": int((df["fetch"] == "failed").sum()),
        },
        "timing": {
            "acceptance_time_reading": reading,
            "acceptance_missing_share": round(float(df["acceptance_missing"].mean()), 4),
            "after_close_share": round(float(df["after_close"].mean()), 4),
            "acceptance_date_after_filing_date_share": round(
                float(df["acceptance_after_filing_date"].mean()), 4
            ),
            "accepted_hour": measures.summary(df["accepted_hour"]),
            "filing_lag_days_10k": measures.summary(orig.loc[orig["base_form"] == "10-K", "lag_days"]),
            "filing_lag_days_10q": measures.summary(orig.loc[orig["base_form"] == "10-Q", "lag_days"]),
        },
        "extraction": extraction,
        "boilerplate_share": {
            f"{f}:{s}": measures.summary(g["boilerplate_share"])
            for (f, s), g in ch.groupby(["form", "section"])
        }
        if len(ch)
        else {},
        "change_measures": {
            f"{f}:{s}": {m: measures.summary(g[m]) for m in measures_cols}
            for (f, s), g in ch.groupby(["form", "section"])
        }
        if measures_cols
        else {},
        "change_coverage_share": round(float(ch["cosine"].notna().mean()), 4) if "cosine" in ch else 0.0,
        "change_by_year_median_cosine": {
            f"{f}:{s}": {int(y): round(float(gy["cosine"].median()), 4) for y, gy in g.groupby("year")}
            for (f, s), g in ch.groupby(["form", "section"])
        }
        if "cosine" in ch
        else {},
        "measure_correlations_spearman": ch[measures_cols].corr(method="spearman").round(3).to_dict()
        if measures_cols
        else {},
        "cost": {
            "median_seconds_per_new_document": per_doc,
            "bytes_total": int(df["bytes"].fillna(0).sum()),
            "median_bytes": float(df["bytes"].median()) if "bytes" in df else None,
            "documents_per_firm_year": round(docs_per_firm_year, 2),
            "projected_sp500_2009_2021_documents": int(docs_per_firm_year * 650 * 13),
        },
        "failures": failures[:50],
        "lm_dictionary_used": bool(lm),
        "boilerplate_window": {
            "primary": PRIMARY_WINDOW,
            "lookback_days": LOOKBACK_DAYS,
            "min_firms": MIN_FIRMS_BOILERPLATE,
        },
        "corpus_window_comparison": mode_comparison,
    }
    out = Path(a.report_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"text_feasibility__{fman['snapshot_id']}.json"
    path.write_text(json.dumps(report, indent=1, default=str))
    spot = out / f"spot_check__{fman['snapshot_id']}.md"
    spot.write_text(
        "# B-0 section spot check\n\nPublic SEC filing text: the start and end of 30 extracted "
        "sections. A section passes when it starts at its own item heading and ends before the next "
        "item.\n\n" + (audit_dir / "spot_check.md").read_text()
    )
    print(
        json.dumps(
            {
                k: report[k]
                for k in (
                    "filings",
                    "timing",
                    "extraction",
                    "change_coverage_share",
                    "corpus_window_comparison",
                    "cost",
                )
            },
            indent=1,
            default=str,
        )
    )
    shown = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name
    spot_shown = spot.relative_to(ROOT) if spot.is_relative_to(ROOT) else spot.name
    print(f"spot-check sheet: {spot_shown}\nwrote {shown}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
