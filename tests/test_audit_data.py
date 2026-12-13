"""Stage 1 audit fixes: membership only after it was public (P0-1) and delisting returns (P0-2)."""

import json

import numpy as np
import pandas as pd
import pytest

from pts.data.availability import load_filing_dates, shift_spells
from pts.data.delisting import apply_delisting_returns, classify_endings, scenario_returns
from pts.data.panel import member_mask

T = pd.Timestamp
FILED = {T("2019-09-30"): T("2019-11-25"), T("2019-12-31"): T("2020-02-26"), T("2020-03-31"): T("2020-05-28")}


def _spells():
    return pd.DataFrame(
        {
            "symbol": ["AAA", "BBB", "CCC"],
            "start": [T("2019-09-30"), T("2019-09-30"), T("2019-12-31")],
            "end": [T("2019-12-31"), pd.NaT, T("2020-03-31")],
        }
    )


def test_period_end_is_unchanged():
    pd.testing.assert_frame_equal(shift_spells(_spells(), "period_end"), _spells())


def test_filing_date_moves_both_boundaries():
    s = shift_spells(_spells(), "filing_date", filing_dates=FILED).set_index("symbol")
    assert s.loc["AAA", "start"] == T("2019-11-25") and s.loc["AAA", "end"] == T("2020-02-26")
    assert s.loc["BBB", "start"] == T("2019-11-25") and pd.isna(s.loc["BBB", "end"])
    assert s.loc["CCC", "start"] == T("2020-02-26") and s.loc["CCC", "end"] == T("2020-05-28")


def test_no_membership_before_it_was_public():
    """The look-ahead guard: under filing_date or a 60-day lag, no session before the filing
    date of the report that listed a stock counts it as a member."""
    sessions = pd.bdate_range("2019-09-01", "2020-07-31")
    for mode, kw in (("filing_date", {"filing_dates": FILED}), ("lag_days", {"lag_days": 60})):
        m = member_mask(shift_spells(_spells(), mode, **kw), sessions)
        for sym, start in (("AAA", T("2019-09-30")), ("BBB", T("2019-09-30")), ("CCC", T("2019-12-31"))):
            public = FILED[start] if mode == "filing_date" else start + pd.Timedelta(days=60)
            assert not m.loc[m.index < public, sym].any(), (mode, sym)
            assert m.loc[m.index >= public, sym].any(), (mode, sym)
    # the Stage 1 behaviour does count AAA on 2019-10-31, before the 2019-11-25 filing
    assert member_mask(_spells(), sessions).at[T("2019-10-31"), "AAA"]


def test_lag_days_and_errors():
    s = shift_spells(_spells(), "lag_days", lag_days=60).set_index("symbol")
    assert s.loc["AAA", "start"] == T("2019-11-29")
    with pytest.raises(ValueError):
        shift_spells(_spells(), "filing_date", filing_dates={T("2019-09-30"): T("2019-11-25")})
    with pytest.raises(ValueError):
        shift_spells(_spells(), "filing_date", filing_dates={**FILED, T("2019-09-30"): T("2019-09-01")})
    with pytest.raises(ValueError):
        shift_spells(_spells(), "lag_days")
    with pytest.raises(ValueError):
        shift_spells(_spells(), "tomorrow")


def test_load_filing_dates_uses_latest_original(tmp_path):
    p = tmp_path / "f.json"
    rows = [
        {"form": "NPORT-P", "report_date": "2019-09-30", "filing_date": "2019-11-25"},
        {"form": "NPORT-P", "report_date": "2019-09-30", "filing_date": "2019-11-27"},
        {"form": "NPORT-P/A", "report_date": "2019-09-30", "filing_date": "2020-01-10"},
    ]
    p.write_text(json.dumps({"funds": {"IWM": rows}}))
    assert load_filing_dates(p, "iwm") == {T("2019-09-30"): T("2019-11-27")}


def _prices():
    idx = pd.bdate_range("2019-01-01", periods=400)
    rng = np.random.default_rng(0)
    walk = lambda s: 20 * np.exp(np.cumsum(rng.normal(0, s, len(idx))))  # noqa: E731
    c = pd.DataFrame(
        {"LIVE": walk(0.02), "BUST": walk(0.02), "DEAL": walk(0.02), "OLD": walk(0.02)}, index=idx
    )
    c["NEW"] = np.nan
    c.loc[idx[300:], "BUST"] = np.nan
    c.loc[idx[280:300], "BUST"] = np.linspace(3.0, 0.5, 20)  # collapses below $1
    c.loc[idx[300:], "DEAL"] = np.nan
    c.loc[idx[270:300], "DEAL"] = 31.0 + np.r_[0, 0.01].repeat(15)  # pinned to a deal price
    c.loc[idx[250:], "OLD"] = np.nan
    c.loc[idx[255:], "NEW"] = 25.0
    return c


def test_classify_endings_and_scenarios():
    c = _prices()
    spells = pd.DataFrame({"symbol": list(c.columns), "start": T("2019-01-01"), "end": pd.NaT})
    hold = pd.DataFrame(
        {
            "key": ["OLD", "NEW", "LIVE", "BUST", "DEAL"],
            "cusip": ["111111111", "111111111", "222222222", "333333333", "444444444"],
            "report_date": [
                T("2019-09-30"),
                T("2020-03-31"),
                T("2020-06-30"),
                T("2020-01-31"),
                T("2020-01-31"),
            ],
        }
    )
    e = classify_endings(c, spells, hold).set_index("symbol")["cls"]
    assert e["LIVE"] == "still_trading"
    assert e["BUST"] == "distress_like"
    assert e["DEAL"] == "acquisition_like"
    assert e["OLD"] == "ticker_change"
    r = scenario_returns(classify_endings(c, spells, hold), "primary")
    assert r == {"BUST": -0.55}
    assert scenario_returns(classify_endings(c, spells, hold), "none") == {}
    with pytest.raises(ValueError):
        scenario_returns(classify_endings(c, spells, hold), {"bankrupt": -1.0})


def test_apply_delisting_returns():
    c = _prices()
    ff = c.ffill()
    out = apply_delisting_returns(ff, c, {"BUST": -1.0, "DEAL": -0.3})
    last = c["BUST"].last_valid_index()
    assert (out.loc[out.index > last, "BUST"] == 0.0).all()
    assert out.loc[last, "BUST"] == c.loc[last, "BUST"]
    d_last = c["DEAL"].last_valid_index()
    assert np.allclose(out.loc[out.index > d_last, "DEAL"], 0.7 * c.loc[d_last, "DEAL"])
    pd.testing.assert_series_equal(out["LIVE"], ff["LIVE"])
