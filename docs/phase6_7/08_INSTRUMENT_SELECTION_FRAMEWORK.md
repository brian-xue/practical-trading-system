# 08 Stock-versus-options instrument selection framework

Phase 6/7 research round, revision 1, 2026-12-29. Tags: [E] published measurement, [C] calculation
(`scripts/p6p7_calcs.py`, `src/pts/research/options_econ.py`, output `results/p6p7_calcs.json`),
[A] assumption, [I] interpretation, [S] speculative. Everything in section 3 is a stylised model
with stated assumptions. It shows mechanisms and sign changes; it is not an estimate of what any
real instrument will return.

## 1. The question

Independent research produces a view about a company. Which instrument, if any, should carry it?
The candidates are stock, sector ETF, long call (at the money or out of the money), call spread,
protective structures (stock plus put, collar), cash, and no position. "Cash" and "no position"
differ only in what the money would otherwise do: here cash means the account's risk-free rate,
and "no position" means the money stays in whatever passive holding Brian already has.

## 2. From a business forecast to an instrument decision

The chain has six links. A break in any one of them can turn a correct business forecast into a
losing investment.

1. **Business forecast → outcome distribution.** Write the forecast as a distribution of a few
   value-driving numbers (revenue in year N, margin, reinvestment), not a point. A view is
   "differentiated" only where our distribution differs from the one implied by the price (link 3).
2. **Outcome distribution → value distribution.** Convert each outcome into a per-share value with
   the same DCF or multiple the market uses (doc 03). Most of the uncertainty lives here: a terminal
   multiple assumption moves value more than a revenue beat does.
3. **What the price implies.** Reverse DCF: find the growth, margin or terminal multiple that makes
   today's price fair (section 4).
4. **What option prices imply.** The implied move for the next event, the implied volatility for the
   horizon, and skew. These say how much movement the market already pays for. A view about
   *direction* is compared with the stock price; a view about *magnitude* is compared with implied
   volatility.
5. **Timing.** When will the market find out? A view resolved by a catalyst after the option
   expires is worth nothing in that option, however right it is.
6. **Instrument choice under a risk budget.** Choose the instrument that gives the highest expected
   log growth of the whole account at equal tail risk, after costs, or choose nothing.

## 3. Calculations [C]

### 3.1 Model

`ThesisWorld` [A]: the stock follows a diffusion (σ 35%, drift 8%, risk-free 4%) plus one catalyst
jump at a random time inside a window. If the thesis is right the jump is +35%, if wrong −25%. The
market's own probability that the thesis is right is the probability that makes the jump worth zero
in expectation: 41.7%. "p = market" is therefore *no differentiated view*. A sector ETF holds the
stock at 6% weight with 22% volatility and 0.6 correlation.

Options are priced with Black-Scholes at an implied volatility expressed as a ratio to "fair": the
diffusion variance plus the jump variance at the market's own probability, scaled by the chance the
catalyst lands before expiry. A ratio of 1.0 means the options are priced fairly for someone with no
view. A ratio above 1 means the options embed a volatility risk premium. Costs [A]: option half
spread 3% of premium, $0.65 per contract, stock 2 bp.

Every instrument is sized to the same tail risk: the allocation at which the instrument's 5%
conditional loss (CVaR) costs 1% of the account. The ranking metric is the mean log growth of the
account at that size. 100,000 paths per cell, 96 cells.

### 3.2 Results

| Situation | Best at equal tail risk | Why |
|---|---|---|
| No view (p = market), options fairly priced (ratio 1.0) | Sector ETF (all 18 no-view cells at ratio ≥ 1.0) | Diversification. Options and stock carry the same expected jump as the ETF but much more variance |
| No view, options cheap (ratio 0.9) | OTM call | Cheap volatility, not the forecast |
| View p = 0.6, catalyst inside expiry, ratio ≤ 1.0 | OTM 120 call, then ATM call | The view is concentrated in a jump that the option captures with convexity |
| View p = 0.6, ratio 1.2 | Protective put or stock | Expensive options eat the edge |
| View p = 0.6, ratio 1.5 | Stock | Options are now expensive leverage |
| Any view, catalyst window 0.5-2 years, 6-month expiry | Sector ETF | Probability the catalyst lands before expiry is 0: the view never reaches the option |

Selected numbers (p = 0.6, catalyst window 0.25-0.75 years, 1-year expiry, fair IV ratio 1.0):

| Instrument | Mean return on capital | Probability of loss | 5% CVaR |
|---|---|---|---|
| Stock | +16.1% | 45% | −61% |
| Sector ETF | +4.8% | 46% | −36% |
| ATM call | +47% | 58% | −104% |
| OTM 120 call | +56% | 66% | −104% |
| Call spread 100/130 | +16% | 51% | −104% |
| Stock + 90 put | +10.6% | 54% | −24% |
| Collar 90/120 | +2.4% | 44% | −15% |

(Returns are in excess of cash. A CVaR below −100% is the premium plus costs.)

Three further findings matter more than the ranking.

- **A correct forecast does not mean a winning option.** In the cells above, given the thesis is
  right *and the stock finishes higher*, the ATM call still loses money on 22-34% of paths and the
  OTM call on 35-62%. The stock rose, but not by more than the premium paid.
- **The view is worth very little when options are fairly priced and the catalyst timing is wide.**
  With the catalyst somewhere in 0.5-2 years, a 1-year call sees it only 34% of the time. The 2-year
  call sees it always but pays for two years of time value.
- **The call spread is weak here because its cap (130) sits below where the right-thesis jump lands
  (135).** A spread is the right tool only when the forecast is a *bounded* move and upside skew is
  expensive. This model has a flat volatility surface; real single-stock upside calls are usually
  cheaper than at-the-money ones, which helps call spreads less than this table suggests.

A positive mean for options with no view at fair IV is not an edge: it is the equity premium
(8% drift versus 4% cash) levered through the option. Empirically, single-stock and especially
index options are priced above fair on average (doc 06, the volatility risk premium), so the
realistic no-view case is ratio 1.0-1.2, where options lose.

### 3.3 The timing problem in numbers

From `options_econ.bs_price` [C]: a 6-month ATM call at 40% IV costs 12.2% of spot. If the stock is
+3% at expiry because the catalyst arrives at month 9, the call loses 75%. The 12-month call costs
17.6% and returns +71% on a +30% move. Paying 5.4% of spot more for six extra months is often the
cheapest insurance against being early.

### 3.4 Embedded leverage

A call equals stock plus a put minus borrowed cash. The time value above carry is the put, which is
insurance bought. An ATM 1-year call costs 9.9% / 15.7% / 25.1% of spot at IV 20 / 35 / 60%, with
embedded leverage of 6.2 / 3.9 / 2.6 and time value above carry of 6.0% / 11.7% / 21.2% of spot per
year [C]. Frazzini and Pedersen ("Embedded Leverage", RAPS 2022) find that securities with high
embedded leverage earn lower risk-adjusted returns, consistent with leverage-constrained investors
overpaying for them [E, checked at publisher abstract].

## 4. Reverse DCF: what the price already assumes

Ten years of constant free-cash-flow growth g, then 2.5% forever, discounted at r. The table gives
the g that makes a given price / FCF multiple fair [C]:

| P/FCF | r = 8% | r = 9% | r = 10% |
|---|---|---|---|
| 15 | −0.3% | 1.8% | 3.8% |
| 20 | 3.4% | 5.7% | 7.7% |
| 25 | 6.3% | 8.6% | 10.7% |
| 30 | 8.6% | 11.0% | 13.2% |
| 40 | 12.3% | 14.8% | 17.1% |
| 60 | 17.6% | 20.3% | 22.7% |
| 80 | 21.4% | 24.2% | 26.7% |
| 100 | 24.4% | 27.3% | 29.9% |
| 150 | 29.9% | 33.0% | 35.8% |

At 40x free cash flow and a 9% discount rate, the price already assumes about 15% compound FCF
growth for a decade. A forecast that the company "will grow fast" is not differentiated; a forecast
of 20% for a decade, with reasons, is. The choice of r moves the implied growth by 2 points either
way, which is why the question is framed as a band, not a point.

## 5. Decision rules [I]

These are working rules for the forward journal (doc 05), not tested trading rules.

1. **No differentiated view → sector ETF, broad index, or no position.** Never options.
2. **Differentiated view on value, no dated catalyst, long horizon → stock.** Options lose to
   theta and timing.
3. **Differentiated view tied to a dated, public catalyst inside a listed expiry, implied
   volatility at or below our forecast volatility → long call or a call one strike out of the
   money, sized to a premium budget.** Choose the expiry after the catalyst, plus a margin.
4. **Same as 3, but implied volatility clearly above our forecast → stock, or stock plus a put if
   the downside is the worry.**
5. **The view is about the size of the move, not the direction (event magnitude) → only a
   straddle-type position, and only if the forecast move exceeds the implied move by more than
   the spread breakeven (doc 06: about 10% above implied at a 5% half spread).** Rare.
6. **Concentrated view in a small account (under $25k) → stock or nothing.** One option contract on
   a $150 stock costs 47% of a $5k account at 35% IV [C]; position sizing is impossible.
7. **Abstain** when the view cannot name what the price implies, when implied volatility is unknown,
   or when the expected value does not survive a 30% haircut on our probability.

## 6. When a correct forecast still fails

| Failure | Mechanism | Defence |
|---|---|---|
| Already priced | The market's implied path equalled or exceeded our forecast | Reverse DCF first (section 4) |
| Right on business, wrong on multiple | Earnings grew but the multiple compressed (Cisco 2000-2025, doc 09) | Value range across multiples, not one multiple |
| Right but early | The catalyst came after expiry, or after the investor gave up | Expiry after catalyst plus margin; stock for undated views |
| Right but paid too much volatility | The move came, but smaller than the implied move | Compare forecast move with implied move |
| Right on direction, wrong on magnitude | Stock rose less than the option's breakeven | Breakeven check before buying |
| Right on the company, wrong on competitors' share | Demand grew but went to a rival (Case 01: NVIDIA Spectrum-X and Celestica) | Map the value chain before the demand model |
| Right, but correlated with everything else held | The portfolio loss came from a shared driver | Shared-driver loss cap (Phase 3) |

## 7. Options as information for stock selection, without trading options

Option prices can inform a stock decision even if we never trade an option.

- **Implied move before an event** tells us how much surprise is already priced. A thesis that
  "earnings will beat" is worth less when the implied move is already large.
- **Changes in implied volatility and skew** carry information: An, Ang, Bali and Cakici (JF 2014)
  find that stocks with rising call IV earn higher, and rising put IV lower, subsequent returns, with
  about a 1% per month decile spread persisting several months [E, checked at NBER abstract].
  Xing, Zhang and Zhao (JFQA 2010) find that steep smirks predict lower returns; Cremers and
  Weinbaum (JFQA 2010) find put-call parity deviations predict returns [E, not re-checked here].
  Treat these as published, partly decayed, large-sample effects: they are useful as a warning flag
  on a single name, not as a standalone strategy at our scale (McLean-Pontiff decay applies).
- **Implied volatility versus our forecast volatility** tells us whether the market thinks the
  future is more or less uncertain than we do. That is a cross-check on our confidence.

## 8. Strongest arguments against this framework

- The model is ours. Its results follow from assumptions (a single jump, a flat surface, a known
  window). A real thesis has neither a clean probability nor a clean window.
- Our probabilities will be overconfident. Phase 3 showed sizing gains disappear with miscalibrated
  forecasts. Rule 7's 30% haircut is a guess.
- Options are where retail loses most measurably (doc 06: Bryzgalova, Pavlova and Sikorskaya, JF
  2023). Any framework that ends in buying options has to beat that base rate, not just theory.

**Abandon** options as an expression tool if, after 20 journaled decisions where the framework chose
an option, the option outcome is worse than the stock outcome on the same thesis in more than 60% of
cases, or if we cannot get implied volatility data before decisions (doc 07).
