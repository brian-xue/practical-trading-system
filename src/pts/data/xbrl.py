"""XBRL fundamentals, point in time (Stage 2, Track A, experiment A-1).

Source: the SEC's companyfacts bulk file (every XBRL fact each company has filed, one JSON per
company). Each value carries the accession number, form and SEC ``filed`` date of the filing
that reported it. A figure restated in a later filing appears again with that filing's date,
so the history of what was known when is kept.

Point in time: a value is usable from the end of its ``filed`` day (availability rule
``xbrl_facts``), so a decision on day t uses only values filed on or before t - 1 session.
The panel takes, for each (company, concept, period), the latest value filed on or before the
as-of date (``as_known``); ``first_reported`` gives the original value instead.

Concepts are a fixed list chosen before any return was computed (the inputs of the plan's
Track A signals). Canonical fields take the first available tag of an ordered list, because
firms tag the same line differently; how often each fallback is used is reported.
"""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Iterable, Iterator
from pathlib import Path

import numpy as np
import pandas as pd

FORMS = ("10-K", "10-K/A", "10-Q", "10-Q/A", "10-KT", "10-KT/A", "10-QT", "10-QT/A")

# canonical field -> ordered (taxonomy, tag) fallbacks; "instant" fields have no duration
CANONICAL: dict[str, dict] = {
    "assets": {"kind": "instant", "tags": [("us-gaap", "Assets")]},
    "assets_current": {"kind": "instant", "tags": [("us-gaap", "AssetsCurrent")]},
    "liabilities": {"kind": "instant", "tags": [("us-gaap", "Liabilities")]},
    "liabilities_current": {"kind": "instant", "tags": [("us-gaap", "LiabilitiesCurrent")]},
    "liabilities_and_equity": {"kind": "instant", "tags": [("us-gaap", "LiabilitiesAndStockholdersEquity")]},
    "equity": {
        "kind": "instant",
        "tags": [
            ("us-gaap", "StockholdersEquity"),
            ("us-gaap", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"),
        ],
    },
    "cash": {
        "kind": "instant",
        "tags": [
            ("us-gaap", "CashAndCashEquivalentsAtCarryingValue"),
            ("us-gaap", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"),
        ],
    },
    "long_term_debt": {
        "kind": "instant",
        "tags": [("us-gaap", "LongTermDebtNoncurrent"), ("us-gaap", "LongTermDebt")],
    },
    "shares_outstanding": {
        "kind": "instant",
        "tags": [("dei", "EntityCommonStockSharesOutstanding"), ("us-gaap", "CommonStockSharesOutstanding")],
    },
    "revenue": {
        "kind": "duration",
        "tags": [
            ("us-gaap", "Revenues"),
            ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
            ("us-gaap", "SalesRevenueNet"),
            ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"),
            # added 2026-12-16 after the first A-1 coverage report (pre-2018 product/service
            # sales, banks, utilities); listed last so earlier choices don't change
            ("us-gaap", "SalesRevenueGoodsNet"),
            ("us-gaap", "SalesRevenueServicesNet"),
            ("us-gaap", "RevenuesNetOfInterestExpense"),
            ("us-gaap", "RegulatedAndUnregulatedOperatingRevenue"),
        ],
    },
    "cogs": {
        "kind": "duration",
        "tags": [
            ("us-gaap", "CostOfRevenue"),
            ("us-gaap", "CostOfGoodsAndServicesSold"),
            ("us-gaap", "CostOfGoodsSold"),
        ],
    },
    "gross_profit": {"kind": "duration", "tags": [("us-gaap", "GrossProfit")]},
    "operating_income": {"kind": "duration", "tags": [("us-gaap", "OperatingIncomeLoss")]},
    "net_income": {"kind": "duration", "tags": [("us-gaap", "NetIncomeLoss"), ("us-gaap", "ProfitLoss")]},
    "cfo": {
        "kind": "duration",
        "tags": [
            ("us-gaap", "NetCashProvidedByUsedInOperatingActivities"),
            ("us-gaap", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"),
        ],
    },
    "capex": {"kind": "duration", "tags": [("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipment")]},
    "depreciation": {
        "kind": "duration",
        "tags": [
            ("us-gaap", "DepreciationDepletionAndAmortization"),
            ("us-gaap", "DepreciationAndAmortization"),
        ],
    },
    "rnd": {"kind": "duration", "tags": [("us-gaap", "ResearchAndDevelopmentExpense")]},
    "interest_expense": {"kind": "duration", "tags": [("us-gaap", "InterestExpense")]},
    "income_tax": {"kind": "duration", "tags": [("us-gaap", "IncomeTaxExpenseBenefit")]},
    "eps_basic": {"kind": "duration", "tags": [("us-gaap", "EarningsPerShareBasic")]},
    "eps_diluted": {"kind": "duration", "tags": [("us-gaap", "EarningsPerShareDiluted")]},
    "shares_weighted_basic": {
        "kind": "duration",
        "tags": [("us-gaap", "WeightedAverageNumberOfSharesOutstandingBasic")],
    },
}
TAGS: set[tuple[str, str]] = {t for spec in CANONICAL.values() for t in spec["tags"]}

# Revenue-like tags outside the canonical revenue list (us-gaap). Used only for the A-2
# pre_revenue flag, never as revenue values (docs/prereg/A_REVENUE_RULE.md, rule 5). Same list
# as the A-1 sector check (scripts/a1_sector_check.py).
ALT_REVENUE_TAGS = [
    "InterestAndDividendIncomeOperating",
    "NoninterestIncome",
    "InterestIncomeExpenseNet",
    "InterestAndFeeIncomeLoansAndLeases",
    "InterestIncomeExpenseAfterProvisionForLoanLoss",
    "PremiumsEarnedNet",
    "OperatingLeasesIncomeStatementLeaseRevenue",
    "OperatingLeaseLeaseIncome",
    "LeaseIncome",
    "RealEstateRevenueNet",
    "OilAndGasRevenue",
    "RevenueMineralSales",
    "HealthCareOrganizationRevenue",
    "ElectricUtilityRevenue",
    "FinancialServicesRevenue",
    "ContractsRevenue",
    "BrokerageCommissionsRevenue",
    "InvestmentBankingRevenue",
    "LicensesRevenue",
    "RevenueFromCollaborativeArrangementExcludingRevenueFromContractWithCustomer",
    "TechnologyServicesRevenue",
    "FranchisorRevenue",
]
REVENUE_LIKE_TAGS: set[tuple[str, str]] = set(CANONICAL["revenue"]["tags"]) | {
    ("us-gaap", t) for t in ALT_REVENUE_TAGS
}

COLUMNS = [
    "cik",
    "taxonomy",
    "tag",
    "unit",
    "start",
    "end",
    "qtrs",
    "val",
    "accn",
    "fy",
    "fp",
    "form",
    "filed",
]


def iter_companyfacts(zip_path: Path, ciks: Iterable[int] | None = None) -> Iterator[dict]:
    """One parsed company JSON at a time from the companyfacts bulk zip."""
    wanted = None if ciks is None else {int(c) for c in ciks}
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            if not name.endswith(".json"):
                continue
            if wanted is not None:
                try:
                    if int(Path(name).stem.removeprefix("CIK")) not in wanted:
                        continue
                except ValueError:
                    continue
            with z.open(name) as f:
                yield json.load(io.TextIOWrapper(f, encoding="utf-8"))


def _qtrs(start: pd.Series, end: pd.Series) -> pd.Series:
    days = (end - start).dt.days
    return (days / 91.3).round().astype("Int64")


def facts_frame(
    company: dict, tags: set[tuple[str, str]] | None = None, forms: tuple[str, ...] = FORMS
) -> pd.DataFrame:
    """The company's facts for the chosen tags and forms, one row per (value, filing)."""
    tags = TAGS if tags is None else tags
    cik = int(company.get("cik", 0))
    rows = []
    for tax, concepts in (company.get("facts") or {}).items():
        for tag, body in concepts.items():
            if (tax, tag) not in tags:
                continue
            for unit, items in (body.get("units") or {}).items():
                for it in items:
                    if it.get("form") not in forms:
                        continue
                    rows.append(
                        (
                            cik,
                            tax,
                            tag,
                            unit,
                            it.get("start"),
                            it.get("end"),
                            it.get("val"),
                            it.get("accn"),
                            it.get("fy"),
                            it.get("fp"),
                            it.get("form"),
                            it.get("filed"),
                        )
                    )
    if not rows:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.DataFrame(
        rows,
        columns=[
            "cik",
            "taxonomy",
            "tag",
            "unit",
            "start",
            "end",
            "val",
            "accn",
            "fy",
            "fp",
            "form",
            "filed",
        ],
    )
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df["qtrs"] = _qtrs(df["start"], df["end"])
    df["val"] = pd.to_numeric(df["val"], errors="coerce")
    df["fy"] = pd.to_numeric(df["fy"], errors="coerce").astype("Int64")
    return df[COLUMNS].dropna(subset=["end", "filed", "val"]).drop_duplicates()


KEY = ["cik", "taxonomy", "tag", "unit", "start", "end"]


def _key_frame(facts: pd.DataFrame) -> pd.DataFrame:
    # start is NaT for instants; group on a filled copy so NaT keys group together
    return facts.assign(start=facts["start"].fillna(pd.Timestamp("1900-01-01")))


def first_reported(facts: pd.DataFrame) -> pd.DataFrame:
    """The original value of each (company, concept, unit, period): the earliest filing."""
    f = _key_frame(facts).sort_values(["filed", "accn"])
    out = f.groupby(KEY, sort=False).head(1)
    return out.assign(start=out["start"].where(out["start"] > pd.Timestamp("1900-01-01")))


def as_known(facts: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """The latest value of each period filed strictly before ``as_of`` (a value filed on day d
    is usable from the end of d, so a decision on day d itself does not see it)."""
    f = _key_frame(facts[facts["filed"] < pd.Timestamp(as_of).normalize()]).sort_values(["filed", "accn"])
    out = f.groupby(KEY, sort=False).tail(1)
    return out.assign(start=out["start"].where(out["start"] > pd.Timestamp("1900-01-01")))


def restatements(facts: pd.DataFrame, rel_tol: float = 1e-6) -> dict:
    """How often a reported value changes in a later filing, and by how much."""
    f = _key_frame(facts).sort_values(["filed", "accn"])
    g = f.groupby(KEY, sort=False)
    first, last = g["val"].transform("first"), g["val"].transform("last")
    n_vals = g["val"].transform("nunique")
    changed = (n_vals > 1) & ((last - first).abs() > rel_tol * first.abs().clip(lower=1.0))
    ch = f[changed]
    later_amend = ch["form"].astype(str).str.endswith("/A") & (ch.groupby(KEY, sort=False).cumcount() > 0)
    keys = ch.assign(_amend=later_amend).groupby(KEY, sort=False)
    per_key = keys.agg(first=("val", "first"), last=("val", "last"), amended=("_amend", "any"))
    n_keys = g.ngroups
    if per_key.empty:
        return {"periods": int(n_keys), "restated_periods": 0, "restated_share": 0.0}
    rel = ((per_key["last"] - per_key["first"]).abs() / per_key["first"].abs().replace(0, np.nan)).dropna()
    by_amend = per_key["amended"]
    by_tag = per_key.reset_index().groupby("tag").size().sort_values(ascending=False)
    return {
        "periods": int(n_keys),
        "restated_periods": len(per_key),
        "restated_share": float(len(per_key) / n_keys) if n_keys else 0.0,
        "via_amendment_share": float(by_amend.mean()),
        "relative_change": {
            "median": float(rel.median()) if len(rel) else None,
            "p90": float(rel.quantile(0.9)) if len(rel) else None,
            "share_over_5pct": float((rel > 0.05).mean()) if len(rel) else None,
        },
        "top_tags": {k: int(v) for k, v in by_tag.head(10).items()},
    }


def canonical(facts: pd.DataFrame, field: str) -> pd.DataFrame:
    """Rows for one canonical field: per (company, period), the value of the first tag in the
    fallback list that the company reported for that period, with the tag used. Where the
    chosen tag has more than one row for the period (units, filings), all are kept; callers
    that need one value per period pick it."""
    spec = CANONICAL[field]
    order = pd.DataFrame(
        [(a, b, i) for i, (a, b) in enumerate(spec["tags"])], columns=["taxonomy", "tag", "priority"]
    )
    f = facts.merge(order, on=["taxonomy", "tag"], how="inner")
    if f.empty:
        return f.assign(field=field)
    k = _key_frame(f)
    best = k.groupby(["cik", "start", "end"])["priority"].transform("min")
    out = k[k["priority"] == best].assign(field=field)
    return out.assign(start=out["start"].where(out["start"] > pd.Timestamp("1900-01-01")))


def one_per_period(c: pd.DataFrame) -> pd.DataFrame:
    """One value per (company, start, end): the latest-filed row (USD before other units)."""
    k = _key_frame(c).assign(_usd=(c["unit"] != "USD").astype(int))
    k = k.sort_values(["_usd", "filed", "accn"], ascending=[True, False, False])
    out = k.drop_duplicates(["cik", "start", "end"]).drop(columns="_usd")
    return out.assign(start=out["start"].where(out["start"] > pd.Timestamp("1900-01-01")))


def fallback_usage(facts: pd.DataFrame) -> dict:
    """Per canonical field: share of company-periods served by each tag, and companies whose
    tag changes between consecutive fiscal years (a break a signal must bridge)."""
    out = {}
    fr = first_reported(facts)
    for field in CANONICAL:
        c = canonical(fr, field)
        if c.empty:
            out[field] = {"periods": 0}
            continue
        per = c.drop_duplicates(["cik", "start", "end"])
        share = per["tag"].value_counts(normalize=True)
        annual = per[(per["qtrs"] == 4) | (CANONICAL[field]["kind"] == "instant")].sort_values(["cik", "end"])
        switches = annual.groupby("cik")["tag"].apply(lambda s: int((s != s.shift()).iloc[1:].sum()))
        out[field] = {
            "periods": len(per),
            "companies": int(per["cik"].nunique()),
            "tag_share": {k: float(v) for k, v in share.items()},
            "companies_switching_tag": int((switches > 0).sum()),
        }
    return out


def consistency_checks(facts: pd.DataFrame) -> dict:
    """Accounting identities and timing on first-reported values from original filings."""
    fr = first_reported(facts)
    out: dict = {}
    inst = fr[fr["start"].isna()]
    a = one_per_period(canonical(inst, "assets")).set_index(["cik", "end"])["val"]
    le = one_per_period(canonical(inst, "liabilities_and_equity")).set_index(["cik", "end"])["val"]
    j = pd.concat([a.rename("a"), le.rename("le")], axis=1, join="inner").dropna()
    rel = (j["a"] - j["le"]).abs() / j["a"].abs().replace(0, np.nan)
    out["balance_identity"] = {
        "periods": len(j),
        "share_off_by_over_0_5pct": float((rel > 0.005).mean()) if len(j) else None,
    }
    flows = {}
    for field in ("revenue", "net_income"):
        c = one_per_period(canonical(fr, field))
        fy = c[c["qtrs"] == 4][["cik", "start", "end", "val"]]
        q = c[c["qtrs"] == 1][["cik", "start", "end", "val"]]
        m = fy.merge(q, on="cik", suffixes=("", "_q"))
        m = m[(m["start_q"] >= m["start"] - pd.Timedelta(days=7)) & (m["end_q"] <= m["end"])]
        g = m.groupby(["cik", "start", "end"]).agg(
            n=("val_q", "size"), qsum=("val_q", "sum"), fy=("val", "first")
        )
        g = g[g["n"] == 3]  # Q4 is usually not tagged on its own
        q4 = g["fy"] - g["qsum"]
        bad = (q4.abs() > 2 * g["fy"].abs()) & (g["fy"].abs() > 0)
        flows[field] = {
            "fiscal_years_with_3_quarters": len(g),
            "share_implied_q4_implausible": float(bad.mean()) if len(g) else None,
        }
    out["flow_additivity"] = flows
    orig = fr[~fr["form"].str.endswith("/A")]
    lag = (orig["filed"] - orig["end"]).dt.days
    is_k = orig["form"].str.startswith("10-K")
    out["filing_lag_days"] = {
        "filed_before_period_end": int((lag < 0).sum()),
        "10-K": {
            "median": float(lag[is_k].median()) if is_k.any() else None,
            "share_over_120": float((lag[is_k] > 120).mean()) if is_k.any() else None,
        },
        "10-Q": {
            "median": float(lag[~is_k].median()) if (~is_k).any() else None,
            "share_over_75": float((lag[~is_k] > 75).mean()) if (~is_k).any() else None,
        },
    }
    signs = {}
    for field, rule in (("assets", "> 0"), ("revenue", ">= 0"), ("shares_outstanding", "> 0")):
        c = canonical(fr, field)
        bad = (c["val"] <= 0) if rule == "> 0" else (c["val"] < 0)
        signs[field] = {"rule": rule, "rows": len(c), "violations": int(bad.sum())}
    out["signs"] = signs
    dup = facts.groupby(["accn", *KEY], dropna=False)["val"].nunique()
    out["conflicting_values_in_one_filing"] = int((dup > 1).sum())
    return out


def coverage(
    facts: pd.DataFrame,
    cik_map: pd.DataFrame,
    dates: Iterable[pd.Timestamp],
    fields: list[str],
    max_age_days: int = 456,
) -> dict:
    """For member stocks on each date (``cik_map``: symbol, start, end, cik, universe), the share
    with a CIK and with a value of each field known before that date for a period that ended
    within ``max_age_days`` (15 months)."""
    out: dict = {}
    for d in dates:
        d = pd.Timestamp(d)
        known = as_known(facts, d)
        recent = known[(d - known["end"]).dt.days <= max_age_days]
        have_field = {f: set(canonical(recent, f)["cik"].astype(int)) for f in fields}
        for u, g in cik_map.groupby("universe"):
            live = g[(g["start"] <= d) & (g["end"].isna() | (g["end"] >= d))].drop_duplicates("symbol")
            if live.empty:
                continue
            mapped = live.dropna(subset=["cik"])
            ciks = mapped["cik"].astype(int)
            row = {"members": len(live), "with_cik": float(len(mapped) / len(live))}
            for f in fields:
                row[f] = float(ciks.isin(have_field[f]).sum() / len(live))
            out.setdefault(u, {})[str(d.date())] = row
    return out


def cross_check(facts: pd.DataFrame, fsds_num: pd.DataFrame, fsds_sub: pd.DataFrame) -> dict:
    """Agreement with the SEC Financial Statement Data Sets (a second, independently built
    SEC product) on the same filings: same accession, tag, period end, duration and unit."""
    sub = fsds_sub[["adsh", "cik"]].drop_duplicates()
    num = fsds_num.merge(sub, on="adsh")
    if "segments" in num.columns:
        num = num[num["segments"].isna() | (num["segments"] == "")]
    if "coreg" in num.columns:
        num = num[num["coreg"].isna() | (num["coreg"] == "")]
    num = num.assign(
        end=pd.to_datetime(num["ddate"].astype(str), format="%Y%m%d", errors="coerce"),
        qtrs=pd.to_numeric(num["qtrs"], errors="coerce").astype("Int64"),
        value=pd.to_numeric(num["value"], errors="coerce"),
    )
    f = facts.assign(qtrs=facts["qtrs"].fillna(0).astype("Int64"))
    m = f.merge(
        num, left_on=["accn", "tag", "end", "qtrs", "unit"], right_on=["adsh", "tag", "end", "qtrs", "uom"]
    )
    if m.empty:
        return {"matched": 0}
    rel = (m["val"] - m["value"]).abs() / m["value"].abs().clip(lower=1.0)
    in_filings = f[f["accn"].isin(set(num["adsh"]))]
    timing = {}
    if {"filed", "accepted"} <= set(fsds_sub.columns):
        s = fsds_sub[["adsh", "filed", "accepted"]].drop_duplicates("adsh")
        s = s.assign(
            filed_fsds=pd.to_datetime(s["filed"].astype(str), format="%Y%m%d", errors="coerce"),
            accepted=pd.to_datetime(s["accepted"], errors="coerce"),
        )
        ff = f.drop_duplicates("accn")[["accn", "filed"]].merge(s, left_on="accn", right_on="adsh")
        late = ff["accepted"].dt.hour * 60 + ff["accepted"].dt.minute >= 17 * 60 + 30
        timing = {
            "filings": len(ff),
            "filed_date_agree_share": float((ff["filed_x"] == ff["filed_fsds"]).mean()) if len(ff) else None,
            "filed_before_fsds_share": float((ff["filed_x"] < ff["filed_fsds"]).mean()) if len(ff) else None,
            "accepted_after_1730_share": float(late.mean()) if len(ff) else None,
            "accepted_date_after_filed_share": float((ff["accepted"].dt.normalize() > ff["filed_x"]).mean())
            if len(ff)
            else None,
        }
    return {
        "filing_timing": timing,
        "companyfacts_rows_in_these_filings": len(in_filings),
        "matched": len(m),
        "match_share": float(len(m) / len(in_filings)) if len(in_filings) else None,
        "value_agree_share": float((rel < 1e-6).mean()),
        "value_disagree_examples": m.loc[rel >= 1e-6, ["cik_x", "tag", "end", "qtrs"]]
        .head(5)
        .astype(str)
        .to_dict("records"),
    }
