# 01 Research report: what option prices tell a share investor

2027-01-01. This updates the options parts of the Phase 6-7 documents (06, 07 and 10). It does not
repeat their review of option-selling strategies, whose conclusions stand.

**How far sources were checked.** "●" means the source, or its abstract page, was opened and read in
this round by the author of this report. "○" means a research helper read it and the number has not
been read a second time. Document 06 lists links.

## 1. Summary by type of decision

| Decision | Do options help? | Strength | Simpler thing to beat |
|---|---|---|---|
| Size of an earnings move | **Yes** | Good: several independent samples | Average of the name's past moves |
| Chance of a large fall in one stock | **Yes, as a level** | One strong recent paper; a null check elsewhere | Base rate for stocks of similar volatility |
| Volatility over a week to a month | A little, as an addition | Good: many studies | HAR on realized volatility |
| Position size | Only through the first two | Inferred; no direct study found | Equal weights and a fixed cap |
| Portfolio risk | Hardly | Mostly negative | Realized volatility and shrinkage |
| Direction of the share price | **No**, for large stocks after costs | Good negative evidence | Doing nothing |
| Entry and exit | **No evidence** | Gap in the literature | A calendar reminder |

## 2. Implied against realized volatility

**Established [E].**
- ● 173 large stocks, 2001-2019, out of sample. Implied volatility alone was worse than HAR at every
  horizon (R² against HAR: -9.8% daily, -7.4% weekly, -2.8% monthly, -2.1% quarterly). Realized and
  implied features together did better than realized features alone at a week (+11.6% against +6.5%)
  and a month (+7.3% against +5.4%), and worse at a quarter (-0.6% against +1.9%) (Li and Tang 2021,
  working paper).
- ● On the S&P 500, 1990-2003, VIX held no wider information than good model forecasts already had
  (Becker, Clements and White 2007).
- ● For 29 Dow stocks one day ahead, adding many predictors, implied volatility among them, to a
  linear HAR cut error by only about 2% (Christensen, Siggaard and Veliyev, 2021 version).
- ● In older data, option forecasts over the option's life were more informative than past volatility
  for 85% of 149 stocks (Taylor, Yadav and Zhang 2010). They were compared with daily-return models,
  which are weaker than HAR.

**Interpretation [I].** Implied volatility is a supplement. Its clear advantage is knowing the
calendar: a model fitted to past prices can't see next week's report. That is the event use in
section 4. Our H-3 result (HAR loss ratio 0.73 against a naive forecast, p 0.11) gives no reason to
replace HAR.

## 3. Variance risk premium

**Established [E].**
- ● Index options used to have strongly negative returns. Over the past 15 years their risk-adjusted
  return has been indistinguishable from zero (Dew-Becker and Giglio 2025).
- ○ As a predictor of index returns out of sample the variance premium did badly (R² -8.9%) in the
  Goyal, Welch and Zafirov review.
- ○ Single stocks show a much smaller gap than the index (Driessen, Maenhout and Vilkov 2009).
- Our own D-0 forecast of three-month S&P 500 excess returns had an out-of-sample R² of +9.0% in
  discovery and -9.4% in the locked look, against a running average (Clark-West t -1.02). These are
  forecast errors compared with a benchmark. They are not gains or losses of money. *(Corrected
  2027-01-01: the first version called them a gain and a loss.)*

**Interpretation [I].** There is no case for new timing work. For us the premium is a nuisance: it
makes implied moves too high on average by an amount that changes over time, so an implied move has
to be calibrated before it is read as a forecast.

## 4. Option-implied earnings moves

This is the best-supported use.

**Established [E].**
- ● 4,288 S&P 500 announcements in the 2010s, using the two weekly expiries after each one. Event
  variance taken from the two expiries predicted announcement-day variance better than a one-week
  VIX-style number, which lost significance once both were included. The recovered crash chance
  predicted crashes. Recovered skewness had little power for actual skewness (Lazarus, Stanton and
  Walden, November 2026 draft).
- ● In the same sample the average recovered variance was 0.0033 and the realized one 0.0020 as rounded
  in the text, or 0.0018 from the 4.24% return SD in their Table 1. So implied *variance* was 1.65 to
  1.84 times realized. The square roots are 5.7% against 4.2-4.5%, a ratio of 1.28 to 1.36 [C]. That is
  a ratio of root-mean-square moves. It is not how high a typical implied move ran: the median recovered
  variance was 0.0021, or 4.6% as an SD. *(Corrected 2027-01-01: the first version said "about 28%
  high".)*
- **Their method is not ours.** They recover the whole distribution from at least eight strikes at two
  weekly expiries after the report. Our calculator uses at-the-money prices and a straight-line split of
  variance. Their results support the idea, not our numbers.
- ● 9,996 announcements, 2020-2025. Implied event variance was 1.70 times realized in 2021 but only
  1.06 to 1.14 times in the later holdout, depending on the day count. A pricing model given the implied variance removed 0.80 of the
  benchmark's option-pricing error, and one given the firm's past moves removed 0.42. Simply using
  the at-the-money volatility removed 0.82, so the gain is in the at-the-money price itself. The
  models were compared on 69% of the announcements (Alikhver 2026, one author, not refereed).
- ● 2,690 announcements with weekly options, 2014-2017. The average implied move was 5.72% and the
  average of the last four moves 5.07%. The gap between them sorted option returns, before costs.
  The median half-spread was 3.7% and the mean 7.4% (Milian 2023).
- ○ About 96% of earnings news comes outside trading hours, so a stop order does not cap the loss.

**What this means [I].**
1. The implied move and the past-move average hold different information, so use both.
2. The ratio of implied to realized event variance ran from about 1.7-1.8 in some samples to 1.06-1.14
   in a later one. A fixed haircut is unsafe. Show the raw number and the recent realized-to-implied ratio beside it.
3. Predictability is real but weak for a single event. In the Lazarus sample, the R² for one squared
   return was about 6.5% ●. Most of that is unavoidable noise: a move of known size still lands
   anywhere.

**Not found.** No clean published comparison of implied move, past-move average and their blend on
absolute error. No study of trimming positions by implied move.

## 5. Term structure

A hump in volatility around one date shows that the market expects news then. This is how the event
move is extracted. It also gives a cheap check on an unconfirmed report date [I]: if the hump sits
after a different expiry from the one expected, the date may be wrong.

We found no reliable evidence that the slope of a single stock's term structure tells a share
investor when to buy or sell. ○ Jones and Wang (2012) found it predicts option returns, not stock
returns.

## 6. Skew and downside risk

**As a return signal.**
- ● The ability of volatility spreads and skew to predict stock returns falls by at least two-thirds
  once stocks with high borrowing fees are left out (Muravyev, Pearson and Pollet 2025). Much of the
  signal was the cost of shorting, which someone who only buys shares can't collect.
- ○ Studies disagree on the sign: Conrad, Dittmar and Ghysels find one direction, while Xing, Zhang
  and Zhao and Stilger, Kostakis and Poon find the other.
- ● In 12.4 million firm-days from 2015 to 2026, the volatility smirk's link to next-month returns
  faded to insignificance in 2023-2026. **Evidence the other way:** the call-put volatility spread
  and a risk-neutral skewness measure stayed significant in all three periods (arXiv 2608.26115).
  The abstract reports no costs or borrow fees, which is the objection the previous paper raises.

**As a warning about large falls.**
- ● For S&P 500 members, monthly from 1996 to 2022, a bound computed from stock and index options
  matched crash frequencies well. Here a crash means the stock is at least 20% down **at the end** of
  the period. It doesn't count a stock that falls 30% and recovers by then, so the chance of touching
  -20% at some point is higher than these figures. For a 20% fall measured after one month: realized 2.1%, raw option
  probability 3.1%, bound 2.2%. After one year: 15.2%, 23.6% and 12.3%. It beat an elastic-net model
  built on 15 stock characteristics, past volatility among them, out of sample at each of the four
  horizons (Martin and Shi 2025).
- Two caveats. ● The bound was rejected as an exact forecast at three and six months. ○ We
  found no comparison against plain implied or realized volatility alone, which is the benchmark we
  care about.
- ● Machine-learning forecasts of five-day crashes from option data were fair in calm markets (AUC
  0.71, where 0.5 is a coin toss) and weak in 2020-2022 (0.56) (arXiv 2608.26115).

## 7. Market-implied against real-world probabilities

A raw option probability includes what investors pay for insurance, so it overstates bad outcomes:
23.6% against 15.2% in the example above. Methods that claim to recover the true probabilities from
prices alone have failed: ● the recovered S&P 500 probabilities did not fit later returns (Jackwerth
and Menner 2020).
Bounds rest on weaker assumptions, and ● tests reject the claim that the return bounds are tight
(Back, Crotty and Kazempour 2022).

● A 2025 draft reports that option-implied expected returns beat analyst price targets in S&P 500
stocks (Martin and co-authors). The out-of-sample gain is large against analysts (21%), about 5%
against CAPM and about 2% against factor models. But a version with estimated rather than assumed
coefficients did not beat CAPM or the factor models. The part we read gave no cost figures. This is
worth a second look once it is published, but it is not a basis for action.

Rule for our cards [I]: call the raw figure "the price of insurance", never "the market's
probability".

## 8. Volume, open interest and informed trading

**Established [E].**
- ● In tick data for 39 heavily traded stocks, option quotes adjusted to the stock and not the other
  way round. The authors found no economically significant price discovery in options (Muravyev,
  Pearson and Broussard 2013).
- ● The well-known put-call result used buyer-initiated opening trades. Its authors put the
  predictability down to non-public information (Pan and Poteshman 2006). Free feeds don't carry
  that split.
- ● The option-to-stock volume ratio separated stocks by 0.34% a week in older data, and its authors
  tie the effect to short-selling costs (Johnson and So 2012).
- ● One study finds that about a quarter of new information reaches option prices first (Patel and
  co-authors 2020). Another puts the options' share below 3% (Dong, working paper). This question is
  unsettled.
- ○ Across published anomalies, the average left after trading costs is close to zero (Chen and
  Velikov).
- ● A vendor's own test of dealer gamma on SPY found that its correlation with next-day volatility
  fell from -0.36 to -0.03 once VIX and at-the-money volatility were included (FlashAlpha).

**Interpretation [I].** "Unusual options activity" is the most advertised use and the least useful
to us.

## 9. Risk management and position size

- ● Scaling exposure by volatility did not reliably beat leaving it alone across 103 equity
  strategies, and versions that could be run in real time usually did worse (Cederburg and
  co-authors 2020).
- ○ Minimum-variance portfolios built with option data had 13.8% volatility against 13.9% with
  shrunken history (Kempf, Korn and Sassning 2015).
- ● For the S&P 500 over ten days, a 1% loss limit was breached 1.49% of the time with past data and
  1.22% once VIX was added (Schindelhauer and Zhou 2018). That matters more to a leveraged desk than
  to us.

**Our calculation [C on A], corrected 2027-01-01.** The first version of this table gave the blend the
best weights for each simulated world and rescaled every rule to the realised level afterwards. Nobody
can do either. The old table is kept in document 08 as a theoretical comparison. The rerun puts cent-rounded quotes with a
spread through the calculator's own steps, with its fixed 50/50 weights and its fallbacks. Budget: 1% of
the account per report. Ten holdings from 5% to 20%, which are never increased.

| Simulated world | Losses over budget: no change | Past reports only | **Calculator** | Same exposure, past reports only | Same exposure, flat cap |
|---|---|---|---|---|---|
| Options very informative | 5.00% | 2.94% | **2.20%** | 2.65% | 2.95% |
| Options weakly informative | 5.04% | 2.95% | **2.50%** | 2.71% | 3.00% |
| Options repeat past reports | 5.12% | 2.99% | **2.73%** | 2.71% | 2.97% |
| Options misleading | 5.10% | 2.97% | **2.84%** | 2.71% | 3.00% |

Read the last three columns together. The calculator always looks better than past reports alone, even
with misleading options, because its SD estimates run about 8% higher and so it holds less. At the same
exposure, options help only when they are informative, and hurt when they are not.

**Where the reduction comes from.** With very informative options: 61% from holding less, 16% from
trimming the largest positions, 9% from past moves, 15% from option prices. With misleading options the
last part is -6%. The simulation **assumes** how informative options are. It doesn't test it.

**How many reports would prove it.** The earlier "153 to 616 independent reports" was for one outcome
only: a better forecast score (t(4) log density), using the fitted weights, a one-sided 5% test, 80% power
and independent reports. It was not about losses. For the calculator's own rule:

| Outcome, calculator against past reports at the same exposure | Informative options | Weakly informative |
|---|---|---|
| Better forecast score | 170 (17 seasons of ten holdings) | 400 |
| Smaller losses beyond the budget | 1,250 | 2,660 |
| Fewer losses beyond the budget | 2,280 | 8,270 |

These count ten reports a season with a common shock. Nobody with a handful of holdings can confirm
this. The case rests on published evidence, and the local check is about data quality.

## 10. Can it help AI-assisted fundamental research?

**Yes, as a check on overconfidence [I].** A model or a person writing bull, base and bear cases
tends to give ranges that are too narrow. The implied range over the same horizon is an outside
view that costs nothing extra. If the written range is half as wide, the writer has to say why.

○ One 2025 paper (Chen, Li and Yang) found that analysts' scenario spreads held information beyond
option prices. That suggests the two are complements and that disagreement is worth a sentence of
explanation. It does not show that either side wins. The check should never push a case toward the
option price automatically, since that would throw away our own view.

## 11. What changed from the Phase 6-7 documents

| Earlier position | Now |
|---|---|
| E7-1 should archive implied move, volatility and skew daily for a year | One snapshot per report is enough for the only well-supported use |
| The option archive can test whether our disagreement with the market pays | It can't: the test has about 10-12% power for a 5-point return difference |
| Skew is one of the recorded fields | Drop it, except as an input to the deferred crash estimate |
| ThetaData Free is the main free candidate | MarketData.app Free fits better on paper, because its record is stamped 16:00 |
| A fixed volatility haircut is a fair benchmark | The premium moved too much between samples for a fixed number |
