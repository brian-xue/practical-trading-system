# 07 Small accounts: what is feasible from $5,000 to $100,000

**Below about $25,000, the number of names and the trading habit matter more than the sizing method.** The whole gain that a
better method might bring, a quarter of a point a year, is $12.50 on $5,000 and $62.50 on $25,000.

The account sizes are research scenarios. They say nothing about Brian's finances. All results are calculated or simulated, with no market data.
Share prices are drawn around a median of $120, and 75% is meant to be invested in equal positions.

## Whole shares

| Account | Names | Position | Chance that a name is unaffordable | Actually invested (aim 75%) | Tracking error a year |
|---|---|---|---|---|---|
| $5,000 | 5 | $750 | 6% | 72% | 1.1% |
| $5,000 | 10 | $375 | 30% | 69% | 1.7% |
| $5,000 | 20 | $188 | **93%** | 51% | 2.6% |
| $10,000 | 10 | $750 | 6% | 72% | 0.8% |
| $10,000 | 20 | $375 | 43% | 67% | 1.3% |
| $25,000 | 10 | $1,875 | 0.5% | 74% | 0.3% |
| $25,000 | 20 | $938 | 4% | 72% | 0.5% |
| $50,000 | 20 | $1,875 | 0.2% | 74% | 0.2% |
| $100,000 | 20 | $3,750 | 0% | 74% | 0.1% |

Fractional shares remove this problem, where the broker offers them for the name. They don't work with every order type, and a transfer to another broker
may force a sale. Check both before relying on them.

## Diversification comes first

Twenty simulated years in the mixed market, equal weight, starting from 1:

| Names | Mean wealth | Median wealth | Worst 5% | Typical largest fall | Chance of ever being down by half |
|---|---|---|---|---|---|
| 1 | 4.4 | **0.8** | 0.04 | 82% | 68% |
| 3 | 4.1 | 2.0 | 0.20 | 66% | 35% |
| 5 | 4.4 | 2.3 | 0.33 | 59% | 27% |
| 10 | 4.5 | 2.6 | 0.45 | 54% | 18% |
| 20 | 4.5 | 2.6 | 0.52 | 50% | 14% |
| 40 | 4.9 | 2.8 | 0.62 | 48% | 11% |

**Average wealth hardly changes. Typical wealth triples.** Most of the gain arrives by ten names; the worst cases keep improving after that. A
single broad fund gives the last row's benefit at any account size, and is the natural base for a small account. Single stocks
then sit beside it as an active sleeve.

## What a better method is worth in dollars

| Account | 0.25 points a year | 2% held back in cash | Monthly equal weight at 10 bp | Forecast Kelly at 10 bp | Gain needed to pay for 2 hours a month at $20 |
|---|---|---|---|---|---|
| $5,000 | $12.50 | $4 | $4 | $60 | 9.6% a year |
| $10,000 | $25 | $8 | $9 | $120 | 4.8% |
| $25,000 | $62.50 | $20 | $22 | $300 | 1.9% |
| $50,000 | $125 | $40 | $43 | $600 | 1.0% |
| $100,000 | $250 | $80 | $86 | $1,200 | 0.5% |

The cash column assumes a 4% premium. Commission is taken as zero and 10 basis points is the cost of each dollar traded. The $20 is a scenario. If the work is a hobby or a way to learn, the last column doesn't
apply; then the reason to do it is learning and not the return.

## Limits that a small account can actually follow

| Item | Workable | Why |
|---|---|---|
| Smallest position worth its attention | About 2% of the account or $500, whichever is larger | At 2%, a 50% loss is 1% of the account; smaller positions change nothing |
| Cash buffer | 1-2% | Phase 5 uses 1% for price moves between decision and fill |
| Review | Monthly look, trades only at limits or once a year | Phase 4: partial or monthly trading above about 13 bp |
| Event check | Only when one report could cost more than the loss budget | From Part 1: position above about three times the budget |
| Rebalancing | With new money first | Phase 4 Experiment 4: no sales and no return cost |
| Spread | Limit orders in liquid names; skip names with spreads above about 0.3% | One round trip then costs more than a year of 0.25 points |

The first, third and last rows are judgement, not test results.

## By size

- **$5,000 to $10,000.** A fund plus at most three to five small single-stock positions. No covariance model, no Kelly, no monthly resets. The value is a dated record of decisions.
- **$25,000.** Ten names are feasible in whole shares. Caps on names and themes become useful. Nothing more complex pays.
- **$50,000 to $100,000.** All simple methods are feasible. An automated inverse-volatility or equal-risk split costs nothing once built, and was
  *equivalent* to equal weight in simulation. Choose it only if the code already exists.

Taxes are left out. In a taxable account, monthly resets and forecast-driven trading would look worse than they do here.
