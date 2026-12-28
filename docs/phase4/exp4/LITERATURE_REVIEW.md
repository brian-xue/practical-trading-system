# Experiment 4 literature review: capital deployment, DCA and cash-flow-aware portfolio management

Phase 4, Experiment 4 (P4.4). Written 2026-12-28 before any Experiment 4 simulation result was
looked at. Every source below was opened on 2026-12-28 unless marked otherwise. Where only an
abstract or a summary page could be read, the entry says so; numbers from those entries are the
abstract's own and were not checked against the full paper.

Evidence labels used throughout:

- **T** theoretical result (follows from stated assumptions);
- **E** empirical evidence from historical data, with its sample;
- **P** practitioner observation or backtest from a blog or firm, often one sample, often gross of costs;
- **H** untested hypothesis (ours or a source's).

## 1. The questions and the short answer from the literature

| Question | Literature's answer | Strength |
|---|---|---|
| Lump sum or deploy gradually? | Lump sum wins about two thirds of the time and on average by roughly the premium earned during the average delay; DCA wins in the worst cases | E (several markets, overlapping windows), T under IID |
| Is DCA mean-variance efficient? | No: a constant mix with the same average exposure dominates it for preferences over terminal wealth | T (Constantinides 1979; Hayley abstract) |
| Can loss aversion rescue DCA? | Mixed: Vanguard 2023 finds a loss-averse, conservative investor prefers a 3-month split by a hair; Leggio and Lien 2001 find loss aversion does not explain DCA | T + E, small margins |
| Wait for a dip? | Expected cost is large; even perfect hindsight dip-buying out of monthly savings trails plain DCA in most 40-year windows | E/P (Maggiulli 2019, Haghani and White 2017, AQR 2025 via Swedroe) |
| Buy dips with existing assets? | No risk-adjusted gain over buy-and-hold in long US samples | E (Estrada 2026, AQR 2025) |
| Value averaging? | Its higher IRR is largely a measurement artefact; it needs an outside cash fund | T + E (Hayley; Wikipedia summary) |
| Do investors lose return through timing? | Dollar-weighted returns trail time-weighted ones by about 1 pp/yr in fund flows, but part of the gap is a hindsight effect, not bad timing | E (Morningstar 2026, Dichev 2007, Hayley 2014) |
| Is future income a bond? | Usually more bond-like than stock-like, so young savers can hold more equity; fails if income is cointegrated with stocks or crashes with them | T (Cocco, Gomes and Maenhout 2005; Benzoni et al. 2007; Bodie, Merton and Samuelson 1992) + E (Guvenen et al. 2014) |
| Rebalancing via cash flows | Little direct literature; rebalancing studies find bands beat calendars on turnover per unit of tracking error and no reliable return gain | P/E (Daryanani 2008, Dimensional 2021) |

The gap that matters for us: almost all published comparisons are historical backtests on
overlapping windows of the US market, gross of costs, with a single deployment horizon and no
recurring income. Contribution-aware rebalancing and the interaction between income loss and
dip buying have almost no quantitative literature that we could find.

## 2. Lump sum versus dollar-cost averaging

### 2.1 Theory

- **Constantinides (1979)**, "A Note on the Suboptimality of Dollar-Cost Averaging as an
  Investment Policy", *Journal of Financial and Quantitative Analysis* 14(2), 443-450
  ([IDEAS record](https://ideas.repec.org/a/cup/jfinqa/v14y1979i02p443-450_00.html); only the
  abstract page could be read). **T.** The classic argument: a pre-committed schedule ignores
  information that arrives during the schedule, so a policy allowed to condition on that
  information weakly dominates it. The argument does not say that lump sum is optimal; it says a
  fixed DCA schedule is not.
- **Hayley, "Dollar Cost Averaging: The Role of Cognitive Error"** (City, University of London
  working paper; [CORE record](https://core.ac.uk/works/12263533), abstract only; the full text
  at City's repository was blocked to our fetcher). **T.** Claims DCA is suboptimal for *any*
  preferences over terminal wealth, because a constant-exposure alternative with the same mean
  exposure gives a better distribution; attributes its popularity to a misleading comparison
  (DCA against investing everything at the worst moment, not against an equivalent lower-risk
  allocation). This is the hypothesis our exposure-matched benchmark tests directly.
- **O'Brien and Piros (2022)**, "Dollar Cost Averaging vs Optimal Buy-and-Hold in a Model with
  Equity Momentum, Reversion, and Mispricing" (UConn working paper,
  [PDF](https://finance.business.uconn.edu/wp-content/uploads/sites/723/2022/08/DCAAugust2022.pdf)).
  **T.** Binomial three-year model with CRRA investors. Under a random walk, lump sum beats both
  naive and optimised DCA at every risk aversion (optimised DCA trails by 40 bp at b=4). With both
  short-term momentum *and* longer-term reversion, optimised DCA can beat lump sum by up to
  54 bp of certainty equivalent; naive DCA still loses for b<3, by over 100 bp at log utility.
  This is the clearest statement of what predictive structure DCA needs: neither momentum nor
  reversion alone is enough in their model. Whether real markets have it is left open.
- **Brennan, Li and Torous (2005)**, "Dollar Cost Averaging", *Review of Finance* 9(4), 509-535
  ([IDEAS](https://ideas.repec.org/a/oup/revfin/v9y2005i4p509-535..html), abstract only). **E/T.**
  Argue DCA may be a useful heuristic *for adding individual stocks* to an existing portfolio,
  given mean reversion in individual security prices. Relevance to us: it is a single-stock
  result that rests on predictability; it does not transfer to a diversified index under IID.

### 2.2 Empirical studies

- **Shtekhman, Tasopoulos and Wimmer (2012)**, "Dollar-cost averaging just means taking risk
  later", Vanguard research
  ([copy of the PDF](https://militarymoneymanual.com/wp-content/uploads/2021/08/Dollar-Cost-Averaging-Just-Means-Taking-Risk-Later-Vanguard.pdf);
  the Vanguard URL now serves a newer paper). **E.** US 1926-2011, UK 1976-2011, Australia
  1984-2011; rolling 10-year windows; uninvested cash earns T-bill or money-market rates.
  12-month DCA into 60/40: lump sum ahead in 67% (US), 67% (UK), 66% (Australia) of windows, by
  2.3%, 2.2% and 1.3% of ending value on average. Lump sum beat 36-month DCA in about 90% of US
  windows. DCA had fewer losing 12-month periods (17.6% vs 22.4% in the US). The paper itself
  says the DCA portfolio is simply more conservative during deployment and that paycheck DCA is a
  different problem. Limits: overlapping windows (few independent observations), no costs, index
  returns, one historical sample per country with high realised premia.
- **Finlay and Zorn (2023)**, "Cost averaging: Invest now or temporarily hold your cash?",
  Vanguard
  ([PDF](https://corporate.vanguard.com/content/dam/corp/research/pdf/cost_averaging_invest_now_or_temporarily_hold_your_cash.pdf)).
  **E + T.** MSCI World 1976-2022, three-month split as base case, one-year horizon, base case
  with 0% interest on cash. Lump sum ahead 68% of the time; median one-year lead 2.2% (100%
  equity), 1.8% (60/40), 1.2% (40/60); with cash interest the all-equity lead falls to 65% of
  windows. At the 5th percentile DCA is ahead ($85,906 vs $82,947 for 100% equity). Utility
  analysis: with risk aversion 6 and no loss aversion lump sum wins (certainty equivalent 1.0443 vs
  1.0421); with loss aversion 2.5 the same investor prefers DCA by 1.0102 vs 1.0100, a gap of
  0.02%; risk aversion 3 still prefers lump sum. The paper's own conclusion: having a plan matters
  more than LS versus CA; holding cash indefinitely is the larger mistake.
- **Early Retirement Now (Karsten Jeske, 2017)**, "How to invest a windfall: Lump Sum or Dollar
  Cost Averaging?"
  ([post](https://earlyretirementnow.com/2017/05/10/lump-sum-vs-dollar-cost-averaging/)). **P/E.**
  S&P 500 excess returns since 1871, DCA horizons 2-12 months. DCA's probability of beating lump
  sum is below 50% at every horizon and falls with length; DCA reduces risk but lags on return
  and Sharpe. Notes the variance arithmetic: with IID monthly returns a 12-month window lump sum
  has variance 2.0 Var(X) against 1.5 Var(X) for DCA. Pre-funding the DCA by borrowing restores
  the average return. No utility analysis; the high-CAPE question is answered only in a comment.
- **Kitces**, "Dollar Cost Averaging Versus Lump Sum: How DCA Investing Can Manage Risk But On
  Average Reduces Returns"
  ([post](https://www.kitces.com/blog/dollar-cost-averaging-versus-lump-sum-how-dca-investing-can-manage-risk-but-on-average-reduces-returns/);
  date not shown on the page). **P.** Twenty one-year S&P 500 windows: DCA won 5 of 20 (four bear
  years), averaged 1.40 pp lower return and 2.21 pp lower volatility. States plainly that over a
  12-month window DCA is on average a 50/50 mix of the target asset and cash; DCA from one risky
  asset into another adds little.

### 2.3 Methodological problems shared by the empirical studies

1. **Overlapping windows.** A 10-year window rolled monthly over 85 years gives about 8
   independent observations, not 1,000. Win rates like 67% have wide uncertainty that no study
   reports.
2. **One realised premium per country.** US 1926-2011 earned a high equity premium; the "two
   thirds" result is close to the probability that the premium over a few months is positive. In
   a world with a lower premium the win rate moves toward 50%. Our synthetic design varies the
   premium directly (zero and negative included), which the historical studies cannot do.
3. **The wrong comparison.** Comparing DCA with lump sum into the *same* target mixes two effects:
   less average exposure (less risk, less return) and the timing pattern. Hayley's point, and
   Kitces's "50/50 on average", say the first effect explains most of DCA's lower risk. Only a
   benchmark with the same average exposure can isolate timing. None of the Vanguard papers
   reports one.
4. **Costs and frictions are ignored.** For small accounts minimum commissions and whole shares can
   reverse rankings (Experiment 1). The literature studies $100,000 to $1,000,000 lump sums.
5. **Horizon effects.** One-year horizons (Vanguard 2023) make DCA's risk reduction look large
   because most of the year is the deployment window; 10-year horizons (Vanguard 2012) dilute it.

## 3. Waiting for a dip, buying drawdowns, and cash drag

- **Maggiulli (2019)**, "Even God Couldn't Beat Dollar-Cost Averaging", *Of Dollars And Data*
  ([post](https://ofdollarsanddata.com/even-god-couldnt-beat-dollar-cost-averaging/)). **P/E.**
  US real total returns, 40-year windows starting 1920-1979, $100 a month. A buyer who saves
  monthly and invests only at the exact bottom between two all-time highs (perfect hindsight)
  trails plain monthly investing in over 70% of windows; missing each bottom by two months makes
  it trail 97% of the time. The mechanism: cash sits out of the market for years waiting for a
  dip, and the next dip often occurs above the price at which the cash would first have been
  invested. This is our Question 2 mechanism in historical form.
- **Haghani and White (2017)**, "When (if Ever) Has it Paid to Wait for a Stock Market
  Correction?", Elm Partners ([post](https://elmwealth.com/?p=1053)). **E.** Shiller US data,
  starting points with CAPE more than one standard deviation above average. A 10% correction from
  the starting price came within three years in about 56% of cases; in the other 44% the average
  opportunity cost was about 30%; the mean cost of waiting was about 8% over three years (3-7% over
  one year, 12-23% over five). Important distinction they draw: a 10% peak-to-trough drop
  *somewhere* in three years happened 88% of the time, but that is not the same as the price
  falling 10% below today's price. Our Question 2 measures both.
- **AQR Portfolio Solutions Group (2025)**, "Hold the Dip", AQR Alternative Thinking
  ([page](https://www.aqr.com/insights/research/alternative-thinking/hold-the-dip); summary page
  only) and **Swedroe (2025)**, "Is Trend Following Better than 'Buy the Dip'?", Alpha Architect
  ([post](https://alphaarchitect.com/is-trend-following-better-than-buy-the-dip/)), which reports
  the paper's numbers. **E.** S&P 500 1965-2025, 196 dip-buying variants (5-20% dips, one week to
  one year, holding one month to five years, T-bills when out). Average Sharpe ratio 0.04 below
  equities; over 60% of variants underperform; from 1989 the gap widens to 0.27. Only 16 of 196
  variants have significant alpha. In the four >20% drawdowns since 2000 the average dip strategy
  lost 18.4%. Waiting for dips instead of investing cash as it arrived cost 18.7% of ending wealth
  on average. The authors' explanation: dip buying is value investing at a momentum horizon, so
  it fights short-term momentum. Numbers are gross of costs and from one market.
- **Estrada (2026)**, "Buy the Dip? Not So Fast", IESE working paper
  ([PDF](https://blog.iese.edu/jestrada/files/2026/06/BTD-USA.pdf)). **E.** Shiller data
  1871-2025. A 60/40 portfolio that moves 25% of its bonds into stocks after each monthly dip:
  9.2% vs 9.4% compound return for buy-and-hold stocks, lower volatility, Sharpe 0.113 vs 0.115.
  No risk-adjusted gain except a marginal one at 12% dips. The paper does not study DCA.
- **Asness, Ilmanen and Maloney (2017)**, "Market Timing: Sin a Little", *Journal of Investment
  Management* ([AQR page](https://www.aqr.com/library/journal-articles/market-timing-sin-a-little),
  summary only). **E.** Valuation timing is "directionally right but weak and disappointing
  out-of-sample"; adding momentum helps; only a modest amount of timing is advised.
- **Goyal and Welch (2008)**, "A Comprehensive Look at the Empirical Performance of Equity Premium
  Prediction", *Review of Financial Studies* 21(4), 1455-1508
  ([RePEc](https://econpapers.repec.org/RePEc:oup:rfinst:v:21:y:2008:i:4:p:1455-1508), abstract).
  **E.** Standard predictors performed poorly in and out of sample and would not have helped a
  real-time investor time the market. This bounds the "valuation-based deployment" family.
- **Masturzo (2017)**, "CAPE Fatigue", Research Affiliates
  ([PDF](https://www.researchaffiliates.com/content/dam/ra/publications/pdf/618-cape-fatigue-v4.pdf)).
  **E/P.** CAPE is a 10-year expected-return model, not a timing signal; it missed decade returns
  by more than 3 pp a year in many decades; blend models. For us: valuation signals, if real,
  have long horizons and low precision, which favours slow deployment rules (if any) over fast
  dip triggers.

What the dip literature does not settle: whether a *fixed-size tactical reserve* that is refilled
from income (not left idle) has a smaller cost than "wait for a dip" with all new money. That
policy keeps most money invested and only parks a slice. We found no study that measures it with
an exposure-matched benchmark. Hypothesis **H1**: its expected cost is roughly the reserve's
share times the premium, and its timing gain is near zero without predictability.

## 4. Value averaging

- **Edleson**, *Value Averaging* (book; Wiley edition 2006 per
  [Wikipedia](https://en.wikipedia.org/wiki/Value_averaging)). **P.** Invest whatever brings the
  account to a pre-set value path; buy more after falls, less (or sell) after rises.
- **Marshall (2000)**, "A Statistical Comparison of Value Averaging vs. Dollar Cost Averaging and
  Random Investment Techniques", *Journal of Financial and Strategic Decisions* 13(1), 87-99 (cited
  via Wikipedia; not opened). **E.** Reports higher IRRs for value averaging.
- **Hayley (2013)**, "Value Averaging and How Dynamic Strategies Bias the IRR and Modified IRR",
  SSRN 1606347 (cited via Wikipedia; the City repository copy was blocked). **T.** Value averaging
  invests more after low returns, so the IRR weights later (higher, mean-reverting by
  construction of the sample path) returns more heavily; the IRR rises without terminal wealth
  rising. It also needs a large side fund of cash, which drags returns.
- **Our reading.** Value averaging is not a separate policy family for us. With a finite budget it
  is a conditional deployment rule that needs external capital (Part 2 of the brief); with an
  infinite cash fund it borrows from the future. We implement its budget-constrained core as the
  drawdown-accelerated schedule and report MWR and terminal wealth side by side so the IRR bias is
  visible.

## 5. Recurring income, lifecycle investing and human capital

- **Cocco, Gomes and Maenhout (2005)**, "Consumption and Portfolio Choice over the Life Cycle",
  *Review of Financial Studies* 18(2), 491-533
  ([IDEAS](https://ideas.repec.org/a/oup/rfinst/v18y2005i2p491-533.html), abstract). **T.**
  Labour income substitutes for riskless assets, so the optimal equity share falls with age.
  Ignoring labour income is very costly; ignoring only its *risk* is about an order of magnitude
  cheaper, unless a disastrous income shock is possible.
- **Bodie, Merton and Samuelson (1992)**, "Labor supply flexibility and portfolio choice in a life
  cycle model", *Journal of Economic Dynamics and Control* 16(3-4), 427-449
  ([IDEAS](https://ideas.repec.org/a/eee/dyncon/v16y1992i3-4p427-449.html), abstract). **T.**
  Flexible labour supply raises the risk an investor can take; younger workers can hold more
  equity.
- **Benzoni, Collin-Dufresne and Goldstein (2007)**, "Portfolio Choice over the Life-Cycle when the
  Stock and Labor Markets Are Cointegrated", *Journal of Finance* 62(5), 2123-2167
  ([RePEc](https://econpapers.repec.org/RePEc:bla:jfinan:v:62:y:2007:i:5:p:2123-2167), abstract).
  **T.** If wages and dividends are cointegrated, a young worker's human capital is stock-like
  and the optimal stock position can be short; the bond-like view holds only near retirement.
  This is the main condition under which "income is a bond" fails.
- **Guvenen, Ozkan and Song (2014)**, "The Nature of Countercyclical Income Risk", *Journal of
  Political Economy* 122(3), 621-660 ([NBER w18035](https://www.nber.org/papers/w18035), abstract).
  **E.** US administrative data: the variance of individual income shocks does not rise in
  recessions, but their left skewness does; large falls become more likely. For Scenario D: the
  realistic stress is a higher probability of a large income loss during a market decline, not a
  general increase in pay volatility. Our income model uses exactly that form (a job-loss hazard
  that rises in drawdowns).
- **Kitces**, "Retirement Date Risk: How Sequence Of Returns Risk Impacts A Pre-Retirement
  Accumulator"
  ([post](https://www.kitces.com/blog/retirement-date-risk-how-sequence-of-returns-risk-impacts-a-pre-retirement-accumulator/)).
  **P/T.** In accumulation, returns late in the horizon matter most because the account is
  largest then; with a bad late decade a saver can be 34% short at the target date. In the final
  year growth adds about $75,000 against $3,600 of contributions in his example. This is the
  contribution-to-wealth ratio (our Question 5) seen from the risk side.

## 6. Rebalancing, and rebalancing with cash flows

- **Daryanani (2008)**, "Opportunistic Rebalancing: A New Paradigm for Wealth Managers", *Journal
  of Financial Planning*
  ([PDF](https://www.financialplanningassociation.org/sites/default/files/2020-05/9%20Opportunistic%20Rebalancing%20A%20New%20Paradigm%20for%20Wealth%20Managers.pdf)).
  **P/E.** Daily data 1992-2004, five asset classes, overlapping sub-periods. Look often, trade
  rarely: 20% relative bands with frequent looks gave about 55 bp/yr of volatility-adjusted benefit
  over no rebalancing, 22 bp more than annual 20% bands. A shuffle test that keeps moments but
  breaks ordering removes the frequent-look advantage, so the gain came from serial correlation in
  that sample, not from rebalancing itself. Benefits were negative in strong trends. Single
  13-year sample; author employed by a vendor of rebalancing tools. **Does not study cash flows.**
- **Hong (2021)**, "Finding Your Balance: Tradeoffs and Decisions in Portfolio Rebalancing",
  Dimensional
  ([page](https://www.dimensional.com/fr-en/insights/finding-your-balance-tradeoffs-and-decisions-in-portfolio-rebalancing)).
  **E.** US 60/40 1979-2019: quarterly rebalancing has about twice the turnover of annual and less
  than half the tracking deviation; bands are more efficient than calendars (less turnover for the
  same tracking error); no reliable evidence that rebalancing choices raise expected return. Does
  not study cash flows.
- **Kitces**, "Optimal opportunistic rebalancing: frequency vs tolerance bands"
  ([post](https://www.kitces.com/blog/best-opportunistic-rebalancing-frequency-time-horizons-vs-tolerance-band-thresholds/)).
  **P.** Summarises Vanguard's finding of no material risk or return difference between monthly and
  annual rebalancing of 60/40 since 1926, and Daryanani's bands. Does not study cash flows.
- **Experiment 1 of this project** (docs/phase4/exp1). **Synthetic E.** Weekly full rebalancing is
  the default up to about 10 bp of one-way cost; monthly or cost-scaled partial rebalancing wins
  above about 13 bp; bands, asymmetry and hysteresis were rejected in our setting.
- **Gap.** We found no quantitative study of *contribution-only* or *contribution-first*
  rebalancing, the share of drift contributions can absorb, or when contributions become too small
  relative to wealth. Practitioner advice ("direct new money to the underweight asset") is common,
  but unmeasured. Hypothesis **H2**: contribution-only rebalancing keeps tracking error low while
  annual contributions exceed roughly the annual drift in dollar terms, about
  `W * sigma_rel * sqrt(1/12)` per month, and stops working once the account is several times
  larger than annual contributions. Section 9 of MATH_FOUNDATIONS derives the feasibility bound.

## 7. Behaviour: regret, abandonment and the measurement of investor returns

- **Morningstar (2026)**, "Mind the Gap 2026"
  ([page](https://www.morningstar.com/en-us/business/insights/research/mind-the-gap)). **E.** Ten
  years to 2025: the average dollar in US funds and ETFs earned 8.7% a year against 9.9% total
  return, a gap of about 1.2 pp; US stock funds about 0.5 pp; allocation funds captured 92% of total
  return. Method: dollar-weighted IRR of pooled monthly flows. Morningstar itself says this is not a
  proxy for an individual's return and that some of the gap comes from sensible practices like DCA.
- **Dichev (2007)**, "What Are Stock Investors' Actual Historical Returns? Evidence from
  Dollar-Weighted Returns", *American Economic Review* 97(1), 386-401
  ([IDEAS](https://ideas.repec.org/a/aea/aecrev/v97y2007i1p386-401.html), abstract). **E.**
  Investor (dollar-weighted) returns are systematically below buy-and-hold returns in nearly all
  major markets.
- **Hayley (2014)**, "Hindsight Effects in Dollar-Weighted Returns", *Journal of Financial and
  Quantitative Analysis* 49(1), 249-269
  ([Cambridge](https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/hindsight-effects-in-dollarweighted-returns/4CD3BA8ED6F2806F262C8CB06EB13066),
  abstract). **E/T.** Dollar-weighted returns are biased down whenever flows respond to past
  returns, even with no timing skill; for mainstream US equities most of the gap is this hindsight
  effect, not bad timing. For us: MWR is not an evaluation metric for a deployment policy, because
  the policy itself sets the flows into the risky asset. We report it, but decide on terminal
  wealth.
- **Barber and Odean (2000)**, "Trading Is Hazardous to Your Wealth", *Journal of Finance* 55(2),
  773-806 ([IDEAS](https://ideas.repec.org/a/bla/jfinan/v55y2000i2p773-806.html)). **E.** 66,465
  households 1991-1996: the most active traders earned 11.4% a year against 17.9% for the market.
  For us: a deployment rule that requires frequent discretionary action has a behavioural cost the
  simulation cannot capture.
- **Thaler and Benartzi (2004)**, "Save More Tomorrow", *Journal of Political Economy* 112(S1),
  164-187 ([IDEAS](https://ideas.repec.org/a/ucp/jpolec/v112y2004is1ps164-s187.html)). **E.**
  Pre-committing future raises to saving lifted average contribution rates from 3.5% to 13.6% in
  40 months. The size of contributions dominates almost any deployment choice we will measure.
- **Leggio and Lien (2001)**, "Does loss aversion explain dollar-cost averaging?", *Financial
  Services Review* 10, 117-127
  ([page](https://openjournals.libs.uga.edu/fsr/article/view/3946)). **T/E.** Loss aversion does
  not explain DCA's use. Contrast with Vanguard 2023, where loss aversion of 2.5 flips a
  conservative investor to DCA by 0.02%. Both are consistent with "DCA is a regret-management tool
  whose utility gain, where it exists, is tiny".

## 8. Time-weighted and money-weighted returns

TWR chains sub-period returns between flows and measures the policy's exposure-weighted return
per unit invested; MWR (IRR) solves for the constant rate that maps all flows to the end value and
measures the investor's dollar experience. Three consequences for Experiment 4:

1. A policy that delays deployment lowers TWR only through cash days, but can raise or lower MWR
   depending on which way prices moved while it waited (Hayley 2014).
2. MWR can be undefined (all flows of one sign) or non-unique (several sign changes, e.g. with
   withdrawals); our engine flags both (`xirr` status 1 and 2).
3. Neither is the decision metric. For identical external flows, terminal wealth (and its log)
   ranks policies correctly; TWR and MWR are reported to show *why*.

## 9. Disagreements, and when published conclusions reverse

| Claim | Holds when | Reverses or weakens when |
|---|---|---|
| Lump sum beats DCA two thirds of the time | the premium over the deployment window is positive with probability about 2/3 | premium near zero or negative (win rate to 50% or below); high cash yield relative to the premium (Vanguard 2023: 68% to 65% with interest) |
| DCA lowers risk | measured against lump sum into the same target | measured against a constant lower exposure with the same mean (Hayley): the risk reduction is mostly exposure |
| Waiting for dips is costly | positive drift, no predictability | strong mean reversion or a known valuation signal; O'Brien-Piros need momentum *and* reversion |
| Dip-buying has no risk-adjusted edge | broad index, long samples | single stocks with reversion (Brennan et al.); the AQR summary shows a small positive average alpha but mostly insignificant |
| Income is a bond | income weakly correlated with stocks | cointegration (Benzoni et al.), countercyclical left-skewed job loss (Guvenen et al.), sector-specific employment |
| Contributions can rebalance | contributions large relative to drift | late accumulation, low contribution rates, high asset dispersion |
| Investors lose 1 pp/yr through timing | dollar-weighted gap read as skill | the gap is partly a hindsight artefact (Hayley 2014) |

Selection bias notes: the practitioner backtests (ODD, ERN, Kitces, Elm, AQR, Estrada) all use the
US market, the best-performing large market of the twentieth century; this inflates the cost of
waiting relative to a world with a lower premium. The Vanguard studies add the UK, Australia and
MSCI World, but those samples overlap in time and share the post-1980 boom. Bond studies inherit a
40-year fall in yields. None of this reverses the sign of the IID result, which is a theorem; it
changes the size.

## 10. What we take into Experiment 4

1. **Primary benchmark for any deployment rule is an exposure-matched passive path**, not lump sum
   alone; lump sum is the secondary (practical default) benchmark. This follows Hayley and the
   Kitces "50/50 on average" point, and Experiment 3's lesson that timing claims need exposure
   matching.
2. **Vary the premium, the cash rate and predictability directly**, including zero and negative
   premia and a high cash yield, because the historical win rates are mostly a statement about one
   realised premium.
3. **Measure dip waiting against today's price**, not against the subsequent peak (Elm's
   distinction), and report the never-arrives case separately.
4. **Model income loss as a rise in job-loss probability during drawdowns** (Guvenen et al.),
   with an emergency fund that is outside the investment account.
5. **Treat MWR as descriptive**, decide on terminal wealth (log and level) with identical flows.
6. **Contribution-aware rebalancing has no quantitative literature**: this is the part of the
   experiment most likely to add new practical information.

Expected results stated before simulation (to be checked in the reports):

- E1: under IID with a positive premium, every scheduled or conditional deployment rule lowers mean
  terminal wealth by about premium x average delay, and lowers risk by about the exposure it
  forgoes; against an exposure-matched path, the timing component is about zero.
- E2: waiting for a 10% dip from today's price costs more than 2% of a lump sum over five years
  at a 5% premium and 18% volatility.
- E3: with recurring income, accelerating deployment after declines out of a parked reserve does
  not beat investing on arrival without predictability.
- E4: contribution-only rebalancing removes most selling while annual contributions are at least
  10-20% of wealth and loses control of tracking error below a few percent.
