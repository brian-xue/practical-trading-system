# Profitability review: illustrative calculations

All inputs are assumptions. No market data is read; nothing here is a backtest.

## 1. Break-even extra return to cover operating cost

Required extra net return a year = (cash cost + hours x value of an hour) / capital.

| Scenario | $10,000 | $50,000 | $100,000 | $500,000 | $1,000,000 |
|---|---|---|---|---|---|
| Hobby: 50 h, time valued at $0, $0 cash ($0/yr) | 0 | 0 | 0 | 0 | 0 |
| Light upkeep: 50 h at $50/h, $300 cash ($2,800/yr) | 28.00% | 5.60% | 2.80% | 0.56% | 0.28% |
| Active research: 250 h at $50/h, $300 cash ($12,800/yr) | 128.00% | 25.60% | 12.80% | 2.56% | 1.28% |
| Active research: 250 h at $100/h, $300 cash ($25,300/yr) | 253.00% | 50.60% | 25.30% | 5.06% | 2.53% |
| Active + paid data: 250 h at $50/h, $3,000 cash ($15,500/yr) | 155.00% | 31.00% | 15.50% | 3.10% | 1.55% |

Dollar value of a 1% a year net edge: $10,000 -> $100, $50,000 -> $500, $100,000 -> $1,000, $500,000 -> $5,000, $1,000,000 -> $10,000

## 2. Years of live record needed to tell an edge from luck

t = IR x sqrt(years); years for t = 2 is (2 / IR)^2 (iid annual returns assumed).

| Information ratio | Years for t = 2 | Years for t = 3 |
|---|---|---|
| 0.1 | 400 | 900 |
| 0.2 | 100 | 225 |
| 0.3 | 44 | 100 |
| 0.5 | 16 | 36 |
| 0.75 | 7 | 16 |
| 1.0 | 4 | 9 |

## 3. Leverage and long-run growth under parameter uncertainty

Log growth g(f) = r + f*(mu - r) - f^2 sigma^2 / 2 (continuous approximation).
Assumed: cash r = 1% real, sigma = 17%. The premium mu - r is unknown; three cases.

| True premium | Growth-optimal f | g at f = 0.5 | g at f = 1.0 | g at f = 1.5 | g at f = 2.0 |
|---|---|---|---|---|---|
| 2.00% | 0.69 | 1.64% | 1.55% | 0.75% | -0.78% |
| 4.00% | 1.38 | 2.64% | 3.55% | 3.75% | 3.22% |
| 6.00% | 2.08 | 3.64% | 5.55% | 6.75% | 7.22% |

Borrowing is assumed at the cash rate, which is optimistic for an individual.
Reading: at a 2% premium, 2x leverage grows slower than cash; at 4%, 2x is below 1x and
1.5x adds 0.2 points. Leverage pays only if the premium is large and sigma is known.

## 4. Tax drag of turnover in a taxable account (illustration, not tax advice)

Assumed: 7% a year pre-tax return, 30 years, $100 start. Short-term rate 35%,
long-term rate 15% (rates are placeholders; the actual ones depend on the investor).

| Approach | Ending value | Equivalent after-tax return |
|---|---|---|
| Buy and hold, pay 15% once at the end | $662 | 6.50% |
| All gains realised yearly at 15% (long-term) | $566 | 5.95% |
| All gains realised yearly at 35% (short-term) | $380 | 4.55% |

A short-term trading strategy must beat buy and hold by about 3.00% a year pre-tax just to tie,
under these placeholder rates. In a tax-advantaged account this gap disappears.

## 5. What a measured behaviour gap costs over time

Morningstar (Mind the Gap 2026): investors earned 1.2 points a year less than their funds
over 2016-2025. Effect of a 1.2-point gap on a 7% return over 30 years:

Ending multiple 7.0%: 7.61x; 5.8%: 5.43x; shortfall 28.71% of final wealth.

