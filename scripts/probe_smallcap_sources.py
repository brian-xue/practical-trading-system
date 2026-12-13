"""H-7 probe: can free data give a point-in-time mid/small-cap universe, with prices?

Checks, with small requests (read-only; nothing is ordered or bought):
1. SEC Form N-PORT-P holdings of IJH (S&P 400), IJR (S&P 600) and IWM (Russell 2000): how
   many filings, from when, and whether holdings carry tickers, CUSIPs and ISINs.
2. iShares' own holdings files for past dates (month ends back to 2016), if served.
3. Alpaca daily bars for a sample of current and removed holdings (survivorship check).

Usage:  python scripts/probe_smallcap_sources.py
Needs SEC_USER_AGENT and Alpaca keys in .env. Writes reports/probe/smallcap__<UTC>.json
(statistics only). Raw files are cached in data/raw/holdings/.
"""

from __future__ import annotations

import json
import os
import random
import sys
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
import requests
from _env import alpaca_keys, load_env, redact

from pts.data.alpaca import fetch_daily_bars, make_client
from pts.data.edgar import SecClient
from pts.data.fund_holdings import (
    BROWSE_URL,
    ETFS,
    MF_TICKERS_URL,
    equity_holdings,
    parse_browse_atom,
    parse_ishares_csv,
    parse_nport,
    series_for_tickers,
)

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "raw" / "holdings"
ISHARES = {
    "IJR": (239774, "ishares-core-sp-smallcap-etf"),
    "IJH": (239763, "ishares-core-sp-midcap-etf"),
    "IWM": (239710, "ishares-russell-2000-etf"),
}
ISHARES_URL = (
    "https://www.ishares.com/us/products/{pid}/{slug}/1467271812596.ajax"
    "?fileType=csv&fileName={t}_holdings&dataType=fund&asOfDate={d}"
)
ISHARES_DATES = ["20160630", "20181231", "20210630", "20240628"]


def nport_filings(sec: SecClient, series: str, form: str = "NPORT-P") -> list[dict]:
    out, start = [], 0
    while True:
        url = BROWSE_URL.format(series=series, form=form, start=start)
        page = parse_browse_atom(sec.get(url).content)
        out += [f for f in page if f["form"] == form]
        if len(page) < 100:
            return out
        start += 100


def probe_nport(sec: SecClient) -> tuple[dict, dict]:
    mf = json.loads(sec.cached_bytes(MF_TICKERS_URL, "company_tickers_mf.json", refresh=True))
    series = series_for_tickers(mf, list(ETFS))
    report, holdings = {}, {}
    for t in ETFS:
        info = {"index": ETFS[t], **series.get(t, {})}
        if t not in series:
            report[t] = {**info, "error": "not in SEC fund ticker list"}
            continue
        try:
            filings = sorted(nport_filings(sec, series[t]["series_id"]), key=lambda f: f["filing_date"])
            info["nport_filings"] = len(filings)
            info["first_filing"] = filings[0]["filing_date"] if filings else None
            info["last_filing"] = filings[-1]["filing_date"] if filings else None
            nq = nport_filings(sec, series[t]["series_id"], "N-Q")
            info["nq_filings"] = len(nq)
            info["nq_first"] = min((f["filing_date"] for f in nq), default=None)
            samples = {}
            for label, f in (("first", filings[0]), ("last", filings[-1])) if filings else ():
                name = f"nport/{t}/{f['accession']}.xml"
                rep, h = parse_nport(sec.cached_bytes(f"{f['folder']}/primary_doc.xml", name))
                eq = equity_holdings(h)
                holdings[(t, label)] = eq
                samples[label] = {
                    "report_date": rep,
                    "filing_date": f["filing_date"],
                    "positions": len(h),
                    "equity_positions": len(eq),
                    "with_ticker": float(eq["ticker"].notna().mean()) if len(eq) else None,
                    "with_cusip": float(eq["cusip"].notna().mean()) if len(eq) else None,
                    "with_isin": float(eq["isin"].notna().mean()) if len(eq) else None,
                }
            info["samples"] = samples
        except Exception as exc:
            info["error"] = redact(f"{type(exc).__name__}: {str(exc)[:300]}")
        report[t] = info
        print(f"N-PORT {t}: {json.dumps(info)[:400]}")
    return report, holdings


def probe_ishares() -> dict:
    out = {}
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0 (personal research script)"})
    for t, (pid, slug) in ISHARES.items():
        for d in ISHARES_DATES:
            key = f"{t}_{d}"
            try:
                r = s.get(ISHARES_URL.format(pid=pid, slug=slug, t=t, d=d), timeout=60)
                r.raise_for_status()
                path = CACHE / "ishares" / f"{key}.csv"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(r.content)
                as_of, rows = parse_ishares_csv(r.content.decode("utf-8", errors="replace"))
                eq = rows[rows.get("Asset Class", pd.Series(dtype=str)) == "Equity"] if len(rows) else rows
                out[key] = {
                    "status": r.status_code,
                    "as_of": as_of,
                    "rows": len(rows),
                    "equity_rows": len(eq),
                }
            except Exception as exc:
                out[key] = {"error": redact(f"{type(exc).__name__}: {str(exc)[:200]}")}
            print(f"iShares {key}: {out[key]}")
    return out


def probe_alpaca(holdings: dict) -> dict:
    keys = alpaca_keys()
    if not keys:
        return {"error": "no Alpaca keys in .env"}
    first = set().union(*(set(h["ticker"].dropna()) for (t, lab), h in holdings.items() if lab == "first"))
    last = set().union(*(set(h["ticker"].dropna()) for (t, lab), h in holdings.items() if lab == "last"))
    removed, current = sorted(first - last), sorted(last)
    rng = random.Random(0)
    sample = {
        "removed": rng.sample(removed, min(40, len(removed))),
        "current": rng.sample(current, min(40, len(current))),
    }
    client = make_client(*keys)
    out = {"removed_total": len(removed), "current_total": len(current)}
    for group, syms in sample.items():
        syms = [s.replace(" ", ".").replace("/", ".") for s in syms]
        if not syms:  # N-PORT holdings carry no tickers; download_smallcap.py maps CUSIPs
            out[group] = {"sampled": 0}
            continue
        bars = fetch_daily_bars(client, syms, date(2016, 1, 1), date.today(), feed="sip")
        got = bars.groupby("symbol")["session"].agg(["min", "max", "size"]) if len(bars) else pd.DataFrame()
        out[group] = {
            "sampled": len(syms),
            "with_bars": len(got),
            "share_with_bars": len(got) / len(syms) if syms else None,
            "median_sessions": float(got["size"].median()) if len(got) else None,
            "missing": sorted(set(syms) - set(got.index))[:40],
        }
        print(f"Alpaca {group}: {out[group]}")
    return out


def main() -> int:
    load_env()
    ua = os.getenv("SEC_USER_AGENT", "")
    sec = SecClient(ua, CACHE)
    nport, holdings = probe_nport(sec)
    ishares = probe_ishares()
    alp = probe_alpaca(holdings) if holdings else {"error": "no N-PORT holdings to sample"}
    report = {
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "nport": nport,
        "ishares": ishares,
        "alpaca": alp,
    }
    out = ROOT / "reports" / "probe" / f"smallcap__{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str) + "\n")
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
