# Phase 4 Experiment 2: confirmation results

Protocol `exp2-confirmation-v1` (`PROTOCOL.md`, frozen in commit ade11e8 at 2026-12-27 08:53 UTC,
before any confirmation path was drawn). Synthetic paths only. Every number is yearly log growth
in percentage points (pp), the tested policy minus its comparison, unless stated otherwise. Full
matrices, classes, Holm-adjusted p values and drawdown differences are in
`results/confirm_tables.md` and `results/confirm_tests.json`; the figures are in `figures/`.

## 1. Run record

| Step | Paths | Seed | Runtime |
|---|---:|---|---:|
| Matched constants (exposure and volatility), calibrated on their own paths | 1,000 per environment | 31227004 + 1000 × index | 21 min |
| Exits and re-entry (2A, 2B): 12 candidates × 12 environments × 3 cost cells | 2,000 per environment | 31227003 + 1000 × index | 63 min |
| Exit × re-entry grid, descriptive | 1,000 per environment | 31227003 family | 21 min |
| Breakdown detection (2C): 6 kinds × 3 IC levels × 3 assumed skill levels | 1,500 per cell | 31327003 + 1000 × index | 77 min |
| Threshold calibration for 2C (intact signal only) | 1,000 per IC and skill level | 31227005 + round(1000 × IC) | inside the 2C step |
| Tests and classification | – | – | under 1 s |

Each step ran once, in the order the protocol fixes, on 4 CPUs. No step was repeated, no path
was discarded and no setting was changed after the freeze. The matched constants never saw a
confirmation path.

Classes (protocol §7): **better** or **worse** (B, W) when the Holm-adjusted p value within the
family is below 0.05 and the mean difference is at least the 0.25 pp margin; **equivalent** (=)
when the 90% interval lies inside ±0.25 pp; **better or worse below the margin** (b, w) when the
difference is Holm-significant but smaller than the margin; otherwise inconclusive (?). An arrow
marks a mean maximum-drawdown difference of 2 pp or more (↓ lower, ↑ higher).

| Family | Tests | B | b | = | w | W | ? |
|---|---:|---:|---:|---:|---:|---:|---:|
| P1: exit policy vs exposure-matched constant, 5 bp | 144 | 42 | 1 | 50 | 10 | 41 | 0 |
| S1: vs buy-and-hold | 144 | 30 | 0 | 34 | 0 | 77 | 3 |
| S2: vs volatility-matched constant | 144 | 36 | 2 | 48 | 5 | 53 | 0 |
| S3: vs exposure-matched constant, 20 bp | 144 | 31 | 3 | 25 | 2 | 82 | 1 |
| S4: vs exposure-matched constant, $10,000 account | 144 | 40 | 1 | 49 | 10 | 44 | 0 |
| S5: vs its own weights on another path | 144 | 53 | 2 | 68 | 1 | 12 | 8 |
| P2: breakdown response vs continuing, design skill | 108 | 11 | 0 | 60 | 4 | 33 | 0 |
| S6: breakdown response vs holding the benchmark weight throughout | 108 | 84 | 5 | 10 | 5 | 4 | 0 |
| S7: vs continuing, assumed skill × 0.5 | 108 | 11 | 0 | 77 | 4 | 16 | 0 |
| S7: vs continuing, assumed skill × 2 | 108 | 12 | 1 | 53 | 4 | 38 | 0 |

## 2. Exits and re-entry (2A, 2B)

2,000 paired paths per environment, ten evaluated years, 12 candidates, 12 environments. All
numbers are yearly log growth in percentage points (pp), candidate minus comparison, with the
standard error of the paired mean in brackets where it matters. Full matrices, classes and Holm
p values: `results/confirm_tables.md` and `results/confirm_tests.json`.

### 2.1 P1 primary: candidate against a constant position of the same average exposure (5 bp)

| Environment | Better | Equivalent | Worse | What it shows |
|---|---:|---:|---:|---|
| iid_zero_premium, iid_drift, iid_fat_tails, vol_clustering, crash_gaps | 0 | 28 | 32 (8 below margin) | no candidate is better anywhere without persistence |
| trend_weak | 6 (1 below margin) | 6 | 0 | the trend filter and the slow re-entry rules gain 0.9 to 1.1 pp |
| trend_strong | 11 | 1 | 0 | every rule but immediate re-entry gains; the trend filter +5.34 (0.08) |
| regime_bear | 11 | 1 | 0 | volatility-normalised re-entry gains most, +3.80 (0.07) |
| impairment | 11 | 1 | 0 | trailing stops with a slow re-entry gain 1.4 to 1.9 pp |
| regime_mild | 1 | 10 | 1 | only volatility-normalised re-entry gains (+0.61) |
| v_recovery | 3 | 2 | 7 (2 below margin) | a 21-session cooldown gains (+1.76, +3.05 with a 5% trail); waiting for a trend or for a recovery above the exit price loses. [Correction v2: this one environment has one fall and one recovery length; across 16 fall and recovery lengths the 21-session cooldown is worse than the matched constant in 6, see `CORRECTIONS_V2_2026-12-27.md` §5] |
| mean_reversion | 0 | 1 | 11 | everything loses; the trend filter −4.34 (0.08) |
| **All 144** | **43** | **50** | **51** | |

Counts are per environment over the 12 candidates; the five non-persistent environments are
pooled (60 contrasts). "Below margin" means Holm-significant with a 95% interval that excludes
zero but a mean inside ±0.25 pp. Drawdown notes are in the full table.

### 2.2 Secondary families

- **S1, against buy-and-hold.** 30 of 144 contrasts are better, 77 worse, 34 equivalent, 3 inconclusive. Every
  better cell is in trend_strong, regime_bear, v_recovery or impairment. In iid_drift every
  candidate except the fixed 10% stop loses between 0.17 and 2.31 pp a year.
- **S2, against a constant of the same volatility.** The same pattern as P1, a little more
  negative in the IID environments (the volatility-matched constant holds more of the asset than
  the exposure-matched one because the candidates are out of the market in the volatile periods).
- **S3, 20 bp.** Positive cells shrink and negative ones grow: 34 better (43 at 5 bp), 84
  worse (51 at 5 bp), 25 equivalent. The 200-day trend filter loses 2.1 to 2.3 pp a year in the IID environments
  and keeps only trend_strong (+4.35) and regime_bear (+0.81). Immediate re-entry loses 0.5 to
  0.7 pp everywhere except v_recovery.
- **S4, small account** ($10,000, whole shares, $1 minimum fee): within 0.05 pp of k5 for every
  candidate except the progressive rule, which loses a further 0.3 to 0.8 pp because its small
  steps pay the minimum fee.
- **S5, against the candidate's own weights on another path.** In the IID environments all 60
  contrasts are within ±0.17 pp (equivalent or inconclusive): there is no timing information,
  as expected. In trend_strong the candidates beat their shuffled weights by 1.2 to 6.2 pp; in
  regime_bear by 0.4 to 4.1 pp; in mean_reversion they lose 0.1 to 3.2 pp.

### 2.3 Drawdown and tail risk

Against buy-and-hold every rule except immediate re-entry lowers the mean maximum drawdown (by
0.4 to 34 pp). Against a constant of the same average exposure, which is the fair comparison,
the picture reverses where returns do not persist:

| Candidate | iid_drift DD vs matched | trend_strong | regime_bear | mean_reversion |
|---|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | +7.0 | −8.6 | −6.3 | +16.9 |
| trailing10%+re_cooldown21d | +2.1 | −1.2 | −5.4 | +7.5 |
| trailing10%+re_volnorm | +1.6 | −0.7 | −13.4 | +5.3 |
| fixed10%+re_cooldown21d | +0.1 | −0.9 | −1.1 | +0.6 |
| ddcap20%_m3 | −1.5 | −6.9 | −5.9 | −0.5 |

(pp of maximum drawdown; positive means the candidate's drawdown is deeper than the constant's.)

In iid_drift the 200-day filter holds 62% of the asset on average and its mean maximum drawdown
is 28.0%; a constant 62% position has 20.9%, and 10% of its paths fall more than 30% against 34%
for the filter. A smaller constant position gives a smaller drawdown **and** more growth than
the exit rule whenever returns do not persist. The drawdown cap (ddcap20%) is the exception: it
is the one rule built to bound the drawdown, and it lowers it (−1.5 to −6.9 pp against its
matched constant), but it sits at 40 to 48% exposure and loses 0.4 to 3.6 pp a year against
buy-and-hold. [Correction v2, 2026-12-27: it does not bound the drawdown. 56 of 24,000 paths fell
more than 20% below their peak, worst 21.6%; the executed-wealth version in
`CORRECTIONS_V2_2026-12-27.md` §3 reduces that to 1 path, by 0.3 pp.]

### 2.4 Episode accounting

Per year, over all paths (k5). An episode runs from the close where the desired weight drops
below full to the close where it is back. "Avoided" sums the asset's log fall over episodes that
ended lower, "missed" its log rise over episodes that ended higher (bought back above the exit
price), both per path-year and measured on the asset price, not on the size of the cut (so the
cut-half rule shows the same episode figures as the full exit and earns about half of them).

| Candidate | iid_drift exits/yr | out | whipsaw | avoided − missed (pp/yr) | trend_strong avoided − missed |
|---|---:|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | 4.7 | 38% | 90% | −2.5 | +3.4 |
| trailing10%+re_recover+0% | 1.3 | 11% | 100% | −0.7 | +1.4 |
| trailing10%+re_cooldown21d | 1.3 | 11% | 54% | −0.7 | +1.0 |
| trailing10%+re_volnorm | 1.4 | 7% | 54% | −0.5 | +0.7 |
| trailing10%+re_immediate | 1.5 | 1% | 51% | −0.0 | +0.1 |
| trailing5%+re_cooldown21d | 3.9 | 32% | 55% | −2.1 | +0.0 |
| fixed10%+re_cooldown21d | 0.1 | 1% | 53% | −0.1 | +0.5 |

"Whipsaw" is the share of exits followed by a re-entry at a higher price. Re-entering above
the exit price is a whipsaw by construction (100%). The false-exit rate (exits after which the
asset was at or above the exit close 63 sessions later) is 42 to 72% in every environment, close
to the 58% chance that a 63-session return is positive under the 8% drift: exits carry almost no
information about the next quarter even where they pay. They pay in trend_strong and regime_bear
because the losses they avoid are larger than the gains they miss, not because they are right
more often.

Repeated trading around a threshold ("churn": a new exit within ten sessions of a re-entry) is
near zero for the trailing stops and 67 to 70% of exits for the 200-day filter, which crosses
its moving average back and forth; the cost drag of the filter is 0.32 to 0.53 pp a year at 5 bp
against 0.11 to 0.27 for the trailing stops.

### 2.5 Exit rule or re-entry rule? (descriptive grid, 1,000 paths, 5 bp)

13 exit rules × 7 re-entry rules, full liquidation, each against its own exposure-matched
constant. Share of the variance across the 91 policies explained by the exit rule (row means),
the re-entry rule (column means) and the interaction.

| Environment | Exit | Re-entry | Interaction | Range of re-entry means (pp) | Partial − full (13 exits) |
|---|---:|---:|---:|---:|---:|
| iid_drift | 42% | 8% | 50% | 0.76 | +0.17, partial better for 13/13 |
| trend_weak | 7% | 28% | 65% | 1.48 | −0.10, full better for 13/13 |
| trend_strong | 23% | 52% | 25% | 3.86 | −1.03, full better for 13/13 |
| mean_reversion | 77% | 4% | 19% | 1.11 | +0.78, partial better for 13/13 |
| regime_bear | 26% | 40% | 34% | 2.49 | −0.19, full better for 13/13 |
| v_recovery | 25% | 29% | 46% | 2.21 | +0.22, partial better for 13/13 |
| impairment | 37% | 22% | 41% | 1.30 | −0.21, full better for 12/13 |

(The other IID-like environments match iid_drift within a few points.)

Where exits pay (trend_strong, regime_bear, trend_weak) the re-entry rule explains more of the
result than the exit rule: in trend_strong the best re-entry rule averages +3.33 pp over the 13
exits (recovery plus 5%), the worst −0.52 (immediate). Where exits do not pay the exit rule
explains most of the variance, because it decides how often the trader pays for exposure it
then lacks; no re-entry rule rescues it (every re-entry mean is negative in the five IID-like
environments). Immediate re-entry is the worst re-entry rule in every environment except
mean_reversion and v_recovery; dropping it raises the exit share, because immediate
re-entry alone accounts for much of the re-entry variance.

Volatility-normalised re-entry is the best re-entry rule in regime_bear (+1.86 mean) and the
worst in v_recovery (−2.33): it waits for calm, which arrives after a bear regime but only after
the rebound in a V-shaped fall. Every re-entry rule that waits for evidence of recovery has
this failure in a fast recovery.

**Partial against full liquidation.** Cutting half instead of everything is a scaling of the
same bet: it earns about half of what full liquidation earns, sign included. It is better for
all 13 exits in every environment without persistence and in mean_reversion and v_recovery, and
worse for all 13 in the persistent ones. Neither dominates; partial reduction is not a safer
version of the same rule but a smaller dose of it.

**Time-based exits** (sell after 63 or 126 sessions in a loss) and **gradual rebuilding** (ramp
back over 21 sessions) change little: time exits are within ±0.5 pp of their matched constant in
every environment except trend_strong (+0.45 to +1.32), and the ramp moves trailing10% +
recovery by less than 0.4 pp except in v_recovery, where it loses another 1.2 pp by rebuilding
during the rebound.

## 3. Signal breakdown detection (2C)

A strategy holds w = clip(0.5 + 0.25 × z̄, 0, 1), where z̄ is a smoothed forecast with
information coefficient (IC) 0.02, 0.05 or 0.10 against the next day's return; 0.5 is the
benchmark weight it falls back to. In five of the six kinds the forecast's loading on the true
signal changes at a hidden session drawn uniformly over 30 to 60% of the path: it decays to zero
over two years (decay), drops to zero (vanish), turns negative (invert), drops to zero for one
year (temporary) or turns negative for one year (temporary invert). The trader sees only prices
and its own published forecasts. Every detector watches the realised skill increment
z(t−1) × r(t) / σ(t−1), which needs no position, so the hypothetical record continues while the
strategy is switched off. Switch thresholds are set so that 20% of intact paths raise at least
one false alarm in ten years.

### 3.1 P2 primary: response against continuing, design skill (the trader knows the true intact IC)

| Kind, IC | CUSUM fallback | Rolling mean fallback | Active drawdown fallback | Bayes gradual | CUSUM suspend | Oracle |
|---|---:|---:|---:|---:|---:|---:|
| none 0.05 | −0.15 = | −0.16 = | −0.05 = | −0.29 W | −0.32 W | 0 |
| none 0.10 | −0.20 = | −0.26 W | −0.05 = | −0.57 W | −0.32 W | 0 |
| decay 0.05 | +0.02 = | −0.01 = | +0.01 = | −0.07 = | −0.47 W | −0.04 |
| decay 0.10 | −0.00 = | −0.02 = | +0.01 = | −0.24 w | −0.80 W↓ | −0.31 |
| vanish 0.05 | +0.04 = | −0.01 = | +0.02 = | −0.05 = | −0.50 W | +0.12 |
| vanish 0.10 | +0.07 = | +0.03 = | +0.06 = | −0.14 = | −0.95 W↓ | +0.16 |
| invert 0.05 | +1.00 B↓ | +0.89 B↓ | +0.90 B↓ | +0.85 B↓ | −0.12 = | +1.51 |
| invert 0.10 | +2.57 B↓ | +2.52 B↓ | +2.55 B↓ | +2.47 B↓ | +1.18 B↓ | +3.01 |
| temporary 0.05 | −0.19 = | −0.23 w | −0.08 = | −0.27 W | −0.43 W | +0.02 |
| temporary 0.10 | −0.41 W | −0.46 W | −0.11 = | −0.61 W | −0.71 W | +0.03 |
| temporary invert 0.05 | −0.29 W | −0.28 W | −0.13 = | −0.21 = | −0.72 W | +0.26 |
| temporary invert 0.10 | −0.70 W | −0.80 W | −0.22 = | −0.49 W | −1.33 W | +0.49 |

(The change-point (BOCPD) gradual rule tracks the Bayes rule within 0.1 pp in every cell. At IC
0.02 every switch rule is equivalent to continuing in every kind, including inversion, +0.18 to
+0.21 against an oracle +0.70; the suspend rule is worse in all six kinds. The oracle falls back
at the true break and resumes when the loading returns; it is an upper reference, not a
candidate.)

What the table shows:

- **Intact signal.** Every response costs growth (all 18 point estimates are at or below zero),
  but the three switch rules with a fallback stay inside the ±0.25 pp margin except the rolling
  mean at IC 0.10. The gradual rules cost 0.3 to 0.6 pp a year at IC 0.05 and 0.10: they shrink
  the position whenever recent skill looks low, which in a noisy record is often.
- **Decay and vanish.** Detection is worth almost nothing: the switch rules are within ±0.07 pp
  of continuing, and even the oracle gains at most +0.19 (vanish, IC 0.02) and loses under decay
  at IC 0.10 (−0.31), because falling back at the break throws away the skill that is still
  decaying. A forecast without skill already leaves the strategy near its benchmark weight.
- **Inversion.** The only case where detection pays. At IC 0.10 the switch rules capture 84 to
  85% of the oracle's gain (+2.52 to +2.57 of +3.01) and lower the drawdown; at IC 0.05 59 to 66%
  (+0.89 to +1.00 of +1.51).
- **Temporary failure.** Detection loses. The oracle gains only +0.03 when skill drops to zero
  for a year and +0.26 to +0.49 when it inverts for a year; the switch rules lose up to 0.80 pp.
  They raise the alarm late, a median 170 to 378 sessions after the break when the failure
  lasts 252 (they detect only 24 to 40% of zero-skill failures at all), and then hold the
  benchmark weight after skill has returned. [Correction v2: most of those detections were
  alarms first raised after skill had returned; a timely alarm comes on only 3 to 21% of these
  paths. See `CORRECTIONS_V2_2026-12-27.md` §4.]
- **The active-drawdown rule is the only response that is never worse** than continuing in any
  of the 18 cells (worst −0.22 pp, temporary invert IC 0.10; [Correction v2] with the causal
  per-path start the worst is −0.223 and every cell is within 0.008 pp of this run), while it captures as much of the
  inversion gain as the other switch rules. It also spends the least time alarmed while the
  signal is intact (1 to 10% of intact sessions, against up to 24% for the others).
- **Suspending to cash** is worse than falling back to the benchmark weight in all 18 cells (the
  paired difference of the two rows, which share paths and the same detector, is −0.12 to −1.39
  pp), because suspension gives up the market premium as well as the forecast.

### 3.2 Detection delay and false alarms

Median delay after the break, in sessions, design skill (full table `results/confirm_tables.md` §13):

| Kind | IC | CUSUM | Rolling mean | Active drawdown | Bayes gradual | BOCPD gradual |
|---|---:|---:|---:|---:|---:|---:|
| invert | 0.10 | 207 | 200 | 196 | 94 | 94 |
| invert | 0.05 | 461 | 423 | 475 | 158 | 194 |
| vanish | 0.10 | 476 | 463 | 501 | 172 | 188 |
| vanish | 0.05 | 731 | 592 | 686 | 261 | 304 |
| decay | 0.10 | 696 | 690 | 734 | 352 | 407 |
| False alarm on intact paths, IC 0.05 / 0.10 | | 0.21 / 0.22 | 0.21 / 0.24 | 0.18 / 0.20 | 0.92 / 0.95 | 0.79 / 0.91 |

For the gradual rules an "alarm" means the active part is scaled below half. They react two to
four times faster, at the price of alarming on 79 to 95% of intact paths. Figure 5 plots the
trade-off. The switch rules hit the 20% false-alarm target they were calibrated to (0.18 to
0.24). Even an inversion at IC 0.10 takes the switch rules about 200 sessions, close to a year,
to detect; a vanished forecast at IC 0.05 takes about three years. This is the arithmetic of a
daily IC of 0.05: the skill increment's mean is a twentieth of its standard deviation.

Recovery from a temporary failure is slow where it happens: at temporary invert IC 0.10 the
median path that alarmed resumed 97 (active drawdown) to 318 (CUSUM) sessions after skill
returned, and 1 to 11% of paths never resumed within the ten years. In the other temporary cells
the median recovery delay is recorded as 0 because most paths were not in alarm when the loading
returned (see §5). [Correction v2: those medians mixed in the zeros of paths not in alarm.
Counting only paths in alarm at the return, the active-drawdown fallback takes a median 237
sessions at temporary invert IC 0.10 (CUSUM 507) and 160 to 555 sessions across the temporary
cells; see `CORRECTIONS_V2_2026-12-27.md` §4.]

### 3.3 S6: against holding the benchmark weight throughout

Against a trader who ignores the forecast from the start, the detector responses are better in
89 of 108 cells (84 by more than the margin): the strategy's skill before the break is worth
more than anything it loses after. They are equivalent in 10 cells and worse in 9: every rule
at inversion with IC 0.02 (−0.22 to −0.31, where the inverted signal costs more than the weak
skill earned and no detector stops it in time) and the suspend rule in three more cells. So a
weak forecast that may invert is the one case where never trading it was the better choice.

### 3.4 S7: the trader assumes the wrong intact skill

Halving the assumed skill makes every rule milder: the gradual rules become equivalent to
continuing almost everywhere, the switch rules lose a little less in temporary failures, and the
inversion gains of the switch rules survive (+0.86 to +2.59). Suspension stays worse.

Doubling the assumed skill hurts the gradual rules badly: −1.83 (Bayes) and −1.76 (BOCPD) pp a
year with an intact signal at IC 0.10, −1.75 and −1.66 in a temporary failure, −0.82 under
decay. The switch rules lose less (CUSUM −0.24, rolling mean −0.50 with an intact signal at IC
0.10; up to −1.54 in a temporary inversion). The active-drawdown rule is unchanged, because it
does not use the assumed skill at all.

**Caveat on S7.** In the frozen protocol the switch thresholds were calibrated on intact paths
generated at the true IC for every assumed skill level. A real trader can only calibrate on its
own model, at the skill it assumes. S7 therefore misspecifies the statistic but not the
calibration, which favours the switch rules (their threshold silently absorbs part of the error)
and leaves the active-drawdown rule untouched by construction. The post-hoc check in §6 removes
this advantage.

## 4. Claims and predictions against the results

The protocol wrote ten claims (§1) and a set of predictions (§8) before the run. Each is
marked held, partly held or not held, as worded.

| # | Claim | Result |
|---|---|---|
| 1 | No exit beats the exposure-matched constant without persistence | **Held.** 0 of 60 contrasts better; 28 equivalent, 32 worse. |
| 2 | Exits beat it only where returns persist; trend filter strongest in a strong trend, worst under mean reversion | **Held**, with one addition: the fast V-shaped recovery also rewards a 21-session cooldown (+1.76 and +3.05). The trend filter: +5.34 in trend_strong, −4.34 in mean_reversion. [Correction v2: the cooldown gain holds only when the fall lasts about as long as the cooldown; `CORRECTIONS_V2_2026-12-27.md` §5.] |
| 3 | Re-entry matters as much as the exit where exits help; immediate re-entry wastes the exit | **Held.** Re-entry explains 52% of the policy variance in trend_strong (exit 23%); immediate re-entry is the worst re-entry rule in 5 of 7 grid environments. |
| 4 | Partial reduction gives up gain with persistence, loses less without; neither dominates | **Held.** Partial is better for all 13 exits without persistence and worse for 12 or 13 of 13 with it. |
| 5 | Trailing stop + 21-session cooldown is the most robust stop, with the smallest worst case among stops that help | **Not held as worded.** Its worst case is −1.34 (mean reversion). Fixed 10% + cooldown (worst −0.29) and the volatility trailing stop (worst −0.70) have smaller worst cases and also help somewhere. The trailing stop + cooldown has the best balance of gain and worst case, which is a judgement, not the tested claim. |
| 6 | With an intact signal every detector costs growth | **Partly held.** All 18 point estimates are at or below zero, but the switch rules with a fallback are equivalent to continuing (inside ±0.25 pp) in 8 of 9 cells; only the gradual rules and suspension cost more than the margin. |
| 7 | Decay or vanish: detection gains almost nothing; even the oracle gains under 0.15 pp | **Mostly held.** Switch rules within ±0.07 pp. The oracle exceeds 0.15 in two cells (+0.19 vanish IC 0.02, +0.16 vanish IC 0.10). |
| 8 | Detection pays only under inversion; switch rules with fallback capture most of the oracle | **Held at IC 0.05 and 0.10** (59 to 66% and 84 to 85% of the oracle). At IC 0.02 the gain is equivalent to zero. |
| 9 | Suspension is worse than the benchmark fallback | **Held** in all 18 cells by the paired difference (−0.12 to −1.39 pp). This is a difference of two P2 rows, not a separate Holm family. |
| 10 | Gradual responses lose more than switch rules when the assumed skill is 2× the truth | **Held in the frozen S7 family** (−1.83 against −0.24 for CUSUM, intact IC 0.10). **Not robust**: the post-hoc check in §6, with thresholds calibrated at the assumed skill, makes CUSUM and the rolling mean lose as much as the gradual rules. |

Predictions (§8):

- P1, no candidate better in the five non-persistent environments; fixed 10% + cooldown and the
  drawdown cap equivalent or worse below the margin there: **held**.
- P1, trend filter, trailing + recover 5% and progressive better by more than 3 pp in
  trend_strong (+5.34, +4.29, +4.85); most better in trend_strong and regime_bear: **held**.
- P1, all but immediate re-entry worse in mean_reversion: **not held for one rule**: fixed 10% +
  cooldown is equivalent (−0.22). The trend filter loses more than 3 pp (−4.34): held.
- P1, immediate re-entry not better anywhere except perhaps v_recovery: **held** (+0.57 there).
- S5, timing information real in trend_strong and small in IID: **held**.
- S3, positive cells shrink and the trend filter's IID losses grow at 20 bp: **held**.
- P2, every response worse with an intact signal: **not held** for the switch rules (equivalent).
  Decay and vanish mostly equivalent: held. Switch rules better by more than 0.9 pp under
  inversion at IC 0.05 and 0.10: held at 0.10; at 0.05 CUSUM +1.00, active drawdown +0.90 and the
  rolling mean +0.89, on the line. Temporary cells worse: held at IC 0.10 except active drawdown
  (equivalent); at IC 0.02 every rule but suspension is equivalent.
- S6, CUSUM suspension worse than the benchmark fallback in most non-invert cells: **not held**.
  S6 compares with holding the benchmark weight from the start, and the suspend rule beats that
  in 13 of 15 non-invert cells, because it trades the strategy until the alarm. The protocol's
  wording confused this family with claim 9, which is checked above.
- S7 at 2×, gradual rules lose more than 1 pp with an intact signal at IC 0.10: **held** (−1.83,
  −1.76).

## 5. Notes and deviations

- **Break window.** The protocol says the break falls in 30 to 60% "of the evaluated window".
  The generator draws it over 30 to 60% of the full path, warm-up year included, which puts it
  at about 22 to 56% of the evaluated ten years. The protocol text is left unchanged; every
  result above uses the generator's draw, which is the same for every policy on a path.
- **Recovery delay of 0.** For temporary breaks the recovery delay is the number of sessions
  from the loading's return to the first session out of alarm. A path that is not in alarm when
  the loading returns counts 0. Most paths never alarmed during a temporary failure, so most
  medians are 0; the "never resumed" column carries the information. [Correction v2: this
  statistic is replaced by one conditional on being in alarm at the return.]
- **HMM switch rule.** Left out of the tested set before the run because its threshold reached
  the search bound at some settings and could not be calibrated to the false-alarm target
  (calibrated values are in `results/confirm_tables.md` §14). It is a failure mode, not a
  result.
- **Calibration at the true IC.** See §3.4. The frozen thresholds were calibrated on intact paths
  generated at the true IC; §6 checks what happens without that advantage.
- **Result file size.** `results/confirm_ab.json` is 9 MB because it keeps per-path summaries
  for every cell; it is kept uncompressed so that the frozen scripts read it unchanged.

## 6. Post-hoc check: calibration at the assumed skill (not part of the frozen protocol)

Written after the confirmation results were known, on fresh seeds (calibration 31227011,
evaluation 31227012, 1,000 paths per cell), with `scripts/p4e2_misspec_check.py`. It changes
nothing above. Each switch threshold is calibrated on intact paths generated at the assumed IC,
as a trader who believes that skill would calibrate, and then trades paths at the true IC.
Results in `results/posthoc_misspec.json`; standard errors 0.00 to 0.04 pp.

| Assumed skill | Kind, true IC | CUSUM | Rolling mean | Active drawdown | Bayes gradual |
|---|---|---:|---:|---:|---:|
| 0.5× | none 0.05 | −0.04 (5%) | −0.07 (8%) | −0.02 (5%) | −0.10 (29%) |
| 0.5× | none 0.10 | −0.01 (1%) | −0.05 (4%) | −0.01 (1%) | −0.14 (44%) |
| 0.5× | invert 0.05 | +0.77 | +0.66 | +0.71 | +0.52 |
| 0.5× | invert 0.10 | +2.21 | +2.24 | +2.26 | +2.27 |
| 0.5× | temporary invert 0.10 | −0.27 | −0.45 | −0.15 | −0.10 |
| 2× | none 0.05 | −0.61 (74%) | −0.55 (62%) | −0.20 (64%) | −0.73 (100%) |
| 2× | none 0.10 | −1.69 (95%) | −1.72 (91%) | −0.26 (81%) | −1.85 (100%) |
| 2× | invert 0.05 | +1.21 | +1.14 | +1.08 | +1.02 |
| 2× | invert 0.10 | +2.44 | +2.39 | +2.65 | +2.16 |
| 2× | temporary invert 0.05 | −0.67 | −0.64 | −0.26 | −0.54 |
| 2× | temporary invert 0.10 | −1.56 | −1.64 | −0.34 | −1.50 |

pp a year against continuing; in brackets, the share of intact paths with a false alarm in ten
years (the design target was 20%).

A trader who overstates its skill twofold and calibrates on its own belief raises false alarms
on 62 to 95% of intact paths with CUSUM or the rolling mean, and loses 0.55 to 1.72 pp a year:
as much as the gradual rules. The protocol's S7 family hid this. The active-drawdown rule also
alarms more (64 and 81%), but each false alarm costs it little, because it resumes as soon as
the hypothetical active P&L has recovered half of its drawdown; it loses 0.20 to 0.34 pp and
keeps the inversion gain (+1.08, +2.65). Understating the skill makes every rule quieter and
cheaper with an intact signal and gives up about a quarter of the switch rules' inversion gain at
IC 0.05 (+0.66 to +0.77, against +0.89 to +1.00 at design skill on the confirmation paths).

This is one post-hoc check of two IC levels and three kinds, so it is evidence for the direction,
not a confirmed result. It changes the ranking that matters for forward use: the robustness of
the active-drawdown rule does not depend on knowing the true skill; the robustness of CUSUM and
the rolling mean does.

**[Closeout 2026-12-28]** In three of these cells the active-drawdown loss is beyond the 0.25 pp
economic margin: 2× intact IC 0.10 (−0.26 here, −0.254 in the v2 rerun), 2× temporary inversion
IC 0.05 (−0.26) and IC 0.10 (−0.34). The rule is the least fragile of the four, not inside the
margin under misspecification (`CLOSEOUT_2026-12-28.md` §4).
