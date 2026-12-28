# Experiment 3 confirmation protocol (frozen before the confirmation run)

Status: FROZEN. Written after exploration (`results/explore.json`, seeds 31001/31002, 400 paths)
and before any confirmation run. The machine-readable copy is `protocol.json`; the runner
(`scripts/p4e3_run.py confirm`) refuses to start unless the SHA-256 of this file matches the hash
stored there. The analysis (`scripts/p4e3_analyze.py`) applies the tests below mechanically.
Nothing here may be changed after the confirmation run; any later change is a new, labelled
protocol version and its results are post hoc.

## 1. What exploration showed (the reason for these hypotheses)

- Group A (no predictability): every implementable policy was at or below its exposure-matched
  constant mix (EM). Re-centring grids and the estimated Kelly rule lost 0.3 to 0.9 pp a year.
- Group B (mean reversion): continuous deviation rules, grids and dip buying beat EM, by about
  0.6 to 8 pp a year depending on reversion strength; the split shows the gain is the
  mean-reversion term.
- Groups C and D (trends, breaks, crashes): the same rules lost heavily in momentum markets
  (up to −7.5 pp), and modestly in slow declines and false recoveries; V-shaped crashes helped
  dip buying.
- Group E (hidden regimes): the sign depends on what the other regime is. Where it is a plain
  random walk or a rare impairment (E2, E3), deviation rules kept about 1 to 1.7 pp a year over EM;
  where it is a trend (E1), the same rules lost about 1 pp.
- One specification bug was found and fixed in exploration: E3 started every path in its
  absorbing impaired state, so it never had reversion. It now starts in the reverting state;
  E3 exploration was rerun before this protocol was written.

## 2. Settings

| Item | Value |
|---|---|
| Confirmation seed | 31003 (market paths), 31004 (benchmark calibration) |
| Paths | 2,000 per market (calibration 1,000) |
| Horizon | 252 warm-up sessions, then 2,520 sessions (10 years) |
| Capital and execution | $100,000, fractional shares, 3 bp half-spread, 2 bp commission, limit orders pay commission only and fill conservatively (one fill per session, 10 bp penetration), close-based decisions fill at the next open |
| Cash rate | 2% a year, on cash only |
| Primary statistic | d = annualised mean log growth of the policy minus that of its matched benchmark on the same paths (net of costs); standard error from the paired differences |
| Economic margin | δ = 0.25 pp a year |
| Error rate | one-sided α = 0.05 per test, Holm–Bonferroni within each family |

Matched benchmarks are calibrated on the calibration seed only: EM is a constant mix at the
policy's average exposure, rebalanced every 21 sessions; VM matches the policy's volatility. Both
are reported; EM is the primary comparator. Buy-and-hold (BH) is reported for every row.

## 3. Policies and markets

Policies (14): CM60_monthly, DEV_linear, DEV_gated, DEV_core80, DIP_peak_dollar, DIP_trend_gate,
CORE70_dip, GRID_geo_fixed, CORE70_grid, CORE90_grid, KELLY_estimated, CM60_trend_gated,
ORACLE_kelly (reported only, never tested), plus BH computed internally. Definitions in
`TAXONOMY.md`; parameters exactly as in `src/pts/portfolio/position/exp3.py` at the protocol commit.

Markets (16): A2_iid_premium, A3_price_martingale, A6_garch, B2_growing_value, B4_strong_mr,
B5_time_varying_mr, C1_up_momentum, C3_momentum_then_reversal, C4_temporary_bear,
C9_mr_to_momentum, D1_overnight_crash, D3_slow_decline, D4_false_recoveries,
E1_hidden_mr_trend_distress, E2_hidden_mr_on_off, E3_mr_with_rare_impairment.

The tested implementable set below is called K: DEV_linear, DEV_gated, DEV_core80,
DIP_peak_dollar, DIP_trend_gate, CORE70_dip, GRID_geo_fixed, CORE70_grid, CORE90_grid,
KELLY_estimated, CM60_trend_gated.

## 4. Hypotheses and tests

Each test is one (market, policy) cell with the primary statistic d against EM unless stated.
z = (d − c) / se with c the margin shift shown; p is one-sided normal.

**F1 negative controls (non-superiority).** Markets A2, A3, A6; policies K (33 tests).
H0: d ≥ +δ. Rejected (supported) when the Holm-adjusted p < 0.05, meaning no gain of economic
size without predictability. Expected: all supported. Any cell with d > +δ and p < 0.05 for the
reverse test is a red flag: it is treated as a probable simulator or accounting defect and
investigated before any other conclusion is drawn.

**F2 benefit under mean reversion (superiority).** Markets B2, B4, E2; policies DEV_linear,
DIP_peak_dollar, GRID_geo_fixed, CORE70_grid, CORE70_dip (15 tests). H0: d ≤ +δ.

**F3 harm under trends (inferiority).** Markets C1, C3, C9, D3, D4; policies DEV_linear,
DIP_peak_dollar, GRID_geo_fixed (15 tests). H0: d ≥ −δ. Supported means the policy loses more
than the margin.

**F4 the realistic hidden-regime case (two-sided classification).** Markets E1, E3, B5; policies
DEV_linear, DEV_gated, DEV_core80, CORE70_dip, CORE70_grid, CM60_trend_gated (18 cells, 36
one-sided tests in one Holm family). Each cell is classified:
- better: H0 d ≤ +δ rejected;
- worse: H0 d ≥ −δ rejected;
- equivalent: both TOST halves (d > −δ and d < +δ) rejected at the unadjusted 0.05 level;
- inconclusive: none of these.

**F5 trading around a core versus buy-and-hold (classification, d against BH).** Markets A2, B2,
E2, E1; policies CORE70_grid, CORE90_grid, CORE70_dip, DEV_core80 (16 cells, 32 one-sided tests,
one Holm family). Same four classes as F4.

## 5. Decision rules fixed in advance

1. "Dynamic trading earns a premium without predictability" is rejected if F1 is supported in
   every cell. If any F1 cell is not supported, the conclusion is "not shown either way" for that
   policy and the cell is investigated.
2. A policy is "useful when reversion is known to exist" if F2 is supported in at least two of
   the three markets.
3. A policy is "dangerous in trends" if F3 is supported in at least three of the five markets.
4. A policy is a candidate for historical validation or forward observation only if in F4 it has
   no "worse" cell and at least one "better" cell, and it is not "dangerous in trends" by rule 3
   (rule 3 applies only to the three policies tested in F3; the others are judged on F4 alone).
5. If no policy meets rule 4, the experiment's practical answer is that no implementable dynamic
   trading rule in this catalog is recommended beyond a constant mix.
6. Secondary metrics (mean-wealth ratio, median, 5% expected shortfall, maximum drawdown, chance
   of trailing BH and EM, cash exhaustion, turnover, liquidation value, realized versus
   unrealized P&L, the attribution split) are reported for every cell and cannot rescue a
   failed primary test.

## 6. Not tested here

The mechanism experiments (`scripts/p4e3_mech.py`, seeds 32001/32002), the decision boundaries,
the execution bounds and the multi-asset study are exploratory and are labelled so in the
reports. No parameter in this protocol was fitted to historical market returns.
