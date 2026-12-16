"""Track A, A-1: download and validate the SEC XBRL fundamentals panel (plan rev 4, Track A).

No returns are computed here. This checks the data before any signal is built:

1. point in time: every value carries the SEC ``filed`` date of the filing that reported it
   (availability rule ``xbrl_facts``); filed dates are checked against the SEC Financial
   Statement Data Sets, which also give acceptance times;
2. restatements: how often a value changes in a later filing, by how much, and whether through
   an amendment (10-K/A, 10-Q/A) or a later filing's comparative column;
3. accounting consistency: assets = liabilities + equity, quarters adding up to the year,
   filing lags (a value filed before its period ends is an error), signs, and conflicting
   values inside one filing;
4. coverage: for S&P 500, S&P 400 (IJH), S&P 600 (IJR) and Russell 2000 (IWM) members at each
   year end, the share with a CIK and with recent values known before that date.

Downloads (free SEC files, cached in data/raw/edgar/, never committed):
  companyfacts.zip, about 1.3 GB (every company's XBRL facts), and two quarterly Financial
  Statement Data Sets zips for the cross-check (about 50-100 MB each).
Writes a local snapshot (xbrl_facts, xbrl_cik_map; name xbrl_fundamentals_v1) and
reports/a1/xbrl_validation__<snapshot>.json, which holds statistics only and is committed.

Usage:  uv run python scripts/a1_xbrl_panel.py [--refresh] [--fsds 2015q1 2024q1]
Needs SEC_USER_AGENT in .env. First run: the download (a few minutes on a home connection)
plus parsing (10-30 minutes); reruns reuse the cache. Read-only; nothing is ordered or bought.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
from _env import load_env, read_yaml, redact

from pts.data import edgar, xbrl
from pts.data.availability import lookahead_violations, public_from
from pts.data.store import load_snapshot, resolve_snapshot, write_snapshot

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "edgar"
OUT = ROOT / "reports" / "a1"
COMPANYFACTS = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"
FSDS = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/{q}.zip"
XBRL_START = pd.Timestamp("2009-01-01")
CORE = ["assets", "equity", "revenue", "net_income", "cfo", "shares_outstanding"]


def universe_spells(sp500_sel: str, smallcap_sel: str) -> tuple[pd.DataFrame, dict]:
    frames, used = [], {}
    for sel, names in (
        (sp500_sel, {"membership": "sp500"}),
        (
            smallcap_sel,
            {"membership_ijh": "sp400_ijh", "membership_ijr": "sp600_ijr", "membership_iwm": "r2000_iwm"},
        ),
    ):
        manifest, ds = load_snapshot(resolve_snapshot(sel))
        used[manifest["snapshot_id"]] = sorted(n for n in names if n in ds)
        for n, label in names.items():
            if n in ds:
                frames.append(ds[n][["symbol", "start", "end"]].assign(universe=label))
    sp = pd.concat(frames, ignore_index=True)
    # XBRL starts in 2009 (large filers) and 2011 (smaller ones): earlier spell parts are not needed
    sp = sp[sp["end"].isna() | (sp["end"] >= XBRL_START)].copy()
    sp["start"] = sp["start"].clip(lower=XBRL_START)
    return sp.reset_index(drop=True), used


def cik_map(sec: edgar.SecClient, spells: pd.DataFrame) -> pd.DataFrame:
    """Ticker -> CIK for each membership spell, from Forms 3/4/5 (the H-4 method); today's SEC
    ticker list only for spells still open with no match, recorded as such."""
    end = pd.Timestamp.today().normalize()
    lo = spells["start"].min() - pd.Timedelta(days=120)
    tickers = set(edgar.norm_ticker(spells["symbol"]))
    frames = []
    for y, q in edgar.quarters(lo, end):
        try:
            tf = edgar.ticker_filings(edgar.read_form345_zip(sec.form345(y, q))["submission"])
        except Exception as exc:
            print(f"  form345 {y}q{q}: skipped ({type(exc).__name__}: {redact(str(exc))[:100]})", flush=True)
            continue
        frames.append(tf[tf["ticker"].isin(tickers)])
    f345 = pd.concat(frames, ignore_index=True)
    try:
        fallback = sec.ticker_list()
    except Exception as exc:
        print(f"  SEC ticker list failed ({type(exc).__name__}); no fallback", flush=True)
        fallback = {}
    out = []
    for u, g in spells.groupby("universe"):
        m = edgar.map_spells_to_cik(g[["symbol", "start", "end"]], f345, end=end, fallback=fallback)
        out.append(m.assign(universe=u))
    return pd.concat(out, ignore_index=True)


def load_facts(zip_path: Path, ciks: set[int]) -> pd.DataFrame:
    frames, n = [], 0
    for company in xbrl.iter_companyfacts(zip_path, ciks):
        frames.append(xbrl.facts_frame(company))
        n += 1
        if n % 500 == 0:
            print(f"  {n} companies parsed", flush=True)
    facts = pd.concat([f for f in frames if len(f)], ignore_index=True)
    return facts.sort_values(["cik", "taxonomy", "tag", "end", "filed"]).reset_index(drop=True)


def read_fsds(path: Path, ciks: set[int]) -> tuple[pd.DataFrame, pd.DataFrame]:
    with zipfile.ZipFile(path) as z:
        sub = pd.read_csv(io.BytesIO(z.read("sub.txt")), sep="\t", dtype=str, low_memory=False)
        sub["cik"] = pd.to_numeric(sub["cik"], errors="coerce").astype("Int64")
        sub = sub[sub["cik"].isin(ciks) & sub["form"].isin(xbrl.FORMS)]
        tags = {t for _, t in xbrl.TAGS}
        chunks = pd.read_csv(
            io.BytesIO(z.read("num.txt")), sep="\t", dtype=str, chunksize=1_000_000, low_memory=False
        )
        num = pd.concat(c[c["tag"].isin(tags) & c["adsh"].isin(set(sub["adsh"]))] for c in chunks)
    return num, sub


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="download companyfacts.zip again")
    ap.add_argument("--fsds", nargs="*", default=["2015q1", "2024q1"], help="FSDS quarters to cross-check")
    ap.add_argument("--sp500", default="latest:sp500_daily_v1")
    ap.add_argument("--smallcap", default=None, help="default: the E-1/H-7 small-cap snapshot")
    ap.add_argument("--limit", type=int, default=None, help="only the first N CIKs (a quick test)")
    ap.add_argument(
        "--facts-snapshot",
        default=None,
        help="reuse an xbrl_fundamentals_v1 snapshot id or latest:xbrl_fundamentals_v1 (skips download)",
    )
    a = ap.parse_args()
    load_env()
    sec = edgar.SecClient(os.getenv("SEC_USER_AGENT", ""), RAW, per_second=5.0)
    smallcap = a.smallcap or read_yaml(ROOT / "configs/experiments/h7_base.yaml")["data"]["snapshot"]

    if a.facts_snapshot:
        fman, fds = load_snapshot(resolve_snapshot(a.facts_snapshot))
        facts, cmap, snap = fds["xbrl_facts"], fds["xbrl_cik_map"], fman["snapshot_id"]
        used = fman.get("membership_snapshots", {})
        downloaded = datetime.fromisoformat(fman["companyfacts_downloaded_at"])
        ciks = set(facts["cik"].astype(int))
        print(f"reusing snapshot {snap}: {len(facts):,} fact rows", flush=True)
    else:
        print("membership spells ...", flush=True)
        spells, used = universe_spells(a.sp500, smallcap)
        print("ticker -> CIK from Forms 3/4/5 (cached zips) ...", flush=True)
        cmap = cik_map(sec, spells)
        ciks = set(cmap["cik"].dropna().astype(int))
        if a.limit:
            ciks = set(sorted(ciks)[: a.limit])
        print(f"  {len(cmap)} spells, {len(ciks)} companies with a CIK", flush=True)

        print("companyfacts.zip ...", flush=True)
        zpath = sec.cached_file(COMPANYFACTS, "bulk/companyfacts.zip", refresh=a.refresh)
        downloaded = datetime.fromtimestamp(zpath.stat().st_mtime, UTC)
        facts = load_facts(zpath, ciks)
        print(f"  {len(facts):,} fact rows for {facts['cik'].nunique()} companies", flush=True)

        snap_path = write_snapshot(
            {"xbrl_facts": facts, "xbrl_cik_map": cmap},
            {
                "name": "xbrl_fundamentals_v1",
                "source": "SEC companyfacts bulk file (free); ticker -> CIK from SEC Forms 3/4/5",
                "companyfacts_downloaded_at": downloaded.isoformat(),
                "membership_snapshots": used,
                "tags": sorted(f"{t[0]}:{t[1]}" for t in xbrl.TAGS),
                "forms": list(xbrl.FORMS),
            },
        )
        snap = snap_path.name
        print(f"snapshot {snap}", flush=True)

    pub = public_from("xbrl_facts", facts)
    # a decision on day d may use only values filed before d (end of filed day < next session)
    used_at = (
        pd.to_datetime(facts["filed"]) + pd.offsets.BDay(1) + pd.Timedelta(hours=9, minutes=30)
    ).dt.tz_localize("America/New_York")
    pit = {
        "rule": "value usable from the end of its SEC filed date; first use the next session's open",
        "rows_without_public_time": int(pub.isna().sum()),
        "violations_at_first_use": int(lookahead_violations(pub, used_at).sum()),
        "filed_before_period_end": int((facts["filed"] < facts["end"]).sum()),
    }

    cross = {}
    for q in a.fsds:
        try:
            path = sec.cached_file(FSDS.format(q=q), f"fsds/{q}.zip")
            num, sub = read_fsds(path, ciks)
            cross[q] = xbrl.cross_check(facts, num, sub)
            print(f"  FSDS {q}: {cross[q].get('matched', 0):,} values matched", flush=True)
        except Exception as exc:
            cross[q] = {"error": f"{type(exc).__name__}: {redact(str(exc))[:160]}"}
            print(f"  FSDS {q}: FAILED ({cross[q]['error']})", flush=True)

    print("checks ...", flush=True)
    year_ends = [pd.Timestamp(f"{y}-12-31") for y in range(2010, datetime.now(UTC).year + 1)]
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "data_snapshot": snap,
        "membership_snapshots": used,
        "companyfacts_downloaded_at": downloaded.isoformat(),
        "module": "src/pts/data/xbrl.py",
        "rows": len(facts),
        "companies": int(facts["cik"].nunique()),
        "cik_map": {
            u: {
                "spells": len(g),
                "method": g["method"].value_counts().to_dict(),
                "median_cik_share": float(g["cik_share"].median()),
            }
            for u, g in cmap.groupby("universe")
        },
        "point_in_time": pit,
        "fsds_cross_check": cross,
        "restatements": xbrl.restatements(facts),
        "consistency": xbrl.consistency_checks(facts),
        "tag_fallbacks": xbrl.fallback_usage(facts),
        "coverage": xbrl.coverage(facts, cmap, year_ends, CORE),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"xbrl_validation__{snap}.json"
    path.write_text(json.dumps(report, indent=1, default=str))
    summary = {k: report[k] for k in ("rows", "companies", "point_in_time", "restatements")}
    summary["fsds"] = {
        q: {k: v for k, v in c.items() if k != "value_disagree_examples"} for q, c in cross.items()
    }
    summary["balance_identity"] = report["consistency"]["balance_identity"]
    summary["coverage_latest"] = {u: list(v.items())[-1] for u, v in report["coverage"].items()}
    print(json.dumps(summary, indent=1, default=str))
    print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
