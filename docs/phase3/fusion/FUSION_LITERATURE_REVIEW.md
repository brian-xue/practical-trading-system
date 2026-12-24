# Information fusion: focused literature review (Track B, B5)

Version 1, 2026-12-24. Scope: combining several noisy estimates of one quantity, from statistics,
forecasting, sensor fusion, decision analysis and the judgement literature, plus practitioner writing.
"Read" marks sources whose abstract or text was checked in this round; the others are standard references
summarized from prior knowledge and should be checked before being quoted in public. Each entry ends with
what it means for our experiments. Evidence types: **[M]** mathematics, **[S]** simulation,
**[E]** empirical, **[P]** practitioner judgement.

## A. The optimal combination and its estimation problem

**Bates and Granger (1969), "The combination of forecasts", Operational Research Quarterly.** [M, E]
Optimal weights for unbiased forecasts are S^{-1}1 / (1'S^{-1}1), the same as GLS and as our posterior
weights up to shrinkage. Negative weights are allowed. *Assumptions:* known, stable error covariance.
*Limitation:* the authors themselves recommended estimating weights while ignoring correlations, because
estimated covariances were unreliable. *Implication:* the S6 counterexample is the textbook case; the
practical recommendation from 1969 already anticipates our F2/F3 findings.

**Clemen (1989), "Combining forecasts: a review and annotated bibliography", International Journal of
Forecasting.** [E] Across a large body of studies, simple averages are hard to beat. *Limitation:* mostly
macro and business forecasts with short track records. *Implication:* a strong prior that simple weights
will survive out of sample.

**Smith and Wallis (2009), "A simple explanation of the forecast combination puzzle", Oxford Bulletin of
Economics and Statistics;** **Claeskens, Magnus, Vasnev and Wang (2016), International Journal of
Forecasting.** [M, S] (search results checked) The "puzzle" that equal weights beat estimated optimal
weights is explained by estimation error in the weights, and by the fact that estimated weights are
random, which biases the combined forecast's loss. *Implication:* matches F2: estimated weights lose at
small calibration samples and only win with hundreds of clean observations.

**Frazier, Covey, Martin and Poskitt (2023), "Solving the forecast combination puzzle", arXiv 2308.05263.**
[M, S] (read) Counterargument: the puzzle is an artefact of two-step estimation (fit the models, then the
weights). Most out-of-sample variability comes from the constituent models, so tests comparing optimal and
equal weights have little power; joint one-step estimation restores the advantage of optimal weights.
*Limitation:* needs a parametric model of each forecaster, which our human and agent judgements do not
have. *Implication:* do not over-read "equal weights always win". The honest statement is that we cannot
tell with our sample sizes, and simple weights are cheaper to be wrong with.

**Wang, Hyndman, Li and Kang (2023), "Forecast combinations: an over 50-year review", International
Journal of Forecasting (arXiv 2205.04216).** [E, M] Survey covering weighting schemes, shrinkage toward
equal weights, and the success of combinations in forecasting competitions. *Implication:* our ridge-to-
average rule is a standard middle ground.

**Genre, Kenny, Meyler and Timmermann (2013), "Combining expert forecasts: can anything beat the simple
average?", International Journal of Forecasting.** [E] On the ECB Survey of Professional Forecasters, a few
schemes beat the average sometimes, with gains that were small and not stable over time. *Implication:*
expert panels, the closest analogue to human and agent judgement, show the same fragility as F3's
time-varying correlation rows.

## B. Dependent sources in decision analysis

**Clemen and Winkler (1985), "Limits for the precision and value of information from dependent sources",
Operations Research 33(2).** (abstract read) [M] Positive dependence among sources can seriously reduce both
the precision and the value of their combined information; the value of each added source can fall
quickly, and the limit can be well below the value of perfect information. *Implication:* the qualitative
result we assumed before the counterexample. It is about positively dependent, *exchangeable-like* sources.
Our counterexample needs unequal precision and a high correlation, the regime where adding the correlated
source raises information again (FUSION_THEORY section 3). Both results are correct; they cover different
parts of the (r, s2/s1) plane.

**Winkler (1981), "Combining probability distributions from dependent information sources", Management
Science.** [M] Normal model with correlated expert errors; the combined distribution's weights come from
the error covariance and can be negative. *Limitation:* covariance assumed known. *Implication:* the same
algebra for probability forecasts; the estimation problem is the same.

**Raiffa and Schlaifer (1961), Applied Statistical Decision Theory.** [M] Value of sample information:
information is worth something only when it can change the action. *Implication:* the concavity result in
FUSION_THEORY section 6 and question 1 of the research framework.

## C. Sensor fusion and control

**Bar-Shalom and Campo (1986), "The effect of the common process noise on the two-sensor fused-track
covariance", IEEE Transactions on Aerospace and Electronic Systems.** [M] Fusing two tracks with correlated
errors requires the cross-covariance; ignoring it makes the fused covariance optimistic. *Implication:*
naive pooling in S6 is exactly this error: at r = 0.9 it gains nothing because it double-counts shared
error.

**Julier and Uhlmann, covariance intersection (1997 conference paper; later journal versions).** (summary
read via Wikipedia) [M] When the cross-correlation is unknown, fuse with a convex combination of the
information matrices. The result is consistent (never over-confident) for any correlation, at the price of
never exploiting favourable correlation. *Implication:* the principled conservative choice. In our
two-source scalar case it reduces to picking a weight in [0, 1] and reporting the variance honestly, close
to the non-negative rule. It cannot produce the counterexample's gain, by design.

**Common-mode rejection in instrumentation (differential amplifiers, gradiometers).** [M, E] Two channels
with the same interference and different signal gains; subtraction removes the interference. Works in
hardware because the gains are physically fixed and measured. *Implication:* the analogy explains the
counterexample and also why it is fragile in research: our "gains" (how much each analysis responds to a
shared narrative) are neither fixed nor measured.

**Ledoit and Wolf (2004), "A well-conditioned estimator for large-dimensional covariance matrices", Journal
of Multivariate Analysis.** [M] Shrinkage toward a structured target reduces estimation error.
*Implication:* our `est_cov_lw` rule; it helps a little against noise and not at all against drift.

## D. Crowds, shared information and social influence

**Palley and Soll (2019), "Extracting the wisdom of crowds when information is shared", Management
Science;** follow-up **"Neutral pivoting" (Decision Analysis, 2025; arXiv 2404.17737).** (abstracts read)
[M, E] When judges share some information, the simple mean over-weights the shared part; asking each
judge also for their prediction of the others' average lets one "pivot" away from the shared component.
*Assumptions:* judges can report what they think others will say. *Implication:* a practical, outcome-free
way to detect shared information. For a human and an agent, asking each "what do you expect the other to
conclude, and why?" before comparing is a cheap version.

**Prelec, Seung and McCoy (2017), "A solution to the single-question crowd wisdom problem", Nature.** [M, E]
The "surprisingly popular" answer (more popular than predicted) can beat the majority when the majority
shares a misleading common source. *Implication:* same idea as pivoting; needs more than two judges to be
useful.

**Lorenz, Rauhut, Schweitzer and Helbing (2011), "How social influence can undermine the wisdom of crowd
effect", PNAS.** (read) [E] Showing participants others' estimates narrowed the spread without improving
accuracy, pushed the truth toward the edge of the group's range, and raised confidence. *Implication:* the
strongest empirical support for running the second analysis blind (FUSION_HUMAN_AI section 5).

**Mellers et al. (2014), "Psychological strategies for winning a geopolitical forecasting tournament",
Psychological Science.** [E] Counterevidence to "independence always wins": in the Good Judgment Project,
forecasters working in teams that shared information and discussed were *more* accurate than independent
forecasters. *Limitation:* trained forecasters, many questions with fast feedback, aggregation across
many people. *Implication:* discussion is not bad in itself; what we should protect is the first,
recorded, independent estimate, and we should measure whether discussion improves calibration, not assume
it either way.

**Mannes, Soll and Larrick (2014), "The wisdom of select crowds", Journal of Personality and Social
Psychology.** [E] Averaging a few of the best judges often beats both the whole crowd and the single best.
*Implication:* with two sources of different quality, leaning on the better one (our non-negative rule
collapsing to source 2) is the analogue.

**Hong and Page (2004), "Groups of diverse problem solvers can outperform groups of high-ability problem
solvers", PNAS,** and the critique by **Thompson (2014), Notices of the AMS.** [M] The claim that
diversity beats ability is contested; the critique argues the result follows from the model's assumptions
rather than from diversity as such. *Implication:* do not justify human-AI pairing by appeal to diversity
alone; justify it by a named, different error mechanism.

**Kahneman, Sibony and Sunstein (2021), *Noise*.** [P, E] "Decision hygiene": independent judgements
before discussion, decomposition into sub-judgements, aggregation. *Implication:* already reflected in the
Forward Research protocol (sealed agent forecast first) and in the B4 framework.

**Satopää et al. (2014), International Journal of Forecasting; Baron, Mellers, Tetlock, Stone and Ungar
(2014), Decision Analysis.** [M, E] Averaged probabilities are under-confident when judges hold different
private information and should be "extremized"; when information is shared, extremizing over-counts.
*Implication:* the amount of shared information decides whether averaging should move toward or away
from the extremes. We cannot estimate it for two judges; default to no extremizing.

## E. AI research assistants

**Kim et al. (2025), "Correlated errors in large language models", ICML (arXiv 2506.07962).** (abstract
read) [E] Over 350 models: on one leaderboard, when two models both err they agree on the same wrong answer
60% of the time; shared provider and architecture raise the correlation, and larger, more accurate models
are highly correlated even across providers. *Implication:* a second agent run (same model or another
frontier model) is a weakly independent check. Different prompts or tools reduce but do not remove the
correlation. The human is the most plausibly independent second source we have.

**Schoenegger et al. (2024), "AI-augmented predictions: LLM assistants improve human forecasting
accuracy", arXiv 2402.07862 (ACM TiiS).** (abstract read) [E] LLM assistants improved forecasting accuracy
by 24% to 28% over a control; a deliberately noisy assistant still helped; no consistent evidence that weak
forecasters gained more; the authors looked at whether assistance reduced the diversity of predictions.
*Limitation:* short questions, no investment outcomes, one study. *Implication:* AI assistance can help
human judgement, but the mechanism (better information vs anchoring on a plausible answer) is not
identified. Our protocol should keep the human's unassisted estimate on record so the difference can be
measured later.

## F. Practitioner writing

**Rob Carver, "Improving the use of correlations in portfolio optimisation" (qoppac blog, Nov 2020) and
related handcrafting posts.** (read) [P] Estimates forecast-combination weights from the *uncertainty* in
correlations (Fisher-transform confidence points, averaged optimisations), judges that sampling error
understates real correlation uncertainty by about a factor of four, and imposes minimum weights despite
admitting the threshold is a preference. *Implication:* an experienced systematic trader, with decades of
daily data per rule, still refuses to trust estimated correlations near the extremes and floors weights
above zero. Our setting has far less data. This is practitioner support for the non-negative rule.

**DeMiguel, Garlappi and Uppal (2009), "Optimal versus naive diversification", Review of Financial
Studies.** [E, S] In portfolios, 1/N beats estimated mean-variance weights unless the estimation window is
very long. *Implication:* the same estimation-error logic as the forecast combination puzzle, in the
setting closest to ours.

## G. Counterarguments, collected

| claim we were tempted to make | strongest counterargument found |
|---|---|
| sophisticated combinations beat simple ones | forecast combination puzzle (Smith and Wallis; Claeskens et al.); Genre et al. on expert panels; Carver's practice; our F2/F3 |
| equal weights are always safest | Frazier et al.: the puzzle is partly a testing artefact; with unequal precision the average leaves most of the gain unused (our F2: +0.03 vs +0.18 for the better source alone) |
| more independent sources always help | Clemen and Winkler: dependent sources add little; a source with a different quantity or a regime-dependent reliability can make things worse (our F3 rows 8 and 10) |
| covariance-based weighting is robust | Bar-Shalom and Campo show it is necessary; covariance intersection and our drift rows show it is fragile when the covariance is not known |
| human-AI agreement means high confidence | Lorenz et al. on social influence; Kim et al. on correlated model errors; agreement between dependent judges is weak evidence |
| precise subjective probabilities are useful with little calibration data | extremizing literature: the right adjustment depends on shared information we cannot estimate; Schoenegger et al. show help, not calibration |
| discussion between judges is harmful | Mellers et al.: teams that discussed were more accurate in a tournament with fast feedback |

## H. What changed in our plans because of this review

* We dropped the idea of estimating fusion weights from the Forward Research track record. It has no
  resolved forecasts yet and will produce tens a year at most, against the 20 to 500 that the simulation
  needed before fitted weights beat the better source alone (FUSION_EXPERIMENTS section 3, corrected
  2026-12-24; those thresholds are specific to the simulated world), and the literature agrees that
  estimated combination weights rarely beat simple ones in small samples.
* We added "record each view before exchange" and "ask for a different decomposition" to the screening
  protocol revision, and a cheap pivot-style question ("what do you expect the other to conclude?").
* We did not add covariance intersection or pivoting to the code: neither is needed to answer this
  round's questions.
