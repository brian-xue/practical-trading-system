import json
import zipfile

import pandas as pd
import pytest

from pts.data import xbrl
from pts.data.availability import availability_rule, lookahead_violations, public_from


def _fact(val, end, filed, accn, form="10-Q", start=None, fy=2021, fp="Q1"):
    d = {"val": val, "end": end, "filed": filed, "accn": accn, "form": form, "fy": fy, "fp": fp}
    if start:
        d["start"] = start
    return d


def _company(cik=1):
    return {
        "cik": cik,
        "entityName": "Example Co",
        "facts": {
            "us-gaap": {
                "Assets": {
                    "units": {
                        "USD": [
                            _fact(100.0, "2021-03-31", "2021-05-01", "a1"),
                            _fact(100.0, "2021-03-31", "2022-02-20", "a4", form="10-K"),
                        ]
                    }
                },
                "LiabilitiesAndStockholdersEquity": {
                    "units": {
                        "USD": [
                            _fact(100.0, "2021-03-31", "2021-05-01", "a1"),
                        ]
                    }
                },
                "Revenues": {
                    "units": {
                        "USD": [
                            _fact(10.0, "2021-03-31", "2021-05-01", "a1", start="2021-01-01"),
                            # restated in a 10-Q/A
                            _fact(12.0, "2021-03-31", "2021-06-15", "a2", form="10-Q/A", start="2021-01-01"),
                            _fact(11.0, "2021-06-30", "2021-08-01", "a3", start="2021-04-01"),
                            _fact(11.0, "2021-09-30", "2021-11-01", "a5", start="2021-07-01"),
                            _fact(
                                50.0,
                                "2021-12-31",
                                "2022-02-20",
                                "a4",
                                form="10-K",
                                start="2021-01-01",
                                fp="FY",
                            ),
                        ]
                    }
                },
                "SalesRevenueNet": {
                    "units": {
                        "USD": [
                            _fact(9.0, "2021-03-31", "2021-05-01", "a1", start="2021-01-01"),
                        ]
                    }
                },
                "NotATrackedTag": {"units": {"USD": [_fact(1.0, "2021-03-31", "2021-05-01", "a1")]}},
            },
            "dei": {
                "EntityCommonStockSharesOutstanding": {
                    "units": {
                        "shares": [
                            _fact(5.0, "2021-04-28", "2021-05-01", "a1"),
                        ]
                    }
                },
            },
        },
    }


@pytest.fixture
def facts():
    return xbrl.facts_frame(_company())


def test_facts_frame_keeps_tracked_tags_and_forms(facts):
    assert "NotATrackedTag" not in set(facts["tag"])
    assert set(facts["form"]) <= set(xbrl.FORMS)
    rev = facts[(facts["tag"] == "Revenues") & (facts["end"] == "2021-12-31")]
    assert rev["qtrs"].iloc[0] == 4
    assert facts[facts["tag"] == "Assets"]["start"].isna().all()


def test_point_in_time_sees_only_values_filed_before(facts):
    rev = lambda f: f[(f["tag"] == "Revenues") & (f["end"] == "2021-03-31")]["val"].tolist()  # noqa: E731
    assert rev(xbrl.as_known(facts, pd.Timestamp("2021-05-01"))) == []  # filed that day: not yet
    assert rev(xbrl.as_known(facts, pd.Timestamp("2021-05-03"))) == [10.0]
    assert rev(xbrl.as_known(facts, pd.Timestamp("2021-07-01"))) == [12.0]  # after the amendment
    assert rev(xbrl.first_reported(facts)) == [10.0]


def test_restatements_counted_with_amendment(facts):
    r = xbrl.restatements(facts)
    assert r["restated_periods"] == 1
    assert r["via_amendment_share"] == 1.0
    assert r["relative_change"]["median"] == pytest.approx(0.2)


def test_canonical_takes_first_tag_in_fallback_order(facts):
    c = xbrl.canonical(xbrl.first_reported(facts), "revenue")
    q1 = c[c["end"] == pd.Timestamp("2021-03-31")]
    assert q1["tag"].unique().tolist() == ["Revenues"]
    use = xbrl.fallback_usage(facts)["revenue"]
    assert use["tag_share"]["Revenues"] == 1.0


def test_consistency_checks(facts):
    c = xbrl.consistency_checks(facts)
    assert c["balance_identity"]["periods"] == 1
    assert c["balance_identity"]["share_off_by_over_0_5pct"] == 0.0
    assert c["flow_additivity"]["revenue"]["fiscal_years_with_3_quarters"] == 1
    assert c["filing_lag_days"]["filed_before_period_end"] == 0
    assert c["signs"]["assets"]["violations"] == 0
    assert c["conflicting_values_in_one_filing"] == 0


def test_coverage_by_universe(facts):
    cmap = pd.DataFrame(
        {
            "symbol": ["EX", "NOCIK"],
            "start": pd.to_datetime(["2020-01-01", "2020-01-01"]),
            "end": [pd.NaT, pd.NaT],
            "cik": pd.array([1, pd.NA], dtype="Int64"),
            "universe": ["u", "u"],
        }
    )
    cov = xbrl.coverage(facts, cmap, [pd.Timestamp("2021-12-31")], ["assets", "revenue"])
    row = cov["u"]["2021-12-31"]
    assert row["members"] == 2 and row["with_cik"] == 0.5 and row["assets"] == 0.5


def test_cross_check_against_fsds(facts):
    sub = pd.DataFrame(
        {
            "adsh": ["a1"],
            "cik": [1],
            "form": ["10-Q"],
            "filed": ["20210501"],
            "accepted": ["2021-04-30 18:05:00.0"],
        }
    )
    num = pd.DataFrame(
        {
            "adsh": ["a1", "a1"],
            "tag": ["Revenues", "Assets"],
            "ddate": ["20210331", "20210331"],
            "qtrs": ["1", "0"],
            "uom": ["USD", "USD"],
            "value": ["10", "100"],
            "segments": [None, None],
            "coreg": [None, None],
        }
    )
    r = xbrl.cross_check(facts, num, sub)
    assert r["matched"] == 2 and r["value_agree_share"] == 1.0
    assert r["filing_timing"]["filed_date_agree_share"] == 1.0
    assert r["filing_timing"]["accepted_after_1730_share"] == 1.0


def test_iter_companyfacts_filters_ciks(tmp_path):
    z = tmp_path / "companyfacts.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("CIK0000000001.json", json.dumps(_company(1)))
        f.writestr("CIK0000000002.json", json.dumps(_company(2)))
    got = [c["cik"] for c in xbrl.iter_companyfacts(z, [2])]
    assert got == [2]


def test_availability_rules_for_new_datasets(facts):
    for name in ("xbrl_facts", "xbrl_cik_map", "cboe_indices", "cboe_put_call"):
        assert availability_rule(name)["status"]
    pub = public_from("xbrl_facts", facts)
    same_day = pd.to_datetime(facts["filed"]).dt.tz_localize("America/New_York") + pd.Timedelta(hours=12)
    assert lookahead_violations(pub, same_day).all()
    vix = pd.DataFrame({"session": pd.to_datetime(["2021-03-01"])})
    t = public_from("cboe_indices", vix).iloc[0].tz_convert("America/New_York")
    assert (t.hour, t.minute) == (16, 15)


def _row(cik, tag, val, end, filed, accn, unit="USD", start=None, form="10-Q", qtrs=None):
    return {
        "cik": cik,
        "taxonomy": "us-gaap",
        "tag": tag,
        "unit": unit,
        "start": pd.Timestamp(start) if start else pd.NaT,
        "end": pd.Timestamp(end),
        "qtrs": qtrs,
        "val": val,
        "accn": accn,
        "fy": 2021,
        "fp": "Q1",
        "form": form,
        "filed": pd.Timestamp(filed),
    }


def test_one_per_period_keeps_latest_usd_row():
    c = pd.DataFrame(
        [
            _row(1, "Assets", 100.0, "2021-03-31", "2021-05-01", "a1"),
            _row(1, "Assets", 101.0, "2021-03-31", "2021-06-01", "a2"),
            _row(1, "Assets", 90.0, "2021-03-31", "2021-07-01", "a3", unit="EUR"),
        ]
    )
    out = xbrl.one_per_period(c)
    assert len(out) == 1
    assert out["val"].iloc[0] == 101.0
    assert out["start"].isna().all()


def test_consistency_checks_tolerate_duplicate_units_and_find_q4():
    rows = [
        # balance sheet reported in two units: used to break the identity join
        _row(1, "Assets", 100.0, "2021-12-31", "2022-02-20", "k1", form="10-K"),
        _row(1, "Assets", 85.0, "2021-12-31", "2022-02-20", "k1", unit="EUR", form="10-K"),
        _row(1, "LiabilitiesAndStockholdersEquity", 100.0, "2021-12-31", "2022-02-20", "k1", form="10-K"),
        _row(1, "Revenues", 400.0, "2021-12-31", "2022-02-20", "k1", start="2021-01-01", form="10-K", qtrs=4),
    ]
    for i, (s, e) in enumerate(
        (("2021-01-01", "2021-03-31"), ("2021-04-01", "2021-06-30"), ("2021-07-01", "2021-09-30"))
    ):
        rows.append(
            _row(1, "Revenues", 100.0, e, pd.Timestamp(e) + pd.Timedelta(days=40), f"q{i}", start=s, qtrs=1)
        )
    out = xbrl.consistency_checks(pd.DataFrame(rows))
    assert out["balance_identity"] == {"periods": 1, "share_off_by_over_0_5pct": 0.0}
    assert out["flow_additivity"]["revenue"]["fiscal_years_with_3_quarters"] == 1
    assert out["flow_additivity"]["revenue"]["share_implied_q4_implausible"] == 0.0


def test_restatement_via_amendment_flagged():
    f = pd.DataFrame(
        [
            _row(1, "Assets", 100.0, "2021-03-31", "2021-05-01", "a1"),
            _row(1, "Assets", 110.0, "2021-03-31", "2021-08-01", "a2", form="10-Q/A"),
            _row(2, "Assets", 50.0, "2021-03-31", "2021-05-01", "b1"),
        ]
    )
    r = xbrl.restatements(f)
    assert r["restated_periods"] == 1 and r["via_amendment_share"] == 1.0
