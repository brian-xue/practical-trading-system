"""Track A, A-1 follow-up: why revenue is missing (sector check). No returns are computed.

The first A-1 report found recent revenue for about 82% of Russell 2000 members against 95% for
assets. This script finds which companies lack it and why, so a bank and no-revenue rule can be
written before any A-2 signal sees returns:

1. at each year end (2012 to the latest) and for each universe, the members with a CIK but no
   revenue value known before that date for a period ending in the last 15 months (the A-1
   coverage rule);
2. each such company's industry from its SEC SIC code (data.sec.gov submissions file, main part
   only; the SIC is today's, not point in time), grouped into banks, insurance, other finance,
   REITs and real estate, blank checks, biotech and pharma, utilities, other and unknown;
3. for those companies only, companyfacts.zip is read again for other revenue-like tags (bank
   interest and non-interest income, insurance premiums, lease and real-estate revenue, and
   others), to show which tags would fill each gap and which companies report no revenue at all.

Uses the cached companyfacts.zip and the xbrl_fundamentals_v1 snapshot from a1_xbrl_panel.py.
Downloads only the small SEC submissions files it lacks (about 7 a second).
Writes reports/a1/sector_check__<snapshot>.json (statistics and tag names only).

Usage:  uv run python scripts/a1_sector_check.py [--facts-snapshot latest:xbrl_fundamentals_v1]
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
from _env import load_env, redact

from pts.data import edgar, xbrl
from pts.data.store import load_snapshot, resolve_snapshot

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "edgar"
OUT = ROOT / "reports" / "a1"
MAX_AGE_DAYS = 456

# revenue-like tags outside the canonical revenue list, in us-gaap
ALT_REVENUE = [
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
BANK_REVENUE = ("InterestAndDividendIncomeOperating", "NoninterestIncome")

BUCKETS = [
    ("bank", [(6020, 6039)]),
    ("insurance", [(6300, 6411)]),
    ("blank_check", [(6770, 6770)]),
    ("reit", [(6798, 6798)]),
    ("real_estate", [(6500, 6553)]),
    ("other_finance", [(6000, 6799)]),
    ("biotech_pharma", [(2833, 2836), (8731, 8731)]),
    ("utility", [(4900, 4991)]),
]


def sic_bucket(sic) -> str:
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return "unknown"
    for name, ranges in BUCKETS:
        if any(lo <= s <= hi for lo, hi in ranges):
            return name
    return "other"


def sic_of(sec: edgar.SecClient, cik: int) -> str | None:
    """SIC from the main submissions file, cached in the same place and format as
    SecClient.submissions (extra files are not fetched)."""
    path = sec.cache_dir / f"submissions/CIK{cik:010d}.json.gz"
    if path.exists():
        main = json.loads(gzip.decompress(path.read_bytes()))
    else:
        main = sec.get(edgar.SUBMISSIONS_URL.format(cik=cik)).json()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps(main).encode()))
    return str(main.get("sic") or "") or None


def members_on(cmap: pd.DataFrame, d: pd.Timestamp) -> pd.DataFrame:
    live = cmap[(cmap["start"] <= d) & (cmap["end"].isna() | (cmap["end"] >= d))]
    return live.drop_duplicates(["universe", "symbol"])


def recent(facts: pd.DataFrame, d: pd.Timestamp) -> pd.DataFrame:
    known = xbrl.as_known(facts, d)
    return known[(d - known["end"]).dt.days <= MAX_AGE_DAYS]


def missing_revenue(facts: pd.DataFrame, cmap: pd.DataFrame, dates) -> pd.DataFrame:
    """(date, universe, symbol, cik) for members with a CIK and no recent canonical revenue."""
    rows = []
    for d in map(pd.Timestamp, dates):
        have = set(xbrl.canonical(recent(facts, d), "revenue")["cik"].astype(int))
        live = members_on(cmap, d).dropna(subset=["cik"])
        miss = live[~live["cik"].astype(int).isin(have)]
        # members with a CIK in the same universe (fixed 2026-12-16: was counted over all universes)
        n = live.groupby("universe").size()
        rows.append(miss[["universe", "symbol", "cik"]].assign(date=d, members=miss["universe"].map(n)))
    out = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    if len(out):
        out["cik"] = out["cik"].astype(int)
    return out


def alt_facts(zip_path: Path, ciks: set[int]) -> tuple[pd.DataFrame, dict[int, Counter]]:
    """Facts for the alternative revenue tags, plus, per company, every us-gaap duration tag
    with 'Revenue' in its name that it ever reported (for the tag survey)."""
    tags = {("us-gaap", t) for t in ALT_REVENUE}
    frames, survey = [], {}
    for company in xbrl.iter_companyfacts(zip_path, ciks):
        frames.append(xbrl.facts_frame(company, tags=tags))
        cik = int(company.get("cik", 0))
        names = Counter()
        for tag, body in ((company.get("facts") or {}).get("us-gaap") or {}).items():
            if "Revenue" in tag:
                n = sum(len(v) for v in (body.get("units") or {}).values())
                if n:
                    names[tag] = n
        survey[cik] = names
    f = [x for x in frames if len(x)]
    return (pd.concat(f, ignore_index=True) if f else pd.DataFrame(columns=xbrl.COLUMNS)), survey


def explain(miss: pd.DataFrame, facts: pd.DataFrame, alt: pd.DataFrame, survey: dict) -> pd.DataFrame:
    """Add, for each missing (date, company): which alternative tags are known and recent, whether
    the bank formula is possible, and whether the company ever reported canonical revenue, or
    any revenue-like tag (an alternative tag, or any tag with Revenue in its name)."""
    ever_rev = set(xbrl.canonical(facts, "revenue")["cik"].astype(int))
    out = []
    for d, g in miss.groupby("date"):
        r = recent(alt, d) if len(alt) else alt
        by_cik = r.groupby("cik")["tag"].agg(lambda s: sorted(set(s))) if len(r) else pd.Series(dtype=object)
        g = g.copy()
        g["alt_tags"] = g["cik"].map(by_cik).apply(lambda v: v if isinstance(v, list) else [])
        out.append(g)
    res = pd.concat(out, ignore_index=True) if out else miss.assign(alt_tags=[])
    res["bank_formula"] = res["alt_tags"].apply(lambda v: all(t in v for t in BANK_REVENUE))
    res["ever_canonical_revenue"] = res["cik"].isin(ever_rev)
    ever_alt = set(alt["cik"].astype(int)) if len(alt) else set()
    res["ever_any_revenue_tag"] = res["cik"].map(lambda c: bool(survey.get(c)) or c in ever_alt)
    return res


def summarise(res: pd.DataFrame, survey: dict) -> dict:
    def one(g: pd.DataFrame) -> dict:
        tags = Counter(t for v in g["alt_tags"] for t in v)
        return {
            "missing": int(g["cik"].nunique()),
            "by_bucket": g["bucket"].value_counts().to_dict(),
            "filled_by_alt_tag": int((g["alt_tags"].str.len() > 0).sum()),
            "bank_formula_possible": int(g["bank_formula"].sum()),
            "never_any_revenue_tag": int((~g["ever_any_revenue_tag"]).sum()),
            "reported_revenue_before_but_not_recently": int(g["ever_canonical_revenue"].sum()),
            "alt_tags_used": dict(tags.most_common(12)),
        }

    out: dict = {}
    for (u, d), g in res.groupby(["universe", "date"]):
        row = one(g)
        row["members_with_cik"] = int(g["members"].iloc[0])
        out.setdefault(u, {})[str(pd.Timestamp(d).date())] = row
    ciks = set(res["cik"])
    tag_survey = Counter()
    for c in ciks:
        tag_survey.update(set(survey.get(c, {})))
    return {"by_universe_date": out, "revenue_tag_survey_companies": dict(tag_survey.most_common(25))}


def coverage_ex_financials(res: pd.DataFrame, latest: pd.Timestamp) -> dict:
    """Latest-date revenue coverage with financials (SIC 6000-6799) set aside, per universe."""
    out = {}
    g = res[res["date"] == latest]
    for u, x in g.groupby("universe"):
        members = int(x["members"].iloc[0])
        fin = x["bucket"].isin(["bank", "insurance", "other_finance", "reit", "real_estate", "blank_check"])
        out[u] = {
            "members_with_cik": members,
            "missing": len(x),
            "missing_financial": int(fin.sum()),
            "missing_non_financial": int((~fin).sum()),
            "missing_non_financial_never_any_revenue_tag": int((~fin & ~x["ever_any_revenue_tag"]).sum()),
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--per-second", type=float, default=7.0)
    a = ap.parse_args()
    load_env()
    sec = edgar.SecClient(os.getenv("SEC_USER_AGENT", ""), RAW, per_second=a.per_second)
    fman, fds = load_snapshot(resolve_snapshot(a.facts_snapshot))
    facts, cmap, snap = fds["xbrl_facts"], fds["xbrl_cik_map"], fman["snapshot_id"]
    latest = pd.Timestamp(facts["filed"].max()).normalize() + pd.Timedelta(days=1)
    dates = [pd.Timestamp(f"{y}-12-31") for y in range(2012, latest.year)] + [latest]
    print(f"snapshot {snap}: members without recent revenue at {len(dates)} dates ...", flush=True)
    miss = missing_revenue(facts, cmap, dates)
    ciks = set(miss["cik"])
    print(f"  {len(miss):,} member-dates, {len(ciks)} companies", flush=True)

    print("SIC codes (SEC submissions, main file only) ...", flush=True)
    sic, failed = {}, 0
    for i, c in enumerate(sorted(ciks), 1):
        try:
            sic[c] = sic_of(sec, c)
        except Exception as exc:
            failed += 1
            if failed <= 3:
                print(f"  CIK {c}: {type(exc).__name__}: {redact(str(exc))[:100]}", flush=True)
            sic[c] = None
        if i % 250 == 0:
            print(f"  {i}/{len(ciks)}", flush=True)
    miss["sic"] = miss["cik"].map(sic)
    miss["bucket"] = miss["sic"].map(sic_bucket)

    print("companyfacts.zip again for other revenue tags ...", flush=True)
    zpath = RAW / "bulk" / "companyfacts.zip"
    alt, survey = alt_facts(zpath, ciks)
    res = explain(miss, facts, alt, survey)

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "data_snapshot": snap,
        "rule": f"member with a CIK and no canonical revenue known before the date for a period "
        f"ending within {MAX_AGE_DAYS} days (A-1 coverage rule)",
        "sic_note": "SIC is today's code from the SEC submissions file, not point in time",
        "sic_lookup_failures": failed,
        "alt_revenue_tags": ALT_REVENUE,
        "latest_date": str(latest.date()),
        "latest_ex_financials": coverage_ex_financials(res, latest),
        **summarise(res, survey),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"sector_check__{snap}.json"
    path.write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps({"latest_ex_financials": report["latest_ex_financials"]}, indent=1))
    for u, by_d in report["by_universe_date"].items():
        r = by_d[str(latest.date())] if str(latest.date()) in by_d else list(by_d.values())[-1]
        print(
            f"{u}: {r['missing']} of {r['members_with_cik']} missing; {r['by_bucket']}; "
            f"alt tag fills {r['filled_by_alt_tag']}, bank formula {r['bank_formula_possible']}, "
            f"no revenue tag ever {r['never_any_revenue_tag']}"
        )
    print("revenue-like tags among these companies:", list(report["revenue_tag_survey_companies"])[:12])
    print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
