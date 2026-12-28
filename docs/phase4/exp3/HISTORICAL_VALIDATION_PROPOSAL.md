# Proposal: historical falsification tests for Experiment 3 (not run)

Status: proposal only, revision 3, 2026-12-28, amended the same day (stage 4 outcome definitions and an
exposure-gap rule; CORRECTIONS_V3_2026-12-28.md section 8). Nothing here has been run. It needs Brian's explicit yes,
uses only free data on his Mac, and must not tune any parameter on historical returns. Revisions 1 and 2
are kept in git history. The 2022-2026 window stays locked under the Stage 2 rule and is not used unless
Brian decides otherwise.

## What changed from revision 2

- **One benchmark and one estimand per policy, used at screening and at the final test.** Revision 2
  screened assets with maps drawn against the exposure-matched monthly constant mix but tested
  CORE70_dip's timing against a matched passive hold. These are different hypotheses and can disagree
  (section 2). Revision 3 uses the matched monthly mix for both steps, for every policy.
- **Power is measured, not argued.** The informal "two standard errors" rule is replaced by a Monte Carlo
  power analysis of the ten-year monthly autocorrelation test (section 3, POWER_ANALYSIS in
  V3_TABLES.md).
- **Four separated stages** with their own data and their own frozen outputs (section 4).
- **Rules fixed in advance** for inconclusive results and for estimates that fall between grid points
  (section 5).
- **Amendment (same day).** An interval that contains the +0.25 pp margin is now Inconclusive, not Below
  margin; the four outcomes are exhaustive and non-overlapping, with endpoint rules. A rule for a gap between
  the policy's exposure on V and the frozen mix weight is added (section 5).

## 1. Questions

Design A, single-asset reversion around an anchor:

1. Does any candidate asset show reversion inside a policy's paying region, with its uncertainty?
2. On those assets, does the policy, run unchanged, beat its primary benchmark by more than the 0.25 pp
   margin out of sample?

Design B, relative value between linked assets, is a separate proposal (section 7).

## 2. Primary benchmark and estimand, per policy

| Policy | Primary benchmark | Estimand (decision) | Secondary, reported only |
|---|---|---|---|
| DIP_peak_dollar | Monthly constant mix at the policy's mean exposure | Mean log growth difference, pp a year | Buy-and-hold |
| GRID_geo_fixed | same | same | Buy-and-hold |
| DEV_linear | same | same | Buy-and-hold |
| CORE70_dip | same | same | Buy-and-hold; matched passive hold; 70% hold plus 30% cash |
| CORE70_grid | same | same | Buy-and-hold; matched passive hold |

The mix weight is calibrated on the calibration window only (stage 3). The boundary maps that screen assets
in stage 2 (BOUNDARIES_V2.md and V2_TABLES.md) are drawn against this same benchmark with this same
estimand, so a cell's region letter answers the question the final test asks.

Why not the matched passive hold. A passive hold never rebalances, so in a reverting market it loses the
rebalancing gain that a monthly mix collects. A policy that rebalances at all is then credited with that
gain as if it were timing. In the v3 study (V3_TABLES.md section 1) CORE70_dip's lead over the passive
hold exceeds its lead over the monthly mix in every reverting cell, and the gap grows with the deviation
size: at h = 40 sessions and σ_X = 20% the lead is about +0.11 pp over the mix and about +2.6 pp over the
passive hold. The passive-hold comparison stays in the report as attribution (how much comes from
rebalancing at all, how much from cash), never as the pass rule. The frozen v1 confirmation verdict,
which used the mix, is unchanged.

## 3. What the identification test can see

The ten-year monthly lag-1 autocorrelation test at 5%, simulated under the Experiment 3 model (fair value
volatility 12%, 50,000 paths per cell, exact null critical values from 100,000 paths; V3_TABLES.md
section 2):

- **Size.** The simulated critical values give exactly 5%. The usual asymptotic test with the −1/n bias
  correction has size 4.7% two-sided and one-sided; without the correction the one-sided test rejects
  5.7% of the time.
- **Power, two-sided, ten years.** At least 80% only at h = 10 with σ_X of 5% or more (0.91 to 0.99).
  At h = 10, σ_X = 2.5% it is 0.44; at h = 20, σ_X = 5% (monthly autocorrelation about −0.18) it is 0.46;
  at h = 40 it is 0.06 to 0.31; at h = 80 at most 0.11; at h of 160 or more it is the 5% size.
- **One-sided or twenty years.** Either one adds h = 20 with σ_X of 10% or more to the cells with 80%
  power. Twenty years of history are not available for most candidate anchors.
- **Paying cells it can confirm.** Of each policy's region-A cells, the ten-year two-sided test reaches
  80% power in 3 of 16 for DIP_peak_dollar, 4 of 20 for GRID_geo_fixed, 4 of 23 for DEV_linear, 3 of 13
  for CORE70_dip and 2 of 2 for CORE70_grid, all at h = 10. Most of every other policy's paying region
  lies at h of 40 or more, where power is below about 30%.

So for most of the paying region a failure to reject is the expected outcome even when the reversion is
there. This test can rule a fast-reverting asset in, but it cannot rule a slow one in or out. Stage 2
therefore treats "not detected" as inconclusive, not as "no reversion". This proposal does not add other
identification methods (out of scope for this round); the AR(1) fit's joint interval needs its own
simulated coverage check in the frozen file before data is read.

## 4. Stages and the data each one may see

All windows end before 2022. Each stage writes its output to a frozen, hashed file before the next stage
reads any data.

1. **Asset and hypothesis selection.** Uses no price data. A short list of assets, each with a named
   anchor that was published at the time (for example a valuation measure) and a stated economic reason
   to revert against it. Every asset considered is recorded, including those dropped and why, so the
   number of hypotheses is known for the multiple-testing count.
2. **Reversion identification and parameter estimation**, on the estimation window E only. Fit the log
   price minus the anchor as an AR(1); report h and σ_X with a joint block bootstrap (both from the same
   resamples, so their correlation is kept), the anchor's own volatility, variance ratios at 1 to 24
   months, and the autocorrelation test of section 3. Place the joint region on each policy's map with the
   rule in section 5. Output per asset and policy: inside, outside or inconclusive.
3. **Benchmark calibration**, on window C, which may be E itself but never overlaps the evaluation window.
   Calibrate the matched mix weight for each (asset, policy) marked inside, using the policy's mean
   exposure on C. The weight and its standard error are frozen.
4. **Out-of-sample evaluation**, on window V, after E and C, read once. Run each inside policy unchanged
   with the frozen parameters and weight: next-open execution, the same cost model, whole shares at the
   account size in the frozen file. Measure the mean log growth difference against the primary benchmark,
   with a paired block bootstrap interval that adds the frozen weight uncertainty in quadrature.

Leakage and selection controls:

- Policy parameters are those already frozen in `protocol.json`; nothing is fitted on any window.
- No window is moved, extended or shortened after a result is seen.
- Stage 1 cannot use returns, so it cannot select assets that happened to revert.
- Survivorship of the chosen ETFs, look-ahead in the anchor, and dividend and split handling are reported.

## 5. Rules fixed before any data is read

**Estimates between grid points.** The maps are simulated only at h of 10, 20, 40, 80, 160, 320 and σ_X of
2.5, 5, 10, 15, 20%. No interpolation. For a policy, an asset is **inside** only if every grid cell that
brackets the stage 2 joint 95% region is region A for that policy; **outside** only if every bracketing
cell is region 0, L or b (or the no-reversion cell); otherwise **inconclusive**. A region that reaches
past the grid's edge is inconclusive.

**Multiple testing.** Stage 4 uses a Holm correction over every (asset, policy) pair marked inside, at 5%.
The stage 1 record gives the full count of hypotheses considered, which is reported beside the result.

**Outcomes of stage 4**, per (asset, policy). Let [lo, hi] be the Holm-corrected interval for the mean
log growth difference against the primary benchmark, in pp per year, and m = +0.25 pp. Exactly one applies:

- **Supported:** lo > m. An interval whose lower end equals m exactly is not Supported.
- **Inconclusive:** lo ≤ m < hi, that is, the interval reaches above the margin but its lower end does
  not. The effect is not shown to be above the margin or below it. The report adds whether lo > 0 (positive but
  unresolved against the margin) or lo ≤ 0.
- **Below margin:** 0 < lo and hi ≤ m. The whole interval lies between 0 and the margin; an upper end equal
  to m exactly counts here.
- **Rejected:** lo ≤ 0 and hi ≤ m. The effect is shown to be below the margin and is not shown to be
  positive; a lower end equal to 0 exactly counts here.

These four cover every interval with lo ≤ hi and do not overlap: lo > m gives Supported; otherwise hi > m
gives Inconclusive; otherwise lo > 0 gives Below margin and lo ≤ 0 gives Rejected.

**Exposure gap.** The matched mix weight w is frozen from the policy's mean exposure on C. On V the policy's
realized mean exposure e_V can differ, and the difference then mixes market exposure into the timing
comparison; the frozen weight's standard error does not cover this. Stage 4 therefore reports
g = e_V − w with a paired block bootstrap interval beside every result. Rule fixed now: an outcome can be
Supported only if |g| ≤ 5 percentage points; a result that would otherwise be Supported with |g| > 5 pp is
reported as Inconclusive (exposure gap). The other labels stand with g reported, because each already
closes the line in section 6. As a diagnostic only, never a label, the report also gives the comparison
against a mix re-matched to e_V. The 5 pp threshold is a choice made before any data, not a fitted value;
the power gate below also simulates the distribution of g between C and V at the planned window lengths,
and a policy whose simulated 95th percentile of |g| exceeds 5 pp fails the gate.

**Power gate.** Before stage 2, simulate from the boundary model, at the planned window lengths, the width
of the stage 2 joint region and of the stage 4 interval. If for a policy the stage 2 region would bracket
cells of more than one kind for every plausible true cell, or the stage 4 interval would be wider than
about 1 pp, that policy can only end inconclusive and is dropped from stage 4 in the frozen file, not run.
On section 3's numbers this is likely for all policies except possibly at h = 10.

## 6. What each result leads to

- **Every asset outside for a policy:** close that policy's line.
- **Inconclusive at stage 2 or 4 (including an exposure gap):** record it as unresolved, not as evidence
  against the policy, and close the line for this sample unless a longer or independent sample exists; do
  not rerun with another window. An interval that contains the margin belongs here.
- **Inside and supported:** write a forward-only observation proposal with the same frozen rules. No
  trading.
- **Inside and below margin or rejected:** the whole interval lies at or below the margin, so the policy is
  shown not to capture enough after costs; close the policy, keep the measurement.

## 7. Design B: relative value (separate proposal)

The same four stages applied to the log spread of two or three ETF pairs with an economic link (same
exposure, different listing or share class), with a deviation rule on the spread and its own matched
benchmark. Spread reversion is a different claim from single-asset reversion: its result does not count
for or against design A, and design A's does not count for B. It needs its own frozen file and its own yes.

## Cost

About one session per design to write the frozen files, the power gate and the code, then one run on
Brian's Mac. No paid data.
