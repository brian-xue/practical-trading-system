# Economic objectives and benchmarks

Revision 1, 2026-12-19. Part of the profitability-first review. Tags as in
`SOURCES_OF_SYSTEMATIC_RETURNS.md`: [E] empirical, [C] calculation (see
`ILLUSTRATIVE_CALCULATIONS.md` and `scripts/profitability_calcs.py`), [A] assumption,
[I] interpretation, [S] speculative.

This is general research, not personal financial or tax advice. Brian's capital, horizon,
tax position and tolerance for loss are not known and are not assumed; every number tied to
them is a labelled scenario.

## 1. The objective hierarchy

### Primary objective

**Expected long-run growth of real, after-tax, after-cost wealth**: the geometric (log) growth
rate of the money that actually ends up in Brian's accounts, after fees, spreads, financing,
taxes and the cost of his own time where he chooses to count it [I].

Why geometric rather than average return: wealth compounds. A strategy with a higher average
return but higher volatility can grow slower. For log-normal returns, growth ≈ mean − variance/2.
At 17% volatility the drag is about 1.4 points a year [C].

Why after tax: in a taxable account, a strategy that realises gains every year at short-term
rates gives up about a third of its return before it starts [C, placeholder rates].

Why not pure Kelly (maximum log growth): full Kelly is optimal only if the premium and volatility
are known. With estimation error the true optimum is lower, and overshooting is far more
costly than undershooting. Section 4 of the calculations shows the cost [C]. So log growth is
pursued under constraints, typically at a fraction of the estimated Kelly exposure [I].

### Constraints (must hold; not traded off for growth)

| Constraint | Why | Who sets it |
|---|---|---|
| Probability of ruin or forced liquidation near zero | One permanent loss ends compounding | Fixed [I] |
| Maximum drawdown he would hold through, and maximum recovery time | Drawdowns cause the selling that creates the behaviour gap | **Brian** |
| Leverage limit | Leverage turns estimation error into permanent loss | **Brian**, with a default of none |
| Liquidity: money needed within N years is not in risky assets | Avoids forced sales | **Brian** |
| Legal, tax and account rules (wash sales, margin rules, pattern day trader rule) | Non-negotiable | Fixed |
| Time budget | Hours are a real cost | **Brian** |

### Diagnostics (looked at, never targeted)

Sharpe ratio, volatility, information coefficient, forecast R², hit rate, turnover, tracking
error, benchmark-relative return, statistical significance.

These describe a strategy. None of them is the goal. Stages 1 and 2 used several of them as
acceptance criteria (IC, t-statistics, QLIKE, OOS R²); the profitability review treats that as
one of the main mistakes [I; see the strategic review].

## 2. Absolute, risk-adjusted and relative returns

- **Absolute return** is what compounds. It is the primary objective after tax and cost.
- **Risk-adjusted return** (Sharpe) matters only because a higher Sharpe ratio lets you choose a
  higher absolute return for the same risk, through leverage or a larger risky allocation. If
  leverage is not available or not wanted, a higher Sharpe with a lower absolute return can
  leave you poorer [I].
- **Benchmark-relative return** matters for two reasons: it tells you whether the work and
  complexity add anything over the cheapest alternative, and it is what you would have earned
  doing nothing clever. It is the test for keeping an active component, not the objective.

The rule this implies: **every active component is judged by its marginal effect on the whole
portfolio's after-tax growth and drawdown, against the passive portfolio at the same risk
level.** A sleeve with a weak standalone return can still pass if it cuts drawdowns enough
(trend following is the usual example). A sleeve with a good standalone Sharpe can fail if it
only duplicates equity risk.

## 3. Benchmarks

| Benchmark | Role |
|---|---|
| Cash / Treasury bills | The floor; risk-free in nominal terms |
| Broad US equity index fund | The simplest risky choice; concentrated in one country |
| Global equity index fund | Equity premium without single-country risk |
| Global equity / bond mix at Brian's chosen risk level (for example 60/40 or 80/20), low-cost, rebalanced | **The primary benchmark** for every decision below [I] |
| Target-date or robo-advisor portfolio | The same thing with automation and, for robos, tax-loss harvesting; the realistic "do nothing yourself" alternative |

The benchmark is measured after tax in the same account type, at the same risk.

## 4. Alternatives compared

Qualitative words with reasons. No expected returns are fabricated.

| Alternative | Source of return | Main costs | Tail risk | Time needed | Evidence |
|---|---|---|---|---|---|
| Cash and T-bills | Short rate; about 0.5% real over 1900-2024 [E] | Inflation risk | Low nominal, real loss possible | None | Strong |
| Passive US equity | Equity premium | A few bp; taxes on dividends | Deep drawdowns, long flat spells | Minimal | Strong but one country |
| Global passive | Equity premium, diversified | A few bp | Deep drawdowns | Minimal | Strong, 5.2% real 1900-2024 [E] |
| Fixed-weight multi-asset | Equity and term premia, diversification, rebalancing | Low | Lower than equity; 2022 showed stock-bond correlation can turn positive [I] | Low | Strong as risk control |
| Systematic products (managed futures, factor ETFs) | Trend, carry, factors | Fees often well above index funds [I, check each product] | Strategy-specific; long losing spells | Low | Mixed after fees |
| Self-managed systematic (a few ETFs, simple rules) | Same as the products | Trading and tax drag; own time | Same plus implementation error | Moderate | Same as the strategy |
| Complex active system (single-stock alpha, ML, events) | Claimed alpha | Data, costs, turnover, taxes, much time | Model failure, crowding | High | Weak for individuals [E: Barber-Odean; Barber et al 2014; SPIVA; our Stage 1-2] |

## 5. Break-even: is active development worth it?

The question: how much extra return per year must a system earn just to pay for itself?

Required extra return = annual operating cost ÷ capital [C]. Operating cost includes data, any
paid tools and, if Brian counts it, his time. The scenarios below are illustrative; the hourly
values are placeholders, not an estimate of his time.

| Scenario | Annual cost | $10k | $50k | $100k | $500k | $1M |
|---|---|---|---|---|---|---|
| Hobby: time not counted, no paid tools | $0 | 0% | 0% | 0% | 0% | 0% |
| Light upkeep: 50 h × $50 + $300 tools | $2,800 | 28% | 5.6% | 2.8% | 0.56% | 0.28% |
| Active: 250 h × $50 + $300 | $12,800 | 128% | 25.6% | 12.8% | 2.56% | 1.28% |
| Active plus paid data: 250 h × $50 + $3,000 | $15,500 | 155% | 31% | 15.5% | 3.1% | 1.55% |
| Active, time at $100/h: 250 h × $100 + $300 | $25,300 | 253% | 50.6% | 25.3% | 5.06% | 2.53% |

And the other way round: a genuine 1% a year edge is worth $100, $500, $1,000, $5,000 and
$10,000 a year at those capital levels [C].

How long it takes to know whether an edge is real (years for t = 2 against zero, assuming the
edge is stable): information ratio 0.1 → 400 years; 0.2 → 100; 0.3 → 44; 0.5 → 16; 0.75 → 7;
1.0 → 4 [C]. Published anomalies after costs and decay are typically at the low end of this
range [I].

Taxes, under placeholder rates (7% pre-tax, 30 years): buy and hold ends at 6.50% a year after
tax; realising all gains yearly at 15% gives 5.95%; at 35% gives 4.55%. A short-term strategy in
a taxable account needs about 3 points a year more before tax just to tie with buy and hold [C].

Behaviour: a 1.2-point gap on a 7% return over 30 years leaves final wealth about 29% lower [C].

[I] Reading:

- At $10k-$100k, an active system with counted time cannot pay for itself; only a hobby framing
  (time not counted) makes it free, and then its value is education, not return.
- At $500k-$1M, a light, low-turnover system (a rebalancing and tax engine, perhaps a trend
  sleeve) can plausibly cover a 0.3-0.6% bar if it saves fees or taxes. A full active research
  operation needs 1.3-5% a year of reliable edge, which none of our 28 research lines showed (the
  best net results were a few hundredths of a percent a month and statistically indistinguishable
  from zero; no line rose above evidence level 1).
- The reliable gains (avoiding fees, avoiding the behaviour gap, deferring taxes) are worth
  0.5-1.5 points a year to a typical investor [E for each piece; I for the sum] and need little
  maintenance.

## 6. Inputs only Brian can give

These are needed before any number above becomes a decision. None is assumed.

1. Rough investable capital bracket (the table's five columns are enough).
2. How much is in taxable accounts versus tax-advantaged accounts (401k, IRA, Roth).
3. Investment horizon and any money needed within five years.
4. The largest peak-to-trough loss he would hold through without selling.
5. Whether leverage or futures are acceptable at all.
6. How he values his time on this project: as a cost, or as a hobby and learning investment.
7. Tax bracket, roughly (for whether tax management is worth automating).
