# Experiment 3: recommendation memo

2026-12-28. Synthetic evidence only; nothing here is ready for paper or live trading.

## Recommendation

**Do not build a dip-buying, grid or volatility-harvesting strategy for any asset now.** Keep the constant
mix (or buy-and-hold) at the chosen exposure as the default. Treat any future proposal of this kind as a
claim about price-level reversion that must be established before it is tested.

## Why

1. **Volatility alone pays nothing.** In every market without predictability, no policy beat a constant mix at
   the same average exposure by the 0.25 pp margin (33 of 33 confirmation cells; the largest positive
   difference was +0.06 pp, within noise). This is also a theorem for
   expected excess wealth.
2. **Reversion pays, but the reversion that pays cannot be seen in one asset's prices.** Dip buying and
   grids need deviations of about 20% or more reverting within about a year. That corresponds to monthly
   return autocorrelation of about −0.02, far inside the noise of a ten-year history.
3. **The gain shrinks under realistic information.** With an estimated fair value about 20 to 60% of the
   oracle gain survived; estimated Kelly sizing lost money where reversion was weak.
4. **The failures are large and the successes small.** Trends cost the deviation rule up to 7.5 pp a year
   and grids up to 4.7; one 60% permanent break removed 12 to 18 years of the pre-break gain of dip buying
   and the deviation rule.
5. **The one candidate is weak.** CORE70_dip (70% held core, dip tranches from a 30% cash reserve) passed
   the frozen candidate rule with gains of −0.15 to +0.31 pp a year against its matched mix in the
   hidden-regime markets, and it trails buy-and-hold by 0.57 pp a year in the market with a premium and no
   reversion and by 0.34 where reversion switches on and off.

## What to keep

- The inventory engine, conservative limit-fill model and the 59 accounting tests, for any later test of a
  reversion claim.
- The reporting standard: wealth against an exposure-matched benchmark, with realized, unrealized and
  liquidation P&L shown separately.
- The decision rules in DECISION_RULES.md as review criteria for any grid or dip-buying idea.

## Decisions for Brian

1. Whether to fund the historical falsification test in HISTORICAL_VALIDATION_PROPOSAL.md (no fitting; it
   measures reversion with its uncertainty and runs the frozen candidate unchanged). It needs your yes and
   uses only free data on your Mac.
2. Whether to close Phase 4's research track here. Experiments 1 to 3 all point the same way: cost control
   and exposure choice matter, and trading rules add value only with predictability established
   elsewhere. Phase 5 forward operation is unaffected.
3. Your drawdown limit and the open exposure rule (from Experiments 1 and 2) remain open and are not
   changed by this experiment.
