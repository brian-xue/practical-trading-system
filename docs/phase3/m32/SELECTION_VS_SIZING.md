# Is Kelly sizing positions, or selecting them again?

Phase 3 closeout, 2026-12-24. Synthetic markets only. Status: the support decomposition of the
confirmation cells reuses the frozen 6,000 / 2,000-path confirmation outputs (no new runs);
everything else here is **exploratory** (200 paths).

Scripts: `scripts/m32_support_followup.py`, `scripts/m32_selection_standalone.py`.
Outputs: `support_decomp_confirmation.json`, `support_followup.json`,
`selection_standalone.json` (this folder). Tests: `tests/test_portfolio_gq.py` (selection vs
sizing section, 7 tests).

## 1. The question

The Kelly decomposition (KELLY_DECOMPOSITION.md) compared Kelly with other relative
allocations at the same gross exposure `g`. An independent reviewer pointed out that raw
half Kelly does two things inside `q`:

1. it **selects again**: of about 5 eligible assets it holds about 3.3 on average;
2. it **sizes** the assets it holds (largest forecasts first, up to the 25% cap).

Writing `w = g · q` separated exposure from allocation. This note separates allocation
further into *which assets* (support) and *how much each* (weights within the support).

## 2. Support decomposition of the frozen confirmation (no new simulation)

Ordered, descriptive: first change the held set (eligible equal weight to equal weight on
Kelly's support), then change the weights inside it (support equal weight to Kelly). All three
policies hold Kelly's gross at every decision. Mean annual log growth in percent; paired
differences in percentage points with Monte Carlo SE.

| Cell (paths) | EW eligible | EW on Kelly's support | Raw half Kelly | Support change | Weights within support | Support share |
|---|---|---|---|---|---|---|
| base, 5 bp (6,000) | 7.412 | 9.104 | 9.482 | +1.692 (0.033) | +0.378 (0.015) | 82% |
| base, 20 bp (2,000) | 1.808 | 2.346 | 2.619 | +0.538 (0.056) | +0.273 (0.026) | 66% |
| heterogeneous vol, 5 bp (2,000) | 7.065 | 8.273 | 8.809 | +1.208 (0.074) | +0.535 (0.053) | 69% |

The reviewer's base-cell figures (7.412 / 9.104 / 9.482, +1.692 / +0.378, 82%) reproduce
exactly from `runs/m32/kelly_confirm_base_5bp_per_path.csv`.

**Caveat on attribution.** The split depends on the order. Changing weights first has no
clean counterpart (Kelly's weight values only exist on Kelly's support), and the two steps
interact: Kelly's weights are large exactly where its support is. The table says where the
growth difference sits along one path between two policies; it does not identify causes.

## 3. Exploratory follow-up (reviewer's 200-path design, reproduced)

BASE_MK / BASE_EX, seed 48719, paths 0-199. All controls use Kelly's target gross.

| Policy | Mean growth | Reviewer | Median | P(DD ≥ 20%) |
|---|---|---|---|---|
| A raw half Kelly | 9.317% | 9.32% | 9.96% | 39.0% |
| B EW on all eligible | 7.121% | 7.12% | 8.14% | 40.5% |
| C EW on Kelly's support | 8.834% | 8.83% | 9.34% | 38.5% |
| D Kelly's weights shuffled within its support (reviewer's priorities) | 8.731% | 8.73% | 9.17% | 41.5% |
| E EW on the top-k forecasts, k = Kelly's count | 8.865% | 8.86% | 9.13% | 39.0% |
| capped linear on all eligible | 8.906% | n/a | 9.65% | 35.5% |
| EW on all eligible, fully invested | 9.297% | n/a | 10.07% | 77.0% |

Every reviewer figure reproduces to the reported precision. Paired growth differences (pp, SE):

| Comparison | Diff |
|---|---|
| Kelly − B | +2.197 (0.181) |
| C − B (support) | +1.713 (0.169) |
| Kelly − C (weights within support) | +0.484 (0.083) |
| Kelly − D (Kelly's assignment vs random within support) | +0.586 (0.128) |
| C − D | +0.103 (0.085), not distinguishable |
| E − B (top-k selection) | +1.744 (0.170) |
| C − E | −0.031 (0.047), not distinguishable |
| Kelly − linear | +0.411 (0.087) |

Three more within-support shuffles with priorities from each policy's own random stream gave
Kelly − shuffle = +0.44, +0.55, +0.58 pp, so the reviewer's particular priorities are not
unusual.

Reading:

- Changing the held set accounts for most of the gap (78% here, 82% in the confirmation).
- Inside the support, Kelly's weights help only when they go to the right assets: the same
  weights shuffled at random within the support are no better than equal weights there.
- Top-k by forecast, given Kelly's k, recovers the support benefit fully.

## 4. Why top-k and Kelly's support agree: mostly mechanical

Kelly's support equals the top-k forecast set in **95.56%** of the 30,200 decisions (the
reviewer reported 95.56%). Conditional figures:

| Subset | Decisions | Same support |
|---|---|---|
| all decisions | 30,200 | 95.6% |
| at least one eligible asset | 30,169 | 95.6% |
| nontrivial selection (0 < k < number eligible) | 24,996 | 94.6% |
| nontrivial, not every holding at the cap | 13,825 | 90.8% |
| nontrivial, top-k ranked by mu / variance instead of mu | 24,996 | 95.8% |

Decision mix: no eligible asset 0.1%; every eligible asset held 17.1%; nontrivial selection
82.8%; every holding at the 25% cap in 42.5% of decisions with holdings (there Kelly's weights
*are* equal weights on its support, so weighting cannot differ). Mean k = 3.3 of 5.0 eligible.

Why the agreement is largely built in:

1. **Diagonal Kelly never drops an eligible asset.** With eligibility mu > 0 and a diagonal
   covariance, every eligible asset gets a positive weight (verified in every nontrivial
   decision and by `test_diagonal_kelly_never_drops_an_eligible_asset`). The second-stage
   selection comes entirely from the covariance term.
2. **One common factor turns that into a forecast threshold.** With
   `Sigma = d I + s2 beta beta'` and similar betas, Sherman-Morrison gives
   `Sigma^-1 mu ∝ (mu − c)` on the active set, with `c` a common, forecast-dependent shift
   (KELLY_DECOMPOSITION.md §3; `test_one_factor_covariance_kelly_is_linear_in_mu_minus_a_constant`).
   Kelly keeps exactly the forecasts above `c`: the top k
   (`test_one_factor_equal_idio_kelly_support_is_the_top_k_forecasts`).
3. **The base market has near-equal estimated variances** (median cross-sectional coefficient
   of variation 0.13), so the threshold is nearly common. The 4.4% of disagreements come from
   estimated variance and beta differences; ranking by mu / variance closes a quarter of them.
4. **Caps and small sets.** With about 5 eligible names and a binding 25% cap, many decisions
   leave few possible supports, which raises agreement further.

So in this market "Kelly's second selection" is close to "keep the forecasts above a common
cut-off that depends on all the forecasts". That is a property of the one-factor design. In a
market with several factors, unequal idiosyncratic risk or near-duplicates the covariance
term would select differently, and nothing here says whether that would help (the het-vol
cell's support share falls to 69%).

## 5. Without Kelly: forecast-only selection rules (predefined, exploratory)

Scope fixed before running (script docstring): same 200 paths, two gross schedules (Kelly's,
borrowed; constant 70%, independent), rules that use only forecasts. Cap 0.25 throughout.

| Rule | Growth at Kelly's g | Growth at 70% | Mean gross set (at 70%) |
|---|---|---|---|
| EW on all eligible | 7.12% | 6.69% | 0.686 |
| EW on forecasts ≥ eligible mean | 8.08% | 7.61% | 0.516 |
| linear on forecasts ≥ eligible mean | 8.11% | 7.66% | 0.516 |
| EW on top 2 | 7.06% | 7.26% | 0.497 |
| EW on top 3 | 8.24% | 8.49% | 0.686 |
| capped linear on all eligible | 8.91% | 8.38% | 0.686 |
| raw half Kelly (own g) | 9.32% | | 0.71 |

Paired, at 70%: linear − top-3 = −0.12 (0.12) pp, linear − EW = +1.69 (0.13) pp, linear −
above-mean = +0.77 (0.21) pp.

What this shows:

- A fixed, more selective set **cannot hold the exposure** under a 25% cap: with only one or
  two names above the mean, the cap leaves cash (mean gross 0.52 instead of 0.69). The growth
  "loss" of the selective rules is partly lower exposure; they also have far fewer 20%
  drawdowns (−15 pp). This is the exposure question again, not a pure selection result.
- **Top 3** keeps the exposure and is as good as capped linear at 70% (exploratory).
- **Capped linear on all eligible** is the best rule here that needs nothing from Kelly at
  Kelly's gross, and within 0.12 pp of the best at 70%. It gets the selection benefit softly:
  large forecasts get large weights, small ones small weights, and the cap spreads the rest.
- Kelly keeps a 0.3 to 0.4 pp lead at 5 bp because it **chooses k and g together**: its k is
  exactly what its gross can fill at the cap. The fixed rules cannot do that without a rule
  for exposure, which is the open question.

## 6. Final interpretation

| Mechanism | What the evidence says | Status |
|---|---|---|
| Initial eligibility (mu > 0) | Common to every policy compared; not tested here | given |
| Second-stage selection | Most of Kelly's lead over equal weight at the same g (82% / 66% / 69% by cell, ordered split) | confirmed numbers, descriptive split |
| Relative sizing within the support | +0.27 to +0.54 pp; only when weights follow forecasts (random within-support assignment ≈ equal weights) | confirmed numbers / exploratory shuffle |
| Gross exposure | Fully invested EW ≈ Kelly growth with about twice the 20% drawdowns; selective rules lose growth partly by losing exposure | open; not decided by synthetic work |
| Concentration | Same concentration with random assignment loses 2.35 pp (C4) | confirmed |
| Transaction costs | At 20 bp linear ≈ Kelly; the support benefit shrinks to 0.54 pp | confirmed |

What simple rules capture (base market, exploratory unless marked):

- **Forecast threshold (mean cut-off)**: about half of the selection benefit at the same
  gross, at the price of unfilled exposure under the cap.
- **Top-k**: all of it when k is borrowed from Kelly; a fixed k = 3 at 70% is as good as
  capped linear.
- **Capped linear weighting**: most of Kelly's total lead (84% at 5 bp, all of it at 20 bp,
  confirmed C2) without borrowing anything except, in the matched comparisons, Kelly's gross.
- **EW over a more selective set**: same as top-k; works if the set can absorb the exposure.

**Still dependent on Kelly-generated information** (diagnostic controls, not policies that
stand alone): every `gk:` policy (Kelly's gross), EW on Kelly's support (Kelly's support),
within-support shuffles (Kelly's support and weights), top-k with Kelly's k, rank-preserving
Kelly (Kelly's weight values). Only the `g70:` rules, the forecast-mean threshold and fixed
top-k are independent of Kelly, and they are exploratory.

**Conclusion for Phase 3.** The value of Kelly in these markets is mostly a second, forecast
threshold plus a cap, which capped linear weighting reproduces closely. No further
relative-sizing research is planned without materially new evidence. The open decision is
the exposure rule, which synthetic data cannot settle.
