# Opportunity Selection under Uncertainty: staged experiments

Version 1, 2026-12-24. Reproduce with:

    uv run --frozen python scripts/selection_study.py explore    # 2,000 paths, seed 20261224
    uv run --frozen python scripts/selection_study.py confirm    # 20,000 paths, seed 99991231
    uv run --frozen python scripts/selection_study.py plot

Outputs in this folder: `selection_confirm.json` (machine-readable, every policy and metric with
Monte Carlo standard errors, floats rounded to 6 significant digits), `breadth.png`,
`confirmation.png`, `policies.png`. The exploratory run's JSON is not committed; the command above
regenerates it in seconds (copy in the Drive folder). Runtime: about 7 s for exploration and 90 s for confirmation on 4 CPUs.

Labels: **[Math]** closed form from SELECTION_THEORY.md, **[Sim]** this study, **[Real]** evidence
from markets or published research, **[Speculative]** our extrapolation to practice.

## 1. Design

**Units.** Edges are in units of the cross-sectional spread of true edges (τ = 1 unless stated).
Each pick costs c = 0.25 to act on. Capital per pick is fixed; there is no sizing.

**Common random numbers.** Every policy in a setting sees the same draws of θ, x and x2. Draws are
keyed by setting name (`stream(seed, "selection", name)`) and nested across N (the first 20
candidates of N = 100 are the N = 20 candidates), so differences between policies and between N are
paired. Policies receive x, stated errors and cluster labels only; a unit test fails if any policy
reads θ.

**Exploration then confirmation.** All stages were run first on 2,000 paths. The confirmation run
used 20,000 paths and a new seed, with no change to settings or policies except one added stage
(S8, research cost per candidate, added after exploration because the brief asks for research spend
and S5 only modelled dilution). Of 774 (setting, policy) net-value comparisons between the two runs,
none differs by more than 3 combined standard errors. Numbers below are from the confirmation run.

**Policies.** Cash; random k; all; top-1; top-k (k = 5, or 10 in S6–S7); raw threshold x > c;
significance x/s > 1.645; lower confidence bound x − 1.645 s > c (uncapped and capped at k);
empirical-Bayes threshold, top-k and top-1-with-abstention (per path, method-of-moments estimate of
τ²); two-stage (shortlist k, keep if x2 > c) and two-stage pooled (inverse-variance pooling of x and
x2 as if independent); oracles that see θ (top-k and all θ > c), labelled as unattainable bounds.

**Metrics** per path: number selected, abstention, mean θ of picks, winner's curse (mean x − θ of
picks), false-discovery proportion (picks with θ ≤ c), recall, picked-the-best, gross value, research
spend, net value, net value per pick, regret against the oracle. Standard errors are across paths;
"pooled FDP" is total false picks over total picks (it avoids the zero-pick convention).

## 2. Stage results

### S1. Breadth with fixed effort per candidate (Gaussian θ, s = 1)

Hypothesis [Math]: selected quality and the curse rise together; the per-pick quality of a fixed
threshold does not change with N.

| N | top-1 θ_sel | top-1 curse | top-1 net | top-5 net | threshold net (picks) | threshold FDP |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 0.82 | 0.83 | 0.57 | −1.24 | 0.85 (2.2) | 0.32 |
| 20 | 1.32 | 1.36 | 1.07 | 3.03 | 3.39 (8.6) | 0.32 |
| 100 | 1.77 | 1.77 | 1.52 | 5.89 | 17.05 (43) | 0.32 |
| 500 | 2.14 | 2.15 | 1.89 | 8.03 | 85.1 (215) | 0.32 |

[Sim] Confirmed. The pick improves and becomes more overstated at the same rate. The raw threshold's
FDP stays at 0.32 for every N while its total value grows linearly. Top-5 at N = 5 is forced to
take all five candidates and loses money: a capacity rule with too little breadth is as harmful as a
loose rule with too much.

### S2. Opportunity quality (N = 20 and 100)

| Quality | top-1 net (N=20 → 100) | top-5 | raw threshold | EB top-1 with abstention | LCB capped |
|---|---|---|---|---|---|
| zero edge | −0.25 → −0.25 | −1.25 → −1.25 | −2.0 → −10.0 | −0.09 → −0.06 | −0.15 → −0.70 |
| homogeneous +0.3 | 0.05 → 0.05 | 0.25 → 0.25 | 0.52 → 2.60 | 0.04 → 0.04 | 0.06 → 0.22 |
| Gaussian | 1.07 → 1.52 | 3.03 → 5.89 | 3.39 → 17.05 | 1.01 → 1.52 | 1.83 → 5.84 |
| Gaussian, mean −0.5 | 0.57 → 1.02 | 0.53 → 3.39 | 0.42 → 2.15 | 0.52 → 1.02 | 0.66 → 3.00 |
| sparse 5% (+2, rest 0) | 0.59 → 1.27 | 0.48 → 3.70 | −0.24 → −1.12 | 0.47 → 1.02 | 0.80 → 3.61 |
| sparse 5% (+2, rest −0.3) | 0.55 → 1.40 | −0.65 → 3.83 | −1.37 → −6.79 | 0.50 → 0.99 | 0.79 → 3.78 |
| heavy tails (t, 3 df) | 1.16 → 2.72 | 2.13 → 6.59 | 1.98 → 10.03 | 1.09 → 2.71 | 1.58 → 6.49 |

Findings [Sim]:

- **Zero edge.** Every rule that must act loses exactly its trading cost; the curse grows with N
  (2.5 edge units at N = 100 for top-1) while θ_sel stays at 0. Empirical Bayes abstains 63% of the
  time at N = 20 and 77% at N = 100: breadth helps it see that the estimates have no real spread.
  The uncapped lower-bound rule gets worse with N (−0.15 → −0.72) because more candidates clear a
  fixed confidence bar by chance. Multiplicity hurts rules that count significant results, not
  rules that estimate the spread.
- **Homogeneous small edge.** Nothing can be gained by choosing; the best rule is to take
  everything worth more than the cost. Rank rules waste breadth. EB recovers some of it
  (3.3 at N = 100 for the EB threshold) once it estimates that the spread is small.
- **Sparse opportunities.** The raw threshold collapses (FDP 0.89) because most candidates near the
  bar are noise. Breadth still helps top-1 and capped rules because more candidates contain more
  real ones. EB with a normal prior is miscalibrated here and under-selects (it abstains 25–55% of
  the time while real opportunities exist). A mixture prior would fit better; we did not build one.
- **Heavy tails.** Breadth helps most: extremes are more often real. Normal shrinkage still works
  for ranking but under-states the best picks.

### S3. Estimation noise and misspecification (N = 100)

| Noise | top-1 net | top-5 net | raw threshold net / FDP | significance net / FDP | LCB capped | EB top-5 |
|---|---|---|---|---|---|---|
| s = 0.25 | 2.19 | 8.54 | 27.5 / 0.10 | 27.1 / 0.04 | 8.54 | 8.54 |
| s = 0.5 | 2.00 | 7.77 | 24.5 / 0.19 | 21.4 / 0.05 | 7.77 | 7.77 |
| s = 1 | 1.52 | 5.89 | 17.0 / 0.32 | 11.3 / 0.11 | 5.84 | 5.89 |
| s = 2 | 0.87 | 3.25 | 6.4 / 0.44 | 4.2 / 0.25 | 3.01 | 2.82 |
| s = 4 | 0.36 | 1.19 | −2.2 / 0.52 | 1.3 / 0.40 | 1.08 | 0.61 |
| heterogeneous s (±75%) | 0.56 | 3.87 | 18.6 / 0.28 | 15.4 / 0.08 | 6.63 | 6.44 |
| bias +0.5 | 1.52 | 5.89 | 13.5 / 0.40 | 15.1 / 0.18 | 5.89 | 5.89 |
| common error SD 0.5 | 1.80 | 6.99 | 17.0 / 0.32 | 11.3 / 0.11 | 5.47 | 5.47 |
| stated s half the true s | 1.52 | 5.89 | 17.0 / 0.32 | 16.8* / 0.23 | 5.89 | 5.89 |
| heterogeneous + stated half | 0.56 | 3.87 | 18.6 / 0.28 | 18.8 / 0.20 | 5.71 | 5.39 |

\* With stated errors half the true size, the significance rule passes 28 candidates instead of 12
and its false-discovery proportion doubles (0.11 to 0.23). Total value still rises here because the
Gaussian opportunity set is rich; in a sparse or zero-edge set the same error would add losses.

Findings [Sim]:

- Higher noise lowers every rule's value, and the raw threshold turns negative at s = 4.
- **Heterogeneous precision is the most damaging realistic case for naive rank rules**: top-1 falls
  from 1.52 to 0.56 and selects the noisiest candidates (curse 4.7). Precision-aware rules (EB top-5
  6.44, LCB capped 6.63) do better than with homogeneous noise because they can prefer the
  well-measured candidates.
- A constant bias leaves rankings intact and damages only absolute bars (raw threshold FDP 0.32 →
  0.40).
- A common error shared by all candidates helps rank rules slightly (the ranking only sees the
  idiosyncratic part) and hurts abstention-capable rules (EB top-5 5.89 → 5.47): when the shared
  error is negative everything looks worse together and EB stands aside while real opportunities
  exist. **A shared narrative error damages the decision "act or wait", not the decision "which one".**
- When stated errors are too small and also heterogeneous, the precision advantage of EB and LCB is
  partly lost (6.44 → 5.39), but they still beat naive rules.

### S4. Dependence between candidates (N = 100)

| Structure | top-1 net | top-5 net | EB top-5 | oracle top-5 |
|---|---:|---:|---:|---:|
| 100 independent (reference) | 1.52 | 5.89 | 5.89 | 8.84 |
| 20 clusters, within-cluster θ corr 0.9 | 1.31 | 5.41 | 5.40 | 8.26 |
| 5 clusters, within-cluster θ corr 0.9 | 0.90 | 3.92 | 3.99 | 6.33 |
| 20 independent (N = 20) | 1.07 | 3.03 | 2.84 | 4.81 |
| 100 independent θ, cluster-shared error 0.5 | 1.56 | 5.96 | 5.95 | 8.84 |

[Sim] With near-duplicates, 100 candidates in 5 clusters behave like about 5–10 independent ones
(top-1 0.90 against 0.85 for N = 5). Counting ideas overstates breadth; counting economic drivers
measures it. The top-5 of a clustered set also concentrates in one cluster, which this model does not
penalise but a portfolio would. Errors shared within clusters slightly reduce the curse.

### S5. Fixed total research budget (20 units)

| N | 5 | 10 | 20 | 50 | 100 | 500 |
|---|---:|---:|---:|---:|---:|---:|
| top-1 θ_sel, theory | 1.04 | 1.26 | 1.32 | 1.20 | 1.02 | 0.60 |
| top-1 θ_sel, simulated | 1.04 | 1.25 | 1.32 | 1.21 | 1.02 | 0.59 |
| top-5 net | −1.24 | 1.76 | 3.03 | 3.29 | 2.86 | 1.32 |
| same with error floor 0.5 | −1.24 | 1.54 | 2.79 | 3.14 | 2.77 | 1.31 |

[Math, Sim] With a fixed budget there is an interior optimum: about N = 20 for one pick and about
N = 50 for five. Past it, every extra candidate makes all estimates worse. An irreducible error floor
(research cannot reduce noise below 0.5) barely moves the optimum.

### S6. Independent versus correlated confirmation (N = 100, shortlist 10, stage-2 SD 0.5)

| Correlation of stage-2 error with screening error | 0 | 0.3 | 0.6 | 0.9 |
|---|---:|---:|---:|---:|
| top-10 by screen, pooled FDP | 0.101 | 0.101 | 0.101 | 0.101 |
| confirm on stage 2 alone, FDP | 0.032 | 0.054 | 0.077 | 0.098 |
| pool both as if independent, FDP | 0.062 | 0.081 | 0.095 | 0.101 |
| top-10 net | 9.73 | 9.73 | 9.73 | 9.73 |
| confirm on stage 2 alone, net | 9.78 | 9.87 | 9.86 | 9.77 |
| pool as if independent, net | 9.91 | 9.85 | 9.79 | 9.74 |

(Standard error of each net value 0.018; paired differences are tighter.)

[Sim] Independent confirmation cuts false discoveries by two thirds. Its value fades almost
linearly as the confirming evidence shares the screen's error, and at correlation 0.9 it adds
nothing. Pooling is the best combination when the evidence really is independent and becomes
overconfident when it is not; at correlation 0.3 or more, judging on the confirmation alone is
better. Dropping candidates on stage 2 alone also discards true positives, which is why its value
gain at ρ = 0 is small despite the large FDP reduction: **a lower false-discovery rate is not the
same as more value**.

> **Correction (2026-12-24, later round; original text above kept as written).** The sentence "at
> correlation 0.9 it adds nothing" holds for the two rules tabulated (stage 2 alone, and pooling as if
> independent). It is not true of the correct posterior that uses the known error correlation: an
> independent review showed, and we reproduced exactly, that it earns 9.961 at correlation 0.9 (coefficients
> -0.503 on the screen, 1.384 on stage 2), more than at correlation 0. The gain relies on knowing the
> correlation precisely and is fragile when it must be estimated. See `docs/phase3/fusion/FUSION_EXPERIMENTS.md`.

### S7. Decay and delay (N = 100, 10 picks)

| Edge decay per unit of delay | 0 | 0.1 | 0.3 |
|---|---:|---:|---:|
| top-10 net | 9.73 | 8.81 | 7.21 |
| two-stage confirmation net | 9.78 | 8.01 | 5.37 |
| two-stage pooled net | 9.91 | 8.11 | 5.44 |

With decay 0.1, quadrupling research per candidate (noise halved, delay quadrupled) cut the top-10
FDP from 0.10 to 0.01 but lowered net value from 8.81 to 8.69. [Sim] When opportunities decay,
confirmation and depth lose to acting on the screen. Precision bought with time can cost more than
it saves.

### S8. Explicit research cost per candidate examined (0.02 edge units each)

| N | 5 | 20 | 50 | 100 | 500 |
|---|---:|---:|---:|---:|---:|
| research spend | 0.10 | 0.40 | 1.00 | 2.00 | 10.0 |
| top-1 net | 0.47 | 0.67 | 0.34 | −0.48 | −8.11 |
| top-5 net | −1.34 | 2.63 | 3.78 | 3.89 | −1.97 |

[Sim, Math] Net value peaks at N ≈ 20 for one pick and N ≈ 50–100 for five. The more picks the
search feeds, the more breadth it can pay for.

## 3. Robust policies

Across all 50 settings (paired with common random numbers):

- **Capped, precision-aware rules** (lower-bound or empirical-Bayes top-k) were never far from the
  best non-oracle rule in settings with real opportunities, and were the best or near-best under
  heterogeneous precision, which is the realistic case. They lost under zero edge only by their
  trading cost and abstained correctly most of the time.
- **Top-1 with empirical-Bayes abstention** was the safest under zero edge (loss 0.06–0.09 against
  0.25 for forced top-1) and gave up value when real edges were sparse or the noise very high
  (normal prior too conservative).
- **The raw threshold** produced the largest gains when the opportunity set was rich and the largest
  losses when it was sparse, harmful or noisy (−10.0 under zero edge at N = 100). It is not robust.
- **Uncapped significance and lower-bound rules** are sensitive to stated precision and to
  multiplicity.
- **Forced rank rules** (top-k with no abstention) are robust to bias and common errors but cannot
  stand aside: they lose the full trading cost when nothing is real.

No rule dominates; the main lever is honesty about noise (shrinkage, precision weighting) plus a
willingness to abstain.

## 4. What these experiments can and cannot establish

They establish properties of selection rules under stated generative models, with analytic
cross-checks. They do not establish:

- what τ, s, sparsity or error correlation look like for our real candidates (unknown, see the
  screening protocol for how to start measuring them);
- anything about sizing or portfolio risk;
- that empirical Bayes with a normal prior is adequate for real opportunity sets, which are probably
  sparse and heavy-tailed at the same time [Real: Chen and Zimmermann find most published anomalies
  are real but smaller; Harvey, Liu and Zhu argue many are false; both views fit a sparse-plus-shrunk
  picture].
