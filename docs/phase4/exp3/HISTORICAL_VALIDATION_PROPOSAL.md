# Proposal: historical falsification tests for Experiment 3 (not run)

Status: proposal only, revision 2, 2026-12-28. Nothing here has been run. It needs Brian's explicit yes,
uses only free data on his Mac, and must not tune any parameter on historical returns. Revision 1 is kept
in git history. This revision uses the corrected parameterization, per-policy boundaries, the additional
benchmarks from the CORE70_dip reassessment, a power check and explicit inconclusive outcomes, and splits
single-asset reversion from relative value.

## What changed from revision 1

- Reversion is measured as a half-life and a **stationary** deviation SD σ_X, not an innovation
  volatility (BOUNDARIES_V2.md section 1).
- Each policy is judged against **its own** boundary map in (h, σ_X), not a shared threshold.
- CORE70_dip is compared with four benchmarks, not one.
- Every test has three possible outcomes: supported, rejected, inconclusive. A required power check
  decides beforehand which outcomes the data can deliver.
- Single-asset mean reversion and relative value are two separate designs, A and B, with separate frozen
  universes and separate decisions.

## Design A: single-asset reversion around an anchor

**Questions.**

1. Does any candidate asset show reversion inside a policy's paying region, measured with its uncertainty?
2. On those assets, does the policy, run unchanged, beat its benchmarks by more than the 0.25 pp margin?

**Universe, frozen before any data is read.** A small set with a stated economic reason to revert against
a named anchor, for example broad index ETFs against a valuation measure published at the time. The list,
the anchor and the reason for each go in a frozen file first.

**Measurement (question 1).**

- Fit the log price minus the anchor as an AR(1) and report the half-life h and σ_X, each with a
  block-bootstrap interval. Report σ_X directly; do not report the innovation volatility as a deviation
  size.
- Variance ratios at 1, 3, 6, 12 and 24 months, with intervals, and the implied monthly and yearly
  autocorrelation from the fitted model.
- Place the joint interval of (h, σ_X) on each policy's map in V2_TABLES.md. The outcome per asset and
  policy is: **inside** (the whole interval lies in that policy's region A), **outside** (the whole
  interval lies in its regions 0 or L, or in the no-reversion cell), or **inconclusive** (anything else).
- Also report the volatility of the anchor itself: the maps assume a fair value whose volatility is known,
  and the paying region shrinks quickly as it rises at long half-lives.

**Policy test (question 2), only for assets marked inside.**

- Policies, with the parameters frozen in `protocol.json`: DIP_peak_dollar, GRID_geo_fixed, DEV_linear,
  CORE70_dip and CORE70_grid.
- Benchmarks: an exposure-matched constant mix rebalanced monthly; buy-and-hold; a passive hold whose
  initial weight matches the policy's mean exposure; and, for CORE70_dip, a 70% hold with 30% cash. The
  weights are calibrated on an earlier period than the test.
- Decomposition for CORE70_dip, as in CORE70_DIP_ROBUSTNESS.md: timing (policy minus passive hold at the
  same exposure) and cash retained (that passive hold minus buy-and-hold). The claim being tested is the
  timing term.
- Measures: mean log growth difference (primary), log of mean terminal wealth, drawdown and time
  underwater. Realized profit is shown, not used.
- Next-open execution, the same cost model, whole shares at the account size stated in the frozen file.
- Statistics: paired block-bootstrap intervals of the yearly differences; Holm correction across assets
  and policies.
- Outcome per asset and policy: **supported** if the corrected interval for the timing term lies above
  +0.25 pp; **rejected** if it lies below +0.25 pp; **inconclusive** otherwise.

**Power check, before any return is read.** With the planned history length, compute by simulation from
the boundary model the width of the interval for (h, σ_X) and for the yearly difference. If a policy's
interval would be wider than its whole paying region, or the difference interval wider than about 1 pp,
the test can only end inconclusive for that policy; say so in the frozen file and drop it from question 2
rather than run a test that cannot decide. As a guide, the spread of d across single ten-year paths is about 45 times (the square
root of 2,000) the 2,000-path standard errors in V2_TABLES.md, a median of about 0.9 pp a year (0.25 to
6 pp across cells). One asset's decade can therefore resolve the strong-reversion cells but not the cells near the
margin.

## Design B: relative value between linked assets (separate proposal)

The same structure applied to a spread rather than a price: two or three ETF pairs with an economic link
(same exposure, different listing or share class), frozen before any data is read. The spread is measured
the same way (h, σ_X of the log spread, variance ratios), and the policy is a deviation rule on the spread
with its matched benchmark. Spread reversion is a different claim from single-asset reversion. Its result
does not count for or against design A, and design A's does not count for B. It needs its own frozen file
and its own yes.

## Periods and biases

- An earlier period is used only for benchmark calibration, a later period for the test; both are fixed
  before returns are read. Subperiod stability is reported, not used to select.
- Report: survivorship of the chosen ETFs, look-ahead in any valuation anchor, dividend and split handling,
  and the small number of independent reversion episodes, which limits power more than the number of days.

## Decisions the results lead to

- **Every asset outside for a policy:** close that policy's line.
- **Inconclusive:** record it as inconclusive and close the line unless a longer or independent sample is
  available; do not rerun with a different window.
- **Inside and supported:** write a forward-only observation proposal for that asset with the same frozen
  rules. Not trading.
- **Inside but rejected:** the reversion exists but the policy does not capture it after costs; close the
  policy, keep the measurement.

## Cost

About one session per design to write the frozen file, the power check and the code, and one run on
Brian's Mac. No paid data.
