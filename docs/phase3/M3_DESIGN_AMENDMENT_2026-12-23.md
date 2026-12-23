# M3 experimental design, amendment 1 (v1.1)

Date: 2026-12-23. Amends [M3_EXPERIMENTAL_DESIGN.md](M3_EXPERIMENTAL_DESIGN.md) (v1.0,
same date), which stays unchanged for the record. Where the two differ, this amendment
governs. Scope: Part 3 of the 2026-12-23 brief. It also records the approved Part 2
decisions.

Labels: **[V]** verified by a run or a test in this round (numbers quoted with Monte Carlo
standard errors); **[D]** derivation; **[A]** assumption; **[O]** open question.

Smoke numbers below come from `scripts/m3_smoke.py smoke --paths 500` (14 environments,
seeds 1000–1013, 5 bp costs, rebalance every 5 sessions unless stated, 504 sessions, 5
assets, cash 2%). "Growth" is annualised log growth. "± x" is one Monte Carlo standard
error across paths. Paired differences use common random numbers (CRN). Full output:
`docs/phase3/m3/smoke_summary.json`.

## 0. Approved decisions recorded (Part 2)

| # | Decision | Where it shows |
|---|---|---|
| 1 | Default stale-price limit stays at 5 trading sessions | `PricePolicy` default, unchanged |
| 2 | Exceeding it ends the run by default; a diagnostic mode exists | unchanged from 222250f |
| 3 | Legacy simulator and frozen research unchanged | no edits under `src/pts/backtest/` or results |
| 4 | 50% single-name downside floor is a reference only; test 20/35/50/75/100% | `scenario.FLOOR_GRID`, `floor_sensitivity` |
| 5 | Scenario-loss reporting before volatility-contribution budgeting | M3.1 built; no vol-contribution code |
| 6 | Volatility contribution kept as a future comparison | §5 below, E9 |
| 7 | Cash is a legitimate strategic allocation | cash is a policy in every experiment |
| 8 | Risk measurement independent of expected-return forecasts where possible | M3.1 takes no return estimate |

## 1. Market premium versus predictive alpha (§3.1 of the brief)

### 1.1 The correction

v1.0, E2, listed as a failure "any rule with IC = 0 that beats cash after costs on
average". That is wrong. With a positive market premium, any long-only rule earns the
premium, whatever its forecasting skill. **[V]** In environment e02 (premium 5%, zero
alpha), equal weight grows at 5.45% ± 0.61% against cash at 2.00%, and the rule that uses
a forecast with no information (`forecast_threshold`) still beats cash: 3.25% ± 0.73%.
It is 2.20% ± 0.38% **behind** equal weight, which is the real cost of trading on noise.

The corrected failure condition for a no-skill environment is stated against an
exposure-matched benchmark, not against cash (§1.4).

### 1.2 Decomposition

Each path's arithmetic return is split, with the truth, into (harness `evaluate_path`):

| Part | Meaning | Needs forecasting skill? |
|---|---|---|
| `attr_cash` | interest on the whole book | no |
| `attr_premium` | weight × common factor premium | no: any long exposure earns it |
| `attr_alpha` | weight × static asset alpha | no skill to hold, skill to know it exists |
| `attr_predictive` | weight × the time-varying, forecastable part | **yes** |
| `attr_gap_expected` | weight × expected overnight event move | event forecasting |
| `attr_cost` | trading costs | — |
| `attr_noise` | unexpected remainder (and cross terms) | — |

**[V]** The parts add up to the arithmetic return on every path (test
`test_attribution_parts_add_up_to_arithmetic_return`), and the zero-alpha environments
show zero alpha and predictive attribution (`test_zero_alpha_has_no_alpha_or_predictive_attribution`).

Five things are kept apart in every report:

1. **Profitability:** growth above cash.
2. **Benchmark outperformance:** growth above equal weight, buy and hold and the
   exposure-matched benchmark.
3. **Risk compensation:** the premium part, earned by exposure alone.
4. **Forecasting skill:** precision and winner's curse of selections against the truth;
   the predictive part of attribution.
5. **Allocation skill:** the difference between a rule and the same selections held
   equally (for M3.2 sizing rules; not built yet).

### 1.3 Environments run [V]

| Env | Premium | Alpha | EW growth | Threshold rule vs EW | Oracle rule vs EW | Reading |
|---|---|---|---|---|---|---|
| e01 | 0 | 0 | −0.30% ± 0.61 | −2.44% ± 0.36 | 0.00 (no edge to find) | noise trading costs about 2.4%/yr at this turnover |
| e02 | +5% | 0 | +5.45% ± 0.61 | −2.20% ± 0.38 | 0.00 | beats cash, loses to EW |
| e03 | +5% | + | +3.98% ± 0.61 | +8.05% ± 0.37 | +11.02% ± 0.31 | skill shows only against EW |
| e04 | −5% | + | −2.89% ± 0.64 | +8.45% ± 0.36 | +15.10% ± 0.41 | beats EW and cash despite a falling market |
| e05 | time-varying (+10%, then −5% with vol 25%) | 0 | +1.36% ± 0.79 | — | — | IV ≈ EW (−0.01%); no timing rule yet |
| e06 | +5% | + then 0 | +5.69% ± 0.65 | +1.81% ± 0.37 | +4.97% ± 0.20 | half the alpha period still pays |
| e07 | +5% | + then −50% of it | +4.37% ± 0.65 | −1.17% ± 0.36 | +7.04% ± 0.29 | a decayed signal loses money |
| e08 | +5% | negative IC | +4.63% ± 0.62 | −14.57% ± 0.38 | +11.54% ± 0.34 | sign error is very costly |

The forecast rule's turnover is about 51 times a year in every environment with a signal
(5-session rebalance, signal persistence 0.9 a day). At 5 bp that is about 2.6% a year in
costs, which matches the e01 shortfall. **[I]** This is a property of the test signal,
not of real strategies, but it shows how quickly a noisy daily signal is eaten by costs.

Also run: e09 duplicate assets (IV −0.02% vs EW, as expected for identical assets);
e10 Student-t(3) tails with jumps (IV −0.14% ± 0.06% vs EW: inverse vol is slightly
worse when volatility estimates are noisy and tails are fat); e11 noise ratio 4 and 25 bp
costs (threshold rule −11.57% ± 0.38% vs EW; oracle still +4.37%); e14 liquidity stress
in engine mode (below).

### 1.4 Benchmarks and oracles

- **Cash, equal weight, buy and hold:** run in every environment.
- **Exposure-matched benchmark:** each day, the policy's invested weight spread equally
  across all assets, the rest in cash, no costs. `excess_vs_exposure_matched` isolates
  selection from exposure. **[V]** EW's excess over its own exposure match is −0.04% to
  −0.36% in all environments (cost of rebalancing back to equal weight).
- **Parameter oracle:** the same rule fed the true expected returns. Upper bound for a
  rule, not for the environment.
- **Perfect-foresight oracle:** best realized holding-period asset. An upper bound of the
  environment only (+169% a year here); never a benchmark.

**Corrected failure conditions (replace v1.0 E2):**
- In a zero-alpha environment, a rule that beats equal weight **and** the exposure-matched
  benchmark by more than 2 paired standard errors, net of costs, indicates a leak or a bug.
- A rule whose excess over cash is entirely premium attribution has no demonstrated
  forecasting value, however good its growth.
- Forecast accuracy (IC, precision, Brier score) is reported but never counts by itself as
  evidence of tradable value (Leitch and Tanner 1991; literature review §2.5). Value is
  judged on net growth against EW and the exposure-matched benchmark.

## 2. Observable estimates versus hidden truth (§3.2)

A policy sees `estimated = true + noise` and cannot know whether the true edge is zero.
The harness measures, against the truth and per decision:

- **precision** (share of selected assets with a positive true expected excess return),
- **false-positive rate** (share of truly unattractive assets selected),
- **false-negative rate** (share of truly attractive assets missed),
- **winner's curse** (mean forecast minus true expected return over selected assets),
- **true edge of the selected set** (annualised),
- turnover, costs, net growth, and the paired difference to equal weight.

The selection grid (`scripts/m3_smoke.py select --paths 200`) varies the true edge
(loading 1 or 0), the number of candidates (5, 20, 50), the noise ratio (0.5, 1, 2, 4)
and the correlation of estimation errors across assets (0, 0.5). Two rules: a fixed
threshold (hold every asset with a positive forecast) and a rank rule (hold the single
highest forecast). Results: `docs/phase3/m3/selection_grid.json`; summary in §2.1.

**Policy compliance versus usefulness.** A rule complies if it holds exactly what its
written eligibility says (E1, a software check). It is useful only if it beats the simpler
alternatives after costs. These are tested and reported separately.

### 2.1 Results [V]

Setting: zero market premium, cash 2%, 378 sessions (252 after warmup), 5-session
rebalance, 5 bp costs, 200 paths per cell, seeds 5000 + cell. "Edge" means the true
predictive loading is 1 (real signal) or 0 (forecasts are pure noise). Curse is the mean
forecast minus the true expected return of the selected assets, in basis points a day.
"vs EW" is the paired difference in annual log growth to equal weight, ± one paired SE.
Noise correlation 0 unless stated.

**With a real signal (loading 1):**

| Noise ratio | Rule | N | Precision | FP rate | Curse (bp/day) | True edge held (%/yr) | vs EW (%/yr) | Costs (%/yr) |
|---|---|---|---|---|---|---|---|---|
| 1 | threshold | 5 | 0.75 | 0.25 | 6 | 14 | +9.5 ± 0.7 | 2.6 |
| 1 | threshold | 50 | 0.75 | 0.25 | 6 | 14 | +10.0 ± 0.2 | 2.3 |
| 1 | top-1 | 5 | 0.85 | 0.06 | 8 | 21 | +14.8 ± 1.1 | 3.4 |
| 1 | top-1 | 50 | 0.98 | 0.00 | 16 | 40 | +26.5 ± 1.3 | 4.6 |
| 4 | threshold | 5 | 0.58 | 0.42 | 31 | 5 | +1.5 ± 0.7 | 2.9 |
| 4 | threshold | 50 | 0.58 | 0.42 | 31 | 5 | +1.2 ± 0.2 | 2.7 |
| 4 | top-1 | 5 | 0.61 | 0.15 | 47 | 7 | +1.0 ± 1.2 | 3.9 |
| 4 | top-1 | 50 | 0.72 | 0.01 | 87 | 14 | +6.6 ± 1.2 | 4.9 |

**With pure noise (loading 0):** precision is 0 by construction (no asset has an edge).
The threshold rule holds about half the assets at random (FP rate 0.50) and loses 1.6% to
4.2% a year to equal weight, roughly its cost drag (2.0–3.2%). The top-1 rule holds one
asset at random and loses 3.1% to 8.6% a year: costs of 2.8–4.9% plus the loss of
diversification. Its curse is the same as with a signal (47 bp/day at N = 5 and 87 at
N = 50, noise ratio 4): the best of 50 worthless forecasts looks as good as the best of 50
real ones.

**What this shows [V]:**

1. **Multiple comparisons hit rank rules, not per-asset thresholds.** The threshold rule's
   precision, FP rate and curse do not change with N (e.g. 0.58 / 0.42 / 31 bp at every N,
   noise ratio 4). The top-1 rule's curse grows with N (47 → 72 → 87 bp/day at N = 5, 20,
   50), as the expected maximum of N draws predicts (§4.3).
2. **Selection bias is large relative to the edge.** At noise ratio 4, a selected asset's
   forecast overstates its true expected return by about 16 times (threshold, curse
   31 bp/day against a true edge of 5%/yr ≈ 2 bp/day). A sizing rule fed these forecasts
   directly would oversize by that factor; shrinkage must account for selection, not only
   for the unconditional noise.
3. **More candidates still help when the signal is real:** the top-1 rule's true edge
   held rises with N (7 → 11 → 14%/yr at noise ratio 4) because the best true value also
   rises. The same breadth produces a larger curse and, with no signal, larger losses.
   Breadth is not evidence of edge.
4. **Correlated estimation errors (ρ = 0.5) improve the rank rule** (top-1, N = 50, noise
   ratio 4: precision 0.79 vs 0.72, curse 61 vs 87 bp/day, vs EW +8.0% vs +6.6%), because
   ranking cancels the common error component **[D]**. The threshold rule's precision and
   curse do not change with ρ, but its paired result rises somewhat (N = 50, noise ratio
   4: +3.0% ± 0.4 vs +1.2% ± 0.2). **[O]** Not explained yet; candidate: the common
   error moves the threshold rule's invested weight, which interacts with the cash rate.
   Not acted on.
5. **Policy compliance versus usefulness.** Both rules comply with their written rule on
   every decision (tests). Only with a real signal and noise ratio ≤ 2 are they clearly
   useful; at noise ratio 4 the threshold rule's gain over EW (+1.2–2.1%) is about half
   its cost drag, and with no signal both lose money against EW in every cell.

## 3. Monte Carlo method (§3.3)

### 3.1 What the smoke runs show [V]

- Path-level standard deviation of annual log growth for EW: about 0.137 (SE 0.0061 at
  500 paths).
- **Common random numbers work.** Paired standard error of IV − EW is 0.0002 against
  0.0061 unpaired: about 30 times smaller. Threshold − EW: 0.0036 (paired) against about
  0.0094 if the two were independent.
- Expected shortfall at 5% of annual log growth, EW, e02: −21.6% ± 1.1% with 25 tail paths;
  ES at 1%: −27.6% ± 1.6% with 5 tail paths. The ES standard error uses the asymptotic
  formula √((Var(X | X ≤ VaR) + (1 − q)(ES − VaR)²) / (n q)) (harness `_tail_se`); with
  5 tail observations it is not reliable, which the summary states by reporting the tail
  count next to each figure.

### 3.2 Path counts

| Purpose | Paths | Tail paths at 5% / 1% | Use |
|---|---|---|---|
| Exploration | 500 | 25 / 5 | means, paired differences of ≥ 1%/yr; no 1% ES claims |
| Confirmation | 5,000 | 250 / 50 | 1% ES with ~3 times smaller SE; paired differences of ~0.3%/yr |
| Tail confirmation | 10,000+ | 500 / 100 | 1% ES comparisons between rules |

Required paired paths for detecting a difference δ at about 2 standard errors:
n ≈ (2 σ_d / δ)², with σ_d the paired standard deviation. **[V]** For threshold vs EW
σ_d ≈ 0.08, so δ = 0.5%/yr needs about 1,000 paths and δ = 0.25%/yr about 4,100. For
IV vs EW σ_d ≈ 0.0045, so 500 paths already resolve 0.05%/yr.

### 3.3 Rules

1. Exploration seeds and confirmation seeds are disjoint and fixed before the run
   (confirmation seeds: 20270000 + experiment index; not used yet).
2. Every comparison is paired (same paths, CRN), and reported as mean difference ± paired
   SE, with the tail count for any tail metric.
3. **Stopping rule.** For each comparison, fix a minimum effect of practical interest δ
   (default 0.25%/yr growth; 1 percentage point of ES). Double the paths from 500 until
   either (a) the 95% interval excludes zero and its half-width is below δ / 2, (b) the
   interval lies inside ±δ (practically equivalent), or (c) a compute cap is reached
   (default 10,000 paths, or 30 minutes on a laptop per environment). Report which.
4. A confirmation run repeats the exact configuration with confirmation seeds. A result
   counts only if the sign and practical conclusion hold there.
5. **Not done this round:** no confirmation grid was launched (brief: "do not launch large
   confirmation grids yet").

## 4. Theoretical audit (§3.4)

### 4.1 Kelly shrinkage c = μ² / (μ² + s²) [D, V]

For a small return R with mean μ and variance σ², growth is G(w) ≈ wμ − w²σ²/2. With
w = c μ̂ / σ² and μ̂ ~ N(μ, s²) independent of R:

E[G] = (c μ² − c² (μ² + s²) / 2) / σ², maximised at c* = μ² / (μ² + s²), where it equals
μ⁴ / (2σ²(μ² + s²)), a share μ² / (μ² + s²) of the full-information growth.
Plug-in Kelly (c = 1) has expected growth (μ² − s²) / (2σ²), **negative whenever the
standard error exceeds the edge.** The derivation in v1.0 is correct.

**Correction to v1.0 §3.1, feasible version.** v1.0 proposed replacing μ² by
max(0, μ̂² − s²). That makes w = max(0, μ̂² − s²) / (μ̂ σ²): a hurdle at t = μ̂ / s = 1
followed by shrinkage. A direct calculation (2 million draws, σ = 1, long-only clip at 0)
gives expected growth, by true t = μ / s:

| t = μ/s | best possible | plug-in (c = 1) | half (c = 0.5) | feasible shrink | feasible: share at zero |
|---|---|---|---|---|---|
| 0 | 0 | −0.250 | −0.062 | −0.083 | 84% |
| 0.5 | 0.125 | −0.172 | +0.044 | −0.071 | 69% |
| 1 | 0.500 | +0.121 | +0.301 | +0.089 | 50% |
| 2 | 2.000 | +1.520 | +1.384 | +1.276 | 16% |
| 3 | 4.500 | +4.002 | +3.251 | +3.794 | 2% |

(Units: σ² = s² = 1; "best possible" is μ²/2, the full-information optimum.)

So the feasible shrink is **not** a good rule: it loses to a fixed half Kelly at t ≤ 2 and
to plug-in at t ≥ 2. The reason is that the estimated shrinkage factor is itself noisy and
correlated with μ̂: it shrinks least exactly when μ̂ is too high. No rule dominates; the
best choice depends on the unknown t. **The practical reading:** when t ≲ 1 (the edge is
no larger than its standard error), every estimate-driven rule loses growth on average,
and the right answer is zero or a fixed small size with a cap. Long-only clipping helps
all rules (it removes the negative bets), which is why half Kelly at t = 1 scores above
the unclipped c* value of 0.25.

### 4.2 Estimating μ² from noise [D]

E[μ̂²] = μ² + s², so μ̂² − s² is unbiased for μ² but negative with high probability when
t < 1. Truncating at zero adds upward bias. In one dimension there is no James-Stein-type
improvement that dominates; across many assets shrinking toward a common mean does help,
which is the cross-sectional shrinkage route (not in scope).

### 4.3 Selection bias and clipping [D, V]

If assets are selected because their estimate is high, the estimate of the selected asset
is biased upward even when every estimate is unbiased. For N candidates with zero true
edge and unit-variance noise, the expected best estimate is 1.16 (N = 5), 1.87 (N = 20)
and 2.25 (N = 50) standard errors (simulation, 200,000 draws). The best of 50 worthless
ideas looks like a t-statistic above 2. Shrinkage computed from the unconditional s
undercorrects after selection. **[V]** The harness measures this as the winner's curse;
the rank rule's curse grows with N while the fixed threshold's does not (test
`test_topk_winners_curse_grows_with_candidates_threshold_does_not`; grid in §2.1).
Long-only clipping is a form of selection too: holding only positive estimates biases the
held set's estimated edge upward.

### 4.4 Unknown volatility and correlated estimation errors [D]

- Kelly divides by σ̂². By Jensen's inequality E[1/σ̂²] > 1/σ²; for a sample variance from
  n normal observations, E[1/σ̂²] = (n − 1) / ((n − 3) σ²), about 3% too high at n = 63.
  Small next to mean error, but larger with fat tails or regime change (e10: inverse vol
  loses 0.14% ± 0.06% to EW).
- **Correlated estimation errors.** If errors share a common component (a model error, a
  shared data source, one analyst's bias), averaging across assets does not cancel it.
  The effective number of independent estimates is far below N, and a rule that sizes
  each position independently stacks the same mistake N times. The selection grid's
  noise-correlation axis tests this (§2.1).

### 4.5 Heavy tails and ruin [D, V]

The quadratic approximation fails when a total loss is possible: G includes q log(1 − w),
which goes to −∞ as w → 1. Numerical example (binary bet, +15%/−15%, p = 0.575, plus a
probability q of losing everything): optimal weight 1.00 with q = 0; 0.70 at q = 0.2%;
0.53 at q = 0.5%; 0.34 at q = 1%; 0.06 at q = 2%. **A 1% chance of ruin cuts the right
size by two thirds.** This is why the downside floor (Part 2, decision 4) matters more
than the volatility estimate, and why E6 tests floors of 20–100%. The harness currently
raises an error if equity reaches zero on a path; ruin paths need explicit handling in
M3.2 (recorded in §6).

### 4.6 Probability uncertainty versus miscalibration [D]

For a single binary bet G(w; p) = p log(1 + wu) + (1 − p) log(1 − wd) is linear in p, so
for a fixed w the expected growth under a belief about p depends only on the belief's mean.
**Spread in the belief does not call for a smaller bet; bias in its mean does** (v1.0 §3.2,
confirmed). Miscalibration (stated probabilities systematically wrong) is a bias and
reduces the right size. Smoke environment e13 (§5.1) confirms the other half: an
equal-weight event rule is unaffected by symmetric overconfidence, because only the size
of the bet, not the choice of event, depends on the probability's magnitude.

### 4.7 Uncertain payoffs [D]

G is concave in u and d. Uncertainty about the size of the move (u, d) lowers expected
growth for a given w and lowers the optimal w, unlike uncertainty about p. With heavy-tailed
or unknown downside, the payoff uncertainty dominates (§4.5).

### 4.8 Shared unknown parameters across repeated events [D]

If several bets share one unknown parameter (the same forecaster's bias, the same market
mechanism), log growth summed over the bets is still linear in that parameter for fixed
weights, so for a log-utility investor the expected growth again depends only on the
belief's mean. What changes is the **dispersion** of outcomes: the bets win or lose
together, so drawdowns and ruin probability rise. For any objective other than expected log
growth (drawdown limits, power utility with risk aversion above 1) shared uncertainty
lowers the right size. This is the formal reason for one effective forecast per cluster in
the forward journal and for driver budgets in the portfolio.

### 4.9 When posterior uncertainty changes the optimal size [D]

- **Single period, Gaussian, known variance:** a Bayesian with posterior mean m and
  posterior variance v sets w = m / (σ² + v + m²) by the second-order expansion; v enters
  only through the predictive second moment and is tiny next to σ² for daily returns.
  **The shrinkage comes from the posterior mean being pulled toward the prior**
  (m = μ̂ τ² / (τ² + s²) for a N(0, τ²) prior, the Bayesian analogue of c), not from v.
- **Multi-period with a persistent unknown mean:** predictive variance of the cumulative
  return grows like T²v against Tσ², so parameter uncertainty matters at long horizons
  (Barberis 2000 [T]).
- **Non-log objectives, shared parameters, unknown payoff sizes or ruin risk:** uncertainty
  does reduce size (§4.5, §4.7, §4.8).
- **Binary bet with a well-calibrated stated p:** it does not (§4.6).

### 4.10 Model ambiguity and drawdown-sensitive objectives [D]

A max-min (robust) investor sizes to the worst model in a set; the set's width is a free
parameter, so robust sizing restates the question rather than answering it. Drawdown
floors (Grossman and Zhou 1993) imply holding risk in proportion to the cushion above the
floor, which cuts risk after losses, the same procyclical behaviour as volatility
targeting. Both are candidates for later comparison, not for M3.2.

## 5. E1–E10 reviewed (§3.5)

Each experiment now lists five kinds of outcome. "SW" = software invariant (must hold on
every path; a failure is a bug). "ST" = statistical expectation (should hold within Monte
Carlo error). "EH" = economic hypothesis (may fail; failure is information). "FM" = expected
failure mode (a demonstration that a method breaks). "INC" = what counts as inconclusive.

| Exp | SW | ST | EH | FM | INC | Would invalidate the method |
|---|---|---|---|---|---|---|
| E1 (V-b) zero/negative μ supplied | weight exactly 0 at or below hurdle; no trades for them | — | — | — | — | any nonzero weight (bug) |
| E2 (V-d) positive edge | weights sum ≤ 1; no future data | zero-alpha arm: no rule beats EW and exposure-match by > 2 paired SE (**corrected**, §1.4) | sizing rules beat EW at IC ≥ 0.05 net of costs | at IC = 0 all estimate-driven rules lose to EW by turnover × cost | paired interval straddles 0 at IC 0.02 | a sizing rule that never beats EW at any IC we can plausibly measure |
| E3 true vs estimated edge | 2× Kelly gives ~zero growth on a known-parameter path | t-ratio table of §4.1 reproduced within 2 SE | shrinkage helps somewhere | plug-in negative at t < 1 | — | no rule beats fixed fractional at any n |
| E4 miscalibration | no bet when shrunk p is on the wrong side of breakeven | spread in a calibrated belief does not change optimal w (§4.6) | calibration-learned shrinkage beats raw p_s with overconfidence | Kelly on p_s with slope 2 loses growth | fewer than ~100 resolved events per cell | robust rule beaten by simple shrinkage in every cell (drop it) |
| E5 correlation | driver limits respected at target | — | driver budget lowers 5% ES at ρ ≥ 0.6 | caps-only understates loss at high ρ; crash-state correlation above calm (Longin–Solnik) | ES difference within 2 SE at 5,000 paths | driver budget worse ES than caps only at ρ ≥ 0.6 |
| E6 tails / wrong downside | realized single-event loss ≤ stated budget × true/assumed downside ratio | — | a 50% floor costs < x growth and saves > y tail | vol targeting under-reacts to jumps | 1% ES with < 50 tail paths | floor sizing worse than fixed fractional on both growth and tail |
| E7 liquidity | no negative cash; shortfalls recorded; no full-exit claim with shortfall | — | days-to-exit caps reduce trapped exposure | participation caps trap positions in a stress window (e14 [V]) | — | — |
| E8 regime / decay | — | — | rolling estimates retire a dead edge within the horizon | static sizing keeps losing (e07 [V]) | retirement date indistinguishable across rules | a rule that never reaches zero |
| E9 concentration | driver budget binds when the driver scenario exceeds its limit | effective bets ≤ N | — | — | — | — |
| E10 cash | hurdle rule holds cash when μ̂ − k s ≤ cost | zero true edge: turnover and costs not above cash baseline by more than noise | some k > 0 improves net growth near the cost band | k = 0 trades noise (e01 [V]) | — | a hurdle that also forfeits the market premium in e02 (opportunity cost of cash) |

**Changes to individual experiments:**

- **E2:** failure condition corrected (§1.4). Add a positive-premium arm; the comparison is
  to EW and the exposure-matched benchmark.
- **E3:** add the feasible-shrink finding (§4.1) as a known result to reproduce, not a rule
  to promote. Add the selection-adjusted arm (estimate chosen as best of N).
- **E4:** the first event smoke runs exposed a timing bug in the event rule and a cadence
  problem (§5.1); both fixed. Event experiments must decide at the event cadence.
  Miscalibration does not change which events an equal-weight rule picks when moves are
  symmetric, so E4 needs a sizing rule (M3.2) or asymmetric moves to test anything.
- **E5:** add a crash-state correlation arm (correlation rises in down markets).
- **E6:** floors 20/35/50/75/100% (Part 2, decision 4). Ruin handling needed (§6).
- **E8:** the e06/e07 smoke environments are the first instance; add a rule that retires a
  signal after a failed significance test, compared with a rolling estimate.
- **E10:** add the opportunity cost of cash: a hurdle that keeps the book in cash in e02
  gives up about 3.45% ± 0.61% a year against EW **[V]**. The cash hurdle must be judged
  against that cost as well as against noise trading.
- **New, E11 (vol-scaling control):** run any volatility-targeting rule with and without a
  leverage effect in the DGP (volatility rising after losses). Pass for vol targeting is a
  smaller left tail; any Sharpe gain without the leverage effect indicates an artefact
  (literature review §2.3).

### 5.1 Event environments

Setting: 5 assets, zero premium, cash 2%, about 12 events per asset a year, true
probability of the up move U[0.35, 0.65], moves ±15%, 5 bp costs, **daily decisions**,
500 paths. e12: stated probability equals the true one. e13: overconfident, stated
p = 0.5 + 2 (p − 0.5) + noise(0.05).

| Env | Policy | Growth (%/yr) | vs EW (%/yr) | Expected-gap attribution (%/yr) | Mean invested | Mean max drawdown |
|---|---|---|---|---|---|---|
| e12 calibrated | cash | +2.00 | +3.81 ± 0.81 | 0 | 0 | 0 |
| e12 | equal weight | −1.81 ± 0.81 | — | 0.0 | 100% | −32% |
| e12 | stated event | +16.17 ± 1.90 | +17.99 ± 1.72 | +32.6 | 5.8% | −49% |
| e13 overconfident | stated event | +15.84 ± 2.00 | +17.95 ± 1.73 | +32.1 | 5.9% | −50% |

**Bug found and fixed in this round [V].** `StatedEventEW` looked for events in the
session it trades into, whose overnight gap occurs before the fill, so it could never
capture an event. The first 500-path run showed growth of +0.86% (calibrated) and +0.37%
(overconfident), below cash, and an expected-gap attribution of about zero. The rule now
targets the first gap the new position carries (`Observation.first_exposed_session`,
which reads only the trading calendar); a regression test checks the target session and
that the rule captures the edge. Changing the cadence to daily was also needed, because
with a 5-session rebalance the rule sees only events right after a rebalance date.

**What this shows:**

1. With a correct timing model, an event rule fed calibrated probabilities earns the
   expected-gap edge (+32.6%/yr attributed) while invested only 6% of the time.
2. **Overconfidence does not hurt an equal-weight event rule [V, D].** With symmetric
   moves the expected move is positive exactly when p > 0.5, and the overconfident stated
   probability (slope 2 around 0.5) has the same sign, so the rule picks the same events
   (difference −0.33% ± 2.8%, unpaired because the two environments use different seeds;
   inside noise). Miscalibration costs money only through
   **sizing** (how much to bet given p), or through a hurdle that the bias moves across.
   E4 therefore belongs with M3.2 sizing rules; an equal-weight event rule cannot test it.
3. **The drawdowns are large:** putting the whole book into one ±15% binary event gives a
   mean maximum drawdown of about −49% even with a real edge. This is the size question in
   its plainest form, and why scenario-loss reporting (M3.1) comes before any sizing rule.

### 5.2 Liquidity stress in engine mode [V]

e14: all assets gap −15% on session 250 and volume drops to 5% of normal for 40 sessions;
participation 5% of ADV; whole shares; 100 paths. EW −5.47% ± 1.28%, buy and hold −5.04%,
inverse vol −5.49%, cash +2.00%. Cash wins because of the gap, not because of any rule.
The engine records the shortfalls (harness test
`test_engine_mode_records_liquidity_shortfalls`); a days-to-exit rule is an M3.2 item.

## 6. Open items and limitations

1. **Ruin paths.** `evaluate_path` raises if equity reaches zero. M3.2 must report ruin
   probability and handle total-loss paths explicitly before any experiment with floors
   near 100% or levered bets.
2. **Single-asset and driver scenarios in M3.1 set other assets to a declared zero shock.**
   With correlated assets this understates joint loss (Breuer et al. 2009). Joint
   scenarios must state every shock; a joint scenario without a default is incomplete if an
   asset is missing, which is the safer behaviour.
3. **The test signal is fast** (turnover ~51×/yr). Slower signals should be added before
   E2 so costs do not dominate every comparison.
4. **No leverage effect in the DGP yet** (needed for E11).
5. **[O]** How to set δ, the minimum effect of interest, for each metric. Proposed
   defaults: 0.25%/yr growth, 1 point of ES, 2 points of drawdown probability.
