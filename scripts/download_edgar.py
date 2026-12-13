"""H-4 data: SEC EDGAR earnings releases (8-K item 2.02) and insider purchases (Form 4) for
every S&P 500 member spell in the H-2 snapshot, written with that snapshot's bars as one
new snapshot, plus a coverage report.

Usage:  python scripts/download_edgar.py [configs/data/sp500_edgar.yaml]
Needs SEC_USER_AGENT in .env ("Your Name you@example.com"; the SEC asks for it).
Downloads about 43 quarterly Form 3/4/5 zips (~10 MB each) and one filing list per company
(~750 companies plus their older-filing files), at most 5 requests a second. Raw files are
cached in data/raw/edgar/, so a rerun downloads nothing twice. Takes roughly 10-20 minutes
the first time. Writes data/snapshots/<id>/ (never committed) and
reports/h4/coverage__<id>.json (counts only, committed).
"""

from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
from _env import load_env, read_yaml, redact
from pandas.tseries.holiday import USFederalHolidayCalendar

from pts.data import edgar
from pts.data.checks import expected_sessions
from pts.data.store import load_snapshot, resolve_snapshot, write_snapshot

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "edgar"
TERMS = (
    "SEC EDGAR public data (Insider Transactions Data Sets; Submissions API). US government "
    "work, free to use; SEC fair-access policy: identify with a User-Agent, under 10 requests/s."
)


def business_days(start: pd.Timestamp, end: pd.Timestamp) -> pd.DatetimeIndex:
    hol = USFederalHolidayCalendar().holidays(start, end)
    return pd.bdate_range(start, end, freq="C", holidays=hol)


def collect_form345(client: edgar.SecClient, cfg: dict, tickers: set[str], end: pd.Timestamp):
    """One pass over the quarterly zips: ticker filings for member tickers, and purchases
    by any issuer that ever filed under a member ticker (attributed to spells later)."""
    filings, purchases, failures = [], [], []
    qs = edgar.quarters(pd.Timestamp(cfg["form345_start"]), end)
    for i, (y, q) in enumerate(qs, 1):
        try:
            tables = edgar.read_form345_zip(client.form345(y, q))
        except Exception as exc:
            failures.append(f"{y}q{q}: {type(exc).__name__}: {redact(str(exc))[:160]}")
            print(f"  form345 {y}q{q}: FAILED ({type(exc).__name__})", flush=True)
            continue
        tf = edgar.ticker_filings(tables["submission"])
        tf = tf[tf["ticker"].isin(tickers)]
        filings.append(tf)
        purchases.append(edgar.insider_purchases(tables, tf["cik"].unique()))
        print(f"  form345 {y}q{q} ({i}/{len(qs)}): {len(tf)} member-ticker filings", flush=True)
    return (
        pd.concat(filings, ignore_index=True),
        pd.concat(purchases, ignore_index=True) if purchases else pd.DataFrame(),
        failures,
        len(qs),
    )


def company_filings(client: edgar.SecClient, cik: int) -> tuple[pd.DataFrame, dict]:
    objs = client.submissions(cik)
    main = objs[0]
    table = pd.concat([edgar.submissions_table(o) for o in objs], ignore_index=True)
    ev = edgar.earnings_filings(table).assign(cik=cik)
    info = {
        "cik": cik,
        "sec_name": main.get("name"),
        "sic": main.get("sic"),
        "sic_description": main.get("sicDescription"),
        "filings_listed": len(table),
        "extra_files": len(objs) - 1,
    }
    return ev, info


def main(config_path: str) -> int:
    load_env()
    ua = os.getenv("SEC_USER_AGENT", "")
    if "@" not in ua:
        print('Set SEC_USER_AGENT in .env, for example: SEC_USER_AGENT="Your Name you@example.com"')
        return 2
    cfg = read_yaml(config_path)
    base_path = resolve_snapshot(cfg["base_snapshot"])
    base_manifest, base = load_snapshot(base_path)
    bars, spells = base["bars"], base["membership"]
    last = pd.Timestamp(bars["session"].max())
    end = pd.Timestamp(cfg["form345_end"]) if cfg.get("form345_end") else last
    sessions = expected_sessions(pd.Timestamp(bars["session"].min()), last + pd.Timedelta(days=10))
    sessions = sessions[sessions <= last]
    client = edgar.SecClient(ua, RAW, per_second=float(cfg.get("requests_per_second", 5)))
    fetched_at = datetime.now(UTC)

    print(f"base snapshot {base_manifest['snapshot_id']}: {spells['symbol'].nunique()} member tickers")
    tickers = set(edgar.norm_ticker(spells["symbol"]))
    print("Form 3/4/5 quarterly data sets ...")
    filings, purchases_raw, f345_fail, n_quarters = collect_form345(client, cfg, tickers, end)
    try:
        fallback = client.ticker_list()
    except Exception as exc:
        fallback = {}
        f345_fail.append(f"company_tickers.json: {type(exc).__name__}")
    issuers = edgar.map_spells_to_cik(spells, filings, end=last, fallback=fallback)

    ciks = sorted(int(c) for c in issuers["cik"].dropna().unique())
    print(f"filing lists for {len(ciks)} companies ...")
    events, infos, sub_fail = [], [], []

    def one(cik: int):
        try:
            return company_filings(client, cik)
        except Exception as exc:
            sub_fail.append(f"CIK {cik}: {type(exc).__name__}: {redact(str(exc))[:160]}")
            return None

    with ThreadPoolExecutor(max_workers=int(cfg.get("download_threads", 4))) as pool:
        for i, res in enumerate(pool.map(one, ciks), 1):
            if res is not None:
                events.append(res[0])
                infos.append(res[1])
            if i % 50 == 0 or i == len(ciks):
                print(f"  filing lists: {i}/{len(ciks)}", flush=True)
    info = pd.DataFrame(infos)
    issuers = issuers.merge(info, on="cik", how="left") if len(info) else issuers
    ev = pd.concat(events, ignore_index=True) if events else pd.DataFrame()

    # time-zone reading of the acceptance time, checked against EDGAR's filing dates
    bdays = business_days(pd.Timestamp("2005-01-01"), last + pd.Timedelta(days=30))
    match = {}
    for reading in ("eastern", "utc"):
        local = edgar.acceptance_local(ev["acceptance_raw"], reading)
        exp = edgar.expected_filing_date(local, bdays)
        match[reading] = float((exp == ev["filing_date"]).mean())
    reading = max(match, key=match.get)
    if match[reading] < float(cfg.get("acceptance_match_min", 0.95)):
        print(f"acceptance time check failed: {match}; nothing written")
        return 3
    ev["acceptance_local"] = edgar.acceptance_local(ev["acceptance_raw"], reading)
    ev["event_session"] = edgar.first_tradable_session(ev["acceptance_local"], sessions)
    ev = edgar.attribute_to_spells(ev, issuers, "acceptance_local")
    ev = ev.dropna(subset=["event_session"]).sort_values(["symbol", "event_session"])
    # drop a second item 2.02 filing for the same stock within a few sessions (amended or
    # follow-up releases), keeping the first
    spos = pd.Series(range(len(sessions)), index=sessions)
    ev["spos"] = spos.reindex(ev["event_session"]).to_numpy()
    gap = ev.groupby("symbol")["spos"].diff()
    dup = gap.notna() & (gap <= int(cfg.get("duplicate_event_sessions", 3)))
    n_dup = int(dup.sum())
    ev = ev[~dup].drop(columns=["spos"]).reset_index(drop=True)
    earnings_events = ev[
        ["symbol", "cik", "accession", "filing_date", "acceptance_local", "event_session", "items"]
    ].assign(source="sec_submissions_api", fetched_at=pd.Timestamp(fetched_at))

    purchases = edgar.attribute_to_spells(purchases_raw, issuers, "filing_date")
    purchases = purchases[edgar.INSIDER_COLUMNS].assign(source="sec_form345_datasets")

    # coverage
    # member spells clipped to the bar window (spells can start decades before the bars)
    first_bar = pd.Timestamp(bars["session"].min())
    in_window = spells.assign(
        start=spells["start"].clip(lower=first_bar), stop=spells["end"].fillna(last).clip(upper=last)
    )
    in_window = in_window[in_window["stop"] > in_window["start"]]
    member_years = float(((in_window["stop"] - in_window["start"]).dt.days / 365.25).sum())
    q = earnings_events.assign(q=earnings_events["event_session"].dt.to_period("Q"))
    member_q = 0
    for sp in in_window.itertuples(index=False):
        member_q += len(pd.period_range(sp.start, sp.stop, freq="Q"))
    with_event = q.groupby(["symbol", "q"]).ngroups
    hours = ev["acceptance_local"].dt.hour
    qual = purchases[(purchases["value"] >= 25_000) & (purchases["officer"] | purchases["director"])]
    no_events = sorted(set(issuers.loc[issuers["cik"].notna(), "symbol"]) - set(earnings_events["symbol"]))
    report = {
        "base_snapshot": base_manifest["snapshot_id"],
        "window": {"start": str(bars["session"].min().date()), "end": str(last.date())},
        "form345": {"quarters": n_quarters, "failures": f345_fail[:20]},
        "issuer_match": {
            "spells": len(issuers),
            "by_method": issuers["method"].value_counts().to_dict(),
            "low_share_spells": [
                {k: (str(v.date()) if isinstance(v, pd.Timestamp) else v) for k, v in r.items()}
                for r in issuers[issuers["cik_share"] < 0.8][
                    ["symbol", "start", "end", "cik", "cik_share", "form345_filings", "issuer_name"]
                ].to_dict("records")
            ][:60],
            "unmapped_spells": [
                {
                    "symbol": r.symbol,
                    "start": str(r.start.date()),
                    "end": str(r.end.date()) if pd.notna(r.end) else None,
                }
                for r in issuers[issuers["method"] == "unmapped"].itertuples()
            ][:100],
            "companies": len(ciks),
        },
        "submissions": {
            "failures": sub_fail[:30],
            "extra_files": int(info["extra_files"].sum()) if len(info) else 0,
        },
        "acceptance_time_reading": {"used": reading, "filing_date_match": match},
        "earnings_events": {
            "events": len(earnings_events),
            "duplicates_dropped": n_dup,
            "per_member_year": round(len(earnings_events) / member_years, 2) if member_years else None,
            "member_quarters_with_event": round(with_event / member_q, 4) if member_q else None,
            "by_year": earnings_events["event_session"].dt.year.value_counts().sort_index().to_dict(),
            "accepted_before_open_share": round(float((hours < 9).mean()), 3),
            "accepted_after_close_share": round(float((hours >= 16).mean()), 3),
            "mapped_symbols_without_events": no_events[:80],
        },
        "insider_purchases": {
            "filings": len(purchases),
            "by_year": purchases["filing_date"].dt.year.value_counts().sort_index().to_dict(),
            "officer_or_director_25k": len(qual),
            "officer_or_director_25k_by_year": qual["filing_date"]
            .dt.year.value_counts()
            .sort_index()
            .to_dict(),
            "officer_or_director_25k_companies": int(qual["symbol"].nunique()),
            "rule_10b5_1_share_from_2023": round(
                float(purchases.loc[purchases["filing_date"] >= "2023-04-01", "rule_10b5_1"].mean()), 3
            )
            if (purchases["filing_date"] >= "2023-04-01").any()
            else None,
        },
        "terms": TERMS,
    }
    datasets = {k: v for k, v in base.items()}
    datasets.update(
        {
            "issuers": issuers.assign(sic=issuers.get("sic", pd.Series(dtype="string")).astype("string")),
            "earnings_events": earnings_events,
            "insider_purchases": purchases,
        }
    )
    meta = {
        "config": cfg,
        "config_file": config_path,
        "base_snapshot": base_manifest["snapshot_id"],
        "provider": "sec_edgar+" + str(base_manifest.get("provider")),
        "feed_used": base_manifest.get("feed_used"),
        "window": report["window"],
        "fetched_at": fetched_at.isoformat(),
        "terms": TERMS,
        "coverage_summary": {
            "earnings_events": len(earnings_events),
            "member_quarters_with_event": report["earnings_events"]["member_quarters_with_event"],
            "insider_purchase_filings": len(purchases),
            "acceptance_time_reading": reading,
        },
    }
    path = write_snapshot(datasets, meta)
    out = ROOT / "reports" / "h4"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"coverage__{path.name}.json").write_text(json.dumps(report, indent=2, default=str))

    e = report["earnings_events"]
    print(f"\nsnapshot: {path.name}")
    print(
        f"issuer match: {report['issuer_match']['by_method']}; low-share spells "
        f"{len(report['issuer_match']['low_share_spells'])}"
    )
    print(f"acceptance time reading: {reading} (filing-date match {match})")
    print(
        f"earnings events {e['events']} ({e['per_member_year']}/member-year, "
        f"{e['member_quarters_with_event']:.1%} of member-quarters; {n_dup} duplicates dropped)"
    )
    print(
        f"insider purchase filings {len(purchases)}; officer/director >= $25k: {len(qual)} "
        f"in {report['insider_purchases']['officer_or_director_25k_companies']} companies"
    )
    print(f"failures: form345 {len(f345_fail)}, filing lists {len(sub_fail)}")
    print(f"report: reports/h4/coverage__{path.name}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "configs/data/sp500_edgar.yaml"))
