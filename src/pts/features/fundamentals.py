"""A-2 fundamentals signals, point in time (Stage 2, Track A).

Pre-registration: docs/prereg/A2_FUNDAMENTALS.md. On a decision date d, only XBRL values
filed strictly before d are used (``xbrl.as_known``: a value filed on d is first used the next
day), each at its latest version known on d (restatements filed before d count, later ones do
not).

Fiscal years. The latest fiscal year (FY t) is the latest annual period (about four quarters)
of net income, revenue, operating income or operating cash flow that ended within 456 days
before d; the prior year (FY t-1) is the latest annual period ending 300 to 430 days before
FY t's end. Flows come from those annual periods; balance-sheet values are the instants at
each fiscal-year end. Shares outstanding for market value are the latest cover-page (or
balance-sheet) count with a date on or before d.

Signals (sign: + means a high value is expected to earn more):

  gross_profitability   + (gross profit, or revenue - cost of revenue) / assets        Novy-Marx 2013
  operating_profitability + operating income / book equity (equity > 0)              Fama-French 2015
  roa                   + net income / assets
  accruals              - (net income - operating cash flow) / mean assets            Sloan 1996
  asset_growth          - assets_t / assets_t-1 - 1                                   Cooper-Gulen-Schill 2008
  book_to_market        + book equity / market value (equity > 0)                    Fama-French 1992
  earnings_yield        + net income / market value                                  Basu 1977
  cash_flow_yield       + operating cash flow / market value
  net_share_issuance    - log(weighted shares_t / weighted shares_t-1), both from the
                          latest filing, so split-consistent                         Pontiff-Woodgate 2008
  f_score               + share of Piotroski's nine tests passed, if 7 or more can be
                          computed                                                   Piotroski 2000

Pre-revenue companies (A revenue rule, version 2: no positive revenue-like value filed before d)
get no gross profitability and no gross-margin or asset-turnover F-score test; missing revenue
is never set to zero.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pts.data import xbrl

MAX_AGE_DAYS = 456
PRIOR_MIN_DAYS, PRIOR_MAX_DAYS = 300, 430

SIGNALS: dict[str, int] = {
    "gross_profitability": 1,
    "operating_profitability": 1,
    "roa": 1,
    "accruals": -1,
    "asset_growth": -1,
    "book_to_market": 1,
    "earnings_yield": 1,
    "cash_flow_yield": 1,
    "net_share_issuance": -1,
    "f_score": 1,
}

FLOWS = [
    "revenue",
    "cogs",
    "gross_profit",
    "operating_income",
    "net_income",
    "cfo",
    "shares_weighted_basic",
]
INSTANTS = ["assets", "assets_current", "liabilities_current", "equity", "long_term_debt"]
FY_ANCHORS = ["net_income", "revenue", "operating_income", "cfo"]


def prepare(facts: pd.DataFrame) -> pd.DataFrame:
    """The facts A-2 uses: the needed fields' tags; annual durations (four quarters) and
    instants. Shares outstanding instants are kept separately by ``shares_outstanding``."""
    tags = {t for f in FLOWS + INSTANTS + ["shares_outstanding"] for t in xbrl.CANONICAL[f]["tags"]}
    key = list(zip(facts["taxonomy"], facts["tag"], strict=True))
    f = facts[[k in tags for k in key]]
    annual = f["start"].notna() & (f["qtrs"] == 4)
    instant = f["start"].isna()
    return f[annual | instant].reset_index(drop=True)


def _field(known: pd.DataFrame, field: str) -> pd.DataFrame:
    c = xbrl.canonical(known, field)
    if c.empty:
        return pd.DataFrame(columns=["cik", "end", "val"])
    c = xbrl.one_per_period(c[c["unit"].astype(str).str.startswith(("USD", "shares"))])
    return c[["cik", "end", "val"]]


def annual_values(known: pd.DataFrame, d: pd.Timestamp) -> pd.DataFrame:
    """One row per company with a recent fiscal year: ``<field>_t`` and ``<field>_p`` (prior
    year) for the flows and instants, ``fy_end``, ``shares_out`` and ``shares_date``."""
    d = pd.Timestamp(d)
    vals = {f: _field(known, f) for f in FLOWS + INSTANTS}
    anchors = pd.concat([vals[f] for f in FY_ANCHORS if len(vals[f])], ignore_index=True)
    recent = anchors[(d - anchors["end"]).dt.days.between(0, MAX_AGE_DAYS)]
    if recent.empty:
        return pd.DataFrame()
    fy_t = recent.groupby("cik")["end"].max().rename("fy_end")
    cand = anchors.merge(fy_t, left_on="cik", right_index=True)
    gap = (cand["fy_end"] - cand["end"]).dt.days
    fy_p = cand[gap.between(PRIOR_MIN_DAYS, PRIOR_MAX_DAYS)].groupby("cik")["end"].max().rename("fy_prior")
    out = pd.concat([fy_t, fy_p], axis=1)
    for f, v in vals.items():
        s = v.set_index(["cik", "end"])["val"]
        s = s[~s.index.duplicated(keep="last")]
        for suffix, col in (("t", "fy_end"), ("p", "fy_prior")):
            idx = pd.MultiIndex.from_arrays([out.index, out[col]])
            out[f"{f}_{suffix}"] = s.reindex(idx).to_numpy()
    sh = _field(known, "shares_outstanding")
    sh = sh[(sh["end"] <= d) & (sh["val"] > 0)].sort_values("end").groupby("cik").tail(1)
    sh = sh.set_index("cik")
    out["shares_out"] = sh["val"].reindex(out.index)
    out["shares_date"] = sh["end"].reindex(out.index)
    out.index = out.index.astype(int)
    return out


def _safe_div(a: pd.Series, b: pd.Series, positive: bool = True) -> pd.Series:
    b = b.where(b > 0) if positive else b.where(b != 0)
    return a / b


def f_score(v: pd.DataFrame, pre_revenue: pd.Series) -> pd.Series:
    roa_t = _safe_div(v["net_income_t"], v["assets_t"])
    roa_p = _safe_div(v["net_income_p"], v["assets_p"])
    lev_t = _safe_div(v["long_term_debt_t"], v["assets_t"])
    lev_p = _safe_div(v["long_term_debt_p"], v["assets_p"])
    cr_t = _safe_div(v["assets_current_t"], v["liabilities_current_t"])
    cr_p = _safe_div(v["assets_current_p"], v["liabilities_current_p"])
    gp_t = v["gross_profit_t"].fillna(v["revenue_t"] - v["cogs_t"])
    gp_p = v["gross_profit_p"].fillna(v["revenue_p"] - v["cogs_p"])
    gm_t, gm_p = _safe_div(gp_t, v["revenue_t"]), _safe_div(gp_p, v["revenue_p"])
    at_t, at_p = _safe_div(v["revenue_t"], v["assets_t"]), _safe_div(v["revenue_p"], v["assets_p"])
    no_rev = pre_revenue.reindex(v.index).fillna(False).astype(bool)
    gm_t, at_t = gm_t.where(~no_rev), at_t.where(~no_rev)

    def test(cond: pd.Series, *inputs: pd.Series) -> pd.Series:
        ok = pd.concat(inputs, axis=1).notna().all(axis=1)
        return cond.astype(float).where(ok)

    tests = pd.concat(
        [
            test(roa_t > 0, roa_t),
            test(v["cfo_t"] > 0, v["cfo_t"]),
            test(roa_t > roa_p, roa_t, roa_p),
            test(v["cfo_t"] > v["net_income_t"], v["cfo_t"], v["net_income_t"]),
            test(lev_t < lev_p, lev_t, lev_p),
            test(cr_t > cr_p, cr_t, cr_p),
            test(
                v["shares_weighted_basic_t"] <= v["shares_weighted_basic_p"],
                v["shares_weighted_basic_t"],
                v["shares_weighted_basic_p"],
            ),
            test(gm_t > gm_p, gm_t, gm_p),
            test(at_t > at_p, at_t, at_p),
        ],
        axis=1,
    )
    n = tests.notna().sum(axis=1)
    return tests.mean(axis=1).where(n >= 7)


def signals(v: pd.DataFrame, mcap: pd.Series, pre_revenue: pd.Series) -> pd.DataFrame:
    """Raw signal values per company (index cik). ``mcap``: market value on d, by cik;
    ``pre_revenue``: bool by cik (as of d)."""
    if v.empty:
        return pd.DataFrame(columns=list(SIGNALS))
    mcap = mcap.reindex(v.index)
    no_rev = pre_revenue.reindex(v.index).fillna(False).astype(bool)
    gp = v["gross_profit_t"].fillna(v["revenue_t"] - v["cogs_t"])
    eq_t = v["equity_t"].where(v["equity_t"] > 0)
    avg_assets = (
        pd.concat([v["assets_t"], v["assets_p"]], axis=1).mean(axis=1, skipna=False).fillna(v["assets_t"])
    )
    out = pd.DataFrame(
        {
            "gross_profitability": _safe_div(gp, v["assets_t"]).where(~no_rev),
            "operating_profitability": v["operating_income_t"] / eq_t,
            "roa": _safe_div(v["net_income_t"], v["assets_t"]),
            "accruals": _safe_div(v["net_income_t"] - v["cfo_t"], avg_assets),
            "asset_growth": _safe_div(v["assets_t"], v["assets_p"]) - 1.0,
            "book_to_market": eq_t / mcap.where(mcap > 0),
            "earnings_yield": _safe_div(v["net_income_t"], mcap),
            "cash_flow_yield": _safe_div(v["cfo_t"], mcap),
            "net_share_issuance": np.log(
                _safe_div(v["shares_weighted_basic_t"], v["shares_weighted_basic_p"])
            ),
            "f_score": f_score(v, no_rev),
        },
        index=v.index,
    )
    return out.replace([np.inf, -np.inf], np.nan)
