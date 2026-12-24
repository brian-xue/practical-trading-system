# Information fusion in human and AI research (Track B, B4)

Version 1, 2026-12-24. Status: **applied interpretation**. The mathematics is in FUSION_THEORY and the
simulation evidence in FUSION_EXPERIMENTS; the claims below about how human and agent research behaves
are partly supported by the literature (FUSION_LITERATURE_REVIEW) and partly speculative. Each section
says which.

## 1. Three kinds of independence

"Independent second opinion" bundles three different things:

| | question | example of failure |
|---|---|---|
| source independence | do the two views rest on different evidence? | five articles that all paraphrase one earnings call |
| analytical independence | were the views formed without seeing each other? | the second agent reads the first agent's memo before forming its view |
| model independence | do they process the evidence in different ways? | the human and the agent both extrapolate last quarter's growth |

Fusion theory cares only about **error correlation**: whether the two views are wrong in the same direction
by similar amounts. Each kind of dependence can produce error correlation, but none of them determines it.

* **Source overlap is not error correlation.** Two analysts reading the same 10-K can make unrelated
  mistakes if one models unit economics and the other checks the channel. Conversely, two analysts with
  no shared documents can share an error if both use the same wrong industry assumption.
  (Mathematical point in FUSION_THEORY section 9; the empirical size of the effect in investment research
  is unknown.)
* **Analytical dependence is the worst kind** because it is not a stable covariance at all. When the
  second view is formed after seeing the first, its error is partly a copy of the first error, in a
  proportion that varies from case to case and cannot be calibrated. Lorenz et al. (2011) found that
  social information narrowed the spread of estimates without improving accuracy and raised confidence.
  Agreement produced that way is evidence of contact, not of truth.
* **Model independence is where the useful diversity lives.** A different method applied to the same
  primary evidence can lower error correlation without any new source.

## 2. The cases in the brief

| case | what is shared | likely error structure | what fusion theory says |
|---|---|---|---|
| A human and an agent read the same technical paper with different models | source | errors from misreading the paper are shared; errors from the models differ | worth doing: the model errors are the diversifiable part. Record each view before discussion. |
| Several articles repeat one earnings call | source and much of the interpretation | close to one source counted many times; a shared error with equal loading | count it once. No weighting removes an equal-loading shared error (theory section 4). |
| Two analysts share a wrong industry assumption | a model input | equal-loading shared bias on every case that depends on the assumption | not removable by combining them. Needs an explicit check of the assumption or outcome data on a different case. |
| An agent extracts financials while a domain expert judges technical feasibility | nothing much: different sub-questions | the two errors are about different components of value | this is decomposition, not fusion: each view estimates a different factor, and the combination is a model, not an average. Usually the most valuable structure. |
| A second agent sees the first agent's conclusion first | everything, including the answer | anchored, case-dependent | the second view carries little independent information. If a second look is needed, run it blind, then compare. |

## 3. What disagreement tells you

Under the two-source model, the difference D = X2 - X1 = e2 - e1 is pure error: it has nothing to do with
theta. Its spread has variance s1^2 + s2^2 - 2 r s1 s2. Two readings follow (mathematics, then
interpretation):

1. **A large disagreement says at least one view is badly wrong in this case.** It is a signal to look
   for the cause (a misread number, a different definition, a different horizon) rather than to
   average.
2. **Persistent agreement between dependent views is weak evidence.** If r is high and s1 = s2, the
   difference is small whatever the truth is. Agreement only raises confidence when the views could
   plausibly have disagreed.
3. **The size of disagreement across many cases estimates the error structure.** Its average square
   estimates s1^2 + s2^2 - 2 r s1 s2 without any outcome data. Combined with outcome data for either
   source, it identifies r. This is the one piece of fusion calibration we can collect cheaply from the
   start: record both views separately on every case, resolved or not.

## 4. When does recalculation from the same evidence add information?

New information requires a new *error*, not a new document. Independent recalculation helps when:

* the recalculation uses a different method or decomposition (a bottom-up unit model vs a top-down share
  model), so its mistakes come from different places;
* the first calculation's error came from execution (a wrong number pulled, an arithmetic slip, a
  mismatched period) rather than from judgement. Execution errors are nearly independent across careful
  recalculations;
* the recalculation is blind to the first result.

It adds little when it reuses the same model with the same inputs, when it is done by the same agent with
the same prompt and context (large language models share errors heavily; Kim et al., 2025, found that two
models agreed on 60% of the cases where both erred on one leaderboard), or when it starts from the first
answer and checks it for consistency.

## 5. Feedback loops

A loop forms when the human and the agent take turns reading each other's conclusions and each round
raises confidence. Each step is defensible; the sequence manufactures agreement. Warning signs:

* each new round cites the previous round's conclusion more than new evidence;
* the probability moves in one direction across rounds without a new resolved fact;
* disconfirming evidence is "explained" rather than weighted.

Structural fixes (cheap, from the forecasting literature; effectiveness for this specific pairing
unproven):

1. **Record each party's estimate before any exchange** (Kahneman et al.'s "independent judgements first";
   our Forward Research protocol already seals the agent's forecast before the human's).
2. **Ask the second party for a different decomposition**, not a review of the first.
3. **Track the movement:** log the estimate after each exchange. A drift with no new fact is a flag.
4. **Name the shared inputs** (data source, industry assumption) explicitly, so a shared error can at
   least be checked once rather than counted twice.

## 6. A framework for deciding whether more research is worth it

Before starting a deeper look, answer four questions in a line each:

1. **What decision does it change?** If no plausible result would move the estimate across the action
   threshold, stop. (Value of information is zero for results on the same side of the threshold;
   FUSION_THEORY section 6.)
2. **How noisy is the current view for this case?** A case that topped a broad screen is likely to have a
   large positive error (winner's curse; Opportunity Selection study). The noisier the current view, the
   more a precise second look is worth (FUSION_EXPERIMENTS section 4, heterogeneous precision: +0.87 per
   round vs +0.04 for cancellation).
3. **Where would the new error come from?** Name the mechanism by which the next step could be wrong
   differently: a new primary source, a different method, a blind recalculation, a competing explanation
   to test. "Reading more about it" is not a mechanism.
4. **What does it cost, and does the opportunity decay?** If the edge decays while research continues, a
   good-enough decision now can beat a better one later (Opportunity Selection study, experiment S7).

Abstention is the right answer when question 1 says the decision would not change, or when question 3
has no answer and the current estimate is near the threshold.

## 7. What we should not conclude

* That human-AI agreement indicates high confidence. Agreement between dependent judges is weak evidence;
  see section 3.
* That a new source is required for new information. A different model applied to the same evidence can
  supply it.
* That precise numerical fusion weights can be estimated for our own process. With tens of resolved
  cases per year and noisy outcomes, they cannot (FUSION_EXPERIMENTS section 3). Use the structure
  (blind, decomposed, recorded) and simple weights.
