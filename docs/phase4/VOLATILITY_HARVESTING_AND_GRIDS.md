# Phase 4 — Can volatility be monetized? Volatility harvesting and grid trading

Status: research note, 2026-12-24. Evidence labels as in `MATH_FOUNDATIONS.md`.
Demonstration numbers come from `docs/phase4/demos/p4_demos.json` (see `DEMONSTRATIONS.md`).

## Short answer

Volatility alone cannot be turned into expected profit by a rule that only reacts to past
prices. Under martingale prices every such rule has the same expected wealth as doing nothing
[T]. What rebalancing and grids *can* do:

1. Raise **median** and **log** growth relative to buy-and-hold, by lowering portfolio variance,
   at the cost of expected terminal wealth and of the left tail [T, S-e].
2. Profit **in expectation** when returns are mean-reverting around a level that is stable
   enough. That profit belongs to the mean-reversion forecast, not to the trading rule [T,
   S-e].
3. Look profitable in **realised** terms while wealth falls, because realised gains are booked
   and losses stay open [S-c, S-e].

Grid trading is a concave, capped-inventory bet that prices revert. It is closest to a crude,
retail version of market making without the spread, the inventory model or the hedge.

---

## 1. Ten things that are called "profit from volatility"

| Concept | Definition | Expected wealth gain without a forecast? | Notes |
|---|---|---|---|
| Positive expected arithmetic return | `E[R] > 0` | — | Comes from a risk premium or alpha, not from trading. |
| Positive expected log growth | `E[log(1+R)] > 0` | No | Constant mix can raise it relative to buy-and-hold by cutting variance (§4 of the math note). |
| Outperformance vs buy-and-hold | path-by-path comparison | No in expectation | Depends on whether the path reverses or trends (D2). |
| Diversification return | `½(Σwσ² − σ_p²)` | No | Log-growth gap vs a weighted average of growth rates; needs low correlation. |
| Rebalancing return | constant mix vs buy-and-hold | No in expectation | Hayley et al.: positive only with mean reversion; otherwise a variance effect. |
| Mean-reversion profit | contrarian trades when prices revert | **Yes, if the reversion is real** | A forecast of negative autocorrelation. |
| Risk-premium capture | holding risky assets | Yes, but it is the premium | Rules that hold less capture less (D6). |
| Market timing | exposure correlated with future returns | Yes if the timing signal works | Layer 1, not Layer 4. |
| Realised round-trip gains | closed-trade P&L | Not an economic quantity | Can be positive while wealth falls (D3). |
| Value after costs | net of commissions, spread, slippage, taxes | — | The only number that matters; often negative for frequent small trades. |

## 2. The single-stock example and its limits

The identity `W_2 = 1 + w(1−w)x²/(1−x)` (derived in `MATH_FOUNDATIONS.md` §2) is the whole
appeal of volatility harvesting in one line. Its limits, case by case:

- **No recovery.** If the price keeps falling, rebalancing buys more of a falling asset and
  ends behind buy-and-hold (D1: 0.810 against 0.820 after two 20% falls at `w = 0.5`).
- **Martingale.** Expected wealth is unchanged by any predictable rule (D0, 20,000 paths).
  Rebalancing can only move probability between paths.
- **Zero arithmetic drift versus zero log drift.** With zero arithmetic drift (`μ = 0`) the
  asset is a martingale and constant mix has negative log growth `−½w²σ²`. With zero log drift
  (`μ = σ²/2`) the median price is flat, but the asset has a positive arithmetic drift, and
  constant mix turns part of it into median growth (2.0% a year at σ 40%, D2) while
  buy-and-hold keeps more of it as mean wealth (1.63 against 1.50 after 10 years). The
  "harvest" is a drift that was always there.
- **Cash earning interest.** Every formula shifts by `r`; constant mix still compares with a
  weighted average of `r` and the asset's growth. Cash paying a positive rate raises the
  opportunity cost of holding a zero-premium asset at all.
- **A positive equity premium.** Rebalancing out of the asset after rises reduces average
  exposure to the premium relative to buy-and-hold, whose weight drifts upward. Over long
  horizons this is a material drag on expected wealth (D2's trend rows).
- **Autocorrelation.** Negative autocorrelation (mean reversion) makes rebalancing profitable
  in expectation; positive autocorrelation (momentum) makes it lose in expectation. The sign
  of autocorrelation decides, and it is a forecast.
- **Volatility clustering.** With GARCH-type volatility, large moves come in clusters. A
  fixed-band or fixed-grid rule trades more in high-volatility periods, which are also the
  periods with the largest trends and gaps; the concave payoff is most exposed exactly then.
- **Structural breaks.** A permanent level shift (impairment, a new competitor, a regulatory
  change) is a reversal that never comes. Rebalancing and grids buy into it.
- **Exposure-matched benchmark.** Against a constant position of the same average size, the
  grid's expected wealth is the same in martingale and premium worlds and its 1% tail is much
  worse (D3: 0.36 against 0.69).
- **Hidden risk.** The short-convexity profile means frequent small gains and rare large
  losses. A short track record of such a strategy has a high probability of looking excellent
  (D3: 93% of martingale paths show positive realised profit).

## 3. Multi-asset rebalancing

With several imperfectly correlated assets the diversification return
`½(Σ w_i σ_i² − σ_p²)` can be several tenths of a percent a year for equity-like assets
(Booth and Fama 1992; Willenbrock 2011). It is still a log-growth effect relative to a weighted
average of growth rates, not extra expected wealth. Two practical points:

- Rebalancing between assets with *different* expected returns moves money from the
  higher-return asset to the lower-return one. Over long horizons buy-and-hold's drift toward
  the winner raises expected wealth; constant mix keeps risk stable instead. The choice is a
  risk-management choice.
- When correlations rise in stress (the Phase 3 `StressCorrSpec` world), the diversification
  return falls just as the rebalancer buys the falling assets. Man Group's "Strategic
  rebalancing" research reports deeper crisis drawdowns for monthly-rebalanced portfolios than
  for buy-and-hold and suggests trend-aware timing or a trend sleeve as partial offsets.

Rebalance *timing* also matters more than intuition suggests. Hoffstein, Faber and Braun
("Rebalance timing luck", SSRN 2020; Newfound Research) show that portfolios identical except
for the calendar day they rebalance on can differ by several percentage points over a year.
Any Phase 4 experiment on rebalancing frequency must average over rebalance-day offsets, or it
will measure timing luck.

## 4. Grid trading in detail

### 4.1 Variants

| Variant | Definition | What changes |
|---|---|---|
| Fixed-dollar grid | levels every `$d` | spacing in percent grows as the price falls |
| Fixed-percentage / geometric grid | levels every `x%` (`S_0(1−x)^k`) | spacing constant in log terms; the default here |
| Volatility-adjusted grid | spacing `k · σ̂ · √h` | fewer trades in calm markets, wider spacing in stress |
| Dynamic-centre grid | centre follows a moving average | trades around a moving level; less inventory build-up in trends, more whipsaw |
| Inventory-aware grid | lot size shrinks as inventory grows; or skew the centre | Avellaneda–Stoikov style inventory penalty |
| Mean reversion without a grid | position ∝ −(log price − estimated level) | continuous version; needs a level estimate |
| Continuous constant mix | rebalance to a weight | grid in the limit of infinitesimal spacing, but with no cash limit |

### 4.2 Mechanics that the retail framing hides

- **Initial inventory.** A grid that starts in cash is under-invested when prices rise and
  misses the premium; one that starts fully invested is a buy-and-hold position with an extra
  short call (it sells on the way up). Neither is neutral.
- **Capital requirement and cash exhaustion.** A long-only grid with `K` levels needs cash for
  all `K` lots. Once the price falls through the bottom level, the grid stops trading, holds
  its maximum inventory and becomes a levered-into-the-decline buy-and-hold. In D3, every level
  was held at some point on 44% of martingale paths over two years at σ 40%, and on 100% of
  paths with a falling equilibrium. (Corrected 2026-12-24: the first version called this "cash
  ran out". With full starting capital and no costs the grid always had cash for its next buy;
  what it ran out of was levels. Cash fell below one lot on 29% and 12% of paths, and to 1% of
  capital or less on 3.0% and 0%.)
- **Maximum inventory and averaging down.** Each lower level adds exposure after a loss: the
  grid is an averaging-down rule with a cap. Without a cap it is a betting system with a ruin
  probability (math note §3).
- **Drift.** In a rising market a grid sells its inventory and sits in cash above its range;
  in a falling market it fills up and holds. It is long the market when the market has fallen
  and flat when it has risen.
- **Moving equilibrium.** Mean reversion around a falling level (D3, fourth row) produces
  realised profit on every path and a loss on 70% of them.
- **Breakouts and permanent impairment.** A breakout above the range leaves the grid in cash;
  a breakdown below it leaves it full of a stock that may not come back. "The stock always
  comes back" is a survivorship statement: individual stocks lose most of their value far more
  often than indices do, and delisted ones do not come back at all.
- **Unrealised losses and accounting.** Grid dashboards that report closed-trade profit, a win
  rate or "grid profit" separate from "floating P&L" present the realised half of a concave
  payoff. Phase 4 reports only marked-to-market wealth.
- **Costs and opportunity cost.** Each round trip pays two commissions and two half-spreads.
  Fees dominate small spacings (the dynamic-grid paper below concedes this). Cash held in
  reserve for lower levels earns cash, not the premium.

### 4.3 What a grid really is, by assumption

| Assumption about prices | What the grid is | Expected value |
|---|---|---|
| Martingale | a concave redistribution of outcomes with capped inventory | zero relative to the matched position; worse tail |
| Positive premium, no autocorrelation | the above plus under-exposure to the premium when prices rise | negative relative to holding the premium |
| Stationary mean reversion | a contrarian bet on a correct forecast | positive, as long as the level stays put and costs are small |
| Mean reversion around a moving level | a contrarian bet on a partly wrong forecast | depends on how fast the level moves relative to spacing |
| Momentum or regimes | a bet against the true structure | negative |
| Intraday bid–ask bounce, with resting limit orders | liquidity provision | positive spread capture minus adverse selection; needs queue position and speed |

### 4.4 Retail grids versus professional market making

| | Professional market maker | Retail grid |
|---|---|---|
| Source of income | the bid–ask spread on many small, fast round trips | price reversals over days or weeks |
| Inventory | penalised and kept small; skewed quotes to shed it (Avellaneda and Stoikov 2008) | allowed to build to the grid's maximum |
| Hedge | hedges directional risk with correlated instruments | none |
| Adverse selection | modelled: informed flow is the main cost | ignored: the grid buys every fall, informed or not |
| Holding period | seconds to minutes | days to months |
| Capital at risk | small relative to volume | the whole grid allocation |

A retail grid keeps the market maker's concave payoff but drops the spread, the inventory
control and the hedge, which are the parts that make market making profitable.

### 4.5 Literature and negative evidence

- Chen, Chen and Jang (arXiv 2506.11921, June 2025), "Dynamic grid trading strategy: from
  zero expectation to market outperformance". They first show the standard grid has zero
  expectation under a fee-free symmetric random walk, which agrees with §3 of the math note.
  Their dynamic variant is tested on BTC and ETH one-minute data from 2021 to July 2024. Our
  reading: one mostly bullish window, no out-of-sample period, a fixed-grid benchmark chosen
  after the fact, effectively levered long below the range, and no definition of how open
  losses enter their drawdown and return figures. Fees dominate small grids even in their
  results. We treat it as a hypothesis, not evidence.
- Gatev, Goetzmann and Rouwenhorst (2006) and Do and Faff (2010) on pairs trading: genuine
  mean reversion of *spreads* between related stocks was profitable historically, with profits
  declining over time and concentrated in particular periods. This is the respectable cousin
  of grid trading: it trades a mean-reverting combination, not a single trending price.
- Avellaneda and Lee (2010), statistical arbitrage with factor residuals: mean reversion in
  residuals after removing market and sector factors, with performance that weakened after
  2003 and in the 2007 quant episode.
- Short-horizon reversal in individual stocks (Lo and MacKinlay 1990 and later work) is
  largely a bid–ask and liquidity-provision effect that disappears after realistic costs for
  an individual investor. The project's own daily-reversal strategy (Stage 2) is an instance:
  it was frozen on 2026-12-16 without promotion after costs.

## 5. Conclusions for Phase 4

1. Phase 4 will not research grid trading or volatility harvesting as sources of return.
   They are already explained by theory and the demonstrations; further work would be
   optimisation of a redistribution.
2. Mean reversion is a forecasting question. If a mean-reverting asset or spread is ever
   identified with forward evidence, a grid-like rule may be a reasonable *execution* of that
   forecast, and Layer 4 can then compare it with a continuous contrarian position.
3. Rebalancing research continues only as **cost-efficient implementation** of a target
   (bands, partial adjustment, cash-flow rebalancing; `ENTRY_AND_REBALANCING.md`) and as
   **risk management** (keeping exposure near a chosen level), never as a return source.
4. Every Phase 4 report on a dynamic rule will show realised profit, unrealised profit and
   total marked-to-market wealth side by side, plus the worst-1% loss relative to average
   realised profit.

## References

Verified this round: Cuthbertson, Hayley, Motson and Nitzsche (2015) working paper; Dempster,
Evstigneev and Schenk-Hoppé (2007), *Quantitative Finance* 7(2):151–160; Granger, Greenig,
Harvey, Rattray and Zou (2014), "Rebalancing risk", SSRN; Hoffstein, Faber and Braun (2020),
"Rebalance timing luck: the (dumb) luck of smart beta", SSRN; Chen, Chen and Jang (2025),
arXiv 2506.11921.

Standard references (details as usually cited, not re-opened this round): Avellaneda and
Stoikov (2008), *Quantitative Finance* 8(3):217–224; Avellaneda and Lee (2010), *Quantitative
Finance* 10(7):761–782; Booth and Fama (1992), *FAJ* 48(3):26–32; Do and Faff (2010), *FAJ*
66(4); Gatev, Goetzmann and Rouwenhorst (2006), *RFS* 19(3):797–827; Lo and MacKinlay (1990),
"When are contrarian profits due to stock market overreaction?", *RFS* 3(2):175–205;
Luenberger (1998), *Investment Science*; Willenbrock (2011), *FAJ* 67(4):42–49.
