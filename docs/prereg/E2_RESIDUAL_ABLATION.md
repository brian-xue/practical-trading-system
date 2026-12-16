# E-2 pre-registration: residual features as a bounded feature ablation (Track E)

Written 2026-12-16, before any E-2 return was computed. Approval: Brian, 2026-12-16 22:57Z
("Treat residual reversal as a bounded feature-ablation experiment. Compare identical monthly
models with and without residual features. Keep model settings, training windows, execution
assumptions and portfolio construction fixed. Report incremental IC, net performance, turnover
and holdings stability. Freeze the daily reversal strategy.").
Config: `configs/experiments/e2_residual.yaml`. Runner: `scripts/e2_run.py` (refuses to run
unless this file is committed and unchanged). Ledger hypothesis id: `E-2`.

## 1. Status: exploratory, not confirmatory

E-2 uses the E-1 setup on the frozen small-cap snapshot `20261213-352eb2bc9910`, whose
2022-2026 window was already seen (H-7, H-8, E-1). Every run is an `exploratory_reuse` access
(`pts.locked`), names the earlier trials that saw the window, and is recorded with
`confirmatory: false`. Nothing in E-2 confirms anything. The daily residual reversal strategy
(E-RR pilot) stays frozen: E-2 does not change its parameters, execution or costs, and does not
run it. E-2 does not use or change anything in Track A or D-0.

## 2. Question

Do residual (idiosyncratic) reversal signals add information to the monthly small-cap models,
and does any added information survive costs in the same portfolios?

## 3. Design

Six pairs of runs. Inside each pair everything is identical (snapshot, universe and corrections,
model and hyperparameters, training window from the first eligible month, yearly refit,
out-of-sample start 2022-01, monthly horizon, top fifth with 30% buffer or continuous tilt,
next-open fills, 10 bps half spread plus impact) except the feature list:

- **base:** the eight E-1 price features (12-1 and 6-1 month momentum, one-month reversal, 252-
  and 63-day volatility, 21-day maximum return, distance from the 52-week high, 63-day dollar
  volume);
- **res:** the same eight plus four residual features, `pts.features.residual.DECISION_FEATURES`:
  the Avellaneda-Lee s-score and the 1-, 5- and 21-day residual returns. They are computed on
  each decision date only, from daily returns up to that close, with factors from the stocks
  eligible that day and the paper's parameters (15 factors, 252-day correlation window, 60-day
  residual window, the half-window speed filter), unchanged from the E-RR pilot. Ranked to
  [-0.5, 0.5] like every other feature; unscored names get the middle.

Pairs: {gbm rank target, gbm raw excess-return target, ridge rank target} x {top fifth, tilt}.
The vol + 52-week-high composite runs under both constructions as the benchmark. One
sensitivity, every variant: 25 bps half spread.

## 4. Statistics

- **Incremental IC:** for each model, the out-of-sample monthly rank IC of the base score and
  of the res score with next-month excess return, their paired monthly difference (NW t), the
  partial IC of the res score given the base score, and the mean rank correlation of the two
  scores. For each residual feature: its own rank IC and its partial IC given the eight price
  features.
- **Net performance:** per pair, the paired monthly net-return difference (res minus base) with
  NW t and a TOST equivalence test at 0.25% a month; net Sharpe of both runs; factor alpha and
  active return against equal weight for every run (as in E-1).
- **Turnover and holdings stability:** monthly one-way turnover, month-to-month name overlap,
  cost drag, and the weight overlap between the base and res runs of each pair.

## 5. Primary statistics and reading (fixed now)

- **Information:** the paired monthly IC difference of the gbm rank-target score (res minus
  base). Residual features add information if its mean is positive with NW t >= 2.
- **Money:** the pooled paired net difference, the mean over the six pairs each month (res minus
  base, net of costs, main cost level). They add net return if positive with NW t >= 2; they
  make no economically meaningful difference if the TOST shows equivalence within 0.25% a month;
  they lower net return if t <= -2; otherwise the result is inconclusive.

Either way the result is exploratory. A positive result would need its own confirmation on a
sample not yet seen (mid caps or the forward record), pre-registered before it runs.

## 6. Ledger

Each run is one `E-2` ledger row (12 pair runs and 2 benchmarks, then the same 14 at 25 bps),
purpose `exploratory_reuse`, role `trial`, `benchmark` or `sensitivity`.
Report: `reports/e2/e2_residual__<snapshot>.json`, statistics only.
