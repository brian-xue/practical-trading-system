# Experiment 1: targeted literature review on cost-aware position management

Status: research note for Phase 4, Experiment 1. Written 2026-12-24. This review does not repeat the
broad Phase 4 survey (`docs/phase4/LITERATURE_REVIEW.md`). It extracts implementable ideas, assumptions and
counter-evidence that bear on one question: given a target portfolio that keeps changing, how far and how
fast should we trade toward it?

## Reading labels

- **Read directly**: I fetched and read the article or page itself on 2026-12-24 (or a stored copy of it).
- **Secondary**: I read a summary written by someone else (for example a blog post about a paper). The
  paper's own claims are reported only through that summary.
- **From memory**: an academic result I know from the literature but did not re-open in this round.
  Bibliographic details marked *verified* were checked against a publisher or RePEc record in this round;
  the rest are from memory and page numbers may be off.

No content is attributed to a source that I could not read. Where a fetched page rendered charts as images,
I say so and quote only the numbers that were in the text.

---

## Part 1. Academic foundations

### 1.1 The single most important distinction: quadratic versus proportional costs

The two main theoretical traditions give qualitatively different answers, and the difference comes from
the shape of the cost function, not from any deep disagreement.

| | Quadratic (impact-like) costs | Proportional (spread/commission-like) costs |
|---|---|---|
| Cost of trading Δ | ½·Λ·Δ² | c·\|Δ\| |
| Marginal cost of a tiny trade | ≈ 0 | c (strictly positive) |
| Optimal policy shape | trade every period, a constant fraction of the gap (partial adjustment) | do nothing inside a region; at the boundary, trade only to the boundary |
| Key papers | Gârleanu & Pedersen (2013, 2016); Grinold (2006); Moallemi & Sağlam (2017, approx.) | Magill & Constantinides (1976); Constantinides (1986); Davis & Norman (1990); Dumas & Luciano (1991); Shreve & Soner (1994); Liu (2004) |
| Width or speed scales as | speed ∝ √(risk aversion·variance / Λ) | half-width ∝ c^{1/3} for small c (Whalley & Wilmott 1997; Rogers 2004; Janeček & Shreve 2004) |
| Welfare loss scales as | ∝ √Λ | ∝ c^{2/3} |

Why the shapes differ: under quadratic costs the first share traded is nearly free, so it is always worth
moving a little. Under proportional costs every share costs c, so near the target the gain in tracking
(second order in the distance) is smaller than the cost (first order), giving a no-trade region. Real costs
for an individual investor in liquid US equities are close to proportional (half-spread plus, at some
brokers, a fixed fee); market impact is negligible at our account sizes. **The proportional-cost results are
therefore the more relevant ones for us, and partial adjustment needs a separate justification**, which the
next section supplies.

### 1.2 Gârleanu and Pedersen (2013): aim in front of the target, trade partially

- **Citation (verified):** Nicolae Gârleanu and Lasse Heje Pedersen, "Dynamic Trading with Predictable
  Returns and Transaction Costs," *Journal of Finance* 68(6), 2309–2340, 2013. NBER WP 15205.
- **Mechanism:** with quadratic costs, mean-variance preferences and return predictors that mean-revert at
  known speeds, the optimal position is a weighted average of the current position and an "aim" portfolio.
  The aim portfolio is itself a weighted average of today's Markowitz portfolio and expected future Markowitz
  portfolios. Two rules: trade partially toward the aim, and weight persistent signals more because they will
  still be valuable after you finish trading.
- **Assumptions:** quadratic costs proportional to risk (Λ ∝ Σ), known predictor dynamics, no constraints,
  infinite horizon, discounting.
- **Implementation implication for us:** the aim portfolio depends on signal persistence. Fast signals get
  down-weighted relative to slow ones. With a single decay rate shared by all signals and a target that is
  rescaled to a fixed gross exposure, the aim portfolio is proportional to the current target and the policy
  collapses to constant partial adjustment (shown in our `ENTRY_AND_REBALANCING.md`). So in our setting GP's
  main new content is the speed formula, not a new policy family.
- **Failure modes:** proportional costs (then the optimal rule has a no-trade region, which GP does not
  produce); long-only and cap constraints (the closed form disappears); predictor dynamics estimated with
  error (speed is mis-set).
- **Relevance:** high as intuition; medium as a policy. **Motivates:** the partial-adjustment arm (B), its
  speed's dependence on half-life (Section 8.1 of the brief), and policy J, which we defer because in our
  setting it reduces to B (see `CLOSED_LOOP_ARCHITECTURE.md`).

### 1.3 Gârleanu and Pedersen (2016): frictions beyond quadratic

- **Citation (from memory):** "Dynamic Portfolio Choice with Frictions," *Journal of Economic Theory* 165,
  487–516, 2016.
- **Mechanism:** generalizes the 2013 results to continuous time and a broader class of costs, including
  proportional ones, where the policy becomes a no-trade region around an aim portfolio rather than partial
  adjustment.
- **Relevance:** confirms that the aim-portfolio idea survives under proportional costs, but the
  operational rule then has a band. **Motivates:** combining a band with a forward-looking (smoothed) target.

### 1.4 Proportional costs: no-trade regions

- **Magill and Constantinides (1976)**, *Journal of Economic Theory* 13 (from memory): first description of
  the no-trade region for one risky asset and proportional costs.
- **Constantinides (1986)**, "Capital Market Equilibrium with Transaction Costs," *Journal of Political
  Economy* 94(4), 842–862 (from memory): the no-trade region is wide, but the welfare loss is small, so
  investors can tolerate large deviations from the frictionless optimum at little cost. **This is the
  classical argument that a band costs little utility even when it allows large weight deviations.**
- **Davis and Norman (1990)**, "Portfolio Selection with Transaction Costs," *Mathematics of Operations
  Research* 15(4), 676–713 (from memory): rigorous solution with consumption; the boundaries are straight
  lines in (cash, stock) space; trades push the position exactly to the nearest boundary.
- **Dumas and Luciano (1991)**, *Journal of Finance* 46(2) (from memory): the same structure for long-run
  growth without consumption.
- **Liu (2004)**, *Journal of Finance* 59(1) (from memory): with CARA utility and uncorrelated assets the
  multi-asset problem separates into one band per asset.
- **Whalley and Wilmott (1997)**, *Mathematical Finance* 7(3); **Rogers (2004)** in *Mathematics of
  Finance*, AMS Contemporary Mathematics 351; **Janeček and Shreve (2004)**, *Finance and Stochastics* 8
  (all from memory): for small c the half-width is approximately (3c·Γ/(2γ))^{1/3}·(w(1−w))^{2/3}·…; the
  essential points are the **c^{1/3} scaling** and the dependence on the *tracking-error variance per unit
  time* of the target. We use exactly this form in `CostAwareBand`: b = c·(k·V/var)^{1/3}.
- **Assumptions common to all of these:** the frictionless target is fixed or moves slowly (a Merton
  fraction), returns are i.i.d. with known parameters, costs are proportional and known.
- **The crucial mismatch with our problem:** our target is not a fixed Merton fraction. It jumps every time a
  forecast changes, and about 70% of its movement comes from names entering and leaving the eligible set
  (`TURNOVER_DECOMPOSITION.md`). The band theory says how to handle *drift around a fixed target*; it is
  silent on a target that moves faster than prices do. Its main lesson for us is qualitative: trade to the
  boundary, not to the target, and make the band wider when costs are higher and narrower when tracking
  error is expensive.
- **Failure modes:** when the target itself jumps (a name leaves the eligible set), a band rule left
  unmodified keeps a residual position whose target is zero. Our first exploration pass found exactly this:
  trade-to-boundary bands let residual positions pile up and raised gross exposure from 0.70 to 0.85–1.0.
  Adding a "zero-target exit" fixes the exposure leak but reintroduces most of the turnover
  (`EXPLORATORY_RESULTS.md`).

### 1.5 Impulse control and fixed costs

- **Korn (1998)**, "Portfolio Optimisation with Strictly Positive Transaction Costs and Impulse Control,"
  *Finance and Stochastics* 2, 85–114 (from memory). With a fixed cost per trade, the policy has an outer
  trigger and an inner return point; you trade a discrete lump, not to the boundary.
- **Relevance:** fixed minimum fees and integer shares create exactly this structure. In our simulations the
  fixed-fee case only matters at the $1,000 account size, so we test it as a robustness condition rather than
  as a separate policy family.

### 1.6 Linear rebalancing rules and multi-period optimization

- **Moallemi and Sağlam (2017)**, "Dynamic Portfolio Choice with Linear Rebalancing Rules," *Journal of
  Financial and Quantitative Analysis* 52(3), 1247–1278 (verified). Restricting the policy to trades that are
  linear in past signals turns a hard dynamic program into a convex problem, and such rules are close to
  optimal in their tests, even with constraints.
- **Boyd, Busseti, Diamond, Kahn, Koh, Nystrup and Speth (2017)**, "Multi-Period Trading via Convex
  Optimization," *Foundations and Trends in Optimization* 3(1) (from memory). A practical MPC framework;
  they report that single-period optimization with a cost term and a "hold" penalty captures most of the
  benefit of multi-period planning.
- **Relevance:** both support the view that simple, interpretable rules capture most of the attainable
  value. **Motivates:** keeping policy J out of scope; testing whether simple rules (B, D, E, I) are enough.

### 1.7 Estimation error, robustness and turnover regularization

- **DeMiguel, Martín-Utrera and Nogales (2015)**, "Parameter Uncertainty in Multiperiod Portfolio
  Optimization with Transaction Costs," *JFQA* 50(6), 1443–1471 (verified). Finding as I remember it:
  transaction costs act as a shrinkage device; with estimated parameters, the optimal trading rate is
  *slower* than the GP rate computed from point estimates, because estimation noise looks like signal.
- **Olivares-Nadal and DeMiguel (2018)**, "A Robust Perspective on Transaction Costs in Portfolio
  Optimization," *Operations Research* 66(3) (from memory). A turnover penalty is equivalent to robust
  optimization against uncertainty in expected returns; the penalty can be calibrated to improve
  out-of-sample Sharpe even when real costs are zero.
- **Hautsch and Voigt (2019)**, *Journal of Econometrics* 212(1) (from memory). Similar result for large
  portfolios: a turnover penalty regularizes the covariance estimate and helps even net of zero costs.
- **Why this matters for us:** these are the academic version of our main empirical finding. Forecast
  smoothing and slow adjustment help mainly because the forecast contains independent noise, not because
  trading is costly. A reader should not credit a slow policy for "saving costs" when most of its gain comes
  from filtering noise. We separate the two in `ECONOMIC_ATTRIBUTION.md`.
- **Failure mode:** these arguments assume the noise is roughly independent over time. When forecast errors
  are persistent, smoothing removes less noise but still delays the signal. Our `noise_persistent`
  environment tests this.

### 1.8 Forecast decay and trading speed

- **Grinold (2006)**, "A Dynamic Model of Portfolio Management," *Journal of Investment Management*
  (from memory). The optimal holding is a linear filter of past signals whose speed depends on the signal's
  decay rate and on costs. Same structure as GP.
- **Novy-Marx and Velikov (2016)**, "A Taxonomy of Anomalies and Their Trading Costs," *Review of Financial
  Studies* 29(1) (from memory). Among the simple cost-mitigation methods they test, a **buy/hold spread**
  (buy into the top 10%, keep holding until the name leaves the top 20%) works best. That is eligibility
  hysteresis: our policy G.
- **Collin-Dufresne, Daniel and Sağlam (2020)**, *Journal of Financial Economics* 136(2) (from memory).
  When costs move between regimes, the optimal speed slows in high-cost regimes. **Motivates:** our
  stress-cost robustness check.

### 1.9 What in the theory is compatible with our system, and what is not

Compatible:
- proportional costs, which match an individual investor's costs;
- the idea that trading speed should fall as costs rise and rise as signal persistence rises;
- the trade-to-boundary structure for drift around a stable target;
- the result that estimation noise argues for slower trading than point estimates suggest.

Not compatible, or not testable here:
- known expected-return dynamics (we only have a noisy observable forecast);
- unconstrained positions (we are long-only, capped, with a gross-exposure rule);
- a smooth target (ours is discontinuous because of the zero-forecast eligibility rule);
- quadratic impact at our account sizes.

The theory therefore points to three hypotheses that our data can test: (1) much of the turnover comes from
the target, not from the position manager; (2) a rule that slows the target (smoothing, hysteresis) may
beat a rule that slows the trades; (3) slow trading helps more when forecasts are noisier.

---

## Part 2. Practitioner research (directly read unless labeled)

### 2.1 Rob Carver, "Optimising portfolios for small accounts: Dynamic optimisation testing -> EPIC FAIL"

- **Author / date / URL:** Rob Carver, *This Blog is Systematic*, 25 June 2021.
  https://qoppac.blogspot.com/2021/06/optimising-portfolios-for-small.html — read directly.
- **Mechanism tested:** a daily grid-search optimizer over integer futures positions maximizing expected
  return minus variance and a trading-cost penalty, where the cost penalty is taken relative to the previous
  day's optimized weights. He describes the penalty as "a substitute for the buffering method I currently
  use."
- **Assumptions:** $25,000 account, 20 instruments, risk aversion 2, 20% risk target, no change of sign
  allowed, no covariance shrinkage.
- **Evidence:** Sharpe ratio of the unrounded system above 1.0; rounded and buffered about 0.72; optimized
  only 0.56. Turnover was "a little lower" on average for the optimizer, but risk was displaced across
  markets.
- **Failure mode:** a sophisticated optimizer did worse than rounding plus buffering. The author calls it an
  "EPIC FAIL" because a complex method must add significant value to be worth using, and this one subtracted
  value. He notes the result could be bad luck in a small, undercapitalized setup.
- **Relevance:** direct counter-evidence to the idea that a dynamic optimizer is better than a simple buffer.
- **Motivates an experiment:** yes. It is the reason policy J is deferred and the reason we compare cost-aware
  rules against a plain buffer before anything more complex.

### 2.2 Rob Carver, "Mr Greedy and the Tale of the Minimum Tracking Error Variance – Part two"

- **Author / date / URL:** Rob Carver, 19 November 2021.
  https://qoppac.blogspot.com/2021/11/mr-greedy-and-tale-of-minimum-tracking.html — read directly.
- **Mechanism:** a greedy integer optimizer minimizing tracking error to the unrounded optimal portfolio
  plus a cost penalty, followed by **portfolio-level buffering**: do nothing if the tracking error of the
  current portfolio is below a buffer b; otherwise scale all required trades by max((x − b)/x, 0), which
  brings the tracking error back to the buffer edge.
- **Assumptions and calibration:** buffer = 10% of a 25% risk target (1.25% tracking error); shadow cost
  250, reasoned rather than fitted.
- **Evidence:** dynamic system with 114 instruments: gross Sharpe 1.336, net 1.287, cost 1.7% a year,
  turnover 51.1. Static benchmark (34 instruments): 1.322 / 1.275 / 1.45% / 37.5. He also states that
  his earlier results "were misleading and wrong" because the first version traded far too much.
- **Failure mode he highlights:** *instruments whose optimal position changes sign must trade whatever the
  shadow cost*. With 110+ instruments and two-month holding periods, about three instruments change sign
  each day, which sets a floor on turnover.
- **Relevance:** very high. His "sign change" floor is the same mechanism we find dominates our turnover:
  names crossing the zero-forecast line. A buffer on weights cannot remove turnover that comes from the target
  repeatedly switching between zero and positive.
- **Motivates an experiment:** yes, the turnover decomposition and the hysteresis arm (G).

### 2.3 Kris Longmore, "Reduce Trading Costs and Boost Profits with the 'No-Trade Region' Strategy"

- **Author / date / URL:** Kris Longmore, Robot Wealth, 9 June 2025.
  https://robotwealth.com/reduce-trading-costs-and-boost-profits-with-the-no-trade-region-strategy/
  — read directly.
- **Mechanism:** a buffer of ±b (relative to target weight) around each target. Under minimum commissions,
  trade to the target when the buffer is breached; under proportional costs, trade only to the edge.
- **Assumptions:** costs certain, edge uncertain; Interactive Brokers tiered commissions; $50k across 7 ETFs.
- **Evidence:** a single example: after-cost Sharpe ~0.7 (daily rebalance) versus ~0.9 (buffer 0.5);
  turnover ~50% versus ~5%. No out-of-sample test.
- **Implementation detail worth copying:** pick the width where the after-cost Sharpe curve flattens, then
  widen it by 25–50% because backtests overstate edges.
- **Failure modes stated:** tracking error grows; small accounts need wider buffers; the buffer itself can be
  overfit; "not an edge," it only preserves one.
- **Relevance:** medium. The example is a slowly drifting equal-weight ETF portfolio, where the target barely
  moves, which is the case band theory was built for. Our target moves a lot.
- **Motivates an experiment:** the fixed-band (C) and trade-to-boundary (D) arms, and the instruction to
  prefer the flat part of a performance surface over its peak.

### 2.4 Corey Hoffstein, "The Dumb (Timing) Luck of Smart Beta"

- **Author / date / URL:** Corey Hoffstein, Newfound Research, *Flirting with Models*, 18 November 2019.
  https://blog.thinknewfound.com/2019/11/the-dumb-timing-luck-of-smart-beta/ — read directly.
- **Mechanism:** the date on which a periodically rebalanced portfolio trades creates performance dispersion
  ("rebalance timing luck"). Tranching, meaning splitting capital across sub-portfolios with offset rebalance
  dates, removes it.
- **Evidence:** S&P 500 constituents 2000–2019. For 100-stock, semi-annual portfolios, timing luck was 2.5%
  (value), 4.4% (momentum), 1.1% (low volatility) and 2.0% (quality) a year. Momentum terminal wealth
  ranged from $3.07 to $4.99 depending only on the rebalance months. One momentum variant fell 50.3% at
  one point while another fell 13.8%.
- **Assumptions:** gross of costs; independence across variants for the ±12.4% interval.
- **Relevance:** high for any policy that trades on a calendar (our weekly and monthly benchmarks).
  Comparing a weekly policy against a daily one at a single offset mixes the policy effect with timing luck.
- **Motivates an experiment:** yes. We average lower-frequency benchmarks over all rebalance offsets and
  include n-way tranching (`TargetMA(n)`), which we show is the same object as offset-averaging.

### 2.5 Corey Hoffstein, "Tranching, Trend, and Mean Reversion"

- **Author / date / URL:** Corey Hoffstein, 27 April 2020.
  https://blog.thinknewfound.com/2020/04/tranching-trend-and-mean-reversion/ — read directly.
- **Mechanism:** rebalancing "a little but frequently" (for example correcting 1/12 of the drift each month)
  is the same as running 12 sub-portfolios rebalanced annually in different months. Because drift is left
  partly uncorrected, tranching tilts toward recent winners: it embeds a small momentum component.
- **Evidence:** payoff charts only; no return statistics in the text. Illustration: a 60/40 that drifts to
  55/45 is corrected to about 55.42/44.58 by one monthly 1/12 tranche.
- **Failure modes (implied):** in mean-reverting relative performance, tranching gives up some of the benefit
  of full rebalancing; trading costs are excluded from the analysis.
- **Relevance:** high. It shows that *partial adjustment, tranching and EWMA smoothing of the target are
  close relatives*. We should not present them as independent discoveries (brief §6F). It also warns that a
  partial-adjustment policy changes the return profile (adds a drift-following tilt), not only the cost.
- **Motivates an experiment:** the explicit equivalence check between `TargetMA(n)`, `TargetEWMA` and
  `Partial(α)`.

### 2.6 Newfound Research, tag page "rebalance timing luck"

- **URL:** https://blog.thinknewfound.com/tag/rebalance-timing-luck/ — read directly (summaries only).
- It also lists "The Hidden Cost in Costless Put-Spread Collars: Rebalance Timing Luck" (24 January 2023),
  which shows timing luck appears in options overlays too. Not used further.

### 2.7 Arnott, Li and Linnainmaa, "Smart Rebalancing" (via Quantpedia and Alpha Architect)

- **Citation (verified):** Robert D. Arnott, Feifei Li and Juhani T. Linnainmaa, "Smart Rebalancing,"
  *Financial Analysts Journal* 80(2), 26–51, 2024. Working paper March 2023 (SSRN 4381611).
- **Read:** two secondary summaries:
  - Quantpedia, "How to Rebalance Smart Beta Strategies Smarter," 17 May 2023 (updated 4 June 2025).
    https://quantpedia.com/how-to-rebalance-smart-beta-strategies-smarter/ — read directly; secondary for the
    paper.
  - Tommi Johnsen, Alpha Architect, "Smart Rebalancing" (September 2024).
    https://alphaarchitect.com/2024/09/can-smart-rebalancing-improve-factor-portfolios/ — read directly;
    secondary for the paper; the page gives no numbers.
- **Mechanism:** under a turnover budget, trade first where the signal is strongest ("priority-best") rather
  than proportionally or on the weakest signals. Optionally rebalance only when the deviation from target
  exceeds a threshold, then trade a small fraction of the deviation.
- **Evidence (Quantpedia, from the paper's Table 5):** daily momentum with a 70% threshold and 1% of
  deviations traded: annualized turnover 196%, about one-sixteenth of unconstrained, with alpha 4.0%
  (t = 3.70). Priority-best "typically" beats the other two; failures trace to a non-monotonic signal–return
  relation.
- **Assumptions:** US equities 1964–2020, NYSE breakpoints, a "holistic" cost model I could not inspect.
- **Relevance:** high. It combines three of our arms (band, partial adjustment, and a benefit-based
  ordering). The "trade where the expected benefit is largest" idea is our policy I in another form.
- **Caveat:** I did not read the paper itself; numbers come only through Quantpedia.
- **Motivates an experiment:** policy I (minimum expected trade benefit) and the band + partial combination.

### 2.8 Tommi Johnsen, "Information Decay: which factors have the longest half-lives?"

- **Author / date / URL:** Tommi Johnsen, Alpha Architect, 17 April 2023.
  https://alphaarchitect.com/2023/04/information-decay/ — read directly; secondary for the paper (Flint and
  Vermaak, "Factor Information Decay: A Global Study," *Journal of Portfolio Management*).
- **Mechanism:** measure how fast a factor exposure decays; fast-decaying factors need frequent rebalancing.
- **Evidence:** value has the longest half-life (lower-quartile 25.3 months); momentum and investment the
  shortest (suggested rebalance periods 3 and 1 months).
- **Caveat:** the page does not reconcile half-lives with the suggested rebalance periods, and the analysis
  is gross of costs.
- **Relevance:** supports measuring the *signal* half-life, but also shows a common confusion that the brief
  warns about: the half-life of the observed exposure is not the half-life of the expected return.
- **Motivates an experiment:** our separation of latent persistence, forecast persistence and error
  persistence.

### 2.9 Hedayati, Hurst and Stamelos (AQR), "Transactions Costs: Practical Application"

- **URL:** https://www.aqr.com/-/media/AQR/Documents/Insights/White-Papers/AQR-Transactions-Costs---Practical-Application.pdf
  — read directly. No date on the document.
- **Mechanism relevant to us:** trading speed should match alpha decay. A hypothetical exhibit shows net
  alpha 0.30% when trading too fast, 0.39% "just right," 0.36% too slow.
- **Other content:** mostly measurement of execution cost (VWAP, arrival price, closing price). It does not
  discuss banding or partial trading.
- **Relevance:** medium. It states the same speed–decay trade-off as GP, with an important asymmetry in the
  illustration: trading too slowly cost less than trading too fast. Illustrative only.
- **Motivates an experiment:** reporting the whole net-return surface across speeds rather than its peak.

### 2.10 Man AHL, "The Need for Speed in Trend-Following Strategies"

- **URL:** https://www.man.com/insights/need-for-speed-trend-following — read directly. No author or date on
  the page; data 1995–2022.
- **Mechanism:** faster trend signals have higher turnover; after costs their Sharpe ratios are "materially
  lower," but their skew and crisis behaviour are better.
- **Evidence:** the numbers are in charts that did not load; the text gives only the qualitative ranking and
  that Man's own execution platform cuts costs by "a factor of two over bank algorithms."
- **Relevance:** medium. A reminder that slower is not uniformly better: slow responses also mean slow exits
  in a crisis. This is the "slow adjustment becomes dangerous" case in the brief.
- **Motivates an experiment:** the signal-breakdown and stress environments.

### 2.11 Harvey and Ustinov (Man Group), "How Can We Reduce Costs for Correlated Order Flows?"

- **URL:** https://www.man.com/insights/reduce-costs-correlated-order-flows — read directly.
- **Content:** persistent market impact from autocorrelated metaorders. Not relevant at our size; recorded
  here only because I read it. **Does not motivate an experiment.**

### 2.12 Daryanani (2007) via a Financial Advisor magazine page

- **URL:** https://www.fa-mag.com/news/optimal-rebalancing-with-tolerance-bands-29623.html?page=2 — read
  directly; secondary for Gobind Daryanani, "Opportunistic Rebalancing," *Journal of Financial Planning*
  (2007).
- **Mechanism:** relative tolerance bands (±20% of target weight) checked frequently.
- **Evidence:** 20% relative bands beat 10%, 15% and 25% in rolling five-year windows 1992–2004 on a
  five-asset 60/40; checking less often than every 10 trading days reduced the benefit. A Vanguard study is
  cited as finding threshold rebalancing "can slightly help returns."
- **Caveats:** one study, one portfolio; the page warns that absolute bands are nearly unreachable for many
  small positions (a ±10-point band on a 10% position).
- **Relevance:** the absolute-versus-relative band distinction applies directly. With 10 assets and weights
  around 10–25%, a 10-point absolute band is almost never reached; relative bands scale better.
- **Motivates an experiment:** testing relative bands alongside absolute ones (policy C).

### 2.13 Sources searched but not used

- Moontower (Kris Abdelmessih): I found only a general post on coin-flip investing; nothing specific on trade
  buffering. Not used.
- Portfolio Optimizer and QuantStart: searches did not return a relevant article on buffering or turnover
  during this round. Not used rather than summarized from memory.
- ReSolve: its tranching material is covered by the Newfound articles above; not re-read.

---

## Part 3. Evidence against the proposed methods

1. **Complex optimizers can lose to buffers** (Carver 2021a). Our policy J is deferred partly for this reason.
2. **Turnover floors from sign changes** (Carver 2021b). Bands and partial adjustment cannot remove turnover
   that comes from the target switching between zero and positive. They can only delay it, and delayed exits
   carry signal-decay cost.
3. **Single-example evidence** for buffers (Robot Wealth; Daryanani). Neither has an out-of-sample test, and
   both concern slowly drifting asset-allocation targets.
4. **Slow trading delays exits** (Man AHL crisis behaviour). Any slow policy should be tested against a
   signal that suddenly disappears or inverts.
5. **Smoothing helps because of noise, not costs** (DeMiguel et al.; Olivares-Nadal and DeMiguel). A policy
   that looks good in a world with i.i.d. forecast noise may look much worse when the noise is persistent.
6. **Tranching changes the return profile** (Hoffstein 2020). It is not a pure cost-saving device; it adds a
   drift-following tilt.

## Part 4. What this review changes in Experiment 1

| Source idea | Policy arm | Test that would falsify it |
|---|---|---|
| Partial adjustment speed ∝ persistence, costs | B, F | net growth surface across half-life × cost shows no interior optimum, or the optimum does not move with persistence |
| No-trade region, trade to boundary | C, D, E | bands give no gain over immediate adjustment once exposure is matched |
| Width ∝ c^{1/3} | E | the cost-aware band is no better than a fixed band of the same average width |
| Buy/hold spread (hysteresis) | G | hysteresis removes less turnover than forecast smoothing at equal signal capture |
| Trade when benefit > cost | I | the rule needs latent parameters to work (oracle-only) |
| Smoothing = filtering noise | F, Kalman | the gain disappears when forecast errors are persistent |
| Timing luck | lower-frequency benchmark | single-offset results differ from the offset average by more than the policy effect |
| Sign-change turnover floor | turnover decomposition | entry/exit turnover is a small share of total |
