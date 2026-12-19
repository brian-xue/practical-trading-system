# Profitability-first strategic review

Revision 1, 2026-12-19. Written at Brian's request after B-1 closed, under a reset objective:

> The ultimate objective of the Practical Trading System is to generate sustainable, realizable,
> long-term financial returns and grow wealth under acceptable risk. Everything else is secondary.

This review starts from zero, then looks back at what we built. It supersedes the
recommendation in `docs/stage2/NEXT_STAGE_OPTIONS.md` where they differ (section 8 says how).
It ran no backtest and read no new market data. Companion documents:

- `SOURCES_OF_SYSTEMATIC_RETURNS.md`: where returns come from, source by source, with links.
- `ECONOMIC_OBJECTIVES_AND_BENCHMARKS.md`: objective hierarchy, benchmarks, break-even tables.
- `INDIVIDUAL_INVESTOR_OPPORTUNITY_MAP.md`: comparative advantages and the opportunity map.
- `PROPOSED_PROFITABILITY_ROADMAP.md`: at most three directions with acceptance and stopping rules.
- `ILLUSTRATIVE_CALCULATIONS.md` and `scripts/profitability_calcs.py`: every [C] number.

Tags: [E] empirical (published or project measurement), [C] calculation, [A] assumption,
[I] interpretation, [S] speculative. This is general research, not personal financial or tax
advice; a fee-only fiduciary adviser or tax professional can check anything that depends on
Brian's own situation.

## Executive summary

**1. Where does sustainable investment profit realistically come from?**
Mostly from being paid to bear risks others avoid: the equity premium above all (world equities
5.2% a year real over 1900-2024, bonds 1.7%, bills 0.5% [E]), smaller premia in bonds, carry and
trend, and insurance-like premia that carry tail risk. Diversification raises compound growth
for the same expected return. For an individual, the next most reliable sources are not signals
but avoided losses: fees (about 0.67% a year for the average US investor chasing active returns
[E]), behaviour (a 1.2-point yearly gap between fund returns and investor returns [E]) and taxes
(realising gains yearly at short-term rates can cost about a third of the return [C]). Genuine
alpha exists but is scarce, shrinks after publication, and goes mostly to those with the lowest
costs and best data [E].

**2. Which opportunities are accessible to us?**
A low-cost global core; an automated engine for rebalancing, contributions and (if he has taxable
money) tax management; and possibly a small trend sleeve judged as crash insurance. Factor ETFs,
modest leverage and event niches are accessible but not attractive enough to start with.
Short-horizon trading, large-cap stock selection, text signals and volatility selling with
leverage are structurally unattractive for an individual.

**3. What have we been doing wrong?**
We optimised statistical proxies (IC, t-statistics, forecast R²) instead of after-tax,
after-cost wealth; we competed where professionals are strongest and at horizons where costs
dominate; we tested published anomalies after their decay; we never defined the capital, the
benchmark, the account type or the objective; we deferred taxes, the most certain lever; and we
built institutional-grade validation for effects too small to matter at individual capital
(section 4).

**4. What should we stop doing immediately?**
New single-stock, event, text and ML alpha research on historical data. New validation
infrastructure. Stage 3 as previously framed. Using IC, R² or significance as acceptance criteria.

**5. What should we investigate first?**
Not a strategy: the gap between Brian's current investing and a low-cost, diversified,
tax-aware, automated version of it. That is a measurement of his own setup, with no backtest
and no trading. Second, a desk decision on whether a small trend sleeve belongs in the
portfolio, using published series and arithmetic.

**6. What is the strongest argument against this recommendation?**
Everything in direction 1 is already sold as a product. A target-date fund or a robo-advisor
does the core, the rebalancing and often tax-loss harvesting for a small fee; if most of his
money is in tax-advantaged accounts, the tax part is worth roughly nothing. The honest outcome
may be: buy a global index fund or target-date fund, automate contributions, and stop building.

**7. What decisions or constraints genuinely require Brian's input?**
His capital bracket, taxable versus tax-advantaged split, horizon, the largest loss he would hold
through, whether leverage or futures are acceptable, and whether his time on this project is a
cost or a hobby. Then one decision: which roadmap direction to start, if any (section 9).

## 1. Zero-based design: what would I build from scratch?

Conditions: an individual with modest capital, strong programming and mathematics, an ordinary
brokerage account, no institutional execution, and the sole objective of long-term wealth growth.

**What I would build [I]:**

1. **A written policy portfolio**: a low-cost global equity and bond mix whose equity share is set
   by the largest loss he would hold through, not by a forecast. This sets the ceiling of what any
   later work can add to and the benchmark it must beat.
2. **A small automation layer** around that portfolio:
   - contributions invested on schedule;
   - rebalancing only when weights drift outside bands;
   - in taxable accounts: lot-level tracking, loss harvesting with wash-sale checks, and asset
     location (tax-inefficient assets in tax-advantaged accounts);
   - a monthly check that reports drift, realised gains and fees, and does nothing else.
   Its purpose is to make the passive plan happen without the behaviour gap or avoidable tax.
3. **Optionally, one diversifying sleeve** with a mechanism unrelated to equity risk. Trend
   following is the best-documented candidate. It would be judged by whether it reduces the
   portfolio's worst drawdowns enough to pay for its fees, taxes and long flat years.
4. **Nothing that tries to out-predict professionals** in single stocks, news or short horizons.

**What I would not build:** a research platform with preregistration, simulation-based
calibration, issuer-clustered inference and forward ledgers. Those tools answer "is this effect
real?" well. They do not answer "is this worth doing with my money?", and at individual capital
that second question usually ends the analysis first (see the break-even table).

**How the existing infrastructure helps that design [I]:**

| Existing piece | Use in the zero-based design |
|---|---|
| Daily simulator and cost model | Turnover, drift and cost arithmetic for the policy portfolio and a trend sleeve |
| Data pipeline (Tiingo, Alpaca, FRED, Ken French) | Prices for rebalancing checks and published factor series |
| H-1 trend code and ETF data | The trend-sleeve desk review |
| Snapshot hashing, ledger, preregistration | Keeping the two forward records honest; no new use |
| Point-in-time S&P 500 and Russell 2000 panels, SEC text corpus, Parser v3, B-1 inference code | No use in this design; archive as educational material |
| Tax engine | Was deferred in Stage 1; the piece most worth building if he has taxable assets |

## 2. How profitable portfolios actually make money

Full review with links: `SOURCES_OF_SYSTEMATIC_RETURNS.md`. The short version [I]:

- **Compensated risk** (equity, term, credit, carry, insurance): paid because it loses at the
  worst times. It persists because the risk is real. An individual can collect most of it cheaply.
- **Diversification**: more growth per unit of risk. Free, but correlations change in crises.
- **Behavioural and institutional premia** (momentum, trend, value, low beta): paid by investors
  with biases or constraints. They shrink after publication [E] and come with long losing spells.
- **Liquidity provision and arbitrage** (reversal, pairs, merger arbitrage): paid to whoever is
  cheapest and fastest. Mostly professional territory now [E].
- **Leverage**: an amplifier, not a source. It raises growth only if the premium estimate is right.
- **Cost, tax and behaviour savings**: not returns in the academic sense, but dollars that stay
  in the account. For an individual these are the most certain gains available.

Who is on the other side matters: for risk premia it is people buying safety; for anomalies it is
people with biases or constraints, who learn; for short-horizon trading it is often professionals,
and retail traders are their counterparty, not the other way round [E: Barber-Odean; Barber et al
2014].

## 3. The objective

Full statement: `ECONOMIC_OBJECTIVES_AND_BENCHMARKS.md`. In brief:

- **Primary:** expected long-run growth of real wealth after tax and all costs (geometric growth).
- **Constraints:** near-zero ruin probability; a drawdown and recovery limit Brian sets; a
  leverage limit (default none); liquidity for near-term needs; legal and tax rules; a time budget.
- **Diagnostics only:** Sharpe, volatility, IC, R², hit rate, turnover, significance,
  benchmark-relative return.
- **Benchmark:** a low-cost global equity/bond mix at his risk level, measured after tax in the
  same account type.
- **The test for any active component:** its marginal effect on the whole portfolio's after-tax
  growth and drawdown, against that benchmark.

## 4. Stage 1 and Stage 2, re-read for profitability

The question for each line: what was supposed to make money, and did we test that?

| Line | What was meant to make money | Convincing beforehand? [I] | Did the test measure the profit source? | What stopped it | Would a profit-only owner have run it? [I] |
|---|---|---|---|---|---|
| H-1 trend on 6 ETFs | Time-series momentum, crash protection | Yes, long record | Partly: Sharpe vs equal weight, not whole-portfolio drawdown benefit | Low power (ΔSharpe +0.11, p 0.54); 2008 +14.9% vs −16.8% | Yes, as a diversifier, framed differently |
| H-2 momentum, low vol, S&P 500 | Published factors | Weak after publication | Yes | Small effect; survivorship of member lists was 4.7% a year until fixed | Probably not; ETFs exist |
| H-3 HAR | Better volatility forecasts for sizing | Reasonable | No: forecast loss, not money from better sizing | Power (QLIKE ratio 0.73, p 0.11) | Only inside a sizing decision |
| H-4 SUE, insider | Drift after news | Weak after decades of study | Yes | Null | No |
| H-6 ML, S&P 500 | Better prediction | Weak: most competitive market | Partly (IC first) | IC 0.002 | No |
| H-7 ML, Russell 2000 | Prediction where arbitrage costs more | Plausible | IC yes; money only after | IC 0.070, t 4.3, but top quintile +0.15% a month, t 0.58; turnover about 4.3× a year | Would have stopped at the cost estimate |
| H-8 filter small caps | Avoid losers | Weak | Yes | Null | No |
| E-RR daily reversal | Liquidity provision | Known to be professional territory | Yes | Costs: gross Sharpe 0.56, net −0.08 to −0.40, break-even 0.9-2.6 bp | No: the break-even cost was computable before the test |
| E-2 residual reversal | Same | Same | Yes | Net −0.02% a month | No |
| A-2, A-3 factor variants | Published factors | Weak | Yes | 6 of 30 cells passed on seen data; locked IC −0.002 | No |
| D-0 VRP timing | Insurance premium timing | Moderate | Forecast R², not money | Locked look OOS R² −9.4% | Only as a cheap forward record |
| C-1 8-K events | Event drift | Weak | Yes | Inconclusive, ±0.4% intervals | Probably not |
| B-1a text similarity | Disclosure change predicts returns | Moderate in literature | IC first, money second | Equivalent to zero (IC +0.0027; net 0.056% a month vs a 0.10% bar) | No: large-cap, filing-frequency, institutional data |
| B-1b new risk factors | Text predicts volatility | Moderate | Forecast improvement over HAR | Insufficient; HAR worse with the feature | Only inside a sizing decision |
| Tax engine | Deferred taxes, harvested losses | Strong | Never built | Deferred in Stage 1 | **Yes, first, if taxable assets exist** |

**Patterns [I]:**

- **Strong IC without money.** H-7 and E-2 had real ranking power that did not survive costs or
  portfolio construction. IC measures ranking, not dollars; the money depends on spread size,
  turnover and costs, which IC ignores.
- **Statistical improvements without economic value.** H-3, D-0 and B-1b scored forecasts by
  loss functions. None tested whether better forecasts change allocations enough to raise growth.
- **Post-publication decay.** Most equity lines tested ideas published decades ago, in the market
  where they were first found.
- **Combined-portfolio value.** Only H-1 had a plausible case as a portfolio component rather than
  a standalone strategy, and we measured it standalone.
- **Market limits versus our design limits.**
  - Market: small effects in large caps, professional competition at short horizons, decay.
  - Design: single-country, equity-only universes (15 of 18 tested lines on S&P 500 or
    Russell 2000; 13 on the same target); proxy metrics; no taxes; no capital or account type;
    5-year windows that could not detect realistic effects (minimum detectable Sharpe versus zero
    about 1.25 at 5 years [E, project audit]).

## 5. Comparative advantages

Detail: `INDIVIDUAL_INVESTOR_OPPORTUNITY_MAP.md` section 1. In one line [I]: the economic
advantages are patience, a long horizon, no mandate and tax control, all of which favour
collecting premia cheaply; the engineering advantages reduce costs and errors but do not create
a predictive edge over professionals.

## 6. The portfolio as one system

Each component judged by its marginal effect on the whole [I]:

| Component | Marginal effect on long-run outcome | Verdict |
|---|---|---|
| Passive global core | It is the outcome | Keep; size by drawdown tolerance |
| Bonds and cash as defensive assets | Lower drawdowns; less growth | Size by Brian's constraints |
| Crisis diversifier (trend) | Possibly shallower drawdowns; drag in calm years | Desk review (roadmap 2) |
| Volatility targeting | Smoother ride; evidence of better returns is debated [E, not re-checked: Moreira-Muir 2017 and critiques] | Not before the core is in place |
| Risk budgeting, robust optimisation | With 3-6 assets, equal or rule-based weights match optimised ones out of sample [E, not re-checked: DeMiguel et al 2009] | Use simple weights |
| Cost-aware rebalancing (bands) | Saves trading and taxes | Yes, part of roadmap 1 |
| Leverage | Raises growth only with a correct premium; harmful when overestimated [C] | Not now |
| ML, reinforcement learning, model predictive control | No economic argument: the decision is a few weights changed rarely; estimation error dominates, not optimiser quality | Do not use |

The difference between looking better and being better: a higher backtest Sharpe from optimised
weights or a timing overlay improves the chart; it raises wealth only if it survives out of
sample after costs and tax. For a handful of assets traded a few times a year, simple rules are
the defensible default [I].

## 7. Adversarial review of this recommendation

**Why it might fail.** The equity premium can disappoint for decades in one country (Japan after
1989 is the usual example [I]); global diversification helps but does not remove this. The trend
sleeve may keep lagging, as in the 2010s. Tax savings may be small if his accounts are mostly
tax-advantaged.

**Is the return just compensation for risk we overlook?** Yes, by design. The core earns a risk
premium and will have deep drawdowns. That is the point to make explicit, not hide.

**Would a simpler portfolio do as well?** Possibly better. A single target-date fund or a robo
account gives most of direction 1 with almost no work. That is the strongest objection and is
stated in the executive summary.

**Does the evidence depend on favourable periods?** The equity premium evidence covers 125 years
and many countries; the trend evidence is long but comes largely from managers who sell it.

**Is the method too complex for the capital?** The recommended engine is small. A full trend
sleeve with futures would be too complex at small capital; an ETF or simple rule is not.

**Are we repeating the human-AI loop?** The previous audit found a loop where each negative result
led to a narrower, more rigorous next test. This review breaks it by refusing to propose a new
alpha test. The risk now is a different loop: replacing "find alpha" with "build portfolio
tooling", which could also grow without bound. The roadmap therefore has explicit stopping
criteria and puts "buy a product and stop" as an acceptable outcome.

**Is this recommendation shaped by a wish to keep the project running?** I checked for that. If
the answer to "would a product do it?" is yes, the recommendation is to stop building, and the
review says so.

**Would I implement this with my own capital under the same constraints?**
Yes to a low-cost global core, chosen by drawdown tolerance, with contributions and rebalancing
automated; that part I am confident about. I would build my own tax tooling only if I had
material taxable assets and the measured saving beat a robo-advisor's fee; otherwise I would buy
the service or skip it. A trend sleeve: small, or not at all, decided after looking at how it
behaved in past crises versus its fees. I would not run an active single-stock system: our own
results and the evidence on individual traders both point the same way. The main uncertainty is
the size of the tax and trend benefits for his particular situation, which only his inputs settle.

## 8. What this review changes in NEXT_STAGE_OPTIONS

- It agrees with stopping option A (more equity alpha) and with keeping the cheap forward records
  (option E).
- It demotes option F (consolidate as an educational project) from a goal to a by-product; the
  repository can stay public and documented without more work aimed at that.
- It replaces the bounded B+D (risk premia plus risk forecasting) project with roadmap directions
  1 and 2, which start from Brian's actual accounts and the whole-portfolio test, and need no
  new forecasting research.
- The stopping rules in NEXT_STAGE_OPTIONS still apply, with the economic acceptance criteria in
  the roadmap added.

## 9. Decisions for Brian

1. Provide the scenario inputs in `ECONOMIC_OBJECTIVES_AND_BENCHMARKS.md` section 6, roughly; a
   bracket is enough.
2. Choose a starting point from the roadmap: direction 1 (measure the cost and tax gap in his own
   setup), direction 2 (trend sleeve desk review), both, or neither (buy a product and stop
   building).
3. Confirm that new historical alpha research stays stopped.

No new experiment, backtest, purchase or trade is started by this review.

## References

All links and verification status are in `SOURCES_OF_SYSTEMATIC_RETURNS.md`. Main sources:
Dimson, Marsh and Staunton (UBS Global Investment Returns Yearbook 2025); Morningstar Mind the Gap
2026; French (2008); Sharpe (1991); Barber and Odean (2000); Barber, Lee, Liu and Odean (2014);
McLean and Pontiff (2016); Hou, Xue and Zhang (2020); Jensen, Kelly and Pedersen (2023);
Bessembinder (2018); SPIVA US Year-End 2025; Hurst, Ooi and Pedersen (2017); Moskowitz, Ooi and
Pedersen (2012); Koijen et al (2018); Asness, Moskowitz and Pedersen (2013); Frazzini and Pedersen
(2014); Israelov and Nielsen (2015); Mitchell and Pulvino (2001); Gatev, Goetzmann and Rouwenhorst
(2006); Do and Faff (2010); Nagel (2012); Asness, Frazzini and Pedersen (2012); Chaudhuri, Burnham
and Lo (2020); Novy-Marx and Velikov (2016). Project evidence:
`docs/stage2/CONSOLIDATED_HYPOTHESIS_EVIDENCE.md`.
