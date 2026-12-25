# Experiment 1: simulator corrections after the independent review (2026-12-25)

Version: results v1.1. The frozen Experiment 1 results (v1, `results/*.json`, protocol
`exp1-confirmation-v1`) are kept unchanged. The corrected reruns are in `results/v1_1_bugfix/`.
This round fixed five issues and changed nothing else: no trading policy, parameter, target rule,
environment or acceptance criterion was changed, and no new experiment was run.

Code: fix commit `dccd98b` on `research/phase4-dynamic-trading`. Reproduction script
`scripts/p4e1_bugfix_repro.py`; outputs `bugfix/repro_before.json` (code `3b27742`, all five fail)
and `bugfix/repro_after.json` (code `dccd98b`, all five pass). Regression tests:
`tests/test_position_bugfix.py`. Result comparison: `scripts/p4e1_bugfix_compare.py` writes
`bugfix/result_changes.json`.

## 1. Summary

| Issue | Severity | Reproduced on v1 | After the fix | Effect on Experiment 1 results |
|---|---|---|---|---|
| Mandatory checks skipped on non-decision days | P0 | weight 0.25 after a one-day forced exit under weekly rebalancing | weight 0 at the next open | Monthly rows move by less than 0.01 pp; no conclusion changes |
| Gross limit broken after a failed sale | P0 | gross 100% against a 50% limit | gross 50% | None measurable (experiments use a 100% limit and every open prints) |
| Missing close marked as zero | P0 | wealth 100,000 → 75,000 → 100,000 | 100,000 throughout | None (the synthetic markets have no missing prices) |
| Integer rounding above the hard cap | P0 | 1 share of $400 = 40% against a 30% cap | 0 shares | Material only in the $1,000 whole-share cells (exploration) |
| Forecast statistics ignore `signal_lag` | P1 | changing an unavailable forecast moves Kalman orders by up to 63 shares, hysteresis by 266 | 0 for all rules | Kalman rows in stale-signal cells move by up to 0.16 pp |

The frozen confirmation keeps every classification. Its largest change is 0.02 pp
(cell C3, Kalman filter with partial 0.5). No statement in `FINAL_REPORT.md` or
`DECISION_MEMO.md` changes. Two exploratory statements about $1,000 accounts change in size
(§4.3).

## 2. Root causes and fixes

### 2.1 P0: mandatory risk checks on non-rebalancing days

**Root cause.** `run()` and `reference_run()` called the trade rule and `apply_mandatory` only on
decision sessions (`decide_every`, `offset`). On every other session nothing ran, so a forced exit
flagged on a Tuesday was never seen by a policy that decides on Wednesdays, and a position pushed
above the 30% hard cap by prices stayed above it until the next decision day.

**Fix.** Mandatory checks run on every session. On a non-decision session the discretionary request
is "hold" (`w_req = w_pre`); `apply_mandatory` then applies the long-only rule, the gross limit, the
hard cap and forced exits. Orders are sent only for names whose request a mandatory rule changed, so
a weekly policy still trades weekly for discretionary reasons. These orders are exempt from the
minimum order size. New counter: `mandatory_off_cycle`.

**Tests.** `test_review_forced_exit_on_a_non_rebalancing_day_is_executed`,
`test_passive_cap_breach_between_weekly_decisions_is_cut_next_open`,
`test_off_cycle_days_send_no_orders_without_a_mandatory_reason`.

### 2.2 P0: risk-budget breach after failed sales

**Root cause.** At the open, buys were scaled only to the cash actually available. Gross exposure
was checked at decision time on the requested weights, which assumed the sales would fill. When the
sale of A failed (no open price), the purchase of B was still affordable from the $50,000 of spare
cash, and gross went to 100%. The Phase 3 engine's execution-time headroom rule had not been carried
into the closed-loop runner (the v1 audit listed it under "not re-implemented").

**Fix.** Buys are now checked at the open against what actually happened, with the Phase 3 rules:

1. buys never take gross above `max(max_gross, gross after the realised sales)` (the Phase 3
   headroom rule: a failed sale cannot be replaced by a buy funded with spare cash, but a position
   that is already over the limit is not force-sold by this check);
2. no buy takes a name above the hard cap, valued at the open price against post-sale equity;
3. buys and their costs fit in the cash held plus realised sale proceeds.

When a limit binds, buys are scaled down pro rata and the shortfall is recorded as unfilled; whole
shares are floored. The rules are written in vectorised form in `limit_buys()` (the Phase 3 engine
works per date on pandas objects, so its code could not be called directly) and line by line in
`reference_run()`. New counters: `risk_limited_events`, `cap_limited_events`.

**Partial fills.** The runner models two kinds: an order that cannot fill at all (no open price,
suspension, delisting) and a buy that is scaled down by the cash, gross or cap limit. A single order
that fills only in part because of limited liquidity is not modelled (§5).

**Tests.** `test_review_failed_sale_cannot_take_gross_above_the_limit` (the reviewer's case),
`test_partial_rotation_buys_only_what_realised_sales_freed` (two sales, one fails),
`test_buys_cannot_exceed_the_per_name_cap_at_the_open`, and the gross-limit check in the stressed
equivalence test.

### 2.3 P0: missing prices created phantom drawdowns

**Root cause.** Holdings were valued at the session close. A close of 0 or NaN valued the position
at 0, so a one-session missing quote on a 25% position showed a 25% loss that reversed the next day.
The v1 test `test_untradeable_asset_is_left_alone` encoded this as the expected result (wealth
70,000 when a close went missing).

**Fix.** The runner now follows the Phase 3 price policy (`pts.portfolio.pricing`):

| Case | Valuation | Trading |
|---|---|---|
| Temporarily missing or invalid quote (0, negative, NaN) | last valid close | no orders and no fills without a fresh price |
| Stale price older than `max_stale` (5) sessions on a held position | stops the run with `StalePriceError` (default), or `on_stale_limit="carry_flagged"` keeps the mark and counts `stale_beyond_limit` | none |
| Trading suspension (explicit `suspended` flags) | last valid close, same stale limit | no orders or fills even if prices print |
| Delisting (explicit `delist` events: session, final value per share) | position becomes cash at the final value at that session's open, without cost | none after |
| Confirmed permanent loss | delisting with final value 0, the only way a holding is valued at 0 | none |

Returns for the volatility estimate use valid closes only. New counters: `stale_marks`,
`stale_beyond_limit`, `suspended_days`, `delistings`.

**Corrected test.** `test_untradeable_asset_is_left_alone` now expects wealth to stay at 100,000
through a three-session gap and no orders for the unpriced name; a note in the test records the
correction.

**Tests.** `test_review_temporary_missing_quote_is_not_a_drawdown[0, nan, -1]`,
`test_stale_beyond_the_limit_stops_the_run_by_default`, `test_stale_beyond_the_limit_carry_flagged_mode`,
`test_suspension_blocks_trading_but_keeps_the_mark`,
`test_delisting_is_the_only_way_to_lose_the_position[0 and 40]`.

### 2.4 P0: integer rounding broke the hard position limit

**Root cause.** With whole shares, target share counts were rounded half up after the mandatory
checks. A 25% target in a $1,000 account at $400 is 0.625 shares, which rounded to 1 share, or 40%.
Nothing checked the rounded order against the cap.

**Fix.** Constraint-aware rounding in `target_shares()`: round half up, then round down any name
whose rounded count would exceed the hard cap, then, while gross exceeds `max_gross`, round down the
rounded-up name with the largest rounding excess (exact ties go to the lowest index, so the two
implementations agree). The execution-time cap check (§2.2) catches breaches that only appear at the
open price.

**Tests.** `test_review_integer_rounding_respects_the_hard_cap` (the reviewer's case: 0 shares),
`test_integer_rounding_still_rounds_up_when_the_cap_allows`,
`test_integer_rounding_respects_max_gross`,
`test_integer_reduction_of_a_breach_never_stays_above_the_cap`.

### 2.5 P1: information leakage in stale-forecast experiments

**Root cause.** With `signal_lag = 1` the target used the forecast from close t−1, but
`estimates()` computed forecast persistence (lag-1 and lag-2 autocorrelation), forecast scale and
related statistics from the forecast history up to close t. The Kalman filter, hysteresis and the
benefit rule read these, so an unavailable forecast changed current orders.

**Fix.** Every forecast-dependent estimate uses `available_forecast(F, signal_lag)`, the same
information boundary as the target.

**Tests.** `test_review_unavailable_forecast_cannot_change_current_orders` for the Kalman filter,
hysteresis, the benefit rule and forecast EWMA (orders at t are identical when the forecast at t is
multiplied by 50, and change once that forecast becomes available), and
`test_lagged_estimates_equal_estimates_on_the_shifted_forecast`.

## 3. Reference and vectorised implementations

Both runners were changed together. Equivalence (relative wealth error below 1e-10) is tested on the
v1 policy set and, new in this round, under every event type at once: missing quotes and dead opens,
random forced exits, a suspension, a worthless delisting and a cash-out delisting, a 20% cap, a 60%
gross limit and a one-session signal lag, for four policies (weekly immediate, partial 0.3, cost-aware
band, Kalman with partial 0.5) under fractional shares and under whole shares with fees
(`test_reference_matches_vectorised_under_all_event_types`).

Validation: full suite **1,150 passed** (v1: 1,119; 31 new tests). `ruff check` and
`ruff format --check` are clean on `src`, `tests` and `scripts` except one file the round did not
touch (`scripts/profitability_calcs.py`, unformatted before this round). The 31 lint findings in
`reports/b1/validation/rev2_diagnosis/*.py` also predate this round. Strict JSON check on
`docs/phase4`: passed.

## 4. Affected results

All five Experiment 1 result sets were rerun with the corrected code and the original scripts,
seeds and path counts (about 25 minutes on 4 cores). The confirmation rerun uses the frozen protocol
unchanged; it is a correction rerun, not a second confirmation.

| Result set | Numbers compared | Changed | What changed |
|---|---:|---:|---|
| `reviewer_repro.json` | 184 | 0 | Identical |
| `turnover.json` | 329 | 8 | Only the "$1,000 whole shares" timeline row: log growth 9.156% → 9.155%, turnover 41.595× → 41.596×. Decomposition and ablations identical. |
| `exploration.json` | 97,682 | 4,549 | 82 of 1,601 policy cells, in 32 of 103 cells (§4.1, §4.3) |
| `confirmation.json` | 6,389 | 493 | All classifications unchanged; primary-test means change by at most 4×10⁻⁶ pp (§4.2) |
| `attribution.json` | 1,401 | 137 | Derived from the two above; break-even costs move in the fifth significant figure (hl60 monthly-vs-weekly crossing 1.8276 → 1.8275 bp) |

### 4.1 Exploration outside the $1,000 cells

- Monthly rebalancing rows move by less than 0.01 pp (largest: high volatility at 5 bp,
  5.068% → 5.059%). This is the off-cycle cap check: between monthly decisions, price drift can push
  a name above 30%, which v1 left alone until the next decision.
- Stale-signal cells: the Kalman filter rows fall by 0.05 to 0.16 pp (largest: Kalman alone at
  20 bp, 0.12% → −0.04%, standard error 0.47 pp). This is the lag fix: in v1 the filter's
  persistence estimate saw one more session of forecasts than the target did.
- $10,000 and $100,000 whole-share cells: changes of at most 0.05 pp.

### 4.2 Frozen confirmation (v1 protocol, rerun with corrected code)

| | v1 | v1.1 |
|---|---:|---:|
| C3 (one-session stale signal, 5 bp): Kalman + partial 0.5, log growth | 11.306% | 11.285% |
| C3: Kalman + partial 0.5 minus weekly | +3.19 pp | +3.17 pp (SE 0.05) |
| Monthly rows, all cells | | changes below 0.0001 pp |
| Every other policy and cell | | unchanged to 1e-12 |
| Overall classifications (8 policies) | | identical |

C9 (whole shares, $10,000, $1 minimum fee) is unchanged: at that account size no rounded order hit
the cap or the gross limit.

### 4.3 The $1,000 whole-share cells (exploration b4, 5 bp)

These cells change materially because v1 rounding let names go above the 30% cap (at $1,000 two
shares of a $160 stock are 32%), after which the next session cut them back, creating extra trades.

| Policy | No min fee, v1 | No min fee, v1.1 | $1 min fee, v1 | $1 min fee, v1.1 |
|---|---:|---:|---:|---:|
| Daily immediate | 2.70 | 2.72 | −75.39 | −59.02 |
| Weekly immediate | 8.65 | 8.53 | −21.77 | −21.13 |
| Monthly immediate | 6.31 | 6.20 | 0.06 | −0.25 |
| Partial 0.2 | 2.80 | 2.86 | 1.87 | 0.97 |
| Partial 0.33 | 3.84 | 4.90 | 1.71 | −8.59 |
| Forecast EWMA 5 | 12.93 | 12.80 | −27.52 | −25.71 |
| Forecast EWMA 5 + partial 0.5 | 4.42 | 9.68 | 2.35 | −3.37 |

(Log growth, % a year, 300 paths; standard errors 0.4–1.2 pp.)

What still holds: a $1 minimum fee makes every frequently trading rule lose money at $1,000; partial
0.1 still freezes (0.9 orders a year). What changes: without a minimum fee, forecast smoothing with
partial 0.5 is no longer hurt by the small account (9.7%, close to its $100,000 value of 12.6% and
above weekly's 8.5%). The v1 sentence "small accounts change the ranking" is therefore only true with a
per-order minimum fee. With a $1 fee, partial rules no longer "look stable": partial 0.33 and smoothing
with partial 0.5 lose 3–9% a year. Notes pointing here were added to `EXPLORATORY_RESULTS.md` (point 13
and the b4 table) and `ROBUSTNESS_AND_FAILURE_MODES.md` (small-account table); the v1 numbers there are
kept.

### 4.4 Effect on the experiment's conclusions

None of the conclusions in `FINAL_REPORT.md`, `DECISION_MEMO.md`, `POLICY_COMPARISON.md`,
`ECONOMIC_ATTRIBUTION.md` or `TURNOVER_DECOMPOSITION.md` depends on a number that changed by more
than 0.02 pp. The decision memo's small-account caution still applies, now stated as a minimum-fee
effect.

## 5. Remaining limitations

1. **No liquidity-driven partial fills.** An order on a session with a valid open fills in full
   unless a cash, gross or cap limit scales it. Partial fills from limited volume need a volume model
   and are left for Experiments 2 and 3.
2. **A forced exit on an untradeable session is not carried forward.** If a name is flagged on a
   session when it cannot trade, the exit is not queued; the flag must stay on until the name trades.
   Callers that generate forced exits should keep the flag set until the position is gone.
3. **Suspensions share the stale-price limit.** A suspension longer than five sessions on a held
   position stops the run in the default mode, as in Phase 3. Longer suspensions need the diagnostic
   mode or an explicit delisting event.
4. **Off-cycle mandatory sales go to cash.** On a non-decision session the proceeds of a mandatory
   reduction stay in cash until the next decision; nothing is bought with them.
5. **Driver and group constraints** are still only in the Phase 3 engine; the closed-loop runner has
   the per-name cap, the gross limit and the execution-time headroom rule, but no group limits.
6. **The synthetic markets have no missing prices, suspensions or delistings,** so the price-policy
   fix (§2.3) is checked by tests only. A market generator with these events would be needed to
   measure its effect on results.
7. **T+1 settlement** is still not modelled: same-open sale proceeds fund same-open buys.
