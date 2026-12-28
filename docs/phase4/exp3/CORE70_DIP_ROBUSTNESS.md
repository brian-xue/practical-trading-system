# CORE70_dip robustness (supplementary, post hoc)

2026-12-28. Synthetic markets only. CORE70_dip is the one policy that passed the frozen candidate rule
in the confirmation. That verdict stands as recorded in CONFIRMATION_RESULTS.md. Everything here was
designed after the confirmation and is supplementary evidence. The policy was not changed or tuned.
Tables: V2_TABLES.md section 3. Raw results: `results_v2/v2_core70.json`. Code:
`scripts/p4e3_v2_study.py core70` (seeds 33101 evaluation, 33102 calibration; 2,000 and 1,000 paths).

> **v3 note (2026-12-28, final correction round).** Two readings below are revised. First, the "timing"
> term here (CORE70_dip minus the matched passive hold) includes the rebalancing gain that reversion pays
> to any policy that trades at all, so it overstates what dip timing adds. Against the exposure-matched
> monthly mix, which also rebalances, CORE70_dip clears the 0.25 pp margin in 13 of 31 reverting cells,
> against 20 of 31 for the passive hold (V3_TABLES.md section 1). Second, the last bullet's choice of the
> passive hold as the test benchmark is withdrawn. The primary benchmark for every policy, in screening
> and in the final test, is now the exposure-matched monthly mix, the frozen protocol's benchmark; the
> passive holds and buy-and-hold are secondary comparisons for attribution
> (HISTORICAL_VALIDATION_PROPOSAL.md revision 3, CORRECTIONS_V3_2026-12-28.md section 2). The numbers in
> this document are unchanged.

## The policy and the benchmarks

CORE70_dip holds a 70% core that it never sells and buys dip tranches from the remaining 30% cash after
declines from the peak, selling them after recoveries (TAXONOMY.md). Four benchmarks, each calibrated on
independent paths where a weight is needed:

| benchmark | what it is |
|---|---|
| BH | full buy-and-hold, 100% in the asset |
| EM monthly | constant mix rebalanced monthly at CORE70_dip's mean exposure (the confirmation's benchmark) |
| HOLD matched | buy-and-hold of an initial weight w0, with the rest in cash and no trading, w0 chosen so that its mean exposure matches CORE70_dip's |
| HOLD70 + cash | 70% bought once and held, 30% in cash |

The comparison is mean log growth in pp a year (with its standard error), plus the log ratio of mean
terminal wealth (EW) where it matters.

## Decomposition

CORE70_dip minus buy-and-hold splits exactly into two parts:

- **timing** = CORE70_dip minus HOLD matched (same average exposure, no trading): what the dip trades add;
- **cash retained** = HOLD matched minus buy-and-hold: what holding about 15% less of the asset on average
  does by itself.

Two further differences are reported: HOLD matched minus HOLD70 + cash (the extra passive exposure above a
fixed 70%), and HOLD matched minus EM monthly (passive drift against monthly rebalancing).

## Results across the sixteen confirmation markets

| group | markets | timing | cash retained | vs BH | vs EM monthly |
|---|---|---|---|---|---|
| no predictability | A2, A3, A6 | −0.07 to +0.01 | −0.53 to +0.61 | −0.60 to +0.56 | −0.04 to +0.00 |
| reversion | B2, B4, B5 | +0.35 to +1.60 | −1.02 to −0.75 | −0.40 to +0.59 | +0.23 to +1.10 |
| trends | C1, C3, C9 | −1.81 to −0.67 | −0.10 to +1.38 | −0.89 to +0.50 | −0.61 to +0.52 |
| one crash, temporary bear | D1, C4 | +0.01 to +0.37 | −0.55 to −0.47 | −0.46 to −0.18 | +0.01 to +0.28 |
| slow declines | D3, D4 | −0.23 to −0.15 | +0.33 to +0.40 | +0.17 to +0.18 | −0.22 to −0.18 |
| hidden regimes | E1, E2, E3 | −0.31 to +0.45 | −0.73 to +0.47 | −0.30 to +0.52 | −0.16 to +0.33 |

Per-market numbers with standard errors are in V2_TABLES.md section 3. Standard errors are 0.01 to 0.05
pp, except C1 (up to 0.12) and C9 (up to 0.10).

1. **Dip timing adds nothing without reversion.** In the three no-predictability markets the timing term is
   −0.07 to +0.01 pp. The whole gap to buy-and-hold (−0.51 in A2, −0.60 in A6, +0.56 in the martingale A3)
   is the cash the policy keeps.
2. **With reversion the timing is real, but buy-and-hold still wins in two of three markets.** Timing is
   +0.76 (B2), +1.60 (B4) and +0.35 (B5), but the cash costs 0.75 to 1.02 pp, so CORE70_dip trails
   buy-and-hold in B2 (−0.13) and B5 (−0.40) and beats it only in the strong-reversion B4 (+0.59).
3. **The confirmation's benchmark understates timing under reversion.** A monthly constant mix itself
   harvests some reversion. The passive hold at the same exposure earns 0.12 to 0.50 pp less than the
   monthly mix in B2, B4, B5 and E2, so timing measured against the passive hold is larger than the v1
   gains against the monthly mix (B2 +0.76 against +0.49).
4. **Trends cost the timing up to 1.8 pp a year** (C1). In C9 (reversion turning into momentum) CORE70_dip
   still beats buy-and-hold by 0.50, but only because it held cash (+1.38) while its timing lost 0.88.
5. **Beating buy-and-hold in declines comes from cash, not from dip timing.** In the slow declines D3 and
   D4 and in the hidden-regime E1, timing is negative (−0.15 to −0.31) and the cash term is positive
   (+0.33 to +0.47). A passive hold at the same exposure would have done better than CORE70_dip in all
   three.
6. **Expected terminal wealth tells a less favourable story.** Against buy-and-hold the EW difference is
   negative in 13 of 16 markets; it is positive in B4 (+0.29) and A3 (+0.23), and zero in E3
   (+0.01 ± 0.03). Against the monthly mix it is close to the log-growth difference, except in the trend
   markets C1 and C9, where it is higher (+0.37 and +1.69).

## E3: reversion with a rare impairment

E3 has reversion in its normal state and an absorbing impaired state, entered with daily probability
0.0003. On entry the log price jumps by −0.5, which is a **simple loss of 39.3%**, not 50%. TAXONOMY.md's
"−50% jump" is a log jump. The impaired state also has 2% drift, 1.5 times the volatility and no reversion,
so an impairment costs more than the jump.

**How often it happens.** Over the whole path (252 warm-up sessions and 2,520 evaluation sessions), the
probability of an impairment is 1 − (1 − 0.0003)^2,772 = 56.5% (55.4% of the 2,000 paths). Over the warm-up alone it is 7.3% (8.1% of paths), and during the
evaluation period 49.2% (47.4% of paths). Paths impaired during warm-up start their evaluation already in
a market with no reversion.

| when the impairment happens | share of paths | vs BH | vs EM monthly | vs HOLD matched | vs HOLD70 + cash |
|---|---|---|---|---|---|
| never | 44.6% | −0.14 ± 0.03 | +0.40 ± 0.01 | +0.48 ± 0.02 | +1.06 ± 0.01 |
| during warm-up | 8.1% | +0.09 ± 0.08 | −0.09 ± 0.05 | −0.14 ± 0.06 | −0.25 ± 0.11 |
| evaluation years 1 to 3 | 17.9% | +1.26 ± 0.05 | +0.16 ± 0.05 | +0.19 ± 0.07 | −0.54 ± 0.11 |
| years 4 to 6 | 13.8% | +1.24 ± 0.07 | +0.35 ± 0.05 | +0.54 ± 0.06 | +0.06 ± 0.09 |
| years 7 to 10 | 15.8% | +1.14 ± 0.06 | +0.53 ± 0.04 | +0.89 ± 0.05 | +0.73 ± 0.06 |

Over all paths: vs BH +0.52, vs EM +0.33, vs HOLD matched +0.45, vs HOLD70 + cash +0.48 pp a year; timing
+0.45, cash retained +0.07.

- Without an impairment CORE70_dip trails buy-and-hold (−0.14) and beats the passive and rebalanced
  alternatives through reversion timing.
- With an impairment during evaluation it beats buy-and-hold by about 1.1 to 1.3 pp, because it holds
  less of the asset at the break. Against the alternatives at the same exposure its gain is smaller the
  earlier the impairment comes, because the dip sleeve keeps buying into a market that no longer reverts.
- When the impairment comes early (warm-up or years 1 to 3), a plain 70% hold with 30% cash beats
  CORE70_dip.

### Sensitivity to impairment rate and severity

Rate multiplies the 0.0003 daily probability; severity is the log jump (simple loss in brackets).
Point estimates, pp a year; standard errors 0.01 to 0.05.

| rate | p (whole path) | vs EM monthly, by jump −0.10 / −0.25 / −0.50 / −1.00 (10 / 22 / 39 / 63% loss) | vs BH | vs HOLD70 + cash |
|---|---|---|---|---|
| ×0 | 0 | +0.49 in all four | −0.16 | +1.04 |
| ×0.5 | 34% | +0.37 / +0.37 / +0.37 / +0.40 | −0.03 to +0.80 | +0.81 to +0.58 |
| ×1 | 56% | +0.29 / +0.29 / +0.31 / +0.37 | +0.05 to +1.31 | +0.63 to +0.23 |
| ×2 | 81% | +0.20 / +0.22 / +0.33 / +0.52 | +0.14 to +1.86 | +0.42 to −0.11 |
| ×4 | 96% | +0.11 / +0.16 / +0.31 / +0.66 | +0.20 to +2.00 | +0.17 to −0.42 |

The vs BH and vs HOLD70 ranges run from the mildest to the most severe jump. Against the monthly mix
CORE70_dip stays positive in every cell, but above the 0.25 pp margin only while impairment is at most as
frequent as in E3 or when the jump is severe. The more severe the jump, the more it gains on
buy-and-hold, because it holds less. Against a fixed 70% hold with cash it loses once impairment is
likely and severe.

## What this means for the candidate

- The frozen verdict is unchanged: CORE70_dip passed the candidate rule in the confirmation.
- Its value against passive alternatives comes from dip timing, and only where prices revert. Without
  reversion the timing is zero. In trends and slow declines it is negative.
- Its results against buy-and-hold are mostly an exposure choice. A passive hold of about 75 to 90% (or
  70% plus cash) gets the cash effect without any trading, and it beat CORE70_dip in the slow declines, in
  E1 and when an impairment came early.
- ~~For a historical test, the benchmark that isolates the claim is the passive hold at the same exposure,
  not only the monthly mix or buy-and-hold. HISTORICAL_VALIDATION_PROPOSAL.md now uses all four.~~
  [v3: withdrawn. The passive hold credits CORE70_dip with the rebalancing gain, so the screening map and
  the final test would test different claims. Revision 3 of the proposal uses the exposure-matched
  monthly mix as the primary benchmark, with the passive holds and buy-and-hold reported alongside.]
