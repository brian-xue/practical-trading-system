# Experiment 3: recommendation memo

2026-12-28. Synthetic evidence only; nothing here is ready for paper or live trading.

Corrected in v2 (2026-12-28): points 1, 2 and 5 below. The recommendation is unchanged.
CORRECTIONS_V2_2026-12-28.md lists every change.

## Recommendation

**Do not build a dip-buying, grid or volatility-harvesting strategy for any asset now.** Keep the constant
mix (or buy-and-hold) at the chosen exposure as the default. Treat any future proposal of this kind as a
claim about price-level reversion that must be established before it is tested.

## Why

1. **Volatility alone pays nothing.** In the three confirmation markets without predictability, none of
   the 11 policies beat a constant mix at the same average exposure by the 0.25 pp margin (33
   policy-market comparisons, not 33 independent markets; the largest positive difference was +0.06 pp,
   within noise). This is also a theorem for
   expected excess wealth.
2. **Reversion pays, but it has to be established before it is traded.** What pays is a combination of
   reversion speed and deviation size, and the region differs by policy (BOUNDARIES_V2.md): fast, small
   deviations (2.5 to 5% at a half-life of 10 to 40 sessions) pay as well as slow, large ones (15 to 20%
   at 160 to 320). v1's "deviations of about 20% or more" confused two volatilities and is withdrawn. Slow
   reversion near the boundary implies monthly autocorrelation of about −0.02, which a ten-year test on one
   asset cannot detect. Fast reversion implies −0.09 to −0.36; a ten-year two-sided test has 80% power
   only at about −0.29 or stronger (half-life 10 sessions), 72 to 79% at −0.23 to −0.25 and about 45% at
   −0.18 (v3 power analysis, V3_TABLES.md; v2's "about −0.18, two standard errors" overstated it).
3. **The gain shrinks under realistic information.** With an estimated fair value about 20 to 60% of the
   oracle gain survived; estimated Kelly sizing lost money where reversion was weak.
4. **The failures are large and the successes small.** Trends cost the deviation rule up to 7.5 pp a year
   and grids up to 4.7; one 60% permanent break removed 12 to 18 years of the pre-break gain of dip buying
   and the deviation rule.
5. **The one candidate is weak.** CORE70_dip (70% held core, dip tranches from a 30% cash reserve) passed
   the frozen candidate rule with gains of −0.15 to +0.31 pp a year against its matched mix in the
   hidden-regime markets, and it trails buy-and-hold by 0.57 pp a year in the market with a premium and no
   reversion and by 0.34 where reversion switches on and off. A post hoc check against a passive hold at
   the same exposure (CORE70_DIP_ROBUSTNESS.md) found its dip timing worth −0.07 to +0.01 pp without
   reversion; where it beat buy-and-hold without reversion, the cash it keeps did the work. It does better
   relative to buy-and-hold when the asset is later impaired, because it holds less of it.
   Against the passive hold its lead looks larger (up to +5.1 pp a year), but that lead includes the
   rebalancing gain any trading policy earns under reversion; against the monthly mix at the same exposure,
   the frozen benchmark and now the primary one for every policy, it clears the margin in 13 of 31
   reverting cells (v3, V3_TABLES.md section 1).

## What to keep

- The inventory engine, conservative limit-fill model and the 59 accounting tests, for any later test of a
  reversion claim.
- The reporting standard: wealth against an exposure-matched benchmark, with realized, unrealized and
  liquidation P&L shown separately.
- The decision rules in DECISION_RULES.md as review criteria for any grid or dip-buying idea.

## Decisions for Brian

1. Whether to fund the historical falsification test in HISTORICAL_VALIDATION_PROPOSAL.md (revision 3; no
   fitting; four separated stages, one benchmark from screening to the final test, a power gate, and the
   frozen candidate run unchanged). Its own power analysis says most paying regions would end
   inconclusive. It needs your yes and
   uses only free data on your Mac.
2. Whether to close Phase 4's research track here. Experiments 1 to 3 all point the same way: cost control
   and exposure choice matter, and trading rules add value only with predictability established
   elsewhere. Phase 5 forward operation is unaffected.
3. Your drawdown limit and the open exposure rule (from Experiments 1 and 2) remain open and are not
   changed by this experiment.
