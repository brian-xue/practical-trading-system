# 08 Stock-versus-options instrument selection framework

Phase 6/7 research round, revision 5, 2026-12-29 (revision 5 corrects the per-year loss in
section 3.5, see CORRECTIONS_2026-12-29_REV5.md; section 3 recomputed with model pricing in
revision 2, see CORRECTIONS_2026-12-29.md; revision 4 adds section 3.5 on whole contracts and
account size and a note to section 4, see CORRECTIONS_2026-12-29_REV4.md). Tags: [E] published measurement, [C] calculation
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

Options are priced at an implied volatility expressed as a ratio to "fair". **Revision 2:** fair
is now the model's own risk-neutral price for each strike and expiry (the jump kept at the market's
probability, drift set to the cash rate, 1 million paths per strike), turned into a Black-Scholes
implied volatility for that strike [C, `options_econ.model_fair_iv`]. Each strike is then priced at
ratio × its own fair volatility. Revision 1 used one variance-matched volatility for every strike
(the diffusion variance plus the jump variance, scaled by the chance the catalyst lands before
expiry). That volatility misprices the options: in the 0.25-0.75-year catalyst window it
*underprices* them. For a 1-year expiry the 120 call is 12.62 at the variance-matched 45.4% against
a model price of 13.08 (fair volatility 46.6%), and the at-the-money call 19.65 against 20.11; in
the 0.5-2-year window the two nearly match. A ratio of 1.0 means the options are priced fairly for
someone with no view; above 1 they embed a volatility risk premium. Costs [A]: option half spread 3%
of premium, $0.65 per contract, stock 2 bp; an option with value at expiry is closed at intrinsic
value less the half spread and commission.

Every instrument is sized to the same tail risk: the allocation at which the instrument's 5%
conditional loss (CVaR) costs 1% of the account. The ranking metric is the mean log growth of the
account at that size. 100,000 paths per cell, 96 cells.

### 3.2 Results

| Situation (96 cells: 4 views × 2 catalyst windows × 3 expiries × 4 price ratios) | Best at equal tail risk | Why |
|---|---|---|
| No view (p = market), options fair or rich (ratio 1.0, 1.2, 1.5) | Sector ETF in all 18 cells | Diversification. Options and stock carry the same expected jump as the ETF but much more variance |
| No view, options 10% below fair (ratio 0.9) | OTM 120 call in all 6 cells | Cheap volatility, not a view on the stock: this is a volatility bet |
| View (p = 0.5-0.7), fair options, catalyst can land before expiry | OTM 120 call in 15 of 15 cells | The view is concentrated in a jump that the option captures with convexity |
| View, fair options, catalyst cannot land before expiry (0.5-2-year window, 6-month expiry) | Sector ETF in 3 of 3 cells | The view never reaches the option |
| View, options 20% or 50% above fair | Stock in 24 of 36 cells, sector ETF in 8 (all where the catalyst cannot reach the option or the view is weak), protective put or collar in 4 | Expensive options eat the edge; no call beats the stock in any of these 36 cells |

Changing from revision 1 pricing to model pricing changed the best instrument in 5 of the 96 cells,
all between stock and a protective put or collar at ratio 1.2-1.5; no cell where a call won or lost
changed [C, `best_with_flat_variance_matched_iv` in the results JSON].

**Revision 1 claims withdrawn.** Revision 1 said that "with no view the ETF always won" and that "a
call beat the stock only when the catalyst fell inside the expiry and implied volatility was at or
below fair". Both were false in its own results: with options 10% below fair the OTM call won with
no view in every cell, and calls beat the stock in some cells with no chance of the catalyst
landing before expiry (ratio 0.9) and in one cell with options 20% above fair (p = 0.7, window
0.25-0.75, 1-year expiry, ATM call). Under model pricing the accurate statement is: at fair or rich
prices with no view, the ETF won every cell; at fair prices a call won only with a view and a
catalyst that can land before expiry ("won" means best of all instruments compared: with no view at
fair prices a call still beat the single stock in 3 of 6 cells, the 2-year expiries and the 1-year
OTM call with the 6-24 month window, while the ETF beat both; revision 3 note); options cheaper than fair won even with no view, as a
volatility bet; at 20% or more above fair, the stock, the ETF or a hedged stock position won.

Selected numbers (p = 0.6, catalyst window 0.25-0.75 years, 1-year expiry, model-fair prices, ratio 1.0):

| Instrument | Mean return on capital | Probability of loss | 5% CVaR |
|---|---|---|---|
| Stock | +16.1% | 45% | −61% |
| Sector ETF | +4.8% | 46% | −36% |
| ATM call | +44% | 59% | −104% |
| OTM 120 call | +51% | 66% | −104% |
| Call spread 100/130 | +15% | 51% | −104% |
| Stock + 90 put | +10.3% | 54% | −25% |
| Collar 90/120 | +2.5% | 44% | −14% |

(Returns are in excess of cash. A CVaR below −100% for an option means the premium and costs are
lost *and* the cash that would have earned the cash rate over the year is forgone, because returns
are measured against cash.)

Three further findings matter more than the ranking.

- **A correct forecast does not mean a winning option.** In the cells above, given the thesis is
  right *and the stock finishes higher*, the ATM call still loses money on 23-34% of paths and the
  OTM call on 35-62% (fair prices, p = 0.5-0.7, all windows and expiries). The stock rose, but not by more than the premium paid.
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
realistic no-view case is ratio 1.0-1.2, where options lose. We cannot tell in advance when a
real option is below fair, because "fair" depends on a jump distribution we do not observe, so the
ratio-0.9 result is not a usable rule.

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

### 3.5 Whole contracts and account size (revision 4)

Sections 3.1-3.2 let every instrument take any fraction of the account. Real options come in
contracts of 100 shares, so a small account often cannot hold even one contract inside its risk
budget. Revision 4 reruns the same 96 cells with whole units [C, `p1_1_contracts` in
`results/p6p7_rev4.json`; 40,000 paths per cell]:

- **Sizing.** Each instrument's continuous size is unchanged (the allocation at which its 5% CVaR
  costs the budget, capped at 100% of the account). The executable size is the largest whole
  number of units that fits inside it: one share for the stock, one ETF share at $100, one
  contract (100 x premium plus commission) for a call, a spread's net debit x 100, and 100 shares
  plus the put or collar cost for the hedged stock positions. An instrument with no whole unit
  inside the budget is not available. Cash (no position) is always available, so abstaining is a
  real choice.
- **Budgets and prices.** Tail budgets of 1% (the original) and 2.5% of the account; stock price
  $100 in the main table and $25, $50 and $200 as checks; accounts of $5k, $10k, $25k, $50k and
  $100k.

Of the 96 cells at $100 and a 1% budget, the continuous winner is an option in 45 (39 of them the
OTM 120 call). How many of those 45 an account can actually execute:

| Account | 1% budget | 2.5% budget |
|---|---|---|
| $5k | 0 | 0 of 42 |
| $10k | 0 | 0 of 42 |
| $25k | 0 | 8 of 42 |
| $50k | 4 | 20 of 42 |
| $100k | 15 | 39 of 42 |

In the 39 cells where the OTM call wins on paper (1% budget), a $5k account ends up in the sector
ETF in 29 and the stock in 10; a $25k account in the ETF in 15 and the stock in 24; a $100k account
holds the call in 15. Executing the best available instrument instead of the paper winner gives up,
on average over those cells, 0.36% of log growth per year at $5k, 0.31% at $25k, 0.27% at $50k
and 0.19% at $100k, about 74%, 64%, 57% and 39% of the paper advantage per year. (Revision 4 gave
0.35% and 0.21% and called them annual; those were the mean gaps over each cell's whole horizon,
which runs 0.5, 1 or 2 years. Revision 5 divides each cell's gap by its expiry before averaging;
`scripts/p6p7_rev5.py`, key `doc08_annualisation`. The conclusion does not change.) The independent review's count on its own 15 winning
cells (0/15 executable up to $50k, 3/15 at $100k) is reproduced exactly; the minimum account for
those cells is $73k to $212k.

With a $25 stock the contracts are cheaper and more cells become executable ($25k: 3 of 15 OTM-call
cells; $50k: 9; $100k: 15); with a $200 stock none are, even at $100k.

Cash was never the best executable choice in this model, because the model gives the stock an 8%
drift against 4% cash, so any whole unit of the ETF or stock beats abstaining. That is an
assumption of the model, not a finding: with no equity premium, abstention would win wherever no
instrument fits.

**What changes [I].** The revision 3 statement that "a call came out best only when there was a
view on the stock" still describes the continuous model, which is kept for comparison. For the
accounts in question it is not a practical rule: below about $50k with a 1% tail budget, the
paper-winning call cannot be bought, and the stock or the ETF is what a card can actually hold.
Options as an instrument matter only from roughly $50k-$100k, or with a larger tail budget per
position, which is Brian's decision and not a research result.

## 4. Reverse DCF: what the price already assumes

**Revision 4 note.** The table below gives one path from a family. The same price fits many
paths: at 40x, 9% and 2.5% terminal, 0% year-1 growth followed by 16.9% for nine years gives the
same value as 30% then 13.0%. A price therefore says little about next year. Doc 13 treats reverse
DCF as a family of paths under stated assumptions, and E6-1 no longer scores against it.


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

1. **No differentiated view → sector ETF, broad index, or no position.** Never options. (The model
   shows options winning with no view when they are priced below fair, but that is a bet that
   implied volatility is too low, which we cannot identify in advance. The rule stands.)
2. **Differentiated view on value, no dated catalyst, long horizon → stock.** Options lose to
   theta and timing.
3. **Differentiated view tied to a dated, public catalyst inside a listed expiry, implied
   volatility at or below our forecast volatility → long call or a call one strike out of the
   money, sized to a premium budget.** Choose the expiry after the catalyst, plus a margin. In the
   model this held at fair prices; at 20% or more above fair the stock won instead (rule 4).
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
