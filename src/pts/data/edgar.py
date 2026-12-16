"""SEC EDGAR loaders for H-4 (event signals in large caps). Free, keyless, public data.

Two sources, both from the SEC, read-only:

1. Insider Transactions Data Sets: one zip a quarter (2006 onward) with every Form 3, 4 and
   5 as tab-delimited tables. We use SUBMISSION (filing date, issuer CIK and ticker as the
   filer wrote it), REPORTINGOWNER (officer, director, 10% owner) and NONDERIV_TRANS
   (transaction code, shares, price). Dates are DD-MON-YYYY.
   https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets
2. Submissions API: one JSON per company with every filing's form type, filing date,
   acceptance time and, for 8-K, the item numbers. Item 2.02 ("Results of Operations and
   Financial Condition") is the earnings release. Older filings sit in extra files listed
   under ``filings.files``. https://www.sec.gov/search-filings/edgar-application-programming-interfaces

The SEC asks every client to send a User-Agent naming a person and an email address and to
stay under 10 requests a second. The User-Agent comes from SEC_USER_AGENT in .env and never
goes into the repository.

Point-in-time rules (fixed before any H-4 return is computed):
- A ticker in the S&P 500 member list is matched to a company (CIK) per membership spell:
  the CIK that filers most often wrote next to that ticker on Forms 3/4/5 filed during the
  spell. That handles tickers that were reused by a different company later.
- An earnings event's first tradable session is the acceptance day if the 8-K was accepted
  before 16:00 New York time on a trading day, otherwise the next trading day.
- A Form 4 is known from the first trading day after its filing date (the data sets give
  no time of day), so a decision can use it at that day's close at the earliest.
"""

from __future__ import annotations

import gzip
import io
import json
import re
import threading
import time
import zipfile
from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from pts.data.retry import call_with_retry

FORM345_PREFIXES = (
    "https://www.sec.gov/files/datastandardsinnovation/data/insider-transactions-data-sets",
    "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets",
)
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SUBMISSIONS_EXTRA_URL = "https://data.sec.gov/submissions/{name}"
SEC_TICKERS = "https://www.sec.gov/files/company_tickers.json"

FORM345_COLUMNS = {
    "SUBMISSION": [
        "ACCESSION_NUMBER",
        "FILING_DATE",
        "DOCUMENT_TYPE",
        "ISSUERCIK",
        "ISSUERNAME",
        "ISSUERTRADINGSYMBOL",
        "AFF10B5ONE",
    ],
    "REPORTINGOWNER": ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP", "RPTOWNER_TITLE"],
    "NONDERIV_TRANS": [
        "ACCESSION_NUMBER",
        "TRANS_DATE",
        "TRANS_CODE",
        "TRANS_SHARES",
        "TRANS_PRICEPERSHARE",
        "TRANS_ACQUIRED_DISP_CD",
        "DIRECT_INDIRECT_OWNERSHIP",
    ],
}
NY = "America/New_York"


# ----------------------------------------------------------------------------- helpers


def quarters(start: pd.Timestamp, end: pd.Timestamp) -> list[tuple[int, int]]:
    out = []
    for p in pd.period_range(pd.Timestamp(start), pd.Timestamp(end), freq="Q"):
        out.append((p.year, p.quarter))
    return out


def form345_urls(year: int, quarter: int) -> list[str]:
    name = f"{year}q{quarter}_form345.zip"
    return [f"{prefix}/{name}" for prefix in FORM345_PREFIXES]


def parse_sec_date(values: pd.Series) -> pd.Series:
    """DD-MON-YYYY (e.g. 03-JAN-2017) to Timestamps; anything else becomes NaT."""
    return pd.to_datetime(values.astype("string").str.strip().str.title(), format="%d-%b-%Y", errors="coerce")


def norm_ticker(values: pd.Series) -> pd.Series:
    """Upper case, letters and digits only, so BRK.B, BRK-B and BRKB compare equal."""
    return values.astype("string").str.upper().str.replace(r"[^A-Z0-9]", "", regex=True)


# ----------------------------------------------------------------------------- Form 3/4/5


def read_form345_zip(content: bytes) -> dict[str, pd.DataFrame]:
    """The three tables H-4 uses from one quarterly zip, as strings (dates parsed)."""
    out: dict[str, pd.DataFrame] = {}
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        names = {Path(n).stem.upper(): n for n in archive.namelist()}
        for table, cols in FORM345_COLUMNS.items():
            if table not in names:
                raise ValueError(f"{table} missing from Form 345 zip")
            with archive.open(names[table]) as fh:
                frame = pd.read_csv(
                    fh,
                    sep="\t",
                    dtype="string",
                    usecols=lambda c, cols=cols: c in cols,
                    quoting=3,  # the files are not quoted; a stray quote must not swallow rows
                    on_bad_lines="skip",
                    encoding="utf-8",
                    encoding_errors="replace",
                )
            for col in cols:
                if col not in frame.columns:
                    frame[col] = pd.NA
            out[table.lower()] = frame[cols]
    sub = out["submission"]
    sub["FILING_DATE"] = parse_sec_date(sub["FILING_DATE"])
    sub["ISSUERCIK"] = pd.to_numeric(sub["ISSUERCIK"], errors="coerce").astype("Int64")
    trans = out["nonderiv_trans"]
    trans["TRANS_DATE"] = parse_sec_date(trans["TRANS_DATE"])
    for col in ("TRANS_SHARES", "TRANS_PRICEPERSHARE"):
        trans[col] = pd.to_numeric(trans[col], errors="coerce")
    return out


def ticker_filings(submission: pd.DataFrame) -> pd.DataFrame:
    """(cik, ticker, filing_date) triples, one per Form 3/4/5, for the ticker->CIK map."""
    sub = submission.dropna(subset=["ISSUERCIK", "FILING_DATE", "ISSUERTRADINGSYMBOL"])
    out = pd.DataFrame(
        {
            "cik": sub["ISSUERCIK"].astype("int64"),
            "ticker": norm_ticker(sub["ISSUERTRADINGSYMBOL"]),
            "filing_date": sub["FILING_DATE"],
            "issuer_name": sub["ISSUERNAME"].astype("string"),
        }
    )
    return out[out["ticker"].str.len() > 0].reset_index(drop=True)


def map_spells_to_cik(
    spells: pd.DataFrame, filings: pd.DataFrame, *, end: pd.Timestamp, fallback: dict[str, int] | None = None
) -> pd.DataFrame:
    """One row per membership spell: the CIK most often written next to the spell's ticker
    on Forms 3/4/5 filed during the spell (a 90-day margin each side). ``share`` is that
    CIK's share of those filings; ``fallback`` (today's SEC ticker list) is used only for
    spells still open at ``end`` that have no Form 3/4/5 match."""
    filings = filings.assign(ticker=norm_ticker(filings["ticker"]))
    by_ticker = {t: g for t, g in filings.groupby("ticker", sort=False)}
    rows = []
    margin = pd.Timedelta(days=90)
    for sp in spells.itertuples(index=False):
        t = norm_ticker(pd.Series([sp.symbol])).iloc[0]
        stop = sp.end if pd.notna(sp.end) else end
        g = by_ticker.get(t)
        cik, share, n, method, name = None, np.nan, 0, "unmapped", None
        if g is not None:
            w = g[(g["filing_date"] >= sp.start - margin) & (g["filing_date"] <= stop + margin)]
            n = len(w)
            if n:
                counts = w["cik"].value_counts()
                cik, share, method = int(counts.index[0]), float(counts.iloc[0] / n), "form345"
                name = w.loc[w["cik"] == cik, "issuer_name"].mode().iloc[0]
        if cik is None and fallback and pd.isna(sp.end) and t in fallback:
            cik, method = int(fallback[t]), "sec_ticker_list"
        rows.append(
            {
                "symbol": sp.symbol,
                "start": sp.start,
                "end": sp.end,
                "cik": cik,
                "cik_share": share,
                "form345_filings": n,
                "method": method,
                "issuer_name": name,
            }
        )
    out = pd.DataFrame(rows)
    out["cik"] = out["cik"].astype("Int64")
    return out


def attribute_to_spells(frame: pd.DataFrame, issuers: pd.DataFrame, date_col: str) -> pd.DataFrame:
    """Give each row (with ``cik`` and ``date_col``) the member symbol whose spell for that
    CIK covers the date; rows outside every spell are dropped."""
    m = issuers.dropna(subset=["cik"])[["symbol", "start", "end", "cik"]].copy()
    m["cik"] = m["cik"].astype("int64")
    merged = frame.merge(m, on="cik", how="inner")
    stop = merged["end"].fillna(pd.Timestamp("2262-01-01")).astype("datetime64[ns]")
    inside = (merged[date_col] >= merged["start"]) & (merged[date_col] < stop)
    return merged[inside].drop(columns=["start", "end"]).reset_index(drop=True)


def insider_purchases(tables: dict[str, pd.DataFrame], ciks: Iterable[int]) -> pd.DataFrame:
    """Open-market purchases (code P, acquired) on original Form 4s of the given issuers,
    one row per filing: total value, shares, and who bought (officer, director, 10% owner).
    Minimum value and owner filters are strategy parameters, not applied here."""
    ciks = set(int(c) for c in ciks)
    sub = tables["submission"]
    sub = sub[(sub["DOCUMENT_TYPE"] == "4") & sub["ISSUERCIK"].isin(ciks)]
    trans = tables["nonderiv_trans"]
    trans = trans[(trans["TRANS_CODE"] == "P") & (trans["TRANS_ACQUIRED_DISP_CD"] == "A")]
    trans = trans[trans["ACCESSION_NUMBER"].isin(sub["ACCESSION_NUMBER"])]
    if trans.empty:
        return pd.DataFrame(columns=INSIDER_COLUMNS)
    trans = trans.assign(value=trans["TRANS_SHARES"] * trans["TRANS_PRICEPERSHARE"])
    agg = trans.groupby("ACCESSION_NUMBER").agg(
        shares=("TRANS_SHARES", "sum"),
        value=("value", "sum"),
        n_trans=("TRANS_CODE", "size"),
        first_trans_date=("TRANS_DATE", "min"),
    )
    owners = tables["reportingowner"]
    owners = owners[owners["ACCESSION_NUMBER"].isin(agg.index)]
    rel = owners["RPTOWNER_RELATIONSHIP"].fillna("").str.upper()
    flags = (
        pd.DataFrame(
            {
                "ACCESSION_NUMBER": owners["ACCESSION_NUMBER"],
                "officer": rel.str.contains("OFFICER"),
                "director": rel.str.contains("DIRECTOR"),
                "ten_pct_owner": rel.str.contains("TENPERCENT") | rel.str.contains("10%"),
            }
        )
        .groupby("ACCESSION_NUMBER")
        .any()
    )
    out = (
        sub.set_index("ACCESSION_NUMBER")[["FILING_DATE", "ISSUERCIK", "AFF10B5ONE"]]
        .join(agg, how="inner")
        .join(flags, how="left")
        .reset_index()
    )
    out = out.rename(
        columns={
            "ACCESSION_NUMBER": "accession",
            "FILING_DATE": "filing_date",
            "ISSUERCIK": "cik",
            "AFF10B5ONE": "rule_10b5_1",
        }
    )
    out["cik"] = out["cik"].astype("int64")
    for col in ("officer", "director", "ten_pct_owner"):
        out[col] = out[col].fillna(False).astype(bool)
    out["rule_10b5_1"] = out["rule_10b5_1"].astype("string").str.strip().str.upper().isin(["1", "TRUE", "Y"])
    return out[INSIDER_COLUMNS[1:]].drop_duplicates("accession").reset_index(drop=True)


INSIDER_COLUMNS = [
    "symbol",
    "cik",
    "accession",
    "filing_date",
    "first_trans_date",
    "shares",
    "value",
    "n_trans",
    "officer",
    "director",
    "ten_pct_owner",
    "rule_10b5_1",
]


# ----------------------------------------------------------------------------- 8-K item 2.02


def submissions_table(obj: dict) -> pd.DataFrame:
    """Filings from one submissions JSON: the main file (``filings.recent``) or one of the
    extra files (the same columns at the top level)."""
    cols = obj["filings"]["recent"] if "filings" in obj else obj
    keys = ("accessionNumber", "filingDate", "acceptanceDateTime", "form", "items")
    n = len(cols.get("accessionNumber", []))
    data = {k: list(cols.get(k, [None] * n)) for k in keys}
    return pd.DataFrame(data)


def earnings_filings(filings: pd.DataFrame) -> pd.DataFrame:
    """Original 8-Ks that list item 2.02, with filing date and acceptance time (as written)."""
    f = filings[filings["form"] == "8-K"].copy()
    items = f["items"].fillna("").astype(str)
    f = f[items.str.split(",").apply(lambda xs: "2.02" in [x.strip() for x in xs])]
    return pd.DataFrame(
        {
            "accession": f["accessionNumber"].astype(str),
            "filing_date": pd.to_datetime(f["filingDate"], errors="coerce"),
            "acceptance_raw": f["acceptanceDateTime"].astype(str),
            "items": f["items"].astype(str),
        }
    ).reset_index(drop=True)


def acceptance_local(raw: pd.Series, interpretation: str = "eastern") -> pd.Series:
    """Acceptance time as New York wall-clock time (naive). The SEC writes a trailing Z but
    the time is widely reported to be Eastern; ``interpretation="utc"`` reads it as UTC
    instead. scripts/download_edgar.py reports which reading matches the filing dates."""
    stamp = pd.to_datetime(raw.astype(str).str.replace("Z", "", regex=False), errors="coerce")
    if interpretation == "eastern":
        return stamp
    if interpretation == "utc":
        return stamp.dt.tz_localize("UTC").dt.tz_convert(NY).dt.tz_localize(None)
    raise ValueError(f"unknown interpretation {interpretation}")


def first_tradable_session(
    local: pd.Series, sessions: pd.DatetimeIndex, close_hour: float = 16.0
) -> pd.Series:
    """Session on which the market first trades with the news: the same day if accepted
    before the close on a trading day, else the next trading day. NaT past the last session."""
    sessions = pd.DatetimeIndex(sessions).normalize()
    day = local.dt.normalize()
    hours = local.dt.hour + local.dt.minute / 60.0 + local.dt.second / 3600.0
    pos = sessions.searchsorted(day.to_numpy(), side="left")
    pos = np.where(pos < len(sessions), pos, len(sessions) - 1)
    is_session = sessions[pos] == day.to_numpy()
    after = (~is_session) | (hours >= close_hour).to_numpy()
    # searchsorted(left) already points at the next session when the day is not one
    nxt = np.where(is_session & after, pos + 1, pos)
    nxt = np.where(day.isna().to_numpy(), -1, nxt)
    days = day.to_numpy()
    ok = (nxt >= 0) & (nxt < len(sessions)) & (days >= sessions[0].to_datetime64())
    ok &= days <= sessions[-1].to_datetime64()
    out = pd.Series(pd.NaT, index=local.index, dtype="datetime64[ns]")
    out[ok] = sessions[nxt[ok]]
    return out


def expected_filing_date(local: pd.Series, business_days: pd.DatetimeIndex) -> pd.Series:
    """EDGAR's filing date for a given acceptance time: the same business day before 17:30,
    else the next business day. Used only to check the time-zone reading."""
    bdays = pd.DatetimeIndex(business_days).normalize()
    day = local.dt.normalize()
    late = (local.dt.hour * 60 + local.dt.minute) >= 17 * 60 + 30
    pos = bdays.searchsorted(day.to_numpy(), side="left")
    pos = np.clip(pos, 0, len(bdays) - 1)
    is_bday = bdays[pos] == day.to_numpy()
    nxt = np.where(is_bday & late.to_numpy(), pos + 1, pos)
    nxt = np.clip(nxt, 0, len(bdays) - 1)
    return pd.Series(bdays[nxt], index=local.index)


# ----------------------------------------------------------------------------- HTTP


class SecClient:
    """Polite SEC client: User-Agent required, at most ``per_second`` requests a second,
    retries on 429/5xx, and an on-disk cache so a rerun downloads nothing twice."""

    def __init__(self, user_agent: str, cache_dir: Path, per_second: float = 5.0, timeout: int = 60):
        if not user_agent or "@" not in user_agent:
            raise ValueError("SEC requires a User-Agent with a name and contact email (SEC_USER_AGENT)")
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
        self.cache_dir = Path(cache_dir)
        self.min_interval = 1.0 / per_second
        self.timeout = timeout
        self._last = 0.0
        self._lock = threading.Lock()

    def _wait(self) -> None:
        with self._lock:
            delay = self._last + self.min_interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()

    def get(self, url: str) -> requests.Response:
        def op() -> requests.Response:
            self._wait()
            r = self.session.get(url, timeout=self.timeout)
            r.raise_for_status()
            return r

        return call_with_retry(op)

    def cached_bytes(self, url: str, name: str, *, refresh: bool = False) -> bytes:
        path = self.cache_dir / name
        if path.exists() and not refresh:
            return path.read_bytes()
        content = self.get(url).content
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return content

    def cached_file(self, url: str, name: str, *, refresh: bool = False, chunk: int = 1 << 20) -> Path:
        """Stream a large file (a bulk zip) to the cache without holding it in memory. The file
        is written under a temporary name and renamed only when complete."""
        path = self.cache_dir / name
        if path.exists() and not refresh:
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".part")

        def op() -> None:
            self._wait()
            with self.session.get(url, timeout=self.timeout, stream=True) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for block in r.iter_content(chunk_size=chunk):
                        f.write(block)

        call_with_retry(op)
        tmp.replace(path)
        return path

    def form345(self, year: int, quarter: int) -> bytes:
        name = f"form345/{year}q{quarter}_form345.zip"
        path = self.cache_dir / name
        if path.exists():
            return path.read_bytes()
        last: Exception | None = None
        for url in form345_urls(year, quarter):
            try:
                return self.cached_bytes(url, name)
            except requests.HTTPError as exc:
                last = exc
                if getattr(exc.response, "status_code", None) not in (403, 404):
                    raise
        raise RuntimeError(f"Form 345 data set {year}q{quarter} not found at either SEC path") from last

    def submissions(self, cik: int, *, refresh: bool = False) -> list[dict]:
        """The main submissions JSON and all its extra files, cached gzipped."""
        main_name = f"submissions/CIK{cik:010d}.json.gz"
        path = self.cache_dir / main_name
        if path.exists() and not refresh:
            main = json.loads(gzip.decompress(path.read_bytes()))
        else:
            main = self.get(SUBMISSIONS_URL.format(cik=cik)).json()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(gzip.compress(json.dumps(main).encode()))
        out = [main]
        for extra in main.get("filings", {}).get("files", []):
            fname = extra.get("name", "")
            if not re.fullmatch(r"CIK\d{10}-submissions-\d{3}\.json", fname):
                continue  # only the SEC's own file names, never a path
            epath = self.cache_dir / "submissions" / (fname + ".gz")
            if epath.exists():
                out.append(json.loads(gzip.decompress(epath.read_bytes())))
                continue
            obj = self.get(SUBMISSIONS_EXTRA_URL.format(name=fname)).json()
            epath.write_bytes(gzip.compress(json.dumps(obj).encode()))
            out.append(obj)
        return out

    def ticker_list(self) -> dict[str, int]:
        data = self.get(SEC_TICKERS).json()
        frame = pd.DataFrame(data.values())
        frame["t"] = norm_ticker(frame["ticker"])
        return dict(zip(frame["t"], frame["cik_str"].astype(int), strict=False))
