"""H-7 data: a point-in-time mid/small-cap universe from ETF holdings filed with the SEC,
daily bars for every stock in it, and a coverage report.

Steps (read-only; nothing is ordered or bought):
1. SEC Form N-PORT-P holdings of each fund in the config, every quarter since Sep 2019.
2. CUSIP -> ticker: SEC fails-to-deliver files (the ticker used near each report date),
   then OpenFIGI for CUSIPs with no fails, plus a sample of both to measure agreement.
3. Membership spells per fund (held on a report date = member until the next one).
4. Alpaca daily bars for every stock, asked under its last ticker as of its last report date
   (so delisted and renamed stocks are found), plus the ETFs as benchmarks.
5. Checks: member-day coverage, removed-stock coverage, and a replication test: each fund's
   holdings, weighted as reported and held for the quarter, against the fund's own return.

Usage:  python scripts/download_smallcap.py [configs/data/smallcap_daily.yaml]
Needs SEC_USER_AGENT and Alpaca keys in .env; OPENFIGI_API_KEY is optional (10x faster).
Writes a snapshot under data/snapshots/ (never committed) and
reports/h7/coverage__<snapshot>.json (statistics only). Raw files cache in data/raw/holdings/.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import itertools

import numpy as np
import pandas as pd
import requests
from _env import alpaca_keys, load_env, read_yaml, redact

from pts.data.alpaca import bars_frame, fetch_daily_bars, make_client
from pts.data.checks import expected_sessions
from pts.data.coverage import member_day_coverage, spell_coverage, splice_suspects
from pts.data.edgar import SecClient
from pts.data.free_sources import fetch_ff3_daily, fetch_ff_momentum_daily
from pts.data.fund_holdings import (
    BROWSE_URL,
    ETFS,
    FTD_URL,
    MF_TICKERS_URL,
    OPENFIGI_URL,
    assign_entities,
    equity_holdings,
    ftd_files_near,
    map_from_ftd,
    openfigi_jobs,
    parse_browse_atom,
    parse_ftd,
    parse_nport,
    parse_openfigi,
    series_for_tickers,
    snapshots_to_spells,
)
from pts.data.store import write_snapshot

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "raw" / "holdings"


def nport_filings(sec: SecClient, series: str, form: str = "NPORT-P") -> list[dict]:
    out, start = [], 0
    while True:
        page = parse_browse_atom(sec.get(BROWSE_URL.format(series=series, form=form, start=start)).content)
        out += [f for f in page if f["form"] == form]
        if len(page) < 100:
            return out
        start += 100


def fetch_holdings(sec: SecClient, funds: list[str]) -> tuple[pd.DataFrame, dict]:
    mf = json.loads(sec.cached_bytes(MF_TICKERS_URL, "company_tickers_mf.json", refresh=True))
    series = series_for_tickers(mf, funds)
    frames, meta = [], {}
    for t in funds:
        if t not in series:
            raise SystemExit(f"{t} not found in the SEC fund ticker list")
        filings = sorted(nport_filings(sec, series[t]["series_id"]), key=lambda f: f["filing_date"])
        by_date: dict[str, pd.DataFrame] = {}
        for f in filings:  # later filings (amendments are separate forms) replace earlier ones
            rep, h = parse_nport(
                sec.cached_bytes(f"{f['folder']}/primary_doc.xml", f"nport/{t}/{f['accession']}.xml")
            )
            if rep:
                by_date[rep] = equity_holdings(h).assign(fund=t, report_date=pd.Timestamp(rep))
        frames += list(by_date.values())
        meta[t] = {
            "index": ETFS.get(t),
            "series_id": series[t]["series_id"],
            "filings": len(filings),
            "report_dates": len(by_date),
            "first_report": min(by_date, default=None),
            "last_report": max(by_date, default=None),
        }
        print(
            f"  {t}: {len(by_date)} quarterly holdings, {meta[t]['first_report']} .. {meta[t]['last_report']}"
        )
    h = pd.concat(frames, ignore_index=True)
    h["cusip"] = h["cusip"].str.upper().str.strip()
    h = h[h["cusip"].str.fullmatch(r"[0-9A-Z]{9}", na=False)]
    return h, meta


def fetch_ftd(sec: SecClient, dates: list[pd.Timestamp], window: int) -> tuple[pd.DataFrame, list[str]]:
    frames, missing = [], []
    for ym, half in ftd_files_near(dates, window):
        if pd.Timestamp(f"{ym}01") > pd.Timestamp.today():
            continue
        try:
            frames.append(
                parse_ftd(sec.cached_bytes(FTD_URL.format(ym=ym, half=half), f"ftd/cnsfails{ym}{half}.zip"))
            )
        except Exception as exc:  # not yet published, or moved
            missing.append(f"{ym}{half}: {type(exc).__name__}")
    return pd.concat(frames, ignore_index=True), missing


def openfigi_map(cusips: list[str]) -> pd.DataFrame:
    """CUSIP -> ticker via OpenFIGI, cached per CUSIP. Without a key: 10 per request, 25/min."""
    path = CACHE / "openfigi.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    todo = [c for c in cusips if c not in cache]
    key = os.getenv("OPENFIGI_API_KEY", "")
    size, pause = (100, 0.3) if key else (10, 2.6)
    headers = {"Content-Type": "application/json", **({"X-OPENFIGI-APIKEY": key} if key else {})}
    print(f"  OpenFIGI: {len(todo)} CUSIPs to look up ({'with' if key else 'without'} a key)")
    for i in range(0, len(todo), size):
        batch = todo[i : i + size]
        for attempt in range(6):
            r = requests.post(OPENFIGI_URL, json=openfigi_jobs(batch), headers=headers, timeout=60)
            if r.status_code == 429:
                time.sleep(15 * (attempt + 1))
                continue
            r.raise_for_status()
            break
        else:
            raise RuntimeError("OpenFIGI kept rate-limiting; try again later or add a free key")
        for c, res in zip(batch, r.json(), strict=True):
            cache[c] = res
        if (i // size) % 20 == 0:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(cache))
            print(f"    {min(i + size, len(todo))}/{len(todo)}", flush=True)
        time.sleep(pause)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache))
    return parse_openfigi(cusips, [cache[c] for c in cusips])


def fetch_bars(cfg: dict, requests_: pd.DataFrame, start: date, end: date, fetched_at: datetime):
    """requests_: key, symbol, asof. Grouped by asof date; bars come back under ``key``."""
    client = make_client(*alpaca_keys())
    feed, adj = cfg["alpaca"].get("feed", "sip"), cfg["alpaca"].get("adjustment", "all")
    n = int(cfg["alpaca"].get("batch_size", 50))
    failed: list[str] = []

    def get(batch: list[str], asof: date | None) -> list[pd.DataFrame]:
        try:
            return [
                fetch_daily_bars(
                    client, batch, start, end, feed=feed, adjustment=adj, fetched_at=fetched_at, asof=asof
                )
            ]
        except Exception as exc:
            if len(batch) == 1:
                failed.append(redact(f"{batch[0]}@{asof}: {type(exc).__name__}: {str(exc)[:120]}"))
                return []
            mid = len(batch) // 2
            return get(batch[:mid], asof) + get(batch[mid:], asof)

    frames, done = [], 0
    for asof, g in requests_.groupby("asof", dropna=False):
        asof_d = None if pd.isna(asof) else pd.Timestamp(asof).date()
        to_key = dict(zip(g["symbol"], g["key"], strict=True))
        syms = sorted(to_key)
        for i in range(0, len(syms), n):
            for f in get(syms[i : i + n], asof_d):
                frames.append(f.assign(symbol=f["symbol"].map(to_key)))
        done += len(syms)
        print(f"  bars: {done}/{len(requests_)} stocks", flush=True)
    rows = [r for f in frames for r in f.to_dict("records")]
    return bars_frame(rows), failed


def replication(h: pd.DataFrame, close: pd.DataFrame, fund: str, sessions: pd.DatetimeIndex) -> dict:
    """Holdings on each report date, weighted by reported value and held to the next report,
    against the fund's own price return. Stocks whose bars stop mid-quarter are held at their
    last price (delisting proceeds not modelled), so a big gap flags missing or wrong prices."""
    dates = sorted(h.loc[h["fund"] == fund, "report_date"].unique())
    rows = []
    for d0, d1 in itertools.pairwise(dates):
        s0, s1 = sessions[sessions <= d0], sessions[sessions <= d1]
        if not len(s0) or not len(s1) or fund not in close:
            continue
        s0, s1 = s0[-1], s1[-1]
        q = h[(h["fund"] == fund) & (h["report_date"] == d0)]
        w_all = q["value_usd"].sum()
        q = q.dropna(subset=["key"])
        q = q[q["key"].isin(close.columns)]
        p0 = close.loc[s0, q["key"]].to_numpy()
        p1 = close.loc[:s1, q["key"]].ffill().iloc[-1].to_numpy()
        ok = np.isfinite(p0) & np.isfinite(p1) & (p0 > 0)
        w = q["value_usd"].to_numpy()[ok]
        rows.append(
            {
                "start": str(d0.date()),
                "end": str(d1.date()),
                "weight_mapped": float(q["value_usd"].sum() / w_all),
                "weight_priced": float(w.sum() / w_all),
                "replica": float((w * (p1[ok] / p0[ok] - 1)).sum() / w.sum()) if w.sum() else None,
                "fund": float(close.loc[s1, fund] / close.loc[s0, fund] - 1),
            }
        )
    df = pd.DataFrame(rows)
    if df.empty:
        return {"quarters": 0}
    gap = df["replica"] - df["fund"]
    return {
        "quarters": len(df),
        "mean_gap": round(float(gap.mean()), 4),
        "mean_abs_gap": round(float(gap.abs().mean()), 4),
        "max_abs_gap": round(float(gap.abs().max()), 4),
        "corr": round(float(df["replica"].corr(df["fund"])), 4),
        "min_weight_priced": round(float(df["weight_priced"].min()), 4),
        "by_quarter": df.round(4).to_dict("records"),
    }


def main(config_path: str) -> int:
    load_env()
    if alpaca_keys() is None:
        print("Set ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY in .env (paper account keys).")
        return 2
    cfg = read_yaml(config_path)
    funds, primary = list(cfg["funds"]), cfg["primary"]
    start = date.fromisoformat(cfg["start"])
    today = pd.Timestamp(date.today())
    all_sessions = expected_sessions(pd.Timestamp(start), today)
    end = date.fromisoformat(cfg["end"]) if cfg.get("end") else all_sessions[all_sessions < today][-1].date()
    sessions = expected_sessions(pd.Timestamp(start), pd.Timestamp(end), cfg.get("calendar", "XNYS"))
    fetched_at = datetime.now(UTC)
    sec = SecClient(os.getenv("SEC_USER_AGENT", ""), CACHE)

    print("1/5 fund holdings (SEC N-PORT) ...")
    h, fund_meta = fetch_holdings(sec, funds)
    dates = sorted(h["report_date"].unique())

    print("2/5 tickers (SEC fails-to-deliver, OpenFIGI) ...")
    window = int(cfg.get("ftd_window_days", 45))
    ftd, ftd_missing = fetch_ftd(sec, dates, window)
    by_ftd = map_from_ftd(h, ftd, window).assign(map_source="ftd")
    keys = h[["report_date", "cusip"]].drop_duplicates()
    unmapped = sorted(set(keys["cusip"]) - set(by_ftd["cusip"]))
    rng = np.random.default_rng(0)
    ftd_cusips = sorted(set(by_ftd["cusip"]))
    sample = sorted(
        rng.choice(
            ftd_cusips, min(int(cfg["openfigi"].get("check_sample", 300)), len(ftd_cusips)), replace=False
        )
    )
    figi = openfigi_map(sorted(set(unmapped) | set(sample)))
    figi_rows = (
        keys[keys["cusip"].isin(unmapped)]
        .merge(figi[["cusip", "symbol"]], on="cusip")
        .assign(map_source="openfigi")
    )
    mapped = pd.concat([by_ftd, figi_rows], ignore_index=True)
    last_ftd = by_ftd.sort_values("report_date").groupby("cusip").tail(1).set_index("cusip")["symbol"]
    chk = figi[figi["cusip"].isin(sample)].set_index("cusip")["symbol"]
    agree = float((chk == last_ftd.reindex(chk.index)).mean()) if len(chk) else None

    ents = assign_entities(mapped[["report_date", "cusip", "symbol"]])
    h = h.merge(ents[["cusip", "key"]], on="cusip", how="left")
    h = h.merge(mapped[["report_date", "cusip", "map_source"]], on=["report_date", "cusip"], how="left")
    h.loc[h["key"].notna() & h["map_source"].isna(), "map_source"] = "ftd_other_date"

    print("3/5 membership spells ...")
    spells = {}
    for t in funds:
        q = h[(h["fund"] == t) & h["key"].notna()]
        spells[t] = snapshots_to_spells(
            q[["report_date", "key"]], sorted(h.loc[h["fund"] == t, "report_date"].unique())
        )
        spells[t] = spells[t].assign(source=f"nport_{t.lower()}")

    print("4/5 bars (Alpaca) ...")
    req = ents.drop_duplicates("key")[["key", "symbol", "asof"]]
    extra = [s for s in cfg.get("extra_symbols", []) if s not in set(req["key"])]
    req = pd.concat([req, pd.DataFrame({"key": extra, "symbol": extra, "asof": pd.NaT})], ignore_index=True)
    bars, failed = fetch_bars(cfg, req, start, end, fetched_at)

    print("5/5 checks ...")
    close = bars.pivot(index="session", columns="symbol", values="close").reindex(sessions)
    report_funds = {}
    for t in funds:
        sp = spells[t]
        cov = spell_coverage(bars, sp, sessions)
        by_year = member_day_coverage(bars, sp, sessions)
        left = cov[cov["left_index"]]
        hw = h[h["fund"] == t]
        tot = hw["value_usd"].sum()
        report_funds[t] = {
            **fund_meta[t],
            "holdings_rows": len(hw),
            "median_names_per_report": int(hw.groupby("report_date").size().median()),
            "weight_mapped_to_ticker": round(float(hw.loc[hw["key"].notna(), "value_usd"].sum() / tot), 4),
            "weight_by_source": {
                k: round(float(v / tot), 4) for k, v in hw.groupby("map_source")["value_usd"].sum().items()
            },
            "spells": len(sp),
            "stocks": int(sp["symbol"].nunique()),
            "member_day_coverage": round(float(cov["covered"].sum() / cov["expected"].sum()), 4)
            if len(cov)
            else None,
            "member_day_coverage_by_year": {str(k): round(float(v), 4) for k, v in by_year.items()},
            "left_index_spells": len(left),
            "left_index_member_day_coverage": round(float(left["covered"].sum() / left["expected"].sum()), 4)
            if len(left)
            else None,
            "spells_with_no_bars": int((cov["covered"] == 0).sum()) if len(cov) else None,
            "no_bar_examples": sorted(cov.loc[cov["covered"] == 0, "symbol"])[:40] if len(cov) else [],
            "replication": replication(h, close, t, sessions),
        }
    in_universe = sorted(set().union(*(set(s["symbol"]) for s in spells.values())))
    splices = splice_suspects(bars[bars["symbol"].isin(in_universe)], sessions=sessions)

    datasets = {"bars": bars, "membership": spells[primary]}
    for t in funds:
        datasets[f"membership_{t.lower()}"] = spells[t]
    datasets["holdings"] = h[
        ["report_date", "fund", "cusip", "key", "map_source", "value_usd", "pct", "name"]
    ].reset_index(drop=True)
    if cfg.get("factors", {}).get("ken_french_ff3_daily"):
        ff = fetch_ff3_daily()
        datasets["factors"] = ff[(ff.session >= pd.Timestamp(start)) & (ff.session <= pd.Timestamp(end))]
    if cfg.get("factors", {}).get("ken_french_momentum_daily"):
        mom = fetch_ff_momentum_daily()
        datasets["momentum_factor"] = mom[
            (mom.session >= pd.Timestamp(start)) & (mom.session <= pd.Timestamp(end))
        ]

    report = {
        "window": {"start": str(start), "end": str(end)},
        "report_dates": [str(pd.Timestamp(d).date()) for d in dates],
        "tickers": {
            "cusips": int(keys["cusip"].nunique()),
            "mapped_by_ftd": len(ftd_cusips),
            "mapped_by_openfigi": int(figi_rows["cusip"].nunique()),
            "unmapped": sorted(set(keys["cusip"]) - set(mapped["cusip"]))[:60],
            "unmapped_count": len(set(keys["cusip"]) - set(mapped["cusip"])),
            "openfigi_vs_ftd_agreement": round(agree, 4) if agree is not None else None,
            "openfigi_vs_ftd_sample": len(chk),
            "ftd_files_missing": ftd_missing,
            "price_keys": len(req),
            "reused_ticker_keys": int(ents["key"].str.contains("~").sum()),
        },
        "funds": report_funds,
        "splice_suspects": len(splices),
        "splice_examples": [
            {
                "symbol": r["symbol"],
                "session": str(r["session"].date()),
                "kind": r["kind"],
                "value": round(r["value"], 3),
            }
            for r in splices.head(60).to_dict("records")
        ],
        "fetch_failures": failed[:50],
        "fetch_failure_count": len(failed),
        "terms": "SEC filings and fails data: public. OpenFIGI identifiers: public domain. Alpaca market "
        "data: personal use, no redistribution. Bars and holdings stay in data/ (gitignored).",
    }
    meta = {
        "config": cfg,
        "config_file": config_path,
        "provider": "alpaca",
        "window": report["window"],
        "fetched_at": fetched_at.isoformat(),
        "coverage_summary": {
            t: {k: report_funds[t][k] for k in ("member_day_coverage", "weight_mapped_to_ticker")}
            for t in funds
        },
    }
    path = write_snapshot(datasets, meta)
    out = ROOT / "reports" / "h7"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"coverage__{path.name}.json").write_text(json.dumps(report, indent=2, default=str))

    print(f"\nsnapshot: {path.name}  ({len(bars)} bar rows, {len(req)} stocks and ETFs)")
    tk = report["tickers"]
    print(
        f"tickers: {tk['cusips']} CUSIPs, fails {tk['mapped_by_ftd']}, OpenFIGI {tk['mapped_by_openfigi']}, "
        f"unmapped {tk['unmapped_count']}; OpenFIGI agrees with fails on {tk['openfigi_vs_ftd_agreement']} "
        f"of {tk['openfigi_vs_ftd_sample']}"
    )
    for t, r in report_funds.items():
        rep = r["replication"]
        print(
            f"{t}: {r['median_names_per_report']} names/quarter, "
            f"weight mapped {r['weight_mapped_to_ticker']:.1%}, "
            f"member-day coverage {r['member_day_coverage']:.1%}, "
            f"removed stocks {r['left_index_member_day_coverage']}, "
            f"replication {rep.get('quarters')} quarters: mean gap {rep.get('mean_gap')}, "
            f"mean |gap| {rep.get('mean_abs_gap')}, corr {rep.get('corr')}"
        )
    print(f"splice suspects {len(splices)}; fetch failures {len(failed)}")
    print(f"report: reports/h7/coverage__{path.name}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "configs/data/smallcap_daily.yaml"))
