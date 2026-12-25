# Experiment 1: final simulator corrections, v1.2 (2026-12-25)

Version: results v1.2. A second independent review of commit `15ad424` (the v1.1 corrections)
found five more simulator issues. This round fixed those five and changed nothing else: no
trading policy, parameter, target rule, environment, seed or acceptance criterion was changed,
and no new experiment was run. The frozen v1 results (`results/*.json`) and the v1.1 reruns
(`results/v1_1_bugfix/`) are kept as they were; the v1.2 reruns are in `results/v1_2/`.

Code: commit `32599ba` on `research/phase4-dynamic-trading`. Reproduction script
`scripts/p4e1_v12_repro.py`; outputs `bugfix_v12/repro_before.json` (code `15ad424`, all five
fail) and `bugfix_v12/repro_after.json` (code `32599ba`, all five pass). Regression tests:
`tests/test_position_v12.py` (38 tests). Result comparison: `scripts/p4e1_v12_compare.py`
writes `bugfix_v12/result_changes.json`.

## 1. Summary

| Issue | Reproduced on `15ad424` | After the fix | Effect on Experiment 1 results |
|---|---|---|---|
| 1. A forced exit vanished when its sale failed | weight 25% at closes 13 and 14 after a one-session exit signal whose sale had no open price (daily and weekly) | retried at the next open: weight 0 at close 14 | none (no experiment uses forced exits) |
| 2. A mandatory cap cut below the minimum trade size was dropped | $1,000, 30% cap, $75 minimum: daily policy stays at 30.23%; weekly cuts to 25% | both cut to 25% at the next open | none (no experiment combines a minimum trade size with the cap) |
| 3. Minimum-fee feasibility used proportional + minimum fee | $1,001.10, 3 shares of $100 requested at 5 bp, $1 minimum: 2 filled | 3 filled | $1,000 and $10,000 whole-share cells with a $1 fee, at most 0.14 pp |
| 4. A fee-funded buy could push an unchanged holding above its cap | A at 29.99%, B bought at 50 bp: A ends at 30.03% | A ends at 30.00% exactly | whole-share cells, at most 0.14 pp (together with issue 3) |
| 5. Prints during a suspension moved the valuation | suspension 10–12 with prints 80/70/60: wealth 100,000 → 90,000 → 85,000 → 80,000 → 100,000, no stale count | 100,000 throughout, 3 stale sessions | none (the synthetic markets have no suspensions) |

Of the five result sets, four are identical to v1.1 to a relative tolerance of 1e-12: the
frozen confirmation (all 6,389 numbers, every classification), the attribution, the turnover
decomposition and the reviewer reproduction. In the exploration, 30 of 1,601 policy cells move,
all in the whole-share account-scale cells (stage b4, 5 bp). The largest change is −0.14 pp
against a Monte Carlo standard error of 0.90 pp. No statement in `FINAL_REPORT.md`,
`DECISION_MEMO.md`, `EXPLORATORY_RESULTS.md` or `ROBUSTNESS_AND_FAILURE_MODES.md` changes.

## 2. Root causes and fixes

### 2.1 Persistent mandatory exits

**Case.** Two names at 25%. An exit signal for A is set at the close of session 12 only; the
open of 13 has no price for A. Daily and weekly decision policies.

**Before.** A was still 25% at the closes of 13 and 14 under both policies: the signal was read
only on the session it was set, so when the sale failed at the open of 13 nothing remembered it.

**Root cause.** `forced` was applied as a per-session mask with no state.

**Fix.** The simulator keeps a pending-exit flag per path and name. It is set when an exit
signal arrives for a held name and stays set until the position is fully gone. Every session
the pending names get a mandatory sell order for the whole remaining holding, whatever the
decision frequency, and the order is retried at each executable open. While a name's exit is
pending it gets no buy: the mandatory check sets its request to 0, so a discretionary request
cannot override it. A missing close, a missing open, a suspension or a sale cut short all leave
the flag in place; the order is simply not sent until the name can trade. The only documented
cancellation is a delisting: the position becomes cash at its final value and the exit is
recorded as cancelled. New counters: `exits_pending` (exits started), `exit_retries` (sell
orders sent again for an exit already pending), `exits_completed`, `exits_cancelled`,
`exit_pending_sessions` (path-sessions with an exit still open after the close).

**After.** Weight 0 at the close of 14 under both policies; one exit started, retried once and
completed.

**Tests.** `test_review_forced_exit_survives_a_failed_sale` (daily and weekly),
`test_pending_exit_waits_through_a_suspension_and_missing_quotes` (suspended opens with prints
and a missing close in a row), `test_pending_exit_blocks_discretionary_buys_of_the_name` (three
failed sales in a row; every session asks to sell, never to buy; the name is bought back only
after the exit completes), `test_pending_exit_is_cancelled_only_by_delisting`,
`test_forced_signal_on_a_name_not_held_creates_no_pending_exit`.

This also removes v1.1 limitation 2 ("a forced exit on an untradeable session is not carried
forward").

### 2.2 Mandatory reductions and minimum trade sizes

**Case.** $1,000, 25% target, 30% hard cap, minimum trade $75, price 100 → 130 at the open of
11 (weight 30.23% at the close of 11).

**Before.** The weekly policy cut A to 25% at the open of 12 (an off-cycle mandatory order).
The daily policy left it at 30.23%: its own request already was 25%, so the mandatory check
"changed nothing", the order counted as discretionary, and the $56 sale fell under the $75
minimum.

**Root cause.** On decision days an order was marked mandatory only if the mandatory check
changed the discretionary request. An identical request from the trade rule hid the breach.

**Fix.** An order is mandatory if the mandatory check changed the request, or the name is above
the hard cap at the close, or it has a forced or pending exit, on every session. Mandatory
orders are exempt from `min_notional`; discretionary orders are filtered as before.

**After.** Both policies cut to 25% at the open of 12.

**Tests.** `test_review_mandatory_cut_ignores_minimum_trade_size` (daily and weekly),
`test_mandatory_cut_with_whole_shares_and_minimum_fee`, `test_discretionary_small_orders_are_still_filtered`.

### 2.3 Exact minimum-fee accounting in feasibility checks

**Case.** Capital $1,001.10, share price $100, hard cap 30%, 3 shares requested, 5 bp, $1
minimum fee.

**Before.** 2 shares filled. The feasibility checks charged each order `k × notional + fee_min`
($1.15) instead of the fee actually charged, `max(k × notional, fee_min)` ($1.00). With
$1.15, 3 shares give 300 / 999.95 = 30.002% of post-fee equity, above the cap; with the real
fee, 300 / 1,000.10 = 29.997%.

**Fix.** All execution-time checks (cash, gross headroom, the bought name's cap and the new
post-fee check of §2.4) now use the fee each filled order actually pays and post-fee equity.
The fee depends on which orders survive (an order scaled to zero pays no minimum fee), so the
pro-rata scale is found by bisection when a minimum fee applies (60 halvings, floored to whole
shares where needed). Without a minimum fee the closed forms of v1.1 are kept unchanged. A
feasible requested set is never scaled. The cap clip that runs before the scaling uses the fees
of the requested set, which is exact when the set is filled in full.

**After.** 3 shares filled; the reviewer's 300-path diagnostic (below) has no feasible set
reduced.

**Tests.** `test_review_exact_minimum_fee_fills_the_feasible_order`,
`test_two_simultaneous_buys_with_minimum_fees_are_not_reduced`,
`test_cash_check_uses_the_actual_fee_not_proportional_plus_minimum`,
`test_dropping_an_order_removes_its_minimum_fee`, and
`test_limit_buys_is_exact_never_reduces_a_feasible_set_and_returns_a_feasible_one`, a property test
(6 seeds × 4 fee and share settings × 400 random portfolios with 4 names) against an
independent exact checker: every feasible request is filled unchanged and every result is
feasible. `test_review_small_account_reductions_are_gone` repeats the reviewer's check on 40
paths of the $1,000 / $1-fee configuration.

### 2.4 Post-fee whole-portfolio cap enforcement

**Case.** A drifted to 29.99% (cap 30%); the policy keeps A and buys B at 50 bp.

**Before.** A ended at 30.03%: B's purchase fee lowered equity, so the unchanged holding in A
rose above the cap. Only the bought name was checked.

**Fix.** After the buys and their actual fees, every name that was within the cap at the open
must still be within the cap of post-fee equity, whether it was bought or not. Three cases are
kept apart and counted:

- **passive breach** (`passive_breach_open`): a name already above the cap at the open, from
  price moves. It does not block buys; the next session's mandatory check cuts it.
- **avoidable execution-induced breach** (`exec_breach_prevented`): buys that would push a name
  within the cap over it. The buys are scaled pro rata until the constraint holds; nothing is
  sold to make room, so no forced liquidation is added.
- **unavoidable breach** (`exec_breach_unavoidable`): a breach after the trades that the buy
  limit could not prevent, for example the fee of a risk-reducing sale. Sales are never limited;
  the breach is recorded and cut by the next mandatory check.

Cash feasibility and the gross headroom rule hold as before.

**After.** A ends at exactly 30.00%; B is bought only up to the amount whose fee keeps A within
the cap (about 6.7% of equity at 50 bp in this example).

**Tests.** `test_review_buying_b_cannot_push_unchanged_a_above_its_cap` (with and without a
minimum fee; B's fill matches the analytic limit 0.0001 / (0.30 × 0.005)),
`test_passive_breach_does_not_block_buys_and_is_cut_next_session`,
`test_sales_are_never_blocked_and_their_fee_breach_is_recorded`.

### 2.5 Suspension and stale-price consistency

**Case.** A held position is suspended on sessions 10–12 while the data still prints 80, 70,
60; trading resumes at 100.

**Before.** Wealth 100,000 → 90,000 → 85,000 → 80,000 → 100,000 and no stale session counted:
the suspension blocked orders, but the valuation used the prints.

**Fix.** An explicit suspension overrides ordinary tradability in both the vectorised and the
reference executor, and also in valuation: prints during a suspension are ignored, the mark is
the last valid pre-suspension close, each suspended session on a held position counts as a
stale mark, and the existing stale limit (5 sessions; stop by default, `carry_flagged`
diagnostic mode) applies. Fresh valuation resumes with the first valid close after the
suspension. Delisting and confirmed permanent loss are unchanged: a delisting during a
suspension turns the holding into cash at its final value.

**After.** 100,000 throughout; 3 stale sessions.

**Tests.** `test_review_prints_during_a_suspension_do_not_move_the_mark`,
`test_suspension_longer_than_the_stale_limit_stops_the_run` (both executors raise; the diagnostic
mode counts 2 sessions beyond the limit), `test_valuation_resumes_fresh_after_the_suspension`,
`test_delisting_during_a_suspension_keeps_the_final_value`.

## 3. Interactions and the two executors

Every simulator test above runs both `run()` and `reference_run()` and requires the same wealth
path (relative 1e-12). In addition:

- `test_pending_exit_with_suspension_prints_minimum_fee_and_whole_shares`: a pending exit through
  a suspension with prints, whole shares, a $1 fee and a minimum trade size: no phantom
  drawdown, the exit completes at the first live open.
- `test_mandatory_cut_and_exact_fees_together`: a cap breach whose cut is below the minimum
  trade size, with whole shares and a $1 fee.
- `test_reference_matches_vectorised_with_v12_events`: 3 policies × 2 configurations
  (fractional; whole shares, $3,000, $1 fee, $60 minimum) on a market with every event type at
  once (missing closes, dead opens right after exit signals, suspensions with prints, a
  delisting); the executors agree to 1e-10 and buys never take gross above the Phase 3 headroom.

The existing stress test in `tests/test_position_bugfix.py` asserted `gross ≤ 60%` on a
close-to-close measure. After the suspension fix that measure can read 60.16% when a name
resumes at a higher open than its carried mark: the numerator uses the open price, the
denominator the previous close's carried value. Execution was correct. The test now checks the
actual rule at the open (gross after buys ≤ max(limit, gross after realised sales)), recorded in
two new diagnostics, `gross_open` and `gross_after_sales`.

## 4. The reviewer's 300-path diagnostic

Configuration: base environment, seed 20261227, 300 paths, 5 bp, capped linear target. A
"reduction" is a session where the execution-time limits scaled a requested buy set; it is
"unneeded" if the requested set was feasible.

| Cell | Policy | Before (`15ad424`): paths / events | After (`32599ba`): reviewer's definition | After: full definition |
|---|---|---:|---:|---:|
| $1,000, $1 fee | A5 weekly | 21 / 22 of 570 | 18 | 0 |
| $1,000, $1 fee | A1 daily | 71 / 75 of 2,127 | 75 | 0 |
| $1,000, $1 fee | B partial 0.33 | 38 / 41 of 1,112 | 0 | 0 |
| $1,000, $1 fee | F EWMA 5 + partial 0.5 | 17 / 18 of 530 | 0 | 0 |
| $1,000, no fee | A1 daily | 0 | 3 | 0 |
| $10,000, $1 fee | all four | 0 | 0 | 0 |

The before column matches the reviewer's counts exactly. The reviewer's definition checks
cash, gross and the bought names' caps only. After the fix, the remaining flags under that
definition are buys correctly limited by the new post-fee check on names that were not bought
(§2.4); counting that constraint, no feasible request is reduced in any cell. (Output:
`bugfix_v12/repro_before.json`, `bugfix_v12/repro_after.json`.)

## 5. Affected results

All five result scripts were rerun with the corrected code, with unchanged scripts, seeds and
path counts. Because the post-fee cap check can in principle bind in any capped cell with costs,
the affected set could not be known without rerunning; the comparison then showed which files
changed. Summary from `bugfix_v12/result_changes.json`:

| Result set | Numbers compared | Changed (relative 1e-12) |
|---|---:|---:|
| Frozen confirmation (`exp1-confirmation-v1`) | 6,389 | 0 |
| Attribution | 1,401 | 0 |
| Turnover decomposition | 329 | 0 |
| Reviewer reproduction | 184 | 0 |
| Exploration | 97,682 | 1,869 |

All 1,869 changed exploration numbers are in four whole-share rows of stage b4 (5 bp):
$1,000 with a $1 fee (1,029), $1,000 without a fee (558), $10,000 with a $1 fee (168) and
$100,000 with a $1 fee (114). Log growth moves in 30 of the 1,601 policy cells. The largest
moves:

| Row | Policy | v1.1 | v1.2 | Change (pp) | SE (pp) |
|---|---|---:|---:|---:|---:|
| $1,000, $1 fee | A5 weekly at gross 1.0 | −21.01% | −21.14% | −0.14 | 0.90 |
| $1,000, $1 fee | F Kalman (observable) | −41.01% | −40.98% | +0.03 | 0.91 |
| $1,000, $1 fee | F Kalman + partial 0.5 | −9.99% | −9.97% | +0.02 | 0.76 |
| $10,000, $1 fee | A5 weekly at gross 1.0 | 9.44% | 9.45% | +0.01 | 0.62 |
| $1,000, $1 fee | B partial 0.33 | −8.59% | −8.60% | −0.01 | 0.71 |

Every other move is below 0.01 pp; outside the $1,000 rows the largest is 0.014 pp. The numbers
quoted in the documents change only in the second decimal: at $1,000 with a $1 fee, forecast
smoothing with partial 0.5 −3.37% → −3.38% and monthly rebalancing −0.25% → −0.26%; partial
0.33 stays −8.6% and weekly −21.13%. Notes saying so were added under the affected tables of
`EXPLORATORY_RESULTS.md` and `ROBUSTNESS_AND_FAILURE_MODES.md`; their text is otherwise unchanged.

**Effect on conclusions.** None. The confirmation classes, primary tests, attribution,
turnover decomposition and the small-account statements (a minimum-fee problem at $1,000 and
$10,000) are unchanged.

## 6. Remaining limitations

1. **Pro-rata scaling, not integer-optimal.** When a buy set is infeasible all buys are scaled
   by one factor and whole shares are floored. With very small accounts this can leave cash that
   a different integer choice would use: three $100 one-share orders with $1 fees and $302.50 of
   cash fill none, although two would fit (`test_dropping_an_order_removes_its_minimum_fee`).
   The result is always feasible; it is not always maximal.
2. **The cap clip uses the fees of the requested set.** When a set is then scaled and some
   orders drop to zero, the clip was computed with slightly higher fees than are paid, so it can
   be conservative by up to `k × Δnotional` for the remaining orders.
3. **Only a delisting cancels a pending exit.** An exit stays pending through any length of
   suspension (limited in practice by the stale-price limit, which stops the run by default).
   No time-out or manual cancellation rule exists.
4. **The `mandatory` order counter** now counts each session on which a pending exit is
   attempted, so it is not comparable with v1.1 counts on runs with failed exits. No experiment
   result uses it.
5. **Return-variance estimates still use reported closes,** including prints during a
   suspension. Valuation ignores them; the risk estimate does not. No experiment has
   suspensions.
6. **Passive breaches are cut one session later.** A breach caused by the opening price is not
   cut at that same open (the order was sized at the previous close); it is cut at the next
   open, as in v1.1.
7. The v1.1 limitations that remain: no liquidity-driven partial fills; suspensions share the
   stale-price limit; off-cycle mandatory sale proceeds stay in cash; no driver or group limits
   in the closed-loop runner; the synthetic markets have no missing prices, suspensions or
   delistings; same-open sale proceeds fund same-open buys (no T+1 settlement).

No additional unrelated problem that affects these corrections or the primary conclusions was
found.
