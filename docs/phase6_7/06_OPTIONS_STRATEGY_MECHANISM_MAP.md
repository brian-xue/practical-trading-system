# 06 Options strategy and economic mechanism map

Phase 6/7 research round, revision 2, 2026-12-29 (revision 1 corrected after review; see CORRECTIONS_2026-12-29.md). Tags: [E] published measurement (checked =
abstract or publisher page read in this round), [C] calculation (`scripts/p6p7_calcs.py`),
[A] assumption, [I] interpretation, [S] speculative. Links and dates are in doc 10.

## 1. The one idea that organises everything

An option position is a bundle of four exposures: **direction** (delta), **convexity** (gamma),
**volatility level** (vega) and **time** (theta). Every option strategy buys some of these and sells
others. Its long-run return comes from only three possible sources:

1. **A risk premium** paid to whoever bears a risk others want to shed. The main one is the
   **volatility risk premium (VRP)**: implied volatility on average exceeds the volatility later
   realised, most strongly for index options. Sellers of options are paid for bearing crash and
   volatility-spike risk.
2. **A forecasting edge**: our distribution of outcomes differs from the risk-neutral one in a way
   that is right more often than the market's.
3. **Structural mispricing**: someone trades for reasons other than price (hedging mandates,
   lottery preferences, leverage constraints), and we take the other side.

Everything else (win rate, "income", "theta decay working for you") describes the shape of the
payoff, not its source. A strategy with a 90% win rate can have a negative expected value; a
strategy that loses 60% of the time can be the better one.

## 2. Pricing and economics

| Concept | What it says for us [I] |
|---|---|
| Black-Scholes assumptions | Constant volatility, continuous paths, no jumps, frictionless hedging. Real returns jump, volatility moves, and the hedge has costs. The model is a quoting convention: implied volatility is the number that makes the formula match the price |
| Implied vs realised volatility | The gap is the VRP. For the S&P 500 it is positive on average and turns sharply negative in crashes. For single stocks it is smaller and more variable [E: Goyal and Saretto, JFE 2009, find options with high IV relative to historical volatility underperform] |
| Risk-neutral vs physical distribution | Option prices reflect probabilities weighted by how much people fear each outcome. A put being "expensive" can be correct pricing of fear, not an error |
| Skew | Out-of-the-money index puts are priced at much higher IV than calls. This is crash insurance demand. Single stocks have flatter skew, and some (biotech, meme stocks) have call skew |
| Term structure | Usually upward sloping in calm markets and inverted in stress. Before a scheduled event, the expiry that contains the event carries the event's variance |
| Greeks interact | Gamma is highest near the money close to expiry; so is theta. Long gamma always pays theta. Vega is largest for long-dated at-the-money options |
| Path dependence | A delta-hedged option's profit depends on realised volatility *where the gamma was* (near the strike), not on total realised volatility |
| Liquidity and costs | Retail option spreads are wide. Bryzgalova, Pavlova and Sikorskaya (JF 2023) report an average bid-ask spread of 12.6% of the price for weekly options in their sample [E, checked]. A round trip at a 5% half spread costs 10% of premium [C] |

## 3. Strategy map

For each strategy: where the return comes from, what it sells and buys, the cheaper equivalent if
any, and our verdict for an individual investor with Brian's constraints.

### 3.1 Directional

| Strategy | Return source | Sells / buys | Cheaper or equivalent exposure | Verdict |
|---|---|---|---|---|
| Long call | Forecast edge on direction *and* magnitude before expiry | Buys delta, gamma, vega; pays theta and usually VRP | Stock plus a put (put-call parity). Stock alone if the view is not dated | Only with a dated catalyst inside expiry and IV at or below forecast (doc 08) |
| Long put | Same, downside | Same | Short stock (unavailable or costly for us) | Hedging or a negative event view; rarely |
| LEAPS (1-2 years) | Same, with less theta per day | Buys long-dated vega | Stock on margin; Frazzini and Pedersen (embedded leverage) show high embedded leverage is overpriced on average | Better than short-dated calls for slow theses; still pays time value of about 6-12% of spot a year at IV 20-35% [C] |
| Debit spread | Forecast of a bounded move | Buys a call, sells a higher call | — | Useful when upside skew is expensive and the forecast has a ceiling. Weak when the forecast is a large jump (doc 08) |
| Credit spread | VRP plus a forecast that a level holds | Sells convexity, defined risk | — | Small premium, defined loss, high win rate. Same economics as short puts with a cap. See 3.3 |
| Risk reversal | Directional view plus skew | Sells a put, buys a call | Long stock with less up-front cash | Carries full stock-like downside. No advantage over stock for us |
| Stock replacement | Same as stock, less capital | Buys deep in-the-money calls | Stock | Saves capital, pays carry and spread. Only matters if capital is the binding constraint, which for a non-levered account it is not |

### 3.2 Volatility

| Strategy | Return source | Verdict |
|---|---|---|
| Short index volatility (delta-hedged or not) | VRP, the best-documented premium in options | Real premium, crash-loaded. Not for an account that cannot survive a −30% to −40% month on the position (3.3) |
| Long volatility | Pays the VRP; earns in crashes | Negative expected return, positive in crises. Useful only as insurance, and Israelov (2018) shows puts are a poor hedge versus holding less equity [E, checked] |
| Implied vs forecast realised volatility | Forecast edge on volatility | Volatility is far more forecastable than returns (HAR, GARCH). Our own H-3 kept HAR. But the market forecasts it too: the edge is the gap between our forecast and implied, net of spread. Our HAR showed bias +0.46 and slope 0.58 in Stage 2 calibration, so it is not yet good enough to trade on |
| Volatility mean reversion | Implied volatility reverts after spikes | Documented, but trading it means selling vol after a spike, which is when the next spike risk is highest |
| Relative volatility (one name vs another, IV vs HV ranking) | Cross-sectional mispricing [E: Goyal and Saretto 2009; Cao and Han, JFE 2013, delta-hedged returns fall with idiosyncratic volatility] | Academic, needs delta hedging and large books. Not feasible at our scale |
| Calendars and diagonals | Term-structure view; event variance in one expiry | Useful around scheduled events (sell the event expiry, buy the next). Needs multi-leg execution (doc 07: Alpaca rules) |
| Dispersion and correlation | Index implied correlation above realised (a correlation risk premium) | Institutional: needs dozens of single-name legs. Theoretically valuable, not implementable |

### 3.3 Income and protection

| Strategy | What it really is | Evidence | Verdict |
|---|---|---|---|
| Covered call | Long stock + short call = long stock minus upside convexity. Israelov and Nielsen (FAJ 2015) decompose it into equity, short volatility, and an uncompensated "reversal" exposure | Lower volatility than the index; lower return in strong markets. Cboe BXM history | Not a free income source. The "income" is the sale of upside. Holding less stock gives similar risk more cheaply in many regimes |
| Cash-secured put | Equivalent to a covered call at the same strike (put-call parity) | Cboe PUT index, 1986-06-30 to 2018-12-31: volatility 9.95% vs S&P 500 14.93%, higher Sharpe in Bondarenko's study for Cboe [E, checked] | The best-documented retail-accessible way to earn the index VRP. Its tail is the index's tail |
| The wheel | Short puts until assigned, then covered calls | Same as 3.3 rows above in sequence | Marketing name for a short-volatility, long-equity position. No separate edge |
| Protective put | Long stock + long put | Israelov, "Pathetic Protection" (2018): puts are an ineffective hedge versus statically reducing exposure, because of the VRP and timing mismatch [E, checked] | Pay the VRP for insurance. Reducing position size is cheaper |
| Collar | Long stock + long put + short call | Finances the put by selling upside | Near-zero net premium can make it acceptable for a concentrated position that cannot be sold (tax). Otherwise just less stock |
| Put spread (protection) | Partial crash insurance | Cheaper than a put, protects only a band | Rarely better than holding less |
| Tail-risk hedging | Far out-of-the-money index puts | Large negative carry; positive in crashes. The practitioner debate (Universa vs AQR) is unresolved and conflicted | Not for us: the cheapest tail hedge is holding less risk |
| Portfolio overlay | Systematic put-writing or call-writing on part of a portfolio | Same as 3.3 rows above | Only as an explicit, sized short-volatility allocation |

### 3.4 Event options

| Question | Evidence and calculation |
|---|---|
| Are earnings priced? | Yes. Dubinsky, Johannes, Kaeck and Seeger (RFS 2019) show option prices embed large, measurable earnings-day variance [E, not re-checked] |
| Do straddles before earnings pay? | Gao, Xing and Zhang (JFQA 2018): straddles generally earn negative returns, but ATM straddles bought 3 days before the announcement and held through it earn +3.34% on average, stronger in small, volatile, illiquid stocks [E, checked]. Their spreads and capacity are exactly where retail costs are highest |
| Who loses? | de Silva, So and Smith (Review of Finance 2025, "Losing is Optional"): retail investors concentrate option buying before earnings and lose, largely by overpaying for volatility and through wide spreads [E, checked] |
| Breakeven | A long straddle bought at the implied move needs the expected absolute move to exceed the implied move by a factor (1+h)/(1−h), where h is the half spread as a fraction of the premium: 1.04 at 2%, 1.105 at 5%, 1.22 at 10% [C] |
| Distribution of outcomes even when right | At a 5% half spread and a forecast move exactly equal to the implied move: mean −9.5%, median −24% (normal tails) or −33% (fat tails), loss on 62-67% of trades. Even with a forecast 50% above implied: mean +36%, but a loss on 44-50% of trades [C] |
| Can we profit from magnitude without direction? | Only if our forecast of the move is better than the market's by more than about 10% *and* we have enough independent events to survive the 45-65% loss rate. Rare at our scale; worth testing on paper as a forecast, not as trades (doc 12, E7-2) |
| Post-event volatility | Implied volatility collapses after the event (the "crush"). A call bought the week before earnings can lose money on a +4% move: an illustrative 7-day ATM call at 80% IV costing 4.45 is worth 4.53 after a +4% move with IV at 35% (+2%), and loses 32% on a +2% move [C, hypothetical] |

### 3.5 High win rate, bad tail

From the Merton jump model of monthly cash-secured put writing on an index [C, assumptions: index
diffusion volatility 15%, drift 7%, cash 4%, a 2% chance per month of a jump with mean −15% and
sd 7%, 3% half spread]:

Each case is 4,000 paths of 240 months, 20 years each (960,000 simulated months). "Worst month" is the single
worst of those 960,000, so it is an extreme draw, not a typical bad month; the 1% CVaR (mean of the
worst 1% of months) is the stable tail figure.

| Case (IV) | Win rate | Mean per month | Worst month | 1% CVaR (month) | Median CAGR | P(CAGR below cash) | Skew |
|---|---|---|---|---|---|---|---|
| Short ATM put, IV 18% | 74% | +0.61% | −36% | −16.6% | 7.1% | 12% | −3.3 |
| Short ATM put, IV = diffusion vol 15% (jumps unpriced) | 72% | +0.28% | −37% | −16.9% | 2.9% | 69% | −3.3 |
| Short ATM put, IV = model-fair 16.0% | 72% | +0.39% | −36% | −16.8% | 4.3% | 47% | −3.3 |
| Short ATM put, IV = variance-matched 17.05% (overpriced, about 1 vol point above fair) | 73% | +0.50% | −36% | −16.7% | 5.7% | 26% | −3.3 |
| Short ATM put, IV 20% | 76% | +0.83% | −36% | −16.3% | 10.0% | 2% | −3.3 |
| Short 95% OTM put, IV 18% | 92% | +0.38% | −34% | −13.7% | 4.5% | 38% | −7.8 |
| Index held in full | 56% | +0.58% | −38% | −18.7% | 5.7% | 35% | −0.6 |
| Index held at the put's delta (0.46) | 59% | +0.45% | −18% | −8.5% | 5.2% | 28% | −0.6 |

**What "fair" means here (revision 2).** Revision 1 called 17.05% the fair implied volatility. It is
the volatility that matches the model's total variance, and Black-Scholes at that volatility
*overprices* a one-month at-the-money put in this jump model. The model's own risk-neutral price
(jump law unchanged, drift set to the cash rate, 4 million paths) is 1.677% of notional (Monte Carlo
standard error 0.0015%), against 1.798% at 17.05%; that price corresponds to an implied volatility of
about 16.0% [C, `options_econ.jump_index_put_price`]. Revision 1's statement that put writing at fair
pricing "roughly matches the index" was wrong. At the model-fair price:

- the put writer's median CAGR is 4.3%, below both the full index (5.7%) and the index held at the
  put's delta (5.2%), and it trails cash in 47% of 20-year paths;
- it needs implied volatility of about 16.7% (0.7 vol points above fair) to match the delta-matched
  index, and about 17.0% to match the full index [C];
- its 1% CVaR (−16.8%) is close to the full index's (−18.7%) but twice that of the index position
  with the same exposure (−8.5%), so for the same equity exposure it carries about twice the tail.

The single worst month (−36%) is about the index's own single worst month in the same run (−38%):
the short put's worst case is roughly a full-index crash month with the upside capped.

So put writing earns more than holding the same exposure only to the extent that implied volatility
sits above fair: that gap is the volatility risk premium, which is payment for bearing crash risk,
not a free return. The model has no volatility clustering, which would make the real tail worse:
crashes come with IV spikes that raise margin and force sellers out at the bottom [I].

## 4. Which strategies deserve more work [I]

| Direction | Why | Status |
|---|---|---|
| Options as information for stock research (implied moves, IV level and changes, skew) | No option trading needed; uses free current snapshots; tests whether the market's priced-in move helps our own judgement | **Promising** (doc 12, E7-1) |
| Instrument choice for dated-catalyst theses | Converts a judgement into the cheapest exposure; framework in doc 08 | **Promising**, conditional on Phase 6 producing differentiated views |
| Earnings implied move vs our forecast move | Forecast-only experiment; scored without trading | **Worth a forward test** (E7-2) |
| Index put writing as a sized VRP allocation | Real, documented premium; equity-like tail | **Research only.** It competes with equity exposure, not with alpha. Revisit only if Brian wants a short-volatility allocation with an explicit crash budget |
| Covered calls, wheel, collars for income | Decomposes into less upside plus short volatility | **Do not pursue** as an income source |
| Protective puts, tail hedges | Paying the VRP for protection that position size gives more cheaply | **Do not pursue**, except a collar for an unsellable concentrated position |
| Dispersion, delta-hedged relative value, volatility arbitrage | Institutional data and execution | **Theory only** |

## 5. Strongest arguments against this map

- The VRP is measured mostly on index options over periods that include the 2008 and 2020 crashes;
  post-publication crowding (more sellers, 0DTE growth) may have reduced it. Our put table uses an
  assumed IV-RV gap, not a measured one.
- Retail loses money on options on average. A framework that uses options at all must expect to be
  in that distribution until our own record proves otherwise.
- Every model here assumes constant implied volatility within a scenario and no skew; real P&L
  depends on both.
