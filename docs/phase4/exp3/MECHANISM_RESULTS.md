# Experiment 3: mechanism results (exploratory)

These runs use seeds 32001/32002 and are exploratory: they explain the confirmation result and map
boundaries, and were not part of the frozen protocol. Tables: MECHANISM_TABLES.md; raw numbers:
`results/mech_*.json`; figures: `figures/`. Synthetic markets only. Unless stated, d is the policy's mean log
growth minus that of its exposure-matched constant mix (EM), in pp a year, net of 5 bp one-way costs.

## 6.1 Same terminal price, different paths

Ten-year paths that start and end at the same price; the first six reorder one set of returns.

- Buy-and-hold ends at 1.000 on all of them. The trading policies end between 0.94 and 2.72. Ordering
  alone moves DEV_linear from 0.94 (rally, then a late crash) to 2.72 (alternating returns) and the fixed
  grid from 1.13 to 1.76. Across ten random shuffles of the same returns the standard deviation of terminal
  wealth is 0.18 for DEV_linear, 0.12 for the grid and 0.01 for a monthly 60% mix.
- Every policy gains when returns alternate or cluster into runs that reverse, and loses relative to
  buy-and-hold on the steady 60% rise (grid 1.28 against 1.60).
- Realized and unrealized P&L can point opposite ways: in "rally then late crash" DIP_peak_dollar
  realized +0.42 of starting capital and carried −0.34 unrealized.

These are demonstrations that path shape, not volatility alone, decides the outcome. They are not evidence of
profitability, because the paths were chosen.

## 6.2 Volatility versus predictability

Return volatility (10%, 25%, 40%), excess drift (0, 6%) and structure (none, weak or strong reversion
around a random-walk fair value, momentum) varied independently.

- With no structure, no trading policy beats EM by more than 0.01 pp at any volatility (the largest is
  DIP_peak_dollar +0.007 at 10%), and the shortfall grows with volatility (fixed grid −0.05, −0.46,
  −1.11 pp at 10%, 25%, 40%).
- With reversion, the gain grows with volatility: DEV_linear under strong reversion +1.84, +5.08, +8.28.
  Volatility multiplies a predictable deviation; it does not create one.
- Under momentum DEV_linear (−4.9 to −21.0) and the grid (−3.3 to −8.5) lose heavily. Dip buying and the
  70% core plus grid show large positive cells at 25% and 40% volatility (up to +6.8). These come from the
  held core not being rebalanced (CONFIRMATION_RESULTS.md section 5): against a held weight the same
  policies are negative. At 40% volatility the mean log growth and the median wealth also diverge
  strongly, which shows a heavy right tail.
- Costs at 20 bp instead of 5 bp move the grids and dip rules little (they trade rarely) and cut DEV_linear
  by about 0.4 to 0.9 pp.

## 6.3 Trading frequency

Daily, weekly, monthly and threshold-triggered versions of the deviation rule and the close-based grid.

- In reverting markets the gross gain falls as trading slows (B4 DEV: +8.5 daily, +7.7 weekly, +5.3
  monthly), and so do turnover and costs. The break-even one-way cost rises as trading slows: B4 DEV 91 bp
  daily, 197 bp weekly, 349 bp monthly; B2 DEV 37, 85 and 177 bp.
- A 15% threshold rule keeps most of the daily gain at a fraction of the turnover (B2: +2.30 gross against
  +2.44 daily, turnover 1.7 against 6.7 a year; break-even 152 bp against 37 bp).
- Without predictability (A2) no frequency has a positive gross gain, so there is no break-even cost.

The optimal interval depends on how fast reversion decays relative to the cost of each trade. With
reversion half-lives of 20 to 60 sessions and costs of 5 to 20 bp, weekly or threshold-triggered trading
dominates daily trading in these runs.

## 6.4 Finite capital

$1,000, $10,000 and $100,000; fractional or whole shares; minimum fee $0 or $1.

- At $100,000 whole shares and a $1 fee change mean log growth by at most 0.02 pp. At $10,000 they cost up to
  0.4 pp (tight grid with a fee).
- At $1,000 whole shares break grid sizing. The intended $30 grid unit becomes one share of about $100, so
  the grid holds 3.3 times its intended inventory, starts almost fully invested and runs out of cash (cash
  under 1% of wealth on 37% of growing-value paths for the tight grid and 62% of slow-decline paths). In a
  steady downtrend the same rounding can help a dip rule by leaving it less invested. At this size the
  grid is a different strategy from the one designed.
- Cash runs out fastest in downtrends: in C2 the tight grid and the 70% core plus grid at $1,000 exhaust
  cash on 85 to 88% of paths, at a median of about two years. DEV_linear touches the cash floor on 57 to
  95% of paths at $10,000 and above, because it is allowed to become fully invested; that is a design property.
- Capital needed to survive: a five-level grid with 5% spacing covers about a 23% decline. Over ten years
  the median maximum price drawdown is 36% in B2, 37% in A2, 53% in D3, 54% in E1 and 75% in C2, so 97 to
  100% of paths leave the grid's range at some point. A grid sized to cover the 95th-percentile drawdown
  would need to reach 49% (B2) to 89% (C2) below the start.

## 6.5 Inventory impairment

A reverting market around a growing fair value with one permanent repricing of size L about 6.7 years in
(half-life 60, innovation volatility 20%, which is a stationary deviation SD of 8.3%).

How to read "years": the mean change in accumulated log excess over the matched mix from the month before
the break to three months after, divided by the mean pre-break excess log growth per year. It is a ratio
of two means on 400 paths, not a count of calendar years. A value above 6.7 means the break removed more
than all the excess accumulated before it, as for DEV_linear at a 60% break (17.8). L is a simple loss; the
log depth is −log(1 − L). (Clarified in v2, 2026-12-28.)

- DEV_linear gains +2.30 pp a year before the break. A 40% break removes 7.3 years of that, a 60% break
  17.8 years and an 80% break 38.7 years. DIP_peak_dollar loses 4.9, 11.9 and 24.0 years.
- The fixed grid loses the least (2.7 years at 60%), because most of its inventory was already sold or never
  bought when the price had moved away from its range; it also earns least.
- A break probability of about 0.66 over ten years (DEV_linear, L = 60%) or 0.46 (L = 80%) is enough to
  remove all expected excess wealth over the matched mix. For DIP_average_down a 7% chance of a 60% break
  is enough.
- The invalidation rule at 45% under the peak (DIP_invalidate45) turns the 60% and 80% breaks into
  roughly neutral or positive outcomes, at the cost of smaller gains without a break (+0.70 against
  +0.74).

The relation is close to the hand formula in MATH_FOUNDATIONS.md section 3: expected net per year ≈ harvest
− break rate × inventory at the break × loss size. The inventory at the moment of the break, which is
highest for dip rules after a decline, is what matters.

## 6.6 Estimation uncertainty

| market | oracle Kelly | Kelly estimated | oracle deviation | deviation estimated |
|---|---|---|---|---|
| B4 strong reversion | +26.5 | +11.5 | +13.8 | +8.1 |
| B2 growing value | +8.2 | +1.2 | +4.6 | +2.2 |
| B3 weak reversion | +2.0 | −0.9 | +1.5 | +0.3 |
| E2 hidden on/off | +5.7 | +0.6 | +3.5 | +1.4 |
| A2 no predictability | 0.0 | −0.9 | 0.0 | −0.2 |

The simple deviation rule with an estimated fair value keeps about 20 to 60% of its oracle version. The
estimated Kelly rule keeps 10 to 45% where reversion is moderate to strong and loses money where it is weak or absent,
because its estimation errors are levered. Stale parameters (fitted in the first regime) cost nothing in
markets that do not change and 2.1 pp in E2.

## 7 Invalidation

Dip buying with a rule that sells all tactical tranches at 25, 35, 45 or 60% under the peak.

- A tight rule (25%) fires on 91 to 100% of paths and costs 0.5 to 1.3 pp in markets that recover (B2,
  A2, C4) while helping only in declines (D3 +0.40 against −0.31 with no rule, E1 +0.54 against −0.26).
- A 45% rule fires on 10% of growing-value paths and costs 0.08 pp there, and still fires on 99% of
  permanent-impairment paths.
- The trend gate on new purchases costs 0.1 to 0.5 pp in reverting markets and helps in declines (D3 0.99
  to 1.31% a year, E1 1.81 to 2.15%).
- The grid invalidation rule (sell all 10% under the lowest level, pause, rebuild) helps in growing-value
  and IID markets and hurts in impairment and decline markets, the opposite of its intent, because it sells at
  the bottom of declines that then partly revert around a lower level.

No rule distinguishes "a better buying opportunity" from "a deteriorating asset" early: each threshold
trades false invalidations in recovering markets against protection in declining ones, and the costs of
the two errors are of the same order.

## 8 Intraday execution bounds for limit-order grids

The conservative fill rule (one fill per session, 10 bp penetration) against a synthetic intraday path
of 8 or 64 steps that allows several fills a session: the difference is up to 0.3 pp a year in either direction and never
changes the sign (A2 grid −0.18 conservative, −0.10 with the most optimistic path; B2 +0.82 against
+0.98). The conclusions do not depend on intraday fill assumptions.

## 10 Decision boundaries

See SENSITIVITY_BOUNDARIES.md.

## 11 Multiple assets (secondary)

Two and five assets with equal drift and volatility, correlation 0, 0.5 or 0.9, a crisis regime and
relative mean reversion.

- Holding 40% cash, a constant-weight monthly rebalance loses 0.1 to 0.3 pp a year to buy-and-hold of the
  same assets. Rebalancing only within the risky sleeve (risky total left to drift) is within ±0.01 pp of
  buy-and-hold: the loss came from rebalancing the cash weight against a rising asset, not from the
  multi-asset rebalancing.
- Fully invested, rebalancing between assets is within ±0.03 pp of buy-and-hold at every correlation. The
  diversification benefit (buy-and-hold log growth 7.4% with five uncorrelated assets against 5.9% at
  correlation 0.9) belongs to holding several assets, not to trading them.
- With relative mean reversion between the assets (half-life 20 to 60 sessions) a relative-value rule earns
  +1.2 to +3.7 pp, sleeve rebalancing +0.3 to +0.8 and constant rebalancing 0 to +0.8. On the same shocks without relative reversion the
  relative-value rule loses 0.1 to 0.3 pp.

Multi-asset rebalancing gains in these runs come from relative reversion when it exists. Diversification
is a property of the holdings.

## Representative trajectories

figures/trajectories.png shows six paths per market for dip buying, the fixed grid and the deviation rule,
as wealth relative to buy-and-hold. In B2 DEV_linear ends between 0.58 and 1.54 and the grid between 0.27
and 1.33, with positive realized P&L on every path. In C1 (momentum) the grid ends between 0.15 and 1.93
and DEV_linear between 0.18 and 1.30. One chart of a single good path, the usual grid-trading
demonstration, can show almost any result. FAILURE_MODES.md section 4 describes all four markets.
