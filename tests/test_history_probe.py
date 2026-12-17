import importlib.util
import io
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("history_probe", ROOT / "scripts/history_probe.py")
hp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hp)


def _zip(df):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("supported_tickers.csv", df.to_csv(index=False))
    return b.getvalue()


def test_coverage_and_summary():
    tick = pd.DataFrame(
        {
            "ticker": ["AAA", "BRK-B", "CCC", "CCC"],
            "exchange": "NYSE",
            "assetType": "Stock",
            "priceCurrency": "USD",
            "startDate": ["2000-01-03", "1996-05-09", "2001-01-02", "2015-01-02"],
            "endDate": ["2026-12-01", "2026-12-01", "2010-06-30", "2026-12-01"],
        }
    )
    tt = hp.tiingo_table(_zip(tick))
    assert "BRK.B" in set(tt["symbol"])
    spells = pd.DataFrame(
        {
            "symbol": ["AAA", "BRK.B", "CCC", "DDD"],
            "start": pd.to_datetime(["2005-01-03", "2010-02-16", "2009-01-02", "2012-01-03"]),
            "end": pd.to_datetime([None, None, "2013-01-02", "2014-01-02"]),
        }
    )
    cov = hp.coverage(spells, tt).set_index("symbol")
    assert cov.loc["AAA", "covered"] and cov.loc["BRK.B", "covered"]
    assert cov.loc["CCC", "listed"] and not cov.loc["CCC", "covered"] and cov.loc["CCC", "reused"]
    assert not cov.loc["DDD", "listed"]
    rep = hp.summarise(cov.reset_index(), {"AAA"}, 500, 1000)
    assert rep["symbols"] == 4 and rep["download_estimate"]["months_at_symbol_limit"] == 1
    assert rep["covered_share_of_spells"] == 0.5
    assert cov.loc["CCC", "removed"] and not cov.loc["AAA", "removed"]
    assert not cov.loc["CCC", "ambiguous"]  # the 2015 listing starts after the 2009-2013 spell
    assert rep["removed_spells"] == 2
    assert set(rep["by_year"]) == set(range(2008, 2017))
    assert rep["covered_vs_uncovered"]["uncovered"]["spells"] == 2


def test_delisting_ambiguity_and_xbrl_years():
    tick = pd.DataFrame(
        {
            "ticker": ["EEE", "FFF", "FFF"],
            "exchange": "NYSE",
            "assetType": "Stock",
            "priceCurrency": "USD",
            "startDate": ["2000-01-03", "2000-01-03", "2010-01-04"],
            "endDate": ["2012-03-20", "2016-12-30", "2016-12-30"],
        }
    )
    tt = hp.tiingo_table(_zip(tick))
    spells = pd.DataFrame(
        {
            "symbol": ["EEE", "FFF"],
            "start": pd.to_datetime(["2008-01-02", "2011-01-03"]),
            "end": pd.to_datetime(["2012-03-01", None]),
        }
    )
    cov = hp.coverage(spells, tt).set_index("symbol")
    assert cov.loc["EEE", "delisted_at_removal"] and cov.loc["EEE", "covered"]
    assert cov.loc["FFF", "ambiguous"]
    cov = cov.reset_index().assign(cik=[1, None])
    x = hp.xbrl_by_year(cov, pd.Series({1: pd.Timestamp("2010-05-01")}))
    assert x[2009]["with_xbrl_by_year_end"] == 0.0 and x[2010]["with_xbrl_by_year_end"] == 1.0
    assert x[2012]["with_cik"] == 0.0  # only FFF (no CIK) is a member at the end of 2012


def test_blank_and_na_tickers():
    # Tiingo's list has rows with no ticker, and "NA" is a real symbol that pandas would read as
    # missing by default
    raw = (
        "ticker,exchange,assetType,priceCurrency,startDate,endDate\n"
        ",NYSE,Stock,USD,2001-01-02,2010-06-30\n"
        "NA,NYSE,Stock,USD,2001-01-02,2026-12-01\n"
        "AAA,NYSE,Stock,USD,2001-01-02,2026-12-01\n"
        "NULL,NASDAQ,Stock,USD,2005-01-03,2012-06-29\n"
    )
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("supported_tickers.csv", raw)
    tt = hp.tiingo_table(b.getvalue())
    assert set(tt["symbol"]) == {"NA", "AAA", "NULL"}


def test_period_usability_blocks():
    tick = pd.DataFrame(
        {
            "ticker": ["AAA", "BBB"],
            "exchange": "NYSE",
            "assetType": "Stock",
            "priceCurrency": "USD",
            "startDate": ["2000-01-03", "2000-01-03"],
            "endDate": ["2026-12-01", "2010-12-31"],
        }
    )
    tt = hp.tiingo_table(_zip(tick))
    spells = pd.DataFrame(
        {
            "symbol": ["AAA", "BBB"],
            "start": pd.to_datetime(["2005-01-03", "2005-01-03"]),
            "end": pd.to_datetime([None, "2014-01-02"]),
        }
    )
    cov = hp.coverage(spells, tt)
    cov["cik"] = [1, 2]
    by_year = hp.member_days_by_year(cov)
    xbrl = hp.xbrl_by_year(cov, pd.Series({1: pd.Timestamp("2009-06-30"), 2: pd.Timestamp("2009-06-30")}))
    u = hp.period_usability(cov, by_year, xbrl)
    # BBB's listing ends in 2010 though it stays a member to 2014: 2008-2011 fails on coverage
    assert u["2008_2011"]["usable_price_designs"] is False
    # 2008 has no XBRL yet, so fundamentals fail in the first block whatever the prices
    assert u["2008_2011"]["xbrl_by_year_end"][2008] == 0.0
    assert u["2012_2016"]["removed_spells"] == 1
    assert u["2012_2016"]["removed_spells_covered_share"] == 0.0


def test_miss_reasons():
    tick = pd.DataFrame(
        {
            "ticker": ["GGG", "GGG", "HHH", "III", "JJJ"],
            "exchange": "NYSE",
            "assetType": "Stock",
            "priceCurrency": "USD",
            "startDate": ["2000-01-03", "2011-01-03", None, "2012-06-01", "2000-01-03"],
            "endDate": ["2011-01-02", "2026-12-01", None, "2026-12-01", "2010-06-30"],
        }
    )
    tt = hp.tiingo_table(_zip(tick))
    spells = pd.DataFrame(
        {
            "symbol": ["GGG", "HHH", "III", "JJJ", "KKK"],
            "start": pd.to_datetime(["2009-01-02"] * 5),
            "end": pd.to_datetime([None, None, None, "2014-01-02", None]),
        }
    )
    cov = hp.coverage(spells, tt).set_index("symbol")
    assert not cov["covered"].any()
    assert cov.loc["GGG", "miss_reason"] == "split_listings"
    assert cov.loc["HHH", "miss_reason"] == "listing_dates_missing"
    assert cov.loc["III", "miss_reason"] == "starts_late"
    assert cov.loc["JJJ", "miss_reason"] == "ends_early"
    assert cov.loc["KKK", "miss_reason"] == "not_listed"
    mb = hp.miss_breakdown(cov.reset_index())
    assert sum(mb["spells"].values()) == 5 and mb["removed_spells"]["ends_early"] == 1
    assert len(mb["uncovered_symbols"]) == 5


def test_window_end_is_exclusive():
    # Regression: spell ends are exclusive, and clipping open spells to 2016-12-31 dropped the last
    # day, so no company was a member at the 2016 year end and the 2016 XBRL check came back None.
    tick = pd.DataFrame(
        {
            "ticker": ["AAA", "BBB", "CCC"],
            "exchange": "NYSE",
            "assetType": "Stock",
            "priceCurrency": "USD",
            "startDate": ["2000-01-03"] * 3,
            "endDate": ["2026-12-01"] * 3,
        }
    )
    tt = hp.tiingo_table(_zip(tick))
    spells = pd.DataFrame(
        {
            "symbol": ["AAA", "BBB", "CCC"],
            "start": pd.to_datetime(["2005-01-03"] * 3),
            # still a member; leaves on the last day (member through 2016-12-30); leaves after the window
            "end": pd.to_datetime([None, "2016-12-31", "2017-01-03"]),
        }
    )
    cov = hp.coverage(spells, tt).set_index("symbol")
    assert cov.loc["AAA", "b"] == pd.Timestamp("2017-01-01")
    assert cov.loc["CCC", "b"] == pd.Timestamp("2017-01-01")
    assert cov.loc["BBB", "b"] == pd.Timestamp("2016-12-31")
    assert not cov.loc["AAA", "removed"] and not cov.loc["CCC", "removed"] and cov.loc["BBB", "removed"]
    cov = cov.reset_index().assign(cik=[1, 2, 3])
    x = hp.xbrl_by_year(
        cov,
        pd.Series(
            {1: pd.Timestamp("2010-05-01"), 2: pd.Timestamp("2010-05-01"), 3: pd.Timestamp("2010-05-01")}
        ),
    )
    assert x[2016]["members"] == 2 and x[2016]["with_xbrl_by_year_end"] == 1.0
    by_year = hp.member_days_by_year(cov)
    assert by_year[2016]["spells"] == 3
    u = hp.period_usability(cov, by_year, x)
    assert u["2012_2016"]["xbrl_by_year_end"][2016] == 1.0
    assert u["2012_2016"]["removed_spells"] == 1  # BBB only; CCC left after the window


def test_other_window_is_one_block():
    saved = (hp.START, hp.END, hp.END_EXCL, dict(hp.BLOCKS))
    try:
        hp.set_window(2017, 2021)
        tick = pd.DataFrame(
            {
                "ticker": ["AAA", "BBB"],
                "exchange": "NYSE",
                "assetType": "Stock",
                "priceCurrency": "USD",
                "startDate": ["2000-01-03", "2000-01-03"],
                "endDate": ["2026-12-01", "2018-06-29"],
            }
        )
        tt = hp.tiingo_table(_zip(tick))
        spells = pd.DataFrame(
            {
                "symbol": ["AAA", "BBB"],
                "start": pd.to_datetime(["2010-01-04", "2010-01-04"]),
                "end": pd.to_datetime([None, "2018-07-02"]),
            }
        )
        cov = hp.coverage(spells, tt).set_index("symbol")
        assert cov.loc["AAA", "a"] == pd.Timestamp("2017-01-01") and cov.loc["AAA", "b"] == pd.Timestamp(
            "2022-01-01"
        )
        assert cov.loc["BBB", "removed"] and cov.loc["BBB", "covered"]
        cov = cov.reset_index().assign(cik=[1, 2])
        by_year = hp.member_days_by_year(cov)
        assert set(by_year) == {2017, 2018, 2019, 2020, 2021}
        x = hp.xbrl_by_year(cov, pd.Series({1: pd.Timestamp("2010-05-01"), 2: pd.Timestamp("2010-05-01")}))
        u = hp.period_usability(cov, by_year, x)
        assert list(k for k in u if k != "thresholds") == ["2017_2021"]
        assert u["2017_2021"]["removed_spells"] == 1 and u["2017_2021"]["removed_spells_covered_share"] == 1.0
    finally:
        hp.START, hp.END, hp.END_EXCL = saved[:3]
        hp.BLOCKS = saved[3]
