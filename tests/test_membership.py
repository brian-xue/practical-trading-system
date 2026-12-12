import pandas as pd

from pts.data.membership import (
    compare_sources,
    intervals,
    members_on,
    normalise_ticker,
    parse_changes_csv,
    parse_wikipedia_current,
    universe_on,
)

CSV = """date,tickers
2015-01-02,"AAA,BBB,BF.B"
2016-03-01,"AAA,CCC,BF-B"
2016-03-01,"AAA,CCC,BF.B,DDD"
2017-06-15,"CCC,BF.B,DDD,BBB"
"""


def test_parse_keeps_last_row_per_date_and_normalises():
    c = parse_changes_csv(CSV)
    assert list(c.index) == list(pd.to_datetime(["2015-01-02", "2016-03-01", "2017-06-15"]))
    assert c.iloc[1] == frozenset({"AAA", "CCC", "BF.B", "DDD"})
    assert normalise_ticker(" brk-b ") == "BRK.B"


def test_members_on_is_point_in_time():
    c = parse_changes_csv(CSV)
    assert members_on(c, "2016-02-29") == frozenset({"AAA", "BBB", "BF.B"})
    assert members_on(c, "2016-03-01") == frozenset({"AAA", "CCC", "BF.B", "DDD"})


def test_intervals_handle_leaving_and_rejoining():
    c = parse_changes_csv(CSV)
    sp = intervals(c)
    bbb = sp[sp.symbol == "BBB"].reset_index(drop=True)
    assert len(bbb) == 2
    assert bbb.loc[0, "end"] == pd.Timestamp("2016-03-01") and bbb.loc[1, "end"] is pd.NaT
    assert universe_on(sp, "2016-02-29") == ["AAA", "BBB", "BF.B"]
    assert universe_on(sp, "2017-06-15") == ["BBB", "BF.B", "CCC", "DDD"]
    # spells ending on or before the cut-off are dropped
    assert "AAA" not in set(intervals(c, start="2017-07-01").symbol)


def test_universe_from_spells_matches_change_rows_on_every_change_date():
    c = parse_changes_csv(CSV)
    sp = intervals(c)
    for d, members in c.items():
        assert set(universe_on(sp, d)) == set(members)


def test_wikipedia_parser_reads_first_table_only():
    text = """intro
{| class="wikitable sortable" id="constituents"
|-
| {{NyseSymbol|MMM}} || [[3M]]
|-
| {{NasdaqSymbol|AAPL}} || [[Apple]]
|-
| {{NyseSymbol|BRK.B}} || [[Berkshire]]
|}
{| class="wikitable" id="changes"
| {{NyseSymbol|OLD}}
|}"""
    assert parse_wikipedia_current(text) == frozenset({"MMM", "AAPL", "BRK.B"})


def test_compare_sources_counts_daily_differences():
    a = parse_changes_csv(CSV)
    b = parse_changes_csv(CSV.replace('"CCC,BF.B,DDD,BBB"', '"CCC,BF.B,DDD"'))
    d = compare_sources(a, b, "2017-06-14", "2017-06-16")
    assert d.tolist() == [0, 1, 1]


def _bars(sym, days, close=100.0):
    return pd.DataFrame({"symbol": sym, "session": pd.DatetimeIndex(days), "close": close})


def test_spell_coverage_counts_member_sessions_only():
    from pts.data.coverage import member_day_coverage, spell_coverage, splice_suspects

    sessions = pd.bdate_range("2020-01-01", "2020-01-31")
    spells = pd.DataFrame(
        {
            "symbol": ["A", "B"],
            "start": pd.to_datetime(["2020-01-01", "2020-01-15"]),
            "end": pd.to_datetime(["2020-01-10", None]),
        }
    )
    bars = pd.concat([_bars("A", sessions[:5]), _bars("B", sessions)])  # A misses Jan 8, 9
    cov = spell_coverage(bars, spells, sessions).set_index("symbol")
    assert cov.loc["A", "expected"] == 7 and cov.loc["A", "covered"] == 5 and cov.loc["A", "left_index"]
    assert cov.loc["B", "coverage"] == 1.0 and not cov.loc["B", "left_index"]
    by_year = member_day_coverage(bars, spells, sessions)
    assert abs(by_year[2020] - (5 + 13) / (7 + 13)) < 1e-12

    spliced = pd.concat([_bars("C", sessions[:5], 10.0), _bars("C", sessions[-3:], 40.0)])
    s = splice_suspects(spliced, sessions=sessions, gap_sessions=10)
    assert set(s["kind"]) == {"jump", "gap"}
