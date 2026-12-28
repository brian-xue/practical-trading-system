# Experiment 3 final correction round v3: correction log

2026-12-28. Branch `research/phase4-dynamic-trading`, starting from 2262e56. Synthetic markets only; no
market data, no new strategy or parameter optimization, no Experiment 4 or P4.4 work, no change to GCP,
Phase 5, `configs/ops/shadow_v1.yaml`, paper trading or any risk limit. PROTOCOL.md, `results/` and
`results_v2/` are unchanged. New outputs are in `results_v3/` (README there lists the files); tables in
V3_TABLES.md.

The independent review script for this round was run with `--simulate` before any change. It printed
four failures (below). After the changes it prints none; the final run is reported at the end.

## 1. Execution engine (P0)

| Defect (reproduced first) | Cause | Fix |
|---|---|---|
| $1,000.30 cash, $99.93, $1 minimum, 2 bp: ten whole shares cost exactly $1,000.30 but only nine filled | the float cost is 1000.3000000000001, a few ulps above the cash, so the affordability check rejected the tenth share | accept a cost within 8 ulps (relative, about 1.8e-15) of the larger of cash and cost; the debit is the full cost, capped at the cash when the float cost is those few ulps above it, so cash never goes negative and the full fee is recorded |
| 2,651 of 19,001 exactly funded ten-share orders underfilled in the review's sweep | the same | 0 of 19,001 after the fix |
| integer initial capital (1000) raised a NumPy casting error | the cash array was created as int64 | cash and the wealth tracker are always float64 |
| `explore.json:D6` raised KeyError in the comparison script | the script needed the full environment key | it accepts the full key or a unique prefix, and takes `--base`, `--new` and `--out`; the reproduction commands now give the full key |

The tolerance is about two millionths of a cent on $1,000, so it cannot fund a real overspend. An order
$5e-8 short is still cut to nine shares, and a cent short fills nine. Commissions are never removed: the
recorded commission equals max(rate × notional, minimum) on every fill.

Permanent tests, `tests/test_p4e3_execution_v3.py` (15): the review case; the 19,001-order exact-budget
sweep; one cent short; integer versus float capital, in the book and through a full run; six fee
configurations (minimum only, proportional 2, 10 and 25 bp, mixed with 50 bp, and the review's) checked
against an exact rational-arithmetic reference at the exact budget and slightly below and above it;
an order unaffordable by $5e-8; fractional shares; and cash, inventory and wealth identities through a full
run at three account sizes.

**Affected experiments, rerun into `results_v3/`:** the confirmation (all 16 markets), the account-size
study, and exploration market D6_suspension_illiquidity. Results against v2 (V3_TABLES.md section 3):

- Confirmation: largest difference over 24,414 numbers 3e-11. All 797 verdict entries identical to v1
  and v2.
- Account sizes: largest difference 1e-16. Exactly funded orders are rare when prices are continuous.
- D6: wealth and every return measure identical to 1e-12. Six mean fill counts fell by at most 0.03 a
  year (for example 10.29 to 10.26 for the moving-center grid). The most likely reason is that v2's
  shrink step left sub-cent cash that a later order spent in a separate, economically empty fill.

**No conclusion changed.**

## 2. Screening and evaluation benchmarks (P0)

The review's numbers are reproduced exactly (pp a year, CORE70_dip):

| cell | vs monthly mix | vs matched passive hold |
|---|---|---|
| h = 10, σ_X 2.5% | +0.211 | +0.300 |
| h = 160, σ_X 10% | +0.189 | +0.327 |
| h = 320, σ_X 20% | +0.180 | +0.415 |

The supplementary maps (V3_TABLES.md section 1, figure `figures/v3_core70_benchmarks.png`) use the v2
seeds, path counts, calibration error and Bonferroni intervals; the monthly-mix column reproduces v2 to
4e-17. The lead over the passive hold is larger than the lead over the mix in all 30 reverting cells,
because a passive hold forgoes the rebalancing gain that reversion pays to any rebalancer. The two maps
disagree in 9 of 31 cells, and 7 cells are region A against the hold but not against the mix, including
h = 10 and 20 at σ_X 20%, where CORE70_dip loses 2.9 and 1.1 pp a year to the mix but leads the hold by
5.1 and 3.7 pp.

**Decision:** for every policy the primary benchmark is the exposure-matched monthly mix, and the
estimand is the mean log growth difference. This is the frozen protocol's benchmark, so the frozen
verdict is unchanged. The screening maps and the final historical test now use the same benchmark and
estimand (HISTORICAL_VALIDATION_PROPOSAL.md revision 3, section 2). The passive hold, the 70% hold with
cash and buy-and-hold stay as secondary comparisons for attribution.

**Interpretation changed for CORE70_dip:** the v2 "timing" term (policy minus matched passive hold)
includes the rebalancing gain of trading at all, not only dip timing. Against the monthly mix, the timing
question asks for something stricter, and CORE70_dip clears the margin in 13 of 31 cells.

## 3. Power and sample separation (P1)

V3_TABLES.md section 2. Ten-year monthly lag-1 autocorrelation test, 5% level, simulated under the
Experiment 3 model:

- **False-positive rate.** Simulated critical values give exactly 5%. The textbook asymptotic test with
  the −1/n correction has size 4.7%. Without it, the one-sided test has size 5.7%. On the simulator's own
  daily paths the two-sided test rejected 5.6% of 4,000 null paths (standard error 0.4%).
- **Detection.** 80% two-sided power needs monthly autocorrelation of about −0.29 or stronger (h = 10 with
  σ_X of 5% or more). At −0.23 to −0.25 power is 72 to 79%, at −0.18 it is 46% (the review's 46%
  reproduced), at −0.09 it is 15%, and for h of 160 or more it stays at the 5% size.
- **Paying regions it can confirm.** 3 of 16 region-A cells for DIP_peak_dollar, 4 of 20 for
  GRID_geo_fixed, 4 of 23 for DEV_linear, 3 of 13 for CORE70_dip and 2 of 2 for CORE70_grid, all at
  h = 10. A one-sided test or twenty years adds the h = 20 cells with σ_X of 10% or more.
- The simulator check agrees with the Gaussian model to within about 0.01 in each of six cells.

**Wording corrected:** v2 said a ten-year test "reliably detects" fast reversion of about −0.18 or more
(two standard errors). A cell two standard errors from zero is detected about half the time. Corrected in
FINAL_REPORT, RECOMMENDATION_MEMO, ROADMAP and BOUNDARIES_V2, with notes in CORRECTIONS_V2.

**Historical validation proposal, revision 3:** four separated stages (selection without price data;
identification on an estimation window; benchmark calibration; one out-of-sample evaluation), each with a
frozen output. It now has a rule for estimates between grid points (inside only if every bracketing cell
is region A, no interpolation), Holm correction over every (asset, policy) pair tested, four predeclared
outcomes, and a power gate that drops a policy before any return is read if it can only end
inconclusive. All windows end before 2022. Not run.

## 4. Documentation and reproducibility (P2)

- Reproduction commands give the full key `explore.json:D6_suspension_illiquidity`.
- The v1 boundary scan used 300 paths per cell, with the matched weight calibrated on 200. BOUNDARIES_V2,
  CORRECTIONS_V2 and SENSITIVITY_BOUNDARIES said 400, which is the exploration study's count; corrected.
- Stationary deviation SD (σ_X) and annualized innovation volatility (x_vol) are distinguished in every
  current document. The v1 documents keep their correction banners, and the frozen protocol is unchanged.
- FINAL_REPORT's reproduction section lists the v3 commands. Every v3 command was run from the repository
  root in this round. The v1 and v2 commands were checked to start from the repository root but not rerun
  in full, because they write into the preserved `results/` and `results_v2/`; the section now says to run
  them in a separate clone at f004235 or c365adb. One check of `p4e3_analyze.py`, which has no `--help`,
  rewrote `results/confirm_verdicts.json`; the file was restored from git before anything was committed.

## 5. What survived, weakened or changed

| Finding | v3 status |
|---|---|
| Without return predictability no policy beats its matched mix by the margin | **Survived** (verdicts identical) |
| Gains need price-level reversion; paying regions differ by policy (v2 maps) | **Survived** |
| CORE70_dip passes the frozen rule; weak candidate | **Survived** as recorded; its lead over the passive hold overstates timing (section 2) |
| Fast paying reversion is "reliably detectable at about −0.18 or more" | **Changed**: 80% power needs about −0.29; most paying cells cannot be confirmed by this test |
| Historical test design | **Changed**: one benchmark and estimand from screening to final test; four stages; power gate |
| Execution engine is correct for exactly funded orders and integer capital | **Fixed**; no result moved by more than 3e-11 in wealth terms |

## 6. Final runs

- Full test suite: 1,334 passed (1,319 before this round, plus the 15 new tests). Ruff check clean on
  `src`, `scripts` and `tests`.
- Independent review script, rerun with `--simulate` after every change: no failure. The four earlier
  failures now pass (ten shares at $1,000.30, integer capital, 0 of 19,001 exact-budget underfills, and the
  full D6 key; the script's abbreviated-key check no longer fails because the comparison script accepts a
  unique prefix). Its other diagnostics match this round's results: the 97 confirmation verdicts agree
  (largest difference 1.4e-12 pp), every v2 interval and region rescored the same, all 16 CORE70_dip
  decompositions agree, and its power and benchmark figures equal those in V3_TABLES.md.

## 7. Readiness

Experiment 3 is ready to close. No conclusion changed. Two readings changed: a ten-year autocorrelation
test can confirm only the fastest paying reversion, and CORE70_dip's lead over a passive hold overstates its
timing. What remains open is a decision, not a defect: whether to run the historical falsification test in
HISTORICAL_VALIDATION_PROPOSAL.md revision 3, whose own power gate expects most paying regions to end
inconclusive.

## 8. Amendment to the historical proposal (same day, docs only)

A review of commit 58a3c9e found two gaps in HISTORICAL_VALIDATION_PROPOSAL.md revision 3. Both are fixed
in the proposal's sections 5 and 6. Nothing was rerun and no result changed.

- **Intervals that contain the margin.** Section 5 defined Below margin as an interval "above 0 but
  includes or lies below +0.25 pp", so an interval such as [+0.05, +2.0] was labelled Below margin and
  section 6 then closed the policy as not capturing enough. Such an interval does not show the effect is
  below the margin; it is unresolved. Below margin now requires the whole interval to lie between 0 and
  +0.25 pp, and any interval whose upper end is above +0.25 pp while its lower end is not is Inconclusive
  (with a note on whether it excludes 0). The four outcomes are now exhaustive and non-overlapping, with a
  stated side for each exact endpoint, and section 6 treats Inconclusive as unresolved, not as evidence
  against the policy. The simulated maps were not affected: their classifier in `scripts/p4e3_v2_study.py`
  and `scripts/p4e3_v3_study.py` already required the upper end to lie below the margin for region b.
- **Exposure gap between C and V.** The matched mix weight is frozen from the policy's mean exposure on C.
  If the policy's realized exposure on V differs, the comparison mixes timing with a market-exposure
  difference, which the frozen weight's standard error does not cover. Stage 4 now reports the gap
  g = e_V − w with an interval beside every result; a result can be Supported only if |g| ≤ 5 percentage
  points, otherwise it is Inconclusive (exposure gap). A comparison against a mix re-matched to e_V is
  reported as a diagnostic only. The power gate also simulates g at the planned window lengths and drops a
  policy whose simulated 95th percentile of |g| exceeds 5 pp. The 5 pp threshold is a choice fixed before
  any data, not a fitted value.

Readiness (section 7) is unchanged: Experiment 3 is ready to close, and whether to run the historical test
is Brian's decision.
