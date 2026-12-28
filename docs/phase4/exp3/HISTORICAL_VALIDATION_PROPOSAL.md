# Proposal: historical falsification test for Experiment 3 (not run)

Status: proposal only, 2026-12-28. Nothing here has been run. It needs Brian's explicit yes, uses only
free data on his Mac, and must not tune any parameter on historical returns.

## Purpose

Experiment 3 found that dip buying and grids pay only with price-level reversion inside specific
boundaries (SENSITIVITY_BOUNDARIES.md question 1). This proposal asks two questions of real data:

1. Do any candidate assets or spreads show reversion inside those boundaries, measured with its
   uncertainty?
2. Does the frozen candidate CORE70_dip, run unchanged, beat its exposure-matched constant mix on those
   assets by more than the 0.25 pp margin?

It is a falsification test: a clear "no" closes the line; a "yes" justifies only a forward-only
observation proposal, not trading.

## Design

- **Universe written before any data is read:** a small set chosen for an economic reason to revert, for
  example broad index ETFs against a valuation anchor, and two or three ETF pairs with an economic link
  (same exposure, different listing or share class). The list and the reason for each go in a frozen file
  first.
- **Measurement only for question 1:** variance ratios at 1, 3, 6, 12 and 24 months, the half-life and
  deviation volatility of an AR(1) fit to the log price against its anchor, with block-bootstrap intervals.
  Report whether each interval excludes the "does not pay" region; do not search for a window that does.
- **Question 2:** CORE70_dip, DIP_peak_dollar, GRID_geo_fixed and DEV_linear with the parameters frozen in
  `protocol.json`, against an exposure-matched constant mix computed on a separate earlier period, with
  next-open execution and the same costs. Paired block-bootstrap of the yearly differences; Holm correction
  across assets.
- **Periods:** an earlier period for the matched-mix calibration only, a later period for the test; both
  fixed before reading returns. Subperiod stability reported, not used to select.
- **Known biases to report:** survivorship of the chosen ETFs, look-ahead in any valuation anchor,
  dividend and split handling, and the small number of independent reversion episodes.

## What would change the plan

- If reversion intervals exclude the boundary region for every asset: close the dip and grid line.
- If some asset is inside the region and the frozen policies beat the matched mix there: write a
  forward-only observation proposal for that asset, with the same frozen rules.

## Cost

About one session to write the frozen universe and code, one run on Brian's Mac. No paid data.
