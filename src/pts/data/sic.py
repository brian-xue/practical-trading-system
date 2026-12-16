"""SIC industry codes: groupings and point-in-time lookup (Stage 2, Track A).

A company's SIC code on data.sec.gov's submissions file is today's code. Using it for a past
date can misclassify a company that changed industry. The SEC Financial Statement Data Sets
(FSDS) record the SIC on every filing (``sub.txt``), so the code a company had when it filed is
known. ``pit_sic`` returns, for each (company, date), the code on its latest such filing filed
strictly before the date, as the A-2 rule (docs/prereg/A_REVENUE_RULE.md, version 2) requires.
"""

from __future__ import annotations

import pandas as pd

# industry buckets for the revenue rule; checked in this order (first match wins)
BUCKETS = [
    ("bank", [(6020, 6039)]),
    ("insurance", [(6300, 6411)]),
    ("blank_check", [(6770, 6770)]),
    ("reit", [(6798, 6798)]),
    ("real_estate", [(6500, 6553)]),
    ("other_finance", [(6000, 6799)]),
    ("biotech_pharma", [(2833, 2836), (8731, 8731)]),
    ("utility", [(4900, 4991)]),
]

# SIC divisions (OSHA / SEC manual)
DIVISIONS = [
    ("A_agriculture", 100, 999),
    ("B_mining", 1000, 1499),
    ("C_construction", 1500, 1799),
    ("D_manufacturing", 2000, 3999),
    ("E_transport_utilities", 4000, 4999),
    ("F_wholesale", 5000, 5199),
    ("G_retail", 5200, 5999),
    ("H_finance", 6000, 6799),
    ("I_services", 7000, 8999),
    ("J_public_admin", 9100, 9729),
    ("K_nonclassifiable", 9900, 9999),
]


def _int(sic) -> int | None:
    try:
        v = int(float(sic))
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def sic_bucket(sic) -> str:
    s = _int(sic)
    if s is None:
        return "unknown"
    for name, ranges in BUCKETS:
        if any(lo <= s <= hi for lo, hi in ranges):
            return name
    return "other"


def division(sic) -> str:
    s = _int(sic)
    if s is None:
        return "unknown"
    for name, lo, hi in DIVISIONS:
        if lo <= s <= hi:
            return name
    return "unknown"


def major_group(sic) -> str:
    s = _int(sic)
    return "unknown" if s is None else f"{s // 100:02d}"


def is_financial(sic) -> bool | None:
    """SIC 6000-6799 (the A revenue rule's definition); None when the code is unknown."""
    s = _int(sic)
    return None if s is None else 6000 <= s <= 6799


def sic_history(sub: pd.DataFrame) -> pd.DataFrame:
    """One row per filing from FSDS sub.txt rows: cik, filed (date), sic, form, adsh."""
    out = pd.DataFrame(
        {
            "cik": pd.to_numeric(sub["cik"], errors="coerce"),
            "filed": pd.to_datetime(sub["filed"].astype(str), format="%Y%m%d", errors="coerce"),
            "sic": pd.to_numeric(sub["sic"], errors="coerce"),
            "form": sub.get("form", pd.Series("", index=sub.index)).astype(str),
            "adsh": sub.get("adsh", pd.Series("", index=sub.index)).astype(str),
        }
    )
    out = out.dropna(subset=["cik", "filed", "sic"])
    out = out[out["sic"] > 0]
    out["cik"] = out["cik"].astype(int)
    out["sic"] = out["sic"].astype(int)
    return out.drop_duplicates("adsh").sort_values(["cik", "filed"]).reset_index(drop=True)


def pit_sic(hist: pd.DataFrame, pairs: pd.DataFrame) -> pd.Series:
    """SIC on each pair's (``cik``, ``date``) latest filing filed strictly before ``date``;
    NaN where the company had no FSDS filing before then. Returned in ``pairs``' order."""
    if pairs.empty:
        return pd.Series(dtype=float)
    left = pairs[["cik", "date"]].copy()
    left["_row"] = range(len(left))
    left["cik"] = left["cik"].astype(int)
    # Snapshots can store dates at different resolutions (ms vs us); merge_asof needs one.
    left["date"] = pd.to_datetime(left["date"]).astype("datetime64[ns]")
    left = left.sort_values("date")
    right = hist[["cik", "filed", "sic"]].sort_values("filed")
    right = right.assign(
        cik=right["cik"].astype(int), filed=pd.to_datetime(right["filed"]).astype("datetime64[ns]")
    )
    m = pd.merge_asof(
        left,
        right,
        left_on="date",
        right_on="filed",
        by="cik",
        allow_exact_matches=False,
        direction="backward",
    )
    return m.sort_values("_row")["sic"].set_axis(pairs.index)
