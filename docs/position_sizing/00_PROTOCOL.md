# Protocol: position-sizing experiments

Written and committed on 2027-01-01, before any evaluation environment was run. Only the three
development environments had been run (seeds 9100 onward, `results/development.json`), to debug the
code and choose path counts.

Everything here is synthetic. No market data is read, the 2022-2026 period stays locked, and no
reserved confirmatory sample is used.

## Question

Given the same investments, the same information and the same costs, which sizing rules give an
individual investor better growth or smaller losses than simple ones, once the rules must estimate
their inputs from the past?

The null hypothesis is that, **at the same average exposure**, no estimated rule improves annual log
growth over equal weight by more than 0.25 percentage points.

## Setup

- Ten stocks, ten years of daily history, then twenty years of evaluation. Decisions are monthly and
  use data up to the previous close.
- Long only, no borrowing, at most 25% in one name for the optimised rules. Cash earns 3% a year for
  every rule. Trading costs 5 basis points each way.
- Means are estimated from the last ten years. Covariances use the last two years, shrunk halfway to a
  constant correlation.
- All rules run on the same paths. Paths are independent of each other.
- Oracle rules read the true parameters. They mark the ceiling and are never candidates.

## Rules and their fixed settings

Settings were taken from common practice or from the literature, not tuned.

| Rule | Setting |
|---|---|
| Cash, buy and hold, equal weight | monthly reset for equal weight |
| Fixed percentage | 60% in equal positions |
| Cap | buy and hold, names above 15% cut back |
| No adding to losers | equal weight, never buying more of a name down 30% over a year |
| Inverse volatility, equal risk contribution, minimum variance | fully invested |
| Volatility target | 14% a year from three months of data, never above 100% invested |
| Drawdown control | exposure = 4 x (1 - 75% of peak / wealth), between 0 and 1 |
| Event-adjusted | equal weight; each report day limited to a 0.5% loss budget by the corrected Phase 7 rule |
| Simple conservative | 75% in equal positions, 25% cash, reset once a year |
| Kelly 100, 50, 25 | past means taken at face value |
| Bayesian 100, 50 | premium prior 4% with a 3% error (an assumption); names shrunk toward the basket |
| Robust | half Kelly on the past mean minus one standard error; cash when that is negative |
| Capped linear tilt | equal weight times 0.5 to 1.5, following the stated forecast |
| Forecast Kelly | half Kelly on a 4% premium plus the stated forecast; also scaled by stated confidence; also with forecasts shuffled across names |
| Oracle 100, 50 | true means and covariances |

Nobody's risk tolerance is implied by any of these settings.

## Environments

Evaluation uses 18 environments defined in `envs.EVALUATION`. The **primary** one is `mixed`: an
uncertain premium (4% with a 3% spread across paths), small drifting alpha, changing volatility, fat
tails, rare crashes, earnings moves and occasional permanent losses. It has 4,000 paths. The other
17 isolate one feature each and have 1,000 paths each. Seeds start at 510000, and no evaluation
environment shares its name or its random stream with a development one.

## Comparisons declared in advance

Outcome: difference in annual log growth on the same path. Margin: 0.25 points a year. Intervals
cover 95% jointly over the twelve comparisons (99.58% each). A comparison is *better* or *worse*
only when the whole interval lies beyond the margin, *equivalent* when it lies inside, and otherwise
*inconclusive*. "@" means equal weight held at the average exposure of the rule in the same
environment.

| | Rule | Against | Prediction in `mixed` |
|---|---|---|---|
| H1 | Half Kelly on past returns | equal weight @ | not better |
| H2 | Full Kelly | half Kelly | not better, with larger drawdowns |
| H3 | Bayesian half Kelly | equal weight @ | equivalent or inconclusive |
| H4 | Robust | equal weight @ | not better |
| H5 | Equal risk contribution | equal weight | equivalent |
| H6 | Volatility target | equal weight @ | equivalent growth, smaller drawdown |
| H7 | Drawdown control | equal weight @ | not better in growth, smaller drawdown |
| H8 | Event-adjusted | equal weight | equivalent |
| H9 | Capped linear tilt | equal weight | not worse, small gain |
| H10 | Forecast Kelly | capped linear tilt | not better |
| H11 | Buy and hold | equal weight | not better |
| H12 | Bayesian half Kelly | simple conservative | not better |

The comparison "@" uses the average exposure seen in evaluation, so it is an *attribution*, not a
rule anyone could have followed. The tables also show a *feasible* version, equal weight at the
exposure the rule had in development, and a *risk-matched* version at equal volatility.

## Follow-up studies, declared in outline

1. Window length and recency against the speed and size of a change in the means.
2. Wrong correlations.
3. Kelly with borrowing allowed.
4. How much to hold in total when the premium is unknown, for several degrees of risk aversion.
5. Sizing around events: size of position, size of move and events on the same day.
6. Small accounts from $5,000 to $100,000.
7. Sizing on AI and human forecasts that are wrong, correlated or overconfident.
8. Trading costs of 0, 5, 20 and 50 basis points.

Any other analysis, including work on a surprise, is labelled *post hoc* in the reports.

## Rules of conduct

- No setting changes after the evaluation grid has run. A bug fix is recorded with both results.
- All rules and environments are reported, including the ones that fail.
- A synthetic result shows what follows from stated assumptions. It is not evidence about real markets.
