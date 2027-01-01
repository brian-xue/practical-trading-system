# 05 Comparative results

**The null hypothesis survived. In the primary market, none of the twelve comparisons gained more than the 0.25 points a year set as the
margin beforehand.** What the complex rules mostly did was hold less, and holding less can be done by choosing a smaller number.

Everything on this page is **synthetic**. It shows what follows from stated assumptions and is not evidence about real markets. Data:
`results/evaluation.json` (18 markets, 21,000 paths of twenty years). Settings and predictions were committed in `176fea0`, before any evaluation market was run.

Words used throughout: *growth* is the yearly rate of log wealth, the rate a typical investor compounds at. *@* means equal weight held at the rule's own
average exposure. That is an after-the-fact attribution and nobody could have followed it. *Largest fall* is the worst drop from a previous peak in twenty years.
All rules share the same paths, starting wealth, 3% on cash, 5 basis points per trade and no borrowing.

## 1. The twelve declared comparisons

Primary market, 4,000 paths. Intervals cover 95% jointly. *Equivalent* means the whole interval lies within 0.25 points.

| | Comparison | Growth, points a year (99.58% interval) | Verdict | Change in typical largest fall | As predicted |
|---|---|---|---|---|---|
| H1 | Half Kelly v. equal weight @ | -0.18 (-0.31 to -0.06) | Inconclusive | 8.4 points larger | Yes |
| H2 | Full Kelly v. half Kelly | -0.08 (-0.12 to -0.04) | Equivalent | 4.5 points larger | Yes |
| H3 | Bayesian half Kelly v. equal weight @ | +0.02 (-0.07 to +0.11) | Equivalent | 2.1 points larger | Yes |
| H4 | Robust v. equal weight @ | +0.03 (-0.08 to +0.14) | Equivalent | 12.3 points larger | Yes |
| H5 | Equal risk contribution v. equal weight | +0.01 (-0.01 to +0.02) | Equivalent | 0.7 points smaller | Yes |
| H6 | Volatility target v. equal weight @ | +0.07 (+0.03 to +0.11) | Equivalent | 2.2 points smaller | Yes |
| H7 | Drawdown control v. equal weight @ | +0.01 (-0.06 to +0.07) | Equivalent | 4.9 points smaller | Yes |
| H8 | Event-adjusted v. equal weight | -0.15 (-0.17 to -0.13) | Equivalent | 0.6 points smaller | Yes |
| H9 | Capped linear tilt v. equal weight | +0.06 (+0.02 to +0.10) | Equivalent | 0.6 points larger | Yes |
| H10 | Forecast Kelly v. capped linear tilt | -0.31 (-0.41 to -0.21) | Inconclusive | 1.3 points smaller | Yes |
| H11 | Buy and hold v. equal weight | -0.27 (-0.37 to -0.18) | Inconclusive | 5.7 points larger | Yes |
| H12 | Bayesian half Kelly v. simple rule | -0.07 (-0.17 to +0.02) | Equivalent | 0.4 points smaller | Yes |

All predictions held, which also means this grid taught less than a surprise would have. The surprises came from single-feature markets (section 4).

Two readings need care:

- **H4 looks neutral only because of what it is compared with.** The robust rule holds 37% on average but concentrates it: cash on some paths, a few names on others. At that average exposure its largest fall is 12 points deeper.
- **H1 is labelled inconclusive, but its interval lies wholly below zero.** Half Kelly on past returns was worse than plain equal weight; the doubt is whether by more than the margin.

## 2. Wealth and survival

Wealth is a multiple of the start after twenty years. Starred rules know the true parameters and mark the ceiling.

| Rule | Growth % | Mean return % | Median wealth | Mean wealth | Worst 5% | Worst 1% | Typical largest fall % | Ever halved % | Below cash % |
|---|---|---|---|---|---|---|---|---|---|
| Cash | 3.0 | 3.0 | 1.82 | 1.82 | 1.82 | 1.82 | 0 | 0 | 0 |
| Buy and hold | 4.7 | 7.1 | 2.50 | 5.29 | 0.39 | 0.17 | 59 | 21 | 39 |
| **Equal weight** | 4.9 | 6.8 | 2.66 | 4.89 | 0.46 | 0.21 | 53 | 18 | 35 |
| Fixed 60% | 4.6 | 5.3 | 2.51 | 3.13 | 0.88 | 0.55 | 33 | 2 | 30 |
| Hold, cap at 15% | 5.0 | 6.9 | 2.72 | 5.09 | 0.45 | 0.21 | 54 | 18 | 35 |
| No adding to losers | 5.0 | 6.8 | 2.64 | 4.91 | 0.45 | 0.20 | 53 | 17 | 35 |
| Inverse volatility | 5.0 | 6.8 | 2.67 | 4.84 | 0.46 | 0.21 | 53 | 17 | 35 |
| Equal risk contribution | 4.9 | 6.7 | 2.66 | 4.81 | 0.46 | 0.21 | 52 | 17 | 35 |
| Minimum variance | 4.8 | 6.6 | 2.60 | 4.56 | 0.48 | 0.23 | 52 | 17 | 36 |
| Volatility target 14% | 4.9 | 6.0 | 2.65 | 3.84 | 0.69 | 0.40 | 41 | 7 | 32 |
| Drawdown control, 25% floor | 4.5 | 5.2 | 2.24 | 3.23 | 1.00 | 0.85 | 24 | 0 | 37 |
| Event-adjusted | 4.8 | 6.6 | 2.57 | 4.66 | 0.45 | 0.22 | 53 | 17 | 36 |
| Simple: 75%, yearly | 4.9 | 5.9 | 2.62 | 3.73 | 0.70 | 0.40 | 41 | 7 | 32 |
| Full Kelly | 4.6 | 6.8 | 2.30 | 5.00 | 0.49 | 0.30 | 56 | 17 | 42 |
| Half Kelly | 4.7 | 6.5 | 2.27 | 4.76 | 0.61 | 0.40 | 52 | 9 | 42 |
| Quarter Kelly | 4.7 | 5.8 | 2.21 | 4.06 | 0.83 | 0.63 | 42 | 2 | 40 |
| Bayesian Kelly | 4.9 | 6.7 | 2.46 | 4.75 | 0.53 | 0.35 | 52 | 12 | 38 |
| Bayesian half Kelly | 4.8 | 5.9 | 2.35 | 3.93 | 0.82 | 0.61 | 41 | 2 | 36 |
| Robust | 4.2 | 4.9 | 1.97 | 3.25 | 1.06 | 0.82 | 31 | 0 | 43 |
| Capped linear tilt | 5.0 | 6.9 | 2.71 | 5.07 | 0.44 | 0.20 | 54 | 18 | 35 |
| Forecast Kelly | 4.7 | 6.5 | 2.50 | 4.43 | 0.49 | 0.23 | 52 | 16 | 37 |
| Forecast Kelly x confidence | 4.6 | 6.3 | 2.44 | 4.23 | 0.50 | 0.25 | 51 | 15 | 38 |
| Forecast Kelly, shuffled | 3.8 | 5.6 | 2.11 | 3.61 | 0.41 | 0.20 | 54 | 21 | 45 |
| Oracle Kelly* | 7.3 | 9.0 | 3.83 | 8.14 | 1.02 | 0.60 | 45 | 6 | 20 |
| Oracle half Kelly* | 6.9 | 7.9 | 3.41 | 6.40 | 1.33 | 0.96 | 33 | 1 | 16 |

**Mean and typical wealth rank the rules differently.** Buy and hold has the highest mean of any feasible rule (5.29), with a typical result below equal weight and a 21% chance of being
cut in half. Full Kelly has a higher mean than equal weight (5.00 against 4.89) and a lower median (2.30 against 2.66). Ranking by average wealth would put both above equal weight.

**Even a good market is hard on a single investor.** With a 4% average premium that is itself uncertain, 35% of equal-weight paths end below cash after twenty years. No rule here fixes that.

The 95% interval on the equal-weight median is 2.56 to 2.77. Differences of a few hundredths in the median are noise; the paired comparisons in section 3 are the better test.

## 3. Is it allocation, or holding less?

Differences in growth, points a year, with 95% intervals for each row alone.

| Rule | Against equal weight | At the same exposure | At its development exposure (feasible) | At the same volatility | Fall saved, same exposure | Fall saved, same volatility |
|---|---|---|---|---|---|---|
| Buy and hold | -0.27 (-0.34 to -0.21) | -0.27 (-0.34 to -0.21) | -0.27 | -0.27 | -5.7 | -5.7 |
| Hold, cap at 15% | +0.08 (+0.05 to +0.11) | +0.08 (+0.05 to +0.11) | +0.08 | +0.08 | -0.5 | -0.5 |
| No adding to losers | +0.01 (+0.00 to +0.02) | +0.01 (+0.00 to +0.02) | +0.01 | +0.01 | -0.0 | +0.0 |
| Inverse volatility | +0.02 (+0.01 to +0.03) | +0.02 (+0.01 to +0.03) | +0.02 | +0.02 | +0.6 | -0.0 |
| Equal risk contribution | +0.01 (-0.01 to +0.02) | +0.01 (-0.01 to +0.02) | +0.01 | +0.01 | +0.7 | -0.0 |
| Minimum variance | -0.12 (-0.16 to -0.07) | -0.12 (-0.16 to -0.07) | -0.12 | -0.11 | +1.2 | -0.2 |
| Volatility target 14% | -0.01 (-0.06 to +0.04) | +0.07 (+0.04 to +0.09) | +0.08 | +0.10 | +2.2 | +0.3 |
| Drawdown control, 25% floor | -0.41 (-0.50 to -0.32) | +0.01 (-0.04 to +0.05) | -0.05 | -0.08 | +4.9 | +7.7 |
| Event-adjusted | -0.15 (-0.17 to -0.14) | -0.15 (-0.17 to -0.14) | -0.15 | -0.15 | +0.6 | -0.4 |
| Simple: 75%, yearly | -0.07 (-0.12 to -0.03) | +0.04 (+0.03 to +0.05) | +0.04 | +0.04 | +0.1 | +0.4 |
| Full Kelly | -0.34 (-0.44 to -0.25) | -0.31 (-0.40 to -0.22) | -0.33 | -0.34 | -8.9 | -3.0 |
| Half Kelly | -0.26 (-0.36 to -0.17) | -0.18 (-0.27 to -0.10) | -0.20 | -0.26 | -8.4 | +0.5 |
| Quarter Kelly | -0.29 (-0.39 to -0.19) | -0.01 (-0.08 to +0.07) | -0.03 | -0.20 | -7.7 | +1.0 |
| Bayesian Kelly | -0.09 (-0.16 to -0.02) | -0.08 (-0.14 to -0.01) | -0.08 | -0.09 | -2.4 | +0.4 |
| Bayesian half Kelly | -0.15 (-0.23 to -0.06) | +0.02 (-0.04 to +0.08) | +0.01 | -0.04 | -2.1 | +0.9 |
| Robust | -0.74 (-0.86 to -0.62) | +0.03 (-0.04 to +0.11) | -0.05 | -0.39 | -12.3 | +0.1 |
| Capped linear tilt | +0.06 (+0.03 to +0.08) | +0.06 (+0.03 to +0.08) | +0.06 | +0.06 | -0.6 | -0.6 |
| Forecast Kelly | -0.25 (-0.34 to -0.17) | -0.21 (-0.28 to -0.13) | -0.20 | -0.25 | -6.7 | +0.3 |
| Forecast Kelly x confidence | -0.33 (-0.42 to -0.25) | -0.27 (-0.35 to -0.19) | -0.27 | -0.33 | -6.7 | +0.1 |
| Forecast Kelly, shuffled | -1.15 (-1.23 to -1.06) | -1.10 (-1.18 to -1.02) | -1.10 | -1.15 | -8.5 | -1.6 |
| Oracle Kelly* | +2.39 (+2.30 to +2.48) | +2.45 (+2.36 to +2.53) | +2.40 | +2.39 | -0.5 | +5.4 |
| Oracle half Kelly* | +1.97 (+1.88 to +2.07) | +2.24 (+2.17 to +2.32) | +2.09 | +2.15 | +1.3 | +5.2 |

*Feasible* uses the exposure measured in the development markets, so it could have been fixed in advance. It gives the same answer as the after-the-fact version.

Share of the cut in the typical largest fall that equal weight at the same exposure also achieves:

| Rule | Cut in largest fall, points | Explained by holding less |
|---|---|---|
| Fixed 60% | 20 | 100% |
| Simple rule | 12 | 99% |
| Drawdown control | 29 | 83% |
| Volatility target | 12 | 81% |
| Bayesian half Kelly | 12 | all of it, and more: it gives some back by concentrating |

**What is left after exposure:** about 5 points for drawdown control and 2 for volatility targeting. At equal *volatility* the second almost vanishes (0.3) and the first stays (7.7).

The shuffled control does its job. The same forecast Kelly with forecasts assigned to the wrong names loses 1.10 points at the same exposure, so the
forecasts carried information worth about 0.9 points, and trading costs and concentration used up all of it.

## 4. The other seventeen markets

Growth against equal weight **at the same exposure**, points a year, 1,000 paths each. Bold: that cell's own 95% interval lies beyond the 0.25 margin. With about 180 cells,
a few bold ones near the margin are expected by chance.

| Market | Equal weight growth % | Half Kelly | Bayesian half | Robust | Equal risk | Vol. target | Drawdown ctrl | Simple | Linear tilt | Forecast Kelly | Oracle half* |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Everything at once | 4.9 | -0.18 | +0.02 | +0.03 | +0.01 | +0.07 | +0.01 | +0.04 | +0.06 | -0.21 | **+2.24** |
| Drift only | 4.9 | **-0.68** | -0.31 | **-0.46** | +0.01 | -0.02 | -0.11 | +0.00 | -0.24 | **-1.04** | +0.10 |
| No premium | 1.0 | **-0.47** | -0.07 | -0.22 | +0.09 | -0.02 | -0.16 | +0.01 | -0.28 | **-1.17** | +0.00 |
| Weak, drifting alpha | 5.3 | -0.15 | -0.09 | -0.15 | +0.01 | -0.03 | -0.15 | +0.07 | **+0.32** | **+0.49** | **+2.76** |
| Rare strong chances | 6.9 | **-0.54** | -0.33 | **-0.45** | -0.01 | -0.04 | -0.16 | +0.09 | **+0.44** | **+1.57** | **+3.16** |
| Alpha reverses at the start | 5.5 | **+0.86** | **+0.73** | **+0.61** | -0.02 | -0.01 | -0.07 | +0.12 | **+0.94** | **+2.15** | **+4.61** |
| Momentum | 5.4 | +0.14 | +0.14 | +0.05 | +0.03 | -0.02 | -0.01 | **+0.31** | +0.13 | -0.07 | **+1.89** |
| Mean reversion | 5.0 | **-1.34** | **-0.57** | **-0.79** | +0.00 | -0.01 | **-0.31** | -0.23 | +0.03 | -0.37 | **+1.49** |
| Volatility clusters | 5.3 | **-0.48** | -0.10 | -0.34 | +0.03 | +0.16 | -0.12 | +0.01 | -0.25 | **-0.99** | +0.23 |
| Volatility clusters and is paid for | 5.3 | **-0.61** | **-0.53** | -0.37 | -0.00 | **-0.35** | -0.19 | +0.01 | -0.23 | **-1.21** | +0.26 |
| Informative confidence | 5.0 | -0.21 | -0.09 | -0.19 | +0.02 | -0.01 | -0.08 | +0.03 | **+0.34** | **+0.53** | **+2.68** |
| Fat tails | 5.3 | **-0.66** | -0.35 | **-0.41** | +0.01 | -0.05 | -0.14 | +0.01 | -0.26 | **-1.14** | +0.09 |
| Permanent losses | 4.0 | **-0.74** | **-0.36** | **-0.44** | -0.01 | -0.01 | -0.21 | +0.01 | -0.30 | **-1.31** | +0.11 |
| Large gaps | 5.2 | **-0.69** | -0.33 | -0.36 | +0.00 | -0.01 | -0.12 | +0.01 | -0.26 | **-1.20** | +0.06 |
| Correlated crashes | 4.9 | **-0.58** | -0.32 | **-0.49** | +0.02 | -0.02 | -0.24 | +0.00 | -0.26 | **-1.21** | +0.06 |
| Bull and bear regimes | 5.0 | +0.09 | **+0.78** | +0.12 | +0.04 | **+1.64** | **+0.99** | +0.11 | -0.25 | **-0.50** | **+5.39** |
| Correlation rises | 3.4 | **-0.79** | -0.19 | **-0.44** | +0.00 | +0.01 | **-0.40** | +0.00 | -0.21 | **-0.83** | +0.14 |
| Premium falls | 2.4 | **-0.62** | -0.25 | **-0.44** | +0.07 | -0.02 | -0.17 | +0.03 | -0.22 | **-0.93** | +0.01 |

Count of declared verdicts in the seventeen (joint intervals):

| | Better | Equivalent | Inconclusive | Worse |
|---|---|---|---|---|
| H1 Half Kelly v. equal weight @ | 1 | 0 | 4 | 12 |
| H2 Full Kelly v. half Kelly | 0 | 13 | 3 | 1 |
| H3 Bayesian half Kelly v. equal weight @ | 2 | 2 | 11 | 2 |
| H4 Robust v. equal weight @ | 1 | 1 | 9 | 6 |
| H5 Equal risk contribution v. equal weight | 0 | 17 | 0 | 0 |
| H6 Volatility target v. equal weight @ | 1 | 15 | 0 | 1 |
| H7 Drawdown control v. equal weight @ | 1 | 9 | 7 | 0 |
| H8 Event-adjusted v. equal weight | 0 | 17 | 0 | 0 |
| H9 Capped linear tilt v. equal weight | 4 | 2 | 11 | 0 |
| H10 Forecast Kelly v. capped linear tilt | 2 | 1 | 6 | 8 |
| H11 Buy and hold v. equal weight | 1 | 1 | 13 | 2 |
| H12 Bayesian half Kelly v. simple rule | 2 | 0 | 11 | 4 |

What stands out:

1. **Kelly on past returns is worse in twelve of seventeen markets.** Its one win, where alpha reverses, is an artefact of a twenty-year horizon ([06](06_FAILURE_MODES_AND_SENSITIVITY.md) §2).
2. **Equal risk contribution is the same as equal weight everywhere.** It is harmless, and here it is also pointless. That could change for assets with very different volatility, such as stocks beside bonds, which this grid doesn't contain.
3. **Volatility targeting wins big in one market (+1.64, bull and bear regimes) and loses in one (-0.35, where high volatility is paid for).** The sign depends on a fact about markets that sizing can't settle.
4. **A capped tilt pays when forecasts are good and costs 0.2 to 0.3 points when there is nothing to forecast.** Trading explains about 0.19 of it.
5. **Drawdown control never let wealth fall by half, in any market.** It costs up to 0.4 points at the same exposure.
6. **Cash beat equal weight in two markets**: no premium, and a premium that falls to 1%. No rule spotted this in time to matter.
7. **Perfect knowledge is worth 2 points a year in the primary market and close to nothing without alpha.** There is little for sizing to find when names don't differ.

## 5. Risk, trading and time under water

Primary market. *Upside missed* is the growth given up against equal weight in the quarter of paths where equal weight did best, in points a year.

| Rule | Exposure % | Volatility % | Sharpe | Sortino | Worst-5% month, average % | Years in longest drawdown | Turnover a year | Cost bp | Upside missed, pts |
|---|---|---|---|---|---|---|---|---|---|
| Cash | 0 | 0.0 | 0.00 | 0.00 | 0.3 | 0.0 | 0.00 | 0.0 | 8.9 |
| Buy and hold | 100 | 21.7 | 0.18 | 0.26 | -13.3 | 9.0 | 0.05 | 0.2 | 0.2 |
| **Equal weight** | 100 | 19.1 | 0.20 | 0.29 | -11.9 | 8.6 | 0.86 | 4.3 | 0.0 |
| Fixed 60% | 60 | 11.5 | 0.20 | 0.29 | -7.0 | 6.9 | 0.53 | 2.7 | 3.1 |
| Hold, cap at 15% | 100 | 19.4 | 0.20 | 0.29 | -12.0 | 8.7 | 0.23 | 1.1 | -0.1 |
| No adding to losers | 100 | 19.2 | 0.20 | 0.29 | -11.9 | 8.6 | 0.81 | 4.0 | -0.0 |
| Inverse volatility | 100 | 18.9 | 0.20 | 0.29 | -11.7 | 8.6 | 0.86 | 4.3 | 0.1 |
| Equal risk contribution | 100 | 18.8 | 0.20 | 0.29 | -11.7 | 8.6 | 0.86 | 4.3 | 0.1 |
| Minimum variance | 100 | 18.6 | 0.19 | 0.28 | -11.5 | 8.6 | 1.04 | 5.2 | 0.6 |
| Volatility target 14% | 79 | 14.5 | 0.21 | 0.30 | -8.9 | 7.7 | 1.08 | 5.4 | 1.7 |
| Drawdown control, 25% floor | 53 | 11.1 | 0.15 | 0.23 | -7.4 | 8.6 | 0.93 | 4.6 | 3.0 |
| Event-adjusted | 100 | 18.7 | 0.19 | 0.28 | -11.7 | 8.7 | 4.78 | 23.9 | 0.3 |
| Simple: 75%, yearly | 75 | 14.5 | 0.20 | 0.29 | -8.9 | 7.7 | 0.21 | 1.1 | 1.8 |
| Full Kelly | 87 | 20.6 | 0.16 | 0.23 | -12.6 | 9.5 | 1.68 | 8.4 | 0.7 |
| Half Kelly | 79 | 18.7 | 0.15 | 0.22 | -11.5 | 9.3 | 1.40 | 7.0 | 1.0 |
| Quarter Kelly | 61 | 14.9 | 0.14 | 0.21 | -9.2 | 8.7 | 1.00 | 5.0 | 2.1 |
| Bayesian Kelly | 92 | 18.9 | 0.18 | 0.26 | -11.7 | 8.9 | 1.60 | 8.0 | 0.7 |
| Bayesian half Kelly | 70 | 14.5 | 0.16 | 0.24 | -9.1 | 8.3 | 1.18 | 5.9 | 2.0 |
| Robust | 37 | 11.0 | 0.10 | 0.15 | -7.0 | 7.7 | 0.77 | 3.9 | 3.9 |
| Capped linear tilt | 100 | 19.5 | 0.20 | 0.29 | -12.0 | 8.7 | 4.70 | 23.5 | -0.1 |
| Forecast Kelly | 84 | 19.0 | 0.18 | 0.27 | -11.5 | 8.8 | 11.96 | 59.8 | 1.4 |
| Forecast Kelly x confidence | 81 | 18.3 | 0.18 | 0.26 | -11.1 | 8.7 | 11.76 | 58.8 | 1.7 |
| Forecast Kelly, shuffled | 84 | 19.0 | 0.14 | 0.20 | -11.5 | 9.4 | 12.82 | 64.1 | 2.3 |
| Oracle Kelly* | 82 | 18.0 | 0.31 | 0.45 | -10.6 | 6.7 | 2.05 | 10.2 | -1.6 |
| Oracle half Kelly* | 62 | 13.2 | 0.32 | 0.47 | -7.7 | 5.5 | 1.59 | 7.9 | -0.1 |

- **Long waits are normal.** The longest stretch below an earlier peak averages seven to nine years for every invested rule. Drawdown control makes falls shallower, not shorter.
- **Recovery from the largest fall** was timed separately on 800 fresh paths (*post hoc*, `posthoc_recovery.json`; the grid's own "recovered" number only says whether the last day is a new peak, so it isn't used here):

| Rule | Years from peak to bottom, median | Recovered within the twenty years | Years back up, if recovered |
|---|---|---|---|
| Buy and hold | 3.4 | 51% | 3.0 |
| Equal weight | 3.3 | 58% | 2.9 |
| Simple: 75%, yearly | 2.7 | 65% | 2.7 |
| Volatility target | 2.9 | 64% | 2.5 |
| Fixed 60% | 2.3 | 68% | 2.3 |
| Drawdown control | 1.9 | 69% | **4.3** |
| Half Kelly | 3.5 | 53% | 3.2 |

  Drawdown control takes longest to climb back because it holds least at the bottom.
- **The Sharpe ratio can't rank these.** Equal weight, 60% and 75% equal weight all score 0.20 while their typical largest falls run from 33% to 53%.

## 6. Borrowing

Same market, 800 paths, borrowing allowed up to a limit at 1.5 points above the cash rate.

| Rule | Limit | Mean wealth | Median wealth | Ever halved | Typical largest fall |
|---|---|---|---|---|---|
| Equal weight | 1.0x | 4.7 | **2.65** | 18% | 53% |
| Equal weight | 2.0x | 11.2 | 1.33 | 61% | 84% |
| Equal weight | 3.0x | 22.2 | **0.24** | 84% | 95% |
| Full Kelly | 2.0x | 10.0 | 1.14 | 61% | 83% |
| Half Kelly | 2.0x | 8.9 | 1.57 | 36% | 72% |
| Bayesian half Kelly | 2.0x | 4.6 | 2.21 | 5% | 48% |
| Oracle Kelly* | 2.0x | 24.9 | 4.36 | 22% | 61% |

**Each step of leverage raises average wealth and, for every rule that must estimate, lowers the typical investor's.** At three times, equal weight averages 22 times the start and 57% of investors have been down by 90% at some point.

## 7. Trading costs

Growth against equal weight, points a year, 800 paths.

| Rule | 0 bp | 5 bp | 20 bp | 50 bp |
|---|---|---|---|---|
| Simple: 75%, yearly | -0.05 | -0.02 | +0.08 | +0.27 |
| Hold, cap at 15% | +0.02 | +0.05 | +0.15 | +0.34 |
| Volatility target | +0.09 | +0.08 | +0.05 | -0.02 |
| Capped linear tilt | +0.26 | +0.07 | -0.51 | -1.66 |
| Forecast Kelly | +0.36 | -0.19 | -1.86 | -5.20 |
| Half Kelly | -0.09 | -0.12 | -0.19 | -0.35 |

Rules that trade rarely improve in relative terms as costs rise. The gain from forecasts is gone between 5 and 20 basis points unless they change slowly.

## 8. Negative results and failed ideas, kept

- Scaling Kelly by stated confidence didn't help even where confidence was informative (+0.44 against equal weight, and +0.46 when confidence was ignored).
- Trimming for every earnings report cost 0.15 points and cut the largest fall by 0.6 points. At ordinary weights it isn't worth doing.
- Refusing to add to losers changed nothing measurable (+0.01).
- Minimum variance was slightly worse than equal weight (-0.12).
- The robust rule avoided ruin by mostly not investing, and had the lowest growth of any invested feasible rule apart from the shuffled control.

## 9. Limits

One generator with ten stocks and one common driver. Premium, volatility and alpha sizes are chosen, not estimated from Brian's markets. The primary market mixes many features at moderate
strength, and a different mix could move results near zero either way. No taxes. No investor who gives up at the bottom, which would favour the rules with smaller falls.
