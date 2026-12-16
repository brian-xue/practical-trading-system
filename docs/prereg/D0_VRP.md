# D-0 pre-registration: refined variance risk premium overlays

Written 2026-12-16, before any D-0 data was downloaded or any run was made. Plan rev 4,
Track D-0, as approved by Brian on 2026-12-13. Config: `configs/experiments/d0_vrp.yaml`.
Code: `src/pts/strategies/vrp.py`, `scripts/d0_vrp.py`.

## Question

Does implied volatility add information about future equity returns beyond our own
volatility forecast? The test is whether a VRP built from VIX and a HAR forecast improves an
existing sleeve more than (1) a VRP built from trailing realised variance and (2) HAR sizing
with no options input, and more than (3) the sleeve left alone.

## Data

- Cboe daily closes of VIX, VIX3M (and VIX9D, VVIX, SKEW, put/call, downloaded and checked
  but not used in these tests). Public from 16:15 New York on the session date.
- SPY daily history from Tiingo (the whole history, used only for the HAR fit and rank
  burn-in), the six H-1 ETFs, and Ken French's risk-free rate.
- Discovery window only: first decision 2008-01-31, data to 2021-12-31. 2022-2026 stays
  locked and is not touched by these runs.

## Signals (on each month-end session)

| Name | Definition, horizon h of 1 or 3 months |
|---|---|
| `vrp_har` (hypothesis) | implied variance minus the HAR forecast of SPY realised variance over the next 21 or 63 sessions |
| `vrp_trailing` (control 1) | implied variance minus SPY realised variance over the past 21 or 63 sessions |
| `har_vol` (control 2) | minus the HAR forecast variance (no options input) |
| `none` (control 3) | sleeve unmodified |

Implied variance: VIX²/12 for h = 1, VIX3M²/4 for h = 3 (index values in percent, divided
by 100 first). Realised variance: squared daily log returns of SPY. HAR: Corsi (2009) on
squared returns, expanding-window OLS refitted on each date, only targets fully observed by
that date, at least 504 fitting rows (`src/pts/forecast/vol.py`, unchanged from H-3).

## Mapping from signal to exposure

- Exposure on a month end = the signal's percentile rank among all month-end values up to
  and including that one, from 0 to 1, once at least 36 month-end values exist.
- h = 3: the mean of the last three monthly exposures (three overlapping tranches).
- Direction: a higher VRP means a higher expected equity premium, so more exposure; for
  `har_vol`, lower forecast variance means more exposure.
- The sleeve's own target weights are multiplied by the exposure, so gross never goes above
  the sleeve's. Before the rank exists the exposure is 0.5.
- Decisions use closes up to the month-end session; fills at the next session's open
  (`fill: next_open`). Costs, band and cash rate as in H-1: half spread 2 bps (DBC 5 bps),
  impact coefficient 0.1, no-trade band 0.02, idle cash earns the Ken French risk-free rate.

## Sleeves

- Equity sleeve: SPY at weight 1, rebalanced monthly.
- Crisis sleeve: H-1 v1 exactly as in Stage 1 (trend on SPY, EFA, IEF, TLT, GLD, DBC with a
  10% portfolio vol target). This test is secondary: the VRP direction comes from equity
  evidence, and no direction is claimed for the crisis sleeve.

## Trials

2 sleeves x 2 horizons x 3 signals + 2 unmodified sleeves = 14 D-0 trials, each logged.
No parameter in this document is changed after a result is seen; any later variant is a new,
logged trial with its own document.

## Measures (all monthly, 2008-2021 evaluation)

Overlay comparisons for a horizon start the month after every arm of that horizon has a
defined exposure: VIX3M starts in December 2007 and the rank needs 36 months, so the 3-month
comparisons start at the end of 2010; the 1-month ones start in 2008. The unmodified sleeve is
compared over the same months. Out-of-sample R² counts only forecasts made in 2008-2021
(earlier data is used for fitting only).

1. **Predictive regressions** of SPY's excess return over the next h months on each signal at
   the month end, overlapping monthly observations, Newey-West t with h lags; and the
   out-of-sample R² against the expanding mean (Campbell and Thompson 2008), forecasts from an
   expanding regression starting with 60 months.
2. **Incremental information:** the regression of the next h-month excess return on
   `vrp_har` and the HAR forecast variance together, and on `vrp_har` and `vrp_trailing`
   together (Newey-West t of the `vrp_har` coefficient).
3. **Overlay economics:** net Sharpe, mean, vol and max drawdown of every arm; alpha of each
   overlay's monthly excess return on the unmodified sleeve's (Newey-West t); alpha of the
   `vrp_har` overlay on each control overlay; turnover and costs.
4. **Equivalence:** a TOST on the monthly return difference between the `vrp_har` overlay and
   each control, at the volatility of the `vrp_har` overlay matched (the control scaled to the
   same realised vol), margin 0.25% a month.

## Reading rules

- `vrp_har` **adds information** on a sleeve and horizon only if (a) its overlay's alpha on
  the unmodified sleeve has t >= 2, (b) its alpha on **both** control overlays has t >= 2 and
  (c) the incremental-regression coefficient has t >= 2.
- If (a) holds but (b) fails against `har_vol`, the gain is volatility timing that our own
  forecast already captures; the options data then add nothing for this use.
- If every comparison with the controls passes the TOST, the VRP and the controls are
  treated as equivalent at that margin.
- 14 trials on one window: any t near 2 is weak evidence. A positive reading here is
  discovery evidence only; confirmation needs a pre-registered locked-window run (2022-2026)
  and then the forward record.

## Out of scope

Selling options or holding short-volatility products. No paid data. No paper or live trading.

## Addendum, 2026-12-16 (data fact found at download, before any D-0 run)

Cboe's VIX3M history file starts on 2009-09-18, not in December 2007 as written under
Measures. Nothing else changes: the common-window rule above still applies, so the 3-month
comparisons start at the first month-end on which every 3-month arm has a defined exposure
(about the end of 2012, after 36 months of VIX3M history). Signals, mappings, trials,
margins and reading rules are unchanged. The Cboe quality report for snapshot
20261216-6b6023884906 records the start date.
