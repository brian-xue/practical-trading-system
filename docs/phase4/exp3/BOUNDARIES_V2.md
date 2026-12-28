# Experiment 3 correction round v2: parameterization and profitability boundaries

2026-12-28. Supplementary and post hoc. Synthetic markets only; no market data. The frozen protocol
(PROTOCOL.md) and the v1 results (`results/`) are unchanged. Tables: V2_TABLES.md. Raw results:
`results_v2/v2_param.json` and `results_v2/v2_bounds.json`. Code: `scripts/p4e3_v2_study.py`
(simulation) and `scripts/p4e3_v2_tables.py` (tables and figure). Figure: `figures/v2_region_maps.png`.

## 1. Two volatilities that v1 reports mixed up

The reverting markets model the log price as a fair value plus a deviation X, with
`X_t = φ X_(t−1) + ε_t`, `φ = 0.5^(1/h)` for a half-life of h sessions. The code parameter `x_vol` is
the **annualized volatility of the innovation ε**. The size of the deviations themselves is the
**stationary standard deviation**

    σ_X = x_vol / sqrt(252 (1 − φ²))

The two differ a lot when reversion is fast. The same x_vol = 20% means σ_X = 3.5% at h = 10, 6.8% at
h = 40 and 19.2% at h = 320.

MATH_FOUNDATIONS.md, TAXONOMY.md and the code used x_vol correctly. SENSITIVITY_BOUNDARIES.md called x_vol
the "stationary deviation volatility s", and FINAL_REPORT, RECOMMENDATION_MEMO and DECISION_RULES repeated
its boundaries as "deviations of about 20% or more". That is wrong: the v1 grid's "20%" was an innovation
volatility, which corresponds to stationary deviations between 3.5% and 19.2% depending on the half-life.
The mechanism tables' "deviation volatility 20%" (half-life 60) is also an innovation volatility, with
σ_X = 8.3%.

v2 adds helpers in `src/pts/portfolio/position/env3.py`: `stationary_sd(hl, x_vol)`,
`innovation_vol(hl, sigma_x)` and `implied_autocorr(hl, sigma_x, f_vol, k)`, with tests in
`tests/test_p4e3_execution_v2.py`.

### Implied return autocorrelation, corrected

A calculation from the model (fair value a random walk with 12% volatility, plus the AR(1) deviation),
not a simulation. V2_TABLES.md section 1 has the full grid.

| boundary named in v1 | x_vol | σ_X | monthly, v1 doc | monthly, correct | yearly, v1 doc | yearly, correct |
|---|---|---|---|---|---|---|
| dip buying, h = 320 | 20% | 19.2% | −0.02 | −0.017 | −0.15 | −0.147 |
| deviation rule, h = 160 | 10% | 6.8% | −0.03 | −0.017 | −0.16 | −0.099 |

The dip-buying numbers were computed right. The deviation-rule numbers were computed with σ_X = 10%, as
if x_vol were σ_X; the correct values are smaller.

### What one test can and cannot detect

With ten years of data the standard error of one autocorrelation estimate is about 0.02 for daily,
0.09 for monthly and 0.32 for yearly non-overlapping returns. Two very different kinds of paying market
come out of the corrected map:

- **Slow, large deviations** (h = 160 to 320, σ_X 10 to 20%): monthly autocorrelation −0.01 to −0.04,
  yearly −0.08 to −0.26. A ten-year monthly or yearly autocorrelation test cannot separate these from a
  random walk.
- **Fast, small deviations** (h = 10 to 20, σ_X 2.5 to 10%): monthly autocorrelation −0.09 to −0.36,
  daily −0.007 to −0.03. Only three of the six such cells (monthly −0.23 to −0.36) are two standard
  errors or more from zero on a ten-year monthly test. Two (−0.17 and −0.18) are just under that, and
  the weakest (−0.09) is one standard error, which such a test cannot reliably detect. (v2 first said
  four of the six; that count was wrong.)

> **v3 correction, 2026-12-28.** Two standard errors is not reliable detection: a cell two standard errors
> from zero is detected about half the time. A Monte Carlo power analysis (V3_TABLES.md section 2) of the
> ten-year two-sided monthly test at 5% gives 80% power only at about −0.29 or stronger (h = 10, σ_X of 5%
> or more). At −0.23 to −0.25 power is 72 to 79%, at −0.17 to −0.18 it is 44 to 46%, at −0.09 it is 15%,
> and for slow reversion it stays near the 5% false-positive rate. A one-sided test or twenty years of data
> brings the −0.23 to −0.25 cells above 80%.

So v1's statement that the reversion that pays "cannot be told apart from a random walk" holds near the
slow boundaries it was computed at, not in general. It is also a statement about one simple test. Variance
ratios across horizons, a valuation anchor, a spread with an economic link or a longer or cross-sectional
sample have more power. A test that fails to find weak autocorrelation does not show that mean reversion
cannot be identified.

## 2. Boundary study design

- **Main map:** half-life h ∈ {10, 20, 40, 80, 160, 320} by stationary SD σ_X ∈ {2.5, 5, 10, 15, 20%},
  holding σ_X fixed and setting x_vol from it, plus a no-reversion cell. Fair value volatility 12%, 5 bp
  one-way, $100,000, fractional shares, ten years after a one-year warm-up.
- **Slices:** fair value volatility {3, 8, 18, 25, 35%} at h = 40 and 160 (σ_X 10%); costs {0, 10, 20,
  40 bp} at the same two half-lives; and a rerun of v1's own grid in x_vol units (h ∈ {80, 160, 320} by
  x_vol ∈ {10, 20, 30%}) on new seeds.
- **Paths:** 2,000 evaluation paths per cell (seed 33001; rerun 33003) and 1,000 independent calibration
  paths (33002; rerun 33004). The v1 boundary scan used 300 paths per cell, with the matched weight
  calibrated on 200 (corrected in v3; an earlier version said 400, which is the exploration study's count).
- **Measure:** d = mean log growth minus that of a monthly constant mix at the policy's mean exposure, pp
  a year. The weight is calibrated on the independent paths.
- **Uncertainty:** the standard error adds the paired-path error and the calibration error (the slope of
  the constant mix's growth in its weight, times the error of the calibrated weight). Calibration raised
  the error by a median 6 to 16% and at most about 2.2 times.
- **Multiple comparisons:** each policy's map is its own family. Intervals are two-sided 95%, Bonferroni
  over the cells of that map (31 on the main map, z = 3.15). The single-cell intervals are stored too;
  they change the region of 15 of 155 main-map entries, mostly from "within the margin of zero" to a small
  gain or loss.
- **Regions:** A, gain above the 0.25 pp margin (whole interval above it); b, gain supported but below the
  margin; 0, within ±0.25 pp of zero; L, loss; ?, inconclusive (the interval crosses the margin or zero
  and is wider than the 0 region).
- **Policies:** DIP_peak_dollar, GRID_geo_fixed, DEV_linear, CORE70_dip and CORE70_grid, exactly as in
  `protocol.json`. Nothing was tuned.

## 3. Results

Region counts on the main map (31 cells):

| policy | A | b | 0 | ? | L |
|---|---|---|---|---|---|
| DIP_peak_dollar | 16 | 6 | 5 | 2 | 2 |
| GRID_geo_fixed | 20 | 1 | 7 | 3 | 0 |
| DEV_linear | 23 | 2 | 1 | 1 | 4 |
| CORE70_dip | 13 | 10 | 5 | 1 | 2 |
| CORE70_grid | 2 | 6 | 11 | 0 | 12 |

Smallest stationary SD with a supported gain above the margin, by half-life (main map):

| h (sessions) | DIP_peak_dollar | GRID_geo_fixed | DEV_linear | CORE70_dip | CORE70_grid |
|---|---|---|---|---|---|
| 10 | 2.5% (loss at 20%) | 2.5% | 2.5% | 5% (loss at 20%) | 5% and 10% only |
| 20 | 5% (loss at 20%) | 5% | 2.5% | 5% (loss at 20%) | none |
| 40 | 5% | 5% | 2.5% | 10% | none |
| 80 | 10% | 10% | 5% | 10% | none |
| 160 | 15% (10% inconclusive) | 10% | 10% | 15% | none |
| 320 | none (20% inconclusive) | 20% | 20% | none (all below the margin) | none |
| no reversion | none | none | none (loss) | none | none |

Main points:

1. **There is no single deviation size that has to be reached.** What pays is a combination of speed and
   size. At h = 10 a 2.5% stationary deviation was enough for dip buying (+0.33 pp), the grid (+0.42) and
   the deviation rule (+2.30). At h = 320 even 20% was inconclusive for dip buying. The v1 claim that about
   20% deviations are required is withdrawn.
2. **Boundaries differ by policy and must not be carried over.** The deviation rule pays over the widest
   region and the grid next. CORE70_dip pays in a smaller region than DIP_peak_dollar, because it trades a
   30% sleeve. CORE70_grid pays almost nowhere, and it loses wherever σ_X is 15% or more.
3. **Dip buying is not monotone in deviation size.** DIP_peak_dollar and CORE70_dip lose at h ≤ 20 with
   σ_X = 20% (−1.98 and −2.88 pp at h = 10). These markets have 84 to 117% total volatility a year,
   outside any plausible asset. Why the ladder loses there was not investigated.
4. **Fair value must be stable, and how stable depends on the half-life.** At h = 40 dip buying and the
   grid pay up to a fair value volatility of 25% and stop paying at 35%. At h = 160 they pay
   only up to about 8%. The deviation rule keeps a gain up to 35% at h = 40 and up to 18% at h = 160.
   v1's "about 25%" was one cell (h = 60, x_vol 20%), not a general limit.
5. **Costs matter for the deviation rule only.** From 0 to 40 bp one-way, dip buying, the grid and
   CORE70_dip lose at most 0.14 pp at both half-lives. The deviation rule at h = 160 falls from +0.77 to
   −0.38 and leaves the region above the margin between 10 and 20 bp. At h = 40 it still earns +3.35 at
   40 bp.
6. **Against buy-and-hold the picture is different.** Policies that hold less on average trail
   buy-and-hold where the asset has a premium. At h = 10 and σ_X = 2.5% the grid trails buy-and-hold by
   3.9 pp a year while beating its matched mix by 0.42. V2_TABLES.md shows d against buy-and-hold, the
   difference in expected terminal wealth and the mean exposure for every main-map cell.

### The borderline cells named in the review

All three are on v1's x_vol grid, rerun on new seeds (V2_TABLES.md, "Rerun of the v1 grid").

| cell | review rerun | v2 rerun, simultaneous 95% interval | region | v1 reading |
|---|---|---|---|---|
| DIP_peak_dollar, h = 320, x_vol 20% (σ_X 19.2%) | +0.258 [0.227, 0.289] | +0.28 [+0.23, +0.33] | inconclusive | "pays" |
| DEV_linear, h = 160, x_vol 10% (σ_X 6.8%) | +0.246 [0.212, 0.280] | +0.27 [+0.21, +0.32] | inconclusive | "pays" |
| CORE70_dip, h = 320, x_vol 20% | +0.178 | +0.19 [+0.16, +0.22] | gain below the margin | not stated |

The reviewer's numbers are reproduced within their intervals. The v1 boundaries "dip buying pays at
h ≤ 320 with x_vol ≥ 20%" and "the deviation rule pays at x_vol 10% and h ≤ 160" rested on point estimates
just above the margin. With uncertainty included both cells are inconclusive, so those boundaries move
inward: dip buying is established at h ≤ 160 (x_vol 20%), and the deviation rule at x_vol 10% only for
h ≤ 80.

## 4. What changes in the conclusions

- **Unchanged:** without reversion, nothing pays (no-reversion cell: every policy within the margin of
  zero or below it). With reversion the gain is real and grows with deviation size and speed, until the
  dip ladders break down at extreme volatility.
- **Changed:** the paying region is described by half-life and stationary SD together, per policy. It
  includes fast, small deviations, of which a ten-year monthly test reliably detects only the fastest
  (h = 10; v3 power analysis), as well as slow, large ones that it cannot detect.
- **Weakened:** the specific v1 thresholds. The dip-buying and deviation-rule boundaries at h = 320 and
  h = 160 are inconclusive. The fair-value stability limit depends on the half-life and is much tighter at
  h = 160.
- **Not changed by this study:** the confirmation verdicts. Boundaries are exploratory evidence; the
  frozen confirmation tested specific markets and is reproduced exactly (CORRECTIONS_V2_2026-12-28.md).
