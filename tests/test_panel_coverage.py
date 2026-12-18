import importlib.util
from pathlib import Path

import pandas as pd

spec = importlib.util.spec_from_file_location(
    "panel_coverage", Path(__file__).resolve().parents[1] / "scripts" / "panel_coverage.py"
)
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)


def _setup():
    sessions = pd.bdate_range("2017-01-02", "2021-12-31")
    spells = pd.DataFrame(
        {
            "symbol": ["AAA", "BBB", "CCC"],
            "start": pd.to_datetime(["2015-01-01", "2017-01-01", "2019-01-01"]),
            "end": pd.to_datetime([None, "2019-01-01", None]),
        }
    )
    full = [("AAA", d) for d in sessions]
    bbb = [("BBB", d) for d in sessions if d < pd.Timestamp("2018-01-01")]  # half its spell
    ccc = [("CCC", d) for d in sessions if d >= pd.Timestamp("2019-01-01")]
    bars = pd.DataFrame(full + bbb + ccc, columns=["symbol", "session"])
    return bars, spells, sessions


def test_spell_coverage_and_removal():
    bars, spells, sessions = _setup()
    t = pc.spell_table(bars, spells, sessions).set_index("symbol")
    assert bool(t.loc["AAA", "covered"]) and bool(t.loc["CCC", "covered"])
    assert not bool(t.loc["BBB", "covered"]) and bool(t.loc["BBB", "removed"])
    assert 0.45 < t.loc["BBB", "share"] < 0.55


def test_judge_applies_fixed_thresholds_unchanged():
    bars, spells, sessions = _setup()
    t = pc.spell_table(bars, spells, sessions)
    years = pc.by_year(bars, spells, sessions)
    v = pc.judge(t, years)
    assert years[2018]["covered_share_of_member_days"] < 0.95
    assert v["section5"]["removed_spells_covered"][0] == 0.0
    assert not v["section5_pass"] and not v["probe_pass"]
    assert pc.SECTION5["removed_spells_covered"] == 0.85 and pc.PROBE_USABLE["removed_covered"] == 0.80


def test_main_runs_and_writes(tmp_path, monkeypatch):
    bars, spells, sessions = _setup()
    spy = pd.DataFrame({"symbol": "SPY", "session": sessions})
    bars = pd.concat([bars, spy], ignore_index=True).assign(close=10.0)
    monkeypatch.setattr(pc, "resolve_snapshot", lambda s: s)
    monkeypatch.setattr(
        pc, "load_snapshot", lambda s: ({"snapshot_id": "test"}, {"bars": bars, "membership": spells})
    )
    monkeypatch.setattr(pc, "OUT", tmp_path)
    monkeypatch.setattr(pc, "ROOT", tmp_path)
    assert pc.main([]) == 0
    assert (tmp_path / "panel_coverage__test__2017_2021.json").exists()


def test_market_wide_missing_day_stays_in_the_denominator():
    """A day with no bars for anyone must lower coverage and be reported, not vanish from both
    numerator and denominator as it would if sessions were taken from the panel itself."""
    cal = pc.expected_sessions(pc.CAL_START, pc.CAL_END)
    gone = pd.Timestamp("2019-07-02")
    spells = pd.DataFrame({"symbol": ["AAA"], "start": [pd.Timestamp("2015-01-01")], "end": [pd.NaT]})
    days = [d for d in cal if d != gone]
    bars = pd.DataFrame({"symbol": "AAA", "session": days})
    chk = pc.session_check(bars, cal)
    assert chk["calendar_sessions_with_no_bars"] == ["2019-07-02"] and not chk["agrees"]
    years = pc.by_year(bars, spells, cal)
    assert years[2019]["covered_share_of_member_days"] < 1.0
    assert years[2018]["covered_share_of_member_days"] == 1.0
    t = pc.spell_table(bars, spells, cal)
    assert int(t["member_sessions"].iloc[0]) == int(((cal.year >= 2017) & (cal.year <= 2021)).sum())


def test_session_check_flags_extra_panel_days():
    cal = pc.expected_sessions(pc.CAL_START, pc.CAL_END)
    xmas = pd.Timestamp("2018-12-25")  # market closed
    bars = pd.DataFrame({"symbol": "AAA", "session": [*cal, xmas]})
    chk = pc.session_check(bars, cal)
    assert chk["panel_sessions_not_on_calendar"] == ["2018-12-25"]
    assert chk["calendar_sessions_with_no_bars"] == []
