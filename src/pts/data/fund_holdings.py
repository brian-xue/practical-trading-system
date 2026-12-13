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
import zipfile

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


# ---------------------------------------------------------------------------------------
# H-7 universe: N-PORT holdings carry CUSIPs, not tickers. Tickers come from two free
# sources: SEC fails-to-deliver files (CUSIP, ticker and date together, so the ticker in use
# on that date) and OpenFIGI (CUSIP -> latest ticker; fallback for names with no fails).
# ---------------------------------------------------------------------------------------

FTD_URL = "https://www.sec.gov/files/data/fails-deliver-data/cnsfails{ym}{half}.zip"
OPENFIGI_URL = "https://api.openfigi.com/v3/mapping"


def normalize_symbol(t: str | None) -> str | None:
    """Exchange share-class spellings to Alpaca's: 'BRK/B', 'BRK B', 'BRK-B' -> 'BRK.B'."""
    if t is None or (isinstance(t, float) and pd.isna(t)):
        return None
    t = re.sub(r"[/\s\-]+", ".", str(t).strip().upper()).strip(".")
    return t or None


def ftd_files_near(dates: list[pd.Timestamp], window_days: int = 45) -> list[tuple[str, str]]:
    """Half-month fails files ((yyyymm, 'a'|'b')) overlapping +-window around each date."""
    out = set()
    for d in dates:
        for day in pd.date_range(d - pd.Timedelta(days=window_days), d + pd.Timedelta(days=window_days)):
            out.add((f"{day:%Y%m}", "a" if day.day <= 15 else "b"))
    return sorted(out)


def parse_ftd(content: bytes) -> pd.DataFrame:
    """One cnsfails zip -> settlement_date, cusip, symbol, price. Pipe-delimited, with a
    header row and sometimes a trailing note line."""
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        name = next(n for n in z.namelist() if not n.endswith("/"))
        text = z.read(name).decode("latin-1")
    rows = []
    for line in text.splitlines():
        parts = line.split("|")
        if len(parts) < 6 or not parts[0].strip().isdigit():
            continue  # header, notes
        rows.append(
            {
                "settlement_date": pd.to_datetime(parts[0].strip(), format="%Y%m%d", errors="coerce"),
                "cusip": parts[1].strip().upper(),
                "symbol": normalize_symbol(parts[2]),
                "price": pd.to_numeric(parts[5].strip(), errors="coerce"),
            }
        )
    df = pd.DataFrame(rows, columns=["settlement_date", "cusip", "symbol", "price"])
    return df.dropna(subset=["settlement_date", "symbol"])


def map_from_ftd(holdings: pd.DataFrame, ftd: pd.DataFrame, window_days: int = 45) -> pd.DataFrame:
    """For each (report_date, cusip) the ticker on the fails row nearest that date, within
    the window. Returns report_date, cusip, symbol, ftd_days (distance in days)."""
    keys = holdings[["report_date", "cusip"]].drop_duplicates()
    m = keys.merge(ftd[["cusip", "settlement_date", "symbol"]], on="cusip", how="inner")
    m["ftd_days"] = (m["settlement_date"] - m["report_date"]).dt.days.abs()
    m = m[m["ftd_days"] <= window_days].sort_values(["report_date", "cusip", "ftd_days", "settlement_date"])
    return m.drop_duplicates(["report_date", "cusip"])[["report_date", "cusip", "symbol", "ftd_days"]]


def openfigi_jobs(cusips: list[str]) -> list[dict]:
    """OpenFIGI mapping jobs: US listings, including delisted ('unlisted') equities."""
    return [
        {"idType": "ID_CUSIP", "idValue": c, "exchCode": "US", "includeUnlistedEquities": True}
        for c in cusips
    ]


def parse_openfigi(cusips: list[str], response: list[dict]) -> pd.DataFrame:
    """One OpenFIGI response (same order as the jobs) -> cusip, symbol, figi, security_type,
    name. Prefers a common-stock-like row when a CUSIP maps to several."""
    pref = ("Common Stock", "REIT", "ADR", "Ltd Part", "MLP", "Tracking Stk", "Dutch Cert")
    rows = []
    for c, res in zip(cusips, response, strict=True):
        data = res.get("data") or []
        if not data:
            continue
        best = next((d for d in data if d.get("securityType") in pref), data[0])
        rows.append(
            {
                "cusip": c,
                "symbol": normalize_symbol(best.get("ticker")),
                "figi": best.get("compositeFIGI") or best.get("figi"),
                "security_type": best.get("securityType"),
                "name": best.get("name"),
            }
        )
    return pd.DataFrame(rows, columns=["cusip", "symbol", "figi", "security_type", "name"])


def assign_entities(mapped: pd.DataFrame, max_gap_days: int = 120) -> pd.DataFrame:
    """Turn (report_date, cusip, symbol) rows into price-series keys.

    A stock is requested from Alpaca under the ticker it had on the last report date it was
    held, with ``asof`` = that date. CUSIPs that end on the same ticker are one stock when
    their holding dates follow on (a CUSIP change from a reverse split or reincorporation) and
    separate stocks when apart in time (a ticker reused by another company); the later ones
    get a ``~yyyymm`` suffix so keys stay unique. Returns cusip, key, symbol, asof."""
    m = mapped.dropna(subset=["symbol"]).sort_values("report_date")
    last = m.groupby("cusip").tail(1).set_index("cusip")["symbol"]
    span = m.groupby("cusip")["report_date"].agg(["min", "max"])
    span["symbol"] = last
    out = []
    for sym, g in span.sort_values("min").groupby("symbol", sort=False):
        chains: list[list] = []
        for c, r in g.sort_values("min").iterrows():
            if chains and (r["min"] - chains[-1][-1][1]).days <= max_gap_days:
                chains[-1].append((c, max(r["max"], chains[-1][-1][1])))
            else:
                chains.append([(c, r["max"])])
        for i, ch in enumerate(chains):
            asof = max(x[1] for x in ch)
            key = sym if i == 0 else f"{sym}~{asof:%Y%m}"
            out += [{"cusip": c, "key": key, "symbol": sym, "asof": asof} for c, _ in ch]
    return pd.DataFrame(out, columns=["cusip", "key", "symbol", "asof"])


def snapshots_to_spells(snap: pd.DataFrame, report_dates: list[pd.Timestamp]) -> pd.DataFrame:
    """Quarterly holdings (report_date, key) -> membership spells (symbol, start, end).

    A stock held on report date d_i counts as a member from d_i until the next report date
    (end exclusive), or open-ended after the last one. Additions between reports enter at the
    next report, deletions leave at the next report: nothing uses a later report early."""
    dates = sorted(pd.DatetimeIndex(report_dates).unique())
    nxt = dict(zip(dates, [*dates[1:], pd.NaT], strict=True))
    rows = []
    for key, g in snap.groupby("key"):
        held = sorted(set(g["report_date"]))
        start = prev = held[0]
        for d in held[1:]:
            if nxt[prev] != d:
                rows.append((key, start, nxt[prev]))
                start = d
            prev = d
        rows.append((key, start, nxt[prev]))
    return pd.DataFrame(rows, columns=["symbol", "start", "end"]).sort_values(
        ["start", "symbol"], ignore_index=True
    )
