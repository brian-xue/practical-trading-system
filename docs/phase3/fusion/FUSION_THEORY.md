# Information Fusion under Uncertainty: theory (Track B, B2)

Version 1, 2026-12-24. Status: mathematical results (labelled **[M]**), checked numerically in
`tests/test_fusion.py` and `docs/phase3/fusion/fusion_results.json` (`F0_closed_forms`).
Interpretation that goes beyond the mathematics is labelled **[I]**. Code: `src/pts/fusion/analytics.py`.

## 1. The model

    theta ~ N(m, tau^2)                     hidden quantity (true edge of one candidate)
    X_j = theta + e_j,  j = 1..J            measurements (screen, deeper research, second analyst, ...)
    e ~ N(0, S), independent of theta       S is the ERROR covariance, not the covariance of X

Everything in this note is about the error covariance S. Two measurements whose values are highly
correlated are not necessarily redundant: X1 and X2 are always correlated through theta. What matters for
fusion is how the *errors* move together.

## 2. Four names for one estimator [M]

With Sigma_X = tau^2 11' + S, the posterior mean is

    E[theta | X] = m + c'(X - m1),   c = tau^2 Sigma_X^{-1} 1.

By Sherman-Morrison, Sigma_X^{-1} 1 = S^{-1} 1 / (1 + tau^2 I), with I = 1' S^{-1} 1, so

    c = B w,   w = S^{-1} 1 / (1' S^{-1} 1),   B = tau^2 I / (1 + tau^2 I),   Var[theta | X] = tau^2 / (1 + tau^2 I).

* **Bayes**: under Gaussianity this is the posterior mean.
* **LMMSE**: without Gaussianity it is still the best *linear* estimator in mean squared error, given the
  first two moments. It is no longer the posterior mean, and decisions that depend on tails (thresholds
  far from the centre) can then do better with a nonlinear rule.
* **GLS / BLUE**: w is the generalized least squares estimate of a fixed theta from J unbiased
  measurements with covariance S (Aitken). The prior only adds the shrinkage factor B.
* **Forecast combination**: w is exactly the Bates-Granger (1969) optimal combination of unbiased
  forecasts with error covariance S. In correlated-track fusion (Bar-Shalom and Campo, 1986) the same
  weights appear with matrix-valued states.

Consequences:

1. The prior changes only the overall scale B, never the relative weights w. The weights depend on the
   error covariance alone.
2. I = 1'S^{-1}1 is the precision about theta that the measurements carry ("error information").
   Posterior variance, shrinkage and decision value are all monotone functions of I.

## 3. Two measurements [M]

SDs s1, s2, error correlation r, with s1 >= s2 (source 1 noisier). Then

    w1 proportional to s2^2 - r s1 s2,     w2 proportional to s1^2 - r s1 s2
    I(r) = (s1^2 + s2^2 - 2 r s1 s2) / (s1^2 s2^2 (1 - r^2))

**Negative weight.** w1 < 0 exactly when r > s2/s1. With the S6 settings (s1 = 1, s2 = 0.5) the threshold
is 0.5. At r = 0.9 the GLS weights are (-0.571, 1.571) and the posterior coefficients (B = 0.881) are
(-0.503, 1.384), matching the independent review.

**Non-monotone information.** I(r) is minimized at r* = s2/s1, where I = 1/s2^2: the noisier measurement
then adds nothing to the better one. Proof: at r = s2/s1 the numerator is s1^2 - s2^2 and the denominator
s2^2 (s1^2 - s2^2). Below r* the noisier source helps by averaging; above r* it helps by *cancelling*.
For S6: I = 5.00, 4.18, 4.00 (r = 0.5), 4.06, 7.37 at r = 0, 0.3, 0.5, 0.6, 0.9.

**Negative correlation.** For r < 0 both weights are positive and I exceeds the independent value
1/s1^2 + 1/s2^2 (r = -0.5 gives I = 9.33, weights 0.286 / 0.714). Errors that pull in opposite directions
average out faster. This is the case that "independent second opinions" usually hope for and rarely get.

**Equal variances.** With s1 = s2 = s the weights are (1/2, 1/2) for every r and I = 2 / (s^2 (1 + r)),
strictly decreasing in r. Correlation only hurts. So the counterexample needs *unequal* error sizes.

## 4. Why correlated errors can cancel: common-mode rejection [M]

Write the errors as e1 = s1 z1 and e2 = s2 (r z1 + sqrt(1 - r^2) z2), with z1, z2 independent. A
combination a X1 + b X2 with a + b = 1 (so theta passes through unchanged) has error

    (a s1 + b r s2) z1 + b s2 sqrt(1 - r^2) z2.

Choosing a s1 + b r s2 = 0 removes the common component z1 entirely: b = s1 / (s1 - r s2), a = 1 - b.
For S6 at r = 0.9 this gives (a, b) = (-0.818, 1.818) and I = 6.37. GLS does slightly better (7.37)
because it trades some common error for less idiosyncratic error.

The mechanism is the differential amplifier's common-mode rejection: two channels see the same
interference with *different gains*, and subtracting a scaled copy removes it. The requirement is the
different gain. In loading form, e_j = a_j C + u_j with one common error C:

* the coefficient on C after combining with weights w is sum_j w_j a_j (`common_error_passthrough`);
* if all loadings are equal (a_j = a), every weight vector that sums to one passes C through with
  coefficient a. **An equal-loading shared error cannot be removed by any unbiased combination.**
  Numerically, loadings (1, 1) give passthrough 1.00; loadings (1, 0.45) give GLS weights (-0.57, 1.57)
  and passthrough 0.14.

**[I]** In the research setting, "both sources read the same press release and both believe it" is an
equal-loading shared error. "The screen over-reacts to a headline number that the deeper model
partly discounts" is an unequal-loading one. Only the second can, in principle, be cancelled, and only
if the ratio of loadings is known and stable.

## 5. Near-singular covariance [M]

As r -> 1 with s1 != s2 the GLS weights converge to finite values (-s2/(s1 - s2), s1/(s1 - s2)) =
(-1, 2) for S6, while I grows without bound: a perfectly correlated pair with different gains identifies
theta exactly. The weights are not what explodes. Their *sensitivity* is. Efficiency of weights computed
from an assumed correlation r_a when the truth is r = 0.9 (precision relative to the GLS optimum):

| assumed r_a | 0 | 0.3 | 0.5 | 0.6 | 0.7 | 0.8 | 0.85 | 0.9 | 0.93 | 0.95 | 0.97 | 0.99 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| w1 | 0.20 | 0.11 | 0.00 | -0.08 | -0.18 | -0.33 | -0.44 | -0.57 | -0.67 | -0.75 | -0.84 | -0.94 |
| efficiency | 0.39 | 0.46 | 0.54 | 0.61 | 0.72 | 0.87 | 0.96 | 1 | 0.97 | 0.92 | 0.84 | 0.74 |

Source 2 alone has efficiency 0.54. Assuming independence (r_a = 0) is worse than ignoring source 1.
Getting r within about +-0.05 keeps more than 90% of the precision; an error of 0.1 to 0.2 loses most of
the gain over source 2 alone. With equal variances the matrix becomes singular at r = 1 and the
difference X2 - X1 carries no information about theta at all.

## 6. Precision is not value [M]

What a decision-maker earns from a candidate is E[max(P - cost, 0)], where P = E[theta | X] has
SD sqrt(tau^2 - Var[theta|X]) = tau sqrt(B). For an unselected candidate (`value_of_acting`):

| information | X1 only (I = 1) | r = 0.5 (I = 4.0) | r = 0 (I = 5.0) | r = 0.9 (I = 7.37) |
|---|---|---|---|---|
| value per candidate, cost 0.25 | 0.175 | 0.246 | 0.253 | 0.263 |

Value is concave in I. Going from one source to two adds 41%; cancelling common error to reach
I = 7.37 adds another 7% over the worst two-source case. **[I]** This is why every fusion gain in the
experiments is small in money terms even when the precision gain is large: the decision only needs to
know which side of the cost the edge falls on.

## 7. The marginal value of another measurement [M]

Adding a source J+1 with error variance s^2 and error covariance vector k with the existing errors
raises the information by the Schur-complement formula

    Delta I = (1 - k' S^{-1} 1)^2 / (s^2 - k' S^{-1} k).

(Checked numerically: 0.2305 by formula and by direct inversion.) Readings:

* An independent source (k = 0) adds 1/s^2: with S6 at r = 0.9 a third independent source of SD 1
  raises I from 7.37 to 8.37, the same increment as at r = 0 (5 -> 6).
* A source adds nothing when k'S^{-1}1 = 1, i.e. when its error is, in the GLS sense, "made of" the
  existing errors in the same proportions as theta. It adds a lot when it is correlated with the existing
  errors in a *different pattern* from theta, because then it helps estimate the common error.
* Value of sample information follows section 6: the step from one to two sources is large, later
  steps are small unless the new source is both precise and differently wrong.

## 8. Selection: when it is ignorable and when it is not [M]

The S6 process shortlists the top k candidates by X1 and only then observes X2.

**Ignorable case.** If candidates are independent and the selection event depends only on a candidate's
own X1 and on other candidates' quantities that are independent of its theta, then
E[theta_i | X1_i, X2_i, selected] = E[theta_i | X1_i, X2_i]. The posterior formula needs no correction for
selection, and a regression of outcomes on (X1, X2) *within* the shortlist recovers the unconditional
coefficients. Simulated at r = 0.9: (0.003, -0.504, 1.383) against (0, -0.503, 1.384).

**Non-ignorable cases.**

1. A *round-level* bias b shared by every candidate (a market-wide or narrative error). Whether
   candidate i is shortlisted depends on the others' X1, which contain b; b is correlated with theta_i
   given (X1_i, X2_i). Selection then carries information and the single-candidate posterior is wrong,
   even with the true second moments. In the simulation the known-moment Gaussian rule loses 1.14 per
   round at bias SD 1, worse than accepting everything (`F3_departures/round_bias_1.0`).
2. *Heterogeneous precision.* If source-1 SDs vary across candidates and are unknown, the top of the
   X1 ranking over-represents noisy candidates. The linear projection estimated on the shortlist differs
   from one estimated on a random sample, and the confirmation step is worth far more for the shortlist
   (section 4 of FUSION_EXPERIMENTS).
3. *Non-Gaussian errors.* E[theta | X] is no longer linear; the best linear projection depends on the
   distribution of X in the sample used, and truncation by selection changes that distribution.

**[I]** Practical rule: estimate any combination rule on the population it will be applied to (the
selected candidates), not on everything that was screened.

## 9. Four things that are often conflated [I, with M where stated]

| | what it is | effect on fusion |
|---|---|---|
| correlated observations | X1 and X2 move together | always true through theta; says nothing by itself |
| correlated estimation errors | e1 and e2 move together | the S of this note; helps only with unequal loadings (section 4) |
| shared systematic bias | a common error with equal loading, possibly per round | cannot be removed by unbiased weights [M]; must be estimated from outcomes (intercept) or avoided |
| overlapping information sources | the same documents or data feed both analyses | produces correlated errors only to the extent that both analyses *mis-read* the shared input in correlated ways; two different models applied to the same evidence can have low error correlation |

The last row matters for B4: source overlap is a statement about inputs; error correlation is a statement
about mistakes. Neither implies a number for the other.

## 10. Estimation under unknown covariance [M and I]

The weights need S (up to scale). From resolved outcomes Y = theta + eta, the residuals X_j - Y have
covariance S + sigma_y^2 11'. The added term loads equally on both residuals, so by Sherman-Morrison it
leaves the GLS direction unchanged but inflates both variances: outcome noise does not bias the
estimated direction, it only makes it noisier. The sampling SD of an estimated correlation near r is
roughly (1 - r^2)/sqrt(n) for clean residuals and much larger when sigma_y dominates. Section 5 says an
error of about 0.1 in r costs most of the cancellation gain. **[I]** That is the quantitative reason
negative-weight fusion is fragile: it needs the error correlation to a precision that a few dozen
resolved forecasts cannot deliver when outcome noise is large (measured in FUSION_EXPERIMENTS section 3).

Robust alternatives from other fields, none of which we implemented beyond simple versions:

* **Covariance intersection** (Julier and Uhlmann; see the Wikipedia summary in the literature review):
  a convex combination of information matrices that is consistent for *any* unknown cross-correlation.
  It never uses negative weights and never claims more precision than the best single source can
  justify. It is the conservative end of the spectrum.
* **Shrinkage of the estimated covariance** toward independence (Ledoit-Wolf) or of the weights toward
  equal (the forecast-combination literature). Our `est_cov_lw` and `ridge_avg` rules.
* **Non-negativity constraints** (`nonneg`): give up cancellation, keep averaging.

## 11. What this theory does not cover

* Biased sources (nonzero mean error) beyond the shared-bias case; calibration intercepts handle a
  constant bias if it is stable.
* Time-varying S (regimes), except through simulation.
* Strategic or anchored sources: if source 2 sees source 1's output before forming its view, its error is
  partly a function of e1 by construction, and the relationship can change from case to case. That is
  not a stable covariance at all (see FUSION_HUMAN_AI).
