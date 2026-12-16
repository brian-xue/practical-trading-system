"""A-2: point-in-time SIC, the as-of pre-revenue flag, fundamentals signals and the
multiple-testing helpers."""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pts import evaluate as ev
from pts.data import sic
from pts.features import fundamentals as fu

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


pit = _load("a2_pit_checks")
run = _load("a2_run")


# ----------------------------------------------------------------------------- SIC


def test_sic_classifiers():
    assert sic.is_financial(6022) is True
    assert sic.is_financial(2834) is False
    assert sic.is_financial(None) is None
    assert sic.is_financial("0") is None
    assert sic.division(6798) == "H_finance"
    assert sic.division(2834).startswith("D")
    assert sic.major_group(2834) == "28"
    assert sic.sic_bucket(6022) == "bank"


def _hist():
    sub = pd.DataFrame(
        {
            "cik": [1, 1, 1, 2, 2],
            "filed": [20150301, 20160301, 20160301, 20150301, 20180301],
            "sic": [2834, 6798, 6798, 6022, 6022],
            "form": ["10-K"] * 5,
            "adsh": ["a", "b", "b", "c", "d"],
        }
    )
    return sic.sic_history(sub)


def test_sic_history_dedupes_and_sorts():
    h = _hist()
    assert len(h) == 4
    assert list(h["cik"]) == [1, 1, 2, 2]


def test_pit_sic_uses_filings_strictly_before_the_date():
    h = _hist()
    pairs = pd.DataFrame(
        {
            "cik": [1, 1, 1, 2, 3],
            "date": pd.to_datetime(["2015-03-01", "2016-03-01", "2016-03-02", "2015-03-02", "2020-01-01"]),
        },
        index=[10, 11, 12, 13, 14],
    )
    out = sic.pit_sic(h, pairs)
    assert list(out.index) == [10, 11, 12, 13, 14]
    assert math.isnan(out[10])  # filed on the date: not yet usable
    assert out[11] == 2834  # the 2016 filing is on the date, so the 2015 code holds
    assert out[12] == 6798
    assert out[13] == 6022
    assert math.isnan(out[14])


def test_company_changes_counts_boundary_crossings():
    summary, examples = pit.company_changes(_hist())
    assert summary["companies_with_filings"] == 2
    assert summary["changed_code"] == 1
    assert summary["crossed_financial_boundary"] == 1
    assert examples[0]["cik"] == 1
    assert examples[0]["codes"] == [["2015-03-01", 2834], ["2016-03-01", 6798]]


def test_classification_impact_flags_companies_that_became_financial():
    md = pd.DataFrame(
        {
            "universe": ["u"] * 3,
            "symbol": ["A", "A", "B"],
            "cik": [1, 1, 2],
            "date": pd.to_datetime(["2015-06-30", "2017-06-30", "2017-06-30"]),
            "pit_sic": [2834.0, 6798.0, np.nan],
            "cur_sic": [6798.0, 6798.0, 6022.0],
        }
    )
    out = pit.classification_impact(md, pd.Timestamp("2021-12-31"))["u"]["discovery_2012_2021"]
    assert out["compared"] == 2
    assert out["financial_flag_differs"] == 1
    assert out["non_financial_then_but_financial_today"] == 1
    assert out["pit_known_share"] == pytest.approx(2 / 3)


def test_pre_revenue_flag_is_as_of_the_decision_date():
    first = pd.DataFrame(
        {
            "cik": [1, 2],
            "first_xbrl_filed": pd.to_datetime(["2014-01-10", "2014-01-10"]),
            "first_revenue_filed": pd.to_datetime(["2018-05-01", pd.NaT]),
            "first_revenue_tag": ["Revenues", None],
        }
    )
    md = pd.DataFrame(
        {
            "cik": [1, 1, 1, 2, 1],
            "date": pd.to_datetime(["2016-01-31", "2018-05-01", "2018-05-31", "2016-01-31", "2013-12-31"]),
        }
    )
    out = pit.pre_revenue_flags(md, first)
    assert list(out["asof_state"]) == ["pre_revenue", "pre_revenue", "revenue", "pre_revenue", "no_xbrl_yet"]
    # version 1 used today's knowledge: company 1 would never have been called pre-revenue
    assert list(out["v1_pre_revenue"]) == [False, False, False, True, False]


# ----------------------------------------------------------------------------- fundamentals


def _facts():
    rows = []

    def add(tag, start, end, val, filed, unit="USD", accn=None):
        rows.append(
            {
                "cik": 7,
                "taxonomy": "dei" if tag == "EntityCommonStockSharesOutstanding" else "us-gaap",
                "tag": tag,
                "unit": unit,
                "start": pd.Timestamp(start) if start else pd.NaT,
                "end": pd.Timestamp(end),
                "qtrs": 4 if start else 0,
                "val": float(val),
                "accn": accn or f"{filed}-{tag}",
                "fy": 2019,
                "fp": "FY",
                "form": "10-K",
                "filed": pd.Timestamp(filed),
            }
        )

    for y, (rev, ni, cfo, assets, eq, sh) in {
        2018: (100, 10, 12, 200, 100, 50),
        2019: (120, 15, 14, 220, 110, 55),
    }.items():
        f = f"{y + 1}-02-20"
        add("Revenues", f"{y}-01-01", f"{y}-12-31", rev, f)
        add("CostOfRevenue", f"{y}-01-01", f"{y}-12-31", rev * 0.6, f)
        add("NetIncomeLoss", f"{y}-01-01", f"{y}-12-31", ni, f)
        add("OperatingIncomeLoss", f"{y}-01-01", f"{y}-12-31", ni * 1.3, f)
        add("NetCashProvidedByUsedInOperatingActivities", f"{y}-01-01", f"{y}-12-31", cfo, f)
        add("WeightedAverageNumberOfSharesOutstandingBasic", f"{y}-01-01", f"{y}-12-31", sh, f, "shares")
        add("Assets", None, f"{y}-12-31", assets, f)
        add("AssetsCurrent", None, f"{y}-12-31", assets * 0.4, f)
        add("LiabilitiesCurrent", None, f"{y}-12-31", assets * 0.2, f)
        add("StockholdersEquity", None, f"{y}-12-31", eq, f)
        add("LongTermDebt", None, f"{y}-12-31", 30, f)
        add("EntityCommonStockSharesOutstanding", None, f"{y + 1}-02-10", sh, f, "shares")
    return pd.DataFrame(rows)


def test_annual_values_only_use_values_filed_before_the_date():
    from pts.data import xbrl

    p = fu.prepare(_facts())
    before = fu.annual_values(xbrl.as_known(p, pd.Timestamp("2020-02-20")), pd.Timestamp("2020-02-20"))
    after = fu.annual_values(xbrl.as_known(p, pd.Timestamp("2020-02-21")), pd.Timestamp("2020-02-21"))
    assert before.loc[7, "fy_end"] == pd.Timestamp("2018-12-31")
    assert after.loc[7, "fy_end"] == pd.Timestamp("2019-12-31")
    assert after.loc[7, "revenue_t"] == 120 and after.loc[7, "revenue_p"] == 100
    assert after.loc[7, "shares_out"] == 55


def test_signals_values_and_pre_revenue_rule():
    from pts.data import xbrl

    d = pd.Timestamp("2020-03-31")
    v = fu.annual_values(xbrl.as_known(fu.prepare(_facts()), d), d)
    mcap = pd.Series({7: 550.0})
    s = fu.signals(v, mcap, pd.Series({7: False}))
    assert s.loc[7, "gross_profitability"] == pytest.approx(48 / 220)
    assert s.loc[7, "roa"] == pytest.approx(15 / 220)
    assert s.loc[7, "asset_growth"] == pytest.approx(0.1)
    assert s.loc[7, "book_to_market"] == pytest.approx(110 / 550)
    assert s.loc[7, "earnings_yield"] == pytest.approx(15 / 550)
    assert s.loc[7, "accruals"] == pytest.approx((15 - 14) / 210)
    assert s.loc[7, "net_share_issuance"] == pytest.approx(math.log(55 / 50))
    assert 0 <= s.loc[7, "f_score"] <= 1
    pre = fu.signals(v, mcap, pd.Series({7: True}))
    assert math.isnan(pre.loc[7, "gross_profitability"])
    assert not math.isnan(pre.loc[7, "roa"])


def test_signal_signs_are_pre_registered():
    assert set(fu.SIGNALS) == {
        "gross_profitability",
        "operating_profitability",
        "roa",
        "accruals",
        "asset_growth",
        "book_to_market",
        "earnings_yield",
        "cash_flow_yield",
        "net_share_issuance",
        "f_score",
    }
    assert fu.SIGNALS["accruals"] == -1 and fu.SIGNALS["asset_growth"] == -1
    assert fu.SIGNALS["net_share_issuance"] == -1


# ----------------------------------------------------------------------------- runner pieces


def test_cik_lookup_prefers_the_spell_containing_the_date():
    cmap = pd.DataFrame(
        {
            "symbol": ["A", "A", "B"],
            "start": pd.to_datetime(["2015-01-01", "2019-01-01", "2020-03-01"]),
            "end": pd.to_datetime(["2018-12-31", None, None]),
            "cik": [1, 2, 3],
            "universe": ["u", "u", "u"],
        }
    )
    out = run.cik_lookup(cmap, "u", ["A", "B"], pd.Timestamp("2020-01-31"))
    assert out["A"] == 2
    assert out["B"] == 3  # starts 30 days later, inside the tolerance
    assert "B" not in run.cik_lookup(cmap, "u", ["B"], pd.Timestamp("2019-06-30"))


def test_partial_ic_removes_what_price_features_explain():
    rng = np.random.default_rng(0)
    rows = []
    for d in pd.date_range("2018-01-31", periods=24, freq="ME"):
        n = 200
        f = rng.normal(size=(n, len(run.PRICE_FEATURES)))
        x = f[:, 0] + 0.01 * rng.normal(size=n)  # the signal is just a price feature
        y = f[:, 0] + rng.normal(size=n)
        g = pd.DataFrame(f, columns=run.PRICE_FEATURES).assign(sig=x, label=y)
        g.index = pd.MultiIndex.from_product([[d], [f"s{i}" for i in range(n)]])
        rows.append(g)
    df = pd.concat(rows)
    assert ev.ic_summary(df["sig"], df["label"])["mean"] > 0.4
    pic, _slope = run.partial_and_fm(df, "sig")
    assert abs(pic.mean()) < 0.05


# ----------------------------------------------------------------------------- multiple testing


def test_holm_and_bh():
    p = {"a": 0.01, "b": 0.04, "c": 0.03}
    assert ev.holm(p) == pytest.approx({"a": 0.03, "b": 0.06, "c": 0.06})
    assert ev.benjamini_hochberg(p) == pytest.approx({"a": 0.03, "b": 0.04, "c": 0.04})


def test_deflated_sharpe_falls_with_more_trials():
    rng = np.random.default_rng(1)
    r = pd.Series(rng.normal(0.01, 0.04, 60))
    few = ev.deflated_sharpe(r, [0.0, 0.05, 0.1])
    many = ev.deflated_sharpe(r, list(rng.normal(0, 0.1, 30)))
    assert 0 <= many["dsr"] <= few["dsr"] <= 1


def test_runner_refuses_without_committed_prereg(monkeypatch):
    monkeypatch.setattr(run, "prereg_committed", lambda path=run.PREREG: False)
    assert run.main([]) == 2


def test_pit_sic_mixed_date_resolutions():
    hist = pd.DataFrame(
        {
            "cik": [1, 1],
            "filed": pd.to_datetime(["2019-02-01", "2020-02-01"]).astype("datetime64[ms]"),
            "sic": [2834, 6022],
            "form": ["10-K", "10-K"],
            "adsh": ["a", "b"],
        }
    )
    pairs = pd.DataFrame(
        {"cik": [1, 1], "date": pd.to_datetime(["2019-06-30", "2020-06-30"]).astype("datetime64[us]")}
    )
    assert list(sic.pit_sic(hist, pairs)) == [2834, 6022]
