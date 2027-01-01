# 02 What the literature and practitioners say about position sizing

**The evidence favours simple rules, held steady.** Most methods that need expected returns lose their edge
outside the sample they were built on. The methods that survive best either need no return forecast, or cut the
forecast so hard that they end up near a simple rule. The clearest practical warnings are about betting too much,
trading too much and holding too few names.

About 45 sources were opened for this report. Figures below appear only where I read them at the source, in an
abstract or in a digest of the paper; "abstract" marks the cases where I saw no more than that. Sources that I
couldn't confirm are listed at the end. Phase 3's review (`docs/phase3/M3_LITERATURE_REVIEW_2026-12-23.md`) already
covers DeMiguel-Garlappi-Uppal, Kan-Zhou 2007, MacLean-Thorp-Ziemba and the first vol-targeting papers, so they are
only connected here.

**Evidence classes:** M = mathematical result, H = historical test, X = experiment or survey with people or models,
P = practitioner view, V = written by someone selling the method.

## 1. Kelly and its relatives

| Topic | Class | Finding | What it means here |
|---|---|---|---|
| Kelly and fractional Kelly, simulated betting (Ziemba's account of MacLean-Ziemba) | M | 14% edge, 700 bets, start 1,000. Full Kelly: median 17,269, worst 18. Half: median 8,043, worst 145. Chance of keeping more than half: 91.6% against 99%. Twice Kelly has zero growth | Even with a *known* large edge, full Kelly can lose 98% |
| Shrinking the bet (Baker and McHale 2013, abstract) | M, H | With estimated probabilities the bet should be smaller; tennis betting data favour it | Fractional Kelly as a repair for estimation |
| Partial Kelly as shrinkage (Wyner 2012) | M | Full Kelly on a mean shrunk toward cash equals partial Kelly on the sample mean. The best fraction falls as names are added | Rederived in [03](03_MATHEMATICS.md) §2 |
| Risk-constrained Kelly (Busseti, Ryu, Boyd 2016) | M | Adds a limit "chance of falling below 70% must be under 10%". Example: full Kelly grows 6.2% per bet with a 40% chance of the fall; constrained 4.3-4.7% with 7-10%; fractional Kelly at the same risk about 3.5% | Better than plain fractional Kelly **when the distribution is known** |
| Sports betting tests (Uhrín et al. 2021) | H | Full Kelly was ruined in 100% of basketball and football runs. Tuned fractional Kelly was never ruined. The distributionally robust version was the safest and ended with the least wealth | Closest thing to a fair test with real forecasts. Full Kelly fails |
| People with a known edge (Haghani and Dewey 2016) | X | A coin known to land heads 60% of the time: 28% went bust, 21% reached the cap. Two thirds bet on tails at some point | Sizing errors by people are large even with no uncertainty |
| Rolling Kelly on 42 European stocks, 2007-2018 | H | 15.0% a year against 12.4% for equal weight, costs left out. Results swing with the window: 8.7% at three years, 15.0% at two | Shows window-picking more than skill |
| Carver (blog, 2018) | P | With a Sharpe ratio of 0.5 measured over ten years, someone wanting 75% confidence of not over-betting should act as if it were 0.29. "Using more than full Kelly is dangerous, insane, and wrong" | Same order as our best multiplier |

*Bayesian Kelly.* A recent paper on Bayesian portfolio rules (arXiv 2602.21173) reports a net Sharpe ratio of 1.25
against 0.96 for the plug-in rule over 1973-2023, with less turnover (6.0 against 9.5) and smaller drawdown. This is evidence for
shrinkage **given strong stock characteristics as inputs**, which this project has not validated.

## 2. Optimised portfolios against 1/N

- Equal weight beat or matched the optimisers in DeMiguel, Garlappi and Uppal (2009): covered in Phase 3.
- **Counter-evidence:** Kirby and Ostdiek (2012, abstract) say part of that came from the research design. Two
  low-turnover rules, one using volatility only and one using reward-to-risk, beat 1/N after costs.
- **Why 1/N holds up:** Yuan and Zhou (2024, abstract) show that it becomes *optimal* as names are added, in a one-factor
  market with diversifiable own-risk. Mixing 1/N with estimated rules helps when there are few assets. With many, it helps only
  if the forecasts behind them are profitable.
- **Robust optimisation leads back to 1/N.** Pflug, Pichler and Wozabal (2012): as doubt about the distribution grows, the best worst-case
  portfolio *is* 1/N. In their example of seven indices it was reached at a modest level of doubt.
  Garlappi, Uppal and Wang (2007, abstract): ambiguity aversion amounts to shrinking toward minimum variance, and it did better out of sample on eight country indices.
- **Regularisation is the whole story for characteristic-based portfolios.** Lamoureux and Zhang (2021): gains vanished after 1999, and
  the version without shrinkage lost 41% *a month* in investor-utility terms.

## 3. Risk-based methods

| Method | Supporting evidence | Evidence against |
|---|---|---|
| Inverse volatility, equal risk contribution | Needs no return forecast. Its volatility lies between minimum variance and equal weight (Bruder and Roncalli) | It is the best mix only if all Sharpe ratios and all correlations are equal |
| Risk parity with leverage | Sharpe 0.42 against 0.41 for 60/40 before costs, 1926-2010 | After borrowing costs 0.31, after trading costs **0.25**, against 0.40 for 60/40 (Anderson, Bianchi, Goldberg 2012). A 2022 press comparison found four of five public risk parity funds behind a constant mix, by 2.9 to 13 points |
| Volatility targeting | US equities 1927-2017: Sharpe 0.40 to 0.48-0.51, and smaller losses in both tails (Harvey et al. 2018) | 103 strategies: Sharpe up in 53, down in 50. Combinations an investor could have run in real time did worse in 58 of 103 (Cederburg et al. 2020). After costs, gains outside the market factor are about zero, and for the market they appear only when sentiment is high (Barroso and Detzel 2021, abstract). A 2024 multi-factor version reports gains after costs (DeMiguel et al., abstract) |
| Drawdown rule: risky holding proportional to the distance above a floor | Optimal for an investor who must never fall below the floor (Grossman and Zhou 1993, abstract) | The guarantee needs continuous trading. Gaps break it. Phase 4 measured breaches |

Volatility itself *can* be forecast: Carver puts the monthly predictability of volatility near 0.6 (R²) and that of average returns
near 0.01. That is the reason risk-based methods are on firmer ground than return-based ones.

## 4. Concentration, conviction and who has skill

**Against concentration**
- Since 1926 most US stocks did worse than one-month Treasury bills over their life; 4% of them made the whole net gain (Bessembinder 2018).
- The median stock trails the market by 7.9% over ten years. For the recent top fifth of winners the median is -17.8% (Petajisto 2023).
- Long-run shortfall risk keeps falling beyond 100 stocks (Domian, Louton, Racine 2007, abstract).
- Concentrated managers don't show higher alpha (Acadian's review).

**For conviction**
- Managers' largest active bets earned 2.8-4.5% a year more, 1983-2018, while all their ideas together earned about zero (Anton, Cohen, Polk).
- Concentrated households with large balances made better trades, 1991-1996, yet with more total risk and lower Sharpe ratios (Ivković, Sialm, Weisbenner, abstract).
- Vendors report that sizing adds value: +2.0% a year (Alpha Theory's own clients) and a median +0.33% a year with 57.5% of managers positive (Novus, 1,178 managers). **V**: selected clients, and no evidence that the same managers repeat it.

**About the person doing the sizing**
- Large institutions buy with skill and *sell worse than random* (Akepanidtaworn et al.). Attention goes to buying.
- The most active households earned 11.4% a year net, the least active 18.5%, 1991-1996. They were almost 1.5 times as likely to buy more of a loser than of a winner (Barber and Odean).
- **Working in an industry does not help.** Norwegian investors put about 11% of their portfolio in stocks of their own industry and earned no extra return; some tests were negative (Døskeland and Hvide 2011).

The last point matters for Brian's networking knowledge: knowing the technology is not evidence of knowing what the price already holds. It has to be shown.

## 5. Limits, portfolio heat and trading rules

- **Fixed-fractional with heat limits.** The Turtle rules risked about 2% of equity per unit, at most 4 units in one market, 6 in closely related ones, 12 in one direction, and cut size by 20% after a 10% loss. The lasting idea is the *cap on related positions*. The figures have no claim to be optimal.
- **No best size exists without a best forecast.** Scholz (2012) finds no generally optimal size in trading-rule tests; smaller fractions were usually best after risk.
- **Correlations rise in falling markets**, not in rising ones (Longin and Solnik 2001, abstract). Diversification is weakest when needed.
- **Rebalancing.** A "diversification return" doesn't raise expected wealth unless prices revert (Chambers and Zdanowicz 2014, abstract). Phase 4 Experiment 1 covers bands and partial trades.
- **VaR and ES.** Limits stated as a probability depend on the tail model. Part 1 showed this for our own calculator: a 5% quantile held across shapes, and the 1-in-1,000 loss ranged from 1.7 to 5.4 budgets.

## 6. Events

- **Federal Reserve days:** the rise before announcements "essentially disappeared after 2015" (Kurov, Wolfe, Gilbert 2021, abstract).
- **Scheduled macro news:** announcement days earned 11.4 basis points against 1.1 on other days, 1958-2009 (Savor and Wilson 2013, abstract). Cutting exposure before all of them would have given up most of the premium.
- **Drug approval rejections:** companies under $10B lost about 25% on average (Alvarez & Marsal 2025). A cap on size is the only protection, since the outcome is nearly binary.
- **Earnings:** covered in Phase 7.

I found no good study of sizing around product launches or litigation for individual investors. Treat these as binary events with unknown odds.

## 7. Failure outside the original sample

| Study | Result |
|---|---|
| McLean and Pontiff (97 predictors, digest) | Returns 26% lower out of sample, 58% lower after publication |
| Goyal, Welch, Zafirov 2024 (46 market-timing variables) | More than a third of the newer ones are no longer significant even in sample; about half the rest fail out of sample |
| Cederburg et al. 2020 | Volatility management: see §3 |
| Lamoureux and Zhang 2021 | Gains gone after 1999 |
| Federal Reserve drift | Gone after 2015 |

If a 60%-strength effect remains after publication in the good case, sizing on full historical strength is a planned overbet of about 1.7 times.

## 8. Confidence, from people and from AI

- **Executives:** 80% intervals held the outcome 36% of the time, in over 13,000 forecasts (Ben-David, Graham, Harvey).
- **Analysts' bull and bear cases:** 6,029 company-quarters, 2007-2010. A wider spread does predict a larger *error*, so the width carries information about risk. Base cases were 6.2% too optimistic on average, and the absolute error was 40% (Joos, Piotroski, Srinivasan 2016). **Use scenario width for risk, and don't use the base case as an expected return.**
- **AI return forecasts** extrapolate recent returns and lean optimistic. Their 80% ranges were better calibrated than those of surveyed people, and too pessimistic about outliers (Chen et al. 2024).
- **AI probability forecasts:** a 300-question prediction-market test found that only one of five models beat simply quoting the base rate, and answers given with 90% or more confidence were right 31-70% of the time. Another benchmark finds the best models close to, and still behind, expert forecasters, with the gap closing.
- **AI models make the same mistakes.** Over 350 models, when two are wrong on one leaderboard they give the same wrong answer 60% of the time, and better models agree more. Debate among models sometimes lowers accuracy, with right answers changed to match peers.
- **Many published AI trading studies are weak:** of 80 reviewed, about 60% kept a proper time split, counted costs, or controlled for survivors (each about 60%). Look-ahead is a "pervasive risk".

## 9. What an individual can use

| Keep | Needs | Why |
|---|---|---|
| A fixed share of total exposure | A preference | No estimation |
| Equal weight, or equal weight moved a little by known volatility | Nothing, or prices | Worst-case optimal among names |
| Caps per name and per shared driver | A judgement of what is shared | Protects against the errors that hurt most |
| Low turnover | Patience | The best-documented effect in household data |
| Small, capped tilts on *validated* forecasts | A track record | The only defensible form of conviction |

| Leave | Why |
|---|---|
| Full Kelly on estimated inputs, in any form | Fails in theory, betting data and simulation |
| Mean-variance on past average returns | The mean isn't measurable in a useful time |
| Levered risk parity | Needs cheap borrowing, and costs remove the gain |
| Sizing by stated confidence | Confidence isn't calibrated, in people or models |

## Not confirmed, and not used

Chopra and Ziemba's well-known ratios of the cost of errors in means, variances and covariances (only described second-hand); Bessembinder's "42.6%";
the share of stocks suffering a lasting 70% fall in JPMorgan's 2024 study; FDA drift figures from a thesis.

## Sources

Kelly: Busseti, Ryu, Boyd arXiv 1603.06183 · Baker, McHale, *Decision Analysis* 10(3) 2013 · Wyner, *Partial Kelly portfolios*, Wharton 2012 · Ziemba on Samuelson, LSE eprints 119002 · Uhrín, Šourek, Hubáček, Železný arXiv 2107.08827 · Haghani, Dewey arXiv 1701.01427 · "Practical implementation of the Kelly criterion", *Frontiers in Applied Mathematics and Statistics* 2020, 577050 · Carver, qoppac.blogspot.com, June 2018 · arXiv 2602.21173.
Optimisation: Kirby, Ostdiek *JFQA* 47(2) 2012 · Yuan, Zhou *JFQA* 2024 · Kan, Wang, Zhou *Management Science* 68(3) 2022 · Pflug, Pichler, Wozabal *JBF* 2012 · Garlappi, Uppal, Wang *RFS* 20(1) 2007 · Lamoureux, Zhang arXiv 2104.12975.
Risk-based: Bruder, Roncalli MPRA 37749 · Anderson, Bianchi, Goldberg *FAJ* 2012 · Harvey et al. *JPM* 2018 · Cederburg et al. *JFE* 138(1) 2020 · Barroso, Detzel *JFE* 140(3) 2021 · DeMiguel, Martín-Utrera, Uppal *JF* 79(6) 2024 · Grossman, Zhou *Mathematical Finance* 3(3) 1993 · Advisor Perspectives/Bloomberg, September 2022.
Concentration and behaviour: Bessembinder *JFE* 129(3) 2018 · Petajisto 2023 · Domian, Louton, Racine *Financial Review* 42(4) 2007 · Acadian, "Concentrated portfolio managers" · Anton, Cohen, Polk, "Best Ideas" · Akepanidtaworn et al. NBER w29076 · Ivković, Sialm, Weisbenner NBER w10675 · Barber, Odean, "The courage of misguided convictions" and related household work · Døskeland, Hvide *JF* 66(3) 2011 · Alpha Theory blog.
Rules, limits, events: Scholz CPQF WP 31 2012 · Turtle rules summary, ryanoconnellfinance.com · Longin, Solnik *JF* 56(2) 2001 · Chambers, Zdanowicz 2014 · Kurov, Wolfe, Gilbert *FRL* 2021 · Savor, Wilson *JFQA* 48(2) 2013 · Alvarez & Marsal 2025.
Decay: McLean, Pontiff (CFA digest) · Goyal, Welch, Zafirov *RFS* 37(11) 2024.
Confidence and AI: Ben-David, Graham, Harvey NBER w16215 · Joos, Piotroski, Srinivasan *JFE* 121(3) 2016 · Chen, Green, Gulen, Zhou arXiv 2409.11540 · "Correlated errors in large language models" arXiv 2506.07962 · KalshiBench arXiv 2512.16030 · ForecastBench · arXiv 2507.04562 · debate study arXiv 2509.05396 · trading-agent review arXiv 2605.19337.
