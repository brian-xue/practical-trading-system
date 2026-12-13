"""Fund holdings as a point-in-time stock universe (H-7 probe): ETF holdings reported to the
SEC on Form N-PORT-P (public for each fiscal quarter's last month since late 2019), and
iShares' own holdings files. Pure parsing here; network calls live in the scripts.

Index ETFs hold (nearly) every index member, so their reported holdings on a date are a
free record of index membership on that date: IJH (S&P MidCap 400), IJR (S&P SmallCap 600),
IWM (Russell 2000).
"""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET

import pandas as pd

ETFS = {"IJH": "S&P MidCap 400", "IJR": "S&P SmallCap 600", "IWM": "Russell 2000"}
MF_TICKERS_URL = "https://www.sec.gov/files/company_tickers_mf.json"
BROWSE_URL = (
    "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={series}&type={form}"
    "&dateb=&owner=include&start={start}&count=100&output=atom"
)
ATOM = "{http://www.w3.org/2005/Atom}"


def series_for_tickers(mf: dict, tickers: list[str]) -> dict[str, dict]:
    """company_tickers_mf.json -> {ticker: {cik, series_id, class_id}}."""
    fields = mf["fields"]
    out = {}
    for row in mf["data"]:
        rec = dict(zip(fields, row, strict=False))
        t = str(rec.get("symbol", "")).upper()
        if t in tickers:
            out[t] = {"cik": int(rec["cik"]), "series_id": rec["seriesId"], "class_id": rec["classId"]}
    return out


def parse_browse_atom(content: bytes) -> list[dict]:
    """EDGAR browse-edgar Atom feed -> filings (accession, form, filing date, index URL)."""
    root = ET.fromstring(content)
    out = []
    for entry in root.iter(f"{ATOM}entry"):
        c = entry.find(f"{ATOM}content")
        if c is None:
            continue
        get = {child.tag.replace(ATOM, ""): (child.text or "").strip() for child in c}
        href = get.get("filing-href", "")
        if not re.match(r"https://www\.sec\.gov/Archives/edgar/data/\d+/\d+/", href):
            continue  # only EDGAR's own archive paths
        out.append(
            {
                "accession": get.get("accession-number", ""),
                "form": get.get("filing-type", ""),
                "filing_date": get.get("filing-date", ""),
                "index_url": href,
                "folder": href.rsplit("/", 1)[0],
            }
        )
    return out


def _strip(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_nport(content: bytes) -> tuple[str | None, pd.DataFrame]:
    """N-PORT-P primary_doc.xml -> (report period date, holdings frame)."""
    root = ET.fromstring(content)
    for el in root.iter():
        el.tag = _strip(el.tag)
    rep = root.find(".//genInfo/repPdDate")
    rows = []
    for inv in root.iter("invstOrSec"):
        ids = inv.find("identifiers")
        isin = ticker = None
        if ids is not None:
            i, t = ids.find("isin"), ids.find("ticker")
            isin = i.get("value") if i is not None else None
            ticker = t.get("value") if t is not None else None

        def txt(name: str, node=inv) -> str | None:
            x = node.find(name)
            return x.text.strip() if x is not None and x.text else None

        rows.append(
            {
                "name": txt("name"),
                "title": txt("title"),
                "lei": txt("lei"),
                "cusip": txt("cusip"),
                "isin": isin,
                "ticker": ticker,
                "balance": pd.to_numeric(txt("balance"), errors="coerce"),
                "units": txt("units"),
                "value_usd": pd.to_numeric(txt("valUSD"), errors="coerce"),
                "pct": pd.to_numeric(txt("pctVal"), errors="coerce"),
                "asset_cat": txt("assetCat"),
                "country": txt("invCountry"),
            }
        )
    return (rep.text.strip() if rep is not None and rep.text else None), pd.DataFrame(rows)


def equity_holdings(h: pd.DataFrame) -> pd.DataFrame:
    """Common stock positions (drops cash, futures, money funds)."""
    if h.empty:
        return h
    return h[(h["asset_cat"] == "EC") & (h["value_usd"].fillna(0) > 0)]


def parse_ishares_csv(text: str) -> tuple[str | None, pd.DataFrame]:
    """iShares holdings CSV: a few lines of fund details, then a table starting 'Ticker,'."""
    lines = text.lstrip("﻿").splitlines()
    as_of = None
    for line in lines[:15]:
        m = re.match(r'"?Fund Holdings as of"?,\s*"?([^"]+)"?', line)
        if m:
            as_of = m.group(1).strip()
    start = next((i for i, line in enumerate(lines) if line.startswith("Ticker,")), None)
    if start is None:
        return as_of, pd.DataFrame()
    body = []
    for line in lines[start:]:
        if not line.strip() or line.startswith("\xa0") or line.startswith('"The content'):
            break
        body.append(line)
    return as_of, pd.read_csv(io.StringIO("\n".join(body)))
