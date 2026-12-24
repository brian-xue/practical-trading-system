# Decision memo: does Kelly sizing add value at matched exposure? (2026-12-24)

Scope: synthetic markets from the M3.0 harness only. No real-market backtest, no paper or live
trading. Full report: `m32/KELLY_DECOMPOSITION.md`. Frozen protocol:
`m32/KELLY_CONFIRMATION_PROTOCOL.md` (pushed at `e9bf0b9` before any confirmation path was
simulated). Results: `m32/kelly_confirmation_results.json`, tables `m32/kelly_decomp_tables.md`.

Evidence labels: **[confirmed]** = one of the five frozen comparisons, fresh seed, simultaneous
95% intervals; **[exploratory]** = 200-path cells, not corrected for the many comparisons looked
at; **[derived]** = algebra, checked numerically; **[reported]** = from the independent review.

## 1. Short answer

Yes, at matched exposure, and the value is in where the weight goes, not in the Kelly formula.

- **[reported, then reproduced exactly]** The reviewer's 200-path result (raw half Kelly 9.08%,
  equal weight at Kelly's exposure 7.09%, +1.99 pp, SE 0.19) reproduces to the digit.
- **[confirmed]** On 6,000 fresh paths at 5 bp, capped raw half Kelly beat equal weight on the same
  names at the same exposure by +2.07 pp a year (simultaneous 95% interval 1.98 to 2.16), with the
  same frequency of 20% drawdowns. At 20 bp the gap is +0.81 pp; with unequal volatilities +1.74 pp.
- **[confirmed]** Shuffling Kelly's weights across the eligible names, which keeps exposure, the
  number of names, the weight values and the concentration, cost 2.35 pp and added 8.4 pp of
  drawdown frequency. Concentration by itself was worth nothing.
- **[confirmed]** Kelly's sorted weights assigned by the forecast's rank equal Kelly (−0.004 pp,
  equivalent). The covariance matrix is not what earns the advantage.
- **[confirmed]** Linear weighting (weights proportional to the positive forecast, capped at 25%)
  trails Kelly by 0.33 pp at 5 bp (interval 0.29 to 0.38; the frozen rules count that as better by
  the margin) while drawing down 2.6 pp less often, and is practically equivalent at 20 bp.
- **[exploratory]** With no predictive edge, Kelly lost 0.40 pp to equal weight and 0.20 pp to
  linear weighting. Weighting amplifies the forecast in both directions.

The simplest rule that captures most of the benefit under the tested assumptions: **linear
weighting on the eligible names with the 25% cap.** It recovers 84% of Kelly's advantage over equal
weight at 5 bp and all of it at 20 bp, needs only the forecast, and drew down less often.

## 2. What the M3.2 Kelly sizer actually is

**[measured]** The 25% cap binds in 99.3% of decisions; 70% of held names sit exactly at the cap and
the median gross exposure is 0.25 × names held. Its exposure is a side effect of the cap and the
active set. **[derived]** With one common factor and equal betas, covariance Kelly is linear
weighting on (μ − c) with a forecast-dependent threshold c; our base market is close to that case.
An exact solver for the capped problem gives a flatter portfolio and 0.9 pp less growth at the same
exposure **[exploratory]**; there is no reason to add one.

## 3. Recommendations by method

| method | recommendation | reason |
|---|---|---|
| equal weight on eligible names | keep as the baseline | the comparison every other rule must beat |
| linear signal weight, capped | **adopt** as the default relative allocation for further M3 work | 84–100% of Kelly's advantage, fewer drawdowns, one input |
| capped raw half Kelly (`KellySizer`) | **simplify**: keep as a reference, not as the default | its edge over linear is 0.33 pp at 5 bp, none at 20 bp, with more drawdowns; mostly its cap |
| covariance Kelly vs diagonal Kelly | **defer** | +0.41 pp at 5 bp but none at 20 bp and +7.2 pp drawdown frequency with unequal vols; revisit only in a multi-factor universe |
| diagonal Kelly, signal/volatility | **discontinue** as separate rules | indistinguishable from linear weighting in these markets |
| exact constrained log-growth optimizer | **discontinue** | flatter, slower, worse at matched exposure |
| rank weighting | **discontinue** | flattens the profile; recovered about 63% of Kelly's advantage at 5 bp against linear's 86% (exploratory) |
| confidence weighting (current form) | **discontinue** | trailed equal weight at Kelly's exposure (7.08% vs 7.72%, exploratory); its weights are uncorrelated with true edge and the cap left it 6 points short of the target exposure in 24% of decisions |
| uncapped Kelly | **do not adopt** | +5 pp growth bought with double the drawdown frequency under a correctly specified forecast; binary-event fragility (SIZING_REPORT §4.6) |
| inverse volatility | keep as a reference | unchanged from the M3.2 round |
| an exposure rule independent of Kelly; matched scenario-loss budgets | **defer (open)** | exposure moved results more than weighting (ew_elig fully invested vs at Kelly's exposure: 2.3 pp growth, 34 pp drawdown frequency, confirmation primary cell); no Kelly-free exposure rule has been confirmed |

## 4. What this does not show

- Nothing here is about real markets. The forecasts come from the simulator, with errors of a known
  form; a real forecast's calibration is the binding unknown.
- The base market has one dominant factor and ten assets. Covariance-aware weighting could matter
  with several sectors and dissimilar betas; that was not tested.
- Matching Kelly's exposure is a diagnostic. No implementable exposure rule was confirmed.
- Matched-volatility comparisons were exploratory (vol-matched linear trails Kelly by 0.17 pp);
  matched scenario-loss budgets were not run.
- One exploratory result did not survive confirmation: the rank-assigned profile's 0.34 pp lead
  over Kelly with unequal volatilities was 0.02 pp on fresh paths.

## 5. Is further sizing research worth it?

Not on relative weighting: the question is answered well enough for synthetic markets, and the
remaining differences (a few tenths of a point) are smaller than any real forecast's calibration
error is likely to be. The open question worth time, if any, is **how much to invest**, which needs
a market-premium estimate and a drawdown tolerance that only the owner can set (both already listed
as owner decisions in `DECISION_MEMO_M32_FUSION_2026-12-24.md` §6).

## Dated note (2026-12-24, Phase 3 closeout)

The statement that the gain comes from "putting more weight on the higher forecasts" holds, but a
later split of the same confirmation outputs shows that most of that weight shift is a change in
*which names are held*: equal weight on Kelly's held names at Kelly's exposure already earns 82% of
the 2.07 pp lead (66% at 20 bp, 69% with unequal volatilities; ordered, descriptive split). See
`m32/SELECTION_VS_SIZING.md`. No number in this document changes.
