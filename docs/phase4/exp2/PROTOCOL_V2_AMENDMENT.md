# Experiment 2 — Protocol amendment v2 (correction round)

Protocol version: `exp2-correction-v2`. Written 2026-12-27, after an independent review of commit
407b957 and before any v2 path was simulated (apart from a smoke run of 40 paths per cell written
outside the repository and discarded). The runner is `scripts/p4e2_v2.py`. It imports every
constant of the frozen protocol from `scripts/p4e2_confirm.py` and changes only what this document
lists.

The frozen protocol `exp2-confirmation-v1` (`PROTOCOL.md`) and every file in `results/` stay
exactly as they were. v2 results go to `results/v2/`. Where v1 and v2 disagree, v2 is the
corrected result, and both are reported side by side in `CORRECTIONS_V2_2026-12-27.md`.

## 1. Why there is a v2

The review found four problems. Each was reproduced independently before any fix
(`CORRECTIONS_V2_2026-12-27.md`, section 1).

1. **Look-ahead in the active-drawdown detector.** `ActiveDrawdown` started its volatility
   estimate from sessions `start+1 .. start+63`, the 63 sessions after the first decision, pooled
   over all paths in the batch. Alarms early in a path therefore depended on that path's future
   and on the other paths simulated with it.
2. **Drawdown cap breaches.** `ddcap20%_m3` was described as keeping wealth above 80% of its
   running maximum. It computes the cap from the paper price path, not the executed account, and
   trades at the next open through a 2% band. The executed account fell more than 20% below its
   peak on 56 of 24,000 confirmation paths (worst 21.6%).
3. **Breakdown detection statistics.** `detection_stats` counted any alarm onset after the break
   as a detection, including alarms that were already on at the break and alarms first raised
   after the signal had recovered. Its recovery delay counted paths that were not in alarm at the
   recovery as resuming with delay 0, which produced the reported median of 0.
4. **Exit and re-entry robustness.** The 21-session cooldown was recommended from one V-shaped
   episode design (a 15-session fall and a 30-session recovery). The review found the result
   reverses when the fall or the recovery is fast.

## 2. What changes

### 2.1 Causal active-drawdown detector (finding 1)

`ActiveDrawdown(init="causal")`, now the default, starts each path's volatility estimate from
that path's own active returns in the warm-up window, sessions `1 .. start` (252 sessions), all
observed before the first decision. Nothing after a session can change its alarm, and no path
sees another path. The frozen rule stays available as `init="pooled_v1"` and is used only to
replay v1.

The threshold is recalibrated with the frozen procedure: the same calibration seeds
(`SEED_CAL2 + round(1000 * IC)`, 1,000 paths, no breakdown), the same search range 0.2 to 8, the
same false-alarm target (20% of intact paths alarmed at some point) and the same assumed skill
(design IC times 0.5, 1 and 2). The v1 thresholds of the other detectors are unchanged, because
their statistics were already causal (`tests/test_p4e2.py`).

Rerun: the 2C confirmation cells on the frozen confirmation paths (`SEED_CONFIRM + 100000 +
1000 * idx`, 1,500 paths, all kinds and ICs, multipliers 0.5, 1 and 2) for continue, the
benchmark fallback, the causal active-drawdown fallback, and a replay of the frozen v1
active-drawdown fallback. The replay must reproduce `results/confirm_signal.json`; if it does not,
the v2 comparison is not valid and the difference is reported. The post-hoc misspecification
check is rerun the same way on its own seeds (`SEED_CAL 31227011`, `SEED_EVAL 31227012`).

### 2.2 Drawdown limit on executed wealth (finding 2)

A new trade rule, `ExecutedDrawdownCap(alpha, mult)`, sets the exposure cap at each close from the
executed account's own running maximum: `cap = clip(mult * (1 - alpha * M / W), 0, 1)`, where `W`
is the account value at the close after that day's fills and fees, and `M` its running maximum.
The cap therefore includes costs, fills and the one-session execution delay already realised.
Holdings above `cap + 0.5 pp` are always cut to the cap at the next open, even inside the 2% band;
below the cap the frozen band rule (`Band(b=0.02, to="target", zero_exit=True)`) decides.

This is still not a guarantee. The order fills at the next open, so an overnight gap or a fall
during the day the order waits can carry the account through the floor. The v2 run reports how
often and by how much.

Rerun, on the frozen AB confirmation paths (`SEED_CONFIRM + 1000 * i`, 2,000 paths, all 12
environments):

- breaches of the 20% limit (and of the 10% limit for `ddcap10%_m5`) for the v1 paper cap at 5 bp,
  at zero cost, and without the band, to separate what costs, the band and the delay each add;
- the same for the executed cap at 5 bp, 20 bp and the small account;
- the executed cap `20%_m3` against buy-and-hold, the exposure-matched constant, the
  volatility-matched constant and the v1 paper cap, in the three cells. Matched constants are
  recalibrated for the executed cap on the frozen matching seed (`SEED_MATCH`, 1,000 paths), never
  on confirmation paths.

Breach statistics: breach rate, worst drawdown, mean drawdown, 99th percentile, and the mean and
largest excess over the limit given a breach. The drawdown is measured on executed wealth at each
close.

### 2.3 Breakdown detection classes (finding 3)

`detection_stats_v2` replaces the v1 statistics in all v2 reporting. On a path with a break at
session `tau`, the failure window is `[tau, end)`, where `end` is the first session from `tau` on
with the signal loading back to 1 (or the end of the path). An onset is a session in alarm that
was not in alarm the session before. Each breakdown path falls into exactly one class:

| class | meaning |
|---|---|
| pre-existing | already in alarm at the close of `tau` (raised before any return reflects the break) |
| timely | first onset after `tau` and before `end`; delay = onset - `tau` |
| late after recovery | first onset at or after `end` (temporary breaks only) |
| never | no onset after `tau` |

Missed = late + never. For temporary breaks, the recovery statistics are computed only over paths
in alarm at the recovery (`end - 1` or `end`): the share that leaves alarm before the end of the
path, the median and 90th percentile of the delay among those, and the share that never resumes.
False alarm and alarmed-while-intact are unchanged in meaning.

Reported for the causal and the replayed v1 active-drawdown detector in every cell, and for CUSUM,
rolling mean, Bayesian slope, BOCPD and the oracle at the design skill.

### 2.4 Fall and recovery durations (finding 4)

A grid over the V-shaped episode environment (`v_recovery`), changing only the episode's fall
length (1, 5, 15, 30 sessions) and recovery length (10, 30, 60, 120 sessions): 16 cells, 2,000
paths each on new seeds (`SEED_VSHAPE 31227021 + 1000 * cell`), with exposure-matched constants
calibrated on separate seeds (`SEED_VSHAPE_MATCH 31227022 + 1000 * cell`, 1,000 paths). Policies:
the trailing 10% stop with cooldowns of 5, 10, 21, 42 and 63 sessions, the frozen re-entry
alternatives (immediate, recovery above the exit level or 5% above it, 50-day trend, volatility
normalisation, gradual ramp), the partial cut, the 5% trailing stop, the fixed 10% stop, the
volatility-adjusted stop and the 200-day trend rule. Each is compared with buy-and-hold and with
its exposure-matched constant, at 5 bp.

## 3. Tests

**Rebuilt test families.** Every v1 family in `results/confirm_tests.json` is rebuilt with the
same items. Rows of `active_dd_fallback` (P2, S6, S7) take the v2 numbers; rows of `ddcap20%_m3`
in P1 and S1 to S4 take the executed-cap numbers; the S5 row of the cap keeps its v1 numbers (a
closed-loop rule has no fixed weight path to shuffle) and is marked. Holm is reapplied within each
family, the classes are recomputed with the frozen margin (0.25 pp a year) and rules, and every
class change is listed.

**Duration grid.** For each policy, Holm over its 16 cells, separately against buy-and-hold and
against its matched constant, with the frozen margin and classes.

**Decision rules written before the run.**

- A re-entry rule is called robust across durations only if it is not classified worse (at or
  below the margin) against its exposure-matched constant in at least 12 of the 16 cells. If no
  cooldown length meets this, no cooldown is recommended as a default.
- The executed cap may be described as a risk limit only with its measured breach rate and worst
  excess stated next to it. "Guarantee" and "hard floor" are not used.
- A detector's v2 detection is called useful only on its timely share; pre-existing alarms and
  late alarms are reported separately and not counted.

## 4. Predictions written before the run

1. The causal active-drawdown fallback changes log growth by less than 0.02 pp a year in every 2C
   cell, and no P2, S6 or S7 class changes. Its alarm timing changes on many paths.
2. At low skill (IC 0.02 and 0.05) most temporary-break paths counted as detected in v1 are late
   or pre-existing in v2.
3. The executed cap has fewer breaches than the paper cap at 5 bp but not zero; residual breaches
   come from overnight gaps and the one-session delay and are below 1 pp of excess.
4. The 21-session cooldown beats buy-and-hold only when the fall lasts at least about 15 sessions
   and the recovery at least about 30, and no cooldown length meets the 12-of-16 rule.

## 5. Run order

1. Commit this amendment and the runner.
2. `scripts/p4e2_v2.py signal`, `misspec`, `cap`, `vshape`, then `tests`.
3. Write `CORRECTIONS_V2_2026-12-27.md` and correct the reports.
