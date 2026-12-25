# Experiment 1 — Execution and accounting audit

What was checked before any Experiment 1 result was used, what was found, and what remains
a known limitation. Evidence for each item is a test in `tests/test_position_sim.py`,
`tests/test_position_rules.py` or `tests/test_p4_demos.py`, or a result file in `results/`.

## 1. Corrections to the first-round demonstrations (brief §3)

Commit a7eb50b. Details in `docs/phase4/DEMONSTRATIONS.md`.

| Item | Finding | Fix |
|---|---|---|
| 3.1 Grid "cash exhaustion" | `exhausted \|= held.all(1)` meant "every grid slot occupied", not "out of cash". In the declining-oscillation grid the reviewer's numbers reproduce: realised profit 13.13%, terminal wealth 0.78695, minimum cash 11.91% of initial capital, all slots occupied at some point. | Six separate diagnostics: all slots occupied, cash short for the next intended buy, actual cash exhaustion, risk-budget exhaustion, peak inventory utilisation, minimum cash. When several levels are crossed at once and cash covers only some, buys fill from the highest level down and the rest are recorded as unfunded. Tests cover each. |
| 3.2 Band claim | The text said the 10 pp band lowered net return in every configuration. The JSON shows it lowered it in 21 of 24 and raised it in 3 (for example half-life 5, 20 bp, full adjustment: 0.837% without, 0.912% with). | Text corrected; the three exceptions are listed; differences under one standard error are called indistinguishable. |
| 3.3 Timing | Demonstrations observe and trade at the same close. | Labelled "theoretical, same-close" everywhere. Formal experiments use close-t decisions and next-open execution. |
| 3.4 Stop benchmark | The stop strategy paid costs; the constant-exposure benchmark did not. | The same exposure-matched benchmark now also pays 10 bp per side, rebalanced daily and monthly. The frictionless one stays, labelled diagnostic. Costs move each comparison by at most 0.12 pp a year and change no conclusion: with i.i.d. returns the stop loses growth to the matched position (−0.68 pp at σ 20%), and it gains only under persistent regimes (+1.46 pp). |
| 3.5 Strict JSON | Phase 4 output used `NaN` tokens. | `src/pts/strict_json.py` (`allow_nan=False`, `null` for unavailable values) and `scripts/check_strict_json.py`; a test parses every Phase 4 JSON strictly. All Phase 4 outputs pass. |

**Phase 3 NaN status (still open, by decision):** seven frozen Phase 3 result files still
contain `NaN` tokens (`docs/phase3/m3/event_calibration_events.json`, `scaling.json`,
`smoke_summary.json`; `docs/phase3/m32/capital_results.json`, `env_validation.json`,
`selection_standalone.json`, `sizing_results.json`), as do two older reports under `reports/`.
They are frozen research outputs and were not rewritten. Python's `json` reads them; strict
parsers do not. Converting them is an owner decision (it changes frozen artefacts' bytes, not
their content).

## 2. Compatibility with Phase 3

`run(..., sizing="open")` reproduces Phase 3's `execute_fast` path by path: wealth to 1e-12 on the
Phase 3 test paths (seed 48719), the configuration behind the Phase 3 figure of 41.67× a year (`test_phase3_compatible_mode_reproduces_execute_fast`).
The capped-linear target matches the Phase 3 policy's targets exactly
(`test_capped_linear_equals_phase3_policy_targets`). The formal timeline (orders sized at
close t, filled at the next open) changes Phase 3's headline by under 0.01 pp in the base
market because the base market has no overnight move (§5).

## 3. Reference versus accelerated implementation

The vectorised `run()` and the plain per-path `reference_run()` agree to 1e-10 relative
wealth error on: immediate (daily, weekly), partial, absolute band, relative band, band to
boundary, cost-aware band, minimum-benefit rule, hysteresis, asymmetric speeds, target EWMA,
forecast EWMA, Kalman filter, zero-target exits and cost-scaled partial, under fractional
shares at 5 bp and under whole shares, $10,000, 20 bp, a $1 minimum fee and a $50 minimum
order. All experiment numbers come from `run()`.

Since the 2026-12-25 corrections both runners are also checked under every price and
execution event at once (missing quotes, dead opens, forced exits, a suspension, two
delistings, a 20% cap, a 60% gross limit, a one-session signal lag), for four policies under
fractional and whole shares (`test_reference_matches_vectorised_under_all_event_types`).

## 4. Invariants checked by tests

| Invariant | Test |
|---|---|
| Orders are sized with close-t prices; the next open never re-sizes them | `test_orders_are_sized_with_close_prices_not_the_next_open` |
| The rule sees drifted weights, not the last target | `test_manager_sees_drifted_weights` |
| A passive cap breach is cut back even if the rule would hold | `test_passive_breach_is_cut_back_even_when_the_rule_holds` |
| A forced exit overrides a band | `test_forced_exit_overrides_a_band` |
| A failed sale limits rotation buys; cash never negative | `test_failed_sale_limits_rotation_buys_and_keeps_cash_non_negative` |
| An overnight gap loss is exact | `test_single_overnight_gap_loss_is_exact` |
| Whole shares stay whole | `test_integer_shares_hold_whole_shares` |
| A name without a price is neither traded nor marked to zero (test corrected 2026-12-25: v1 expected a zero mark) | `test_untradeable_asset_is_left_alone` |
| Mandatory checks and forced exits run on every session, whatever the decision frequency | `test_review_forced_exit_on_a_non_rebalancing_day_is_executed`, `test_passive_cap_breach_between_weekly_decisions_is_cut_next_open` |
| A failed sale cannot be replaced by a buy that breaks the gross limit | `test_review_failed_sale_cannot_take_gross_above_the_limit`, `test_partial_rotation_buys_only_what_realised_sales_freed` |
| No buy takes a name above the cap at the open | `test_buys_cannot_exceed_the_per_name_cap_at_the_open` |
| Missing, stale, suspended and delisted prices follow the Phase 3 price policy | `test_review_temporary_missing_quote_is_not_a_drawdown`, `test_stale_beyond_the_limit_*`, `test_suspension_blocks_trading_but_keeps_the_mark`, `test_delisting_is_the_only_way_to_lose_the_position` |
| Whole-share rounding respects the hard cap and the gross limit | `test_review_integer_rounding_respects_the_hard_cap`, `test_integer_rounding_respects_max_gross` |
| With `signal_lag`, no estimate uses an unavailable forecast | `test_review_unavailable_forecast_cannot_change_current_orders` |
| Constant prices create no wealth | `test_constant_prices_create_no_wealth` |
| Under a martingale no policy creates expected wealth | `test_martingale_no_policy_creates_expected_wealth` |
| Decisions use the cost estimate; accounting uses the realised cost | `test_decisions_use_estimated_cost_and_execution_uses_realised_cost` |
| Deterministic replay | `test_deterministic_replay` |

Negative controls from brief §12 are covered by tests or by explicit cells: zero
information at zero and positive cost (tests, and confirmation cell C5); constant target and
constant prices (tests); extremely noisy targets (exploration `noise_heavy`); oracle forecast
(test and turnover ablation); one large gap (test); untradeable asset (test); failed and
partial sales (test); persistent adverse signal while holding (cell C7); rounding residuals
(§6); costs above forecast value (test, and the 50 bp exploration cells).

## 5. Known optimistic or simplifying assumptions

1. **No overnight move in the base market.** The forecast at close t predicts the
   open-to-close return of t+1, and open(t+1) = close(t). So waiting until the next open costs
   no signal. The reviewer reproduction measured what an overnight share does: with 30% of
   the predictable move overnight, full adjustment loses 0.31 pp at 5 bp and partial 0.2 loses
   0.21 pp (`results/reviewer_repro.json`). A one-session stale forecast is tested directly
   (cell C3).
2. **Same-open sale proceeds fund same-open buys.** This matches a margin-free cash account
   with immediate buying power. Under T+1 settlement on a cash-only account, rotations would
   be one session slower.
3. **Linear proportional costs.** No market impact, no spread widening with size. The
   stress-cost option scales costs with a volatility stress level; its effect was small
   (exploration `stress_costs`).
4. **Kalman filter scale.** The steady-state filter estimates persistence and noise share
   from the forecast's own lag-1 and lag-2 autocorrelation (252 sessions, pooled over names)
   and assumes the latent signal is AR(1). It is not told the true parameters. It is the
   only rule whose parameters are estimated rather than fixed.
5. **Correlation stress rarely triggers.** The `stress` environment raises correlation only
   when conditional factor volatility exceeds 1.2× its base level. With the default GARCH
   parameters this is rare, so `stress` results are close to `vol_clustering`. A stronger
   stress design is left for later.
6. **Driver and group limits** are not in the closed-loop runner (single-factor market with no
   groups); they stay in the Phase 3 engine. *(v1 also listed the risk-budget headroom check
   here. It was added to the closed-loop runner on 2026-12-25; see §8.)*

## 6. Problems found during Experiment 1 and how they were handled

| Problem | Effect | Handling |
|---|---|---|
| **Rounding trap.** With whole shares and a small account, a partial step smaller than one share rounds to zero, so a partial rule can stop trading entirely. | At $1,000 partial 0.1 traded nothing; partial rules logged 140–195 unfilled orders a year. | Reported as a finding (`ROBUSTNESS_AND_FAILURE_MODES.md`), not patched: a real small account has the same problem. Cell C9 confirms at $10,000 with a $1 minimum fee. |
| **Exposure leak in bands.** Bands that trade to the boundary keep residual positions in names whose target became zero, so gross drifts up to 0.75–1.0 against a 0.70 target. | Band returns mix exposure and timing. | Added `zero_exit` (sell names with a zero target in full) and an exposure-matched weekly benchmark. |
| **Cash sequencing at high gross.** At 100% requested gross, sells and buys of similar size meet at the open; costs make buys slightly unaffordable. | About 41 scaled buys a year at gross 1.0, none at 0.7. | Reported; buys are scaled pro rata, never funded by unavailable cash. |
| **EWMA decay with weekly decisions.** The first EWMA version decayed per decision, not per session. | Half-lives were five times too long under weekly decisions. | Fixed; `test_ewma_half_life_is_in_sessions_whatever_the_decision_interval`. |
| **Reference run missing filter inputs.** | KeyError in the Kalman reference path. | Fixed; equivalence test extended. |

| **Five issues found by the independent review (2026-12-25).** Mandatory checks skipped between decisions; gross limit broken after a failed sale; missing closes marked at zero; whole-share rounding above the cap; forecast statistics ignoring `signal_lag`. | Material only for $1,000 whole-share exploration cells; at most 0.16 pp elsewhere; no classification changed. | Fixed in `dccd98b`; see §8 and `CORRECTIONS_BUGFIX_2026-12-25.md`. |

## 7. What the simulator still cannot represent

Intraday paths, OHLC ordering, limit orders, partial fills from liquidity limits, spreads that
depend on size, corporate actions other than delisting, and T+1 settlement are outside
Experiment 1. None of the
Experiment 1 policies needs them. Experiments 2 and 3 (stops, grids) will, as the first-round
`EXECUTION_REALISM_AUDIT.md` sets out.

## 8. Corrections of 2026-12-25 (results v1.1)

An independent review found five issues; all five were reproduced on `3b27742`
(`bugfix/repro_before.json`) and fixed in `dccd98b` (`bugfix/repro_after.json`). Full detail,
regression tests and the effect on every result set are in `CORRECTIONS_BUGFIX_2026-12-25.md`.

| Issue | Fix |
|---|---|
| P0: mandatory checks ran only on decision days | `apply_mandatory` runs every session; off-cycle orders only for names a mandatory rule changed |
| P0: gross 100% against a 50% limit when the sale of A failed in an A→B rotation | execution-time checks at the open: gross at most `max(limit, gross after realised sales)`, per-name cap at the open price, cash; buys scaled pro rata, whole shares floored |
| P0: a missing close valued the position at 0 ($100,000 → $75,000 → $100,000) | last valid close carried; stale limit 5 sessions (stop by default, flagged diagnostic mode); explicit suspensions and delistings; a final value of 0 is the only zero valuation |
| P0: 1 share of $400 in a $1,000 account (40%) against a 30% cap | constraint-aware rounding: round half up unless that breaks the cap or the gross limit |
| P1: Kalman and rolling forecast statistics used the forecast at t when `signal_lag = 1` | all forecast-dependent estimates use the lagged forecast |

The frozen v1 results and protocol are unchanged. The corrected reruns are in
`results/v1_1_bugfix/`; the confirmation classifications are identical.

## 9. Final simulator corrections, v1.2 (results v1.2)

A second independent review, of `15ad424`, found five more issues; all five were reproduced on
`15ad424` (`bugfix_v12/repro_before.json`) and fixed in `32599ba` (`bugfix_v12/repro_after.json`).
Detail, tests and the effect on every result set: `CORRECTIONS_V12_2026-12-25.md`.

| Issue | Fix |
|---|---|
| A forced exit vanished when its sale failed (one-session signal) | pending-exit state per name: retried every session until the position is gone, no buys while pending, cancelled only by a delisting; counters for started, retried, completed, cancelled and pending exits |
| A mandatory cap cut below `min_notional` was dropped by the daily policy (30.23% left above a 30% cap) | a name above the cap or with a forced or pending exit gets a mandatory order on every session, exempt from the minimum trade size |
| Feasibility charged proportional + minimum fee (2 of 3 feasible shares filled) | every execution-time check uses the actual fee, max(k × notional, fee_min), and post-fee equity; exact bisection on the pro-rata scale when a minimum fee applies; a feasible set is never reduced |
| A fee-funded buy of B pushed an unchanged A from 29.99% to 30.03% | post-fee check on every name within the cap at the open; avoidable breaches prevented by limiting buys, passive breaches left to the next mandatory check, sales never limited; three counters |
| Prints during a suspension moved the valuation | suspension overrides valuation too: last valid pre-suspension mark, counted as stale, stale limit applies, fresh marks on resumption |

Invariants added to §4 by `tests/test_position_v12.py`: a feasible buy set is filled unchanged
and every filled set is feasible (exact property test against an independent checker); no name
within the cap at the open ends above it after buys; a pending exit never sees a buy; suspended
prints never change wealth; both executors agree on markets with all event types at once.

The frozen v1 results and the v1.1 reruns are unchanged. The v1.2 reruns are in `results/v1_2/`:
the confirmation (all classifications), attribution, turnover and reviewer reproduction are
identical to v1.1; 30 whole-share exploration cells move by at most 0.14 pp.

## 10. Correction v1.3 and close of Experiment 1

A passive breach of the portfolio gross limit (prices rise, no name above its own cap) was left
in place by the daily policy when a minimum trade size was set: the discretionary target asked
for the same cut, so the cut was not flagged as mandatory and the filter dropped it. Both
executors now derive mandatory cuts from the actual pre-trade weights, including the gross
limit, and exempt only sales from the minimum trade size (a scaled-down purchase is no longer
exempt). No published result sets a minimum trade size; old and new simulators give
bit-identical wealth paths without one. Details and tests: `CORRECTIONS_V13_2026-12-25.md`.
With this correction the simulator issues raised in the three reviews are closed and
Experiment 1 is closed.

