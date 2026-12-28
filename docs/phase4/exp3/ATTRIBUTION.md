# Experiment 3: economic attribution

Synthetic confirmation paths (seed 31003, 2,000 paths per market). Full table: CONFIRMATION_TABLES.md
section 4. All terms in pp a year of mean log growth, policy against buy-and-hold (BH), each step
measured against a counterfactual on the same paths so nothing is counted twice.

## 1. The chain

| Term | Counterfactual | What it isolates |
|---|---|---|
| exposure + cash | held-weight portfolio BHw (buy once at the policy's average exposure, rest in cash at 2%, never trade) minus BH, before costs | holding less or more of the asset, and the cash rate on the rest |
| rebalancing | constant mix EM at the same exposure, rebalanced every 21 sessions, minus BHw | the pure rebalancing effect (positive under reversion, negative under momentum) |
| timing | the policy before costs minus EM | everything the policy does beyond a fixed weight: dip buying, grid fills, deviation response |
| of which mean reversion | timing minus the timing the same policy earns on the same shocks with reversion switched off | the part of timing that needs price-level reversion (B2, B4, B5 only) |
| costs | the policy's own trading costs | spread and commission |
| BH costs | BH's entry cost added back | so the total is policy minus BH net |

`exposure + cash + rebalancing + timing + costs + BH costs = total`. I checked every cell in the table:
the terms sum to the total within rounding.

What the chain cannot separate: tail-risk exposure is not an additive term in mean log growth. It shows
in the secondary metrics (5% expected shortfall, maximum drawdown, the chance of trailing BH), and in the
impairment experiment (MECHANISM_RESULTS.md 6.5). Inventory losses are inside timing; the realized and
unrealized split in CONFIRMATION_TABLES.md section 3 shows them separately as money amounts.

## 2. What it shows

**Exposure dominates the gap to buy-and-hold.** In the growing-value market B2 the fixed grid holds 15% of
wealth on average. It loses −4.32 pp to BH through exposure and cash, and its real timing gain of +0.71 pp
cannot close that. DEV_linear (51% average exposure) gives up −2.15 through exposure and wins +2.36
through timing; the total is +0.11.

**Timing equals mean reversion where reversion exists.** In the three pure reversion markets the
timing term and its mean-reversion part are nearly the same: DEV_linear +2.36 / +2.36 (B2), +8.34 / +8.34
(B4), +1.34 / +1.37 (B5); GRID_geo_fixed +0.71 / +0.70, +1.87 / +1.91, +0.37 / +0.42. With reversion
switched off on the same shocks, timing falls to about zero. Nothing else in these markets pays.

**Without predictability, timing is zero or negative.** A2: DEV_linear −0.10, GRID_geo_fixed −0.32,
DIP_peak_dollar −0.05, CORE70_dip −0.02. A6 (volatility clustering): DEV_linear −0.30, GRID −0.28.

**Under momentum, both rebalancing and timing are negative.** C1: GRID rebalancing −3.36 and timing
−4.72; DEV_linear −3.09 and −7.45. DIP_peak_dollar −2.34 and −0.47.

**The candidate, CORE70_dip.** Rebalancing plus timing plus costs against its own held weight:

| market | B2 | B4 | B5 | E1 | E2 | E3 |
|---|---|---|---|---|---|---|
| rebal + timing + costs | +0.52 | +1.38 | +0.20 | −0.36 | +0.27 | +0.42 |
| total against BH | −0.21 | +0.53 | −0.44 | +0.15 | −0.34 | +0.50 |

It adds value over a passive version of itself when reversion is present and loses it when a trend
regime is possible (E1). Against BH it is ahead only where reversion is strong (B4) or where impairment
episodes make a lower exposure pay (E3).

## 3. Caveat on the timing term for held-core policies

EM rebalances; dip policies hold their core. When rebalancing is negative (momentum), a held-core policy's
timing against EM partly recovers the rebalancing loss and so looks like dip timing. Read the sum
rebalancing + timing (against BHw) for those policies. In C9 DIP_peak_dollar's timing is +0.74, but the
sum is −1.19.
