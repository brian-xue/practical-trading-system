import json
import sys
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import a1_sector_check as sc

from pts.data import xbrl


def _f(val, end, filed, start):
    return {
        "val": val,
        "end": end,
        "filed": filed,
        "accn": f"a{filed}",
        "form": "10-Q",
        "fy": 2021,
        "fp": "Q1",
        "start": start,
    }


def _company(cik, tags):
    return {
        "cik": cik,
        "facts": {
            "us-gaap": {
                t: {"units": {"USD": [_f(5.0, "2021-03-31", "2021-05-01", "2021-01-01")]}} for t in tags
            }
        },
    }


def test_sic_bucket():
    assert sc.sic_bucket("6022") == "bank"
    assert sc.sic_bucket(6798) == "reit"
    assert sc.sic_bucket("6211") == "other_finance"
    assert sc.sic_bucket("2836") == "biotech_pharma"
    assert sc.sic_bucket("3571") == "other"
    assert sc.sic_bucket(None) == "unknown"


def test_missing_revenue_explained(tmp_path):
    companies = {
        1: _company(1, ["Revenues"]),  # has revenue
        2: _company(2, ["InterestAndDividendIncomeOperating", "NoninterestIncome"]),  # bank
        3: _company(3, ["ResearchAndDevelopmentExpense"]),  # pre-revenue
    }
    z = tmp_path / "companyfacts.zip"
    with zipfile.ZipFile(z, "w") as f:
        for c, body in companies.items():
            f.writestr(f"CIK{c:010d}.json", json.dumps(body))
    facts = pd.concat([f for b in companies.values() if len(f := xbrl.facts_frame(b))], ignore_index=True)
    cmap = pd.DataFrame(
        {
            "symbol": ["A", "B", "C"],
            "start": pd.to_datetime(["2020-01-01"] * 3),
            "end": [pd.NaT] * 3,
            "cik": pd.array([1, 2, 3], dtype="Int64"),
            "universe": ["u"] * 3,
        }
    )
    d = pd.Timestamp("2021-12-31")
    miss = sc.missing_revenue(facts, cmap, [d])
    assert sorted(miss["cik"]) == [2, 3]
    miss["bucket"] = miss["cik"].map({2: "bank", 3: "biotech_pharma"})
    alt, survey = sc.alt_facts(z, set(miss["cik"]))
    res = sc.explain(miss, facts, alt, survey).set_index("cik")
    assert res.loc[2, "bank_formula"] and not res.loc[3, "bank_formula"]
    assert not res.loc[3, "ever_any_revenue_tag"]
    out = sc.summarise(res.reset_index(), survey)["by_universe_date"]["u"]["2021-12-31"]
    assert out["missing"] == 2 and out["bank_formula_possible"] == 1 and out["never_any_revenue_tag"] == 1
    ex = sc.coverage_ex_financials(res.reset_index(), d)["u"]
    assert (
        ex["members_with_cik"] == 3
        and ex["missing_financial"] == 1
        and ex["missing_non_financial_never_any_revenue_tag"] == 1
    )
