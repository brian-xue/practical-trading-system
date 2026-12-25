# Experiment 1 — Experimental design

This is the design actually run. The first-round plan is `docs/phase4/EXPERIMENTAL_DESIGN.md`
(corrected for timing and benchmark fairness in this round). Stages follow brief §14.

## 1. Question

Given the same forecasts, the same capped-linear target (70% requested gross, 25% cap) and
the same market paths, does the rule that turns "where I am" into "what I trade today"
change net wealth growth, and why? Target construction is held fixed except where the brief
asks for target-side alternatives (forecast smoothing, hysteresis, the ranking check).

## 2. Market

Phase 3's validated generator (`pts.portfolio.synthetic`), unchanged: ten assets, one market
factor (16% vol, beta 1, 5% premium), 20% idiosyncratic vol, zero cash rate, four years of
1,008 sessions with a 252-session warm-up. Each asset has a latent expected-return signal,
AR(1) with persistence 0.9 (half-life 6.6 sessions) and daily predictive vol 0.10%. The
observed forecast is the signal plus i.i.d. noise 1.5 times its size. The forecast at close
t predicts the return from the open to the close of t+1.

## 3. Environments (staged, not a full factorial)

| Group | Cells | Purpose |
|---|---|---|
| Signal strength | zero_info, weak (½), base, strong_diag (2×, diagnostic only) | information content |
| Signal half-life | 1, 5, 20, 60, 120 sessions | persistence of the true signal |
| Forecast noise | noisier (3×), noise_persistent (errors AR 0.9), noise_correlated (0.5 across names) | persistence of errors vs signal |
| Deterioration | signal_vanishes (session 630), signal_decays (over a year), signal_inverts_6m, edge_drifts | model uncertainty |
| Market | high_vol, low_vol, vol_clustering, jumps (with overnight gaps), duplicates (two near-copies), stress (GARCH + correlation rise) | regimes |
| Costs | 0, 1, 5, 10, 20, 50 bp per side; estimated cost 0.5× and 2× actual; costs up to 4× in stress | cost level and error |
| Execution | one-session stale forecast; whole shares at $1k, $10k, $100k, with and without a $1 minimum fee | realism and scale |

## 4. Policy families (brief §6)

All share `TradeRule` (how far to move) and optional `TargetFilter` (what to aim at). See
`CLOSED_LOOP_ARCHITECTURE.md` for definitions and `TARGETED_LITERATURE_REVIEW.md` for the
theory behind each.

| Family | Variants explored |
|---|---|
| A immediate | daily, weekly (the Phase 3 policy), monthly |
| B partial | alpha 0.05, 0.1, 0.2, 0.33, 0.5, 0.75; weekly partial; cost-scaled alpha (confirmation only) |
| C fixed band to target | absolute 1, 2, 5 pp; relative 25%, 50% |
| D band to boundary | absolute 1, 2, 5 pp; with and without full exit at a zero target |
| E cost-aware band | half-width c·(cost·V/var)^(1/3), c ∈ {0.05, 0.1, 0.2, 0.4}; with zero exit |
| F smoothing | forecast EWMA 3, 5, 10, 20; target EWMA 3, 5, 10; target moving average 5, 20 (tranching); steady-state Kalman forecast filter; combinations with partial |
| G hysteresis | entry/exit z-thresholds (0.25/−0.25), (0.5/0), (0.5/−0.5), (0/−0.5) |
| H asymmetric | buy 0.2 / sell 1.0; buy 1.0 / sell 0.2; buy 0.2 / sell 0.5 |
| I minimum benefit | trade only if estimated benefit − risk − cost > 0, gamma 10–100; observable and oracle persistence |
| J control benchmark | deferred: reduces to B under this market (architecture §8) |
| Exposure references | weekly at gross 0.85 and 1.0; weekly at 0.58 (matched to the band, confirmation) |

## 5. Fairness rules

- Every policy in a cell sees the same paths, forecasts and initial wealth (paired design).
- Every executable policy pays the same realised cost with the same next-open fills.
  Frictionless results appear only in the 0 bp cells and are labelled as references.
- Exposure is reported for every policy (requested, realised intraday gross). Where a
  policy's average exposure differs from the baseline, an exposure-matched benchmark is
  required before calling a return difference an improvement.
- Matched benchmark parameters (gross 0.58 for the band) come from exploration paths, never
  from confirmation paths.
- Oracle inputs (true persistence, latent signal) appear only in rules named "oracle" and are
  never candidates.

## 6. Stages

| Stage | Content | Paths | Seed |
|---|---|---:|---|
| A | corrections, framework, reviewer reproduction, turnover decomposition | 300–2,000 | 20261224 (D5), 20261225 |
| B | exploration: b1 base × policies, b2 surfaces (speed, bands, smoothing), b3 environments, b4 robustness | 300 per cell, 103 cells | 20261227 |
| C | candidate reduction | — | — |
| D | frozen confirmation (`CONFIRMATION_PROTOCOL.md`) | 4,000 per cell; 2,000 ranking | 20261228, 20261229 |

Seeds of earlier stages are never reused for confirmation.

## 7. Metrics

Per path, from marked-to-market wealth (`pts.portfolio.position.metrics`): annualised log
growth (primary), arithmetic return, volatility, maximum drawdown, time underwater, daily 5%
expected shortfall, terminal wealth and its quantiles, probability of loss, probability of a
drawdown above 20%, turnover, cost drag, gross return, predictable-return capture, realised
intraday gross, tracking distance to target, orders, buy–sell reversals, unfilled orders,
holding period, Sharpe ratio (supplementary). Ratios with a denominator under 0.5% are
reported as null. Paired differences carry cross-path standard errors.

Predictable-return capture is Σ w_t · μ_t over the open-to-close interval, using the latent
expected return; it is a diagnostic of how much of the true edge the portfolio held, not an
input to any policy.

## 8. Runtime

Exploration ran in several invocations with a cache; the last one recorded 537 s on four cores. Confirmation is
measured at 23 s per 400-path chunk per cell for ten policies, about 12 minutes on four
cores. Memory stays under 2 GB per worker with 400-path chunks.
