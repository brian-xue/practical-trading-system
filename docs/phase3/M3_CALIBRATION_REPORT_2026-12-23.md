# M3.0 calibration, validation and scaling report

Date: 2026-12-23. Harness `m3.0/2026-12-23`. Synthetic data only; nothing here is a
historical result or evidence of profitability. Environment: Linux container, 4 CPUs,
Python 3.13.18, numpy 2.5.5, pandas 3.1.2 (from `uv.lock`). Single process, no
parallelism.

Labels: **[V]** measured here; **[D]** derived; **[A]** assumption.

## 1. Generated data against the configuration [V]

`run_calibration(n_paths=200, seed)` runs 32 checks: per-asset drift and variance, factor
correlation, Student-t tail share, jump frequency and size, predictive IC before and after a
change of loading, forecast-error correlation, regime means and variances, event frequency,
true and stated event probabilities, the stress volume drop and price gap, duplicate
identity, and zero alpha attribution with a positive premium. Each check compares the
observed value with the configured value using a standard error estimated across paths
(or a binomial standard error) and passes at |z| ≤ 4.

| Seed | Passed | Max abs z | Mean z² (30 z-checks) |
|---|---|---|---|
| 20261223 | 32 / 32 | 2.36 | 1.14 |
| 20270101 | 32 / 32 | 2.41 | 1.15 |
| 7 | 32 / 32 | 2.24 | 1.17 |

**Why |z| ≤ 4 [D].** Under a correct generator each check fails with probability about
6 × 10⁻⁵, so a 32-check run fails by chance about 0.2% of the time. A tolerance of 2 would
fail 1 run in 4 for no reason. With 30 independent z-scores the expected maximum is about
2.4, which matches all three seeds. Mean z² slightly above 1 (expected 1.0 ± 0.15 for 90
values) suggests the per-path standard errors may be a few percent too small; not large
enough to change any pass, recorded as **[O]**.

Selected checks (seed 20261223):

| Check | Configured | Observed | z |
|---|---|---|---|
| IC with loading 1 | 0.1638 | 0.1640 | +0.14 |
| IC after loading turns −0.5 | −0.0836 | −0.0801 | +2.36 |
| Forecast-error correlation | 0.500 | 0.500 | +0.10 |
| Student-t(4) share beyond 3 sd | 1.32% | 1.29% | −1.03 (normal: 0.27%) |
| Overnight jump frequency | 1.00% | 0.999% | −0.05 |
| Event frequency per session | 4.76% | 4.74% | −0.89 |
| Event up share (true p ~ U[0.4, 0.8]) | 0.600 | 0.595 | −1.65 |
| Log volume drop in stress | −1.386 | −1.387 | −0.29 |
| EW excess return, zero alpha | 2.38 bp/day | 2.15 bp/day | −0.67 |

## 2. Behavioural validation [V]

From `tests/test_m3_harness.py` (36 tests) and the smoke runs:

| Property | Evidence |
|---|---|
| Paths depend only on (spec, seed, path) | identical arrays across policy lists, orders and counts |
| Ordinary policies never see truth or later rows | perturbing every observable after the decision close leaves decisions unchanged, for every ordinary policy incl. top-k |
| Oracle access levels separate | observable policies get `None`; parameter oracle gets `true_mu` only |
| Fast book = engine | equal to rounding error without costs; within the cost term with costs |
| Attribution adds up | parts sum to the arithmetic return on every path |
| Zero alpha shows no alpha | `attr_alpha = attr_predictive = 0` exactly; premium part = weight × premium within 5% |
| Duplicate assets | inverse vol vs EW −0.02% ± 0.02%/yr (e09) |
| Increasing noise lowers precision | 0.85 → 0.75 → 0.65 → 0.58 at noise ratio 0.5 → 4 (selection grid) |
| Rank rule shows multiple comparisons | top-1 winner's curse 47 → 72 → 87 bp/day at N = 5, 20, 50 (noise ratio 4) |
| Liquidity shock | engine records shortfalls; cash beats EW by 7.5% ± 1.3% in e14 because of the gap |
| Regime change | e07: threshold rule vs EW −1.17% ± 0.36% once the signal reverses |
| Event timing | regression test checks the event rule targets the first gap its position carries |

Two bugs were found by these runs and fixed (design amendment §5.1): the event rule's
target session, and a cadence mismatch for event environments.

## 3. Monte Carlo precision [V]

At 500 paths (e02, positive premium, zero alpha):

| Quantity | Value | SE |
|---|---|---|
| EW annual log growth | 5.45% | 0.61% |
| Threshold − EW (paired) | −2.20% | 0.38% |
| Inverse vol − EW (paired) | −0.02% | 0.02% |
| EW 5% ES of annual log growth (25 tail paths) | −21.6% | 1.1% |
| EW 1% ES (5 tail paths) | −27.6% | 1.6% (not reliable with 5 points) |
| P(max drawdown > 20%) | 0.55 | 0.022 |

Pairing (common random numbers) cuts the standard error of a difference by 2.5 times
(threshold vs EW) to about 30 times (inverse vol vs EW). Path counts for confirmation are
in the design amendment §3.2.

## 4. Runtime and memory [V]

`scripts/m3_smoke.py scale`: 5 assets, 504 sessions, 7 policies (cash, EW, buy and hold,
inverse vol, threshold, parameter oracle, perfect foresight), 5-session rebalance.
Timing runs without memory tracing (tracing slows Python about 4 times; an earlier traced
run showed 27–39 ms and is not used).

| Mode | Paths | Seconds | ms per path-policy |
|---|---|---|---|
| fast | 50 | 2.3 | 6.6 |
| fast | 100 | 4.8 | 6.9 |
| fast | 200 | 12.1 | 8.7 |
| fast | 400 | 23.7 | 8.5 |
| engine | 20 | 20.6 | 147 |
| engine | 40 | 39.1 | 140 |

Scaling with size (fast, 40 paths): 20 assets 11.4 ms, 50 assets 16.8 ms, 2,520 sessions
(10 years) 34.6 ms per path-policy. Cost grows a little less than linearly in sessions and
slowly in assets.

Memory: traced peak 2–3 MB for 100 fast paths or 20 engine paths; whole process maximum
resident set 184 MB (mostly the Python and library footprint). Results are per-path rows
(about 40 numbers per policy), so 10,000 paths × 8 policies is about 25 MB.

Where the time goes (e02, 500 paths × 7 policies, 26.1 s): policy decisions 17.9 s,
execution 4.5 s, generation 2.1 s, evaluation 1.6 s. Event environments with daily
decisions spend 92% of their time in the event rule's decisions (201 of 218 s), because it
filters the event table on every session; a lookup by session would remove most of it.
Not done: it is not a bottleneck at exploration size.

## 5. Feasibility on a personal computer [D from §4]

| Run | Estimate (one core) |
|---|---|
| One environment, 10,000 paths × 8 policies, fast | about 11 minutes |
| Same, 10 years per path | about 45 minutes |
| One environment, 5,000 paths × 4 policies, engine | about 47 minutes |
| One environment, 10,000 paths × 4 policies, engine | about 1.6 hours |
| A 14-environment confirmation grid, fast, 10,000 paths | about 2.5 hours (40 minutes on 4 cores with a process pool, not built) |

**[A]** A recent laptop core is similar to or faster than one core here. The fast mode is
enough for every experiment that does not need participation limits or whole shares; engine
mode is needed for E7 and for checks of the fast mode. No confirmation grid was launched in
this round, as instructed.
