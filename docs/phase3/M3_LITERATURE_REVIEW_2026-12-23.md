# M3 literature and practitioner review: sizing under estimation error

Date: 2026-12-23. Scope: Part 6 of the 2026-12-23 brief. This is a focused review for the
M3 experiment design, not a survey. It changes experiments and acceptance criteria. It
does not add implementation scope.

Labels: **[V]** read at the source (page or abstract fetched this session); **[S]** read
through a secondary summary (named); **[T]** title and bibliographic data verified only,
content from prior knowledge, so treat as unverified. No number below is used as an
input to a decision rule.

## 1. Summary of what changed in the design

1. **Sizing cannot rescue a weak forecast, and plug-in sizing actively hurts.** DeMiguel,
   Garlappi and Uppal, Kan and Zhou, Baker and McHale, and Carver all point the same way:
   estimated-mean inputs are the dominant error. E2 and E3 now state what would
   invalidate a sizing method (never beating equal weight or fixed fractional sizing;
   design amendment §5), and a method that loses to equal weight under realistic
   noise counts as a successful negative result, not a tuning problem.
2. **Volatility targeting is not a free lunch.** Harvey et al. (Man) find gains mainly in
   equities and credit and mainly from the leverage effect. Cederburg et al. find the
   Moreira and Muir alphas mostly do not survive out of sample. Our synthetic DGP has no
   leverage effect unless we add one, so a vol-targeting win in our harness would be
   circular. The amendment adds a DGP switch (volatility that rises after losses) and
   requires any vol-scaling result to be reported with and without it.
3. **Accuracy is not value.** Leitch and Tanner show conventional error measures are only
   weakly related to profit. The harness reports forecast error, selection precision and
   net growth separately, and the amendment forbids treating IC or Brier improvement as
   evidence of tradable value.
4. **Selection on noisy estimates needs a multiple-testing view.** Harvey, Liu and Zhu
   and the deflated Sharpe ratio motivate measuring false-discovery rates and winner's
   curse directly (selection grid, design amendment §2 and §4.3).
5. **Scenario budgets depend on scenario quality.** Breuer et al. show that scenario
   choice drives the answer, and Longin and Solnik show correlations rise in bear markets.
   M3.1 reports scenario losses but the amendment treats them as reporting tools until a
   joint-scenario set is justified; standalone shocks under independence are not used to
   argue diversification.
6. **Costs are lower for patient institutional traders than academic estimates suggest,
   but our costs are a retail/small-size model.** Frazzini, Israel and Moskowitz do not
   license lowering our cost assumptions.

## 2. Sources

### 2.1 Estimation error and naive diversification

**DeMiguel, Garlappi and Uppal (2009), "Optimal Versus Naive Diversification: How
Inefficient is the 1/N Portfolio Strategy?", Review of Financial Studies 22(5):1915–1953 [V].**
- Assumptions: mean-variance investor; 14 models; 7 empirical datasets; rolling sample
  estimation.
- Evidence: none of the 14 models consistently beats 1/N out of sample on Sharpe ratio,
  certainty-equivalent return or turnover. Their calibration needs roughly 3,000 months
  of data for a 25-asset sample-based portfolio to beat 1/N, about 6,000 for 50 assets.
- Limitations: rolling windows of 60–120 months; no use of informative priors or
  factor structure; later work (e.g. Kan and Zhou combinations) does beat 1/N in some
  settings.
- Strongest counterargument: 1/N is itself a strong prior that happens to fit datasets
  where expected returns are roughly proportional to risk; in settings with genuine
  cross-sectional alpha, it leaves value on the table.
- Implication: equal weight is a required baseline in every experiment, and "loses to 1/N
  under realistic noise" is a valid and expected outcome for estimate-driven sizing.

**Kan and Zhou (2007), "Optimal Portfolio Choice with Parameter Uncertainty", JFQA 42(3):621–656 [V].**
- Assumptions: i.i.d. normal returns, known form, estimated mean and covariance.
- Evidence: analytical expected out-of-sample loss of the plug-in rule; the plug-in
  two-fund (cash + sample tangency) rule is never optimal under estimation risk; adding
  the sample minimum-variance portfolio as a third fund helps.
- Limitations: normality, stationarity, mean-variance utility.
- Counterargument: the optimal combination coefficients themselves need estimates.
- Implication: supports the shrinkage direction in §3 of the design; motivates testing
  mean-free rules (inverse volatility, equal weight) against mean-based ones.

**Chopra and Ziemba (1993), "The Effect of Errors in Means, Variances, and Covariances
on Optimal Portfolio Choice", Journal of Portfolio Management 19(2) [T].**
- Commonly cited result that errors in means matter roughly an order of magnitude more
  than errors in variances, which in turn matter more than covariance errors, at
  moderate risk tolerance. The exact ratios were not verified here, so they are not
  quoted in the design.
- Implication (qualitative only): the experiment grid varies mean-estimate noise first.

### 2.2 Kelly and fractional Kelly under parameter uncertainty

**MacLean, Thorp and Ziemba, "Good and bad properties of the Kelly criterion" [V].**
- Assumptions: repeated favourable bets; known or estimated parameters.
- Evidence: Kelly maximises long-run growth; betting twice Kelly gives zero growth;
  overbetting is far more costly than underbetting; fractional Kelly is a blend of Kelly
  and cash and matches power utility only for lognormal assets (half Kelly ↔ relative
  risk aversion 2); Kelly wagers can be very large and drawdowns deep; errors in means
  dominate.
- Limitations: much of the favourable evidence is for bets with known odds.
- Counterargument (from the same paper): in the short run Kelly can lose much of wealth
  with non-trivial probability; growth-optimality is asymptotic.
- Implication: any Kelly-like rule in M3.2 is evaluated on drawdown and short-horizon
  loss probability as well as growth, and the "2× Kelly = zero growth" fact is a
  software sanity check (E3 invariant).

**Baker and McHale (2013), "Optimal Betting Under Parameter Uncertainty: Improving the
Kelly Criterion", Decision Analysis 10(3):189–199 [V, abstract].**
- Evidence: shrinking the Kelly bet improves out-of-sample growth when the edge is
  estimated, in simulation and tennis betting data.
- Limitations: binary bets with a sample-estimated probability; the optimal shrinkage
  depends on unknowns.
- Counterargument: if the probability estimate comes from a well-calibrated market, the
  shrinkage gain is small.
- Implication: matches our §3 result that the multiplier should depend on the ratio of
  standard error to edge, not a fixed "half".

**Carver, "Kelly versus Classical portfolio theory, and the two kinds of uncertainty
premium", qoppac.blogspot.com, 8 June 2018 [V].**
- Assumptions: Sharpe-ratio sampling distribution from Lo (2002); SR 0.5, 10% vol,
  10 years monthly data.
- Evidence: median Kelly leverage 5 (risk 50%); the 25th-percentile SR (~0.29) implies
  risk ~29%; half Kelly corresponds to roughly the 22nd percentile of the SR estimate.
  Rule: take min(Kelly at a conservative SR, a maximum risk the investor can stomach).
- Limitations: normal returns; one strategy; the confidence level is a free choice.
- Counterargument: Carver himself calls half Kelly "a bit of a cop-out" but uses a
  practical risk ceiling anyway, which dominates in most realistic cases.
- Implication: in our long-only, no-leverage setting the cap usually binds first, so
  E3 must check whether a Kelly-like rule ever differs from "cap or zero" in practice.

**MOONTOWER (Kris Abdelmessih), "Bet Sizing Is Not Intuitive", 26 Sep 2022 [V].**
- Evidence: Haghani and Dewey's coin experiment: a 60% coin, 61 participants; 28% went
  bust, 30% bet everything at some point, 21% reached the cap; Kelly here is 20%.
- Limitations: known odds, which is the opposite of our problem.
- Counterargument: underbetting is also costly; this is not a direct argument for
  fractional Kelly.
- Implication: behavioural overbetting is real; the harness keeps hard caps independent
  of any estimate.

**Busseti, Ryu and Boyd (2016), "Risk-Constrained Kelly Gambling", arXiv 1603.06183 [V].**
- Evidence: a convex bound on drawdown probability; in simulations the risk-constrained
  rule beats simple fractional Kelly at the same drawdown risk.
- Limitations: known return distribution.
- Implication: a candidate for later M3 work, not this round. Recorded so it is not
  reinvented.

**Samuelson (1979), "Why We Should Not Make Mean Log of Wealth Big Though Years to Act
Are Long", Journal of Banking & Finance 3(4):305–307 [T].**
- The classic argument against Kelly as a universal objective: maximising expected log
  is right only for log utility; long horizons do not make it optimal for other
  preferences.
- Implication: growth rate is one metric among several; the amendment does not rank
  policies on growth alone.

### 2.3 Volatility targeting and volatility-managed portfolios

**Moreira and Muir (2017), "Volatility-Managed Portfolios", Journal of Finance
72(4):1611–1644 [V, abstract].**
- Evidence: scaling factor exposure inversely to recent variance produces large alphas
  and higher Sharpe ratios across equity factors and currency carry; volatility changes
  are not matched by proportional changes in expected return.
- Limitations: spanning-regression alphas assume the unmanaged factor can be combined
  ex post; leverage needed at low volatility.
- Strongest counterargument: Cederburg et al. below.

**Cederburg, O'Doherty, Wang and Yan (2020), "On the performance of volatility-managed
portfolios", Journal of Financial Economics 138(1):95–117 [S: Alpha Architect, Swedroe, 17 Jun 2021].**
- Evidence: across 103 strategies, managed beats unmanaged in 53; only 8 consistently;
  the spanning-regression alphas are not implementable in real time; out-of-sample
  certainty-equivalent and Sharpe are generally lower; structural instability.
- Implication: volatility scaling is tested as a hypothesis with an explicit
  "no improvement" outcome, never assumed beneficial.

**Harvey, Hoyle, Korgaonkar, Rattray, Sargaison and Van Hemert (2018), "The Impact of
Volatility Targeting", Man Group / Journal of Portfolio Management [V].**
- Evidence: 60+ assets since 1926; Sharpe improves for equities and credit, negligible
  for bonds, FX and commodities; the left tail is reduced for all; mechanisms are
  volatility clustering and the leverage effect (volatility rises after falls).
- Limitations: practitioner study with an interest in the result; uses leverage.
- Counterargument: if volatility does not rise after losses, the Sharpe gain largely
  disappears and only the tail benefit remains.
- Implication: our DGP needs a leverage-effect switch; without it, vol targeting should
  show tail reduction and near-zero Sharpe change, and that is the pass condition.

### 2.4 Risk parity and risk budgeting

**Asness, Frazzini and Pedersen (2012), "Leverage Aversion and Risk Parity", Financial
Analysts Journal 68(1):47–59 [V].**
- Evidence: levered risk parity earned alpha over 1926–2010 (about 1.8% a year over
  1973–2010 before financing); explanation is leverage aversion making low-risk assets
  relatively attractive.
- Limitations: needs cheap leverage and a decent bond Sharpe ratio; written by
  practitioners who sell risk parity.
- Counterargument: much of the historical result rides on a 40-year bond bull market.
- Implication: our configuration forbids leverage, so the risk-parity mechanism is not
  available. Inverse volatility within a long-only sleeve is a diversification
  heuristic, not a source of return.

**Research Affiliates (Arnott, Beck, Kalesnik, West, 2016), "How Can 'Smart Beta' Go
Horribly Wrong?" [V].**
- Evidence: a large share of historical factor returns came from rising valuations
  (e.g. low volatility 0.82% vs 1.65% attributable to valuation change; gross
  profitability 4.54% of which 4.15% from valuation); factor histories average 14–17
  years.
- Limitation: valuation attribution method is debated (AQR has disputed it).
- Implication: the "historical alpha then zero or negative" environments (e06, e07) are
  realistic and must be part of every comparison.

### 2.5 Calibration, proper scoring and value

**Gneiting and Raftery (2007), "Strictly Proper Scoring Rules, Prediction, and
Estimation", JASA 102(477):359–378 [T].**
- Only strictly proper scores reward honest probabilities. Brier and log scores are
  proper; calibration and sharpness are separate properties.
- Implication: E4 measures calibration slope and Brier score separately; sizing must
  respond to measured calibration, not stated confidence (design §3.2).

**Leitch and Tanner (1991), "Economic Forecast Evaluation: Profits Versus the
Conventional Error Measures", American Economic Review 81(3):580–590 [V, abstract].**
- Evidence: conventional error statistics are only weakly related to forecast profits;
  firms pay for forecasts that look no better than naive models by RMSE.
- Limitation: one interest-rate setting.
- Implication: our "useful forecast ≠ positive expected value ≠ worth trading" ladder is
  supported; the harness separates forecast metrics from net growth.

### 2.6 False discovery and selection

**Harvey, Liu and Zhu (2016), "... and the Cross-Section of Expected Returns", Review of
Financial Studies 29(1):5–68 [V, abstract].**
- Evidence: hundreds of factors tested; a new factor should clear a t-ratio above about
  3.0; most claimed findings are likely false.
- Implication: the selection grid reports false-positive rates and precision as the
  number of candidates grows; a threshold that looks fine with 5 candidates fails with
  50.

**Bailey and López de Prado (2014), "The Deflated Sharpe Ratio", Journal of Portfolio
Management 40(5):94–107 [T].**
- Adjusts a Sharpe ratio for the number of trials and non-normality.
- Implication: used later when we report historical or forward Sharpe ratios; not
  needed in synthetic runs where the truth is known.

### 2.7 Trading costs and dynamic trading

**Frazzini, Israel and Moskowitz (2018), "Trading Costs", working paper [S: Alpha
Architect, 14 Aug 2018].**
- Evidence: $1.7 trillion of live trades, 1998–2016, 21 markets; average market impact
  just under 9 bp; academic TAQ-based estimates are an order of magnitude higher.
- Limitations: one large patient liquidity-providing manager; the authors are the firm.
- Counterargument: small accounts trading at market do not get these costs.
- Implication: keep our existing cost model; vary costs 0–25 bp in experiments rather
  than adopting the low figure.

**Gârleanu and Pedersen (2013), "Dynamic Trading with Predictable Returns and
Transaction Costs", Journal of Finance 68(6):2309–2340 [V, abstract].**
- Evidence: optimal policy trades partway toward an aim portfolio and leans toward
  expected future targets; slower signals get more weight.
- Implication: our no-trade band and periodic rebalance are crude versions of "trade
  partially". A later experiment can compare partial trading with banded full trading;
  not in this round.

### 2.8 Drawdown control and tail dependence

**Grossman and Zhou (1993), "Optimal Investment Strategies for Controlling Drawdowns",
Mathematical Finance 3(3):241–276 [V, abstract].**
- Evidence: with a floor at a fixed fraction of peak wealth, the optimal risky holding is
  proportional to the surplus over the floor; risk falls near the floor and tends to fall
  at new highs.
- Limitation: continuous trading, known parameters; later work shows it is not always
  optimal.
- Implication: drawdown-sensitive objectives behave like cutting risk after losses, the
  same procyclicality as vol targeting. E10 treats a drawdown-floor rule as a comparison
  policy for later rounds, not this one.

**Longin and Solnik (2001), "Extreme Correlation of International Equity Markets",
Journal of Finance 56(2):649–676 [V, abstract].**
- Evidence: correlation rises in bear markets but not in bull markets; normality rejected
  for the negative tail.
- Implication: correlation misspecification (E5) must include crash-state correlation
  higher than calm-state correlation; standalone scenario losses must not be combined
  under an independence assumption.

**Breuer, Jandačka, Rheinberger and Summer (2009), "How to find plausible, severe, and
useful stress scenarios", International Journal of Central Banking 5(3) [V, abstract].**
- Evidence: defines plausibility via the risk-factor distribution and searches for the
  worst loss inside it; shows partial stress (only some factors moved) needs the
  unstressed factors set to their conditional expectation.
- Implication: M3.1's single-asset and driver scenarios set every other asset to a
  declared zero shock. When assets are correlated, that is not the conditional
  expectation, so those scenarios understate joint losses. A joint scenario has no
  default unless one is declared, and an asset without a shock makes it incomplete,
  which is the safer behaviour. This limitation is recorded in the M3.1 documentation.

### 2.9 Market timing

**Asness, Ilmanen and Maloney (2015), "Market Timing: Sin a Little", AQR / Institutional
Investor [V, AQR perspective, 11 Nov 2015].**
- Evidence: value and momentum timing signals add something to market timing, but
  timing one or two asset classes is very hard.
- Implication: the "time-varying premium" environment (e05) is the right place to test
  whether exposure scaling helps; the expected answer is "a little at best".

## 3. Arguments against our current assumptions

| Assumption | Strongest argument against | Source | Effect on M3 |
|---|---|---|---|
| Kelly-based sizing is a sensible reference | Log utility is not everyone's objective; growth-optimality is asymptotic; with estimated edges, plug-in Kelly overbets | Samuelson 1979; MacLean, Thorp, Ziemba; Baker & McHale | Kelly-like rules ranked on drawdown and short-horizon loss, not growth alone; cap usually binds |
| Volatility targeting improves risk-adjusted returns | Gains are asset-specific and largely vanish out of sample | Cederburg et al. 2020; Harvey et al. 2018 | Leverage-effect switch in DGP; pass = tail reduction, no Sharpe claim |
| Scenario-loss budgeting controls risk | Scenario choice drives the answer; correlations jump in crashes; a scenario is not a bound | Breuer et al. 2009; Longin & Solnik 2001 | M3.1 reporting only; scenario budgets need joint scenarios before use in sizing |
| A cash hurdle protects against noise | Too high a hurdle forgoes the market premium; IC = 0 still allows premium capture | DeMiguel et al. 2009 (1/N strong); environment e02 | E10 measures opportunity cost of cash explicitly vs buy and hold and EW |
| Sophisticated sizing compensates for weak forecasts | Estimation error in means dominates; 1/N hard to beat | DeMiguel et al.; Kan & Zhou; Chopra & Ziemba | E3 pass condition includes "no better than EW" as a valid outcome |
| Forecast accuracy creates tradable value | Error metrics weakly linked to profit; costs, prices already reflect consensus | Leitch & Tanner 1991; Frazzini et al. | Separate forecast, selection and net-growth metrics; no IC-to-value inference |

## 4. What this review did not cover

No systematic search; no non-English sources; QuantStart's Kelly material was searched
for but not located in this session; Rob Carver's book-length treatment (Systematic
Trading, Leveraged Trading) was not reread. Several items are [T] only and their numbers
are not used.
