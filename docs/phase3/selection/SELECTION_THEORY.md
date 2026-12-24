# Opportunity Selection under Uncertainty: theory

Version 1, 2026-12-24. Part of the Phase 3 research round on branch `feat/phase3-portfolio-core`.
Code: `src/pts/selection/analytics.py` (closed forms), `src/pts/selection/model.py` (simulation),
`tests/test_selection.py` (analytics checked against simulation).

Labels used throughout: **[Math]** a derivation under the stated model, **[Sim]** checked by
simulation, **[Assumption]** something the model takes as given and the real world may not.

## 1. The model

There are N candidate opportunities. Candidate i has a true edge θ_i (expected payoff per unit of
capital, after nothing) and the researcher sees an estimate

    x_i = θ_i + e_i

[Assumption] Base case: θ_i ~ N(m, τ²) independently, e_i ~ N(0, s²) independently of θ and of
each other, s known. Acting on a candidate costs c (trading cost, attention, the opportunity cost of
capital). The decision maker gains θ_i − c for each candidate it acts on, and nothing for cash.
Capital per selected candidate is fixed, so this isolates **selection** from **sizing**.

Two quantities appear everywhere:

    σ_x = sqrt(τ² + s²)        (spread of the estimates)
    B   = τ² / (τ² + s²)       (reliability: the share of estimate variance that is real)

The posterior of θ_i given x_i is normal with

    E[θ_i | x_i] = m + B (x_i − m),    Var[θ_i | x_i] = B s².

This is the whole engine. Shrinkage toward m by the factor B is what the naive reader of x_i
forgets.

## 2. Selecting the best of N (top-1)

Let e_N = E[max of N standard normals] (1.163, 1.867, 2.249, 2.508, 3.037 for N = 5, 20, 50, 100,
500; roughly sqrt(2 ln N) for large N).

[Math] Because x_(N) = m + σ_x Z_(N) and E[θ | x] is linear in x:

| Quantity | Formula |
|---|---|
| Expected maximum estimate | E[x_(N)] = m + σ_x e_N |
| Expected true edge of the pick | E[θ_sel] = m + B σ_x e_N |
| Winner's curse (expected error of the pick) | E[x_(N) − θ_sel] = (1 − B) σ_x e_N |
| P(pick is worth acting on) | E_Z[ Φ( (m + B σ_x Z_(N) − c) / sqrt(B s²) ) ] |
| P(pick is the truly best candidate) | Gauss–Hermite quadrature over θ (`p_pick_best`) |
| Expected net value | E[θ_sel] − c (minus any research cost) |

Reference numbers (m = 0, τ = s = 1, c = 0.25, so B = 0.5) [Math, Sim]:

| N | E[max x] | E[θ_sel] | curse | P(θ_sel > c) | P(pick best) |
|---:|---:|---:|---:|---:|---:|
| 5 | 1.645 | 0.822 | 0.822 | 0.748 | 0.541 |
| 20 | 2.641 | 1.321 | 1.321 | 0.911 | 0.354 |
| 50 | 3.181 | 1.590 | 1.590 | 0.959 | 0.276 |
| 100 | 3.546 | 1.773 | 1.773 | 0.977 | 0.231 |
| 500 | 4.295 | 2.147 | 2.147 | 0.994 | 0.157 |

The 20,000-path confirmation run reproduces E[θ_sel] and the curse at every N within 3 standard
errors (for N = 100: 1.771 and 1.770 against 1.773).

### 2.1 Curse and selected quality can rise together

[Math] With fixed research effort per candidate, B does not depend on N. Both E[θ_sel] and the
curse are proportional to e_N, which rises with N. So **a larger winner's curse does not mean a
worse pick**. Looking at more candidates makes the best-looking one both better in truth and more
overstated. The ratio curse / E[θ_sel] = (1 − B) / B is fixed by reliability alone.

The probability of finding the single best candidate falls with N (0.54 at N = 5, 0.16 at N = 500)
while the quality of the pick rises. "Did we find the best?" and "Is our pick good?" are different
questions, and only the second carries money.

### 2.2 When breadth lowers the quality of the pick

The pick gets worse with N only when something else changes as N grows:

1. **Diluted effort** [Math]. With a fixed total research budget b split evenly, s² = s₁² N / b. Then
   E[θ_sel] = τ² e_N / sqrt(τ² + s₁² N / b), which rises and then falls (e_N grows like
   sqrt(ln N), the denominator like sqrt(N)). For b = 20 and τ = s₁ = 1 the maximum is near N = 20
   (E[θ_sel] = 1.32); at N = 500 it is 0.60. The curse keeps rising throughout (15 edge units at
   N = 500). [Sim] confirmed within 3 SE at every N.
2. **Heterogeneous precision with a naive rule** [Sim]. If some estimates are much noisier than
   others and the rule ranks raw x, the maximum is drawn from the noisiest candidates. Breadth
   supplies more noisy candidates to be fooled by. In S3 (N = 100, s_i spread ±75%), naive top-1
   selects θ = 0.81 against 1.77 with equal noise; a precision-aware rule (empirical Bayes) recovers
   2.05.
3. **Research cost per candidate** [Math]. If each candidate examined costs r, net value is
   E[θ_sel](N) − c − rN, which has an interior maximum even though E[θ_sel] keeps rising.
4. **Delay** [Assumption-dependent]. If research takes time and the edge decays, the value of more
   or deeper research is discounted (Section 5).
5. **Nothing to find** [Math]. If τ = 0 (all candidates have the same edge m), E[θ_sel] = m for every
   N while the curse is s e_N and keeps growing. Breadth then manufactures conviction and nothing
   else.

## 3. Selecting everything above a bar (threshold rules)

[Math] Select every candidate with x_i > t. With z = (t − m) / σ_x and the inverse Mills ratio
λ(z) = φ(z) / (1 − Φ(z)):

    P(select)               = 1 − Φ(z)
    E[θ | selected]         = m + B σ_x λ(z)
    E[error | selected]     = (1 − B) σ_x λ(z)
    precision P(θ > c | x > t)   and   recall P(x > t | θ > c)   from the bivariate normal of (θ, x)
    value per candidate     = P(select) · (E[θ | selected] − c)

None of these depends on N. **With a fixed bar, breadth scales the number of picks and of false
discoveries in proportion, and leaves per-pick quality and the false-discovery proportion
unchanged.** What grows with N is the absolute count of false positives, which matters for
attention, monitoring and correlated risk rather than for the average pick.

Reference numbers, t = c = 0.25, τ = 1 [Math]:

| s | P(select) | E[θ | sel] | curse | precision | recall | value per candidate |
|---:|---:|---:|---:|---:|---:|---:|
| 0.25 | 0.404 | 0.930 | 0.058 | 0.903 | 0.909 | 0.275 |
| 0.5 | 0.412 | 0.846 | 0.211 | 0.813 | 0.834 | 0.245 |
| 1 | 0.430 | 0.646 | 0.646 | 0.682 | 0.730 | 0.170 |
| 2 | 0.455 | 0.389 | 1.557 | 0.558 | 0.633 | 0.063 |
| 4 | 0.476 | 0.203 | 3.248 | 0.481 | 0.570 | −0.022 |

[Math] The bar that maximises expected value is not t = c but the posterior bar
E[θ | x] > c, i.e. x > m + (c − m) / B. The raw bar t = c ignores shrinkage and overselects whenever
B < 1; at s = 4 it turns a positive opportunity set into a loss. This is the selection analogue of
taking a backtest's in-sample Sharpe at face value.

## 4. Free examination never hurts a correct Bayesian

[Math] If examining a candidate is free, the prior is right and the decision rule acts on
E[θ | x] (select iff posterior mean exceeds c, or take the k best posterior means), then adding
candidates cannot reduce expected value: the decision maker can always ignore the new ones, so the
optimum over a larger set is at least as good (the value of free information is non-negative).

So the harm usually attributed to "looking at too many ideas" is never caused by breadth alone.
It requires at least one of:

- examination costs money, time or attention (Section 2.2 items 1, 3, 4);
- the rule takes estimates at face value (raw threshold, unadjusted expected return used for sizing);
- the stated precision is wrong (overconfident standard errors, Section 6);
- the prior is wrong: assuming a spread τ of real edges that does not exist (Section 2.2 item 5);
- errors are shared across candidates in a way the rule does not model (Section 6).

This reframes the practical question from "how many ideas?" to "is our processing of each idea
honest about its noise?".

## 5. Two-stage research, confirmation and delay

[Math] Shortlist the k best by x, then obtain a second estimate x2_i = θ_i + u_i with Var(u) = s2²
and Corr(u_i, e_i) = ρ. Conditional on being shortlisted, e_i is biased upward. If ρ = 0, x2 carries
no selection bias and E[x2 | shortlisted] = E[θ | shortlisted]: the curse in stage 2 is zero. If
ρ > 0, the stage-2 error inherits ρ times the stage-1 bias in standardised units, so a correlated
"confirmation" partly repeats the original mistake. [Sim] stage-2 curse ≈ 0 at ρ = 0 and > 0.5 at
ρ = 0.8 (unit test).

Combining the two estimates correctly needs ρ. Pooling them by inverse variance as if independent
is right at ρ = 0 and increasingly overconfident as ρ rises.

[Assumption] Delay: if research costs d units of time per unit of effort and edge decays as
exp(−λ d), the value of extra precision must exceed the decay it causes. Precision gains are
concave (Var falls like 1/effort), decay is roughly linear in delay for small λ, so the optimum
moves toward less research as λ rises.

## 6. Departures from the base model

| Departure | What it does under the model |
|---|---|
| Common error (same shift for all candidates on a path) | Ranking unchanged; every absolute decision (threshold, abstain) shifts together. Hurts "act or not", not "which one". |
| Biased estimates (constant +b) | Ranking unchanged; raw thresholds overselect; posterior means overstated by B·b. |
| Correlated errors within clusters | The maximum of correlated noise is smaller, so the curse shrinks slightly; fewer independent chances. |
| Near-duplicate candidates (θ correlated within clusters) | Effective breadth ≈ number of clusters, not N. |
| Heavy-tailed θ (t, 3 df) | Extremes are more often real: E[θ_sel] grows faster with N than in the Gaussian case and the curse is smaller relative to it. Normal-prior shrinkage over-shrinks the true extremes. |
| Sparse θ (most zero, few large) | Normal-prior shrinkage is miscalibrated; the posterior is a mixture. Gains from breadth depend on how many real opportunities exist, not on N. |
| Overconfident stated errors | Significance and lower-bound rules let through about twice as many candidates; rank rules unaffected. |

## 7. What the theory does not cover

- Sizing. All results use equal capital per pick. Overstated expectations (the curse) would also
  inflate any size chosen from them; that is deferred to M3.2.
- Dependence between payoffs of selected positions (portfolio risk), only between estimates.
- Learning across rounds (estimating τ and s from past outcomes); Section 4 assumes they are known.
- Strategic interaction: other investors also see many of the same candidates, so the opportunity
  distribution itself shrinks where screening is cheap.
