# M3 preliminary experimental design: sizing under uncertain estimates

Status: design only, 2026-12-23. Nothing here is implemented. It builds on
PHASE3_POSITION_SIZING.md, PHASE3_RISK_MANAGEMENT.md, PHASE3_ARCHITECTURE.md (Drive,
Phase 3 Preparation) and [DESIGN_AMENDMENT_2026-12-23.md](DESIGN_AMENDMENT_2026-12-23.md).

Labels: [C] calculation, [I] judgement, [A] assumption.

## 1. The question

How should capital be allocated when expected returns, event probabilities, correlations
and downside estimates are uncertain and may be wrong?

Four statements are kept apart, because each needs more evidence than the one before:

| Statement | Needs | Example of failing it |
|---|---|---|
| **Useful forecast** | lower loss than a baseline (L1/L2) | predicts Broadcom's beat, which is the 8/8 base rate |
| **Positive expected value** | the forecast differs from what the price already implies, in the right direction | right that capex rises, but the price already assumes more |
| **Worth taking at the current price** | expected value after costs, taxes and the cash alternative > 0 | 30 bp edge, 40 bp round-trip cost |
| **Size justified by evidence** | the uncertainty of the edge estimate is small relative to the edge | edge estimated from 8 observations with a standard error larger than the edge |

M3 is about the last two rows. It cannot create the first two. With no credible edge
the correct size is zero, and the experiments below must show that each rule reaches
zero in that case.

## 2. Methods and what goes wrong with each

| Method | Inputs | Main failure under misspecification |
|---|---|---|
| Fixed fractional (constant weight per eligible idea) | none beyond eligibility | ignores risk differences; with zero edge it still pays costs |
| Equal risk (inverse volatility) | volatility | ignores correlation; volatility underestimates gap and tail risk |
| Volatility targeting (scale the book to a target volatility) | portfolio volatility forecast | procyclical: cuts after losses, adds after calm periods; lags regime changes |
| Fractional Kelly on an estimated edge | mean, variance (or p, u, d) | very sensitive to the mean; a plug-in estimate oversizes on average (§3) |
| Scenario-loss budgeting | a stated adverse scenario per position and per driver | a scenario is not a bound; a wrong scenario gives false comfort |
| Robust sizing (worst case over a set of probabilities or payoffs) | an uncertainty set | the set's size is a free parameter; too wide gives zero, too narrow gives Kelly |
| Driver-level budgets | driver tags, a scenario per driver | depends on knowing the drivers; unknown common drivers are missed |
| Cash as an explicit choice | a hurdle: costs + estimation uncertainty | a hurdle that is too low lets noise trade |

## 3. Results that shape the design [C]

1. **Kelly with an estimated mean.** For a continuous return with mean μ and variance σ²,
   full Kelly is w* = μ / σ². If μ̂ ~ N(μ, s²) and the size is w = c μ̂ / σ², the c that
   minimises the expected shortfall in growth is c = μ² / (μ² + s²). It needs the true μ,
   so it cannot be computed, but it shows the direction: when the standard error s is as
   large as μ, the right multiplier is about 0.5; when s = 2μ it is 0.2. "Half Kelly" is
   therefore not conservative when the edge is barely measured. A feasible version uses
   max(0, μ̂² − s²) in place of μ².
2. **Binary events.** G(w) = p log(1 + w u) + (1 − p) log(1 − w d) is **linear in p**. If
   the belief about p is a distribution with mean p̄, expected growth depends only on p̄.
   Spread in the belief does not call for a smaller bet; **bias** in p̄ does. So for event
   bets the thing to estimate and shrink is calibration (how far stated probabilities sit
   from realized frequencies), not the width of the belief. Uncertainty in u and d does
   enter non-linearly and does shrink the size.
3. **Breakeven bias.** With u = d = 0.15, w* = (2p − 1) / 0.15. At a stated p = 0.60 the
   full-Kelly weight is 1.33 (capped at 1.0 long-only, no leverage). If the true p is 0.55,
   the optimum is 0.67 and the capped bet earns 0.37% log growth per bet, the same as a bet
   of 0.33 with three times the swings. If the true p is 0.50, every positive weight loses
   growth (−1.1% per bet at w = 1). A 10-point calibration error on a 60% forecast moves the
   right size from "all in" to zero.
4. **Driver scenarios do not add across scenarios.** For driver scenario k, the loss is
   L_k = Σ_i w_i ℓ_ik. The portfolio's stress figure is max_k L_k, plus any joint scenario
   stated explicitly. Summing L_k across drivers that share positions counts the same
   position several times (amendment §4).

## 4. Experiments

All experiments are synthetic, seeded and offline. The allocator never sees the
data-generating parameters unless the row says so. Costs use the existing `CostModel`
with stated parameters. Each runs a grid of conditions with at least 500 paths per cell.

Common metrics: mean and median log growth; growth relative to cash and to the oracle
(the same rule fed the true parameters); probability of a drawdown worse than 20% and
40%; expected shortfall of 1-year returns at 5%; turnover; total costs; share of time in
cash; for sparse events, the number of bets taken.

Common baselines: cash; equal weight over eligible ideas; inverse volatility (M2); the
oracle rule.

### E1 (V-b) Explicit zero or negative expected returns

- **Question:** do rules that consume expected returns follow their written eligibility
  policy?
- **DGP:** 20 assets; supplied expected returns drawn from {−1%, 0, +1%} per month.
- **Allocator sees:** the supplied values (they are the input under test).
- **Hidden truth:** none needed.
- **Pass:** weight is exactly zero for every asset at or below the hurdle; no trade is
  generated for them; residual goes to cash.
- **Establishes:** policy compliance. **Cannot establish:** anything about returns.

### E2 (V-d) Positive-edge signals

- **Question:** given a real edge, how do allocation rules distribute capital?
- **DGP:** 30 assets, daily returns with one market factor and idiosyncratic noise; a
  signal with known information coefficient IC ∈ {0, 0.02, 0.05, 0.10} drives eligibility
  and an edge estimate.
- **Allocator sees:** the noisy signal and past prices.
- **Hidden truth:** each asset's true expected return.
- **Compare:** equal weight, inverse vol, fractional Kelly at c ∈ {0.25, 0.5, 1} on the
  estimate, loss budget.
- **Failure:** any rule with IC = 0 that beats cash after costs on average (a bug or a
  leak); any rule whose median growth at IC = 0.10 is below equal weight without lower
  drawdown in exchange.
- **Establishes:** relative behaviour given an edge of known size. **Cannot establish:**
  that we have such an edge.

### E3 True versus estimated edge

- **Question:** how much does sizing on an estimated mean cost, by sample size?
- **DGP:** one asset, true monthly Sharpe 0.1–0.3; the edge is estimated from n ∈ {12, 36,
  120, 600} past observations.
- **Allocator sees:** μ̂ and its standard error s.
- **Hidden truth:** μ.
- **Compare:** plug-in Kelly, c = 0.5, feasible shrink c = max(0, μ̂² − s²) / μ̂², fixed
  fractional, cash.
- **Failure:** plug-in Kelly's median growth below cash at small n (expected; the
  experiment measures by how much) is not a failure of the code; a shrink rule that is
  worse than fixed fractional at every n is a failure of the rule.
- **Establishes:** how many observations an edge needs before Kelly-type sizing helps.

### E4 Probability miscalibration (binary events)

- **Question:** what happens when stated probabilities are biased?
- **DGP:** sparse binary events, 2–6 per quarter, payoffs +u / −d with u, d ∈ [5%, 30%];
  true p from a prior; the forecaster states p_s = 0.5 + k (p − 0.5) + bias with
  k ∈ {0.5, 1, 1.5} (under- and overconfidence) and bias ∈ {0, ±0.05}.
- **Allocator sees:** p_s and stated u, d.
- **Hidden truth:** p, true u and d.
- **Compare:** Kelly on p_s; Kelly on p_s shrunk toward 0.5 by a factor learned from past
  resolved events only; robust (worst p in [p_s − δ, p_s + δ]); fixed loss per event; cash.
- **Failure:** any rule that bets when the shrunk probability is on the wrong side of
  breakeven; robust sizing that is beaten by simple shrinkage in every cell (then drop it).
- **Establishes:** the value of measuring calibration before sizing. Links directly to the
  forward journal's Brier record.

### E5 Correlation misspecification

- **Question:** what does assuming independence cost when positions share a driver?
- **DGP:** 10 positions; true pairwise correlation ρ ∈ {0, 0.3, 0.6, 0.9} through one
  common driver; the allocator assumes ρ = 0.
- **Allocator sees:** driver tags (correct in one arm, missing in another).
- **Hidden truth:** ρ.
- **Compare:** per-position loss caps only; per-position caps plus a driver budget;
  inverse vol with shrunk covariance.
- **Failure:** the driver-budget arm shows a worse 5% expected shortfall than caps only at
  ρ ≥ 0.6.
- **Establishes:** whether driver budgets are worth their complexity. Case 01's AI supply
  chain is the motivating example.

### E6 Heavy tails and wrong downside

- **Question:** what happens when the scenario loss or the volatility understates the
  real downside?
- **DGP:** returns with Student-t tails (ν = 3–5) and overnight jumps; the allocator's
  scenario loss is 25% while the true worst case reaches 60–100% (bankruptcy) with small
  probability.
- **Allocator sees:** volatility and the stated scenario.
- **Hidden truth:** the jump process.
- **Compare:** vol targeting, scenario-loss budget, scenario budget with a minimum loss
  floor (for example, ℓ ≥ 50% for single names), fixed fractional.
- **Failure:** any rule whose realized single-event loss exceeds its stated budget by more
  than the ratio of true to assumed downside (that would be a code error, not a model one).
- **Establishes:** how much a downside floor costs in growth and saves in tail loss.

### E7 Liquidity shocks

- **Question:** can positions be exited when liquidity drops with prices?
- **DGP:** volume falls 50–90% during stress windows, together with a price drop.
- **Allocator sees:** lagged ADV only.
- **Hidden truth:** the stress schedule.
- **Compare:** participation caps at 1%, 5%, 10% of ADV; position caps as days-to-exit.
- **Failure:** cash below zero or unrecorded residual exposure (engine checks); a policy
  that reports full exit while shortfalls exist.
- **Establishes:** the days-to-exit limit implied by a given capital size ($25k, $100k,
  $1M illustrative).

### E8 Regime change and edge decay

- **Question:** how quickly does each rule stop sizing an edge that has gone?
- **DGP:** a real edge that drops to zero (or turns negative) at an unknown date.
- **Allocator sees:** realized returns of its own past bets.
- **Compare:** static sizing; sizing on a rolling or exponentially weighted edge estimate;
  a retirement rule (stop after a drawdown or a significance test fails).
- **Failure:** a rule that never reaches zero after the edge is gone within the test
  horizon.
- **Establishes:** the cost of reacting slowly versus the cost of false retirement.

### E9 Common-driver concentration

- **Question:** how far does the number of positions overstate diversification?
- **DGP:** N ∈ {5, 10, 20} positions, a share of them on one driver.
- **Measure:** effective number of independent bets (inverse of the sum of squared risk
  contributions) against N; scenario loss for that driver.
- **Failure:** a driver budget that does not bind when the driver scenario exceeds its
  stated limit.
- **Establishes:** the reporting needed so a human sees concentration before trading.

### E10 Cash as a decision

- **Question:** does each rule stay in cash when the edge is below costs plus estimation
  uncertainty?
- **DGP:** true edges in a band around the round-trip cost.
- **Allocator sees:** estimates with standard errors.
- **Compare:** each sizing rule with and without a hurdle `μ̂ − k·s > cost`, k ∈ {0, 1, 2}.
- **Failure:** with zero true edge, turnover and costs above the cash baseline by more than
  noise.
- **Establishes:** a defensible hurdle for the eligibility step.

## 5. What depends on real forecasting skill

| Component | Needs credible estimates of value? |
|---|---|
| Experiment harness, DGP library, metrics | no |
| Scenario-loss and driver-exposure calculator (report only) | no |
| Position caps, days-to-exit, participation | no |
| Volatility targeting | no (needs volatility only) |
| Cash hurdle mechanics | no (the hurdle's level does) |
| Kelly-type sizing, robust probability sets | **yes**: without a calibrated edge they size noise |
| Calibration-based shrinkage of stated probabilities | **yes**: needs resolved forecasts, which the journal will supply slowly |
| Black-Litterman or mean-variance on views | **yes**; deferred |

## 6. Recommended minimal M3 sequence

| Step | Content | Est. sessions |
|---|---|---|
| M3.0 | Synthetic harness: DGP library (factor, t-tails, jumps, sparse binary events, liquidity stress, regime switch), seeded, using the M1–M2 engine | 1–1.5 |
| M3.1 | Scenario-loss and driver-exposure reporting (no sizing changes) | 1 |
| M3.2 | Sizing functions with a reason log: fixed fractional, vol target, loss budget with floor, capped fractional Kelly on a shrunk edge, cash hurdle | 1.5 |
| M3.3 | Skill-independent experiments: E1, E5, E6, E7, E9, E10 | 1.5 |
| M3.4 | Edge-dependent experiments: E2, E3, E4, E8 | 1.5 |
| Gate | Review: keep only rules that beat the simpler ones somewhere without losing badly elsewhere | discussion |

About 7 sessions. Stopping rule: if loss-budget sizing with driver budgets and a cash hurdle
is not beaten by any Kelly-type rule in E2–E4 at the edge sizes we can plausibly measure,
stop there and do not build robust or Bayesian sizing.

## 7. Open choices for review

- The single-name downside floor in E6 (50% is proposed; it is a judgement).
- Whether driver budgets use scenario losses (proposed) or volatility contributions.
- How the forward journal's Brier record would feed calibration shrinkage in E4, once
  enough clusters have resolved (§7 of the scoring amendment says that is years away).
