# Proposed profitability roadmap

Revision 1, 2026-12-19. Part of the profitability-first review. At most three directions, in
order. None starts without Brian's approval; none involves trading, purchases or a new backtest
on consumed windows. Tags as in `SOURCES_OF_SYSTEMATIC_RETURNS.md`. General research, not
personal financial or tax advice.

Guiding rule [I]: answer the cheapest decision-relevant question first, and stop as soon as the
answer is "a product already does this" or "the benefit is smaller than the cost".

## Direction 1. Policy portfolio plus a cost, tax and behaviour engine

- **Economic hypothesis:** for an individual, the largest reliable gain over a typical setup comes
  from holding a low-cost diversified portfolio at the right risk level and avoiding fees, the
  behaviour gap and unnecessary taxes.
- **Source of profit:** the equity and term premia (collected, not predicted), plus avoided costs:
  fees [E: French 2008, about 0.67% a year], behaviour gap [E: 1.2 points a year], tax deferral and
  loss harvesting in taxable accounts [E: about 0.8-1.1% a year early on, before costs; C: deferral].
- **Why first:** highest certainty, lowest cost, needs no prediction, and it sets the benchmark
  every later idea must beat.
- **Simplest version:** a written policy (asset mix set by his drawdown tolerance; rebalancing
  bands; contribution schedule) followed by hand, or a target-date fund or robo account.
- **Benchmark:** the same mix in a target-date fund or robo-advisor at its published fee, after tax.
- **Data and infrastructure:** his own holdings, cost basis and account types (kept private, never
  in the public repo); daily ETF prices we already collect. No paid data.
- **Minimum viable experiment (no trading):** a one-off private report on his current setup:
  1. current asset mix versus the policy mix at his stated risk level;
  2. annual fees paid (fund expense ratios, advisory fees, trading costs);
  3. realised gains and their tax rate over the last year or two;
  4. unrealised losses available for harvesting, and wash-sale exposure;
  5. what share is taxable versus tax-advantaged.
  The output is a dollar figure: avoidable cost and tax drag per year, versus what a robo would
  charge to remove it.
- **Effort:** a few days for the report; perhaps two to four weeks for an automation engine if the
  report justifies it; then about an hour a month to run [A].
- **Failure modes:** his setup is already low-cost and tax-advantaged, so the gap is near zero;
  wash-sale errors across accounts; spending time to save less than a robo fee.
- **Economic acceptance criterion (for building the engine):** the measured avoidable drag,
  minus what a robo or target-date fund would cost to remove it, exceeds the value he puts on the
  build and upkeep time (the break-even table in `ECONOMIC_OBJECTIVES_AND_BENCHMARKS.md`).
- **Stopping criteria:** stop building and adopt a product if (a) the drag is below a robo's fee,
  or (b) most assets are tax-advantaged and the tax part is worth near zero, or (c) the build passes
  its time budget (suggested four weeks).
- **What would justify more resources:** a material taxable balance with recurring contributions,
  where harvesting and lot selection keep paying [I].

## Direction 2. Desk review: does a small trend sleeve improve the whole portfolio?

- **Economic hypothesis:** a trend-following sleeve gains in long bear markets often enough to
  reduce the portfolio's worst drawdowns by more than its fees, taxes and drag in calm years.
- **Source of profit:** time-series momentum; mostly the crisis-period payoff.
- **Why second:** the only diversifying mechanism with a long record that our own data hinted at
  (H-1: +14.9% in 2008 versus −16.8%), and the only line we measured standalone when its case is
  as a portfolio component [E, project; I].
- **Simplest version:** a managed-futures ETF at 5-15% of the portfolio [A, illustrative range],
  or a simple monthly trend rule on 4-6 liquid ETFs in a tax-advantaged account.
- **Benchmark:** the direction 1 policy portfolio without the sleeve.
- **Data and infrastructure:** published long-run trend series (for example the AQR time-series
  momentum dataset) and published product histories; Ken French and FRED series we already use.
  No paid data.
- **Minimum viable experiment (no new backtest on consumed windows):** a written comparison from
  published series: drawdown depth and recovery time of the policy portfolio with and without a
  sleeve in the major crises the published data cover, and the long calm stretches; then subtract
  realistic product fees or self-run costs. This uses other people's long series, not a new search
  over our windows, so it adds no new data mining [I].
- **Effort:** one to two weeks [A].
- **Failure modes:** published series are gross of real-world costs and come from managers who
  sell the strategy; product fees eat the benefit; the sleeve is too small to matter or too large
  to hold through a bad decade.
- **Economic acceptance criterion:** at the chosen sleeve size, the after-fee, after-tax growth of
  the whole portfolio is not materially lower than the benchmark while the worst drawdown is
  materially shallower, by an amount Brian says he values (it follows from his drawdown limit).
- **Stopping criteria:** stop if the benefit depends on one or two episodes, or disappears after
  fees, or needs a sleeve size he would not hold through a five-year losing spell.
- **What would justify more resources:** a clear drawdown benefit at a sleeve size he accepts;
  then, and only then, a choice between an ETF and a self-run rule.

## Direction 3. Keep the cheap options; stop the rest

- **Economic hypothesis:** none new. The existing forward records (D-0 volatility premium, from
  2027-01-04; H-E2 8-K events, from 2027-02-01) cost little and may give an independent answer by
  2030.
- **Simplest version:** run the monthly D-0 script and the nightly H-E2 collector as already
  frozen; change nothing.
- **Acceptance and stopping:** drop H-E2 if the nightly collector costs more than a few minutes a
  week or keeps failing; drop either record if its first frozen look (January 2030 or later) fails.
- **Also in this direction:** archive the research code and documents as they stand; no further
  work on them aimed at education or publication.
- **Optional, low priority:** a one-page desk note on factor-tilt ETFs and modest leverage, only
  if directions 1 and 2 are done and he asks. Both are judged unattractive as starting points
  (opportunity map D and E).

## What stops now

- New single-stock, event, text and ML alpha research on historical data.
- New validation or inference infrastructure.
- Stage 3 as previously framed (bounded B+D).
- IC, R², QLIKE or significance as acceptance criteria. Economic acceptance only.

## Staging

1. Brian gives the rough inputs (capital bracket, account mix, horizon, drawdown limit, leverage
   yes or no, time as cost or hobby).
2. Direction 1 report. Decision: product, hand-run policy, or build the engine.
3. Direction 2 desk review, in parallel or after. Decision: sleeve or no sleeve, and how.
4. Direction 3 runs in the background throughout.

At every step "adopt a product and stop building" is an acceptable and possibly best outcome.
