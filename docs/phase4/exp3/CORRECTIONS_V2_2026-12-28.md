# Experiment 3 correction round v2: correction log

2026-12-28. Branch `research/phase4-dynamic-trading`. Synthetic markets only; no market data, no new
strategy optimization, no Experiment 4 work, no change to GCP, Phase 5, `configs/ops/shadow_v1.yaml`, the
drawdown limit or any trading. PROTOCOL.md and everything in `results/` are unchanged. Corrected and
supplementary results are in `results_v2/` (README there lists the files).

> Later corrections are in CORRECTIONS_V3_2026-12-28.md (floating-point affordability, benchmark
> alignment, power analysis). This log is kept as written apart from two marked notes.

The review script attached to the request was the Experiment 2 review script, not one for Experiment 3.
Each Experiment 3 finding in the request was therefore reproduced independently from its description.

## Summary: what survived, weakened or changed

| finding | status | why |
|---|---|---|
| Without predictability no policy beats its matched mix by the margin | **Survived** | Confirmation rerun on the corrected engine gives identical verdicts; the no-reversion cell of the new map is within the margin of zero or negative for every policy |
| Gains need price-level reversion, and grow with its size and speed | **Survived** | New maps at 2,000 paths, with uncertainty; except that dip ladders lose at extreme volatility (h ≤ 20, σ_X 20%) |
| Dip buying and grids need "deviations of about 20% or more" | **Withdrawn** | The 20% was an innovation volatility. Paying regions combine speed and size; fast 2.5 to 5% deviations pay too |
| Boundaries: dip buying at h ≤ 320 (x_vol 20%), deviation rule at h ≤ 160 (x_vol 10%) | **Weakened** | Both cells are inconclusive at 2,000 paths with simultaneous intervals; the boundaries move to h ≤ 160 and h ≤ 80 |
| Fair value must move less than about 25% a year | **Changed** | Depends on the half-life: about 25 to 35% at h = 40, about 8% at h = 160 for dip buying and the grid |
| Reversion at the boundary cannot be detected (monthly autocorrelation about −0.02) | **Weakened** | Holds for slow reversion and for one autocorrelation test; fast paying reversion (−0.09 to −0.36 monthly) is detectable by one ten-year test only at the stronger end (about −0.18 or more, two standard errors); at −0.09 it is not. *(v3: overstated; 80% power needs about −0.29, see CORRECTIONS_V3_2026-12-28.md.)* The deviation-rule figure (−0.03) was a units error; correct −0.017 |
| CORE70_dip passed the frozen candidate rule | **Survived** (frozen verdict) | Not re-decided |
| CORE70_dip is a weak candidate | **Weakened further** | Dip timing −0.07 to +0.01 pp without reversion; results against buy-and-hold come from cash; a passive hold at the same exposure beat it in slow declines, E1 and early impairments |
| One permanent break removes years of pre-break gains | **Survived, clarified** | "Years" is a ratio of two means; above 6.7 means more than all the pre-break excess was lost |
| The recommendation: do not build | **Survived** | |

## 1. Execution engine (P0)

All three defects were reproduced on the v1 code before the fix. Code: `src/pts/portfolio/position/
inventory.py` and `env3.py`. Tests: `tests/test_p4e3_execution_v2.py` (regression cases and randomized
property tests; 10 of them fail on the v1 code).

| defect | reproduction on v1 | fix |
|---|---|---|
| 1. Maximum affordable quantity ignored the minimum commission | $1,000 cash, $99.90, $1 minimum, 2 bp, whole shares: 9 shares filled, 10 affordable ($999.00 + $1.00) | quantity bound is the smaller of cash / (price × (1 + rate)) and (cash − minimum) / price, so the larger of the two commissions is respected |
| 2. Commission could disappear at the affordability boundary | cash $1,000.20 minus a rounding hair, price $100: 10 shares kept and commission set to 0 | the order is shrunk until notional plus the actual final commission fits; the commission is never reset; strict cash check |
| 3. Liquidity spread used the session's close | two paths with the same history and open but different closes paid different opening costs | the spread multiplier at the open of t uses only the drawdown known at that open (open against the peak of earlier closes); a separate close-of-t multiplier is used only for final liquidation at the close |

Properties now tested on random inputs: cash never negative, the commission is always the larger of the
proportional and minimum fee on every fill, cash change equals minus notional minus fee, inventory changes
by exactly the filled quantity, the filled quantity is the maximum affordable, and opening costs do not
depend on that session's close.

**Affected runs, all repeated into `results_v2/`:**

| run | what changed | conclusion |
|---|---|---|
| Confirmation (all 16 markets) | Verdict statistics change by about 1e-14 pp. Only ORACLE_kelly, which is in no test family, moved, by about 0.00002 pp in C1 and C9 | Verdicts identical (`results_v2/confirm_verdicts.json`) |
| Mechanism capital study (whole shares, $1,000 to $100,000) | 5 of 162 policy cells had small fill changes, all under 0.001 pp; CORE70_grid at $1,000 in C2: median years to cash exhaustion 1.85 to 1.78 | Unchanged |
| Exploration D6 (suspension and illiquidity) | at most 0.0002 pp | Unchanged |

`scripts/p4e3_v2_compare.py` walks v1 and v2 results and reports every difference
(`results_v2/v2_compare.json`). Runs that do not use minimum commissions, whole shares or the liquidity
spread are unaffected by construction and were not rerun.

## 2. Mean-reversion parameterization (P0)

| v1 statement | where | correction |
|---|---|---|
| `s` (= x_vol) is the "stationary deviation volatility" | SENSITIVITY_BOUNDARIES.md | x_vol is the annualized innovation volatility; σ_X = x_vol / sqrt(252 (1 − φ²)). Notice added; parameter relabelled |
| "deviations of about 20% or more" | FINAL_REPORT, RECOMMENDATION_MEMO, DECISION_RULES | withdrawn; replaced by the per-policy maps |
| "stationary deviation volatility" caption; "deviation vol 20%" | MECHANISM_TABLES.md (generated) | caption fixed in `scripts/p4e3_tables.py`; tables regenerated, numbers identical |
| Deviation-rule boundary: monthly −0.03, yearly −0.16 | SENSITIVITY_BOUNDARIES, FINAL_REPORT | −0.017 and −0.099 (v1 used σ_X = 10% where σ_X was 6.8%) |
| Dip-buying boundary: monthly −0.02, yearly −0.15 | same | correct (−0.017, −0.147) |

MATH_FOUNDATIONS.md, TAXONOMY.md and the simulator used x_vol correctly. New helpers `stationary_sd`,
`innovation_vol` and `implied_autocorr` in `env3.py`. The corrected sensitivity study varies half-life,
σ_X (with x_vol set from it), fair-value volatility and costs independently (BOUNDARIES_V2.md section 2).
V2_TABLES.md section 1 gives both parameterizations side by side with their implied autocorrelations.

## 3. Profitability boundaries (P1)

BOUNDARIES_V2.md. 2,000 evaluation paths and 1,000 independent calibration paths per cell (v1 boundary scan: 300, weight calibrated on 200; corrected in v3 from "400", the exploration
study's count),
new seeds, standard errors that include benchmark calibration error, Bonferroni-simultaneous intervals per
policy map, and five regions (gain above the margin, gain below the margin, within the margin of zero,
inconclusive, loss). Separate maps for DIP_peak_dollar, GRID_geo_fixed, DEV_linear, CORE70_dip and
CORE70_grid (`figures/v2_region_maps.png`).

The three cells named in the review:

| cell | review | v2 | v1 reading | v2 region |
|---|---|---|---|---|
| DIP_peak_dollar, h = 320, x_vol 20% | +0.258 [0.227, 0.289] | +0.28 [+0.23, +0.33] | pays | inconclusive |
| DEV_linear, h = 160, x_vol 10% | +0.246 [0.212, 0.280] | +0.27 [+0.21, +0.32] | pays | inconclusive |
| CORE70_dip, h = 320, x_vol 20% | +0.178 | +0.19 [+0.16, +0.22] | not stated | gain below the margin |

The map is exploratory evidence. It does not change the frozen confirmation.

## 4. CORE70_dip (P1)

CORE70_DIP_ROBUSTNESS.md, all post hoc. Four benchmarks calibrated on independent paths (full
buy-and-hold, monthly exposure-matched mix, passive hold at matched mean exposure, 70% hold with 30% cash)
across the 16 confirmation markets, a timing / cash decomposition, and for E3 the impairment probability
(56.5% over the whole path, 7.3% in warm-up, 49.2% in evaluation, analytic), results by impairment timing,
and a rate × severity grid. The E3 jump is a log jump of −0.5, which is a simple loss of 39.3%, not 50%.
The frozen verdict is preserved and the policy was not changed.

## 5. Interpretation

| item | v1 | v2 |
|---|---|---|
| "33 of 33 confirmation cells" | read as 33 markets | 11 policies in 3 markets: 33 comparisons on shared paths, not independent markets |
| Markets in that claim | listed fat tails and regime volatility | those two were exploration only; the confirmation markets are A2, A3 and A6 |
| Measures | mostly mean log growth, not always said | FINAL_REPORT now states which measure each claim uses: geometric growth, expected terminal wealth, realized profit, risk |
| Benchmarks | exposure-matched in the headline; buy-and-hold in tables | both reported side by side in FINAL_REPORT; CORE70_dip also against passive holds |
| "Years of pre-break gains lost" | not defined in text | defined in MECHANISM_RESULTS 6.5 and the generated table caption: mean change at the break divided by mean pre-break excess per year; a ratio, not calendar years |
| Detectability | "cannot be told apart from a random walk" | one ten-year autocorrelation test cannot detect slow reversion, and detects fast reversion only at its stronger end (about −0.18 monthly or more, not −0.09; *v3: 80% power needs about −0.29*); other tests have more power. Not a general impossibility |
| Experiment 2 breach attribution in the roadmap | checked | ROADMAP 6.1 now gives the 20% breach as about 33.6% intraday and 0.14% overnight, and at 10% six intraday breaches and one overnight gap |

The historical validation proposal is rewritten (revision 2): stationary σ_X and half-life with
intervals, per-policy maps, the four CORE70_dip benchmarks and the timing term, a power check, three
outcomes including inconclusive, and single-asset reversion and relative value as separate designs. It
is not run.

## Files

New: BOUNDARIES_V2.md, CORE70_DIP_ROBUSTNESS.md, V2_TABLES.md, this file, `figures/v2_region_maps.png`,
`results_v2/` (README.md, confirm.json, confirm_verdicts.json, explore.json, mech_capital.json,
v2_compare.json, v2_param.json, v2_bounds.json, v2_core70.json), `scripts/p4e3_v2_compare.py`,
`scripts/p4e3_v2_study.py`, `scripts/p4e3_v2_tables.py`, `tests/test_p4e3_execution_v2.py`.

Changed: FINAL_REPORT.md, RECOMMENDATION_MEMO.md, README.md, DECISION_RULES.md,
SENSITIVITY_BOUNDARIES.md, MECHANISM_RESULTS.md, MECHANISM_TABLES.md (captions only),
HISTORICAL_VALIDATION_PROPOSAL.md, `scripts/p4e3_tables.py` (captions only), docs/phase4/ROADMAP.md.

Unchanged: PROTOCOL.md, protocol.json, everything in `results/`, CONFIRMATION_RESULTS.md and its tables.

## Remaining limitations

- All evidence is synthetic; the maps are for these models (fair value a random walk with 12% volatility,
  an AR(1) deviation, 5 bp costs, $100,000, fractional shares) and are exploratory.
- The CORE70_dip study and the boundary maps are post hoc.
- Why the dip ladders lose at very high volatility (h ≤ 20, σ_X 20%, total volatility 84 to 117%) was not
  investigated.
- The Bonferroni families are per policy map; across the five maps and the slices no further correction
  was applied.
- The attached Experiment 2 review script could not be used to check these fixes.
