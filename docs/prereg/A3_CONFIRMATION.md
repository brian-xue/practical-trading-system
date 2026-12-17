# A-3 pre-registration: S&P 500 fundamentals composite, one locked look at 2022-2026

Status: approved by Brian on 2026-12-17 (03:42 UTC), as written; no design change since the draft.
Written 2026-12-17, before any 2022-2026 return of these signals was computed.
`scripts/a3_run.py confirm` refuses to run unless this file is committed, unchanged, and
carries this approval line.

## 1. Question

Does a composite of the S&P 500 profitability family and negative net share issuance,
held as a tilt across non-financial S&P 500 members, (a) still carry information about next
month's returns beyond the eight E-1 price features, and (b) still earn a positive net
return over the same stocks held at equal weight, in 2022-2026, a window these signals
have not seen?

The two parts are judged separately (section 5). Small-cap results from A-2 stay
exploratory and are not part of this test. No signal is added, and no weight is tuned, on
the locked window.

## 2. What was seen before this was written

- **A-2 screen (2017-2021, discovery only):** ten fundamentals signals on three universes
  (30 tests). On the S&P 500, gross profitability, operating profitability, ROA and net share
  issuance passed the Benjamini-Hochberg screen (q <= 0.10). Holm kept ROA and gross
  profitability. No single-signal portfolio reached t >= 2.
- **A-3 discovery (2017-2021, `reports/a3/a3_discovery__20261216-5cad21be81a9.json`, ledger
  A-3-0001 to A-3-0012):**
  - **Correlations:** the three profitability measures correlate 0.43 to 0.64 (mean
    monthly Spearman). Net issuance correlates 0.21 to 0.42 with them.
  - **Composite:** rank IC +0.044 (t 3.7); partial IC given the price features +0.038
    (t 3.7); sector-neutral IC +0.024 (t 2.3).
  - **Primary tilt:** +0.17% a month over the scored stocks at equal weight (t 3.6), with
    tracking error 1.5% a year, turnover about 2% a month and cost drag 0.03% a year.
  - **Same months against the ETFs:** +0.01% a month against QUAL and SPY, +0.18% against
    RSP.
  - **Active return:** loads on the Fama-French profitability factor (RMW, t 14.5).
    Five-factor-plus-momentum alpha is 1.1% a year (t 1.8).
- **Selection bias:** the four signals were chosen on 2017-2021, so the discovery effect is
  an upper bound. A test on that period is not evidence; it was a dress rehearsal of the
  code.
- **Earlier use of the window:** the S&P 500 window 2022-2026 was used by Stage 1 price
  and event research runs: H-2 momentum and low volatility (5 runs), H-4 EDGAR filing
  events (4 runs) and H-6 machine learning (5 runs). No XBRL fundamentals signal has
  touched it, and no exploratory reuse of this signal is logged, so the ledger records
  this look as confirmatory. The author knows how US equities did broadly over
  2022-2026 (for example, the 2022 drawdown). That knowledge is a residual risk this
  design cannot remove.

## 3. Frozen design

- **Universe:** point-in-time S&P 500 members, using the same membership rule as A-2:
  - minimum history 252 sessions;
  - S2-0 corporate-action and price corrections;
  - financial companies (as-of SIC code) excluded;
  - pre-revenue flag set as of each decision date.
- **Signals:** gross profitability, operating profitability, ROA and net share issuance (sign
  negated). Each signal uses the A-2 definitions in `src/pts/features/fundamentals.py`,
  with only values filed before the decision date. Each is ranked among that date's
  eligible non-financial members that have a value, then scaled to [-0.5, 0.5].
- **Composite:** equal weight across two economic families.
  - Profitability family score: the mean of the profitability ranks the stock has.
  - Issuance family score: its net-issuance rank.
  - Composite: the mean of the family scores, re-ranked to [-0.5, 0.5].
- **Missing data (`any_family`):** a stock needs at least one family score. Missing values
  are never filled.
  - This rule was chosen on coverage alone: 99% of member-months against 93% for
    `all_families`. The stricter rule drops 1,533 member-months, mostly manufacturing,
    utilities and services.
  - The two rules gave almost the same discovery results, and the other rule is a
    secondary analysis.
- **Portfolio construction (`tilt`):** every scored, eligible stock is held, with weight
  proportional to its composite rank. Rebalanced at each month end.
- **Benchmark:** the same scored stocks at equal weight, rebalanced monthly. It goes through
  the same simulator with the same costs and fills, so the comparison isolates the signal
  rather than the universe.
- **Execution:** the full simulator (`pts.experiment.run`):
  - fills at the next session's open;
  - 3 bps half spread plus square-root impact;
  - delisting returns as in S2-0 (scenario `primary`);
  - cash at the Ken French risk-free rate.
- **Window:**
  - first decision 2022-01-31;
  - price history from 2020-06-01, for features and eligibility only;
  - last session in the price snapshot (2026-12-11).
  - About 58 full holding months.
- **Snapshots (pinned in the script; the run refuses any other):**
  - facts `20261216-5cad21be81a9`;
  - point-in-time SIC and revenue `20261216-68454a05e4e7`;
  - prices `20261212-8e232d919190`;
  - ETFs and factors `20261217-ff24f0bcbaf4`.
- **Code:** `scripts/a3_run.py` and its modules at the commit that adds the approval line to
  this file.

## 4. Statistics

- **Information (primary):** the monthly partial rank IC of the composite given the eight
  E-1 price features. Newey-West t, one-sided.
- **Economics (primary):** the monthly net return of the tilt minus the scored equal-weight
  benchmark. Newey-West mean and t, one-sided. TOST equivalence at the margin.
- **Economic margin:** ±0.10% a month (1.2% a year).
  - Below this, the active return is too small to justify building and running a
    fundamentals pipeline instead of buying an ETF.
- **Level:** 5%, one-sided, for both primary tests. There is one primary test of each kind,
  so no multiple-testing adjustment applies. Secondaries are descriptive.
- **Power, from the discovery standard error (0.047% a month, 58 months):**
  - the smallest active return detectable with 80% power is 0.14% a month;
  - if the true edge is the discovery estimate (0.17%), power is 97%;
  - if it is half that, which allows for selection, power is 56%.
  - If the true edge is zero, TOST declares equivalence only about a third of the time, so
    "inconclusive" is a likely outcome and will be reported as such.

## 5. Decision rules

- **Information confirmed:** the mean partial IC is above 0 and the one-sided p is at most
  0.05. Otherwise it is not confirmed.
- **Economic reading:**
  - *confirmed*: the mean active return is above 0 and the one-sided p is at most 0.05;
  - *no meaningful edge*: TOST shows the mean within ±0.10% a month at the 5% level;
  - *inconclusive*: anything else.
- **Build or buy (pre-registered secondary that decides the recommendation, not the test):**
  - if the tilt's mean monthly net return minus QUAL's is not positive over the same
    months, the conclusion is that a buyable quality ETF gives the same exposure;
  - in that case the composite is not built into a portfolio candidate, even if the
    economic reading is *confirmed*.
- **What follows:**
  - *Both confirmed and build beats buy:* A-3 becomes a portfolio-level research candidate.
    It goes on to the forward record from 2027 and to portfolio work. There is no paper or
    live trading without a separate approval.
  - *Information confirmed, economics not:* recorded as information without a tradeable
    edge at S&P 500 costs.
  - *Neither confirmed:* the A-2 S&P 500 finding did not hold out of sample, and A-3 is
    closed.
  - In every case no signal, weight or rule is changed and re-tested on 2022-2026. Any
    further look is logged as a reuse and is not confirmatory.

## 6. Secondary analyses (same look, each a logged reuse; descriptive only)

- **Top fifth:** equal weight with a 30% buffer, against the scored equal-weight benchmark.
- **Sector-neutral composite:** demeaned within SIC division, as a tilt. The discovery top
  fifth was 15 points overweight retail; if the sector-neutral active return is not
  positive while the primary's is, the result is reported as mostly a sector bet.
- **Without current-SIC fallback rows** (0.5% of discovery member-months), against its own
  equal-weight benchmark.
- **Costs:** 10 bps half spread, tilt and benchmark both.
- **Delisting:** severe scenario, tilt and benchmark both.
- **Missing data:** the other rule, `all_families`, tilt and its own benchmark.
- **ETF benchmarks**, buy and hold over the same months: SPY, RSP, QUAL, SPHQ.
- **Factor exposures:**
  - Fama-French five factors plus momentum, for the tilt's excess return and for its daily
    active return;
  - alpha is complementary evidence, not a decision rule. The discovery active return was
    mostly RMW.
- **Holdings stability:** turnover, month-to-month name overlap, weight overlap with the
  benchmark.
- **Predictive detail:**
  - rank IC and IC by year;
  - Fama-MacBeth slope with the price features as controls;
  - decile spreads;
  - the two family scores on their own.

## 7. Integrity

- Every portfolio run is logged in `ledger/trials.jsonl` as purpose `locked_validation`.
  The primary run goes first, and each secondary carries a reuse reason and a reuse count.
- The SHA-256 of this file is recorded with each run.
- The full result stays under `runs/locked/` (local). `reports/a3/a3_confirm__*.json` holds
  statistics only.
- If the run fails partway, a rerun needs `--reuse-reason` and is counted. The reason and
  every count are reported.
