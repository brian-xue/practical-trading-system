# Experiment 4 practical decision framework

A short procedure for an individual investor who has cash to invest, receives income and wants
to grow wealth. Each step cites the evidence behind it. All numbers are from synthetic markets
(`FAILURE_MODES.md` section 2); they show sizes and directions, not forecasts.

## Step 0. Separate the three kinds of cash first

| Cash | Purpose | Rule |
|---|---|---|
| Emergency fund | Pay living costs through a job loss or a large expense | Outside the investment account. Never used to buy dips. Size it to income risk, not to market views. |
| Money needed within a few years | A known spending date | Not part of the risky allocation; match it to the date. |
| Investment capital | Long-term growth | Everything below applies to this money only. |

Scenario D showed why the split matters: job loss can arrive when markets fall, and cash that
has to cover both roles is not there for either (`EXPLORATION_RESULTS.md` section 4). The split
is about liquidity; it does not change the tactical result, since a reserve loses about the same
with or without job loss tied to downturns (`CORRECTIONS_V2.md` section 4).

## Step 1. Set the strategic allocation, not a deployment schedule

Choose the long-run share of investment capital in risky assets once, from risk tolerance and
the plan's horizon. A temporary schedule is not a substitute: for any investor whose comfortable
allocation is below 100% equity, a fixed lower allocation gives a better risk-return trade-off
than a schedule that starts at 0 and ends at 100% (`MATH_FOUNDATIONS.md` section 5). Experiment 4
did not choose this allocation; it is Brian's decision.

## Step 2. Invest available investment capital on arrival

With no validated predictive information this is the default (H1a, H2a, H2b Worse).

| Choice | Expected cost after 5 years (A1, +5% premium) | What it buys |
|---|---|---|
| Invest now | 0 | |
| Spread over 3 months | −0.2 log points, within the margin (H1c) | A smaller worst case in the first quarter; acceptable as a comfort choice |
| Spread over 12 months | −1.2 (H1a) | Less exposure for a year; a risk preference, not a better strategy |
| Wait for a 10% dip below today | −8.3 (H2a) | 39% of paths never invest in 5 years |
| Wait for a 10% dip, buy anyway after 12 months | −2.4 (H2b) | Buys above today's price on about half of paths |

If spreading makes it easier to stay invested, keep it short (3 months or less) and front-load it
(half now, the rest over the following months costs about a third as much as equal 12-month
installments).

## Step 3. Invest each contribution when it arrives

- Do not hold back part of each contribution as a tactical reserve (H3a, H4, H5, H7 Worse). A 10%
  reserve cost about 0.8 to 0.9 log points over 10 years in A1 and more over longer horizons,
  with or without job loss that coincides with downturns.
- Batching contributions every 2 or 3 months pays only when a fixed fee is about 1% or more of each
  purchase (a $1 fee on a $100 purchase). With fractional shares and no minimum fee, each month of
  delay costs about 0.3 log points per decade of saving.

## Step 4. Use contributions to rebalance

- Sell only when an asset is outside a band (5 points was tested), or not at all while
  contributions are large. This selling rule is what saves trading cost, sales and realised gains.
- Send each contribution to the assets furthest below target (water-filling) before any sale.
  This is what keeps the mix close to target: with no selling it halved tracking error at $120k
  (`CORRECTIONS_V2.md` section 5). This kept tracking error at
  0.25 to 0.45% for portfolios from $12k to $1.2M with less than one sale a year, against 13 to 23
  sales a year for monthly calendar rebalancing, with no loss of terminal wealth (H6a, H6b
  Equivalent).
- Contributions alone are enough while they are at least about 10% of wealth a year. Below that,
  keep the band rule. The feasibility check is `MATH_FOUNDATIONS.md` (11.1).
- For a small account with whole shares and a minimum fee, put each month's contribution into the
  single most underweight asset (H9: +0.46 log points over 5 years, mostly saved fees and less
  idle cash).

## Step 5. Only then consider conditional rules

A conditional rule (dip buying, reserves, signal gates) needs evidence that its signal predicts
returns, tested outside the data used to build it. The synthetic thresholds were:

- a daily regime signal with at least about 60% accuracy and independent errors (H8b Better, H8c
  at 55% Equivalent) in regimes lasting hundreds of sessions, which after 21-session smoothing
  identifies the regime 86% of the time against a 72% base rate; persistent errors halve the
  value. These are properties of the synthetic design, not a threshold for real forecasts;
- a valuation estimate whose error is well below half of the true deviation's spread (H8d at one
  spread Equivalent).

Experiment 3's power analysis found that a ten-year test detects only strong mean reversion. So
treat any conditional rule as a research hypothesis, not a default, until such evidence exists.

## Step 6. Know what the choice is for

| If the worry is... | The tool | Not this |
|---|---|---|
| Losing a lot right after investing | A lower strategic allocation, or a short front-loaded schedule | A long schedule or waiting for a dip |
| Regret if the market falls tomorrow | A 3-month schedule (costs little) | Waiting for a dip (costs a lot when it never comes) |
| Needing money in a downturn | An emergency fund outside the account | A tactical reserve inside it |
| Trading costs and taxes from rebalancing | Contribution-first rebalancing with a band | Calendar rebalancing |
| Wanting to "buy low" | Monthly contributions already buy more shares when prices are low | Holding back contributions |
