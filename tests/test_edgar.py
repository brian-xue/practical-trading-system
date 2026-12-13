"""SEC EDGAR parsing and point-in-time rules for H-4 (no network)."""

import io
import zipfile

import pandas as pd

from pts.data import edgar
from pts.data.checks import expected_sessions


def _zip(tables: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in tables.items():
            z.writestr(f"{name}.tsv", text)
    return buf.getvalue()


SUB = (
    "ACCESSION_NUMBER\tFILING_DATE\tPERIOD_OF_REPORT\tDOCUMENT_TYPE\tISSUERCIK\tISSUERNAME\tISSUERTRADINGSYMBOL\tAFF10B5ONE\n"
    "A1\t03-JAN-2017\t02-JAN-2017\t4\t320193\tApple Inc\tAAPL\t\n"
    "A2\t04-JAN-2017\t03-JAN-2017\t4/A\t320193\tApple Inc\tAAPL\t\n"
    "A3\t05-JAN-2017\t04-JAN-2017\t4\t320193\tApple Inc\taapl\t1\n"
    "A4\t05-JAN-2017\t04-JAN-2017\t4\t999\tOther Co\tOTH\t\n"
)
OWN = (
    "ACCESSION_NUMBER\tRPTOWNERCIK\tRPTOWNERNAME\tRPTOWNER_RELATIONSHIP\tRPTOWNER_TITLE\n"
    "A1\t1\tX\tDirector\t\n"
    "A2\t2\tY\tOfficer\tCFO\n"
    "A3\t3\tZ\tTenPercentOwner\t\n"
)
TRANS = (
    "ACCESSION_NUMBER\tNONDERIV_TRANS_SK\tTRANS_DATE\tTRANS_CODE\tTRANS_SHARES\tTRANS_PRICEPERSHARE\t"
    "TRANS_ACQUIRED_DISP_CD\tDIRECT_INDIRECT_OWNERSHIP\n"
    "A1\t1\t02-JAN-2017\tP\t100\t110.5\tA\tD\n"
    "A1\t2\t02-JAN-2017\tP\t200\t111\tA\tD\n"
    "A1\t3\t02-JAN-2017\tS\t50\t112\tD\tD\n"
    "A2\t4\t03-JAN-2017\tP\t1000\t100\tA\tD\n"
    "A3\t5\t04-JAN-2017\tP\t10\t100\tA\tI\n"
    "A4\t6\t04-JAN-2017\tP\t10\t100\tA\tI\n"
)


def test_sec_dates_and_tickers():
    d = edgar.parse_sec_date(pd.Series(["03-JAN-2017", "31-dec-2020", "bad"]))
    assert d.iloc[0] == pd.Timestamp("2017-01-03") and d.iloc[1] == pd.Timestamp("2020-12-31")
    assert pd.isna(d.iloc[2])
    assert list(edgar.norm_ticker(pd.Series(["BRK.B", "brk-b", "BRKB"]))) == ["BRKB"] * 3


def test_form345_urls_try_both_sec_paths():
    urls = edgar.form345_urls(2016, 1)
    assert len(urls) == 2 and all(u.endswith("/2016q1_form345.zip") for u in urls)
    assert edgar.quarters(pd.Timestamp("2015-11-01"), pd.Timestamp("2016-04-02")) == [
        (2015, 4),
        (2016, 1),
        (2016, 2),
    ]


def test_insider_purchases_keeps_open_market_buys_on_original_form4():
    tables = edgar.read_form345_zip(_zip({"SUBMISSION": SUB, "REPORTINGOWNER": OWN, "NONDERIV_TRANS": TRANS}))
    p = edgar.insider_purchases(tables, [320193])
    assert set(p["accession"]) == {"A1", "A3"}  # 4/A excluded; other issuer excluded
    a1 = p.set_index("accession").loc["A1"]
    assert a1["value"] == 100 * 110.5 + 200 * 111  # the sale is not counted
    assert a1["director"] and not a1["officer"] and a1["n_trans"] == 2
    a3 = p.set_index("accession").loc["A3"]
    assert a3["ten_pct_owner"] and not a3["director"] and a3["rule_10b5_1"]


def test_ticker_map_follows_spells_and_handles_reuse():
    filings = pd.DataFrame(
        {
            "cik": [1] * 5 + [2] * 6 + [3],
            "ticker": ["ABC"] * 11 + ["ABC"],
            "filing_date": pd.to_datetime(["2016-02-01"] * 5 + ["2022-03-01"] * 6 + ["2016-03-01"]),
            "issuer_name": ["Old ABC"] * 5 + ["New ABC"] * 6 + ["Typo"],
        }
    )
    spells = pd.DataFrame(
        {
            "symbol": ["ABC", "ABC", "NEW"],
            "start": pd.to_datetime(["2016-01-01", "2021-06-01", "2020-01-01"]),
            "end": pd.to_datetime(["2018-01-01", None, None]),
        }
    )
    m = edgar.map_spells_to_cik(spells, filings, end=pd.Timestamp("2026-01-01"), fallback={"NEW": 7})
    assert list(m["cik"]) == [1, 2, 7]
    assert m.loc[0, "cik_share"] == 5 / 6 and m.loc[2, "method"] == "sec_ticker_list"

    frame = pd.DataFrame({"cik": [1, 1, 2], "d": pd.to_datetime(["2017-01-05", "2019-01-01", "2023-01-01"])})
    out = edgar.attribute_to_spells(frame, m, "d")
    assert list(out["symbol"]) == ["ABC", "ABC"] and out["d"].max() == pd.Timestamp("2023-01-01")


def test_earnings_filings_from_main_and_extra_files():
    main = {
        "filings": {
            "recent": {
                "accessionNumber": ["1", "2", "3", "4"],
                "filingDate": ["2017-01-31", "2017-02-01", "2017-02-02", "2017-02-03"],
                "acceptanceDateTime": ["2017-01-31T16:30:00.000Z"] * 4,
                "form": ["8-K", "8-K", "8-K/A", "4"],
                "items": ["2.02,9.01", "5.02", "2.02", ""],
            },
            "files": [],
        }
    }
    extra = {
        "accessionNumber": ["5"],
        "filingDate": ["2016-10-30"],
        "acceptanceDateTime": ["2016-10-30T07:00:00.000Z"],
        "form": ["8-K"],
        "items": ["7.01, 2.02"],
    }
    table = pd.concat([edgar.submissions_table(main), edgar.submissions_table(extra)], ignore_index=True)
    ev = edgar.earnings_filings(table)
    assert sorted(ev["accession"]) == ["1", "5"]


def test_first_tradable_session_rules():
    sessions = expected_sessions(pd.Timestamp("2017-01-03"), pd.Timestamp("2017-01-31"))
    local = pd.Series(
        pd.to_datetime(
            [
                "2017-01-10 07:00",  # before the open: same day
                "2017-01-10 12:00",  # during the session: same day
                "2017-01-10 16:05",  # after the close: next day
                "2017-01-14 09:00",  # Saturday: Tuesday after the MLK holiday
                "2016-12-30 08:00",  # before the first session: unknown
                "2017-01-31 17:00",  # after the last session: unknown
            ]
        )
    )
    s = edgar.first_tradable_session(local, sessions)
    assert list(s.iloc[:4]) == [
        pd.Timestamp(x) for x in ("2017-01-10", "2017-01-10", "2017-01-11", "2017-01-17")
    ]
    assert s.iloc[4:].isna().all()


def test_acceptance_reading_and_filing_date_rule():
    raw = pd.Series(["2017-01-10T18:00:00.000Z"])
    assert edgar.acceptance_local(raw, "eastern").iloc[0] == pd.Timestamp("2017-01-10 18:00")
    assert edgar.acceptance_local(raw, "utc").iloc[0] == pd.Timestamp("2017-01-10 13:00")
    bdays = pd.bdate_range("2017-01-02", "2017-01-31")
    exp = edgar.expected_filing_date(
        pd.Series(pd.to_datetime(["2017-01-10 17:29", "2017-01-10 17:31"])), bdays
    )
    assert list(exp) == [pd.Timestamp("2017-01-10"), pd.Timestamp("2017-01-11")]
