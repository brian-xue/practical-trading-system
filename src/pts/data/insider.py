"""Insider trades for Track C: open-market purchases and sales by insider, the routine versus
opportunistic split of Cohen, Malloy and Pomorski (2012), and clusters of purchases.

Point in time: a Form 4 is known from its SEC filing date (the data sets give no time of day),
so a trade first enters a decision on the next session. Classification for calendar year Y uses
only trades filed before 1 January of Y.

- routine: the insider traded (bought or sold) in the same calendar month in each of the three
  previous calendar years;
- opportunistic: traded in each of the three previous years, but not routine;
- unclassified: fewer than three years of history (most insiders; reported, not dropped).
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

TRADE_COLUMNS = [
    "accession",
    "issuer_cik",
    "owner_cik",
    "filing_date",
    "trans_date",
    "code",
    "shares",
    "price",
    "value",
    "officer",
    "director",
    "ten_pct_owner",
]


def open_market_trades(tables: dict[str, pd.DataFrame], issuers: Iterable[int]) -> pd.DataFrame:
    """Code P (acquired) and S (disposed) trades on original Form 4s, one row per transaction
    and reporting owner."""
    issuers = {int(c) for c in issuers}
    sub = tables["submission"]
    sub = sub[(sub["DOCUMENT_TYPE"] == "4") & sub["ISSUERCIK"].isin(issuers)]
    tr = tables["nonderiv_trans"]
    tr = tr[
        ((tr["TRANS_CODE"] == "P") & (tr["TRANS_ACQUIRED_DISP_CD"] == "A"))
        | ((tr["TRANS_CODE"] == "S") & (tr["TRANS_ACQUIRED_DISP_CD"] == "D"))
    ]
    tr = tr[tr["ACCESSION_NUMBER"].isin(sub["ACCESSION_NUMBER"])]
    if tr.empty:
        return pd.DataFrame(columns=TRADE_COLUMNS)
    own = tables["reportingowner"]
    own = own[own["ACCESSION_NUMBER"].isin(tr["ACCESSION_NUMBER"])].copy()
    rel = own["RPTOWNER_RELATIONSHIP"].fillna("").str.upper()
    own["officer"] = rel.str.contains("OFFICER")
    own["director"] = rel.str.contains("DIRECTOR")
    own["ten_pct_owner"] = rel.str.contains("TENPERCENT") | rel.str.contains("10%")
    own["owner_cik"] = pd.to_numeric(own["RPTOWNERCIK"], errors="coerce").astype("Int64")
    m = tr.merge(sub[["ACCESSION_NUMBER", "FILING_DATE", "ISSUERCIK"]], on="ACCESSION_NUMBER").merge(
        own[["ACCESSION_NUMBER", "owner_cik", "officer", "director", "ten_pct_owner"]], on="ACCESSION_NUMBER"
    )
    out = pd.DataFrame(
        {
            "accession": m["ACCESSION_NUMBER"],
            "issuer_cik": m["ISSUERCIK"].astype("int64"),
            "owner_cik": m["owner_cik"],
            "filing_date": m["FILING_DATE"],
            "trans_date": m["TRANS_DATE"],
            "code": m["TRANS_CODE"].astype(str),
            "shares": m["TRANS_SHARES"],
            "price": m["TRANS_PRICEPERSHARE"],
            "value": m["TRANS_SHARES"] * m["TRANS_PRICEPERSHARE"],
            "officer": m["officer"].astype(bool),
            "director": m["director"].astype(bool),
            "ten_pct_owner": m["ten_pct_owner"].astype(bool),
        }
    )
    return out.dropna(subset=["owner_cik", "filing_date"]).reset_index(drop=True)


def classify_insiders(trades: pd.DataFrame, year: int) -> pd.Series:
    """routine / opportunistic / unclassified for each (issuer, owner) with a trade filed before
    1 January of ``year``, using trade months of the three previous calendar years."""
    known = trades[trades["filing_date"] < pd.Timestamp(year=year, month=1, day=1)]
    d = known["trans_date"].fillna(known["filing_date"])
    k = known.assign(y=d.dt.year, mth=d.dt.month)
    k = k[k["y"].between(year - 3, year - 1)]
    out = {}
    for key, g in k.groupby(["issuer_cik", "owner_cik"]):
        years = set(g["y"])
        if years != {year - 3, year - 2, year - 1}:
            out[key] = "unclassified"
            continue
        months = [set(g.loc[g["y"] == y, "mth"]) for y in (year - 3, year - 2, year - 1)]
        out[key] = "routine" if months[0] & months[1] & months[2] else "opportunistic"
    s = pd.Series(out, dtype="object")
    s.index = s.index.set_names(["issuer_cik", "owner_cik"]) if len(s) else s.index
    return s


def label_trades(trades: pd.DataFrame) -> pd.Series:
    """Each trade's insider class in the calendar year of its filing date."""
    labels = pd.Series("unclassified", index=trades.index, dtype="object")
    for y in sorted(trades["filing_date"].dt.year.dropna().unique()):
        cls = classify_insiders(trades, int(y))
        sel = trades["filing_date"].dt.year == y
        keys = list(zip(trades.loc[sel, "issuer_cik"], trades.loc[sel, "owner_cik"], strict=False))
        labels[sel] = [cls.get(k, "unclassified") for k in keys]
    return labels


def purchase_clusters(trades: pd.DataFrame, min_insiders: int = 3, window_days: int = 30) -> pd.DataFrame:
    """Dates on which at least ``min_insiders`` different insiders of one issuer have bought in
    the trailing ``window_days`` calendar days (by filing date). One event per issuer per window:
    a new event needs the window to have restarted after the previous one."""
    buys = trades[trades["code"] == "P"].sort_values("filing_date")
    rows = []
    for issuer, g in buys.groupby("issuer_cik"):
        last_event = None
        dates = g["filing_date"].to_numpy()
        owners = g["owner_cik"].to_numpy()
        for i in range(len(g)):
            d = dates[i]
            if last_event is not None and (d - last_event) / pd.Timedelta(days=1) <= window_days:
                continue
            lo = d - pd.Timedelta(days=window_days)
            sel = (dates > lo) & (dates <= d)
            n = len(set(owners[sel]))
            if n >= min_insiders:
                rows.append({"issuer_cik": int(issuer), "event_date": pd.Timestamp(d), "insiders": n})
                last_event = d
    return pd.DataFrame(rows, columns=["issuer_cik", "event_date", "insiders"])
