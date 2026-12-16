# E-RR: residual reversal execution and cost pilot (pre-registration)

Written 2026-12-16, before any residual-reversal score or return was computed on real data.
Plan: STAGE_2_RESEARCH_PLAN rev 4, Track E, "residual reversal as features plus a cost pilot".

## Question

Can the Avellaneda and Lee (2010) daily residual-reversal rule survive our execution and cost
assumptions on S&P 500 point-in-time members? This judges implementation viability, not
confirmation of an edge. A pass does not make the rule a candidate; it only says the daily
version is worth carrying into Track E as a feature set and that daily trading is not ruled out
by costs. A fail says the daily rule is not implementable at our costs; the residual features
may still be used by Track E models at weekly or monthly rebalancing (that is a separate,
pre-registered experiment).

## Data and window

- Snapshot `latest:sp500_daily_v1` (Alpaca SIP, adjustment=all; point-in-time membership
  spells; rules of `src/pts/data/panel.py`: real bar, 252 bars of history, reused tickers split).
- Discovery window only. Data from 2016-01-04 to 2021-12-31; the first score needs 252 daily
  returns, so decisions start in early 2017. `stage: 2`, purpose `research`; the locked check
  refuses any data after 2021-12-31.

## Scores (src/pts/features/residual.py), the paper's parameters, nothing tuned

- Factors: top 15 eigenportfolios of the 252-day correlation matrix of daily returns (stocks
  with a full window).
- Residuals: each eligible stock's last 60 returns regressed on the factor returns with an
  intercept.
- OU fit: AR(1) on cumulative residuals; kappa = -ln(b)*252, m = a/(1-b),
  sigma_eq = sqrt(var(e)/(1-b^2)). Scored only if 0 < b < 1 and kappa > 252/30.
- s = -(m - cross-sectional mean of m)/sigma_eq.
- Rule: open long s < -1.25, open short s > +1.25, close long s > -0.50, close short
  s < +0.75; a position closes when its stock has no score (left the index, no bar, or too slow).

## Portfolio

- Capital $100,000. Each open position is +-1% of capital, held at constant weight (traded back
  to 1% daily). Hedged daily with SPY by each stock's 60-day beta to SPY (OLS, data through the
  decision close).
- Returns are P&L over capital with no interest on capital (dollar-neutral, self-financing).

## Fill conventions (three trials)

1. `same_close`: trade at the decision close. Reference only: not achievable.
2. `next_open`: trade at the next open. Old weights earn the overnight return, new weights the
   intraday return.
3. `next_close`: trade at the next close (weights shifted one session).

## Costs

- H-2 cost model: stock half-spread 3 bps, SPY 1 bp, square-root impact with coefficient 0.1
  times 20-day volatility times sqrt(trade / 20-day average dollar volume), on every trade
  including the daily trade back to constant weight and hedge changes.
- Borrow: 0.5% a year on short stock notional (general collateral; hard-to-borrow names not
  modelled, stated as a limit).

## Measures (per convention)

Gross and net annual mean, volatility and Sharpe; Newey-West t of the daily net mean (lag 5);
annual turnover; average long and short positions; cost and borrow drag; break-even stock
half-spread (the half-spread that takes the net mean to zero, other costs kept); net Sharpe by
year; correlation of daily net returns with SPY.

## Reading (fixed now)

- Viable: `next_open` or `next_close` net Sharpe >= 0.5. Then the daily rule stays a Track E
  input and its cost assumptions get a pre-registered check on the locked window later.
- Not viable otherwise. `same_close` is reported for reference and never decides.
- Also reported, not decisive: how much of the same-close gross return survives one session of
  delay.

## Trials

Three ledger trials, hypothesis `E-RR`, one per fill convention, all logged whatever the result.
No parameter changes after the run; any change is a new trial with its own pre-registration.

## Limits

No hard-to-borrow data; no intraday prices beyond open and close; constant 1% weights rather
than the paper's leverage; S&P 500 not the paper's universe; delisted holdings closed at their
last bar.
