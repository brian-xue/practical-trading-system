# Experiment 3: confirmation results

Status: final for protocol `exp3-confirm-v1` (PROTOCOL.md, sha256 `ea8822d2…`, frozen before the run).
Synthetic markets only. Seed 31003, 2,000 paired paths per market, 10 years after a one-year warm-up,
benchmarks calibrated on seed 31004. Margin δ = 0.25 pp a year of mean log growth; Holm correction within
each family. Every number below is in `results/confirm.json` and `results/confirm_verdicts.json`; the full
tables, secondary metrics and attribution are in CONFIRMATION_TABLES.md and figures/confirmation.png.

This is simulation evidence about the catalog of policies and markets in TAXONOMY.md. It is not empirical
evidence about any real asset and not a statement of practical readiness.

## 1. Outcome of the six decision rules

| Rule (fixed in advance) | Outcome |
|---|---|
| 1. No premium without predictability: F1 supported in every cell | **Holds.** All 33 cells supported, no red flag. Rejects "dynamic trading earns a premium without predictability" for this catalog. |
| 2. Useful when reversion is known: F2 supported in at least 2 of 3 markets | DEV_linear, DIP_peak_dollar, GRID_geo_fixed: 3 of 3. CORE70_dip: 2 of 3 (not E2). CORE70_grid: 0 of 3. |
| 3. Dangerous in trends: F3 supported in at least 3 of 5 markets | DEV_linear 5 of 5, GRID_geo_fixed 3 of 5: dangerous. DIP_peak_dollar 2 of 5: not dangerous by the rule. |
| 4. Candidate: no "worse" in F4, at least one "better", not dangerous by rule 3 | **CORE70_dip only.** All three DEV variants are "worse" in E1. CORE70_grid and CM60_trend_gated have no "better" cell. |
| 5. If no candidate, recommend nothing beyond a constant mix | Does not apply (one candidate). |
| 6. Secondary metrics cannot rescue a failed primary test | Applied; see section 4. |

"Candidate" here means a policy worth historical validation or forward-only observation. It does not mean
adoption, and it does not mean the policy beats buy-and-hold (it does not, see F5).

## 2. Family results (d against the exposure-matched constant mix EM unless stated)

**F1, no predictability (A2 IID premium, A3 price martingale, A6 GARCH volatility clustering).** Every
implementable policy is within the margin of, or below, its matched constant mix. Largest shortfalls:
KELLY_estimated −0.65 to −0.98 pp, DEV_linear −0.17 to −0.41, GRID_geo_fixed −0.14 to −0.32. Largest
point estimates above zero: CM60_trend_gated +0.06 (A6), CORE90_grid +0.05 (A6), CORE70_dip +0.03 (A3),
all far inside the margin. Volatility clustering (A6) did not give the grids or dip rules anything to
harvest.

**F2, mean reversion (B2 growing fair value, B4 strong reversion, E2 hidden reversion switching on and off).**

| policy | B2 | B4 | E2 |
|---|---|---|---|
| DEV_linear | +2.18 | +8.02 | +1.42 |
| GRID_geo_fixed | +0.70 | +1.86 | +0.46 |
| DIP_peak_dollar | +0.67 | +1.66 | +0.39 |
| CORE70_dip | +0.43 | +1.08 | +0.26 (not supported) |
| CORE70_grid | +0.03 | +0.22 | +0.03 (none supported) |

The ranking follows how much of the portfolio is allowed to move with the deviation: the continuous
deviation rule moves the whole exposure, the dip and grid rules move a sleeve, the 70% core with a grid
moves very little.

**F3, trends and declines.** DEV_linear loses in every market (C1 up-momentum −7.49, C9 reversion turning
into momentum −4.35, C3 −1.92, D4 false recoveries −0.98, D3 slow decline −0.86). GRID_geo_fixed loses in
C1 (−4.72), C3 (−2.43) and C9 (−1.87); in D3 and D4 its losses (−0.20) are inside the margin.
DIP_peak_dollar loses more than the margin only in C1 (−0.47) and C3 (−0.53); in C9 it gains +0.73,
which section 5 explains is a not-rebalancing effect, not dip timing.

**F4, hidden regimes (E1 reversion, trend and distress mixed; E3 reversion with a rare permanent
impairment; B5 reversion strength varying in time).**

| policy | E1 | E3 | B5 |
|---|---|---|---|
| DEV_linear | worse −1.21 | better +1.69 | better +1.18 |
| DEV_core80 | worse −0.77 | better +1.27 | better +0.87 |
| DEV_gated | worse −0.43 | better +1.12 | better +0.78 |
| CORE70_dip | equivalent −0.15 | better +0.31 | equivalent +0.21 |
| CORE70_grid | equivalent −0.11 | equivalent +0.05 | equivalent +0.02 |
| CM60_trend_gated | inconclusive +0.30 | equivalent −0.21 | equivalent −0.13 |

The deviation rules earn the most where reversion is the hidden truth and lose where the hidden state can
be a trend. The trend gate on DEV_gated cut its E1 loss from −1.21 to −0.43 but not inside the margin.

**F5, trading around a core, against buy-and-hold.**

| policy | A2 | B2 | E2 | E1 |
|---|---|---|---|---|
| CORE70_grid | worse −0.75 | worse −0.80 | worse −0.72 | inconclusive +0.29 |
| CORE90_grid | equivalent −0.22 | inconclusive −0.24 | equivalent −0.22 | equivalent +0.12 |
| CORE70_dip | worse −0.57 | equivalent −0.21 | worse −0.34 | equivalent +0.15 |
| DEV_core80 | worse −1.04 | better +0.62 | equivalent +0.11 | inconclusive −0.30 |

Against buy-and-hold, holding less of a rising asset costs more than any tactical sleeve recovers in A2,
B2 and E2. Only DEV_core80 in the strongly reverting growing-value market B2 beats buy-and-hold by more
than the margin.

## 3. What the candidate is and what it is not

CORE70_dip holds a 70% core that is bought once and never rebalanced, keeps 30% in cash, and buys
tranches when the price falls under its running peak, selling them back on recovery (TAXONOMY.md).

- It passed rule 4 because it never lost to its matched mix by more than the margin in the hidden-regime
  family and gained +0.31 pp in E3. Its F4 gains are small: +0.31, +0.21 and −0.15 pp a year.
- It loses to buy-and-hold in the no-predictability market A2 (−0.57) and in E2 (−0.34). Its cost is the
  30% of capital that waits in cash.
- Its gain over the matched mix needs price-level reversion (F2: +0.43 B2, +1.08 B4) and disappears
  without it (F1: −0.03 to +0.03).
- Part of its result against EM in trend markets comes from not rebalancing its core (section 5), which a
  plain held-weight portfolio also gets.

## 4. Secondary metrics that change the reading (no rescue, rule 6)

- Realized profits mislead. In A3 (price martingale) GRID_geo_fixed realized a profit on 87% of paths and
  DIP_peak_dollar on 83%, while both trailed or tied their matched mixes. In B2 KELLY_estimated had
  positive realized P&L on 95% of paths, ran out of cash on 100% and still trailed DEV_linear by
  1.3 pp a year (6.40% against 7.66%).
- Cash exhaustion is common in the deviation rules: DEV_linear touched the 1% cash floor on 58% of B2
  paths and 84% of A3 paths; DEV_core80 on 89% of B2 paths. This is a design property (they are allowed
  to go fully invested), not a failure of the accounting.
- Median and mean tell different stories in momentum markets (section 5).

## 5. Two interpretation caveats found during the analysis

1. **Held core versus a rebalanced benchmark.** DipBuy-type policies buy their core once and hold it. EM
   is rebalanced every 21 sessions. Under persistent momentum a held weight beats a rebalanced mix (the
   Perold–Sharpe result for buy-and-hold versus constant mix), so DIP and CORE70_dip can look better than
   EM in momentum cells for a reason unrelated to dip timing. The attribution shows it: against the held
   weight at the same exposure (BHw), DIP_peak_dollar's rebalancing plus timing is −2.81 pp in C1, −1.10 in
   C3 and −1.19 in C9. The +0.73 in C9 and the large positive DIP cells at high volatility in the
   mechanism study (MECHANISM_RESULTS.md, 6.2) should be read with this in mind.
2. **The F4 candidate result rests on three small effects in three markets.** CORE70_dip's "better" cell
   (E3 +0.31, Holm p 0.007) clears the 0.25 margin by 0.06 pp. A different but equally reasonable hidden
   regime catalog could move it to "equivalent".

## 6. What the confirmation does not cover

Exploration, the mechanism studies, the decision boundaries, the execution bounds and the multi-asset
study used other seeds and are exploratory (PROTOCOL.md section 6). No parameter was fitted to historical
returns. Whole-share and minimum-fee effects were studied only in the mechanism runs (6.4); the
confirmation uses $100,000 and fractional shares.
