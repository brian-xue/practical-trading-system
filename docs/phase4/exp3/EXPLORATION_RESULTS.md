# Experiment 3: exploration results

Exploration used seed 31001 (400 paths per market, 10 years after a one-year warm-up) with benchmarks
calibrated on seed 31002, 17 policies and all 31 markets in TAXONOMY.md. Its purpose was to choose the
confirmation hypotheses; its numbers are not confirmation evidence. Full tables: EXPLORATION_TABLES.md.
Raw: `results/explore.json`.

## What exploration showed

1. **No predictability, no gain (group A).** No implementable policy beat its exposure-matched constant
   mix (EM) by the 0.25 pp margin in any of the seven group A markets, including fat tails, GARCH volatility
   clustering and regime-switching volatility. A few were slightly above EM, all within noise: the largest
   were CORE90_grid +0.16 pp (standard error 0.18) and CM60_trend_gated +0.10 (0.09), both under GARCH. The fixed grid lost 0.12 to 0.32 pp a year, the re-centring grid 0.28 to
   0.67, DEV_linear 0.16 to 0.64, the estimated Kelly rule 0.53 to 0.97. Dip buying and the 70% core with
   dips were within ±0.07.
2. **Reversion pays, in proportion to what moves (group B).** In B4 (strong reversion) DEV_linear gained
   +8.00 pp, the fixed grid +1.90, dip buying +1.59 and the 70% core with a grid +0.21. In B3 (weak
   reversion) the best implementable gain was +0.26.
3. **Trends cost the same rules heavily (group C).** In C1 (up-momentum) DEV_linear lost 7.31 pp, the
   moving-centre grid 8.30 and the fixed grid 4.42. Where reversion continued around a level that broke
   (C5, C6, C7), the grids and DEV_linear stayed ahead of EM, because they kept trading around the new
   level.
4. **Declines and crashes (group D).** Slow declines and false recoveries cost every inventory rule a little
   (DEV_linear −0.85 and −0.98). A V-shaped crash, overnight or intraday, helped dip buying (+0.41 in both).
   Delisting cost DCA12 1.96 pp and the 70% core with dips 0.59.
5. **Hidden regimes (group E).** The sign depended on the other regime: where it was a trend (E1), every
   implementable policy lost (DEV_linear −1.00, grid −0.95); where it was a random walk (E2) or a rare
   impairment (E3), DEV_linear kept +1.58 and +1.73.
6. **Realized profit misled in every group.** In A2 the fixed grid realized a profit on 99% of paths and
   trailed buy-and-hold by about 3.3 pp a year (EXPLORATION_TABLES.md section 2).
7. **Oracle gap.** The oracle Kelly rule, which knows the fair value and the reversion speed, gained up to
   +26.8 pp in B4 and +18.5 in C1. The estimated version kept less than half and lost money without
   reversion: the value is in information an investor does not have.

## Changes made during exploration (before the protocol was frozen)

- **E3 start-state bug.** E3 started every path in its absorbing impaired state, so it never had
  reversion. It now starts in the reverting state; E3 exploration was rerun. A regression test now checks
  that every hidden state of every market is in force for part of the evaluated sessions.
- **Ordering experiment (6.1) redesigned** so that the same multiset of returns is reordered, instead of
  paths with different returns.
- **Multi-asset sleeve benchmark added** at the mechanism stage, after the first multi-asset run showed that
  a 60/40 constant mix's loss to buy-and-hold came from rebalancing the cash weight, not from rebalancing
  between assets (MECHANISM_RESULTS.md section 11).

None of these changed the confirmation hypotheses after they were frozen. The protocol (PROTOCOL.md) was
written after exploration and frozen with its SHA-256 before the confirmation run.
