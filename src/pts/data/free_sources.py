"""Loaders for free, keyless public data used in Stage 1.

Only what a current experiment or check needs is implemented:
- Kenneth French daily 3 factors (market return and risk-free rate for the cash leg and
  the market replication check).
- FRED single series as CSV (probe only for now).
- SEC EDGAR company tickers (probe; H-4 filings are loaded by pts.data.edgar).
"""

from __future__ import annotations

import io
import zipfile
from datetime import UTC, datetime

import pandas as pd
import requests

from pts.data.retry import call_with_retry
from pts.data.schema import FACTOR_COLUMNS

KEN_FRENCH_FF3_DAILY = (
    "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip"
)
KEN_FRENCH_MOM_DAILY = (
    "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Momentum_Factor_daily_CSV.zip"
)
KEN_FRENCH_FF5_DAILY = (
    "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
    "F-F_Research_Data_5_Factors_2x3_daily_CSV.zip"
)
FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
SEC_TICKERS = "https://www.sec.gov/files/company_tickers.json"

DEFAULT_TIMEOUT = 30


def _get(url: str, headers: dict | None = None) -> requests.Response:
    def op() -> requests.Response:
        response = requests.get(url, headers=headers or {}, timeout=DEFAULT_TIMEOUT)
        response.raise_for_status()
        return response

    return call_with_retry(op)


def parse_ff_daily_csv(text: str, fetched_at: datetime | None = None) -> pd.DataFrame:
    """Parse the Ken French daily factor CSV (values in percent) into decimals.

    The file has free-text header lines, one data table with YYYYMMDD dates and a
    copyright footer. Only rows whose first field is an 8-digit date are kept.
    """
    rows = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 5 and len(parts[0]) == 8 and parts[0].isdigit():
            rows.append(parts[:5])
    if not rows:
        raise ValueError("no daily factor rows found")
    frame = pd.DataFrame(rows, columns=["session", "mkt_rf", "smb", "hml", "rf"])
    frame["session"] = pd.to_datetime(frame["session"], format="%Y%m%d")
    for col in ("mkt_rf", "smb", "hml", "rf"):
        frame[col] = pd.to_numeric(frame[col]) / 100.0
    frame["source"] = "ken_french_ff3_daily"
    frame["fetched_at"] = pd.Timestamp(fetched_at or datetime.now(UTC)).tz_convert("UTC")
    return frame[list(FACTOR_COLUMNS)].sort_values("session").reset_index(drop=True)


def fetch_ff3_daily() -> pd.DataFrame:
    response = _get(KEN_FRENCH_FF3_DAILY)
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        name = next(n for n in archive.namelist() if n.lower().endswith(".csv"))
        text = archive.read(name).decode("latin-1")
    return parse_ff_daily_csv(text)


def parse_ff_momentum_daily_csv(text: str) -> pd.DataFrame:
    """Ken French daily momentum factor (UMD, percent) as decimals: session, mom."""
    rows = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2 and len(parts[0]) == 8 and parts[0].isdigit() and parts[1]:
            rows.append(parts[:2])
    if not rows:
        raise ValueError("no daily momentum rows found")
    frame = pd.DataFrame(rows, columns=["session", "mom"])
    frame["session"] = pd.to_datetime(frame["session"], format="%Y%m%d")
    frame["mom"] = pd.to_numeric(frame["mom"]) / 100.0
    frame["source"] = "ken_french_mom_daily"
    return frame.sort_values("session").reset_index(drop=True)


def _ken_french_zip_text(url: str) -> str:
    response = _get(url)
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        name = next(n for n in archive.namelist() if n.lower().endswith(".csv"))
        return archive.read(name).decode("latin-1")


def fetch_ff_momentum_daily() -> pd.DataFrame:
    return parse_ff_momentum_daily_csv(_ken_french_zip_text(KEN_FRENCH_MOM_DAILY))


FF5_COLUMNS = ("session", "mkt_rf", "smb", "hml", "rmw", "cma", "rf")


def parse_ff5_daily_csv(text: str) -> pd.DataFrame:
    """Ken French daily five factors (2x3, percent) as decimals: session, mkt_rf, smb, hml,
    rmw, cma, rf. Only rows whose first field is an 8-digit date are kept."""
    rows = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 7 and len(parts[0]) == 8 and parts[0].isdigit():
            rows.append(parts[:7])
    if not rows:
        raise ValueError("no daily five-factor rows found")
    frame = pd.DataFrame(rows, columns=list(FF5_COLUMNS))
    frame["session"] = pd.to_datetime(frame["session"], format="%Y%m%d")
    for col in FF5_COLUMNS[1:]:
        frame[col] = pd.to_numeric(frame[col]) / 100.0
    frame["source"] = "ken_french_ff5_2x3_daily"
    return frame.sort_values("session").reset_index(drop=True)


def fetch_ff5_daily() -> pd.DataFrame:
    return parse_ff5_daily_csv(_ken_french_zip_text(KEN_FRENCH_FF5_DAILY))


def fetch_text(url: str) -> str:
    """Plain GET with the shared retry policy (membership CSVs, wikitext)."""
    return _get(url, headers={"User-Agent": "practical-trading-system research (personal use)"}).text


def fetch_fred_series(series: str) -> pd.DataFrame:
    response = _get(FRED_CSV.format(series=series))
    frame = pd.read_csv(io.StringIO(response.text))
    frame.columns = ["date", "value"]
    frame["date"] = pd.to_datetime(frame["date"])
    frame["value"] = pd.to_numeric(frame["value"], errors="coerce")  # "." marks missing
    return frame


def fetch_sec_tickers(user_agent: str) -> pd.DataFrame:
    if not user_agent or "@" not in user_agent:
        raise ValueError("SEC requires a User-Agent with a name and contact email")
    response = _get(SEC_TICKERS, headers={"User-Agent": user_agent})
    return pd.DataFrame(response.json().values())
