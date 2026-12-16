# D-0 locked validation: 3-month VRP forecast of SPY (pre-registration)

Written 2026-12-16, before any 2022-2026 value of this signal or its forecasts was computed.
Approved direction: Brian, 2026-12-16 ("Locked test and forward record"). This file is
committed before the run; the run records its SHA-256 in the ledger, so the rules cannot
change after the look.

## What is being tested

One claim, from the D-0 discovery results (2009-2021, reports/d0/vrp__20261216-6b6023884906.json
and the post-hoc check reports/d0/vrp_diagnostic__20261216-6b6023884906.json): the 3-month
variance risk premium built from VIX3M and a HAR forecast of SPY variance predicts the next
3 months of SPY excess return out of sample.

The D-0 overlay results are not retested. Their pre-registered reading (no evidence that
implied volatility adds information to either sleeve) stands whatever this test finds.

## What has and hasn't been seen

- This signal has never been computed on 2022-2026 (locked-window access log:
  reports/locked/reuse.json lists no access for it).
- SPY's 2022-2026 prices are not unseen: Stage 1 runs on the same fixed ETF list saw them,
  and the market history of those years is common knowledge. This is a first look at the
  signal, not a blind period.
- The ledger marks the run confirmatory only if no exploratory access to this signal exists.

## Data

Snapshot 20261216-6b6023884906 (etf_cboe_v1), unchanged: Cboe VIX3M daily closes, Tiingo
adjusted SPY closes from 1993, Ken French daily risk-free rate. No new download.

## Signal (unchanged from D-0, code at the commit that adds this file)

At each month-end session t: `vrp_har = VIX3M(t)² / 4 − HAR forecast of SPY variance over the
next 63 sessions`, using `pts.strategies.vrp.signals(..., horizon_months=3)` exactly as in the
D-0 discovery run. The HAR model is fitted on data before t only.

## Target

SPY excess return over the 3 calendar months after t: compounded monthly SPY return (month-end
adjusted close to month-end adjusted close) minus the compounded Ken French risk-free rate,
months t+1 to t+3. A target counts only if all three months have both SPY and risk-free data
in the snapshot; forecasts without a complete target are dropped and the count is reported.

## Forecasts evaluated

Month-ends from 2022-01-31 to the last month-end whose 3-month target ends on or before
2026-12-31 and is complete (expected about 2026-08-31, about 56 overlapping monthly forecasts,
about 19 non-overlapping quarters).

## Model and benchmark (identical to the D-0 out-of-sample R²)

For each forecast date t: OLS of target on vrp_har (with intercept) on all pairs from
2009-09-30 on whose target was complete by t (that is, pairs with forecast date at most t − 3
months). Benchmark: the mean target over the same pairs. No refitting choices, no other
signals, no transformation of the signal.

## Primary test and decision rule

- Out-of-sample R² (Campbell-Thompson): `1 − Σ(y − ŷ_vrp)² / Σ(y − ŷ_mean)²` over the
  evaluated forecasts.
- Clark-West test of equal predictive accuracy (adjusted MSPE difference), Newey-West
  standard error with lag 3, one-sided.

**Confirmed** if the Clark-West t ≥ 1.645 and the out-of-sample R² > 0.
**Not confirmed** otherwise.

## Reported but not decisive

1. Out-of-sample R² with the coefficients frozen at their 2021-12-31 estimate.
2. Slope of target on vrp_har over the evaluated forecasts (Newey-West lag 3) and its sign.
3. Out-of-sample R² for each of the three non-overlapping quarterly samples.
4. Forecast and realized values by year (2022, 2023, 2024, 2025, 2026).

## Limits stated in advance

- Power is low: about 19 independent quarters. "Not confirmed" is weak evidence against the
  claim; "confirmed" is the stronger outcome.
- One look. A second look at this signal on this window would need a recorded reason and is
  counted (pts.locked).
- No trading, paper or live. Nothing here is a strategy; the forward record (below) adds
  dated forecasts only.

## Forward record (from 2027)

From the first session of 2027, one record per month, kept in private storage with only its
SHA-256 in ledger/forward_hashes.jsonl (pts.forward):

- data through the last session of the month (that session's Cboe and SPY closes);
- written after that close and before the next session's 09:30 New York open; the next session
  is the record's decision date;
- contents: the vrp_har value, the 3-month SPY excess return forecast from the model above fitted
  on all complete pairs from 2009-09-30, the benchmark mean, and the pre-registered D-0 3-month
  exposure (0 to 1) as the SPY weight, for information only;
- the forward record is evaluated with the same out-of-sample R² and Clark-West test once at least
  24 monthly forecasts have complete targets (no earlier verdict).
