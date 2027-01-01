# 04 Practical uses for a small account that only buys shares

2027-01-01. Times and effort are assumptions [A] unless marked. "Brian's time" is the scarce cost, so
it is listed first. All examples use an invented stock.

## At a glance

| Use | Decision it can change | Benchmark to beat | Brian's time | Decision |
|---|---|---|---|---|
| 1. Earnings-move line | Shares held through a report | Past moves, shrunk | About 5 minutes per report | **Proceed**, hand readings |
| 2. Implied range check | Width of our scenarios | Range from past volatility | 2 minutes per research card | **Revise**: add to 1 |
| 3. Large-fall estimate | Maximum position size | Stock's own volatility | Needs index chains too | **Defer** |
| 4. Volatility input | Volatility forecast over a month | HAR | None, but needs a daily feed | **Defer** |
| 5. Borrow-cost warning | Whether to look harder before buying | Published short interest | 2 minutes per card | **Defer** |
| 6. Market timing | Total exposure | Doing nothing | - | **Abandon** |
| 7. Direction signals | Buy or sell | Doing nothing | - | **Abandon** |
| 8. Entry and exit timing | Trade date | Calendar reminder | - | **Abandon** |

## 1. Earnings-move line on the card

**What options add.** The size of move the market is paying for at *this* report. Past moves can't
show that this quarter is unusual.

**How it would look.** Invented stock ZZZ, a 12% position, reports tomorrow after the close. Example
budget: about 24 reports in 25 should cost less than 1% of the account.

| | Move size (SD) | Largest position for the budget |
|---|---|---|
| Past moves only, shrunk | 5.5% | 11.0% |
| Options only (average move 6.0%, converted) | 8.5% | 7.1% |
| **Blend, equal weight in logs** | **6.8%** | **8.9%** |

Rule used [A]: largest position = budget / (1.65 x SD). The budget is a **loss quantile**, not a
maximum. If the SD is right, the loss passes it in 3% to 5% of reports, depending on the shape of the
moves. The average of those worse losses is 1.2 to 1.9 times the budget. With a realistic error in the SD
the chance is 4% to 6%. The card shows these numbers, and the whole position as the most that can be
lost. Brian decides.

| Question | Answer |
|---|---|
| Equity-only benchmark | Last eight absolute moves, shrunk halfway to the average of all holdings |
| Measure of benefit | Did the number change shares held by 20% or more? Were losses beyond the budget smaller than with the benchmark rule *at the same average exposure*? |
| Data needed | Four quotes (call and put nearest the price, two expiries), stamped before the report, both sides quoted, spread under 25% of the mid price |
| Build | Built: `scripts/p7_earnings_card.py`, guide in document 07 |
| Upkeep | One saved file or a hand reading per holding per report; no daily job |
| Running cost | $0 |
| Shortest realistic evaluation | **Usefulness:** two earnings seasons. **Statistical proof:** 170 to 400 reports for a better forecast score, and 1,250 to 8,270 for smaller or fewer losses [C on A]; out of reach for a personal account |
| Abandon if | After two seasons it changed no position; or Brian's positions are all below about three times the budget; or a flat position cap does the same job |

**When not to use it.** Names with only monthly expiries get a range, not a number. If a second big
event falls before the first expiry, the card says so and gives no size.

**Also useful.** If the volatility hump sits after a later expiry than the expected report date, flag
"check the report date" [I].

## 2. Implied range as a check on our scenarios

**What options add.** An outside view of how wide the outcome range is over 3 to 12 months. This is
the clearest way to support future AI-assisted research, because written scenarios tend to be too
narrow.

**Card line.** "Options price a one-standard-deviation range of $78 to $128 in a year. Your bear and
bull cases are $95 and $115. What makes you that sure?"

| Question | Answer |
|---|---|
| Equity-only benchmark | The same range from the past year's volatility |
| Decision | Widen the scenarios, or write the reason for not widening |
| Measure | Share of outcomes inside the written 80% range, with and without the check; until then, whether the line led to an edit |
| Data needed | At-the-money volatility at one long expiry; low precision is enough |
| Cost | Two minutes per card |
| Shortest realistic evaluation | 12 months for a one-year range, and about 50 resolved ranges to see a large calibration error [A] |
| Abandon if | Ignored on ten cards in a row, or ranges were already wide enough |

**Guard.** The range contains an insurance premium and says nothing about direction. It must be shown
*after* our scenarios are written, so it can't anchor them. This keeps judgement independent, as the
Track A rule does.

## 3. Chance of a large fall

**What options add.** A level for "how likely is the stock to be 20% down *at the end of* a year" from
stock and index options (Martin and Shi). It doesn't cover a fall that recovers before then. The evidence is good for S&P 500 members.

| Question | Answer |
|---|---|
| Equity-only benchmark | Past frequency of such falls among stocks with similar realized volatility |
| Decision | Maximum position size, or leaving a name out |
| Data needed | Full strike range for the stock and the index at the same expiry. Wide far-out-of-the-money quotes matter here, unlike use 1 |
| Cost | More code, two chains per name, yearly review |
| Shortest realistic evaluation | About 116 independent name-years to see that a high-risk half falls more often than a low-risk half (25% against 8%) [C]. Names fall together, so really more |
| Abandon if | It ranks our names the same way as plain volatility does |

**Why defer.** The cheap test comes first: rank 30 names by both measures on one day. If the order is
nearly the same, stop there. That needs the same data check to pass.

## 4. Implied volatility beside HAR

**What options add.** A modest gain over one week to one month, mostly from knowing scheduled events.

| Question | Answer |
|---|---|
| Benchmark | HAR, as in H-3, plus a dummy for report days |
| Decision | None today. Our sizing rules do not use a one-month single-stock volatility |
| Data needed | Daily history for each name, two years or more |
| Cost | A daily job, which this round excludes |
| Shortest realistic evaluation | Two years |
| Abandon if | The gain over HAR plus an event dummy is below 2% of loss |

## 5. Borrow-cost warning

**What options add.** When borrowing a stock is expensive, the option-implied forward sits well below
the share price plus interest. Heavily shorted stocks have tended to do worse, and brokers rarely
show retail buyers the fee.

| Question | Answer |
|---|---|
| Benchmark | Exchange short-interest reports, twice a month and free |
| Decision | Read the short case before buying |
| Data needed | Known dividends and same-time prices; a small mismatch looks like a fee |
| Shortest realistic evaluation | Not worth testing alone: few large names would ever trigger it |
| Abandon if | No name on our list triggers it in a year |

## 6 to 8. Abandoned uses

- **Market timing** from VIX, the variance premium or a volatility target. Our locked check failed (out-of-sample
  forecast R² of -9.4%), and real-time versions in the literature usually do worse than holding. The frozen D-0 forward
  record continues untouched, as the one remaining test.
- **Direction** from skew, call-put spreads, unusual volume, open interest or dealer gamma. Someone
  who only buys shares can't earn the short side, where much of the effect sits. Free feeds lack the
  buyer-or-seller split that the best-known study used. One 2026 study still finds two volatility
  signals significant, so this would be worth reopening if that result survives costs and borrow fees.
- **Entry and exit timing** from term structure. We found no support. Knowing the report date gives
  the same benefit for free.

## Suggested order

Use 1, with use 2 as a second line on the same card. Use 3's one-day ranking test only if those two
are in use after two seasons. Nothing else.
