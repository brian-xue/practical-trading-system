# Opportunity Selection under Uncertainty: literature and practitioner review

Version 1, 2026-12-24. Focused review for the selection study (SELECTION_THEORY.md,
SELECTION_EXPERIMENTS.md). Sources marked **(checked)** were opened or their abstracts read during
this round; sources marked **(background)** are standard references cited from prior knowledge and
not re-checked this round. Every claim attributed to a source is a summary, not a quotation.

## 1. The common core

Almost every field that selects among noisy estimates rediscovered the same object: the best-looking
item is, on average, overstated, by an amount that grows with the number of items and the noise and
shrinks with how much real spread exists. Fields differ in what they do about it: auctions bid less,
statistics shrink or raise the bar, decision analysis discounts the chosen option, machine learning
holds data out, and forecasting tournaments track records.

## 2. Sources by theme

### 2.1 Winner's and optimizer's curse

**Capen, Clapp and Campbell (1971), "Competitive bidding in high-risk situations", J. Petroleum
Technology** (background). Oil-lease winners systematically overpaid because the winning bid comes
from the most optimistic estimate. Assumptions: common true value, independent estimates. Evidence:
industry returns on lease sales. Implication: whenever we "win" an opportunity because our estimate
is the highest, part of the margin is our error.

**Smith and Winkler (2006), "The optimizer's curse", Management Science 52(3):311–322** (checked).
Choosing the alternative with the highest estimated value produces expected disappointment even with
unbiased estimates; the fix is Bayesian: rank and value alternatives by posterior means, which shrink
noisier estimates more. Assumptions: a credible prior and known noise. Limitation: the correction is
only as good as the prior; it does not tell you how to get one. Implication for us: the curse is a
bias in the *reported* value of the pick. It becomes a selection error only when estimates of
different precision are ranked raw, which matches our S3 heterogeneous-precision result.

### 2.2 Multiple testing and false discovery

**Benjamini and Hochberg (1995)** (background) and **Benjamini and Yekutieli (2005), "False
discovery rate–adjusted multiple confidence intervals for selected parameters", JASA 100:71–81**
(checked). Control the expected share of false discoveries, and build confidence intervals only for
selected parameters with false-coverage-rate control. Assumption: a well-defined family of tests.
Limitation for us: our "tests" are informal judgements, so the family is not well defined; what
transfers is the idea that intervals for selected items must be wider.

**Harvey, Liu and Zhu (2016), "…and the Cross-Section of Expected Returns", RFS 29(1)** (checked).
With hundreds of published factors, a t-statistic above about 3.0 is needed, and many published
findings are likely false. Assumptions: a model of the number of tests tried, including unpublished
ones. Strongest counterargument: it treats tests as competing hypotheses with a large null mass;
if most factors carry some real but small premium, hard thresholds throw away information (see
2.3). Implication: a raised bar is a blunt tool that controls false positives at the cost of missed
small edges.

**Novy-Marx (2016), "Testing strategies based on multiple signals"** (checked, via Alpha Architect
summary). Picking the best k of n signals and combining them is about as biased as picking the
single best of n^k; composites of signals with no individual power can show high t-statistics.
Implication: our research process should count every signal and every variant considered, not just
the ones combined in the final thesis.

**Bailey, Borwein, López de Prado and Zhu, "The probability of backtest overfitting", J.
Computational Finance** (checked). Combinatorially symmetric cross-validation estimates how often the
in-sample best configuration underperforms out of sample. Assumption: many configurations evaluated
on the same data. Limitation: needs the full set of trials, which informal research rarely keeps.
Implication: keep the losers.

**Carver, "Three kinds of overfitting" (qoppac blog, 2015)** (checked). Explicit (fitting
parameters), implicit (choosing among models after looking) and tacit (prior knowledge of what
worked) overfitting; the practical defence is to record every idea tested and to prefer simple,
pre-specified rules. Implication: tacit overfitting is the hardest to see in human–agent research,
because both parties "know" which stories worked recently.

### 2.3 Shrinkage, empirical Bayes and post-selection inference

**Efron (2011), "Tweedie's formula and selection bias", JASA** (checked). The posterior mean of a
selected effect can be estimated from the marginal distribution of all estimates, without specifying
the prior, so selection bias can be corrected empirically when many parallel estimates exist.
Assumptions: many comparable units with known noise. Implication: this is why breadth helps empirical
Bayes (S2, zero edge): with more candidates the spread of real edges is estimated better.

**Chen and Zimmermann, "Publication bias in asset pricing research" (arXiv 2209.13623)** (checked).
Empirical-Bayes shrinkage of published anomaly returns is modest, about 10–15% of in-sample returns,
with estimated false discovery rates below 10%, while returns in alternative tests are 30–50% weaker.
Assumptions: published t-statistics and a model of publication selection. Strongest counterargument
(to Harvey, Liu and Zhu): most published anomalies are real; the problem is size, not existence.
Implication: in rich domains, the main correction is "smaller than it looks", not "probably false".

**Jensen, Kelly and Pedersen (2023), "Is there a replication crisis in finance?", JF 78(5):2465–2518**
(checked). A Bayesian model across 153 factors in 93 countries finds most factors replicate, and the
evidence strengthens as more factors and countries are added because they inform the prior. This is
the strongest argument against excessive conservatism: breadth with honest shrinkage *adds*
information. Limitation: published factors are a selected population, and the paper's prior pools by
theme, which assumes themes are meaningful.

**Andrews, Kitagawa and McCloskey (2024), "Inference on winners", QJE 139(1):305–358** (checked).
Conditional and hybrid confidence intervals and median-unbiased estimates for the parameter that won
a selection. Implication: it is possible to report an honest estimate for the chosen idea without
discarding the selection; a simple version is "report the estimate shrunk by B, not the raw one".

**McLean and Pontiff (2016), "Does academic research destroy stock return predictability?", JF**
(checked). Across 97 predictors, returns fall about 26% out of sample and about 58% after publication.
It separates statistical decay (selection bias) from arbitrage decay (others trade it). Implication:
selected edges shrink for two reasons and we should expect both.

**Gelman and Carlin (2014), "Beyond power calculations: assessing Type S and Type M errors",
Perspectives on Psychological Science** (checked). Under low power, significant estimates are often
exaggerated (Type M) and sometimes have the wrong sign (Type S). Implication: in our forward cases,
where power is very low, any "confirmed" edge is likely to be much smaller than estimated.

### 2.4 Ranking, search and exploration

**Weitzman (1979), "Optimal search for the best alternative", Econometrica** (checked). Pandora's
rule: give every unopened box a reservation value from its prior and inspection cost, open boxes in
order of reservation value, stop when the best value found exceeds every remaining reservation
value. Assumptions: independent boxes, known priors and costs. Implication: breadth should be
sequential and cost-aware; there is no fixed right number of ideas, only a stopping rule.

**Frazier, Powell and Dayanik (2008), "A knowledge-gradient policy for sequential information
collection", SIAM J. Control Optim.** (checked). Measure next where the expected improvement in the
final decision is largest. Implication: deep research is worth most on candidates near the decision
boundary, not on the one already far ahead; this is the formal basis for confirming the marginal
candidates and not the obvious winner.

**Gittins (1979) indices and the bandit literature** (background). Exploration has value because it
improves future decisions; the value is larger the longer the horizon. Limitation for us: investment
opportunities are mostly one-shot and decaying, which weakens the exploration value (S7).

**Value of information** (background; Raiffa and Schlaifer, Howard). Free information cannot reduce
expected value for a decision maker who uses it correctly. This is the basis of SELECTION_THEORY.md
Section 4: harm from breadth requires a cost, a misused estimate or a wrong model.

### 2.5 Machine learning evidence on adaptive overfitting

**Roelofs et al. (2019), "A meta-analysis of overfitting in machine learning", NeurIPS** (checked).
Across more than 100 Kaggle competitions, little evidence that repeated leaderboard submissions
overfit the hold-out set substantially. Assumptions: large hold-out sets and many competitors.
Strongest counterargument to aggressive conservatism: with enough out-of-sample data, adaptive
search is less dangerous than feared. Limitation: markets give small, non-stationary, single-path
samples, the opposite of a Kaggle hold-out.

### 2.6 Forecasting, independence and AI

**Satopää, Salikhov, Tetlock and Mellers, BIN model (Bias, Information, Noise), Management Science
(2021)** (checked, via INSEAD summary). In the Good Judgment Project, about half of the accuracy
gains from training, teaming and tracking came from reducing noise, a quarter from reducing bias and
a quarter from more information. Implication: process changes that cut noise (structured estimates,
averaging independent judgements) are worth more than searching for more information.

**Lorenz, Rauhut, Schweitzer and Helbing (2011), "How social influence can undermine the wisdom of
crowd effect", PNAS** (checked). Seeing others' estimates narrowed the range of opinions without
improving accuracy and raised confidence. Implication: if Brian sees the agent's estimate first (or
vice versa), the second estimate stops being independent and the pair feels more certain than it is.
This is the mechanism behind our sealed-forecast rule and S6.

**Schoenegger et al. (2024), arXiv 2402.19379** (checked). An ensemble of 12 language models matched
a crowd of 925 human forecasters on 31 questions; showing models the human median improved them by
about 17–28%, but less than simply averaging model and human forecasts. **Halawi et al. (2024),
arXiv 2402.18563** (checked). A retrieval-augmented system approached crowd accuracy and sometimes
exceeded it. Limitations: short-horizon questions, small samples, possible training-data leakage.
Implication: an AI agent can be a useful independent estimator; its value is highest when kept
independent and averaged, not when it reads the human's view first.

**Kahneman and Lovallo (1993), "Timid choices and bold forecasts", Management Science 39(1)**
(checked). Inside-view planning is overconfident; reference-class (outside-view) forecasts correct
it. Implication: each deep-dive should start from the base rate of similar ideas, and record it
before the narrative.

**Mauboussin, The Success Equation** (background). Where outcomes are mostly luck, sample sizes
needed to see skill are large and reversion to the mean is strong. Implication: expect our early
forward record to say little about skill.

## 3. Arguments against both extremes

| Against aggressive screening | Against excessive conservatism |
|---|---|
| Multiplicity makes some noise look excellent (Harvey, Liu and Zhu; Novy-Marx; Bailey et al.). | Most published edges are real but smaller (Chen and Zimmermann; Jensen, Kelly and Pedersen). |
| Selected edges decay out of sample and after publication (McLean and Pontiff). | Free, correctly used information cannot hurt (value of information); breadth improves empirical Bayes. |
| Low power exaggerates winners (Gelman and Carlin). | Adaptive overfitting is smaller than feared with good hold-outs (Roelofs et al.). |
| Shared information sources make "independent" views correlated (Lorenz et al.). | Hard thresholds discard small real edges; shrinkage keeps them at their honest size (Andrews et al.; Efron). |
| Research takes time and edges decay (our S7). | Abstaining always has an opportunity cost when real edges exist (our S2: EB under-selects in sparse sets). |

## 4. Transferable ideas

- **Pre-registration and hold-outs** (clinical trials, ML): record the candidate list and the
  decision rule before looking at outcomes.
- **Blind independent review** (peer review, intelligence analysis "analysis of competing
  hypotheses"): the second evaluator should not see the first one's conclusion.
- **Bid shading** (auctions): when acting because our estimate is the highest, reduce it by the
  expected curse, roughly (1 − B) times its distance from the base rate.
- **Random audits of rejected items** (tax and quality control): inspect a small random sample of
  what was screened out to estimate what is being missed.
- **Track records by forecaster and by source** (forecasting tournaments): measure who is
  calibrated before weighting them.

## 5. What changed our design

- The curse is mainly a valuation bias. It turns into a selection error when precision is uneven or
  when raw estimates are compared with an absolute bar. We therefore test precision-aware and
  shrinkage rules, not only stricter bars.
- The strongest real-world evidence (Chen and Zimmermann; Jensen, Kelly and Pedersen) argues that
  shrinkage is usually moderate in rich domains. Our forward research domain is not rich: few
  candidates per case, little history, low power. So both camps are relevant at once: honest
  shrinkage for the estimates we have, and humility about how few independent outcomes we see.
- Independence of the second opinion matters more than its depth (Lorenz et al.; our S6).
