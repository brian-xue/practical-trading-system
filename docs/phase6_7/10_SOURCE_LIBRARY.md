# 10 Annotated source library

Phase 6/7 research round, revision 2, 2026-12-29.

**Revision 2.** Revision 1 left 14 entries "not re-checked", read no fund letters and audited no
repositories, though the brief asked for all three. This revision re-checks those entries (all
retrieved 2026-12-29), adds four fund letters, two failure postmortems and an eight-repository
audit (section G), and lists what could not be reached (section H). It also corrects the Gao, Xing
and Zhang entry: the straddles are held *to* the announcement date, not sold before it.

**How to read this list.**
- **Status:** *checked* means the source page or abstract was opened in this round and the cited
  claim was compared with it; *checked (abstract)* means only the abstract or publisher page was
  read, so effect sizes from the paper's tables were not verified; *located* means the link was
  found by search in this round but the page was not read in full; *not re-checked* means it is cited from earlier project documents or
  general knowledge.
- **Evidence quality (0-3, Stage 2 scale):** 3 = peer-reviewed with replication or long
  out-of-sample record; 2 = peer-reviewed or rigorous data study without replication; 1 =
  practitioner analysis with data but no independent check; 0 = opinion, framework or story.
- **Bias notes:** conflicts of interest (the author sells the strategy), survivorship (only
  survivors studied or only successful writers read), publication bias (positive results get
  published), and story risk (a persuasive narrative without a performance record).

A framework source (Damodaran, Mauboussin, Marks) scores 0-1 on *evidence* even when it is
excellent, because it tells us how to think, not that a method makes money.

---

## A. Academic: options and retail behaviour

| Source | Date | Claim used | Quality | Status | Bias notes |
|---|---|---|---|---|---|
| de Silva, So and Smith, "Losing is Optional: Retail Option Trading and Expected Announcement Volatility", Review of Finance, doi 10.1093/rof/rfaf052 ([Stanford page](https://www.gsb.stanford.edu/faculty-research/publications/losing-optional-retail-option-trading-expected-announcement)) | 2025 (WP from 2022) | Retail investors buy options before earnings when implied volatility is highest and lose heavily, largely through spreads and overpaying for volatility | 2 | checked | Large broker-routed data; no conflict |
| Bryzgalova, Pavlova and Sikorskaya, "Retail Trading in Options and the Rise of the Big Three Wholesalers", Journal of Finance ([LBS repository](https://lbsresearch.london.edu/id/eprint/2827)) | 2023 | Retail prefers cheap short-dated options; effective weekly spreads around 12.6% | 2 | checked | Sample period 2019-2021 includes the meme episode |
| Gao, Xing and Zhang, "Anticipating Uncertainty: Straddles around Earnings Announcements", JFQA 53(6) ([Cambridge](https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/anticipating-uncertainty-straddles-around-earnings-announcements/7B34877AD5E06304BA3C55FBA3219FDD)) | 2018 | At-the-money straddles bought three days before earnings and held to the announcement date earned about 3.34% over the window, before costs (revision 1 said "sold just before the announcement"; corrected) | 2 | checked (abstract) | Mid-quote returns; our doc 07 shows spreads can erase this |
| Goyal and Saretto, "Cross-section of option returns and volatility", JFE 94(2) pp. 310-326 ([RePEc](https://ideas.repec.org/a/eee/jfinec/v94y2009i2p310-326.html)) | 2009 | Sorting on the gap between historical realized and at-the-money implied volatility, a long-short option portfolio earns economically significant monthly returns (the abstract gives no number) | 2-3 | checked (abstract) | Replicated in later work; costs large for small accounts |
| Cao and Han, "Cross section of option returns and idiosyncratic stock volatility", JFE 108(1) pp. 231-249, doi 10.1016/j.jfineco.2012.11.010 | 2013 | Delta-hedged option returns fall as idiosyncratic volatility rises; limits-to-arbitrage proxies account for about 40% of the effect | 2 | checked (abstract) | — |
| Boyer and Vorkink, "Stock Options as Lotteries", JF 69(4) pp. 1485-1527 | 2014 | Ex ante option skewness is negatively related to option returns; weekly effective spreads in their sample run 10-50% | 2 | checked (abstract) | — |
| Dubinsky, Johannes, Kaeck and Seeger, "Option Pricing of Earnings Announcement Risks", RFS 32(2) pp. 646-687, doi 10.1093/rfs/hhy060 | 2019 | Option prices embed sizable, time-varying earnings-announcement uncertainty, which predicts realized volatility | 2 | checked (abstract) | — |
| Cremers and Weinbaum, "Deviations from Put-Call Parity and Stock Return Predictability", JFQA | 2010 | JFQA 45(2) pp. 335-367. Stocks with relatively expensive calls outperform those with expensive puts by about 50 basis points a week; predictability declines over the sample | 2 | checked (abstract) | Effect decays; check before relying on it |
| Xing, Zhang and Zhao, "What Does the Individual Option Volatility Smirk Tell Us About Future Equity Returns?", JFQA | 2010 | JFQA 45(3) pp. 641-662. Stocks with the steepest smirk underperform by about 10.9% a year risk-adjusted, for at least six months | 2 | checked (abstract) | — |
| An, Ang, Bali and Cakici, "The Joint Cross Section of Stocks and Options", JF 69(5) pp. 2279-2337, doi 10.1111/jofi.12181 | 2014 | Changes in call and put implied volatility predict stock returns: about 1% a month between extreme deciles of call-IV changes, lasting up to six months | 2 | checked (abstract) | Monthly; likely partly arbitraged since publication |
| Israelov and Nielsen, "Covered Calls Uncovered", FAJ 71(6) pp. 44-57 ([AQR](https://www.aqr.com/Insights/Research/Journal-Article/Covered-Calls-Uncovered)) | 2015 | A covered call is long equity plus short volatility plus a short, poorly-timed market bet; most of its risk is equity, while the volatility premium is the return worth having | 2 | checked (earlier) | AQR sells volatility-premium strategies (conflict noted; analysis is decomposition, not performance claims) |
| Israelov, "Pathetic Protection: The Elusive Benefits of Protective Puts", Journal of Alternative Investments ([AQR](https://www.aqr.com/insights/research/white-papers/pathetic-protection-the-elusive-benefits-of-protective-puts)) | 2018-19 | Continuously held puts reduce drawdowns less per unit of cost than simply holding less equity | 2 | checked (earlier) | Same AQR conflict (it sells alternatives to put protection) |
| Bondarenko, Cboe PUT index studies ([Cboe](https://www.cboe.com/insights/posts/white-paper-shows-volatility-risk-premium-facilitated-higher-risk-adjusted-returns-for-put-index)) | 2016, 2019 | PUT index 1986-2018 had similar returns to the S&P 500 with about 9.95% vs 14.93% volatility | 2 | checked (earlier) | Cboe earns from option volume (strong conflict); index period favourable to put selling; no transaction costs at retail size |

## B. Academic: stocks, events and expectations

| Source | Date | Claim used | Quality | Status | Bias notes |
|---|---|---|---|---|---|
| Bessembinder, "Do Stocks Outperform Treasury Bills?", JFE 129(3), plus global follow-up | 2018 | Most stocks underperform T-bills over their lives; a small share creates nearly all wealth | 3 | checked (earlier) | Strongest argument against concentrated picking |
| Greenwood and Sammon, "The Disappearing Index Effect", JF 80(2) pp. 657-698, doi 10.1111/jofi.13410 | 2025 | S&P 500 addition effect fell from 7.4% (1990s) to under 1% in the last decade | 2-3 | checked | — |
| Cusatis, Miles and Woolridge, "Restructuring through spinoffs: The stock market evidence", JFE 33(3) pp. 293-311 ([RePEc](https://econpapers.repec.org/RePEc:eee:jfinec:v:33:y:1993:i:3:p:293-311)) | 1993 | Spin-offs, parents and their combinations earned positive abnormal returns for up to three years, but the abstract says these were limited to firms involved in takeover activity | 2 | checked (abstract, Penn State page) | Old sample; later studies mixed (see Lynge and Haargaard) |
| Lynge and Haargaard, CBS master's thesis on spin-off returns | 2023-05-15 | Recent US spin-off excess returns weaker and sensitive to method | 1 | checked (earlier) | Student thesis; not peer reviewed |
| McLean and Pontiff, "Does Academic Research Destroy Stock Return Predictability?", JF 71(1) pp. 5-32 ([RePEc](https://econpapers.repec.org/RePEc:bla:jfinan:v:71:y:2016:i:1:p:5-32)) | 2016 | Across 97 predictors, returns are about 26% lower out of sample and about 58% lower after publication (so roughly 74% and 42% remain) | 3 | checked (secondary: CFA Institute research digest, 2016) | Exploration Round 3 quoted "about 65% remains"; the paper's figures put it between 42% and 74% depending on the period |
| Cohen and Frazzini, "Economic Links and Predictable Returns", JF 63(4) | 2008 | Customer news predicts supplier returns with a lag | 2-3 | checked (earlier) | Effect smaller in recent data (not checked here) |
| Cooper, Gulen and Schill, "Asset Growth and the Cross-Section of Stock Returns", JF | 2008 | JF 63(4) pp. 1609-1651. Asset growth is a strong predictor of lower returns (the empirical side of capital-cycle thinking); the abstract gives no number | 3 | checked (abstract) | — |
| Ivković, Sialm and Weisbenner, "Portfolio Concentration and the Performance of Individual Investors", JFQA 43(3) | 2008 | Concentrated retail accounts outperformed diversified ones, mostly in local and non-index stocks | 2 | checked (earlier) | Single broker 1991-96; survivorship possible |
| Frazzini and Pedersen, "Embedded Leverage", Review of Asset Pricing Studies | 2022 | Instruments with embedded leverage (options, levered ETFs) are priced with low risk-adjusted returns because constrained investors bid them up | 2-3 | checked (earlier) | — |
| Kim, Muhn and Nikolaev, "Financial Statement Analysis with Large Language Models", arXiv 2407.17866 | v1 2024-07-25; **withdrawn** 2025-02-20 | Claimed LLMs beat analysts at predicting earnings direction; **withdrawn after a co-author found data and analysis inconsistencies** | 0 | checked | Cautionary: do not cite as evidence of LLM skill |

## C. Practitioner: valuation, expectations and judgement

| Source | Use | Quality | Status | Bias notes |
|---|---|---|---|---|
| Aswath Damodaran, NYU Stern data and implied equity risk premium pages ([home](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/home.htm), [implied ERP](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/histimpl.html)) | DCF practice, industry margins and multiples, discount rates. The implied-ERP page covers 1960-2025 (updated January 2026); 2025 implied premium 4.23% (free-cash-flow-to-equity basis) | 1 (data) / 0 (frameworks) | checked | Academic, no fund to sell; his own valuations are opinions |
| Mauboussin and Rappaport, *Expectations Investing*, revised edition (Columbia Business School Publishing) | Reverse DCF and price-implied expectations | 0 (framework) | checked (earlier, publication facts) | Authors' framework; no performance record |
| Mauboussin, Callahan and Majd, *The Base Rate Book* (Credit Suisse) | Base rates for sales growth by company size | 2 (data) | checked | Data study; base rates by decile, summed from 5-point bins |
| Mauboussin and Callahan, Consilient Observer series ([Morgan Stanley](https://prod-mssip.morganstanley.com/im/en-us/financial-advisor/insights/series/consilient-observer.html)) | Operating leverage, ROIC, probabilities and payoffs | 1 | located | Employer manages active funds |
| Howard Marks, Oaktree memos (e.g. "Taking the Temperature", [PDF](https://www.oaktreecapital.com/docs/default-source/memos/taking-the-temperature.pdf); ["Getting Lucky" 2014](https://www.oaktreecapital.com/docs/default-source/memos/2014-01-16-getting-lucky.pdf)) | Cycles, second-level thinking, risk as permanent loss | 0 | located | Strong record in credit, not equities; survivorship (we read him because he succeeded) |
| Edward Chancellor (ed.), *Capital Returns: Investing Through the Capital Cycle* (Marathon Asset Management, Palgrave, hardcover 2015-11-25) | Capital-cycle framework; Marathon reports 2002-2015 | 0-1 | checked (publisher page) | Fund manager's own letters, selected for the book |
| Berkshire Hathaway shareholder letters (2024 letter read in full, section G) | Business quality, capital allocation, avoiding leverage | 0 | checked | Extreme survivorship: the most successful investor in history |
| Joel Greenblatt, *You Can Be a Stock Market Genius* (1997; Touchstone paperback 1999-02-25) | Spin-offs, special situations | 0 | checked (publisher page) | Written at the peak of the spin-off effect; persuasive storytelling |

## D. Practitioner: options

| Source | Use | Quality | Status | Bias notes |
|---|---|---|---|---|
| Euan Sinclair, *Positional Option Trading* (Wiley, 2020-09-02) and *Volatility Trading* (2nd ed., ISBN 9781118347133) | Volatility risk premium, term structure, earnings as sources of edge; sizing; when not to trade | 1 | *Positional*: checked (publisher page); *Volatility Trading*: located | Professional trader; honest about edge sizes being small |
| Kris Abdelmessih, Moontower Substack ([moontower.substack.com](https://moontower.substack.com/p/presentation-to-mccombs-mbas-at-ut)) | Options intuition, "options as a way to price distributions", warnings on retail volatility selling | 1 | located (a 2025-10-09 post's body is behind a paywall) | Former professional market maker; sells education |
| Cboe research pages ([PUT index white paper](https://www.cboe.com/insights/posts/white-paper-shows-volatility-risk-premium-facilitated-higher-risk-adjusted-returns-for-put-index)) | Index benchmark histories | 1-2 | checked (earlier) | Strong conflict: exchange revenue rises with volume |
| Option Alpha | Retail strategy education, automation platform and bots; the site gives usage statistics, not performance claims | 0 | checked (home page) | Sells an automated platform; backtests are marketing |
| Quantpedia ([retail options summary](https://quantpedia.com/how-retail-losses-money-in-option-trading/)) | Paper summaries, strategy database | 1 (as index of papers) | located | Sells premium strategy access; summaries can overstate |
| Alpha Architect ([straddle summary](https://alphaarchitect.com/straddle-earnings-announcements-and-win/); [Pathetic Protection summary](https://alphaarchitect.com/pathetic-protection/)) | Readable summaries of academic papers | 1 | located | Fund manager (sells quant equity ETFs) |
| Robot Wealth and QuantStart | Implementation realism, backtest pitfalls (Robot Wealth stresses finding an edge first and avoiding overfitting) | 1 | checked (home pages: themes only) | Both sell courses or memberships |
| Flirting with Models (Newfound) | Trend and options overlays | 1 | not re-fetched this round (used in Strategic Review 2026-12-19) | Sells funds |

## E. Data and execution sources

| Source | Use | Status |
|---|---|---|
| ThetaData pricing pages | Paid option history (about $40-160 per month tiers) | checked (earlier) |
| DoltHub options dataset blog, 2024-09-27 | Free end-of-day option snapshots (coverage limits) | checked (earlier) |
| Alpaca options documentation (Level 3, data API) | Retail broker constraints and free indicative quotes | checked (earlier) |
| Yahoo Finance option chains | Free snapshot chains, no history | general knowledge |

## F. Case facts

| Source | Fact | Status |
|---|---|---|
| Fortune, 2017-02-02 (Chipotle Q4 2016) | Sales $3.9B (-13%), comps -4.8%, monthly -20%/-1.4%/+14.7%, EPS $0.55 vs $2.17 | checked |
| The Motley Fool, 2017-12-02 (Chipotle 2017 review) | Down about 19% YTD; norovirus at Sterling; guidance cut; Ells to step down | checked |
| Fortune, 2020-12-21; Al Jazeera, 2020-11-16; S&P DJI press releases | Tesla inclusion facts | checked |
| Bloomberg and Nasdaq, December 2025 | Cisco regains its 2000 record; low $10.32 on 2002-10-11; net income history | checked (earlier) |

## G. Fund letters, failure postmortems and repository audit (revision 2)

All retrieved 2026-12-29. Letters are written by survivors to keep clients; read them as story
risk, useful for how professionals describe mistakes and uncertainty, not as evidence of a method.

**Fund letters (read)**

| Letter | What it says that matters here |
|---|---|
| Berkshire Hathaway, 2024 shareholder letter (2025-02-22) | Mostly equities; Berkshire "will never prefer ownership of cash-equivalent assets over the ownership of good businesses". Admits mistakes and calls delaying their correction the "cardinal sin". No market timing |
| Howard Marks, Oaktree memo "On Bubble Watch" (2025-01-02) | S&P 500 forward P/E about 22, in the top decile historically; "higher starting valuations consistently lead to lower returns"; the largest seven stocks about a third of the index. Marks says he cannot say authoritatively whether it is a bubble |
| Pershing Square Holdings, 2024 annual report, chairman's letter (2025-03-14) | NAV +10.2% against the S&P 500's +25.0%; 8-12 core holdings; names an underestimated revenue decline at one holding as a mistake; no significant hedging; a rates-option position cost about 1.9%. About the first 100,000 of 120,000 characters were read |
| Fundsmith Equity Fund, 2024 annual letter (January 2025) | +8.9% against MSCI World +20.8% (sterling); five stocks made 45% of the S&P 500's return; turnover 3.2%; names several holdings as mistakes; says the timing of downturns is "difficult or impossible to predict" |

What they share: concentrated managers with long records lose to the index in some years by large
margins, name their mistakes, and do not time markets. That supports doc 05's kill criteria and
doc 11's warning that a thesis journal will look wrong for long stretches even if it is right.

**Failure postmortems (read)**

| Event | What happened | Lesson for us |
|---|---|---|
| OptionSellers.com, November 2018 (Early Retirement Now blog post, 2018-12-18; the Bloomberg account was behind a paywall) | About 290 clients and about $150M in naked short strangles on commodity futures options. A natural-gas spike around 2018-11-14 forced liquidation; clients lost more than their accounts and owed the broker | The short-volatility tail in doc 06 is real at retail scale; an uncapped short option can cost more than the account |
| Allianz Global Investors Structured Alpha (SEC press release 2022-84, 2022-05-17) | An options strategy sold to about 114 institutional investors. Managers altered risk reports (one stress loss of −42.15% shown as −4.15%) and smoothed losses; losses exceeded $5B in March 2020. A $675M civil penalty, more than $5B in restitution, guilty pleas and bars followed | Risk numbers on short-volatility products can be wrong, by error or fraud; we compute our own tails (doc 06 §3.5) and never trust a seller's |

**Open-source repository audit**

Read from each repository's GitHub page or the GitHub search API; stars and last-push dates as of
2026-12-29. None was installed or run.

| Repository | Licence | Stars | Last push | Use and limits for us |
|---|---|---|---|---|
| [lballabio/QuantLib](https://github.com/lballabio/QuantLib) | BSD-style (GitHub shows no SPDX id) | about 8,000 | 2026-12-29 | Reference pricing library; heavy for our needs |
| [vollib/py_vollib](https://github.com/vollib/py_vollib) | MIT | about 460 | 2026-05-29 | Fast implied volatility (Let's Be Rational); small and slow-moving (v1.0.7) |
| [polakowo/vectorbt](https://github.com/polakowo/vectorbt) | custom (GitHub shows no SPDX id) | about 10,400 | 2026-12-28 | Vectorised backtests; equities-first; check the licence before reuse |
| [ranaroussi/yfinance](https://github.com/ranaroussi/yfinance) | Apache-2.0 | about 26,300 | 2026-12-29 | The likely free option-chain source for E7-1; unofficial, can break when Yahoo changes |
| [QuantConnect/Lean](https://github.com/QuantConnect/Lean) | Apache-2.0 | about 23,200 | 2026-12-29 | Full engine with options modelling; large; its data is paid |
| OpenBB (GitHub organisation renamed during 2026; found by search) | Apache-2.0 (per README) | about 77,200 | 2026-11-29 | Now an "Open Data Platform"; which providers give free option data was not visible on the page |
| [goldspanlabs/optopsy](https://github.com/goldspanlabs/optopsy) (formerly michaelchu/optopsy) | AGPL-3.0 | about 1,560 | 2026-12-28 | Option-strategy backtester with 38 strategies and mid, bid-ask or liquidity slippage; needs bid-ask history (its data command needs a paid-provider key); AGPL limits reuse |
| [stefan-jansen/zipline-reloaded](https://github.com/stefan-jansen/zipline-reloaded) | Apache-2.0 | not shown | not shown | Maintenance only (bug and security fixes, release 3.05); equities, no options |

Conclusion: nothing here changes the plan. E7-1 needs only a snapshot collector (yfinance) and an
implied-volatility routine (py_vollib or our own `bs_implied_vol`); the option backtesters need paid
bid-ask history we do not have, and doc 07 already explains why mid-price backtests mislead.

## H. What could not be reached or was not re-checked

- Moontower's 2025 post and the Bloomberg account of OptionSellers.com: behind paywalls.
- Consilient Observer, Quantpedia, Alpha Architect and Flirting with Models: not re-fetched this
  round; the claims used from them are framing, not numbers.
- Sinclair's *Volatility Trading*: located by ISBN only.
- OpenBB's free option-data providers: not shown on the repository page.
- Pershing Square's annual report: the last fifth was not read.
- For every "checked (abstract)" paper, the effect sizes in the paper's own tables were not
  verified; numbers quoted are those the abstracts state.

## I. What this library does *not* cover

- Only four fund letters were read; they are selected by survivors and written to retain clients.
- The repository audit covers the eight most relevant projects, not the field. Free option-data
  notebooks found online mostly use mid prices and ignore spreads, the main source of retail
  losses here.
- Survivorship applies to the whole practitioner list: we read people who did well. The negative
  side is represented by the retail-losses papers (de Silva et al.; Bryzgalova et al.) and
  Bessembinder.
