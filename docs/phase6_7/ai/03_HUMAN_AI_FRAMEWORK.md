# P6 Part 2, doc 03: Human-AI comparative advantage framework (P6-F, revision 5)

Phase 6, AI-assisted research direction. Revision 5, 2026-12-29. Design only; nothing has started
and nothing here runs the human evaluation. Revision 1 is in
`../superseded/ai_03_HUMAN_AI_FRAMEWORK_v1.md`. Power figures come from
`scripts/p6p7_rev5.py` (`human_ai_power`, 2000 simulated studies per row) in
`docs/phase6_7/results/p6p7_rev5.json`.

## 1. Why revision 1 was wrong

Revision 1's hypothesis F1 said that in unfamiliar industries "A2 is closer to H2 than H1 is".
That rewards Brian for copying the AI whether or not the AI is right. Example from the review,
reproduced in `human_ai_copy_example`: outcome 10, Brian alone (H1)
11, AI alone (A2) 16, Brian after seeing the AI (H2) 16. F1 holds
(True), yet H2 is 5 points worse than H1 and no
better than A2. Every comparison in revision 5 is scored against the independently resolved
outcome, never against another arm's forecast.

Revision 1 also could not separate the effect of AI from the effect of simply looking at the case
a second time. Revision 5 adds a randomised second review without AI that takes the same time.

## 2. Arms

| Arm | Who | Information | When |
|---|---|---|---|
| B0, B1 | Benchmarks (consensus, simple models; doc 14 in the parent folder) | Public as of the card date | Written with the card |
| A2 | One retrieval agent, one model | Filings, transcripts, news up to the card date | Sealed before Brian starts |
| H1 | Brian alone | Whatever he reads, logged | Sealed before any second review |
| H2 | Brian's second review with A2's sealed forecast and evidence | H1 plus A2 | Only on cards randomised to the AI arm |
| H1' | Brian's second review without AI, same time limit as H2 | H1 plus his own further reading | Only on cards randomised to the control arm |

A1 and A3 from revision 1 are dropped from this framework: A3 (several agents voting) belongs to
X4 and is only worth testing if X2 shows low error correlation (doc 04 §4).

## 3. Order of operations and leakage controls

For each card:

1. The card, its resolution source and the benchmark values are written and hashed (doc 14 §2).
2. A2 runs and its forecast and evidence pack are sealed (hash recorded). Brian does not see
   them.
3. Brian writes H1 and seals it.
4. A random draw, made by `secrets` at this step and logged with its hash, puts the card in the AI
   arm or the control arm (1:1, balanced within each familiarity stratum in blocks of 4).
   Brian learns the arm only after H1 is sealed, so H1 cannot depend on it.
5. AI arm: Brian opens A2's sealed pack and writes H2. Control arm: Brian spends the same time
   budget (the median H2 time so far, 20 minutes until there are data) on his own further reading
   and writes H1'. Both are timed by the same script.
6. Nothing is edited after sealing. The card resolves from its pre-registered source only.

Leakage controls: A2's prompt never contains H1 or Brian's notes (no sycophancy path); H1 is
sealed before A2 is opened (no anchoring of H1); the arm draw happens after H1 (no
anticipation); evidence packs are filtered by publication time and tested with planted future
documents (doc 07 §4); Track A cards are excluded (§9).

## 4. The four contrasts

Loss is the scaled absolute error used for E6-1 (doc 14 §3): |forecast − outcome| divided by the
card's ex-ante scale. Each contrast is a mean of per-card loss differences, averaged first within
a driver cluster, and tested with the one-sided driver sign-flip test of doc 14. Every test is
pre-registered in this direction.

| Question | Contrast | Cards used |
|---|---|---|
| Q1. Who forecasts better independently? | loss(H1) − loss(A2), two-sided | All cards |
| Q2. Does AI assistance improve Brian's forecast? | loss(H1) − loss(H2) > 0 | AI arm |
| Q3. Is that more than extra thinking time? | [loss(H1) − loss(H2)] in the AI arm minus [loss(H1) − loss(H1')] in the control arm > 0 | Both arms, randomised |
| Q4. Does Brian's judgement add to the AI? | loss(A2) − loss(H2) > 0 | AI arm |

Q2 alone cannot attribute the gain to AI, because any second look might help. Q3 can, because the
arm was randomised after H1. Q4 is the test that blind copying fails: a copied A2 gives a zero
difference, never a positive one.

Also recorded per card and reported descriptively:

- **Knowledge acquisition.** Three short factual questions about the company, answered before H1
  and again after the second review, scored against the filing (X6 builds the same measure on
  reading tasks, where it can be tested with more items).
- **Time.** Minutes for H1, H2 and H1'. Time saving is H1 minutes plus H2 minutes versus the
  minutes Brian would need to reach the same loss alone; it is estimated in X6, not here, because
  a forecasting card has no fixed reading set.
- **Shift.** |H2 − H1| and whether the shift moved toward the outcome. Large shifts toward A2 that
  do not reduce loss are anchoring.

## 5. Familiarity strata

Cards are tagged familiar, partly familiar or unfamiliar before any forecast, by Brian, from a
written rule (industries he has worked in; adjacent industries; neither). Randomisation is
balanced within each stratum. Every contrast is reported overall and by stratum, and the
difference between strata is tested only as an interaction (for example Q2 in unfamiliar minus Q2
in familiar), which needs roughly four times the cards of the overall test. Stratum results are
exploratory at every sample size below.

## 6. What the sample sizes can support

> **Revision 5.4.** The table below came from a simulation that flipped an independent coin per
> card instead of using the stratified 1:1 blocks of 4 in §3. Q3 is now tested by re-randomisation
> under the actual design (`pts.research.e6_bounded.rerandomization_p`), which is valid whatever the
> dependence between cards. Its power is a little higher than the coin calculation (for example
> 24.8% against 21.3% at 144 cards, time benefit 0.1, adoption 0.5) and its false-pass rate stays
> near 5%. Figures: `results/p6p7_rev54_stats.json`; summary: doc 14 §12.6. The conclusion is
> unchanged: the comparison is descriptive at the planned size.

Simulated power at one-sided 5% (two-sided for Q1), cards in driver clusters of 3 with within-
cluster correlation 0.3, Brian and the AI with error correlation 0.4:

| Cards | Scenario | Q1 H1 vs A2 | Q2 H2 beats H1 | Q3 AI beyond time | Q4 H2 beats A2 |
|---|---|---|---|---|---|
| 36 | AI as accurate as Brian, more time helps a little | 5% | 25% | 9% | 27% |
| 36 | AI 15% more accurate | 14% | 43% | 16% | 13% |
| 36 | AI 20% less accurate, Brian adopts less | 17% | 27% | 6% | 43% |
| 36 | extra time alone does not help | 5% | 19% | 20% | 22% |
| 72 | AI as accurate as Brian, more time helps a little | 6% | 44% | 15% | 50% |
| 72 | AI 15% more accurate | 22% | 70% | 33% | 20% |
| 72 | AI 20% less accurate, Brian adopts less | 30% | 38% | 8% | 71% |
| 72 | extra time alone does not help | 4% | 32% | 33% | 31% |
| 144 | AI as accurate as Brian, more time helps a little | 6% | 67% | 22% | 77% |
| 144 | AI 15% more accurate | 42% | 92% | 53% | 33% |
| 144 | AI 20% less accurate, Brian adopts less | 52% | 64% | 11% | 94% |
| 144 | extra time alone does not help | 4% | 49% | 55% | 51% |

Reading (2000 simulated studies per row, so each figure is within about ±2%):

- **Q1** has about nominal size when the two are equally accurate (5% and 6% and 6%), which is the check that
  the test is valid. When one is 15-20% more accurate, power is 14% and 17% at 36 cards and
  42% and 52% at 144. Below 144 cards, report Q1 as an estimate with an interval, not a test.
- **Q2 and Q4** reach about 70-90% power only around 144 cards (67% and 77% in the
  base scenario), which at E6-1's pace is two to three years. At 36 cards (25%, 27%) and
  72 cards (44%, 50%) both are exploratory.
- **Q3**, the one that attributes a gain to AI rather than to time, is the weakest: 22% at
  144 cards in the base scenario and 9% at 36. It is exploratory throughout this framework.
  It becomes testable sooner in X6, where each document gives a measured reading time and ten
  quiz answers instead of one resolved forecast.
- So the order of evidence is: X6 for time and comprehension (months), this framework for
  forecasting gains (years). Nothing in this framework can justify paid AI use before X6 does.

## 7. Decision rules

- Q2 and Q4 both supported, and Q3 supported or its estimate positive with an interval that
  excludes a loss: AI assistance adds to forecasting; keep it in the workflow.
- Q2 supported but Q3 not: the gain is from extra time; Brian can get it without paying for AI.
- Q4 not supported with a point estimate near zero and H2 shifted toward A2: Brian is copying;
  show A2 only after a written H1 rationale, or drop H2.
- Any stratum result: a hypothesis for the next block of cards, never a decision by itself.

## 8. Relation to the old hypotheses

| Revision 1 | Revision 5 |
|---|---|
| F1 A2 closer to H2 than H1 (unfamiliar) | Withdrawn; replaced by Q2 and Q4 within the unfamiliar stratum, outcome-scored |
| F2 H1 beats A2 (familiar) | Q1 within the familiar stratum; exploratory |
| F3 H2 beats both | Q2 and Q4 |
| F4 A3 beats A2 if agents disagree | Moved to X4 with the calibrated correlation rule (doc 04 §4) |
| 30% random review | Replaced by the 1:1 randomised AI or time-matched review after H1 |

## 9. Contamination and trust in historical AI evaluations

A model whose training data extends past the decision date may know the outcome. Doc 01 §3.3 shows
this is material (lookahead explained about 19-37% of effects in one study, and masking company
names did not remove it). Rules:

1. **Forward only for anything that counts.** A forecast counts only if it was sealed before the
   resolution data existed.
2. **Historical tests are diagnostics, never evidence.** They may be used to debug prompts or
   extraction, labelled "contaminated", and never quoted as accuracy.
3. **Cutoff check.** Where a historical test is unavoidable, use a model whose published training
   cutoff is earlier than the decision date, and record the cutoff with the result. Published
   cutoffs can be approximate, so leave a margin of at least six months.
4. **No outcome in the context.** Retrieval for a dated card filters every document by
   publication time; the filter is tested with planted future documents (doc 07 §4).
5. **Track A safeguard.** No agent may produce views on the Track A names' AI revenue or capex
   before Brian's Case 02 and 03 submissions (Case 03 due 2027-01-25, Case 02 due 2027-02-28).
   Cards in that area wait until then.

## 10. Failure modes this design must detect

| Risk | How it shows up | Control |
|---|---|---|
| Model correlation | A3's agents agree because they share training data | Use two or more providers; measure pairwise error correlation; report effective number of agents |
| Shared training data with consensus | AI forecast collapses onto consensus | Score against B0; report distance from consensus as well as accuracy |
| Sycophancy | H2 shifts AI toward Brian's view, or the AI agrees with his framing | AI forecasts sealed before Brian writes; prompts do not include his thesis |
| Anchoring | Brian adopts AI numbers without checking | Measure H2-H1 shift vs accuracy; random review group |
| Hindsight | Late-published documents leak outcomes | Timestamp filter and planted-document test |
| Correlated reasoning failure | All arms miss the same event | Track jointly missed events separately; this is the true tail risk |

## 11. Learning when to trust whom

A long-run ledger keeps, per source (model, agent design, Brian) and per stratum and task type:

- Brier score or log score for probabilistic forecasts; absolute percentage error for numbers.
- Calibration curve (do 70% forecasts happen about 70% of the time?).
- Distance from consensus.
- Cost per forecast and human minutes.

Weights for combining sources come from a simple, shrunk rule: start equal, move toward
inverse-error weights only after at least 40 resolved forecasts per source and stratum, and cap
any single source at 60%. Anything more adaptive would overfit at our sample sizes. Model
versions change every few months, so a version change resets that source's weight toward the
average of its predecessors rather than to zero.
