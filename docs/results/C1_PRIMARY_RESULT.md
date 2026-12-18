# C-1 primary family result: H-E1 and H-N2 (2017-2021)

Run 2026-12-18 by Brian on his Mac (commit f3a4877), the single registered look under
`docs/prereg/C1_PRIMARY_FAMILY.md` revision 3, FROZEN (SHA-256
`6edb89ca13ebde33c3d57ce9ecc58af05028a9421a59f1a52ba99176d30801b9`, freeze commit 3927746, ledger
`C1-freeze-0001`). Ledger: attempt `C1-0001` (git b83fc23, clean tree), outcome `C1-outcome-0001`
`completed`. Report `reports/c1/c1_primary__20261218-9f8669cb0850__6edb89ca13eb.json`, SHA-256
`2bc527e1760cb228d28f8305df3e53376c5e38f3f554f240cb815300657ec9a3` (matches the outcome row).
Preflight passed inside the run; 10,000 bootstrap draws, 3-month blocks, seed 20261218.

## Outcome

**Both hypotheses are inconclusive.** Neither procedure detects an effect, and neither passes the
±0.5% equivalence test. Per section 8 of the pre-registration this is recorded as inconclusive with
no rerun under changed settings. Evidence level: none for both.

| | H-E1 material agreements (core 1.01) | H-N2 direct obligations (2.03 without 2.04) |
|---|---|---|
| Events | 1,424 | 2,144 |
| Mean 21-session abnormal return | -0.19% | +0.12% |
| Median / share positive | -0.41% / 47.4% | -0.16% / 49.2% |
| Procedure A (bootstrap max-t): t, adjusted p | -0.74, 0.61 | 0.30, 0.92 |
| Procedure B (two-way clustered max-t): t, adjusted p | -0.76, 0.67 | 0.29, 0.94 |
| Holm (secondary) | 0.81 | 0.81 |
| 95% simultaneous CI (A) | -0.72% to +0.34% | -0.71% to +0.95% |
| 90% studentized CI (equivalence) | -0.57% to +0.20% | -0.36% to +0.77% |
| TOST at ±0.5% | fails (lower bound past -0.5%) | fails (upper bound past +0.5%) |
| Decision | inconclusive | inconclusive |

Read plainly: the data rule out a large effect in either family (the simultaneous intervals stay
inside about ±1%), but they cannot rule out an effect near the 0.5% economic margin. H-E1 came
close to establishing equivalence; its interval misses by about 0.07 points on the negative side.
This is the outcome the power section predicted as most likely (section 4: TOST rarely passes at
these sample sizes).

## Pre-specified diagnostics (no formal claim)

- **Robustness (section 7).** No variant changes the reading. H-E1 means range from -0.11% (exit
  bar only) to -0.30% (market model), two-way p from 0.25 to 0.67. H-N2 ranges from -0.11% (market
  model) to +0.33% (excluding March-April 2020), p from 0.39 to 0.86. Delisting scenarios move H-E1
  by at most 0.08 points and H-N2 by less than 0.01.
- **H-E1 median and sign.** The median is negative and the share positive is 47.4% (sign test
  p 0.053; 0.037 and 0.039 in variants a and e). These are diagnostics under section 7, not tests in
  the family, and they carry no adjusted error control. Recorded, not claimed.
- **Missing exits.** H-E1 has 6 events valued by approximation (stock-merger or stopped trading),
  H-N2 has 2. If each were 100% wrong the mean would move by at most 0.42 and 0.09 points: not
  enough to change either decision.
- **Dependence.** 353 issuers appear in both families; the correlation of the two means under
  procedure B is 0.46. Issuer-clustered errors are smaller than month-clustered ones (ratios 0.83
  and 0.56), so the calendar-block bootstrap is the more conservative of the two here; the two
  procedures agree on every decision.
- **Calendar-time portfolios (level 2 diagnostics only).** H-E1 long-event: gross -0.23% a month
  (t -1.09), net -0.34% (t -1.62); short-event net +0.09% (t 0.41), break-even 8 bp a side. H-N2
  long-event: gross +0.24% (t 1.04), net +0.12% (t 0.54), break-even 11 bp a side. No convention
  passes the net t ≥ 2 screen. The in-sample selected side (short for H-E1, long for H-N2) is a
  feasibility diagnostic chosen on the same data and is not evidence of profitability.
- **Factor exposure.** Both long-event portfolios load on small size and value (H-N2 SMB t 10.0,
  HML t 4.4; H-E1 SMB t 3.4, HML t 4.0, momentum t -5.4) with no significant alpha (t 1.25 and
  -0.46). The abnormal return is measured against SPY, so part of any raw difference is a size and
  value tilt; this is why the market-model variant moves H-N2 to -0.11%.

## What follows (section 8)

- No forward specification is drafted from either hypothesis (that needs level 2).
- No rerun with changed windows, filters, benchmarks or subsets. The diagnostics above may not
  be promoted to a new primary test on 2017-2021.
- H-E2 is untouched: its specification was frozen before this run and does not depend on it
  (Brian, 2026-12-18). Its forward-registry entry and collector still wait for Brian's approval.
- Track C historical confirmatory testing on 8-K families is complete for this stage.

## Caveats

The 2017-2021 data-quality caveat applies (original removal-gap failure 27.3 points, recorded; 5.6
after the patch). IP is left out. Six H-E1 and two H-N2 events are valued by approximation. The
result covers S&P 500 members only.
