"""Probe the free data sources Stage 1 relies on, with tiny requests, and record what
was reachable, how much history came back and what the terms say.

Usage (from the repo root):  python scripts/probe_sources.py
Writes reports/probe/<UTC timestamp>.json (small, committed; secrets redacted) and prints
a summary table. Read-only; it places
no orders and downloads only a few rows per source.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _env import alpaca_keys, load_env, redact

TERMS = {
    "alpaca_bars": "Alpaca Market Data terms; Basic plan: history since 2016, latest 15 min "
    "restricted, 200 calls/min. For your own use; no redistribution.",
    "ken_french": "Free academic data library (Kenneth R. French). Cite the source.",
    "fred": "FRED series terms vary by series; most U.S. government series are public domain.",
    "sec_edgar": "Public. Fair access: <=10 requests/s and a User-Agent with name and email.",
    "cboe_vix": "Cboe public index history; Cboe site terms (personal, non-commercial use).",
}


def probe(name: str, fn) -> dict:
    t0 = time.time()
    try:
        info = fn()
        info.update(reachable=True)
    except Exception as exc:  # report, never crash the probe
        info = {"reachable": False, "error": redact(f"{type(exc).__name__}: {str(exc)[:300]}")}
    info["seconds"] = round(time.time() - t0, 2)
    info["terms"] = TERMS.get(name, "")
    return info


def alpaca_probe(feed: str) -> dict:
    keys = alpaca_keys()
    if keys is None:
        raise RuntimeError("ALPACA_API_KEY_ID / ALPACA_API_SECRET_KEY not set in .env")
    from pts.data.alpaca import fetch_daily_bars, make_client

    client = make_client(*keys)
    end = date.today() - timedelta(days=1)
    recent = fetch_daily_bars(client, ["SPY"], end - timedelta(days=10), end, feed=feed)
    early = fetch_daily_bars(client, ["SPY"], date(2010, 1, 1), date(2016, 3, 1), feed=feed)
    return {
        "recent_rows": len(recent),
        "recent_last_session": str(recent["session"].max().date()) if len(recent) else None,
        "earliest_session_returned": str(early["session"].min().date()) if len(early) else None,
    }


def kf_probe() -> dict:
    from pts.data.free_sources import fetch_ff3_daily

    df = fetch_ff3_daily()
    return {
        "rows": len(df),
        "first": str(df.session.min().date()),
        "last": str(df.session.max().date()),
    }


def fred_probe() -> dict:
    from pts.data.free_sources import fetch_fred_series

    df = fetch_fred_series("DTB3").dropna()
    return {
        "series": "DTB3",
        "rows": len(df),
        "first": str(df.date.min().date()),
        "last": str(df.date.max().date()),
    }


def sec_probe() -> dict:
    from pts.data.free_sources import fetch_sec_tickers

    ua = os.getenv("SEC_USER_AGENT", "")
    df = fetch_sec_tickers(ua)
    return {"companies": len(df), "has_AAPL": bool((df.get("ticker") == "AAPL").any())}


def vix_probe() -> dict:
    import io

    import pandas as pd
    import requests

    url = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    return {"rows": len(df), "first": str(df.iloc[0, 0]), "last": str(df.iloc[-1, 0])}


def main() -> int:
    load_env()
    report = {
        "probed_at": datetime.now(UTC).isoformat(),
        "host": "local machine",
        "sources": {
            "alpaca_bars_sip": probe("alpaca_bars", lambda: alpaca_probe("sip")),
            "alpaca_bars_iex": probe("alpaca_bars", lambda: alpaca_probe("iex")),
            "ken_french_ff3_daily": probe("ken_french", kf_probe),
            "fred_dtb3": probe("fred", fred_probe),
            "sec_edgar_tickers": probe("sec_edgar", sec_probe),
            "cboe_vix_history": probe("cboe_vix", vix_probe),
        },
    }
    out = Path("reports/probe")
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    path.write_text(json.dumps(report, indent=2))
    for name, info in report["sources"].items():
        status = "OK  " if info["reachable"] else "FAIL"
        detail = {k: v for k, v in info.items() if k not in ("terms", "reachable")}
        print(f"{status} {name:24s} {detail}")
    print(f"\nreport: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
