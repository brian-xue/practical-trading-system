"""H-7 universe building: fails-file parsing, CUSIP -> ticker mapping, price-series keys and
membership spells from quarterly holdings."""

import io
import zipfile

import pandas as pd

from pts.data.fund_holdings import (
    assign_entities,
    ftd_files_near,
    map_from_ftd,
    normalize_symbol,
    parse_ftd,
    parse_openfigi,
    snapshots_to_spells,
)

T = pd.Timestamp


def _zip(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("cnsfails202312a.txt", text)
    return buf.getvalue()


def test_normalize_symbol():
    assert normalize_symbol("BRK/B") == "BRK.B"
    assert normalize_symbol("brk b") == "BRK.B"
    assert normalize_symbol("BF-A") == "BF.A"
    assert normalize_symbol(" ACME ") == "ACME"
    assert normalize_symbol(None) is None


def test_ftd_files_near_cover_window():
    files = ftd_files_near([T("2023-12-31")], window_days=20)
    assert files == [("202312", "a"), ("202312", "b"), ("202401", "a"), ("202401", "b")]


def test_parse_ftd_skips_header_and_notes():
    text = (
        "SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE\n"
        "20231201|000000001|ACME|1200|ACME CORP|12.5\n"
        "20231204|000000002|BRK/B|10|BERKSHIRE|.\n"
        "Trailer record count 2\n"
    )
    df = parse_ftd(_zip(text))
    assert list(df["symbol"]) == ["ACME", "BRK.B"]
    assert df["settlement_date"].iloc[0] == T("2023-12-01")
    assert pd.isna(df["price"].iloc[1])


def test_map_from_ftd_uses_nearest_row_in_window():
    holdings = pd.DataFrame({"report_date": [T("2023-12-31"), T("2024-03-31")], "cusip": ["C1", "C1"]})
    ftd = pd.DataFrame(
        {
            "cusip": ["C1", "C1", "C1"],
            "settlement_date": [T("2023-11-01"), T("2024-01-05"), T("2024-06-30")],
            "symbol": ["OLD", "NEW", "LATER"],
        }
    )
    m = map_from_ftd(holdings, ftd, window_days=45)
    assert m.set_index("report_date")["symbol"].to_dict() == {T("2023-12-31"): "NEW"}  # 2024-03-31 has none


def test_parse_openfigi_prefers_common_stock():
    resp = [
        {
            "data": [
                {"ticker": "ACME/P", "securityType": "Preferred"},
                {"ticker": "ACME", "securityType": "Common Stock"},
            ]
        },
        {"warning": "No identifier found."},
        {"data": [{"ticker": "XY B", "securityType": "Common Stock", "compositeFIGI": "BBG1"}]},
    ]
    df = parse_openfigi(["C1", "C2", "C3"], resp)
    assert df.set_index("cusip")["symbol"].to_dict() == {"C1": "ACME", "C3": "XY.B"}


def test_assign_entities_merges_cusip_change_and_splits_reused_ticker():
    q = [T("2020-03-31"), T("2020-06-30"), T("2020-09-30"), T("2023-03-31"), T("2023-06-30")]
    mapped = pd.DataFrame(
        [
            (q[0], "OLDCUSIP", "ABC"),
            (q[1], "OLDCUSIP", "ABC"),
            (q[2], "NEWCUSIP", "ABC"),  # same company after a reverse split: next quarter
            (q[3], "OTHERCO", "ABC"),  # another company reusing the ticker years later
            (q[4], "OTHERCO", "ABC"),
            (q[0], "RENAMED", "OLDNM"),
            (q[1], "RENAMED", "NEWNM"),  # ticker change: keyed by the last ticker
        ],
        columns=["report_date", "cusip", "symbol"],
    )
    e = assign_entities(mapped).set_index("cusip")
    assert e.loc["OLDCUSIP", "key"] == e.loc["NEWCUSIP", "key"] == "ABC"
    assert e.loc["OLDCUSIP", "asof"] == q[2]
    assert e.loc["OTHERCO", "key"] == "ABC~202306"
    assert e.loc["OTHERCO", "symbol"] == "ABC" and e.loc["OTHERCO", "asof"] == q[4]
    assert e.loc["RENAMED", "key"] == "NEWNM" and e.loc["RENAMED", "asof"] == q[1]


def test_snapshots_to_spells():
    q = [T("2020-03-31"), T("2020-06-30"), T("2020-09-30"), T("2020-12-31")]
    snap = pd.DataFrame(
        [(q[0], "A"), (q[1], "A"), (q[3], "A"), (q[1], "B"), (q[2], "B"), (q[3], "B")],
        columns=["report_date", "key"],
    )
    sp = snapshots_to_spells(snap, q).set_index(["symbol", "start"])["end"]
    assert sp[("A", q[0])] == q[2]  # held Mar and Jun, absent Sep: member until Sep report
    assert pd.isna(sp[("A", q[3])])  # back in Dec, still held at the last report: open
    assert pd.isna(sp[("B", q[1])])
    assert len(sp) == 3
