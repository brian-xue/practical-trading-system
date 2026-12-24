# Decision memo: M3.2 sizing, information fusion and screening (2026-12-24)

Scope: the three-track round of 2026-12-24 (brief 01:13Z). Everything below is synthetic or
mathematical unless marked otherwise. Nothing was merged into `main`, no real-market backtest was run,
and nothing was published. Branch `feat/phase3-portfolio-core`.

Labels: **[M]** mathematics, **[S]** simulation on synthetic data, **[E]** empirical evidence from
outside the project, **[I]** interpretation, **[H]** needs a human decision.

**Editorial update, 2026-12-24 (later the same day).** M1–M2 was merged into `main` at `d1d4cc3`
on the owner's explicit authorization (see `M1_M2_INTEGRATION_PLAN.md`); M3 work stays on this branch.
Three statements in this memo were corrected; the original wording is kept in §10. No experiment was
rerun.

Detailed reports: `docs/phase3/m32/SIZING_REPORT.md` (A1–A4), `docs/phase3/fusion/` (B1–B5),
`docs/phase3/selection/SCREENING_PROTOCOL_v2.md`, `docs/phase3/M1_M2_INTEGRATION_PLAN.md`.

## 1. Short answers

| question | answer |
|---|---|
| Does complicated sizing beat simple baselines? | **Not in the base market.** No non-oracle sizer beat equal weight on the eligible names on mean growth (10.17%/yr; median 10.05%). Capped raw Kelly came within 0.1–0.9 pp of it on mean growth with 63–75% invested on average and a 27–41% chance of a 20% drawdown instead of 66%. What drives that profile (exposure, caps, relative weights, concentration) is not identified; an exposure-matched comparison is future work. At 20 bp costs several sizers, raw Kelly included, beat it by 0.9–1.8 pp, mostly by trading less. [S] |
| Does practical covariance estimation support sophisticated fusion? | **Not for our process.** The negative-weight gain is real when the error covariance is known but worth at most about 0.4% of round value. In the simulated world, fitted covariance rules first beat the better source alone between 20 and 50 resolved shortlisted forecasts at low outcome noise and between 100 and 500 at three times that noise (simulation-specific, not general requirements), and they turn into a loss if the error correlation drifts from 0.9 to 0.6. [M, S] |
| Is M1–M2 ready to merge? | Yes, at boundary `222250f` (+ one test-only fix) on `integrate/phase3-m1-m2`. **Done 2026-12-24: merged into `main` at `d1d4cc3` on your authorization.** |

## 2. Genuinely new findings this round

1. **Turnover follows the persistence of the forecast error, not of the signal.** [S] Raising the
   signal half-life from 2 to 60 sessions barely moved turnover (57.6 → 50.5 a year); making the
   forecast error persistent as well cut it to 21.2 and raised equal-weight-eligible growth from 11.99%
   to 13.63% at 5 bp. A slow signal measured with fresh noise each day still trades like a fast one.
2. **Miscalibration can flip the full/half Kelly ordering on binary events.** [S] Calibrated and
   uncapped, full Kelly grew faster than half Kelly (61.4% vs 57.9%, both with every path drawing down
   more than 20%). Overconfident or optimistic probabilities reversed it (44.9% vs 52.4%; 42.5% vs
   53.2%). With a 25% name cap, half Kelly behaved much like a fixed 25% stake.
3. **The value of a portfolio rule is not the summed value of its selections.** [S] In the
   fixed-capital study the threshold rule had the largest summed opportunity value (16.9 units) but grew
   only 0.42% a year with fixed total capital, against 3.22% for top-5. This corrects how the earlier
   selection results should be read (one unit per selected candidate).
4. **Near-duplicates make concentration the main risk.** [S] Top-5 at fixed total capital put up to 54%
   on one economic driver (ES −48.6%); a 15% volatility budget (ES −28.0%) or a 25% driver cap
   (ES −30.7%) removed most of it at equal growth.
5. **Correlated confirmation can be very valuable in principle** (B1 reproduction within 0.001 of the
   independent review at seed 99991231): correct posterior 9.961 per round at error correlation 0.9 against 9.734
   for the screen alone, with weights −0.503 X1 + 1.384 X2. Negative weights appear when the error
   correlation exceeds the ratio of the smaller to the larger error SD. [M, S]
6. **Precision heterogeneity is worth far more than cancellation.** [S] With heterogeneous screen
   precision, confirmation is worth +0.85 to +0.89 per round, about four times the whole cancellation
   effect.

## 3. Previous conclusions corrected

| earlier statement | where | correction |
|---|---|---|
| "The value of confirmation becomes negligible when the two stages' errors are highly correlated." | Opportunity Selection memo, S6 | False in general. True for naive pooling and equal error sizes; the correct posterior gains most at high correlation when error sizes differ. Dated correction added, original kept. |
| Screen 20–50 candidates; two-thirds source-overlap rule; every deeper look needs a new source | Screening protocol v1 | Replaced in v2 by evidence-sensitive guidelines: breadth depends on the ratio of estimation noise to the spread of true quality; further research must say which decision-relevant uncertainty it reduces (new evidence, independent analysis, recalculation or a competing explanation). v1 kept. |
| Selection results summed one unit of capital per pick | Opportunity Selection study | Read as aggregate opportunity, not realizable portfolio performance (finding 3). |
| Raw Kelly had "about half the drawdown frequency" of equal weight | first draft of SIZING_REPORT | Corrected before commit to 27–41% vs 66%. |

## 4. Methods that remain fragile

- **Uncapped Kelly**, even when calibrated (binary events: every path drew down more than 20%). In
  these runs the name cap and the gross limit, more than the fraction, bounded the damage. [S]
- **Any Kelly fed with the raw forecast.** The raw estimator is about 3.2 times overconfident in the
  base market (E[mu | f] = 0.31 f). [M]
- **Shrunk Kelly under optimistic bias.** A constant optimism of 0.2% per interval took it from 39% to
  94% invested and erased its tail advantage (ES −10.2% vs −4.8%). [S]
- **The feasible Kelly-shrinkage rule** (estimate mu² from the data) loses to plain half Kelly at
  t-statistics up to about 2 (M3 design amendment §4.1). [M, S]
- **Estimated negative fusion weights** (see §1). [S]
- **Raw top-k ranking when noisy estimates are also the most extreme.** Lost 3.13% a year at fixed
  capital; empirical Bayes repaired it (+3.71%). [S]

What held up: equal weight on the eligible set; fixed fractions; scenario-loss budgets as a cash dial
(in homogeneous markets they add nothing beyond a fixed fraction, but they do what they say); driver caps;
empirical-Bayes shrinkage for ranking; non-negative fusion dominated by the more precise source.

## 5. Measurability of the provisional minimum effects

[S] From paired standard deviations at 500 paths (80% power, two-sided 5%):

| effect | paths needed (base market) | fat-tailed market |
|---|---|---|
| 0.25 pp annual growth | 2,000–4,500 for most sizer pairs; 5,000–11,000 for cash-heavy rules | 5,000–11,000 |
| 2 pp drawdown-event probability | 1,800–5,100 | similar |
| 1 pp expected shortfall | 800–5,700 | 26,000–86,000 |

A 5,000-path confirmation of one comparison takes about 25–45 minutes on four cores; ten take a few hours
on a laptop. 1 pp ES in fat-tailed markets is not affordable this way. Uncapped Kelly would need
200,000–480,000 paths for 0.25 pp, which is pointless because its differences are tens of points.

## 6. Decisions that need you

1. ~~**[H] Merge M1–M2** (`integrate/phase3-m1-m2`, 70f00d1) into `main` now, or wait for the legacy
   simulator versioning.~~ Decided 2026-12-24: merged at `d1d4cc3`.
2. **[H] Market-premium estimate in sizing.** In the zero-edge market every signal-driven sizer forgoes
   the 3.9% premium that passive equal weight earns, because our estimators model only predictive edge,
   never the market premium, so "no edge" becomes "cash". Adding a market-premium estimate would change a
   financial assumption (it is a forecast of the equity premium), so it is your call.
3. **[H] Confirmation runs.** Which comparisons, if any, deserve 5,000-path confirmation? Suggested
   candidates: equal weight eligible vs capped raw half Kelly (growth and P(DD20)), preferably with an
   exposure-matched equal-weight control added first; fixed 10% vs
   scenario floor 50%; driver cap vs volatility budget with duplicates. Whether to replace 1 pp ES with
   drawdown probability in fat-tailed markets.
4. **[H] Screening protocol v2**: adopt for future cases, edit, or leave as a proposal.
5. **[H] Blog**: editorial review of articles 10, 11, 13, 14 (ready for review) and 12 (preliminary);
   whether to add the proposed dated notes to drafts 04, 06, 07 and 08. Nothing is published.

## 7. Worth exploring further

- Event sizing with estimated probabilities and the full/half Kelly flip, with probabilities learned
  from a short track record (closest to our forward cases).
- Persistent forecast errors: how to tell, from a track record, whether errors persist (turnover and
  costs depend on it more than on signal speed).
- Driver-level caps versus volatility budgets with realistic overlapping drivers.
- Identifying which screened candidates are noisy (precision heterogeneity is where fusion gains are).

## 8. Discontinue

- Estimating negative fusion weights from our own track record.
- Uncapped Kelly in any form.
- The feasible Kelly-shrinkage rule as a candidate sizer.
- Further work on volatility-contribution risk budgeting before the comparisons in §6.3 (scenario
  budgets already do the job it would do here, and the brief keeps it as a later comparison).

## 9. What this does not show

No result here is evidence about real markets. The synthetic markets are simple by design; their
parameters were chosen by us, and four A1 validation checks pass only under absolute tolerances we set
(SIZING_REPORT §1). Exploratory runs used 500 paths (100 for binary events) without confirmation seeds,
so differences below about 0.5 pp of growth are not resolved.

## 10. Corrections (2026-12-24, editorial round)

| §  | original | corrected | evidence |
|---|---|---|---|
| 1, row 1 | "No, not on growth. No non-oracle sizer beat equal weight on the eligible names ... but only because the caps kept it 63–75% invested." | Not in the base market (means); mechanism not identified; at 20 bp several sizers beat it | SIZING_REPORT v1.1 §4.1, §4.5, §8 |
| 1, row 2 | "needs 50–500 resolved shortlisted forecasts to estimate" | 20–50 at low outcome noise, 100–500 at three times that noise, in the simulated world only | FUSION_EXPERIMENTS v1.1 §3, §8; `fusion_audit_pairs.json` |
| 4 | "The cap, not the fraction, limited the damage." | in these runs the cap and the gross limit, more than the fraction, bounded the damage | SIZING_REPORT §4.6 |

An independent reviewer also reports an exposure-matched comparison (200 new paths: raw half Kelly
9.08%, exposure-matched equal weight 7.09%, about +1.99 pp, SE about 0.19 pp). It is recorded in
SIZING_REPORT §7.1 as unreproduced and is not used for any conclusion here.
