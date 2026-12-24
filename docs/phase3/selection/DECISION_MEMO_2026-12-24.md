# Decision memo: M3.0–M3.1 corrections and Opportunity Selection under Uncertainty

Date: 2026-12-24. Branch `feat/phase3-portfolio-core`. Synthetic and analytical work only; no
market data, no backtest, no trading, no change to the Forward Research journal or sealed forecasts.

Evidence labels: **[Math]** derived and checked numerically; **[Sim]** simulation under a stated
model (2,000 exploratory paths, confirmed with 20,000 paths on an independent seed; all 774
confirmed cells within 3 standard errors); **[Real]** published empirical evidence; **[Spec]**
our judgement, not tested.

Supporting documents: [SELECTION_THEORY](SELECTION_THEORY.md),
[SELECTION_EXPERIMENTS](SELECTION_EXPERIMENTS.md),
[SELECTION_LITERATURE_REVIEW](SELECTION_LITERATURE_REVIEW.md),
[SCREENING_PROTOCOL](SCREENING_PROTOCOL.md), [EVENT_CALIBRATION](../m3/EVENT_CALIBRATION.md),
[M3_CALIBRATION_REPORT_2026-12-24](../M3_CALIBRATION_REPORT_2026-12-24.md).

## 1. Correctness round

All five review findings were reproduced and fixed (benchmark timing; oracle and selection
statistics aligned to the interval a position can earn; invalid weights rejected; turnover
terminology; total-loss paths). The reviewer's benchmark case now gives excess −1.4e-14 instead
of 8.4 points. Two items were wider than reported: the selection statistics shared the oracle's
misalignment, and the oracle used raw rather than excess returns, so it invested in the
zero-edge environment. One earlier claim was retracted: miscalibrated probabilities do change
selection, not only sizing, once payoffs are asymmetric or there is a cost or hurdle. Ordinary
policies' growth, turnover and rankings are unchanged in every smoke environment. Details in the
calibration report §1, §4, §5.

## 2. Answers

**When does examining more opportunities improve the selected quality?**
[Math] Whenever effort per candidate stays fixed and the rule shrinks for noise: the expected true
edge of the best-looking candidate rises with breadth (Gaussian top-1: 0.82 at N = 5, 1.77 at
N = 100, 2.15 at N = 500 edge units). The winner's curse rises by the same proportion, so a larger
curse does not mean a worse pick. A correct Bayesian with free examination can never be harmed
by more candidates. [Sim] Breadth helps most when real edges are heavy-tailed or sparse but
present, provided the rule can abstain.

**When does broader exploration become counterproductive?**
Only when something else changes with N [Math, Sim]:
- a fixed research budget is spread thinner (optimum about 20 candidates for one pick, 50 for
  five; at N = 500 the pick is half as good);
- each candidate costs research time (net value peaks at N ≈ 20 for one pick);
- estimates are taken at face value (a raw threshold under zero edge loses 2.0 at N = 20 and
  10.0 at N = 100);
- precision differs across candidates and the rule ignores it (naive top-1 falls from 1.52 to
  0.56 and picks the noisiest candidates);
- there is nothing to find (curse grows, selected edge stays zero: breadth manufactures
  conviction);
- the edge decays while research continues.

**How much does independent confirmation help?**
[Sim] A genuinely independent second look cut the false-discovery proportion of a 10-name
shortlist from 0.10 to 0.03. It raised value only slightly (9.73 to 9.78–9.91), because dropping
names on the second look also discards real ones. Fewer false discoveries is not the same as
more value. When opportunities decay by 0.1 per unit of delay, confirmation lowered value (8.81
to 8.01).

**How damaging is correlation between research sources?**
[Math, Sim] The value of confirmation falls almost linearly with the correlation between its
error and the screen's error; at 0.9 it adds nothing (FDP 0.098 vs 0.101). Pooling two sources as
if independent becomes overconfident from about 0.3. A shared narrative error leaves rankings
intact but shifts every act-or-wait decision together: it damages abstention, not choice.
[Spec] Human and agent opinions built from the same filings, news and sell-side notes are likely
in the 0.5–0.9 range; we have no measurement yet.

**Which simple selection policies are robust?**
[Sim] Capped, precision-aware rules (lower-confidence-bound or empirical-Bayes top-k) were near
the best non-oracle rule in every setting with real opportunities, best under heterogeneous
precision, and lost only their trading cost under zero edge. Top-1 with empirical-Bayes abstention
was safest under zero edge (abstained 63–77% of the time) but too conservative for sparse
opportunities (normal prior). The raw threshold was the most fragile. Forced rank rules cannot
stand aside. No rule dominates.

**Which assumptions drive the results?**
In order of influence [Sim]: whether real edges exist and how sparse they are; whether stated
precision is honest (overconfident errors doubled the false-discovery proportion of the
significance rule); heterogeneity of precision; correlation of errors between sources; how fast
edges decay; and the cost of research per candidate. Breadth itself is secondary.

**Probability calibration (Part 2).**
[Math, Sim] With symmetric payoffs and no cost or hurdle, slope miscalibration changes no
decision (0 bp). With a 2% hurdle, under-confidence (slope 0.5) loses 50 bp per event; with
+10/−20 payoffs it flips 37% of decisions and loses 93 bp; with a 1% cost, 133 bp. Over-confidence
can gain at a hurdle (it acts on near-hurdle events that were in fact positive) and loses with
asymmetric payoffs. Bias of ±0.05 costs about 9 bp in either geometry and noise of 0.10 costs
35 bp. Brier score and calibration error rank these cases differently from economic loss: slope
0.5 has the worse Brier score and loses nothing in the symmetric case. At portfolio level, with
fixed 25% event weights and 5 bp costs, the calibrated rule earned 12.2% (symmetric) and 15.1%
(asymmetric) a year; under-confidence in the asymmetric case cost 3.2 points mainly by taking
half as many events.

**What should change in our research workflow?** [Spec, from the above]
Proposed in [SCREENING_PROTOCOL](SCREENING_PROTOCOL.md), for future cases only:
1. Record every screened idea with its score, stated uncertainty, sources and economic driver,
   before deeper research.
2. Randomly audit two rejected ideas per round, chosen by a seed fixed before the audit, so
   screening can be scored without researching everything.
3. Count economic drivers, not ideas, as breadth.
4. Human and agent write independently and list their sources; treat overlap of two thirds or
   more as one opinion.
5. Spend depth near the cut-off and only where it brings a new source; skip it when the edge is
   decaying.
6. Treat abstention as a normal outcome and record it.

**Which conclusions remain uncertain?**
- The real values of edge spread, sparsity, noise and source correlation for our candidates: all
  results are conditional on them.
- Whether a normal-prior empirical Bayes rule is adequate for sparse, heavy-tailed real
  opportunity sets (likely not; a mixture prior was not built).
- How selection interacts with sizing and portfolio concentration (not modelled; clustered
  top-k concentrates in one driver).
- Real-world evidence is indirect: published-anomaly studies (Chen and Zimmermann; Harvey, Liu
  and Zhu; McLean and Pontiff) disagree on how much shrinkage is needed.

## 3. Is M3.2 ready to begin?

Partly. Done: the harness now evaluates against correct benchmarks and oracles, total-loss paths
are reported, and the selection and calibration experiments show where expected-value estimates
fail. Still missing before a fair sizing comparison: a slower signal and a leverage-effect data
process (deferred since 2026-12-23), paired confirmation runs with the minimum effects Brian sets,
and a choice of which sizing rules to compare first. The selection work suggests one change to the
M3.2 design: size on shrunk, precision-aware edge estimates, and include "abstain / cash" as an
explicit outcome, because a sizing rule fed raw estimates inherits the raw threshold's fragility.

## 4. Decisions for Brian

1. Adopt the screening protocol (or parts of it) for the next forward cases? It changes how future
   cases are recorded, not Cases 02 and 03.
2. Merge M1–M2 now, or after the legacy simulator versioning (unchanged from the 2026-12-23 memo).
3. Minimum effects for M3 confirmation runs, and which sizing rules M3.2 compares first.
4. Whether to build the two missing data processes before M3.2 starts.


---

**Later correction (2026-12-24, Track B of the next round).** This memo's statement that confirmation
becomes worthless when the two stages' errors are highly correlated applies to naive pooling and to
judging on stage 2 alone. The correct posterior with a known error correlation still gains at
correlation 0.9 by cancelling the shared error with a negative weight on the screen. The gain is small
(about 0.2 per round of about 9.7) and fragile to correlation drift; see
`docs/phase3/fusion/FUSION_EXPERIMENTS.md`. The recommendation to prefer independent confirmation is
unchanged.
