# Does Kelly sizing add value once exposure is controlled? (M3.2 decomposition)

Version 1.0, 2026-12-24 (exploratory sections written before the confirmation run finished; sections 1, 8 and 9 after). Synthetic experiments only; no real-market data, no trading.
Branch `feat/phase3-portfolio-core`.

Generated tables: `kelly_decomp_tables.md` (from `scripts/m32_kelly_tables.py`). Raw outputs:
`kelly_decomp_repro.json`, `kelly_decomp_stage1.json`, `kelly_decomp_stage2.json`,
`kelly_audit*.json`, `kelly_confirmation_results.json`. Frozen protocol:
`KELLY_CONFIRMATION_PROTOCOL.md`.

Throughout, "growth" is the mean across paths of annualized log growth, differences are paired
across policies on common random numbers, and "pp" means percentage points of annualized log
growth. Exploratory cells use 200 paths; the confirmation uses 6,000 primary paths on a seed no
exploratory run used.

## Contents

1. Summary
2. The independent matched-exposure experiment, reproduced
3. Decomposition framework: w = g q
4. Mathematical audit
5. Exploratory stage 1: the base environment at 0, 5 and 20 bp
6. Exploratory stage 2: environments
7. Fair-risk comparisons
8. Confirmation results
9. Answers to the ten research questions
10. Limitations

## 1. Summary

Confirmation results are from the frozen protocol (`KELLY_CONFIRMATION_PROTOCOL.md`, sha256
053f7fa3..., committed in e9bf0b9 before any confirmation path was simulated): seed 20261231,
6,000 paths in the primary cell (base market, 5 bp), 2,000 in each of two secondary cells.
Everything else is exploratory at 200 paths. All of it is synthetic.

* **Exposure explains Kelly's lower drawdown frequency; it does not explain its growth.** At
  the same eligible names and the same gross exposure at every rebalance, capped raw half Kelly
  beat equal weight by 2.07 pp a year (simultaneous 95% CI 1.98 to 2.16) with the same share of
  paths drawing down 20% or more (35.8% both). The independent reviewer's 200-path result
  (+1.99 pp) is reproduced exactly and confirmed on fresh paths.
* **The gain comes from putting more weight on the higher forecasts, not from concentration.**
  Kelly's own weight profile, assigned to names in a random order that keeps exposure, number
  of names, Herfindahl index and effective N, lost 2.35 pp to Kelly and drew down 20% on 8.4 pp
  more paths. The same profile assigned in order of the forecast reproduced Kelly (difference
  −0.004 pp, practically equivalent on all three metrics).
* **Linear signal weighting recovers most of it.** Weights proportional to the positive
  forecast, at the same exposure, were 0.33 pp behind Kelly at 5 bp (CI 0.29 to 0.38, just above
  the 0.25 pp margin, so the frozen rule credits Kelly) with 2.6 pp fewer drawdown events, and
  practically equivalent at 20 bp. Linear captures 84% of Kelly's advantage over equal weight
  at 5 bp and all of it at 20 bp.
* **Covariance helps through the shape of the profile, not through which names are held.**
  Covariance Kelly beat diagonal Kelly by 0.41 pp at 5 bp (better by the margin) and was
  equivalent at 20 bp. In the one-factor base market, covariance Kelly is linear weighting on
  forecasts shifted down by a common amount (section 4.1), which makes the profile more
  top-heavy. Under heterogeneous volatility it also raised the drawdown-event probability by
  7.2 pp (worse by the margin).
* **The M3.2 KellySizer is mostly its 25% cap.** 70% of held names sit exactly at the cap and
  its gross is, at the median, 0.25 times the number of names it holds. That is why full and
  half Kelly behaved alike earlier. Removing the cap raised exploratory growth from 10.2% to
  15.4% and the 20% drawdown frequency from 33% to 69%.
* **Without forecast information the ranking disappears and reverses** (exploratory): with zero
  edge Kelly lost 0.40 pp to equal weight and 0.20 pp to linear at the same exposure; after the
  edge dies, Kelly and linear become identical.

Simplest rule that captures most of the benefit under these assumptions: **linear signal
weighting on the eligible names, capped at 25% per name.** It needs the forecast and nothing
else. What it does not settle is the exposure rule, which moved results more than any choice of
weights (eligible EW at full exposure: 9.68% growth, 69.8% drawdown frequency; at Kelly's 0.71
exposure: 7.41%, 35.8%). Kelly's exposure is a by-product of how many names survive its active
set under the cap, and no Kelly-independent exposure rule was confirmed here.

## 2. The independent matched-exposure experiment, reproduced

The independent reviewer built `matched_ew_i(t) = ew_elig_i(t) * sum_j kelly_j(t)` on the
existing M3.2 base market and execution settings (seed 8741, paths 0-199). The repository
reproduction (`scripts/m32_kelly_decomp.py repro`) matches every reported figure:

| policy | mean growth % | median % | gross | eff. N | P(DD ≥ 20%) % |
|---|---|---|---|---|---|
| eligible EW | 9.05 | 10.07 | 1.00 | 5.0 | 65.5 |
| matched eligible EW | 7.09 | 7.38 | 0.71 | 5.0 | 35.0 |
| raw half Kelly | 9.08 | 9.31 | 0.71 | 3.1 | 36.5 |

Kelly − matched EW: +1.992 pp, SE 0.193 (reviewer: +1.99, 0.19). The match is exact because the
reproduction uses the same seed, paths, policies and execution model; it does not by itself
show that the result generalizes, which is what sections 5 to 8 test.

The reproduction also corrects one reading of the earlier sizing report. Kelly's lower
drawdown frequency against eligible EW (36.5% vs 65.5%) is an exposure effect: equal weight at
Kelly's exposure has the same drawdown frequency (35.0%). Kelly's growth advantage over equal
weight at that exposure (+2.0 pp) is not an exposure effect. The v1.0 phrasing, which
credited Kelly's results mainly to caps and lower exposure, fits the drawdown result and misses
the growth result (SIZING_REPORT v1.1 had already withdrawn it as unsupported).

## 3. Decomposition framework: w = g q

Every portfolio is written w_i(t) = g(t) q_i(t), where g is the target gross exposure (share of
equity invested before execution) and q is a nonnegative relative allocation summing to one
over held names (`src/pts/portfolio/harness/gq.py`). A policy is a pair (q rule, g rule) plus a
per-name cap (25%, as in M3.2), applied by deterministic water-filling: names above the cap
are fixed at the cap and the remainder is spread over the others in proportion to q. When
g exceeds 25% times the number of names q holds, the request is infeasible and the shortfall is
held in cash and recorded.

q rules (all see only the estimate at the decision close):

| code | rule | uses |
|---|---|---|
| eq | equal on eligible names | eligibility only |
| rank | proportional to rank of mu among eligible | ordering of mu |
| lin | proportional to mu | mu |
| conf | proportional to a precision weight b²/(b² + se²) from a rolling 252-session regression of realized returns on past forecasts | forecast reliability |
| iv | proportional to 1 / sigma | variances |
| sv | proportional to mu / sigma | mu, variances |
| dk | proportional to mu / sigma² (diagonal Kelly) | mu, variances |
| ck | covariance Kelly: active-set S⁻¹mu on eligible names, normalized | mu, covariance |
| kref | the M3.2 KellySizer's own weights, normalized | as KellySizer |
| kexq | exact solution of the box-constrained Kelly problem (section 4.3), normalized | mu, covariance |
| ksup | equal on KellySizer's held names | Kelly's support |
| krp | KellySizer's nonzero weight values assigned to eligible names in order of mu | Kelly's weight profile, mu ranking |
| kshp / kshf / kshs | the same weight values assigned in a random priority order: once per path / fresh at each rebalance / slowly drifting AR(1) priorities (rho 0.95) | Kelly's weight profile, no estimate |

g rules: gk (KellySizer's own pre-execution gross at that rebalance; a diagnostic control that
depends on Kelly and is not implementable on its own), g70 (constant 70%), gbr (breadth:
number eligible / number of assets, a simple Kelly-independent schedule), g100 (100%). Risk
matching: vk scales q so that its ex-ante portfolio volatility (decision-time covariance)
equals KellySizer's capped portfolio's ex-ante volatility; dk_drv matches the largest
economic-driver exposure instead.

Target versus realized exposure. The tables report the target gross before execution, the
gross after capping (`mean_g_set`), the share of decisions where the cap made the target
infeasible, and realized overnight and intraday gross after next-open execution, costs and
price moves. In the base environment realized gross is within 0.002 of target for every gk
policy; the cap shortfall is zero for every gk rule except conf (23.8% of decisions,
mean shortfall 0.06), so gk comparisons are at equal realized exposure. The constant-70% and
100% schedules are often infeasible for concentrated q (g70:ck 23% of decisions, g100:ck 58%),
so those rows are not exposure-matched and are read descriptively.

## 4. Mathematical audit

### 4.1 Equivalences (tests in `tests/test_portfolio_gq.py`)

| claim | condition | result |
|---|---|---|
| linear = diagonal Kelly | equal variances | exact (test) |
| linear = covariance Kelly | diagonal covariance with equal variances, no name dropped | exact (test) |
| inverse vol = equal risk contribution | equal pairwise correlations | exact; fails for unequal correlations (test) |
| half Kelly = 0.5 × full Kelly, same q | no cap and no gross limit binding | exact (test); differs once the cap binds (test) |
| rank and linear q unchanged by shrinkage | uniform multiplicative shrinkage of mu | exact (test) |
| covariance Kelly = linear in (mu − c) | one common factor with equal betas | exact, Sherman–Morrison (test) |

The last identity explains most of what follows. With Sigma = d I + s² b² 1 1ᵀ, the active-set
solution on its support A is (mu_i − c) / d with c = s² b² Σ_A mu / (d + |A| s² b²). Covariance
Kelly is linear weighting on forecasts shifted down by a common amount: names whose forecast
is below c are dropped, the rest are weighted by their excess over c. In a one-factor market
the covariance term therefore acts as a forecast-dependent threshold that concentrates on the
best forecasts, not as a correlation hedge. The M3.2 base market is close to this case
(common factor, betas near one, correlations shrunk 50% toward zero).

### 4.2 The active-set procedure

`active_set_kelly` solves S x = mu on the eligible set, drops every name with x ≤ 0 and
re-solves. Its stated goal is the nonnegative least-squares problem max mu'x − ½ x'S x, x ≥ 0.
That procedure is not exact in general: the test suite records a 3-asset counterexample
(mu = [0.564, 0.134, 1.171]) where it returns [0, 0, 1.504] and the exact nonnegative
solution is [0.282, 0, 1.511]. On the harness inputs it is exact in practice: across 3,018
decisions (20 paths) its support differs from an exact NNQP reference (NNLS on the Cholesky
factor) in 0% of decisions in the base market, 0.17% with heterogeneous volatility and 0% with
near-duplicates, and the objective gap is at machine precision. No change is needed.

Conditioning: the 63-session covariance with 50% correlation shrinkage has condition number
p95 4.1 (base), 6.5 (duplicates), 11.9 (heterogeneous vol); minimum eigenvalue about 8.5e-4
(5-day units). Positive definiteness is never at risk in these environments.

### 4.3 What KellySizer actually solves

KellySizer computes x = S⁻¹mu by active set, multiplies by the fraction (0.5), clips each name
at 25% without redistributing, and scales down if the sum exceeds 1. This is a heuristic, not
the solution of the constrained problem max mu'w − (1/(2·0.5)) w'S w subject to 0 ≤ w ≤ 0.25,
Σw ≤ 1. An exact reference (`exact_box_kelly`, SLSQP) shows:

* the cap binds in 99.3% of decisions and the gross limit after clipping in 12%;
* relative objective shortfall of the heuristic: mean 4.1%, p95 11.9%; L1 weight difference
  mean 0.17; mean gross 0.72 (heuristic) versus 0.85 (exact);
* the ex-ante expected log-growth gain of the exact solution is about 1.3e-4 per 5-day interval.

Because unclipped half-Kelly weights are several times the cap (5-day mu of about 0.4% over a
variance of about 0.08% gives raw weights of order 2), the cap decides most of the output:
70% of held names sit exactly at 25%, in 74% of decisions every held name but at most one is at
the cap, and the median gross equals min(1, 0.25 × names held) exactly. In this harness the
M3.2 "raw half Kelly" is, to a first approximation, "hold the active-set names at the cap".
Its exposure is a by-product of how many names survive the active set, and the Kelly fraction
matters only where the cap does not bind. This is why full and half Kelly gave similar results
in the earlier sizing study.

The quadratic objective is an accurate stand-in for exact Gaussian expected log growth
(relative error p95 0.19%, 40-node Gauss–Hermite). The distinction between approximate Kelly
(quadratic), constrained Kelly (box QP) and exact expected-log-growth optimization is therefore
immaterial at the approximation step and material at the constraint step.

The audit does not justify a more elaborate optimizer. Section 5 shows that the exact
constrained solution performs worse than the heuristic at equal exposure.

## 5. Exploratory stage 1: the base environment at 0, 5 and 20 bp

Seed 20261225, 200 paths per cell, 53 policies. Full table: `kelly_decomp_tables.md`.

Kelly (`kelly_raw_0.5`) minus each policy at Kelly's own exposure (gk), pp (SE):

| b | 0 bp | 5 bp | 20 bp |
|---|---|---|---|
| eq (matched EW) | +2.84 (0.20) | +2.44 (0.20) | +1.24 (0.20) |
| rank | +1.08 (0.12) | +0.90 (0.12) | +0.33 (0.12) |
| lin | +0.47 (0.09) | +0.35 (0.09) | −0.01 (0.10) |
| dk | +0.49 (0.09) | +0.36 (0.09) | −0.01 (0.10) |
| ck | −0.05 (0.02) | −0.05 (0.02) | −0.04 (0.02) |
| krp (rank-preserving) | −0.03 (0.04) | −0.02 (0.04) | −0.01 (0.04) |
| ksup (equal on Kelly's names) | +0.46 (0.08) | +0.42 (0.08) | +0.30 (0.08) |
| kshp (persistent shuffle) | +3.03 (0.29) | +2.78 (0.29) | +2.01 (0.29) |
| kshf (fresh shuffle) | +3.14 (0.30) | +3.28 (0.30) | +3.69 (0.30) |
| kexq (exact constrained, same gross) | +0.95 (0.11) | +0.89 (0.11) | +0.70 (0.11) |
| conf | +3.61 (0.29) | +3.09 (0.29) | +1.51 (0.29) |

Levels at 5 bp: Kelly 10.17% (median 9.87%, P(DD ≥ 20%) 32.5%); matched EW 7.72%; linear 9.82%;
rank-preserving 10.19%; persistent shuffle 7.39% (P(DD ≥ 20%) 42.5%); eligible EW at full
exposure 9.87% (72.0%); passive EW 3.08%.

Readings:

* **Relative weighting matters at fixed exposure.** Kelly beats equal weight on the same names
  at the same exposure by 1.2 to 2.8 pp, shrinking with costs.
* **Most of it is linear signal weighting.** Linear weighting recovers 2.44 − 0.35 = 2.09 of
  the 2.44 pp at 5 bp (86%) and all of it at 20 bp. Rank weighting recovers less (63%): it
  flattens the profile too much.
* **Concentration alone does not help.** Shuffles keep Kelly's number of names, weight
  distribution, Herfindahl index and effective N, and lose 2.0 to 3.7 pp to Kelly, ending at
  roughly matched-EW growth with more drawdowns (41–47% vs 31–33%). The three extra seeds for
  each shuffle mode agree within about 0.3 pp.
* **The weight profile assigned by simple rank reproduces Kelly.** krp, which takes Kelly's
  sorted weights and assigns them in order of mu, is indistinguishable from Kelly (−0.03 to
  −0.01 pp). With the one-factor identity this means the source of Kelly's advantage over
  linear weighting here is its top-heavy profile on the highest forecasts, not covariance
  information about which names to hold.
* **Turnover from shuffling.** Fresh shuffles trade more (48 vs 45.5 times equity per year at
  5 bp), so their loss grows with cost; persistent shuffles trade less than Kelly (40) and their
  loss shrinks with cost. At zero cost both lose about 3 pp, so the shuffle result is not a
  turnover artifact.
* **The exact constrained optimizer is worse at equal exposure** (−0.9 pp), because it holds a
  flatter profile (eff. N 3.6 vs 3.1). Its higher own exposure (0.85) gives higher growth
  (11.05%) with much higher drawdown frequency (50.5%).
* **Caps.** Removing the 25% cap (half Kelly, gross ≤ 1) raises growth to 15.4% at 5 bp (gross
  0.98, eff. N 2.4) with P(DD ≥ 20%) 69% and P(DD ≥ 40%) 9.5%; equal weight at that exposure earns
  9.8%. Under the base environment's correctly specified forecasts the cap costs about 5 pp of
  growth and halves the drawdown frequency. This was not part of the frozen confirmation and
  was not stress-tested here against overconfident or decaying forecasts; the earlier sizing
  study found uncapped Kelly fragile under miscalibration.
* **Confidence weighting fails here**: the precision estimate has no relation to true forecast
  quality (ex post weight-truth rank correlation 0.01), and its concentrated weights cause cap
  shortfall in 24% of decisions.
* **Costs.** At 20 bp eligible EW at full exposure (1.81%) falls below passive EW (2.86%);
  Kelly (3.33%) and linear at Kelly's exposure (3.35%) stay above it.

## 6. Exploratory stage 2: environments

Seed 20261226, 200 paths per cell, 22 policies. Kelly minus b at Kelly's exposure, pp (SE):

| cell | Kelly % | eq | rank | lin | dk | ck | krp | kshp | vk:lin |
|---|---|---|---|---|---|---|---|---|---|
| zero edge | 0.87 | −0.40 (0.19) | −0.28 (0.11) | −0.20 (0.08) | −0.19 (0.08) | −0.01 (0.02) | −0.01 (0.05) | −0.17 (0.26) | −0.14 (0.09) |
| weak edge (half signal) | 5.36 | +1.08 (0.18) | +0.47 (0.11) | +0.23 (0.08) | +0.24 (0.08) | −0.01 (0.01) | +0.00 (0.04) | +1.35 (0.26) | +0.11 (0.08) |
| strong edge (double) | 20.02 | +4.64 (0.20) | +1.56 (0.12) | +0.61 (0.09) | +0.66 (0.09) | −0.23 (0.04) | −0.05 (0.05) | +4.94 (0.28) | +0.48 (0.10) |
| low forecast noise | 16.39 | +3.84 (0.20) | +1.38 (0.13) | +0.63 (0.10) | +0.65 (0.10) | −0.13 (0.03) | −0.00 (0.05) | +4.24 (0.28) | +0.38 (0.09) |
| heterogeneous vol | 9.56 | +1.90 (0.27) | +0.59 (0.17) | +0.11 (0.14) | +0.42 (0.15) | −0.04 (0.03) | −0.34 (0.12) | +2.10 (0.39) | +0.36 (0.14) |
| near-duplicates | 9.79 | +1.78 (0.20) | +0.57 (0.12) | +0.13 (0.09) | +0.11 (0.09) | −0.21 (0.04) | +0.01 (0.03) | +1.84 (0.26) | +0.05 (0.09) |
| fat tails, vol clustering, stress correlation | 10.62 | +1.68 (0.18) | +0.21 (0.11) | −0.14 (0.09) | −0.05 (0.09) | −0.29 (0.06) | −0.08 (0.06) | +2.06 (0.23) | +0.15 (0.10) |
| slow signal (half-life 60), 20 bp | 5.99 | +1.88 (0.21) | +0.67 (0.12) | +0.29 (0.09) | +0.28 (0.09) | −0.06 (0.02) | +0.03 (0.05) | +2.31 (0.33) | +0.09 (0.10) |
| persistent forecast errors | 10.56 | +1.97 (0.22) | +0.59 (0.14) | +0.16 (0.11) | +0.17 (0.11) | −0.14 (0.04) | −0.07 (0.05) | +2.25 (0.29) | +0.07 (0.11) |
| edge dies after year 1 | 4.76 | +0.68 (0.19) | +0.16 (0.11) | −0.00 (0.09) | +0.02 (0.08) | −0.03 (0.02) | −0.02 (0.05) | +0.96 (0.26) | −0.01 (0.09) |
| forecasts 2× overconfident | 10.40 | +2.14 (0.19) | +0.65 (0.11) | +0.21 (0.09) | +0.23 (0.09) | −0.13 (0.04) | −0.04 (0.05) | +2.39 (0.26) | +0.17 (0.10) |

Readings:

* **The advantage scales with forecast information** and disappears or reverses without it.
  With zero edge, Kelly loses 0.40 pp to matched EW and 0.20 pp to linear weighting:
  concentrating on noise adds variance drag and nothing else. With strong or precise signals,
  the gap over matched EW grows to 3.8 to 4.6 pp, and the gap over linear to about 0.6 pp.
* **Linear weighting stays within 0.25 pp of Kelly in 8 of 11 cells** (inside two SE in most);
  only strong edge, low noise and, marginally, slow signal at 20 bp exceed 0.25 pp. In fat-tailed
  markets with stress correlation, linear is ahead of Kelly by 0.14 pp.
* **Covariance Kelly at Kelly's exposure (ck) is slightly ahead of KellySizer in every cell**
  (0.01 to 0.29 pp), because it is the same ranking without the clip-then-scale distortion.
* **Heterogeneous volatility is the one cell where rank-preserving beats Kelly** (+0.34 pp):
  dividing by variance underweights high-volatility names whose forecasts are as good, and
  diagonal Kelly is 0.42 pp behind Kelly while linear is 0.11 behind.
* **Near-duplicates do not help covariance Kelly much.** The covariance term should spread
  weight away from duplicated pairs, but at Kelly's exposure the gain over diagonal Kelly is
  small and comparable to other cells.
* **Decay**: once the edge dies, Kelly and linear weighting become identical and the advantage
  over matched EW falls to 0.68 pp. Neither rule detects the deterioration; both keep acting on
  forecasts that no longer carry information, as the earlier sizing study found.
* **Overconfidence** doubles mu. Normalized q rules are unchanged by a uniform scale; the
  only effect is through Kelly's exposure, which rises slightly (0.75 vs 0.71), and the
  ordering of the rules is unchanged.

## 7. Fair-risk comparisons

Matching gross exposure does not equalize risk: at Kelly's exposure Kelly's annualized
volatility is 14.4% against 13.6% for matched EW and 14.0% for linear (base, 5 bp). Matching
ex-ante portfolio volatility at each decision (vk, decision-time covariance only) narrows the
gaps:

| b (vol-matched to Kelly) | 0 bp | 5 bp | 20 bp |
|---|---|---|---|
| vk:eq | +2.06 (0.21) | +1.77 (0.21) | +0.90 (0.21) |
| vk:lin | +0.26 (0.09) | +0.17 (0.09) | −0.11 (0.09) |

About 70% of Kelly's advantage over equal weight survives volatility matching at 5 bp; against
linear weighting the remaining gap (0.17 pp) is below the 0.25 pp margin. Matching the largest
driver exposure instead (dk_drv) gives similar results (dk_drv:lin 9.72% vs Kelly 10.17%).
Concentration matching is the shuffle control itself (section 5). Matched turnover was not
attempted: turnover is largely a consequence of the q rule, and the shuffle variants already
bracket Kelly's turnover from both sides. Matched scenario-loss budgets were not run in this
round and remain open.

## 8. Confirmation results

Protocol sha256 053f7fa38ec05240ca672f77bc9f1fcdacb62db1f1eb66fbe182cee098e601f0, frozen at
e9bf0b9; seed 20261231; no exploratory run used it. Runtime 1,317 s (primary), 399 s and 428 s
(secondary) on 4 CPUs. Full tables with Holm and TOST p-values: `kelly_decomp_tables.md`.
Intervals are simultaneous 95% (Bonferroni over the five comparisons within a cell); "class"
is the mechanical classification of section 5 of the protocol.

### 8.1 Primary cell: base market, 5 bp, 6,000 paths

| id | comparison | growth diff pp [CI] | class | DD ≥ 20% diff pp [CI] | class | ES10 diff pp [CI] | class |
|---|---|---|---|---|---|---|---|
| C1 | Kelly − equal weight | +2.07 [1.98, 2.16] | better by ≥ margin | +0.02 [−1.22, 1.25] | equivalent | +1.16 [0.88, 1.45] | better, size uncertain |
| C2 | Kelly − linear | +0.33 [0.29, 0.38] | better by ≥ margin | +2.55 [1.71, 3.39] | worse, size uncertain | −0.02 [−0.15, 0.12] | equivalent |
| C3 | cov. Kelly − diag. Kelly | +0.41 [0.36, 0.45] | better by ≥ margin | +2.17 [1.33, 3.00] | worse, size uncertain | +0.01 [−0.12, 0.14] | equivalent |
| C4 | Kelly − persistent shuffle | +2.35 [2.22, 2.48] | better by ≥ margin | −8.38 [−9.86, −6.90] | better by ≥ margin | +2.28 [1.91, 2.65] | better by ≥ margin |
| C5 | Kelly − rank-preserving | −0.00 [−0.03, 0.02] | equivalent | +0.00 [−0.55, 0.55] | equivalent | +0.03 [−0.04, 0.09] | equivalent |

For drawdown frequency a positive difference means Kelly drew down 20% on more paths (worse);
for expected shortfall a positive difference means a less negative tail (better).

Levels (mean growth %, P(DD ≥ 20%) %): Kelly 9.48, 35.8; equal weight at Kelly's exposure 7.41,
35.8; linear 9.15, 33.2; diagonal Kelly 9.12, 33.6; covariance Kelly 9.53, 35.8; rank-preserving
9.49, 35.8; persistent shuffle 7.13, 44.2; fresh shuffle 6.76, 45.4; equal on Kelly's names 9.10,
36.2. Descriptive rows: linear vol-matched to Kelly 9.33, 34.6; linear at a constant 70% 8.57,
27.9; eligible EW at full exposure 9.68, 69.8.

Against the interpretations fixed in advance:

* C1 better by the margin: Kelly's relative weights, not only its lower exposure, carry value.
* C2 better by the margin: by the frozen rule Kelly adds value over linear weighting in the
  primary cell. The interval's lower end (0.29) is only 0.04 pp above the margin, the gain
  comes with 2.6 pp more drawdown events, and C5 shows it does not require Kelly's covariance
  ranking.
* C3 better by the margin: covariance information adds value over diagonal adjustment in this
  cell. Read with C5 and section 4.1, the mechanism is the shape of the weight profile (a
  forecast-dependent threshold), not the choice of names.
* C4 better by the margin: the value comes from larger weights on better-forecast names, not
  from concentration. The persistent shuffle trades less than Kelly (40.5 vs 45.6 times equity a
  year), so this is not a turnover effect.
* C5 practically equivalent: covariance-aware ranking is not the source; Kelly's profile placed
  by simple signal rank reproduces it.

### 8.2 Secondary cells (2,000 paths each)

| id | 20 bp: growth [CI], class | 20 bp: DD20 diff | het. vol 5 bp: growth [CI], class | het. vol: DD20 diff, class |
|---|---|---|---|---|
| C1 | +0.81 [0.65, 0.97] better by ≥ margin | +3.20, worse, size uncertain | +1.74 [1.52, 1.97] better by ≥ margin | +1.00, inconclusive |
| C2 | −0.05 [−0.12, 0.03] equivalent | +2.65, worse, size uncertain | +0.26 [0.15, 0.37] better, size uncertain | −1.10, inconclusive |
| C3 | −0.01 [−0.08, 0.06] equivalent | +2.50, worse, size uncertain | +0.37 [0.26, 0.48] better by ≥ margin | +7.20, worse by ≥ margin |
| C4 | +1.53 [1.30, 1.76] better by ≥ margin | −6.00, better by ≥ margin | +2.13 [1.80, 2.45] better by ≥ margin | −11.55, better by ≥ margin |
| C5 | +0.02 [−0.02, 0.06] equivalent | −0.80, equivalent | +0.02 [−0.08, 0.12] equivalent | −3.80, better by ≥ margin |

At 20 bp the advantage over linear weighting and the covariance advantage over diagonal Kelly
both vanish (practically equivalent), and Kelly has more drawdown events than either. Under the
frozen rule the primary cell decides; these are limits of scope: the C2 and C3 gains depend on
low trading costs. Under heterogeneous volatility covariance Kelly's 0.37 pp growth gain over
diagonal Kelly comes with 7.2 pp more drawdown events, and Kelly drew down 20% on 3.8 pp fewer
paths than its rank-preserving counterpart.

One exploratory result did not hold: stage 2 had rank-preserving 0.34 pp ahead of Kelly under
heterogeneous volatility; on 2,000 fresh paths the difference is +0.02 pp (equivalent).

## 9. Answers to the ten research questions

Labels: **[confirmed]** rests on the frozen protocol; **[exploratory]** on 200-path cells;
**[derived]** on section 4. All synthetic.

1. **Does Kelly outperform equal weight after matching gross exposure?** Yes. +2.07 pp a year
   at 5 bp with equal drawdown frequency [confirmed]; +0.81 pp at 20 bp and +1.74 pp under
   heterogeneous volatility [confirmed, secondary].
2. **How much survives equal-risk comparisons?** Equal gross is not equal risk: Kelly's
   annualized volatility is 14.4% against 13.6% for matched equal weight. Matching ex-ante
   volatility at each decision keeps about 70% of the advantage over equal weight (+1.77 of
   +2.44 pp) [exploratory]. The vol-matched linear rule was within 0.15 pp of Kelly in the
   confirmation cell (descriptive row, not a frozen comparison). Scenario-loss matching was not
   run.
3. **Can simple signal weighting recover most of it?** Yes. Linear weighting recovers 84% of
   the advantage over equal weight at 5 bp, with 2.6 pp fewer drawdown events, and all of it at
   20 bp [confirmed]. The remaining 0.33 pp at 5 bp clears the margin by 0.04 pp.
4. **Does covariance estimation add value beyond diagonal risk adjustment?** A little, at low
   cost: +0.41 pp at 5 bp, nothing at 20 bp [confirmed], each time with more drawdown events.
   In this one-factor market it works by making the profile more top-heavy [derived], not by
   hedging correlation, and C5 shows that covariance-aware ranking is not needed to reproduce
   Kelly [confirmed]. With near-duplicate assets the gain was no larger [exploratory].
5. **Does Kelly outperform randomly assigned portfolios with identical concentration?** Yes, by
   2.35 pp with 8.4 pp fewer drawdown events [confirmed]. Concentration without a forecast to
   back it lowers growth to about matched-EW levels and adds drawdowns.
6. **How much of its performance is explained by position caps?** The cap determines most of
   the sizer's output: 70% of held names are at the cap, gross is set by how many names survive
   [derived]. The cap costs growth and buys drawdown control: removing it gave 15.4% growth with
   69% drawdown frequency versus 10.2% and 33% [exploratory, correctly specified forecasts only;
   the earlier sizing study found uncapped Kelly fragile under miscalibration]. The relative
   weighting advantage persists under the cap.
7. **How sensitive are the results to estimation error?** The advantage over equal weight
   scales with forecast information: +1.08 pp with half the signal, +4.64 pp with twice the
   signal, +3.84 pp with low forecast noise [exploratory]. Persistent forecast errors and
   2× overconfidence leave the ordering unchanged, the latter because normalized weights do not
   see a uniform scale and the cap absorbs most of the exposure change [exploratory].
8. **Does Kelly remain useful when the signal deteriorates?** No more than linear weighting.
   With zero edge it loses to both equal weight (−0.40 pp) and linear (−0.20 pp); after the edge
   dies, Kelly and linear are identical and neither detects the change [exploratory].
9. **When should the simpler method be preferred?** When costs are high (20 bp: linear equals
   Kelly with fewer drawdowns), when forecast information is weak or uncertain, when
   volatilities differ (diagonal Kelly fell 0.31 pp behind linear there [exploratory]; 0.07 pp
   on the 2,000 confirmation paths, descriptive), when
   drawdown frequency matters more than 0.3 pp of growth, and generally when the cap would bind
   anyway. Under these assumptions that is most of the time.
10. **Is there sufficient evidence to discontinue further sizing research?** For the relative
   weighting formula in this harness, yes: the remaining differences between linear, diagonal,
   covariance and exact Kelly are at or below 0.4 pp, depend on low costs, and trade growth for
   drawdowns. The open question is exposure: how much to invest, which moved growth and
   drawdown frequency more than any weighting choice and which no confirmed Kelly-independent
   rule yet sets. That question needs a real forecast with measured reliability, not more
   synthetic weighting rules.

## 10. Limitations

* Everything here is synthetic. The forecast model is the M3.0 linear predictive signal with a
  known structure; real forecasts are not this well specified, and nothing here shows that any
  rule earns money in markets.
* The base market is close to one common factor with similar betas; covariance information
  has little to offer there by construction (section 4.1). Markets with several sectors and
  dissimilar betas could give covariance Kelly more room.
* Kelly-matched exposure (gk) is a diagnostic. An investor who uses linear weights still needs
  an exposure rule; the Kelly-independent schedules tested (constant 70%, breadth) are reported
  descriptively and were often infeasible under the 25% cap.
* 10 assets and a 25% cap leave few distinct portfolios when 2 to 5 names are eligible; results
  may change with larger universes.
* The uncapped-Kelly observation (section 5) was not confirmed or stress-tested.
* Ex-post diagnostics (true edge per dollar, weight–truth rank correlation) use the hidden truth
  and are not available to any policy.

## Dated note (2026-12-24, Phase 3 closeout)

The statement that the gain comes from "putting more weight on the higher forecasts" holds, but a
later split of the same confirmation outputs shows that most of that weight shift is a change in
*which names are held*: equal weight on Kelly's held names at Kelly's exposure already earns 82% of
the 2.07 pp lead (66% at 20 bp, 69% with unequal volatilities; ordered, descriptive split). See
`SELECTION_VS_SIZING.md`. No number in this document changes.
