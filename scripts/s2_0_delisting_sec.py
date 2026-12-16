"""S2-0: what SEC filings say about every stock whose price series ends (plan rev 4, 6.2).

For each ending in a snapshot's point-in-time universes (pts.data.delisting.classify_endings),
this finds the company (CIK) from Forms 3/4/5 filed under the ticker (the H-4 method, using
the quarterly zips already cached in data/raw/edgar/form345/), reads its SEC filing list, and
classifies the ending from the company's own filings (pts.data.sec_events). For mergers it
reads the closing 8-K (and its press-release exhibits) for a cash price per share.

Writes reports/s2_0/delisting_sec__<snapshot>.json: SEC classes, the filings that decided
each one (form, date, items, accession), and cash prices stated in SEC filings. It holds no
market prices, so it is committed; runs combine it with the local snapshot
(membership_universe.delisting_resolution_file). Hand-verified outcomes go in
configs/data/corporate_actions.yaml and take precedence.

Usage:  uv run python scripts/s2_0_delisting_sec.py [--snapshot ID] [--limit N]
Default snapshot: the H-7/H-8 small-cap snapshot. Needs SEC_USER_AGENT in .env.
About 700 companies, 1-3 requests each at 5 a second, cached in data/raw/edgar/: roughly
10-20 minutes the first time, seconds on a rerun. Read-only; nothing is ordered or bought.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
from _env import load_env, read_yaml, redact

from pts.data import edgar, sec_events
from pts.data.delisting import SCENARIOS, classify_endings
from pts.data.store import load_snapshot, pivot_field, resolve_snapshot

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "edgar"
OUT = ROOT / "reports" / "s2_0"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{name}"


def member_spells(ds: dict) -> pd.DataFrame:
    """Union of every membership dataset in the snapshot: one spell per symbol (first start,
    last end), which is what the ticker -> CIK match needs."""
    names = [n for n in ds if n == "membership" or n.startswith("membership_")]
    sp = pd.concat([ds[n] for n in names], ignore_index=True)
    g = sp.groupby("symbol")
    end = g["end"].apply(lambda s: pd.NaT if s.isna().any() else s.max())
    return pd.DataFrame(
        {"symbol": g["start"].min().index, "start": g["start"].min().values, "end": end.values}
    )


def form345_filings(
    sec: edgar.SecClient, start: pd.Timestamp, end: pd.Timestamp, tickers: set[str]
) -> pd.DataFrame:
    frames = []
    for y, q in edgar.quarters(start, end):
        try:
            tables = edgar.read_form345_zip(sec.form345(y, q))
        except Exception as exc:
            print(f"  form345 {y}q{q}: FAILED ({type(exc).__name__}: {redact(str(exc))[:120]})", flush=True)
            continue
        tf = edgar.ticker_filings(tables["submission"])
        frames.append(tf[tf["ticker"].isin(tickers)])
        print(f"  form345 {y}q{q}: {len(frames[-1])} filings under member tickers", flush=True)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def doc_text(sec: edgar.SecClient, cik: int, accession: str, name: str) -> str:
    if not re.fullmatch(r"[\w.\-]+", name or ""):
        return ""  # only plain file names from the SEC's own filing list
    acc = accession.replace("-", "")
    raw = sec.cached_bytes(ARCHIVE.format(cik=cik, acc=acc, name=name), f"docs/{cik}/{acc}/{name}")
    return sec_events.html_to_text(raw)


def exhibit_names(sec: edgar.SecClient, cik: int, accession: str) -> list[str]:
    acc = accession.replace("-", "")
    raw = sec.cached_bytes(
        ARCHIVE.format(cik=cik, acc=acc, name="index.json"), f"docs/{cik}/{acc}/index.json"
    )
    items = json.loads(raw).get("directory", {}).get("item", [])
    names = [i.get("name", "") for i in items]
    return [
        n for n in names if re.search(r"ex[-_]?99", n, re.I) and n.lower().endswith((".htm", ".html", ".txt"))
    ][:2]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=None, help="default: the H-7 small-cap snapshot")
    ap.add_argument("--limit", type=int, default=None, help="only the first N endings (a quick test)")
    a = ap.parse_args()
    load_env()
    ua = os.getenv("SEC_USER_AGENT", "")
    sec = edgar.SecClient(ua, RAW, per_second=5.0)

    snap_sel = a.snapshot or read_yaml(ROOT / "configs/experiments/h7_base.yaml")["data"]["snapshot"]
    manifest, ds = load_snapshot(resolve_snapshot(snap_sel))
    snap = manifest["snapshot_id"]
    spells = member_spells(ds)
    close_raw = pivot_field(ds["bars"], "close")
    endings = classify_endings(close_raw, spells, ds.get("holdings"))
    endings = endings[~endings["cls"].isin(["still_trading"])].reset_index(drop=True)
    if a.limit:
        endings = endings.head(a.limit)
    print(f"snapshot {snap}: {len(endings)} endings to check", flush=True)

    tickers = set(edgar.norm_ticker(endings["symbol"]))
    lo = spells["start"].min() - pd.Timedelta(days=120)
    hi = endings["last_session"].max() + pd.Timedelta(days=120)
    f345 = form345_filings(sec, lo, hi, tickers)
    sp = spells[spells["symbol"].isin(endings["symbol"])].copy()
    sp["end"] = sp["symbol"].map(endings.set_index("symbol")["last_session"])
    try:
        fallback = sec.ticker_list()
    except Exception as exc:
        print(f"  SEC ticker list failed ({type(exc).__name__}); no fallback", flush=True)
        fallback = {}
    # today's SEC ticker list is used only for tickers Forms 3/4/5 never matched: today's
    # owner of a ticker may be a different company, so the method is recorded and reported
    if len(f345):
        cikmap = edgar.map_spells_to_cik(sp, f345, end=hi)
    else:
        cikmap = pd.DataFrame(
            {"symbol": sp["symbol"], "cik": pd.array([pd.NA] * len(sp), dtype="Int64"), "method": "unmapped"}
        )
    for j in cikmap.index[cikmap["cik"].isna()]:
        t = edgar.norm_ticker(pd.Series([cikmap.at[j, "symbol"]])).iloc[0]
        if t in fallback:
            cikmap.at[j, "cik"], cikmap.at[j, "method"] = int(fallback[t]), "sec_ticker_list"
    cikmap = cikmap.set_index("symbol")

    rows, failures = [], []
    for i, e in enumerate(endings.itertuples(index=False), 1):
        cik = cikmap.at[e.symbol, "cik"] if e.symbol in cikmap.index else pd.NA
        method = cikmap.at[e.symbol, "method"] if e.symbol in cikmap.index else "unmapped"
        rec = {
            "symbol": e.symbol,
            "last_session": str(pd.Timestamp(e.last_session).date()),
            "cls": e.cls,
            "cik": None if pd.isna(cik) else int(cik),
            "cik_method": method,
        }
        filings = None
        if rec["cik"] is not None:
            try:
                filings = sec_events.submissions_frame(sec.submissions(rec["cik"]))
            except Exception as exc:
                failures.append(f"{e.symbol}: submissions {type(exc).__name__}: {redact(str(exc))[:120]}")
        res = sec_events.classify_sec_ending(filings, e.last_session)
        rec.update({"sec_class": res["sec_class"], "evidence": res["evidence"]})
        cash = {"cash_per_share": None, "candidates": {}, "unique": False, "stock_component": False}
        if res["closing_8k"]:
            acc, prim = res["closing_8k"]["accession"], res["closing_8k"]["primary_document"]
            try:
                cash = sec_events.parse_cash_consideration(doc_text(sec, rec["cik"], acc, prim))
                if cash["cash_per_share"] is None:
                    for name in exhibit_names(sec, rec["cik"], acc):
                        cash = sec_events.parse_cash_consideration(doc_text(sec, rec["cik"], acc, name))
                        if cash["cash_per_share"] is not None:
                            break
            except Exception as exc:
                failures.append(f"{e.symbol}: closing 8-K {type(exc).__name__}: {redact(str(exc))[:120]}")
        rec.update(
            {
                "cash_per_share": cash["cash_per_share"],
                "cash_candidates": cash["candidates"],
                "cash_unique": cash["unique"],
                "stock_component": cash["stock_component"],
            }
        )
        rows.append(rec)
        if i % 50 == 0:
            print(f"  {i}/{len(endings)} checked", flush=True)

    sec_df = pd.DataFrame(rows)
    resolved = sec_events.resolve_returns(endings, sec_df, SCENARIOS["primary"], close_raw)
    cross = pd.crosstab(sec_df["cls"], sec_df["sec_class"])
    by_basis = resolved.groupby("basis")["return"].agg(["count", "mean"]).round(4)
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "data_snapshot": snap,
        "rules": {
            "module": "src/pts/data/sec_events.py",
            "closing_window_days": sec_events.CLOSING_WINDOW,
            "deal_window_days": sec_events.DEAL_WINDOW,
            "distress_window_days": sec_events.DISTRESS_WINDOW,
            "cash_sanity": sec_events.CASH_SANITY,
        },
        "endings": len(endings),
        "cik_method": dict(Counter(sec_df["cik_method"])),
        "sec_class": dict(Counter(sec_df["sec_class"])),
        "heuristic_by_sec_class": {r: {c: int(v) for c, v in cross.loc[r].items() if v} for r in cross.index},
        "primary_scenario_by_basis": {
            b: {"count": int(r["count"]), "mean_return": float(r["mean"])} for b, r in by_basis.iterrows()
        },
        "imputed_share": float(resolved.loc[resolved["basis"] != "none", "imputed"].mean()),
        "failures": failures[:50],
        "rows": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"delisting_sec__{snap}.json"
    path.write_text(redact(json.dumps(report, indent=1, default=str)))
    print(
        json.dumps(
            {
                k: report[k]
                for k in (
                    "endings",
                    "cik_method",
                    "sec_class",
                    "heuristic_by_sec_class",
                    "primary_scenario_by_basis",
                    "imputed_share",
                )
            },
            indent=1,
            default=str,
        )
    )
    print(f"{len(failures)} failures; wrote reports/s2_0/{path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
