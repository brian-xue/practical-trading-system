from __future__ import annotations

import numpy as np
import pandas as pd

from pts.data import eightk, insider
from pts.features import surprise


def _trades(rows):
    df = pd.DataFrame(rows, columns=["issuer_cik", "owner_cik", "trans_date", "code"])
    df["trans_date"] = pd.to_datetime(df["trans_date"])
    df["filing_date"] = df["trans_date"] + pd.Timedelta(days=2)
    return df


def test_routine_and_opportunistic():
    rows = []
    for y in (2016, 2017, 2018):
        rows.append((1, 10, f"{y}-03-10", "S"))  # same month every year -> routine
        rows.append((1, 11, f"{y}-0{3 + (y - 2016)}-10", "P"))  # every year, months differ -> opportunistic
    rows.append((1, 12, "2018-05-01", "P"))  # one year only -> unclassified
    t = _trades(rows)
    cls = insider.classify_insiders(t, 2019)
    assert cls[(1, 10)] == "routine" and cls[(1, 11)] == "opportunistic" and cls[(1, 12)] == "unclassified"
    # a trade filed in 2019 does not change the 2019 class (only earlier filings count)
    t2 = pd.concat([t, _trades([(1, 12, "2019-02-01", "P")])])
    assert insider.classify_insiders(t2, 2019)[(1, 12)] == "unclassified"
    labels = insider.label_trades(pd.concat([t, _trades([(1, 11, "2019-07-01", "P")])], ignore_index=True))
    assert labels.iloc[-1] == "opportunistic"


def test_purchase_clusters():
    t = _trades(
        [
            (1, 10, "2020-01-01", "P"),
            (1, 11, "2020-01-10", "P"),
            (1, 12, "2020-01-20", "P"),
            (1, 13, "2020-01-25", "P"),
            (2, 20, "2020-01-01", "P"),
            (2, 21, "2020-03-01", "P"),
            (2, 22, "2020-05-01", "P"),
        ]
    )
    c = insider.purchase_clusters(t)
    assert list(c["issuer_cik"]) == [1]
    assert c["event_date"].iloc[0] == pd.Timestamp("2020-01-22") and c["insiders"].iloc[0] == 3


def test_eightk_families():
    subs = pd.DataFrame(
        {
            "accessionNumber": ["a", "b", "c", "d"],
            "form": ["8-K", "8-K", "8-K/A", "8-K"],
            "filing_date": pd.to_datetime(["2003-05-01", "2010-02-01", "2010-03-01", "2011-04-01"]),
            "acceptanceDateTime": [
                "2003-05-01T10:00:00.000Z",
                "2010-02-01T16:05:00.000Z",
                "",
                "2011-04-01T08:00:00.000Z",
            ],
            "primaryDocument": ["a.htm", "b.htm", "c.htm", "d.htm"],
            "item_list": [["5.02"], ["2.02", "5.02", "9.01"], ["5.02"], ["2.05", "2.06"]],
        }
    )
    ev = eightk.eightk_events(subs, 7)
    assert list(ev["accession"]) == ["b", "c", "d"]  # pre-2004 rules dropped
    assert ev.loc[0, "management_change"] and ev.loc[0, "earnings"]
    assert ev.loc[1, "is_amendment"] and ev.loc[2, "restructuring_impairment"]
    assert eightk.family_of(ev.loc[2]) == ["restructuring_impairment"]
    assert ev.loc[0, "items"] == "2.02,5.02,9.01" and ev.loc[2, "items"] == "2.05,2.06"
    assert ev.loc[0, "acceptance_local"] == pd.Timestamp("2010-02-01 16:05")


def test_quarterly_q4_and_sue():
    rows = []
    for y in range(2012, 2018):
        s = pd.Timestamp(f"{y}-01-01")
        for q in range(3):
            end = s + pd.DateOffset(months=3 * (q + 1)) - pd.Timedelta(days=1)
            rows.append(
                (
                    1,
                    end - pd.DateOffset(months=3) + pd.Timedelta(days=1),
                    end,
                    1,
                    1.0 + 0.1 * (y - 2012) + q * 0.01 + 0.02 * ((y + q) % 3),
                    end + pd.Timedelta(days=30),
                )
            )
        nine_end = s + pd.DateOffset(months=9) - pd.Timedelta(days=1)
        rows.append((1, s, nine_end, 3, 3.03 + 0.3 * (y - 2012), nine_end + pd.Timedelta(days=30)))
        yend = s + pd.DateOffset(months=12) - pd.Timedelta(days=1)
        rows.append((1, s, yend, 4, 4.1 + 0.4 * (y - 2012), yend + pd.Timedelta(days=50)))
    v = pd.DataFrame(rows, columns=["cik", "start", "end", "qtrs", "val", "filed"])
    q = surprise.quarterly(v)
    assert len(q) == 24 and q["derived"].sum() == 6
    q4 = q[q["derived"]].iloc[0]
    assert np.isclose(q4["val"], 4.1 - 3.03) and q4["filed"] == pd.Timestamp("2012-12-31") + pd.Timedelta(
        days=50
    )
    s = surprise.sue(q)
    assert s["sue"].notna().sum() > 0
    assert s["change"].iloc[:4].isna().all() and s["change"].iloc[4:].notna().all()
