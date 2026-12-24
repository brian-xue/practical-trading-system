# Information Fusion under Uncertainty: reproduction and robustness (Track B, B1 and B3)

Version 1.1, 2026-12-24 (version 1 of the same day, corrected in the editorial round; see section 8). All results are synthetic simulation evidence. Code:
`src/pts/fusion/sim.py`, `scripts/fusion_study.py`; results `fusion_results.json` (same folder); tests
`tests/test_fusion.py`. Reproduce with `uv run python scripts/fusion_study.py` (about 4 minutes on four
cores).

## 0. Summary

1. **The independent review's counterexample reproduces exactly** (seed 99991231, 20,000 paths): the
   correct Gaussian posterior earns 9.961 per round at error correlation 0.9 against 9.734 for the screen
   alone and 9.739 for naive pooling, with coefficients (-0.503, 1.384). Our earlier conclusion, "the value
   of confirmation becomes negligible when the two research stages' errors are highly correlated", was
   wrong as a general statement. It holds for naive (independence-assuming) pooling and for equal error
   sizes, not for the correct posterior with unequal error sizes.
2. **The audit found no hidden advantage from selection or the prior.** Selection on X1 is ignorable for
   E[theta | X1, X2], and a rule that learns everything from resolved outcomes gets within 0.003 of the
   oracle once it has about 1,000 noise-free-enough observations. The advantage comes from knowing the
   error covariance.
3. **The negative weight is worth little and is fragile.** The part of the gain that needs a negative
   weight (unrestricted regression minus the best non-negative combination) is +0.04 per round at best,
   about 0.4% of round value. In this simulation, fitted covariance-based rules first beat the
   confirmation source alone by a clear margin somewhere between 20 and 50 resolved shortlisted forecasts
   when outcome noise equals the spread of true edges, and between 100 and 500 (200 for the
   estimated-covariance rule, 500 for unrestricted regression) when outcome noise is three times that
   spread. These are readings of one simulated world, not general requirements (section 3). A drift
   of the error correlation from 0.9 to 0.6 between calibration and use turns the estimated
   negative-weight rules into losers (-0.28 to -0.47 per round, depending on the rule and n), and a drift to 0.3 costs about a full unit.
4. **What matters more is the precision of the second source and knowing which candidates the screen is
   unreliable for.** With heterogeneous screen precision, confirmation is worth +0.85 to +0.89 per round,
   four times the whole cancellation effect.
5. **Practical verdict.** For our research process, use non-negative combinations (in practice: let the
   better-measured source dominate) and spend effort on making the second look precise and differently
   informed. Do not try to estimate negative fusion weights from our own track record.

## 1. Setup (S6)

100 candidates per round, true edge theta ~ N(0, 1). The screen reports X1 = theta + e1 (SD 1) for every
candidate; the top 10 by X1 are shortlisted; deeper research reports X2 = theta + e2 (SD 0.5) for the
shortlist only; error correlation r. A shortlisted candidate is accepted when its score beats the trade
cost 0.25. The value of a round is the sum of (theta - 0.25) over accepted candidates, one unit of capital
each (the convention of the selection study, so the numbers are comparable with S6; see section 6 for
what this convention hides).

## 2. B1: reproduction and audit

Seed 99991231, 20,000 paths (Monte Carlo SE of the paired difference posterior minus screen: 0.003).

| r | screen only | stage 2 raw (X2 > cost) | stage 2 shrunk, X1 ignored | naive pooling | correct posterior | perfect foresight in shortlist |
|---|---|---|---|---|---|---|
| 0.0 | 9.734 | 9.778 | 9.727 | 9.908 | 9.911 | 10.095 |
| 0.3 | 9.734 | 9.868 | 9.853 | 9.854 | 9.884 | 10.095 |
| 0.6 | 9.734 | 9.864 | 9.872 | 9.787 | 9.881 | 10.095 |
| 0.9 | 9.734 | 9.769 | 9.780 | 9.739 | 9.961 | 10.095 |

The first, second, fourth and fifth columns match the independent review within 0.001 (naive pooling at r = 0 and 0.3 is 0.001 lower; every other value is identical). Posterior
coefficients: (0.167, 0.667), (0.085, 0.722), (-0.062, 0.864), (-0.503, 1.384).

### Audit questions

**Does selection conditioning give the posterior an unfair advantage?** No. The posterior conditions on X1,
the variable used for selection, so the shortlisting event adds no information (FUSION_THEORY section 8).
Check: an OLS regression of theta on (X1, X2) using only shortlisted candidates gives (0.003, -0.504,
1.383) at r = 0.9, the unconditional coefficients. The same check passes at every r.

The reverse is the subtle part. **Rules that drop X1 are hurt by selection.** The column "stage 2 shrunk,
X1 ignored" applies E[theta | X2] = 0.8 X2, which is correct for a random candidate but not for a
shortlisted one: shortlisting on X1 has already raised the prior mean, so shrinking toward 0 is too
harsh (9.727 at r = 0, below the raw rule's 9.778). With r > 0 the opposite happens to the raw rule:
shortlisted candidates were selected partly for large e1, which brings large e2 with it, so X2 on the
shortlist is optimistically biased (raw 9.769 at r = 0.9). **Confirming with evidence whose errors are
correlated with the screen is biased in exactly the direction of the screen's own error**, unless the
screen value is part of the model.

**Does knowledge of the prior matter?** Only through the overall shrinkage B (FUSION_THEORY section 2).
A rule that knows nothing about the prior and fits intercept and slopes on resolved outcomes (`ols`,
outcome noise SD 0, 1,000 calibration observations) earns 0.223 over accepting everything, the same as the
oracle (0.223). The prior is not where the advantage comes from.

**Does Gaussianity matter?** Under Student-t errors (3 degrees of freedom) the known-moment linear rule
is no longer optimal and a fitted linear rule beats it (0.496 vs 0.454 over accepting everything at
n = 1,000; section 4). The direction survives; the "known covariance" rule is not a ceiling outside the
Gaussian model.

**Same shortlists for every rule?** Yes: every rule sees the same draws (common random numbers by fixed
stream layout; tested in `test_simulation_layout_and_common_random_numbers`).

**What does the counterexample actually rely on?** Three things, all visible in the closed form: unequal
error SDs (with equal SDs the weights are always equal), a correlation above s2/s1 = 0.5, and exact
knowledge of r. Section 3 measures what happens when r has to be learned.

### Information-theoretic result vs practical feasibility

The theory says a precise, highly correlated pair with different gains can identify theta better than an
independent pair (information 7.37 vs 5.00). That is a statement about the joint distribution. Using it
requires the correlation to within about 0.05 (FUSION_THEORY section 5), a stable relationship between
calibration and use, and enough resolved outcomes to learn it. The next sections test each.

## 3. Learning the weights from resolved outcomes (F2)

Each path has a calibration history of n resolved shortlisted candidates from earlier rounds, with
outcome Y = theta + eta (outcome noise SD sigma_y). Rules fit on that history only (strictly earlier
rounds; no current outcome is used). 2,000 paths, seed 20261224. Entries: value per round over accepting
all 10 shortlisted candidates (paired MC SE about 0.01).

Error correlation 0.9:

| sigma_y | n | source 2 only | average | estimated covariance | OLS (free weights) | non-negative | ridge to average | OLS - 1.645 SE | oracle |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 20 | +0.153 | +0.017 | +0.188 | +0.188 | +0.152 | +0.185 | +0.094 | +0.223 |
| 0 | 100 | +0.174 | +0.029 | +0.213 | +0.217 | +0.174 | +0.217 | +0.199 | +0.223 |
| 1 | 10 | -0.112 | -0.324 | -0.167 | -0.408 | -0.170 | -0.330 | -3.301 | +0.223 |
| 1 | 20 | +0.055 | -0.071 | +0.052 | -0.007 | +0.037 | -0.015 | -1.258 | +0.223 |
| 1 | 50 | +0.124 | +0.008 | +0.152 | +0.141 | +0.122 | +0.133 | -0.192 | +0.223 |
| 1 | 100 | +0.141 | +0.029 | +0.175 | +0.175 | +0.141 | +0.174 | +0.024 | +0.223 |
| 1 | 1000 | +0.178 | +0.031 | +0.217 | +0.220 | +0.178 | +0.220 | +0.202 | +0.223 |
| 3 | 100 | -0.009 | -0.114 | -0.014 | -0.073 | -0.028 | -0.070 | -1.830 | +0.223 |
| 3 | 200 | +0.076 | -0.013 | +0.090 | +0.072 | +0.069 | +0.060 | -0.644 | +0.223 |
| 3 | 500 | +0.125 | +0.023 | +0.158 | +0.156 | +0.124 | +0.147 | -0.073 | +0.223 |
| 3 | 1000 | +0.151 | +0.031 | +0.187 | +0.187 | +0.151 | +0.185 | +0.072 | +0.223 |

Readings:

* **The negative-weight premium** (OLS minus non-negative, which here almost always collapses to source 2
  alone) at sigma_y = 1 is -0.044 at n = 20, +0.019 at 50, +0.034 at 100, +0.042 at 1,000. At sigma_y = 3
  it is +0.003 at 200 and +0.031 at 500. A round is worth about 9.75, so the premium is at most 0.4% of
  value.
* **At n = 10 every fitted rule loses; at n = 20 the picture is mixed.** With outcome noise equal to the
  edge spread (sigma_y = 1), at n = 10 every rule fitted on resolved outcomes is worse than accepting the
  whole shortlist (by 0.11 for source 2 alone to 0.41 for unrestricted regression, each at least five
  paired SEs). At n = 20, source 2 alone (+0.055, SE 0.012), the estimated-covariance rule (+0.052, SE
  0.012), its shrunk version (+0.033, SE 0.012) and the non-negative combination (+0.037, SE 0.013)
  already beat accepting the whole shortlist; unrestricted regression (-0.007, SE 0.015) and ridge toward
  the average (-0.015, SE 0.015) are indistinguishable from it. No fitted rule beats source 2 alone at
  n = 20 (estimated covariance -0.003, SE 0.009; the others are lower by 0.018 to 0.070). The
  "conservative" rule (subtract 1.645 standard errors) is catastrophic at both sizes (-3.30 and -1.26)
  because it rejects almost everything.
* **Outcome noise is the binding constraint.** The calibration sample size needed scales roughly with
  (sigma_y / tau)^2. For single-stock investment outcomes over months, outcome noise is plausibly several
  times the spread of true edges, which [I] would put the useful sample in the hundreds or more by the
  scaling above. Our Forward Research process currently produces tens of resolved forecasts per year at
  most (none so far).
* At r = 0.6 the optimal negative weight is tiny (-0.06): estimated rules approach the oracle (+0.132) and
  source 2 alone gets +0.126 at n = 1,000. At r = 0, all reasonable rules converge on +0.16.

How many observations? Defining "useful" as beating source 2 alone by at least one paired SE (paired
differences against source 2 recomputed from the stored cells, same seed and paths; `fusion_audit_pairs.json`):

| sigma_y / tau | n | estimated covariance vs source 2 | unrestricted regression vs source 2 |
|---|---|---|---|
| 1 | 20 | -0.003 (0.009) | -0.062 (0.012) |
| 1 | 50 | +0.028 (0.006) | +0.017 (0.006) |
| 1 | 100 | +0.034 (0.005) | +0.034 (0.005) |
| 3 | 100 | -0.004 (0.009) | -0.063 (0.012) |
| 3 | 200 | +0.014 (0.007) | -0.004 (0.007) |
| 3 | 500 | +0.033 (0.006) | +0.031 (0.006) |

So, in this simulated world: **between 20 and 50 resolved shortlisted forecasts at sigma_y/tau = 1;
between 100 and 200 for the estimated-covariance rule and between 200 and 500 for unrestricted
regression at sigma_y/tau = 3** (the grid has no points in between), and more if the correlation is not
stable (next section). These thresholds depend on the shortlist size, the cost, the error SDs and the
definition of "useful"; they are not requirements that carry over to other settings. The gains being
detected are small (0.01 to 0.04 per round, about 0.1% to 0.4% of round value).

## 4. Departures from the textbook model (F3)

Ten departures, each switched on alone, at calibration sizes 30, 100 and 1,000 (sigma_y = 1). Value per
round over accepting everything. Selected rows (all rows in the JSON):

| departure | n | source 2 | average | inverse variance (indep.) | est. cov. | OLS | non-neg. | oracle |
|---|---|---|---|---|---|---|---|---|
| none (r = 0.9) | 100 | +0.141 | +0.029 | +0.105 | +0.175 | +0.175 | +0.141 | +0.223 |
| correlation 0.9 in calibration, 0.6 now | 100 | -0.093 | +0.025 | -0.009 | -0.312 | -0.361 | -0.093 | +0.132 |
| same | 1000 | -0.046 | +0.067 | +0.047 | -0.275 | -0.319 | -0.046 | +0.132 |
| correlation 0.9 in calibration, 0.3 now | 1000 | -0.449 | +0.093 | -0.144 | -0.950 | -1.042 | -0.449 | +0.133 |
| correlation 0.3 in calibration, 0.9 now | 1000 | +0.011 | +0.013 | +0.016 | +0.016 | +0.014 | +0.014 | +0.223 |
| shared error, equal loading, SD 1 | 1000 | +0.051 | +0.009 | +0.030 | +0.049 | +0.073 | +0.051 | +0.083 |
| per-round common bias, SD 1 | 100 | -0.099 | -0.069 | -0.091 | -0.093 | -0.003 | -0.099 | -1.135 |
| same | 1000 | -0.003 | +0.000 | -0.001 | +0.001 | +0.063 | -0.003 | -1.135 |
| Student-t errors, 3 d.f. | 1000 | +0.161 | +0.000 | +0.029 | +0.478 | +0.496 | +0.161 | +0.454 |
| source 2 measures a related quantity (SD 0.5) | 1000 | +0.037 | +0.020 | +0.034 | +0.032 | +0.037 | +0.037 | +0.040 |
| heterogeneous screen precision, calibrated on shortlist | 1000 | +0.873 | +0.135 | +0.722 | +0.890 | +0.890 | +0.873 | +0.934 |
| same, calibrated on random candidates | 1000 | +0.650 | +0.015 | +0.285 | +0.862 | +0.863 | +0.650 | +0.934 |
| source-2 reliability regime (half the rounds) | 1000 | -0.056 | -0.006 | -0.046 | -0.011 | -0.034 | -0.034 | +0.114 |

Notes on each departure (the brief's ten):

1. **Unknown error correlation / 4. covariance estimation error**: section 3; estimated rules recover the
   oracle only with large, clean calibration samples.
2. **Incorrect variance estimates** (F4, stated-parameter Bayes): overstating source 2's SD by 25% to 50%
   costs almost nothing (+0.204, +0.218 vs +0.223); understating it by half costs half the gain (+0.116).
   At exactly twice the true SD the stated model sees two equally noisy sources and the gain vanishes
   (+0.000).
3. **Small calibration samples**: section 3.
5. **Time-varying correlation** is the most damaging realistic failure. A rule that learned r = 0.9 and
   meets r = 0.6 loses a third of a unit per round; at r = 0.3 it loses a full unit, ten times the whole
   possible fusion gain. The simple average is the only rule that gains in those rows. When the
   correlation rises instead (0.3 to 0.9), nothing is lost but nothing is gained.
6. **Shared systematic bias with equal loading** cannot be cancelled (theory section 4). Even the oracle
   gain falls from 0.223 to 0.083.
   **Per-round common bias** is worse: it makes selection non-ignorable (theory section 8). The
   known-moment Gaussian posterior loses 1.135 per round because it trusts high readings in rounds when
   everything reads high; OLS fitted on shortlisted outcomes learns to discount the estimates and ends
   slightly positive (+0.063).
7. **Heavy tails**: fitted linear rules beat the "known covariance" rule; the Gaussian oracle is not an
   upper bound outside its model.
8. **Different underlying quantities**: when source 2 measures theta + delta, all gains shrink toward
   zero and the stated-parameter rule, which does not know about delta, loses (-0.385 at delta SD 0.5).
9. **Selection-dependent error distributions** (heterogeneous screen precision): confirmation becomes far
   more valuable (+0.87 to +0.89) because the screen's top is crowded with noisy candidates. Calibrating on
   random candidates instead of the shortlist loses 0.22 for the non-negative rule and 0.44 for
   inverse-variance weights.
10. **Regime-dependent source reliability**: in half the rounds source 2 has SD 1.0 and correlation 0.3.
    Every feasible rule loses a little; only an oracle that knows the regime gains. Pooled calibration is
    wrong in both regimes.

## 5. Monte Carlo precision

Paired MC SEs are 0.002 to 0.014 per round at 2,000 paths (about 0.003 at 20,000 for B1). The differences
quoted as decisive (time-varying correlation, round bias, heterogeneity, small samples) are 10 to 300 SEs.
The negative-weight premium at n = 50 (+0.019) is about 2 SEs; treat it as indicative.

## 6. What this setup does not capture

* **Capital.** Values sum (theta - cost) over accepted candidates with one unit each. Rules that accept
  fewer candidates deploy less capital; the fixed-capital study (docs/phase3/m32, A3) showed that the
  ranking of selection rules can reverse when total capital is fixed. Fusion rules that sharpen
  discrimination should do better per dollar, but we did not rerun fusion under fixed capital.
* **Cost of the second look.** All rules get source 2 for free. With a research cost, the question
  becomes whether to buy X2 at all, which depends on the screen's precision for the candidate.
* **Anchoring.** Source 2 is formed independently of X1 here. Section 3 of FUSION_HUMAN_AI covers what
  changes when it is not.

## 7. Decision

* Do **not** promote negative-weight fusion. Its information-theoretic advantage is real, its money value
  is small even when everything is known, and the realistic failure modes (correlation drift, regime
  change, round-level bias) cost multiples of the possible gain.
* Prefer **non-negative combinations dominated by the more precise source**, recalibrated on the selected
  population. The simple average is the most robust to correlation drift but leaves most of the gain on
  the table when the sources differ in precision.
* Spend effort on **the precision of the second look and on identifying which screened candidates are
  noisy**, where the gains are four times larger.

## 8. Corrections (2026-12-24, editorial round)

Version 1 of this document (same date, commit 3f4376d) contained statements that the stored results
do not support. Both are corrected above; the original wording is kept here.

| original (version 1) | corrected | evidence |
|---|---|---|
| "With 10 to 20 resolved forecasts and outcome noise equal to the edge spread, every fitted rule is worse than accepting everything" | True at n = 10. At n = 20, source 2 alone (+0.055), estimated covariance (+0.052), its shrunk version (+0.033) and the non-negative combination (+0.037) beat accepting everything; unrestricted regression (-0.007) and ridge (-0.015) are within one SE of it. | `fusion_results.json`, F2 cells `r0.9_sy1.0_n10` and `_n20`; table in section 3 |
| "about 50 resolved shortlisted forecasts at sigma_y/tau = 1, about 300 to 500 at sigma_y/tau = 3" | between 20 and 50 at 1; between 100 and 200 (estimated covariance) and 200 and 500 (unrestricted regression) at 3; simulation-specific | `fusion_audit_pairs.json` (paired differences against source 2, recomputed from the stored cells with the same seed; every stored mean reproduced to within 0.0001, the rounding of the stored values) |
| negative-weight premium "+0.032 at 500" (sigma_y = 3) | +0.031 (0.1557 - 0.1243) | F2 cell `r0.9_sy3.0_n500` |
| summary: drift to 0.6 makes estimated negative-weight rules lose "-0.32 to -0.47 per round" | -0.28 to -0.47 (estimated covariance -0.275 at n = 1,000 to OLS -0.473 at n = 30) | F3 cells `time_varying_r_cal0.9_now0.6_n*` |

The first error was found by an independent review passed on by the owner; the others were found while
checking it.
