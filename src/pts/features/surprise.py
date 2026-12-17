"""Standardised unexpected earnings from first-reported XBRL values (Track C).

Quarterly values: a three-month value as first reported; a fourth quarter, which most firms
report only inside the annual figure, is the annual value minus the nine-month year-to-date
value with the same start (flagged ``derived``; for EPS this is approximate because share counts
differ). The value is known from the filing date of the later of the two filings.

SUE = (E_q - E_{q-4}) / standard deviation of the previous eight such changes (at least four),
the seasonal random walk of Foster, Olsen and Shevlin (1984). This is known from the 10-Q or
10-K filing, which is usually days after the earnings release, so XBRL SUE is a post-filing
signal; the gap to the 8-K item 2.02 is measured, not assumed.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def quarterly(values: pd.DataFrame) -> pd.DataFrame:
    """``values``: one first-reported row per (cik, start, end) with qtrs, val, filed."""
    v = values.dropna(subset=["start"]).copy()
    q1 = v[v["qtrs"] == 1][["cik", "end", "val", "filed"]].assign(derived=False)
    ann = v[v["qtrs"] == 4]
    nine = v[v["qtrs"] == 3][["cik", "start", "end", "val", "filed"]]
    m = ann.merge(nine, on=["cik", "start"], suffixes=("", "_9m"))
    gap = (m["end"] - m["end_9m"]).dt.days
    m = m[gap.between(75, 105)]
    q4 = pd.DataFrame(
        {
            "cik": m["cik"],
            "end": m["end"],
            "val": m["val"] - m["val_9m"],
            "filed": m[["filed", "filed_9m"]].max(axis=1),
            "derived": True,
        }
    )
    out = pd.concat([q1, q4[~q4.set_index(["cik", "end"]).index.isin(q1.set_index(["cik", "end"]).index)]])
    return out.sort_values(["cik", "end"]).drop_duplicates(["cik", "end"]).reset_index(drop=True)


def sue(q: pd.DataFrame, window: int = 8, min_obs: int = 4) -> pd.DataFrame:
    out = []
    for _cik, g in q.groupby("cik"):
        g = g.sort_values("end").reset_index(drop=True)
        ends = g["end"].to_numpy()
        vals = g["val"].to_numpy(dtype=float)
        diff = np.full(len(g), np.nan)
        for i in range(len(g)):
            # the same fiscal quarter a year earlier: an end 350-380 days before
            lag = (ends[i] - ends[:i]) / np.timedelta64(1, "D")
            j = np.where((lag >= 350) & (lag <= 380))[0]
            if len(j):
                diff[i] = vals[i] - vals[j[-1]]
        s = np.full(len(g), np.nan)
        for i in range(len(g)):
            prev = diff[max(0, i - window) : i]
            prev = prev[~np.isnan(prev)]
            if len(prev) >= min_obs and not np.isnan(diff[i]):
                sd = prev.std(ddof=1)
                if sd > 1e-9:
                    s[i] = diff[i] / sd
        out.append(g.assign(change=diff, sue=s))
    if not out:
        return q.assign(change=np.nan, sue=np.nan)
    return pd.concat(out, ignore_index=True)
