"""B-0 corpus-wide impact of the section parser fix (Amendment 6): version 1 against version 2.

Usage:
    python scripts/b0_parser_impact.py extract [--versions v1,v2]   # parse every cached document
    python scripts/b0_parser_impact.py report [--old v1 --new v2]   # compare two versions

Amendment 7 added version 3: ``extract --versions v3`` writes data/b0_audit/extraction/v3/ beside the
preserved v1 and v2 outputs (existing versions are never overwritten without --overwrite), and
``report --old v2 --new v3`` writes parser_impact__<snapshot>__v2_v3.json, the extremes file and a
list of every changed section (parser_impact_changed__<snapshot>__v2_v3.csv). The v1/v2 report
keeps its original file names.

Corpus: the 150 B-0 companies (the 60-company pilot, seed 20261217, plus the 90-company SIC
extension of Amendment 4) and their 10-K and 10-Q primary documents filed 2008-2021, all
already in the local store (data/raw/edgar_text/). Filing lists come from the cached EDGAR
submissions files. Nothing is fetched that is not already cached, and no price or return is read.

``extract`` writes, for each parser version separately, one row per (filing, section) with
status, words, start candidates and end rule, and the extracted text of original filings, to
data/b0_audit/extraction/<version>/ (local; raw SEC text is never committed). Version 1 outputs
are the original extraction preserved; version 2 outputs are versioned beside them.

``report`` computes, for each version, the year-over-year change measures with the primary
point-in-time corpus (3-year rolling, Amendment 1), the quality flags of pts.text.quality, and
writes reports/b0/parser_impact__<snapshot>.json and parser_impact_extremes__<snapshot>.csv
(identifiers and counts only).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import b0_text_feasibility as b0
import numpy as np
import pandas as pd
from _env import load_env

from pts.data import edgar, sic
from pts.data.sec_events import submissions_frame
from pts.data.store import load_snapshot, resolve_snapshot
from pts.text import filings, quality, sections, sections_v1, sections_v2

ROOT = b0.ROOT
EXTRACT = ROOT / "data" / "b0_audit" / "extraction"
PARSERS = {"v1": sections_v1, "v2": sections_v2, "v3": sections}
VERSIONS = ("v1", "v2")
EXTEND_TO = 150


def companies(client, cmap: pd.DataFrame) -> tuple[list[int], dict[int, str]]:
    """The 150 B-0 companies, drawn exactly as scripts/b0_text_audit.py --extend-to 150 drew them."""
    pilot = b0.sample_ciks(cmap, 60, b0.SEED)
    strata = {}
    for c in b0.eligible_ciks(cmap):
        try:
            objs = client.submissions(c)
            strata[c] = sic.division(objs[0].get("sic") if objs else None)
        except Exception:
            strata[c] = "unknown"
    return sorted(pilot + b0.stratified_extension(strata, pilot, EXTEND_TO, b0.SEED)), strata


def filing_list(client, ciks: list[int]) -> pd.DataFrame:
    rows = []
    for cik in ciks:
        objs = client.submissions(cik)
        rd = b0.report_dates(objs)
        f = filings.periodic_filings(submissions_frame(objs).assign(cik=cik))
        f = f[(f["filing_date"] >= b0.FETCH_START) & (f["filing_date"] <= b0.FETCH_END)].copy()
        f["prior"] = filings.prior_comparable(f).to_numpy()
        for r in f.itertuples(index=False):
            rows.append(
                {
                    "cik": cik,
                    "accession": r.accessionNumber,
                    "form": r.base_form,
                    "is_amendment": bool(r.is_amendment),
                    "ext": r.doc_ext,
                    "filing_date": r.filing_date,
                    "report_date": pd.to_datetime(rd.get(r.accessionNumber) or None, errors="coerce"),
                    "acceptance_raw": r.acceptanceDateTime,
                    "prior": r.prior if isinstance(r.prior, str) else None,
                }
            )
    return pd.DataFrame(rows)


def _parse_one(args):
    path, form, versions = args
    global VERSIONS
    VERSIONS = versions
    import gzip

    raw = gzip.decompress(Path(path).read_bytes())
    out = {}
    for ver in VERSIONS:
        mod = PARSERS[ver]
        text = mod.filing_text(raw)
        for name, sec in mod.extract_sections(text, form).items():
            out[(ver, name)] = {
                "status": sec["status"],
                "words": sec["words"],
                "candidates": sec["candidates"],
                "end_rule": sec.get("end_rule"),
                "text": sec["text"],
                "ends_incomplete": quality.ends_incomplete(sec["text"]) if sec["text"] else False,
                "embedded_next_heading": quality.embedded_next_heading(sec["text"], form, name),
                "xref_termination": quality.xref_termination(text, sec["text"], form, sec.get("end_rule"))
                if sec["text"]
                else False,
            }
    return out


def extract(a) -> int:
    load_env()
    client = edgar.SecClient(os.getenv("SEC_USER_AGENT", ""), b0.RAW, per_second=5.0)
    store = filings.TextStore(Path(a.store))
    fman, fds = load_snapshot(resolve_snapshot(a.facts_snapshot))
    cmap = fds["xbrl_cik_map"]
    for c in ("start", "end"):
        cmap[c] = pd.to_datetime(cmap[c])
    ciks, strata = companies(client, cmap)
    df = filing_list(client, ciks)
    df["sic_division"] = df["cik"].map(strata).fillna("unknown")
    df["path"] = [str(store.path(r.cik, r.accession, r.ext)) for r in df.itertuples(index=False)]
    df = df[[Path(p).exists() for p in df["path"]]].reset_index(drop=True)
    print(f"{len(ciks)} companies, {len(df)} cached documents", flush=True)
    t0 = time.monotonic()
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        versions = a.versions.split(",")
        jobs = [(p, f, versions) for p, f in zip(df["path"], df["form"], strict=True)]
        results = list(ex.map(_parse_one, jobs, chunksize=8))
    secs = time.monotonic() - t0
    EXTRACT.mkdir(parents=True, exist_ok=True)
    meta = df.drop(columns=["path"])
    if (EXTRACT / "filings.parquet").exists():  # the frame is fixed by the first run; never redrawn
        old = pd.read_parquet(EXTRACT / "filings.parquet")
        assert old["accession"].tolist() == meta["accession"].tolist(), "document list changed"
        meta = old
    else:
        meta.to_parquet(EXTRACT / "filings.parquet")
    for ver in versions:
        if (EXTRACT / ver / "sections.parquet").exists() and not a.overwrite:
            raise SystemExit(f"{ver} outputs exist; earlier versions are preserved (use --overwrite)")
        rows, texts = [], []
        for r, res in zip(meta.itertuples(index=False), results, strict=True):
            for name in sections.SECTIONS[r.form]:
                s = res[(ver, name)]
                rows.append(
                    {
                        "cik": r.cik,
                        "accession": r.accession,
                        "form": r.form,
                        "section": name,
                        "is_amendment": r.is_amendment,
                        **{k: v for k, v in s.items() if k != "text"},
                    }
                )
                if s["status"] == "ok" and not r.is_amendment:
                    texts.append({"cik": r.cik, "accession": r.accession, "section": name, "text": s["text"]})
        d = EXTRACT / ver
        d.mkdir(exist_ok=True)
        pd.DataFrame(rows).to_parquet(d / "sections.parquet")
        pd.DataFrame(texts).to_parquet(d / "texts.parquet", compression="zstd")
    run = json.loads((EXTRACT / "run.json").read_text()) if (EXTRACT / "run.json").exists() else {}
    run.update(
        {
            "facts_snapshot": fman["snapshot_id"],
            "companies": len(ciks),
            "documents": len(df),
            f"parse_seconds_{'_'.join(versions)}": round(secs, 1),
            "workers": a.workers,
            **{f"parser_{v}": PARSERS[v].VERSION for v in versions},
        }
    )
    (EXTRACT / "run.json").write_text(json.dumps(run, indent=1))
    print(f"parsed in {secs:.0f}s; wrote {EXTRACT}")
    return 0


def _available(meta: pd.DataFrame) -> pd.Series:
    """Acceptance time as the feasibility run reads it (Amendment 3), else filing date 17:30."""
    bdays = edgar.edgar_business_days(
        b0.FETCH_START - pd.Timedelta(days=10), b0.FETCH_END + pd.Timedelta(days=30)
    )
    chosen, _ = edgar.choose_acceptance_reading(meta["acceptance_raw"].fillna(""), meta["filing_date"], bdays)
    local = edgar.acceptance_local(meta["acceptance_raw"].fillna(""), chosen or "eastern")
    return local.fillna(meta["filing_date"] + pd.Timedelta(hours=17, minutes=30))


def _alnum(s: str) -> str:
    return re.sub(r"[^0-9a-z]", "", s.lower())


def _q(s: pd.Series) -> dict:
    s = s.dropna()
    if s.empty:
        return {}
    qs = s.quantile([0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99])
    return {
        "n": len(s),
        "mean": round(float(s.mean()), 4),
        **{f"p{int(k * 100)}": round(float(v), 4) for k, v in qs.items()},
    }


def report(a) -> int:
    old, new = a.old, a.new
    tag = "" if (old, new) == ("v1", "v2") else f"__{old}_{new}"
    meta = pd.read_parquet(EXTRACT / "filings.parquet")
    run = json.loads((EXTRACT / "run.json").read_text())
    snap = run["facts_snapshot"]
    meta["year"] = meta["filing_date"].dt.year
    meta["available"] = _available(meta)
    meta["base_form"] = meta["form"]
    m = meta.set_index("accession")
    sec = {v: pd.read_parquet(EXTRACT / v / "sections.parquet") for v in PARSERS}
    txt = {v: pd.read_parquet(EXTRACT / v / "texts.parquet") for v in PARSERS}
    key = ["accession", "section"]
    j = sec[old].merge(
        sec[new], on=["cik", "accession", "form", "section", "is_amendment"], suffixes=(f"_{old}", f"_{new}")
    )
    t1 = txt[old].set_index(key)["text"]
    t2 = txt[new].set_index(key)["text"]
    both = t1.index.intersection(t2.index)
    boundary_changed = pd.Series({k: _alnum(t1[k]) != _alnum(t2[k]) for k in both}, dtype=bool)
    j = j.set_index(key)
    j["boundary_changed"] = boundary_changed.reindex(j.index)
    j["status_changed"] = j[f"status_{old}"] != j[f"status_{new}"]
    j["ratio"] = j[f"words_{new}"] / j[f"words_{old}"].replace(0, np.nan)
    j["parse_disagreement"] = [
        quality.parse_disagreement(x, y) for x, y in zip(j[f"words_{old}"], j[f"words_{new}"], strict=True)
    ]
    j = j.reset_index()
    orig = j[~j["is_amendment"]]
    affected_sec = orig["boundary_changed"].fillna(False) | orig["status_changed"]
    affected_doc = orig.assign(a=affected_sec).groupby("accession")["a"].any()

    def coverage(col):
        out = {}
        for (form, name), g in orig.groupby(["form", "section"]):
            out[f"{form} {name}"] = {
                k: round(float(v), 4) for k, v in g[col].value_counts(normalize=True).items()
            }
        return out

    trans = {}
    for (form, name), g in orig.groupby(["form", "section"]):
        ct = pd.crosstab(g[f"status_{old}"], g[f"status_{new}"])
        trans[f"{form} {name}"] = {
            f"{r}->{c}": int(ct.loc[r, c]) for r in ct.index for c in ct.columns if ct.loc[r, c] and r != c
        }

    # ---- change measures per version, primary point-in-time window
    tables = {}
    for v in (old, new):
        texts = {(r.cik, r.accession, r.section): r.text for r in txt[v].itertuples(index=False)}
        tables[v] = b0.change_table(texts, m, b0.PRIMARY_WINDOW, None)
    c = tables[old].merge(
        tables[new], on=["cik", "accession", "year", "form", "section"], suffixes=(f"_{old}", f"_{new}")
    )
    measures_cmp = {}
    for col in ("cosine", "jaccard", "new_share", "removed_share", "log_len", "boilerplate_share"):
        a1, a2 = f"{col}_{old}", f"{col}_{new}"
        if a1 not in c:
            continue
        cc = c[[a1, a2]].dropna()
        measures_cmp[col] = {
            "pairs": len(cc),
            f"median_{old}": round(float(cc[a1].median()), 4),
            f"median_{new}": round(float(cc[a2].median()), 4),
            f"spearman_{old}_{new}": round(float(cc[a1].corr(cc[a2], method="spearman")), 4),
            "abs_diff": _q((cc[a1] - cc[a2]).abs()),
            "changed_share_gt_0.01": round(float(((cc[a1] - cc[a2]).abs() > 0.01).mean()), 4),
            f"distribution_{old}": _q(cc[a1]),
            f"distribution_{new}": _q(cc[a2]),
        }
    # rankings within each cross-section (year, form, section): the B-1 change features are ranked
    rank = {}
    for col in ("cosine", "new_share"):
        a1, a2 = f"{col}_{old}", f"{col}_{new}"
        rows = []
        for _, g in c.dropna(subset=[a1, a2]).groupby(["year", "form", "section"]):
            if len(g) < 10:
                continue
            r1, r2 = g[a1].rank(pct=True), g[a2].rank(pct=True)
            d1, d2 = np.ceil(r1 * 10), np.ceil(r2 * 10)
            top, bot = d1 == 10, d1 == 1
            rows.append(
                {
                    "n": len(g),
                    "top_n": int(top.sum()),
                    "top_kept": int((d2[top] == 10).sum()),
                    "bottom_n": int(bot.sum()),
                    "bottom_kept": int((d2[bot] == 1).sum()),
                    "spearman": g[a1].corr(g[a2], method="spearman"),
                    "decile_moved": float((d1 != d2).mean()),
                    "moved_3plus": float(((d1 - d2).abs() >= 3).mean()),
                }
            )
        rr = pd.DataFrame(rows)
        rank[col] = {
            "cross_sections": len(rr),
            "spearman_median": round(float(rr["spearman"].median()), 4) if len(rr) else None,
            "spearman_min": round(float(rr["spearman"].min()), 4) if len(rr) else None,
            "decile_moved_share_weighted": round(float(np.average(rr["decile_moved"], weights=rr["n"])), 4)
            if len(rr)
            else None,
            "top_decile_retention": round(float(rr["top_kept"].sum() / rr["top_n"].sum()), 4)
            if len(rr)
            else None,
            "bottom_decile_retention": round(float(rr["bottom_kept"].sum() / rr["bottom_n"].sum()), 4)
            if len(rr)
            else None,
            "moved_3plus_deciles_share_weighted": round(
                float(np.average(rr["moved_3plus"], weights=rr["n"])), 4
            )
            if len(rr)
            else None,
        }

    # ---- quality flags, point in time, per version
    flags = {}
    for v in (old, new):
        s = sec[v][~sec[v]["is_amendment"]].merge(meta[["accession", "available", "prior"]], on="accession")
        s = s.assign(words=s["words"].where(s["status"] == "ok", 0))
        h = quality.history_flags(s)
        cols = [
            "ends_incomplete",
            "embedded_next_heading",
            "xref_termination",
            "abrupt_length_change",
            "short_vs_history",
        ]
        okh = h[h["status"] == "ok"]
        flags[v] = {
            col: {"count": int(okh[col].sum()), "share": round(float(okh[col].mean()), 4)} for col in cols
        }
        flags[v]["end_rule"] = {
            str(k): int(n) for k, n in okh["end_rule"].fillna("v1_rule").value_counts().items()
        }
        sec[v] = h
    flags[f"parse_disagreement_{old}_vs_{new}"] = {
        "count": int(orig["parse_disagreement"].sum()),
        "share": round(float(orig["parse_disagreement"].mean()), 4),
    }

    # ---- extremes: corrected section several times longer or shorter
    ext = orig[(orig["ratio"] >= 2) | (orig["ratio"] <= 0.5) | orig["status_changed"]].copy()
    ext = ext.merge(meta[["accession", "year"]], on="accession")
    ext["direction"] = np.where(
        ext["ratio"] >= 2, "longer_x2", np.where(ext["ratio"] <= 0.5, "shorter_x2", "status_only")
    )
    # the per-version flags are already columns of orig (suffixes _v1 and _v2)
    keep = [
        "cik",
        "accession",
        "year",
        "form",
        "section",
        f"status_{old}",
        f"status_{new}",
        f"words_{old}",
        f"words_{new}",
        "ratio",
        f"end_rule_{new}",
        "direction",
        f"ends_incomplete_{old}",
        f"ends_incomplete_{new}",
        f"embedded_next_heading_{old}",
        f"embedded_next_heading_{new}",
        f"xref_termination_{old}",
        f"xref_termination_{new}",
    ]
    ext = ext[keep].sort_values("ratio")
    if tag:  # every changed section, for reading one by one (Amendment 7)
        chg = orig[orig["boundary_changed"].fillna(False) | orig["status_changed"]]
        chg = chg.merge(meta[["accession", "year"]], on="accession")
        chg[[k for k in keep if k != "direction"]].sort_values(["cik", "year"]).to_csv(
            ROOT / "reports" / "b0" / f"parser_impact_changed__{snap}{tag}.csv", index=False
        )
    ext.to_csv(ROOT / "reports" / "b0" / f"parser_impact_extremes__{snap}{tag}.csv", index=False)

    rep = {
        "purpose": f"B-0 Amendment {'6' if not tag else '7'}: corpus-wide impact of section parser "
        f"{new} against {old}. Text only; "
        "no prices or returns read; not a trial.",
        "corpus": {k: run[k] for k in ("facts_snapshot", "companies", "documents")},
        "parse_seconds": {k: v for k, v in run.items() if k.startswith("parse_seconds")},
        f"parser_{old}": PARSERS[old].VERSION,
        f"parser_{new}": PARSERS[new].VERSION,
        "affected": {
            "sections_original_filings": len(orig),
            "sections_boundary_or_status_changed": int(affected_sec.sum()),
            "sections_share": round(float(affected_sec.mean()), 4),
            "documents_original": len(affected_doc),
            "documents_changed": int(affected_doc.sum()),
            "documents_share": round(float(affected_doc.mean()), 4),
            "by_form_section": {
                f"{f} {n}": {
                    "sections": len(g),
                    "boundary_changed": int(g["boundary_changed"].fillna(False).sum()),
                    "status_changed": int(g["status_changed"].sum()),
                }
                for (f, n), g in orig.groupby(["form", "section"])
            },
            "definition": "boundary changed: the letters and digits of the v1 and v2 section differ "
            "(markup and whitespace differences alone do not count); status changed: ok/short/"
            "missing/... differs",
        },
        f"coverage_{old}": coverage(f"status_{old}"),
        f"coverage_{new}": coverage(f"status_{new}"),
        "status_transitions": trans,
        "words": {
            f"ok_{old}": _q(orig.loc[orig[f"status_{old}"] == "ok", f"words_{old}"].astype(float)),
            f"ok_{new}": _q(orig.loc[orig[f"status_{new}"] == "ok", f"words_{new}"].astype(float)),
            f"ratio_{new}_over_{old}_boundary_changed": _q(
                orig.loc[orig["boundary_changed"].fillna(False), "ratio"]
            ),
            f"ratio_{new}_over_{old}_all": _q(orig["ratio"]),
            "longer_x2": int((orig["ratio"] >= 2).sum()),
            "shorter_x2": int((orig["ratio"] <= 0.5).sum()),
            "longer_1.1": int((orig["ratio"] > 1.1).sum()),
            "shorter_0.9": int((orig["ratio"] < 0.9).sum()),
        },
        "missing_frequency": {
            f"{f} {n}": {
                f"missing_{old}": round(float((g[f"status_{old}"] == "missing").mean()), 4),
                f"missing_{new}": round(float((g[f"status_{new}"] == "missing").mean()), 4),
            }
            for (f, n), g in orig.groupby(["form", "section"])
        },
        "change_measures": measures_cmp,
        "ranking_stability": rank,
        "quality_flags": flags,
        "extremes_file": f"reports/b0/parser_impact_extremes__{snap}{tag}.csv",
        "changed_sections_file": f"reports/b0/parser_impact_changed__{snap}{tag}.csv" if tag else None,
    }
    dest = ROOT / "reports" / "b0" / f"parser_impact__{snap}{tag}.json"
    dest.write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps({k: rep[k] for k in ("affected", "words")}, indent=1, default=str))
    print(f"wrote {dest.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["extract", "report"])
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--store", default=str(b0.STORE))
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--versions", default="v1,v2", help="extract: parser versions to run")
    ap.add_argument("--overwrite", action="store_true", help="extract: replace existing outputs")
    ap.add_argument("--old", default="v1", help="report: baseline version")
    ap.add_argument("--new", default="v2", help="report: corrected version")
    a = ap.parse_args(argv)
    return extract(a) if a.step == "extract" else report(a)


if __name__ == "__main__":
    raise SystemExit(main())
