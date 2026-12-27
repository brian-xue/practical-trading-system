# Experiment 1 — Correction v1.4: repeated small sales under a minimum fee (2026-12-27)

The issue deferred at the close of Experiment 1 (v1.3): with a minimum fee per order, a
portfolio whose prices and targets did not change could keep selling in small amounts. It was
reproduced independently, confirmed, fixed in both executors (`sim.run` and
`sim.reference_run`) and checked against every Experiment 1 result. No Experiment 1 conclusion
changes. The frozen results and the v1.1/v1.2 reruns are untouched; the v1.4 reruns are in
`results/v1_4/`.

## 1. Reproduction

Two names at $100, flat for 60 sessions; target 45% each, gross limit 90%, $10,000, 5 bp plus a
$1 minimum fee, fractional shares; daily and weekly immediate policies
(`scripts/p4e1_v14_repro.py`; the v1.3 column was run against commit `4b92f28`).

| Case | v1.3 sales | v1.4 sales |
|---|---:|---:|
| Daily, flat prices, unchanged targets | 104 | 0 |
| Weekly, flat prices, unchanged targets | 96 | 0 |
| Daily, 10% rise breaches the 90% gross limit, then flat | 64 | 2 (one cut per name) |
| Daily, 1% daily random walk, unchanged targets | 53 | 54 |

The last row is the control: real price moves create real drift, and a daily rule that trades
to exact weights must trade it. Those trades are legitimate and stay (one extra sale here comes from a gross cut that now leaves room for its fees). Only trades that
happen with no price move at all were wrong.

## 2. Root cause

Three separate defects, which together produced a sale nearly every session:

1. **The gross cut ignored its own fees.** When gross was over the limit, the mandatory cut
   scaled the weights to exactly the limit at the pre-fee wealth. The fees of that cut then
   lowered wealth, so gross was again just above the limit at the next session and the cut
   repeated. With proportional costs only the overshoot is tiny and stays below the
   tolerance; with a $1 minimum fee it is not.
2. **A rule trading to exact weights sold the drift its own fees had caused.** Paying a fee
   lowers cash, so the risky weights rise by a tiny amount. A daily rule sold that amount the
   next session, paid another $1, and so on.
3. **Floating-point noise counted as a breach.** The buy checks accept gross up to
   `max_gross × (1 + 1e-12)` plus 1e-9 in currency, but the breach test used an absolute
   1e-12, so states the buy checks had just accepted could start a mandatory cut.

## 3. Fix

1. `gross_over` uses a relative tolerance (`GROSS_RTOL = 1e-9`) everywhere the gross limit is
   tested.
2. With a minimum fee, `apply_mandatory` cuts so that gross at unchanged prices is within the
   limit **after** the estimated fees of the orders the request implies (iterated to a fixed
   point). With proportional costs only, the rule is unchanged.
3. With a minimum fee, a **discretionary** order whose fee is at least its own notional is not
   sent. Exits and mandatory cuts are always sent, however small. Dropped orders are counted in
   `fee_floor_dropped`.

What is a legitimate adjustment and what is not: a trade caused by a price move, a target
change, a forced exit or a risk-limit breach caused by prices is legitimate and is still made.
A trade whose only cause is the fee of the previous trade, or rounding noise, is not.

## 4. Regression tests (`tests/test_position_v14.py`, 8 tests)

No repeated sales at flat prices and unchanged targets (daily and weekly); one mandatory cut that
leaves room for its own fees; a cut smaller than the fee still goes, but only once; noise is not
a breach; price-driven rebalancing unchanged; an uneconomic discretionary order is dropped but a
small exit is not; nothing changes without a minimum fee. Each case runs on both executors.

## 5. Effect on Experiment 1

All five result files were rerun with the frozen scripts and seeds (`results/v1_4/README.md`).

| File | Numbers changed (of) | Effect |
|---|---:|---|
| confirmation | 0 (6,389) | identical; every classification unchanged |
| turnover decomposition | 0 (329) | identical |
| attribution | 0 (1,401) | identical |
| reviewer reproduction | 0 (184) | identical |
| exploration | 340 (97,682) | 6 of 1,601 policy cells, all whole-share account-scale cells; largest change −0.032 pp of annual log growth against a standard error of 0.91 pp |

Why so little: every Experiment 1 cell with a minimum fee also used whole shares. A fee-drift
sale is a fraction of a share, so whole shares rounded almost all of them away, and the gross
limit rarely bound exactly. The defect mattered for fractional-share runs with a minimum fee,
which Experiment 1 did not use but Experiment 2's small-account cell would have.

No Experiment 1 conclusion changes: the weekly full-rebalance default, the cost-scaled partial
rule above about 13 bp, the rejected bands and benefit rule, the forecast-smoothing finding and
the turnover decomposition all stand as written in `FINAL_REPORT.md`.

Detail: `bugfix_v14/result_changes.json` (`scripts/p4e1_v14_compare.py`).
