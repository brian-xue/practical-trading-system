# A-2 pre-registration: screen of ten fundamentals signals (Track A)

Written 2026-12-16, before any A-2 signal was compared with returns. Approval: Brian, 2026-12-16
22:57Z ("Pre-register the fundamentals signals before evaluating returns ... Keep the 2022-2026
confirmation window locked for new fundamentals signals"). Plan: Stage 2 research plan rev 4,
Track A. Runner: `scripts/a2_run.py` (refuses to run unless this file is committed and
unchanged). Signal code: `src/pts/features/fundamentals.py`. Ledger hypothesis id: `A-2`.
Sector and revenue rule: `docs/prereg/A_REVENUE_RULE.md`, version 2.

## 1. Status: discovery screen

A-2 uses only the discovery period. Every price panel ends on 2021-12-31 and each run passes
`pts.locked.check` as a `research` run; the 2022-2026 window stays locked for these signals.
A-2 decides which signals, if any, earn a confirmation run. It confirms nothing itself.
A confirmation (A-3) on the locked window gets its own pre-registration, written before it runs,
with its own primary test, and only for signals that pass the screen below.

A-2 does not use, and does not change, anything in Track E or D-0.

## 2. Data, point in time

- Fundamentals: the A-1 XBRL facts snapshot (`latest:xbrl_fundamentals_v1`). On decision date d
  only values filed strictly before d are used, each at its latest version known on d. A-1
  showed no value used before its filing date and 99.99% agreement with the SEC Financial
  Statement Data Sets.
- Sector: point-in-time SIC from the Financial Statement Data Sets (revenue rule version 2),
  checked first by `scripts/a2_pit_checks.py`, whose report is read before A-2 runs but cannot
  change this design.
- Pre-revenue: as of d (revenue rule version 2).
- Prices and membership: the S&P 500 daily snapshot and the corrected S2-0 small/mid snapshot
  (`20261213-352eb2bc9910`, with the S2-0 delisting, corporate-action and price-correction files
  and N-PORT filing-date availability). Delisted names keep the return a holder got.
- Symbol to company: the A-1 map (Forms 3/4/5), per universe, a spell containing d first, else
  the nearest within 92 days.
- Market value on d: the latest shares-outstanding count dated on or before d (cover page first,
  at most 456 days old) times the raw close on the count's date, carried to d by the adjusted
  price change.

## 3. Universes and periods

| Universe | Members | Decision months | Half spread |
|---|---|---|---|
| S&P 500 | point-in-time constituents | 2017-01 to 2021-11 (59) | 3 bps |
| S&P 400 | IJH holdings, as filed | 2019-10 to 2021-11 (26) | 5 bps |
| Russell 2000 | IWM holdings, as filed, Stage 1 exclusions | 2019-10 to 2021-11 (26) | 10 bps |

Free point-in-time holdings for the mid and small caps start in late 2019, so those two windows
are short. Their tests have little power, and a non-result there is weak evidence of no effect.

Eligibility: the Stage 1 rules (member, a real bar on d, 252 sessions of history). Only
non-financial members enter the cross-sections. Each label is the return from d's close to the
next month-end close.

## 4. Signals (fixed; directions fixed before any test)

Fiscal year t is the latest annual period of net income, revenue, operating income or operating
cash flow that ended at most 456 days before d; t-1 is the annual period ending 300 to 430 days
before it.

| Signal | Definition | Expected sign |
|---|---|---|
| gross_profitability | (gross profit, or revenue - cost of revenue) / assets; skipped if pre-revenue | + |
| operating_profitability | operating income / book equity (equity > 0) | + |
| roa | net income / assets | + |
| accruals | (net income - operating cash flow) / mean assets | - |
| asset_growth | assets_t / assets_t-1 - 1 | - |
| book_to_market | book equity / market value (equity > 0) | + |
| earnings_yield | net income / market value | + |
| cash_flow_yield | operating cash flow / market value | + |
| net_share_issuance | log(weighted shares_t / weighted shares_t-1), both from the latest filing | - |
| f_score | share of Piotroski's nine tests passed, at least seven computable (gross-margin and asset-turnover tests skipped if pre-revenue) | + |

Each signal is ranked monthly among eligible non-financial members with a value, scaled to
[-0.5, 0.5] and multiplied by its sign, so a high value is always the expected winner.

## 5. Primary statistic and screen

**Primary statistic** for each signal and universe (30 tests): the mean monthly partial rank IC,
that is the Spearman correlation of next-month return with the part of the signal's rank that the
eight E-1 price-feature ranks (12-1 and 6-1 month momentum, one-month reversal, 252- and 63-day
volatility, 21-day maximum return, distance from the 52-week high, 63-day dollar volume) do not
explain linearly. Newey-West t, one-sided p in the pre-registered direction.

**Screen:** a signal passes in a universe if its partial IC is positive and its
Benjamini-Hochberg q over all 30 tests is at most 0.10. Holm-adjusted p is also reported.
Passing the screen means "worth a confirmation run", nothing more.

## 6. Also reported (descriptive, not part of the screen)

- Coverage: mean and minimum monthly share of eligible non-financial members with a value, by
  year; share using today's SIC as fallback; pre-revenue share; market-value coverage.
- Plain rank IC (with by-year means), sector-neutral rank IC (signal and return demeaned within
  SIC division), and the Fama-MacBeth slope of the return rank on the signal rank with the eight
  price features as controls.
- Sector exposure: mean share of each SIC division in the top fifth minus its share in the
  universe.
- Economics: top-minus-bottom decile spread, equal and value weighted, with its alpha on market,
  size, value and momentum (Ken French, monthly, compounded between decision dates); and the
  top fifth at equal weight, rebalanced monthly, net of costs (two times the half spread times
  one-way turnover, with turnover measured between target weights), against all eligible
  non-financial members at equal weight: active return with NW t, net Sharpe, turnover and cost
  drag.
- Deflated Sharpe ratio of each top-fifth active return, over the 30 trials.

## 7. What A-2 will not do

- No signal is added, removed, re-signed or redefined after results are seen. A new idea is a
  new pre-registration.
- No combination of signals is built in A-2.
- Financials are not pooled with non-financials; a descriptive financials cross-section, if
  wanted, is a later, separate report.
- Nothing is run on 2022-2026.

## 8. Ledger

One `A-2` trial per signal and universe (30), purpose `research`, with the facts, auxiliary and
price snapshot ids, the git commit, the primary statistic, its BH q and the screen result.
Report: `reports/a2/a2_screen__<facts snapshot>.json`, statistics only.
