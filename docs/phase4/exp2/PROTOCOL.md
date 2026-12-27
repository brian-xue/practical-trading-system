# Experiment 2 — Frozen confirmation protocol

Protocol version: `exp2-confirmation-v1`. Written 2026-12-27 after the exploration runs
(`results/explore_grid.json`, `results/explore_sweep.json`, `results/explore_signal.json`, seed
31227001 and calibration seed 31227002, 400 paths per cell) and before any confirmation path was
simulated. The runner is `scripts/p4e2_confirm.py`; every constant that decides the outcome is in
that file and is committed together with this document.

A smoke test (20 to 40 paths, one environment, two candidates, one signal cell, written to a
scratch directory outside the repository) was run only to check that every step and the test
table execute. Its output was discarded and is not evidence.

Changing anything below after the run requires a new protocol version and new seeds. If a step
fails for a technical reason it may be repeated with the same seeds only for a fix that changes
no policy, metric, cell or rule, and the repeat is recorded in the results document.

## 1. What is being confirmed

Exploration suggested the following claims. Confirmation tests them on fresh paths.

**2A and 2B, exits and re-entry**

1. In environments without return persistence (IID with and without premium, fat tails,
   volatility clustering, crash gaps), no exit policy earns more than a constant position of the
   same average exposure. Exits there only lower exposure, and pay costs and whipsaw for it.
2. Exits beat the exposure-matched constant only where returns persist: strong and weak trends,
   regime shifts with a deep bear state, and permanent impairment. The 200-day trend filter is
   the strongest single rule in a strong trend and the worst under mean reversion.
3. The re-entry rule matters as much as the exit rule where exits help. Immediate re-entry after
   a trailing stop wastes the exit; a cooldown or a recovery condition is needed.
4. Partial reduction (cut half) gives up gain in persistent environments and loses less where
   there is no persistence. Neither dominates.
5. A trailing stop with a 21-session cooldown is the most robust stop across environments, with
   the smallest worst-case loss against the exposure-matched constant among the stops that help
   anywhere.

**2C, signal breakdown**

6. When the signal stays intact, every implementable detector costs growth through false alarms.
7. When the signal decays or vanishes, detection gains almost nothing, because a strategy whose
   forecast has no skill already sits close to its benchmark weight. Even the oracle that knows
   the breakdown time gains under 0.15 pp a year.
8. Detection pays only when the signal inverts, and then the simple switch rules (drawdown of the
   hypothetical active P&L, CUSUM, rolling mean) with a fallback to the benchmark weight capture
   most of what the oracle captures.
9. Suspending to cash is worse than falling back to the benchmark weight, because suspension also
   gives up the market premium.
10. Gradual Bayesian responses lose more than switch rules when the trader overstates the intact
    skill (assumed skill 2x the truth).

## 2. Seeds and paths

| Use | Seed | Paths |
|---|---|---:|
| 2A/2B confirmation | 31227003 + 1000 x environment index | 2,000 |
| Matched-constant calibration (independent of the confirmation paths) | 31227004 + 1000 x index | 1,000 |
| Exit x re-entry grid (descriptive) | 31227003 + 500000 + 1000 x index | 1,000 |
| 2C confirmation | 31227003 + 100000 + 1000 x (kind, IC) index | 1,500 |
| 2C threshold calibration (intact signal only) | 31227005 + round(1000 x IC) | 1,000 |

Within a cell all policies run on the same paths (paired comparisons). In 2C the three assumed
skill levels share paths, so misspecification is also paired.

## 3. Environments

One risky asset, 252 warm-up sessions, then 2,520 evaluated sessions (ten years). Decisions at
the close of t, fills at the next open, with the overnight gap applied; no fill at a stop level is
assumed. Definitions are `ENVS` and `signal_env()` in `scripts/p4e2_common.py`, copied into each
results file through `spec.key()`.

| Environment | What it is |
|---|---|
| iid_zero_premium | drift equal to the risk-free rate, 16% vol |
| iid_drift | 8% drift, 16% vol |
| iid_fat_tails | as iid_drift with Student-t (4 dof) shocks |
| trend_weak | AR(1) drift component, phi 0.99, explains 0.3% of daily variance |
| trend_strong | phi 0.995, 1% of daily variance |
| mean_reversion | price reverts to a moving value, half-life 120 sessions |
| regime_bear | Markov bull/bear, bear drift -25% at 30% vol, mean durations 500/120 |
| regime_mild | bear drift 0% at 22% vol |
| vol_clustering | GARCH(1,1) 0.05/0.90 |
| crash_gaps | jumps at the open, 0.2% a day, mean -8% |
| v_recovery | 25% falls over 15 sessions, recovered in 30, 0.3 a year |
| impairment | 25% falls over 15 sessions, never recovered, 0.15 a year, drift raised so the expected return matches iid_drift |

2C: the strategy holds w = clip(0.5 + 0.25 x smoothed z, 0, 1), z the published forecast
standardised causally. The forecast has information coefficient 0.02, 0.05 or 0.10 with AR 0.95
persistence. Breakdown kinds: none, decay (linear to zero over 504 sessions), vanish (abrupt),
invert, temporary (zero for 252 sessions, then back), temporary_invert. The break time is uniform
in 30% to 60% of the evaluated window. The trader never sees the true state, the break time or
future returns.

## 4. Cells and costs

| Cell | Cost, one way | Account | Role |
|---|---:|---|---|
| k5 | 5 bp | $100k, fractional | **primary** |
| k20 | 20 bp | $100k, fractional | cost robustness |
| small | 5 bp | $10k, whole shares, $1 minimum fee | small account |
| k0 | 0 | $100k, fractional | cost attribution only, not tested |

2C runs at 5 bp, $100k, fractional.

## 5. Policies

**2A/2B candidates (12).** Selected from the 111-policy exploration grid to cover each question,
not by rank alone:

| Candidate | Why it is here |
|---|---|
| trendsma200+re_trendsma200 | trend-based exit, best single rule in a strong trend, worst under mean reversion |
| trailing10%+re_recover+0% | trailing stop, re-enter above the exit price |
| trailing10%+re_recover+5% | same exit, hysteresis 5% |
| trailing10%+re_cooldown21d | same exit, fixed cooldown; most robust in exploration |
| trailing10%+re_volnorm | same exit, re-enter once volatility normalises; best in regime_bear |
| trailing10%+re_immediate | same exit, immediate re-entry: the whipsaw control |
| trailing5%+re_cooldown21d | tight trailing stop |
| voltrail3s+re_recover+0% | volatility-adjusted stop |
| fixed10%+re_cooldown21d | fixed-percentage stop from entry |
| trailing10%_cut0.5+re_recover+0% | partial reduction (cut half) |
| progressive5%-20%_f0 | progressive reduction: exposure falls linearly from full at a 5% drawdown (from the 252-session high) to zero at 20% |
| ddcap20%_m3 | portfolio drawdown constraint (Grossman-Zhou type: wealth kept above 80% of its running maximum, multiplier 3) |

Left out on purpose: the 50-day trend rule (needs much more persistence than any other rule and
loses about 3.5 pp a year at 20 bp in low-persistence settings), time-based exits (they are
covered by the descriptive grid; none was competitive), and the remaining grid points, which are
reported descriptively in section 7.

**Benchmarks per candidate and cell.** Buy-and-hold; a constant position with the candidate's
average gross exposure (exposure-matched); a constant position with the candidate's daily
volatility (volatility-matched); and the candidate's own weight path taken from another path
(`np.roll` by one path; same exposure and turnover distribution, no timing information). Matched
levels are interpolated from a grid of constants 0.05 to 1.00 on the separate matching seed,
per environment, candidate and cell, and are then held fixed on the confirmation paths.

**2C policies (9).** continue; fallback_benchmark (always the benchmark weight 0.5, the
reference); oracle_fallback (benchmark weight while the true loading is below 1: not
implementable, an upper reference); cusum_fallback; cusum_suspend; rollmean252_fallback;
active_dd_fallback; bayes252_gradual; bocpd_gradual. The tested set is the six implementable
detector responses.

Switch thresholds are calibrated per IC and per assumed skill on intact-signal paths of the
calibration seed so that 20% of paths have at least one false alarm in ten years. All detectors
watch the skill increment z(t-1) x r(t) / sigma(t-1), which uses the published forecast and
prices but not the position, so the hypothetical forecast record continues while suspended and
resumption rules can see recovery. Resumption: CUSUM upward statistic above the same threshold;
rolling-mean t statistic against zero above the threshold; active drawdown back below half the
threshold. The gradual responses scale the active part by the posterior probability (Bayes) or
run-length weighted mean (BOCPD) relative to the assumed skill.

Left out on purpose: the HMM switch rule (its threshold reached the search bound at some
settings, so it could not be calibrated to the false-alarm target; this is reported as a failure
mode), the 756-session Bayes rule and HMM probability scaling (dominated or never fired at low IC
in exploration), and suspension for detectors other than CUSUM (suspension lost to fallback for
every detector in exploration; one suspension rule is kept to test claim 9).

Assumed skill: the trader's mu0 is the true IC (design), 0.5x and 2x (misspecification).

## 6. Metrics

Per path: annualised log growth (primary), terminal wealth, maximum drawdown, annualised
volatility, cost drag, one-way turnover, average gross exposure, daily 5% expected shortfall.
For stop policies at k5 also: exits a year, share of time out, mean episode length, whipsaw share
(closed episodes that bought back above the exit close), missed recovery and avoided loss a year
(sums of log(re-entry close / exit close) above and below zero), false exit share, churn share
(re-exits within 10 sessions of a re-entry) and paths with any exit. For 2C also: false-alarm share on intact
paths, detection share, median detection delay, median recovery delay, never-resumed share and
alarm share while intact.

## 7. Tests and classification

Differences are paired by path; the standard error is the sample SD of the per-path difference
over the square root of the path count; p values are two-sided normal. Holm adjustment within
each family.

| Family | Contrast | Size |
|---|---|---:|
| **P1 primary** | candidate vs exposure-matched constant, k5 | 144 |
| S1 | candidate vs buy-and-hold, k5 | 144 |
| S2 | candidate vs volatility-matched constant, k5 | 144 |
| S3 | candidate vs exposure-matched, k20 | 144 |
| S4 | candidate vs exposure-matched, small account | 144 |
| S5 | candidate vs its own weights on another path, k5 | 144 |
| **P2 primary** | 2C response vs continue, design skill | 108 |
| S6 | 2C response vs benchmark fallback, design skill | 108 |
| S7 (two families) | 2C response vs continue, assumed skill 0.5x and 2x | 108 each |

Economic margin 0.25 pp a year of log growth. Classes: **better** (Holm p < 0.05 and mean
>= +0.25 pp); **worse** (Holm p < 0.05 and mean <= -0.25 pp); **equivalent** (90% CI inside
+-0.25 pp); **better / worse, below margin** (Holm-significant, 95% CI excludes zero, mean inside
the margin); otherwise **inconclusive**. A drawdown note is added when the mean paired change in
maximum drawdown is at least 2 pp either way.

Sample size: the median paired SD of the yearly log-growth difference against buy-and-hold in
exploration was 2.2 pp, so at 2,000 paths the SE is about 0.05 pp and the 90% CI half-width
about 0.08 pp: a true difference of 0.25 pp is detected with power near 1 even after Holm over
144, and equivalence can be shown for true differences up to about 0.15 pp.

**Attribution (descriptive, k5 and k0).** The gap to buy-and-hold splits exactly into
(a) exposure: matched-exposure constant minus buy-and-hold; (b) trading without information:
shuffled weights minus matched constant (variance drag and costs of moving a position with no
timing value); (c) timing information: candidate minus shuffled. The k0 cell separates costs from
each part. "Genuine decision improvement" is the P1 contrast (a + b + c minus a).

**Exit x re-entry grid (descriptive).** All 111 policies, 1,000 paths, k5, with the
exposure-matched growth. Used for the share of variance explained by the exit rule and by the
re-entry rule, and for partial against full liquidation. Reported with standard errors, not
tested.

## 8. Predictions written before the run

- P1: no candidate is **better** in iid_zero_premium, iid_drift, iid_fat_tails, vol_clustering or
  crash_gaps. Most are worse or worse below the margin there; fixed10%+cooldown and ddcap20% are
  equivalent or worse below the margin.
- P1: trendsma200, trailing10%+recover+5% and progressive are **better** in trend_strong by more
  than 3 pp; most candidates are better in trend_strong and regime_bear; all but the immediate
  re-entry control are **worse** in mean_reversion, trendsma200 by more than 3 pp.
- P1: trailing10%+re_immediate is not better anywhere except perhaps v_recovery.
- S5: in trend_strong the candidates beat their shuffled weights (timing information is real);
  in IID environments the difference is small.
- S3: at 20 bp the positive cells shrink and the trend rule's losses in non-persistent
  environments grow.
- P2: in the intact (none) cells every tested response is worse or worse below the margin; in
  decay and vanish cells most are equivalent; in invert cells at IC 0.05 and 0.10 the switch
  rules with fallback are **better** by more than 0.9 pp; temporary cells are worse.
- S6: cusum_suspend is worse than the benchmark fallback in most non-invert cells.
- S7 at 2x: bayes252_gradual and bocpd_gradual lose more than 1 pp a year against continue in the
  intact cells at IC 0.10.

## 9. Run order

`match`, `ab`, `decomp`, `signal`, `tests` (each `uv run --frozen python scripts/p4e2_confirm.py
<step> --workers 3`). Output files: `results/confirm_{match,ab,decomp,signal,tests}.json`.
