# Phase 4 — Synthetic experimental design and metrics

Status: design, 2026-12-24. Covers Parts 11 and 13 of the brief. Nothing here is frozen:
each experiment gets a frozen protocol (hypotheses, seeds, metrics, minimum effects) before its
confirmation run, following the Phase 3 practice (`docs/phase3/m32/` protocols).

## 1. Principles

1. **Stage the environments.** Establish a mechanism in the simplest world where theory gives
   an answer, then add one complication at a time. No Cartesian grids.
2. **Every rule faces a fair benchmark.** At minimum: buy-and-hold of the same target, the
   target with immediate adjustment, and a constant-exposure portfolio whose exposure equals the
   rule's **ensemble-average** exposure (path-wise matching is a hindsight bias; see
   `DEMONSTRATIONS.md`). Where risk differs, also an ex-ante volatility-matched version.
3. **Report total marked-to-market wealth.** Realised P&L is a diagnostic, never an outcome.
4. **Common random numbers.** All rules in a comparison see the same paths; differences are
   paired.
5. **Oracle isolation.** Hidden parameters are used only for labelled diagnostics and labelled
   oracle benchmarks, never by a candidate rule.
6. **Average over rebalance offsets** when comparing calendar rules (timing luck).
7. **Exploratory then confirmatory**, with separate seeds.

## 2. Environments

The existing generator (`src/pts/portfolio/harness/dgp.py`) already provides a one-factor
market with idiosyncratic risk, Student-t tails, overnight jumps (single-name and common),
Markov regimes (`RegimeChain`), GJR volatility clustering with a leverage effect (`VolSpec`),
stress-dependent correlation (`StressCorrSpec`), persistent and decaying predictive signals
(`SignalSpec`), scheduled events, duplicates and liquidity stress. Three additions are needed
(marked **new**).

| # | Environment | Data-generating process | Observable / hidden | Analytical expectation | Benchmarks | Policy families | Failure modes probed | What it can establish |
|---|---|---|---|---|---|---|---|---|
| E0 | Discounted martingale | GBM with `μ = r` (arithmetic) | prices / none | every self-financing rule has `E[W̃_T] = W_0` | BH, cash | all | — | detects simulator bias; MC error scale |
| E1 | Zero log drift | GBM with `μ − ½σ² = 0` | prices / none | constant mix earns `½w(1−w)σ²` log growth; BH median flat | BH, matched constant exposure | rebalancing, grids | confusing median and mean | variance effect versus wealth |
| E2 | Positive premium | GBM, premium 4–6%, σ 16–40% | prices / premium | rules out of the market lose `p_out × premium` | BH, matched | stops, DCA, grids | opportunity cost | the premium cost of each rule |
| E3 | Negative drift | GBM, premium −10% | prices / drift | exits help | BH, cash | stops, trend | — | upper bound on stop benefit |
| E4 | Price-level mean reversion (**new**) | log price OU around a level that is fixed or drifts; per-session innovations | prices / level, speed | concave rules earn if the level is stable; lose if it moves | BH, matched, filter-based oracle | grids, constant mix, averaging down | moving equilibrium; breakdowns | when "buy the dip" is a real edge |
| E5 | Momentum (**new** return autocorrelation) | AR(1) in daily or weekly returns, ρ in {0.02, 0.05, 0.1} weekly | prices / ρ | stops can earn (Kaminski–Lo) | BH, matched | stops, trend, pyramiding | whipsaw | the ρ at which stops break even after costs |
| E6 | Regime switching | `RegimeChain`: bull/bear with persistence | prices / regime | exits help if detection is fast relative to duration | BH, matched, Wonham-filter oracle | stops, trend, vol targeting, CPPI | short regimes; false alarms | stop value versus regime duration |
| E7 | Volatility clustering, leverage effect | GJR (`VolSpec` γ > 0) | prices / σ_t | vol targeting stabilises risk, small growth effect | BH, matched | vol targeting, vol-scaled stops | lagging σ̂ | risk effect versus return effect |
| E8 | Jumps and gaps | overnight jumps, common jumps | prices / jump times | stops fill at the gap, not the stop | same rule with no gaps | stops, grids | loss beyond the stop | gap cost of stops |
| E9 | Permanent impairment, delisting | one large negative jump with no recovery, or delisting to zero | prices / event | concave rules accumulate the loser | BH, capped rules | grids, averaging down, stops | unbounded averaging down | why inventory caps and invalidation matter |
| E10 | Correlated multi-asset, stress correlation | `StressCorrSpec` | prices / stress level | diversification falls in stress | static weights | rebalancing, driver stops | correlation breakdown | rebalancing risk in stress |
| E11 | Predictive signals (Phase 3) | `SignalSpec` half-lives 5, 20, 60; forecast-error persistence | forecasts / signal | GP: slower adjustment for fast signals when costs matter | immediate adjustment | α, bands, hysteresis | cost drag | **Experiment 1** |
| E12 | Cash inflows (**new**) | any of the above plus monthly contributions | prices, flows / — | DCA of income is the schedule | lump sum, same flows | entry and deployment rules | MWR vs TWR confusion | deployment rules with real contributions |

Price-level OU must keep prices positive: simulate log price `p_t = c_t + d_t`, with
deviation `d_{t+1} = (1 − κ) d_t + σ ε_t` and level `c_t` either constant or following a random
walk or a drift. The level and κ are hidden.

## 3. Policy families per environment

| Family | Parameters (exploratory ranges) | Environments |
|---|---|---|
| Immediate adjustment (Phase 3 default) | rebalance every 1, 5, 21 | all |
| Partial adjustment | α ∈ {0.1, 0.2, 0.33, 0.5, 1} | E11, E2, E7 |
| No-trade band, to edge or to target | b ∈ {0.5, 1, 2, 5} weight points; scaled by σ and cost | E11, E1, E10 |
| Hysteresis on eligibility | entry z = a, exit z = b, b < a | E11 |
| Fixed and trailing stops with cooldown | s ∈ {5, 10, 20, 30}%, cooldown 0/5/21/63 | E2, E3, E5, E6, E8 |
| Partial / progressive reduction | fraction per trigger 1/3, 1/2; linear in drawdown | E5, E6 |
| Grid (capped inventory) | spacing 2–10%, levels 5–20 | E1, E2, E4, E9 |
| Averaging down (capped) | add at −10/−20/−30% up to cap | E4, E9 |
| CPPI / floor | m ∈ {2, 3, 5}, floor 70–90% | E2, E6, E8 |
| Vol targeting | target σ, lookback 21/63 | E7 |
| Filter-based exposure (benchmark) | posterior regime or drift | E5, E6 |
| Lump sum / DCA / VA | tranches 3, 6, 12 | E2, E12 |

Thresholds are explored on synthetic paths only; no threshold is fitted to real prices.

## 4. Fair comparison controls

| Control | Implementation |
|---|---|
| Initial capital | identical |
| External cash flows | identical schedule; report terminal wealth, TWR and MWR |
| Average exposure | constant-exposure benchmark at the ensemble-average exposure of the rule |
| Risk | ex-ante volatility-matched benchmark using only decision-time estimates |
| Leverage | none (gross ≤ 1) unless stated |
| Costs | same cost model; results at 0, 5 and 20 bp one-way |
| Taxes | excluded (tax engine deferred); flag rules whose ranking taxes would change |
| Rebalance offsets | averaged across offsets for calendar rules |

## 5. Statistical discipline

- Paired differences with Monte Carlo standard errors; Phase 3 minimum effects carried over as
  provisional: 0.25 pp a year of log growth, 2 pp of drawdown-event probability, 1 pp of
  expected shortfall.
- Equivalence (TOST) where a rule is proposed as a simpler substitute.
- Bonferroni over each experiment's primary comparisons; secondary results labelled.
- Pilot runs estimate standard deviations of paired differences; confirmation path counts set
  for 80% power at the minimum effect.

## 6. Metrics

Phase 3 metrics (mean and median annualised log growth, terminal wealth distribution,
volatility, maximum drawdown, P(DD ≥ 20%, 40%), expected shortfall, ruin, gross exposure,
turnover, costs, effective number of positions, driver concentration) plus:

| Metric | Definition | Why |
|---|---|---|
| Realised P&L | sum over closed lots of (exit − entry) × shares − costs | the number a trading record shows |
| Unrealised P&L | open lots marked at the close | the number it hides |
| Total P&L | realised + unrealised = W_T − W_0 − flows | the outcome |
| Tail of total relative to realised | worst 1% total P&L ÷ mean realised P&L | flags short-convexity records |
| Time underwater | fraction of sessions below the running peak | lived experience |
| Time to recovery | sessions from trough to new peak (censored) | lived experience |
| Maximum inventory | peak shares or peak exposure per asset | capital requirement |
| P(all slots full), P(cash short for next buy), P(cash exhausted), min cash | kept separate: a grid can fill every level while still holding cash (corrected 2026-12-24, see DEMONSTRATIONS.md) | grids, averaging down, VA |
| Stop-out frequency | protective exits per asset-year | whipsaw exposure |
| Re-entry frequency | re-entries per asset-year | |
| Whipsaw cost | Σ over stop→re-entry pairs of (re-entry − exit price)/exit + 2 × cost | the main stop cost |
| Missed recovery | asset return over H sessions after exits that did not re-enter, when positive | |
| Losses avoided | asset return over H sessions after exits, when negative | the stop's benefit |
| Crash exposure | average exposure during the worst 5% of market sessions or windows | did it de-risk when it mattered |
| Capital utilisation | average gross exposure | cost of protection |
| Contribution-adjusted wealth | terminal wealth minus contributions compounded at the cash rate | flows-fair outcome |
| TWR / MWR | time-weighted and money-weighted returns | separates manager from flow timing |
| Forecast-weight alignment (oracle diagnostic) | correlation of weights with true expected returns | labelled diagnostic only |

## 7. Staging

1. **Stage A (mechanism):** E0–E3 and E11 with the closed-loop runner; check every rule's mean
   against theory in E0 (detects bugs). Most of D0–D6 already covers this for single assets.
2. **Stage B (complications):** add E5–E8 for stops; E4 and E9 for concave rules; E10 for
   multi-asset rebalancing.
3. **Stage C (deployment):** E12 cash flows for entry rules.
4. **Confirmation:** one frozen protocol per experiment, small number of primary comparisons.
