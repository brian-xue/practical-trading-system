# Experiment 3: decision boundaries and sensitivity (exploratory)

Synthetic markets, seeds 32001/32002 (MECHANISM_TABLES.md section 10 and 6.2 to 6.5). d is the difference
to the exposure-matched constant mix in pp a year of mean log growth, net of 5 bp one-way costs, unless
stated. "Pays" means d above the 0.25 pp margin used in the confirmation. Boundaries are for these
models; a real asset's parameters are unknown and would have to be estimated (section 11).

Figures: figures/mr_boundary.png (question 1), figures/cost_spacing.png (question 4),
figures/impairment.png (questions 5 and 6).

> **Correction v2, 2026-12-28.** In this document `s` is the annualized **innovation** volatility
> `x_vol` of the AR(1) deviation, not the stationary deviation volatility as v1 said. The stationary SD
> is σ_X = x_vol / sqrt(252 (1 − φ²)), so s = 20% means σ_X of 3.5% at h = 10, 13.6% at h = 160 and
> 19.2% at h = 320. The v1 boundaries in questions 1 and 2 also rested on point estimates from 300 paths per cell
> (matched weight calibrated on 200; the 400-path figure is the separate exploration study, corrected in v3).
> BOUNDARIES_V2.md replaces them with per-policy maps in (h, σ_X) at 2,000 paths, with uncertainty and
> three regions; the claim that "about 20% deviations" are required is withdrawn. The text below is v1,
> with the parameter relabelled and the corrected numbers marked.

## The ten questions

**1. How much mean reversion is needed for dip buying to pay?** Reversion of the log price around a
fair value, with half-life h sessions and innovation volatility s (v1 said "stationary deviation
volatility"; see the correction above):

| rule | pays when |
|---|---|
| DIP_peak_dollar (dip buying, 50% base) | s ≥ 20% and h ≤ 320; never at s = 10% (best +0.18) |
| GRID_geo_fixed (fixed 5% grid) | s ≥ 20% and h ≤ 320 |
| DEV_linear (exposure moves with the estimated deviation) | s = 10% and h ≤ 160, or s ≥ 20% at every half-life tested |
| CORE70_grid | only at s = 30% and h ≤ 10 (+0.31) |
| DIP_fair_value (buys under an estimated fair value) | only at s = 30% and h ≤ 80 |

v2 rerun at 2,000 paths: the cells DIP_peak_dollar at s = 20%, h = 320 and DEV_linear at s = 10%,
h = 160 are inconclusive (BOUNDARIES_V2.md section 3), so those two boundaries move inward to h ≤ 160 and
h ≤ 80.

The deviations must be both large and fast (v2: speed can stand in for size; at h = 10 a 2.5% stationary
deviation pays for dip buying, the grid and the deviation rule). A typical equity index, if it reverts at all, reverts over
years with a few percent of deviation, which sits in the "does not pay" corner.

What these boundaries mean in return autocorrelation (a calculation from the model, not a simulation:
log price = fair value + an AR(1) deviation, fair value volatility 12% a year as in these runs). At the
dip-buying boundary (s = 20%, h = 320) the autocorrelation of monthly returns is about −0.02 and of yearly
returns about −0.15, with total volatility about 22 to 24% a year. At the deviation-rule boundary (s = 10%,
h = 160) it is −0.017 monthly and −0.099 yearly (v1 said −0.03 and −0.16, computed as if s were the
stationary SD; corrected in v2). With ten years of data the standard error of a monthly
autocorrelation is about 0.09 and of a yearly one about 0.3, so an asset at these slow boundaries cannot be told
apart from a random walk by a ten-year autocorrelation test on its own returns. This does not hold for
fast reversion: v2 finds paying cells with monthly autocorrelation of −0.09 to −0.36, of which such a test
reliably detects only the stronger end (about −0.18 or more, two standard errors), not −0.09, and other tests (variance ratios, a valuation anchor) have more power than this one. The reversion has to be established another way (a
valuation anchor, a spread with an economic link, a market structure reason), which is the same conclusion
Experiment 2 reached for persistence.

**2. How stable must the equilibrium be?** With h = 60 and s = 20% (σ_X 8.3%), as the volatility of the fair value
itself rises from 3% to 35% a year: dip buying +0.84, +0.86, +0.61, +0.17, −0.13; the grid +0.75 to −0.38;
DEV_linear +2.68 to +0.80. Dip buying and the grid stop paying once the fair value moves about 25% a year in this one cell (v2:
the limit depends on the half-life, about 25 to 35% at h = 40 and about 8% at h = 160);
the deviation rule, which re-estimates the level, keeps a gain longer.

**3. How much volatility is needed to overcome costs?** The wrong question: without reversion more
volatility makes every rule worse (grid −0.05, −0.46, −1.11 at 10%, 25%, 40%). With reversion, the gain
scales with volatility (DEV_linear under strong reversion +1.8, +5.1, +8.3). What has to exceed the cost is
the predictable part of the move, roughly (1 − φ) times the deviation per rebalance (MATH_FOUNDATIONS.md
Q7).

**4. At what cost does grid trading stop being viable?** Where a grid pays at all, cost is rarely the
binding constraint at sensible spacing: in B2 the limit-order grid still earns +0.49 to +0.88 pp at 40 bp
one-way, and break-even costs for close-based grids are 225 to 433 bp (B2) and 351 to 595 bp (B4). Tight
deviation bands are cost-sensitive (1% band: +2.46 at 0 bp, −0.04 at 40 bp). Where a grid does not pay
(no reversion), it is negative at zero cost, so there is no break-even cost.

**5. When does inventory accumulation become unacceptable?** When expected break losses exceed the harvest:
break rate × inventory at the break × loss size > harvest per year. With a 2% harvest and 30% inventory,
a 10% yearly chance of a 70% permanent loss is already enough. In the impairment runs one 40% break removes
4.9 years of DIP_peak_dollar's pre-break gain and 7.3 years of DEV_linear's; a 60% break removes 11.9 and
17.8 years.

**6. What structural-break probability eliminates the expected gain?** Over a 10-year horizon, the break
probability at which expected excess terminal wealth over the matched mix reaches zero:

| policy | L 20% | L 40% | L 60% | L 80% |
|---|---|---|---|---|
| DIP_peak_dollar | above 1 | above 1 | 0.68 | 0.48 |
| DIP_average_down | 0.31 | 0.12 | 0.07 | 0.05 |
| CORE70_grid | above 1 | 0.49 | 0.10 | 0.04 |
| DEV_linear | above 1 | above 1 | 0.66 | 0.46 |
| DIP_invalidate45 | above 1 | 0.80 | 0.88 | above 1 |

("above 1": even a certain break leaves the policy ahead in expected wealth. The fixed grid is left out: in three of the four cases it was not ahead of its mix in expected wealth even
without a break, although it was ahead in mean log growth.)

**7. When should additional buying be suspended?** No threshold separates a buying opportunity from
deterioration early. In these runs: a trend gate (no new tranche while the 12-month return is negative)
costs 0.1 to 0.5 pp a year in reverting markets and adds 0.1 to 0.3 pp in declines (D3 0.99 to 1.31% a
year, E1 1.81 to 2.15%); a 45% drawdown invalidation costs 0.08 pp in growing-value markets and turns
large breaks neutral. If buying is suspended, a deep rule (about 45% under the peak) is the less costly
choice when breaks are rare; a trend gate when declines are long and slow.

**8. When is a strategic core preferable to a full grid?** Whenever the asset has a positive premium. A
full grid holds 13 to 31% of wealth on average and trails buy-and-hold by 3.4 to 7.8 pp a year in A2,
B2, C1 and C4; a 70% core with a grid trails by 0.4 to 0.8 pp, a 90% core by 0.1 to 0.2. A full grid
beats a core only in a market with strong reversion and no premium, which an investor cannot know in
advance.

**9. When does simple periodic rebalancing capture most of the benefit?** When the benefit is slow
reversion and costs are material. A monthly deviation rule keeps 99% of the daily rule's net gain at 5 bp
in B2 and 65% in B4 (fast reversion); a weekly rule 93 to 108% (B2, B4, E2); a 15% threshold rule 93 to 109%. With
several assets and relative reversion, sleeve rebalancing captures about 13 to 27% of what a relative-value
rule earns.

**10. When is doing nothing preferable?** When there is no price-level predictability that can be
estimated from past prices, no implementable rule here beats its matched mix by the 0.25 pp margin
(confirmation F1, 33 of 33 cells; at most +0.06 pp), and the extra trading only adds costs and tail risk. Doing nothing (a constant mix or
buy-and-hold at the chosen exposure) is also preferable when a trend regime is plausible (F3, F4 E1).

## Robust, fragile, inconclusive, negative

| region | result | why |
|---|---|---|
| no predictability (IID, martingale, fat tails, GARCH, regime volatility) | consistently negative or zero | confirmation F1, all policies |
| strong, fast, stable reversion | robust positive for DEV, grid, dip | F2; break-even costs far above realistic costs |
| weak or slow reversion (h ≥ 160, s ≤ 10%, σ_X ≤ 6.8%) | fragile: small positive, erased by estimation error | 6.6: estimated rules keep 20 to 60% of the oracle; Kelly estimated negative |
| hidden regime with a trend state | negative for DEV and grids, about zero for core plus dip | F4 E1 |
| hidden regime with on/off reversion or rare impairment | positive for DEV, small positive for core plus dip | F4 E3, B5; F2 E2 |
| permanent breaks with large inventory | negative beyond the break probabilities in question 6 | 6.5 |
| very small accounts with whole shares | strategy changes character (grid units too large) | 6.4 |
| intraday fill assumptions | robust: at most 0.3 pp, never changes sign | 8 |
