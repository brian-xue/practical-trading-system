# Experiment 3: failure modes and tail risk

Synthetic markets only. Numbers are from the confirmation run (CONFIRMATION_TABLES.md section 3, seed
31003, 2,000 paths) unless marked as mechanism runs (MECHANISM_TABLES.md, seeds 32001/32002). ES5 is
the mean of the worst 5% of terminal wealth over starting wealth; the matched constant mix (EM) is in
brackets.

## 1. Failure modes by strategy family

| family | how it fails | where it showed |
|---|---|---|
| Continuous deviation rule (DEV_linear) | Treats a trend as a deviation and keeps leaning against it; becomes fully invested in a falling or under-invested in a rising asset | C1 up-momentum −7.49 pp a year against EM, ES5 0.06 (0.18); C9 −4.35; D3 slow decline −0.86 with cash below 1% on 75% of paths |
| Deviation rule with an estimated fair value | Fair value estimate lags a moving value, so the rule sells a rising asset early and buys a falling one | B2: estimated fair value keeps about half of the oracle gain (2.24 against 4.59); fair-value volatility of 25 to 35% a year removes most of it |
| Estimated Kelly | Levered estimation error: wrong drift or reversion estimates produce wrong full-scale positions | Negative in every no-predictability market (A2 −0.81, A3 −0.98) and in weak reversion (B3 −0.90); cash exhausted on 100% of B2 paths |
| Fixed grid | Price leaves the range. Above it the grid holds cash and misses the rise; below it, it holds full inventory and stops trading | Price falls below a five-level 5% grid on 97 to 100% of paths over ten years; C1 −4.72 against EM, A2 −3.74 against BH; ES5 lower than EM in every confirmation market shown (A2 0.89 against 1.08, C1 0.16 against 0.46, D3 0.55 against 0.80) |
| Re-centring grid | Re-centring after a trend buys back higher or sells lower: it turns each trend into a realized loss | Exploration: the re-centring grid lost 0.3 to 0.7 pp against EM in group A and 2.2 to 7.5 pp in the momentum markets |
| Dip buying with a fixed tranche ladder | Uses its cash on the first part of a long decline, then holds maximal inventory into a permanent repricing | 6.5: one 60% break removes 11.9 years of DIP_peak_dollar's pre-break gain; DIP_average_down's expected gain is gone at a 7% break probability |
| Core plus tactical sleeve | Mostly harmless, mostly useless: the core dominates the outcome and the sleeve adds a small reversion term | CORE70_dip +0.43 (B2), −0.03 to +0.03 (F1) against EM; −0.57 against BH in A2 |
| Full grid with no core | Holds too little of an asset with a premium | Average exposure 13 to 31%; −3.4 to −7.8 pp a year against BH in A2, B2, C1 and C4 |
| Invalidation rules | Tight rules fire on normal drawdowns and sell at the bottom; loose rules fire too late to matter | 25% rule fires on 91 to 100% of paths; the grid invalidation rule hurt in the impairment and decline markets it was meant for (section 7 of MECHANISM_RESULTS.md) |
| Small accounts | Whole shares make the grid unit one share, several times its intended size | $1,000: grid holds 3.3 times its intended inventory, cash out on 37 to 88% of paths depending on the market |

## 2. Tail risk

- Grids and dip ladders are short convexity (MATH_FOUNDATIONS.md Q5). Their typical outcome is close to
  the matched mix; their bad outcomes are worse. The fixed grid's ES5 is below its matched mix's in A2,
  C1, D3 and E3 (in E3 0.67 against 0.93 while its mean log growth is 0.32 pp ahead); B2, with strong
  reversion around a growing value, is the exception (1.30 against 1.21).
- Maximum drawdown of dip and core policies is close to that of buy-and-hold at their exposure (26 to
  48% mean of path maxima in the markets above), so the cash reserve does not act as a drawdown control.
- Mean and median wealth split in momentum markets: CORE70_dip in C1 has median terminal wealth 1.76 and
  mean 10.52, because a few paths compound the held core. The mean says nothing about a typical outcome
  there.
- The worst losses come from inventory held at a structural break, not from volatility. A dip ladder
  holds the most inventory just after the largest decline, which is when a break is most likely to have
  happened.

## 3. Risks hidden by conventional grid-trading reports

These are the ways a grid report can look good while the strategy loses wealth, each shown in the
simulations:

1. **Realized profit instead of wealth.** In A2 the fixed grid realized a profit on 99% of paths and
   trailed buy-and-hold by 3.74 pp a year. In A3 it realized a profit on 87% of paths while tying its
   matched mix. In "rally then late crash" (6.1) DIP_peak_dollar realized +0.42 of starting capital and
   carried −0.34 unrealized.
2. **No exposure-matched benchmark.** Most of the gap to buy-and-hold is exposure: in B2 the grid's
   rebalancing plus timing is +0.71 pp against a −4.32 pp exposure term (ATTRIBUTION.md).
3. **A range chosen after the fact.** A ten-year path leaves a 23%-deep grid on almost every path; a
   backtest window that stayed in range is a selected window.
4. **Fills inside a bar.** In these runs the intraday fill assumption moved results by at most 0.3 pp,
   because the grid trades rarely. A tighter grid on intraday bars, where several levels fill per bar,
   would depend on it much more.
5. **Win rate.** A high share of profitable round trips is what a short-convexity strategy produces by
   construction (many small gains, rare large losses).
6. **Small-account sizing.** A grid shown at $100,000 is a different, more concentrated strategy at
   $1,000 with whole shares.
7. **Survivorship of the asset.** Every report on an asset that is still trading excludes the assets that
   delisted or were permanently repriced while a grid held full inventory.

## 4. Representative trajectories

figures/trajectories.png draws price and wealth relative to buy-and-hold on six paths in each of four
markets (mechanism seed 32001). Wealth relative to buy-and-hold rewards low exposure in falling markets, so
these pictures show spread and failure shapes, not which policy is best (that is CONFIRMATION_RESULTS.md).

- **B2 (growing value with reversion), the favourable case.** DEV_linear ends between 0.58 and 1.54 of
  buy-and-hold, dip buying between 0.70 and 1.20, the grid between 0.27 and 1.33. Every path shows
  positive realized P&L for every policy, including the grid path that ends at 0.27.
- **C6 (one permanent repricing).** All three policies end ahead of buy-and-hold on most paths because
  they hold less of the asset at the break (grid 0.50 to 1.90). Dip buying carries unrealized losses of up
  to 0.43 of starting capital at the end while its realized P&L is positive on every path.
- **D3 (slow decline).** DEV_linear runs out of cash and ends between 0.48 and 1.43; dip buying carries
  unrealized losses of 0.2 to 0.4 of starting capital on four of six paths.
- **C1 (momentum), the unfavourable case.** The grid ends between 0.15 and 1.93 of buy-and-hold and
  DEV_linear between 0.18 and 1.30. The grid realized a profit on all six paths.

## 5. What would make these failures worse in practice

- Real assets can have both a premium and no reliable reversion (group A), the case where every policy
  here is at best neutral.
- Breaks are not announced, and the hidden-regime tests (F4) show that no observable rule here separates
  a dip from a break early enough to keep the gain in one and avoid the loss in the other.
- Taxes are ignored. Realizing gains often is a cost for a taxable account and would lower every active
  policy against buy-and-hold.
