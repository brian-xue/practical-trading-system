# 06 Failure modes and sensitivity

**Sizing rules fail for one of three reasons: the input was noise, the world changed, or the rule was a hidden bet on how markets behave.**
Limits on names, themes and total exposure fail less, because they need no forecast.

Everything here is **synthetic** or **mathematical** and labelled as such. Sections marked *post hoc* were run after seeing a surprise in the main grid. They explain it and don't confirm
it. Files: `results/followup_*.json` and `results/posthoc_*.json`. Growth is in percentage points a year.

## 1. Volatility targeting is a bet on bear markets (*post hoc*)

The main grid's biggest surprise was a 1.64 point gain from volatility targeting in the market with bull and bear regimes. Why?

In every row below, bear markets have the same jump in volatility. Only how bad their returns are, and how long they last, changes. Gains are
against equal weight at the same exposure; 600 paths.

| Bear market | Volatility target | 95% interval | Drawdown control |
|---|---|---|---|
| Same premium as the bull market, 12 months | +0.20 | 0.12 to 0.28 | -0.07 |
| Premium 6 points lower | +0.59 | 0.51 to 0.66 | +0.08 |
| 12 points lower | +1.10 | 1.02 to 1.18 | +0.40 |
| 18 points lower | **+1.59** | 1.50 to 1.68 | +0.82 |
| 18 points lower, lasting 2 months | +0.28 | 0.22 to 0.34 | -0.05 |
| 18 points lower, lasting 24 months | +1.88 | 1.78 to 1.98 | +1.54 |

And when volatility changes without regimes:

| Premium | Volatility target | Drawdown control |
|---|---|---|
| The same in calm and wild months | +0.25 | -0.10 |
| Rises with variance, as risk theory suggests | **-0.38** | -0.24 |
| The same, but volatility changes quickly | +0.08 | -0.07 |

**So the gain depends on two beliefs:** bad returns cluster in volatile periods, and volatile periods last long enough to react to. If investors are paid for
bearing volatility, the rule costs money. Published evidence is split ([02](02_LITERATURE_AND_PRACTICE.md) §3). The smaller falls came in every case, so it is defensible as a *risk control* and not as a return source.

## 2. Kelly's one win was an illusion of the horizon (*post hoc*)

In the main grid, Kelly on past returns beat equal weight by 0.86 points in the market where past winners turn into losers. That makes no sense until the horizon is varied. Half Kelly, same exposure, by years held:

| | 3 years | 5 years | 10 years | 20 years |
|---|---|---|---|---|
| Past winners become losers on day one | **-2.62** | -2.47 | -0.67 | +0.93 |
| Winners stay winners | +2.19 | +2.01 | +2.19 | +2.32 |
| Bayesian half Kelly, winners become losers | -1.53 | -1.37 | -0.39 | +0.88 |

The rule loses for ten years until its window has forgotten the old market. It then gains from new alpha that, in this generator, never changes again. Real alpha doesn't wait
twenty years. **Sizing on past returns is a bet that relative performance persists.** The "better" verdict in the main table should be read that way.

## 3. A limit on losses: a rule against just holding less (*post hoc*)

Drawdown control looked poor in growth (-0.41 against equal weight). But suppose an investor truly has a limit, such as "never more than 25% below the peak". The fair comparison is a constant exposure low
enough to keep *bad cases* (the worst one in twenty) to the same fall.

| Setting | Average invested | Constant exposure with the same bad case | Growth gained by the rule | Paths that broke the limit | Worst fall |
|---|---|---|---|---|---|
| 25% limit, multiplier 2 | 39% | 27% | +0.31 (0.24 to 0.37) | **0%** | 24% |
| 25% limit, multiplier 4 | 53% | 33% | +0.34 (0.20 to 0.47) | 31% | 34% |
| 25% limit, multiplier 6 | 55% | 38% | +0.16 (0.00 to 0.33) | 71% | 42% |
| 15% limit, multiplier 4 | 36% | 23% | +0.34 (0.25 to 0.42) | 30% | 20% |
| 35% limit, multiplier 4 | 67% | 42% | +0.33 (0.17 to 0.50) | 23% | 42% |

Where it fails (multiplier 4, 25% limit):

| Market | Growth against constant exposure | Paths that broke the limit |
|---|---|---|
| Drift only | +0.43 | 0% |
| No premium | **-0.45** | 0% |
| Correlated crashes | -0.01 | **80%** |

Most breaches are small: in the primary market 8% of paths missed by more than two points, with crashes 47%.

**This is the one place where a rule beat "just hold less".** The reason is simple: a constant exposure must be low all the time to survive the worst case, while the rule is low only near it. Three conditions come with it:

1. **Against a constant exposure with the same *average* fall, the gain is smaller**: between -0.03 and +0.18 across these settings. It mainly pays for someone who cares about the bad case.
2. **It needs a positive premium.**
3. **It limits losses and doesn't guarantee them.** Overnight crashes jump the limit. Phase 4 Experiment 2 reached the same view. Choosing 2 instead of 4 after seeing this table would be tuning, so any use needs fresh testing.

It also recovers most slowly, and a person must keep buying back in as prices rise.

## 4. How long a window, when the market changes?

Excess growth over cash, one asset, 16% volatility, premium starting at 5%. Average exposure in brackets.

| What changes | Half Kelly, 3 years | 10 years | 40 years | Fixed 50% | Fixed 75% | Fixed 100% | True mean, half Kelly* |
|---|---|---|---|---|---|---|---|
| Nothing | 2.3 (60%) | 2.6 (67%) | 3.0 (79%) | 2.2 | 3.0 | 3.7 | 3.7 (98%) |
| Mean wanders 2% a year | 3.5 (60%) | 3.7 (65%) | 3.0 (66%) | 2.3 | 3.1 | 3.9 | 4.8 (68%) |
| Mean wanders 4% a year | 5.6 (57%) | 5.5 (61%) | 3.6 (59%) | 2.3 | 3.2 | 3.9 | 7.0 (60%) |
| Premium falls by 5 points | 0.2 (46%) | 0.3 (49%) | 0.2 (72%) | 0.3 | 0.2 | 0.0 | 0.9 (24%) |
| Premium falls by 10 points | -0.6 (34%) | -0.5 (36%) | -1.8 (63%) | -1.6 | -2.6 | -3.8 | 0.9 (24%) |

- **In a stable market, estimating adds nothing.** A fixed 75% equals the best window with 40 years of data.
- **This is the strongest case against a fixed exposure:** when the mean moves a lot and stays moved, estimating helps. At 4% a year of wandering, or after a fall to minus 5%, every short window beats every fixed exposure shown (after the fall, cash beats them all).
- **Nobody knows which row is real.** Long windows fail after a break, short windows waste a stable market, and about ten years is the least bad in the middle rows.

A wandering mean of 4% a year is extreme: after ten years it typically lies 13 points from its start.

## 5. Wrong correlations and hidden themes

Mathematical; ten positions, each with a Sharpe ratio of 0.3 and 30% volatility, sized by Kelly with borrowing.

| Assumed | True | Actual multiple of Kelly | Growth at full size | At half size | Best possible |
|---|---|---|---|---|---|
| 0.0 | 0.4 | 4.6x | **-117%** | -7% | 10% |
| 0.2 | 0.6 | 2.3x | -5% | 7% | 7% |
| 0.4 | 0.2 | 0.6x | 14% | 8% | 16% |

Assuming too little correlation is the dangerous mistake. Half size survives an ordinary error and not a large one. Six of ten equal positions in one theme carry 60% of the risk when the theme correlation is
0.3, the same as everything else, and **73%** when it is 0.9. Portfolio volatility then rises from 18% to 22% with no change in any weight.

## 6. How much to hold in total when the premium is unknown

*Regret* is the growth (or its risk-adjusted equal) lost against knowing the premium, which lies somewhere from 0 to 6%. Volatility 17%. Worst case / average:

| Dislike of losses | Best simple level | Its regret | Estimate from 30 years | Prior of 4% plus 30 years |
|---|---|---|---|---|
| Low (1) | 75% | 0.87 / 0.43 | 0.48 / 0.37 | 0.77 / 0.24 |
| Medium (2) | 50% | 0.83 / 0.35 | 0.39 / 0.38 | 0.55 / 0.28 |
| High (4) | 25% | 0.42 / 0.17 | 0.37 / 0.30 | 0.28 / 0.15 |

**The dislike of losses moves the answer from 75% to 25%. The choice of method moves the average by less than 0.2 points.** So the first decision is a preference, and no research result can replace it. Thirty years of data alone did no better on average than a fixed level at medium and high dislike. Adding a prior helped a little, and the prior was centred near the middle of the true range, which flatters it.

## 7. Events

A 1% loss budget per report, four reports a year, fat-tailed moves, 5 basis points. Synthetic.

| Position | Average move | Kept by the rule | Net growth from trimming, basis points a year | Reports over budget: full / trimmed | Average loss in the worst 1%: full / trimmed |
|---|---|---|---|---|---|
| 5% | 8% | 100% | 0 | 1% / 1% | 1.5% / 1.5% |
| 10% | 8% | 76% | -0.4 | 8% / 4% | 3.0% / 2.2% |
| 20% | 8% | 38% | -0.4 | 21% / 4% | 5.9% / 2.2% |
| 30% | 12% | 17% | +15 | 36% / 4% | 13.2% / 2.2% |
| 50% | 12% | 10% | +54 | 41% / 4% | 22.0% / 2.2% |

**Trimming is a loss limit. It pays for itself only for positions that are already too large.** The trimmed tail is still twice the budget.

**Reports on the same day need one shared budget.** Giving each name its own 1% makes a loss over 1% much more likely: 4% with one name, 13% with two, 25% with four, 31% with six (correlation 0.3). To hold the 1%, each must shrink to 0.62, 0.36 or 0.26 of its size.

**Yes-or-no events** (a ruling, an approval, a verdict). Gain 60% or lose 50%. Growth per event if the real chance is ten points below the belief:

| Believed chance | Full Kelly size | Full | Half | Quarter |
|---|---|---|---|---|
| 50% | 17% | -1.4% | -0.6% | -0.3% |
| 55% | 35% | -2.0% | -0.5% | -0.2% |
| 60% | 53% | -1.6% | +0.3% | +0.4% |

A ten-point error is ordinary. For such events, decide the loss you accept first: size = accepted loss divided by the loss if wrong. At 1% of the account and a 50% loss that is 2%, whatever the believed chance.

**A stop order doesn't limit a gap.** A 10% position that opens 40% lower loses 4% of the account. A 10% stop would have suggested 1%.

## 8. The four levels of the sizing problem

### A. A new position

| Question | Answer | Basis |
|---|---|---|
| How much? | Equal share of the active part, under a name cap. Let the bear case lower it | 05 §3; 03 §7 |
| How do existing holdings matter? | Through shared risk. A name needs a higher return the more it moves with what is already held, and that risk is measurable while the return isn't | Mathematical, 03 §7 |
| At once or gradually? | At once, for a decision already made. Gradual entry is holding less for a while | Phase 4 Experiment 4 (not repeated) |
| How many names? | About ten gets most of the benefit, more improves the bad cases | [07](07_SMALL_ACCOUNTS.md) |

### B. Managing a position

Gain over monthly equal weight in two opposite markets:

| Rule | Momentum market | Mean-reverting market | Primary market |
|---|---|---|---|
| Never trade (winners grow) | +0.28 | -0.77 | -0.27 |
| Never trade, trim above 15% | +0.57 | -0.41 | +0.08 |
| Don't add to names down 30% | +0.18 | -0.11 | +0.01 |

- **Adding to winners or to losers is a bet on momentum or reversal.** Neither is a sizing principle. A cap with rare trading sits in between, costs least and did no worse than equal weight in the primary market.
- **Changing volatility:** section 1. **Changing correlation:** limits on themes, section 5.
- **Changing conviction:** let bad news cut a position at once. Let good news raise one only within the cap ([08](08_AI_ASSISTED_SIZING_PROPOSAL.md)).
- **More uncertainty about the forecast:** shrink the *tilt*, not the whole position. An uncertain forecast carries no news about the average stock.
- **Rebalancing:** Phase 4 Experiment 1 found full resets fine to about 10 basis points, partial or monthly above 13, and bands not worth it. Experiment 4 found new money does the job free.
- **Cash** costs the premium while it waits. Phase 4 found that reserves kept for dips behave like lower exposure and nothing more.

### C. Events

| Event | Date known | What to do with size | Status |
|---|---|---|---|
| Earnings | Yes | Check only when the position is above about three times the loss budget | Section 7, Phase 7 |
| Regulatory decision, verdict | Roughly | Accepted loss divided by loss if wrong | Section 7; probabilities untested |
| Product launch | Yes | Normal size; moves are usually smaller than for earnings | **Untested assumption** |
| Rate decision, inflation, jobs | Yes | Hits every holding at once, so only total exposure matters. Halving a fully invested portfolio for eight dates a year costs about 0.4 points in trading and saves about 0.04 if the typical move is 1.2% | Calculation; no test here |
| Overnight gap | No | Name cap. Stops don't help | Section 7 |
| Option-implied move | Yes | An input to the earnings check, worth at most about 15% of its risk reduction | Phase 7 correction |

### D. The whole portfolio

- **One driver, several names:** cap the theme. Phase 3 found driver limits cut the worst-case average loss from 48.6% to 30.7%.
- **Hidden concentration:** tag each holding with its drivers, and look through funds. A broad US fund already holds the large technology names.
- **Stress:** with correlated crashes, drawdown control helped by 0.5 points instead of five, and every diversified rule fell together. **Only lower total exposure helps in a crash that hits everything.**
- **Same-day reports:** one shared budget.
- **Core and active parts:** the core absorbs unspent active money, and limits count both.

## 9. Where each method breaks

| Method | Breaks when | Seen as | Warning before the loss? |
|---|---|---|---|
| Full or half Kelly on past returns | Winners change; alpha is noise | -1.3 in mean reversion, -2.6 in the first three years after a flip | No |
| Forecast Kelly | Costs, no skill | -0.8 to -1.3 in steady markets without alpha | Only after hundreds of forecasts |
| Confidence scaling | Confidence doesn't track accuracy | No gain in any market | Calibration record |
| Robust (lower bound) | Almost always: it mostly holds cash | Lowest growth of the serious rules | Visible as low exposure |
| Volatility target | Premium rises with volatility; jumps from calm | -0.35 | No |
| Drawdown control | Overnight crash; no premium; long flat markets | 80% of paths broke the limit | No |
| Equal risk contribution | Theme correlations change | Equal weight | n/a |
| Equal weight | One theme dominates; permanent losses are refilled | 14% of paths halved with impairments | Theme tags |
| Fixed exposure | The premium disappears for good | No better than cash, or up to 4 points a year worse | No, a test takes decades |
| Any rule with borrowing | Bad first decade | Table in [05](05_COMPARATIVE_RESULTS.md) §6 | Too late |

## 10. Still open

- Tested on one generator. Stocks beside bonds, where equal risk contribution and volatility scaling have most to offer, were not tested.
- Drawdown control with multiplier 2 and volatility targeting in regimes are leads from *post hoc* work. Each needs a fresh declared test.
- Nobody here sells in panic or stops. If that is likely at a 50% fall, a lower exposure is worth more than these tables show.
