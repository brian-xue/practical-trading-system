"""Feasibility probe for a longer large-cap history (S&P 500, 2008-2016).

Reads no prices. It measures whether the free sources we already use could give a
point-in-time S&P 500 stock panel for 2008-2016, a period no Stage 1 or Stage 2 test has
inspected at stock level:
- membership spells from the fja05680/sp500 change file (already used for 2016+);
- whether each spell's ticker is listed in Tiingo's public supported-tickers file with dates
  that cover the spell, and how many tickers are reused (one symbol, several listings);
- how many of those symbols already have a CIK in the XBRL CIK map (fundamentals from 2009);
- how many Tiingo requests a full download would need, against the free-tier limits that Brian
  confirms on his account page (the numbers below are inputs, not facts we measured).
Writes reports/s2_review/history_probe.json.

Usage:  python scripts/history_probe.py [--per-month-symbols 500] [--per-day-requests 1000]
"""

from __future__ import annotations

import argparse
import io
import json
import math
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
import requests

from pts.data import membership
from pts.data.store import load_snapshot, resolve_snapshot

ROOT = Path(__file__).resolve().parents[1]
TIINGO_TICKERS = "https://apimedia.tiingo.com/docs/tiingo/daily/supported_tickers.zip"
START, END = pd.Timestamp("2008-01-01"), pd.Timestamp("2016-12-31")
UA = {"User-Agent": "practical-trading-system research (personal use)"}


def tiingo_table(raw: bytes) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        t = pd.read_csv(z.open(name))
    t = t[t["assetType"].fillna("").str.lower().eq("stock")].copy()
    t["symbol"] = t["ticker"].astype(str).map(membership.normalise_ticker)
    t["startDate"] = pd.to_datetime(t["startDate"], errors="coerce")
    t["endDate"] = pd.to_datetime(t["endDate"], errors="coerce")
    return t


def coverage(spells: pd.DataFrame, tt: pd.DataFrame, tol_days: int = 7) -> pd.DataFrame:
    """Per spell inside START..END: listed (symbol present), covered (some listing spans the
    clipped spell within ``tol_days``), reused (symbol has several listings)."""
    s = spells.copy()
    s["a"] = s["start"].clip(lower=START)
    s["b"] = s["end"].fillna(END + pd.Timedelta(days=1)).clip(upper=END)
    s = s[s["a"] < s["b"]]
    by = {k: g for k, g in tt.groupby("symbol")}
    tol = pd.Timedelta(days=tol_days)
    out = []
    for r in s.itertuples():
        g = by.get(r.symbol)
        listed = g is not None
        covered = bool(listed and ((g["startDate"] <= r.a + tol) & (g["endDate"] >= r.b - tol)).any())
        out.append((r.symbol, r.a, r.b, listed, covered, bool(listed and len(g) > 1)))
    return pd.DataFrame(out, columns=["symbol", "a", "b", "listed", "covered", "reused"])


def summarise(cov: pd.DataFrame, cik_symbols: set[str], per_month: int, per_day: int) -> dict:
    days = (cov["b"] - cov["a"]).dt.days
    syms = cov["symbol"].nunique()
    return {
        "window": [str(START.date()), str(END.date())],
        "spells": len(cov),
        "symbols": syms,
        "listed_share_of_spells": float(cov["listed"].mean()),
        "covered_share_of_spells": float(cov["covered"].mean()),
        "covered_share_of_member_days": float((days * cov["covered"]).sum() / days.sum()),
        "reused_symbol_share": float(cov.groupby("symbol")["reused"].any().mean()),
        "symbols_with_cik_in_current_map": float(cov["symbol"].drop_duplicates().isin(cik_symbols).mean()),
        "uncovered_examples": cov.loc[~cov["covered"], "symbol"].drop_duplicates().head(25).tolist(),
        "download_estimate": {
            "requests": syms,
            "months_at_symbol_limit": math.ceil(syms / per_month) if per_month else None,
            "days_at_request_limit": math.ceil(syms / per_day) if per_day else None,
            "limits_assumed": {"symbols_per_month": per_month, "requests_per_day": per_day},
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-month-symbols", type=int, default=500)
    ap.add_argument("--per-day-requests", type=int, default=1000)
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    a = ap.parse_args(argv)
    changes = membership.parse_changes_csv(requests.get(membership.FJA05680_URL, headers=UA, timeout=60).text)
    spells = membership.intervals(changes, start=START)
    tt = tiingo_table(requests.get(TIINGO_TICKERS, headers=UA, timeout=120).content)
    try:
        _, facts = load_snapshot(resolve_snapshot(a.facts_snapshot))
        cik_symbols = set(facts["xbrl_cik_map"]["symbol"].map(membership.normalise_ticker))
    except (FileNotFoundError, KeyError, ValueError):
        cik_symbols = set()
    cov = coverage(spells, tt)
    rep = summarise(cov, cik_symbols, a.per_month_symbols, a.per_day_requests)
    print(json.dumps(rep, indent=1))
    path = ROOT / "reports/s2_review/history_probe.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rep, indent=1))
    print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
