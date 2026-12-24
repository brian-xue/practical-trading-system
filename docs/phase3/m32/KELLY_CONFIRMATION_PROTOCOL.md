# Kelly decomposition: frozen confirmation protocol

Frozen 2026-12-24, before any confirmation result was produced. Synthetic experiments only.

protocol JSON sha256: `053f7fa38ec05240ca672f77bc9f1fcdacb62db1f1eb66fbe182cee098e601f0`

`scripts/m32_kelly_confirm.py` refuses to run unless `kelly_confirmation_protocol.json` matches
the hash above and has no uncommitted changes. The confirmation run is a single run; any
repeat after a failure is recorded in the results file with its reason.

## 1. What informed this protocol

The hypotheses, comparisons, cells and path counts were chosen after the exploratory stages
(`kelly_decomp_repro.json`, `kelly_decomp_stage1.json`, `kelly_decomp_stage2.json`; seeds 8741,
20261225, 20261226; 200 paths per cell). The confirmation uses a seed (20261231) that no earlier
run in the repository used, so no confirmation path was seen during exploration. A smoke test
on 8 paths per cell checked only that the script runs and writes every field; its numbers were
not inspected and its output was deleted.

The exploratory results that motivate each hypothesis are quoted in section 3 so that a reader
can see how much the confirmation is expected to move them.

## 2. Notation and scope

Every portfolio is written as w_i(t) = g(t) q_i(t), with g the target gross exposure and q a
nonnegative relative allocation summing to one over the eligible names (`gq.py`). Caps of 25%
per name are applied after scaling by deterministic water-filling; shortfall from an
infeasible cap is held in cash and recorded.

* `kelly_raw_0.5`: the existing M3.2 raw half Kelly (`KellySizer(0.5, cap 0.25, gross 1.0)`,
  Gaussian, covariance-aware, raw forecasts). Its realized pre-execution weights define g_K(t).
* `gk:<q>`: allocation rule q scaled to Kelly's own gross g_K(t) at every rebalance. This
  exposure schedule is a **diagnostic control**: it depends on Kelly and is not an
  implementable alternative on its own.
* `gk:eq` equal weight on eligible names (the reviewer's matched EW), `gk:lin` weights
  proportional to positive forecast mu, `gk:dk` mu / variance, `gk:ck` the unconstrained-gross
  covariance active-set solution S^-1 mu on the eligible set, `gk:krp` Kelly's nonzero weight
  values assigned to the eligible names in order of mu, `gk:kshp` the same weight values
  assigned to the eligible names in a random priority order drawn once per path from the
  policy's own random stream (persistent shuffle), `gk:kshf` a fresh random order at every
  rebalance, `gk:ksup` equal weight on Kelly's own support. The shuffles and `gk:krp` keep the
  number of positions, the weight distribution, the Herfindahl index and the effective number
  of positions before capping and execution.
* Also run and reported, not in the decision family: `ew_elig`, `g70:eq`, `g70:lin`
  (constant 70% gross, independent of Kelly), `vk:lin` (linear weights scaled to Kelly's ex-ante
  portfolio volatility).

All policies see the same market path, eligibility rule (mu > 0), information cutoff (close of
t), rebalance dates (every 5 sessions after a 252-session warmup) and execution model (next
open, one-way cost as stated per cell), by common random numbers.

## 3. Hypotheses and expected directions

| id | comparison (a − b) | question | exploratory base, 5 bp (200 paths) |
|---|---|---|---|
| C1 | kelly_raw_0.5 − gk:eq | Does Kelly's relative allocation beat equal weight on the same eligible names at Kelly's own gross? | +2.44 pp (SE 0.20) |
| C2 | kelly_raw_0.5 − gk:lin | Does Kelly beat linear signal weighting at the same gross? | +0.35 pp (SE 0.09) |
| C3 | gk:ck − gk:dk | Does covariance-aware Kelly beat diagonal Kelly at the same gross? | +0.41 pp |
| C4 | kelly_raw_0.5 − gk:kshp | Do Kelly's weights help because they sit on the right assets, beyond their concentration? | about +2.5 to +3.3 pp |
| C5 | kelly_raw_0.5 − gk:krp | Is Kelly practically equivalent to its own weight profile assigned by signal rank? | −0.02 pp (SE 0.04) |

Expected outcomes: C1, C3, C4 better by at least the margin; C2 close to the margin, which is why
it needs confirmation; C5 practically equivalent.

## 4. Cells, seeds and path counts

| cell | role | market | one-way cost | paths |
|---|---|---|---|---|
| base_5bp | primary | BASE_MK (10 assets, 1008 days) | 5 bp | 0 to 5999 |
| base_20bp | secondary | BASE_MK | 20 bp | 0 to 1999 |
| het_vol_5bp | secondary | idiosyncratic vol 0.10 + 0.04 i | 5 bp | 0 to 1999 |

Seed 20261231 for market paths and policy streams; seed 20261232 for the bootstrap
(2,000 resamples of paths) used for the expected-shortfall standard error.

Path counts come from the exploratory per-path standard deviations: with Bonferroni 95%
simultaneous intervals over five comparisons (z = 2.58) and 80% power, a 0.25 pp growth margin
needs about 3,300 paths for the noisiest comparison (C4, sd 4.1 pp), a 2 pp drawdown-event margin
about 5,600 paths (sd 44 pp), and a 1 pp expected-shortfall margin about 2,100 paths. The primary
cell therefore uses 6,000 paths. The secondary cells use 2,000 paths and are powered for growth
on C1, C2, C3 and C5 but not for drawdown events; they are read as robustness checks.

## 5. Metrics and decision rules

Primary metric: mean annualized log growth across paths, as paired differences a − b in
percentage points. Secondary: the difference in the share of paths with maximum drawdown at
least 20% (percentage points, lower is better) and the difference in the 10% expected shortfall
of annualized log growth across paths (percentage points). P(drawdown ≥ 40%), median growth,
gross, turnover, cost drag, effective positions and volatility are reported without a decision.

Minimum economically meaningful differences: 0.25 pp of growth, 2 pp of drawdown-event
probability, 1 pp of expected shortfall.

For each metric a two-sided simultaneous interval [lo, hi] at family level 95% (Bonferroni over
the five comparisons within a cell) is classified mechanically:

* lo > margin: **better by at least the margin**
* hi < −margin: **worse by at least the margin**
* −margin < lo and hi < margin: **practically equivalent** (or better / worse but below the
  margin when the interval excludes zero)
* lo > 0 otherwise: **better, size uncertain**; hi < 0 otherwise: **worse, size uncertain**
* anything else: **inconclusive**

Holm-adjusted p-values for a zero difference and TOST p-values at the growth margin are
reported alongside. A result that is not "better by at least the margin" is not evidence of
equivalence unless it is classified practically equivalent.

Interpretation fixed in advance:

* C1 better by the margin: Kelly's relative weights, not only its lower exposure, carry value.
* C2 better by the margin: Kelly's formula adds value over linear signal weighting; practically
  equivalent or below the margin: linear weighting recovers Kelly's value under these
  assumptions, and the simpler rule is preferred.
* C3 better by the margin: covariance information adds value over diagonal risk adjustment;
  otherwise it does not justify its estimation burden here.
* C4 better by the margin: the value comes from putting larger weights on better-forecast
  names, not from concentration alone.
* C5 practically equivalent: Kelly's value is reproduced by its weight profile assigned by
  simple signal rank, so covariance-aware ranking is not the source.

The primary cell decides. A secondary cell whose classification contradicts the primary cell is
reported as a limitation of scope, not used to overturn it.

## 6. What this protocol does not test

Real markets; other forecast models; leverage or shorting; the full stage-2 environment sweep
(zero edge, decay, duplicates and others stay exploratory); implementable exposure schedules
that do not depend on Kelly (`g70:*` is reported descriptively only).
