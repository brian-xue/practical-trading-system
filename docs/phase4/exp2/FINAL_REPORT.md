# Phase 4 Experiment 2: dynamic exit, re-entry and signal breakdown detection

Final report, 2026-12-27; closeout corrections 2026-12-28 marked **[Closeout 2026-12-28]**
(`CLOSEOUT_2026-12-28.md`). Branch `research/phase4-dynamic-trading`. Everything here rests on
synthetic paths from the Phase 4 closed-loop simulator: decisions at the close, fills at the next
open with overnight gaps, 5 bp a side unless stated, no fill at a stop price. No threshold was fit
to historical market returns. The deployed Phase 5 shadow system and `shadow_v1` were not touched.

## Summary

- **Exits are a bet on return persistence, not a risk tool.** Against a constant position of the
  same average exposure, no exit rule did better in any environment without persistence (0 of
  60 contrasts), and most had a deeper drawdown. Where returns persist they can earn several
  points a year; under mean reversion the same rules lose as much.
- **The persistence needed is small but cannot be measured.** A monthly autocorrelation of
  roughly 0.01 to 0.08 decides the sign, and ten years of one asset measure it with a standard
  error of about 0.09.
- **Partial cuts are half doses.** They change the size of the result, never its sign. A smaller
  constant position beats both when the aim is lower risk.
- **Re-entry matters as much as exit, and immediate re-entry wastes the exit** where exits pay
  ([Closeout 2026-12-28] not after short V-shaped falls, where it held up in 13 of 16 cells). No cooldown
  length is a safe default. The 21-session cooldown that looked best came from one episode shape
  (15-session fall, 30-session recovery); across 16 fall and recovery lengths it was worse than
  its matched constant in 6 cells, by up to 6.7 pp a year, and every stop lost when the fall was
  a one-session ~~gap~~ fall (v2 correction; [Closeout 2026-12-28] the episode falls are intraday, not overnight).
- **The drawdown cap lowers drawdowns against its fair comparison, but it is a soft limit,** at
  0.4 to 3.6 pp a year against buy-and-hold. As first built (on paper wealth) it let 56 of 24,000
  paths fall past 20%, worst 21.6%. Rebuilt on executed wealth (v2) it let 1 path through, by
  0.3 pp; ~~next-open fills and overnight gaps~~ [Closeout 2026-12-28] that breach was a 33.6% intraday fall, and a close-decided rule cannot act within a session, so no daily rule can promise a floor. It is worth
  paying only for a drawdown limit that is real.
- **Signal breakdown can be detected, slowly.** At IC 0.10 an inversion is found about nine months
  after it happens and a switch to the benchmark weight recovers 84 to 85% of what an oracle
  would; at IC 0.05, two years and 59 to 66%; at IC 0.02, nothing in time. A failure that lasts
  a year and then passes is mostly missed: a timely alarm comes on only 3 to 21% of zero-skill or
  weak inverted failures, and a detector that does alarm stays off a median 160 to 930 sessions
  after skill returns (v2 counts, `CORRECTIONS_V2_2026-12-27.md` §4).
- **Detection only pays under inversion.** A forecast that fades or vanishes costs little to keep
  trading, and a detector cannot save much there.
- **Never suspend to cash; never use a gradual dial.** Both lose more than they protect.
- **One candidate is the least fragile under misspecification:** the active-drawdown fallback to benchmark weight.
  It was never worse than continuing by more than the margin in the frozen cells, and stayed near the margin when
  the trader overstated its own skill twofold. CUSUM and the rolling mean did not. [Closeout 2026-12-28] Near, not inside: three post-hoc cells lose 0.25 to 0.34 pp a year, beyond the 0.25 pp margin (`CLOSEOUT_2026-12-28.md` §4).
- **Recommendation:** no exit or stop rule goes forward as a return source. The active-drawdown
  fallback is the one rule worth forward validation, as a monitor beside a real forecast once one
  exists. The drawdown cap is available if Brian sets a hard drawdown limit.

## Documents

| Document | Contents |
|---|---|
| `LITERATURE_REVIEW.md` | academic and practitioner evidence, optimal stopping and SPC ideas, which to implement |
| `PROTOCOL.md` | the frozen protocol: environments, policies, families, margins, seeds, claims, predictions |
| `CONFIRMATION_RESULTS.md` | the frozen confirmation run, claim and prediction check, post-hoc check |
| `ATTRIBUTION_AND_SENSITIVITY.md` | where the gains and losses come from; costs, account size, benchmark, skill |
| `FAILURE_MODES.md` | where each family fails and why, with representative paths |
| `DECISION_RULES.md` | practical rules and the one forward-validation candidate |
| `RECOMMENDATION_MEMO.md` | one page for the next decision |
| `results/` | JSON results, `confirm_tables.md` with every cell |
| `figures/` | seven figures |

## Method in brief

- **Environments (2A, 2B):** twelve single-asset processes: IID with and without a premium, fat
  tails, weak and strong latent trends, mean reversion, deep and mild bear regimes, volatility
  clustering, crash gaps, V-shaped recoveries, permanent impairment. **(2C):** a forecast with
  information coefficient 0.02, 0.05 or 0.10 that stays intact, decays, vanishes, inverts, or
  fails for a year and returns (vanish or invert). The break time is hidden from the trader.
- **Policies:** 12 exit and re-entry candidates in the tested families, 91 exit × re-entry
  combinations in a descriptive grid, and six breakdown responses plus an oracle.
- **Comparisons:** buy-and-hold; a constant position matched to each candidate's average exposure
  and, separately, its volatility, calibrated on independent paths; the candidate's own weights
  replayed on another path (timing information); for 2C, continuing, holding the benchmark weight
  throughout, and the oracle that knows the break.
- **Statistics:** 2,000 paired paths per cell (1,500 for 2C), each ten years after a one-year
  warm-up; Holm correction within each family at 5%; a ±0.25 pp a year equivalence margin.
  The protocol was frozen and committed before the confirmation run (commit ade11e8); each step ran
  once.

## Answers to the ten questions

### Q1. Under what conditions does a stop-loss improve expected wealth?

Only where returns persist. In the confirmation, no exit rule beat a constant position of the
same average exposure in any of the five environments without persistence (IID with and
without premium, fat tails, volatility clustering, crash gaps: 0 of 60 contrasts better, 32
worse). Against buy-and-hold, the bar a real investor faces, the rules won only in the strong
trend, the deep bear regime, permanent impairment and the fast V-shaped recovery.

The exploration sweep puts a number on "persist": a monthly return autocorrelation of about
0.01 to 0.03 to beat the matched constant and about 0.03 to 0.08, the same order as the monthly
Sharpe ratio, to beat buy-and-hold. This is the Kaminski-Lo condition. The rule that pays most
when the condition holds (the 200-day filter, +5.3 pp in the strong trend) is also the one that
loses most when it does not (−4.3 pp under mean reversion).

### Q2. When does it only reduce risk, and what is the economic cost?

Against buy-and-hold almost every rule lowers the drawdown, so a stop always looks like a risk
tool. Against the fair comparison, a constant position of the same average exposure, most
exit rules **raise** the drawdown where returns do not persist (the 200-day filter +7.0 pp of
maximum drawdown in iid_drift). A smaller constant position is then better on both growth and
drawdown. The only rule that reduces risk against its fair comparison everywhere is the
portfolio drawdown cap (−1.5 to −6.9 pp), and it costs 0.4 to 3.6 pp a year against
buy-and-hold. That is the price of a drawdown limit; it should be paid only if the limit is a real
constraint. The limit is not hard: the v1 cap, computed on the price path and traded through the
2% band, breached 20% on 56 of 24,000 paths (worst 21.6%). The v2 cap, computed on executed
wealth after fees and cutting inside the band, breached on 1 path by 0.3 pp at 20%, and on 7 paths
by up to 5 pp at a 10% limit, because an order placed at the close fills at the next open
(`CORRECTIONS_V2_2026-12-27.md` §3).

### Q3. Is partial liquidation generally preferable to full liquidation?

No. Cutting half is a half dose of the same bet. In the exit × re-entry grid it was better than
full liquidation for all 13 exit rules in every environment without persistence and in mean
reversion and V-shaped recoveries, and worse for all 13 (12 in impairment) where returns
persist. It changes the size of the result, not its sign. When the aim is to reduce risk, a
smaller initial position is better than either: it does not pay whipsaw or volatility drag.

### Q4. How important is the re-entry rule?

As important as the exit where exits help, and more so in the strongest case. In the strong
trend the re-entry rule explains 52% of the variance across the 91 exit × re-entry policies and
the exit rule 23%; the best re-entry rule averages +3.33 pp over all exits and immediate
re-entry −0.52. Where exits do not pay, the exit rule explains most of the variance, and no
re-entry rule turns a loss into a gain. Immediate re-entry is the worst choice in five of seven
environments. Waiting for evidence (calm, a trend, a recovery) helps in slow bear regimes and
fails in fast recoveries. A fixed cooldown looked like the compromise that fails least, but that
was measured on one episode shape. The v2 duration grid shows that a cooldown pays only when its
length is close to the fall's: 21 sessions gains 1.8 to 3.4 pp a year against the matched
constant when the fall lasts 15 to 30 sessions and the recovery 30 or more, and loses 2.2 to 6.7 pp
when the fall is short or the recovery fast. No length passed the pre-written robustness rule
in a way that carries beyond V-shaped episodes (`CORRECTIONS_V2_2026-12-27.md` §5).

### Q5. How much return persistence is needed for exits to pay for themselves after costs?

About ρ ≈ 0.01 to 0.03 a month against the matched constant and ρ ≈ 0.03 to 0.08 against
buy-and-hold at 5 bp; higher costs raise it (S3, `ATTRIBUTION_AND_SENSITIVITY.md` §3.1). An exit pays a fixed toll of about
0.7 to 2.3 pp a year (lower exposure plus the volatility drag and costs of a varying weight;
`ATTRIBUTION_AND_SENSITIVITY.md` §1), and only timing information from persistence repays it. Ten years of one
asset measure ρ with a standard error of about 0.09, so whether a real asset clears the bar
cannot be established from its own history. The published evidence on stops over long US
samples is mixed: Kaminski and Lo find a gain for long-horizon rules, Clare et al. find none over
a plain trend rule, and Dai et al. find trailing stops trade return for lower volatility
(literature review §2). That is not enough to justify a single-position stop as a return source.

### Q6. Can signal deterioration be detected early enough to be useful?

Only when it is large and the forecast was strong. With thresholds set for a 20% chance of a
false alarm in ten intact years, the switch rules found an inversion at IC 0.10 a median 196 to
207 sessions after it began and recovered 84 to 85% of the oracle's gain (+2.52 to +2.57 pp a
year against continuing). At IC 0.05 detection took 423 to 475 sessions and recovered 59 to 66%
(+0.89 to +1.00). At IC 0.02 the gain, +0.18 to +0.21 against an oracle +0.70, is equivalent to
zero. A forecast that simply vanishes is found later (463 to 731 sessions), and a slow decay later
still. Faster rules exist: the gradual Bayesian and change-point rules react within 94 to 407
sessions. They buy that speed with alarms on 79 to 95% of intact paths.

The v2 correction separates timely alarms from alarms that were already on at the break and from
alarms first raised after a temporary failure had passed. The delays above, for lasting breaks,
stand (active drawdown 199 sessions at inverted IC 0.10, 495 at IC 0.05). For a one-year failure
at zero or weak inverted skill, v1's "detections" were mostly alarms raised after skill had
returned: only 3 to 21% of those paths get a timely alarm, 10 to 22% get their first alarm after
the recovery, and 57 to 80% never alarm. Among paths still in alarm when skill returned, the
active-drawdown fallback resumes after a median 160 to 555 sessions and CUSUM after 451 to 928;
v1 reported most of these delays as 0.

### Q7. When is suspending a strategy worse than continuing it?

Almost always, when suspending means moving to cash. With an intact signal, suspension lost 0.25
to 0.32 pp a year against continuing; after a decay or a vanishing signal it lost 0.25 to 0.95;
after a temporary failure up to 1.33. It beat continuing only after a lasting inversion at IC
0.10 (+1.18, under half of what the benchmark fallback gained with the same detector). The
paired difference, suspension minus benchmark fallback with the same detector on the same paths,
is negative in all 18 cells (−0.12 to −1.39 pp). Falling back to the benchmark weight is a
different matter: with a switch rule it was equivalent to continuing with an intact, decaying or
vanishing signal (one exception: the rolling mean on an intact signal at IC 0.10, −0.26), and
better after an inversion at IC 0.05 and 0.10. Even the fallback is worse than continuing when
the failure is temporary at IC 0.10 (CUSUM −0.41, rolling mean −0.46), because the alarm comes
late and is released late. Detection is a protection against a lasting inversion, not against
noise or a passing failure.

### Q8. Which methods remain effective under model misspecification?

The protocol varied the trader's belief about its own skill (S7: half and double the true IC).
With half the skill assumed, every rule became quieter and kept most of its inversion gain. With
double, the gradual rules lost 1.76 to 1.83 pp a year on intact paths at IC 0.10; the switch rules
lost less, but only because the frozen S7 calibrated their thresholds at the true IC. A post-hoc
check (`CONFIRMATION_RESULTS.md` §6, fresh seeds, outside the frozen protocol) calibrated them at
the assumed IC, as a real trader would. CUSUM and the rolling mean then alarmed on 62 to 95% of
intact paths and lost 0.55 to 1.72 pp a year. The active-drawdown rule alarmed more often too but
lost ~~only~~ 0.20 to 0.34, and kept its inversion gain. It is the one response that remained close to
the margin under every misspecification tried. [Closeout 2026-12-28] Close to it, but beyond it in three cells (IC 0.10 intact −0.25, IC 0.10 temporary inversion −0.34, IC 0.05 temporary inversion −0.26); this is one post-hoc check at two IC levels, so "robust" means least fragile here. For exits, the relevant misspecification is the
persistence assumption itself (Q5): no exit rule is robust to it, because its sign depends on it.
Fat tails, volatility clustering and crash gaps did not change any exit conclusion.

### Q9. Which methods are simple and robust enough for future forward validation?

- **The active-drawdown fallback** on a real forecast: one statistic (the drawdown of the
  forecast's own hypothetical active P&L), one threshold set by simulation at a conservative IC,
  fallback to the benchmark weight, resume at half the threshold, forecast scoring kept while out.
- **The portfolio drawdown cap on executed wealth** (v2), only as an explicit risk limit with its
  stated cost and its measured breach rate, not as a return source or a guaranteed floor.
- ~~A 21-session cooldown as the default re-entry rule if any stop is ever used.~~ [Withdrawn in
  v2: no cooldown length is robust to the fall and recovery durations, which cannot be seen in
  advance. If a stop is ever used, its cooldown has to be justified by the episode lengths of the
  asset it is used on, measured out of sample.]

Nothing else here is worth the forward-validation slot. Forward validation is not paper trading:
it would record the rule's decisions beside a forecast, and it needs a forecast with an honest
out-of-sample IC first.

### Q10. Which approaches should be abandoned?

- Stops and trend filters on a single position as a source of return.
- Immediate re-entry after any stop where exits are meant to pay. [Closeout 2026-12-28] After short V-shaped falls it was not worse than its matched constant in 13 of 16 cells, so this is not a general ban.
- Partial liquidation as a "safer" stop.
- Volatility-normalised or trend-confirmed re-entry as a general rule (fails in fast recoveries).
- Fitting stop, cooldown or re-entry parameters to historical returns.
- Suspending a strategy to cash on a breakdown alarm.
- Gradual Bayesian or change-point exposure scaling as a breakdown response.
- Regime-switching (HMM) breakdown detection, which could not be calibrated.
- Any breakdown detector on a forecast with IC near 0.02: the forecast itself should not be traded [Closeout 2026-12-28] in this one-asset setting at 5 bp; not a general floor.

## Representative trajectories

`figures/fig6_trajectories_exits.png` (illustration only, 200 fresh paths, paths picked by
percentile of the paired difference):

- **Success, strong trend, 200-day filter, median path:** out of the market through most of the two
  long falls, +5.2 pp a year against the same-exposure constant.
- **The same rule, 10th-percentile path:** behind the constant by up to 25% in year three and for
  about seven of the ten years, ending +0.4 pp a year ahead. A real trader would most likely have
  dropped it before it paid.
- **Failure, mean reversion, 200-day filter, median path:** dozens of crossings, each selling a dip
  that reverts; −4.6 pp a year.
- **Immediate re-entry, IID with drift, median path:** about fifteen one-day exits, nothing gained,
  −0.1 pp a year.

`figures/fig7_trajectories_breakdown.png` (median path among those where the rule raised an alarm):

- **Success, inversion at IC 0.10, active-drawdown fallback:** back to the benchmark weight about a
  year after the break, +2.21 pp a year against continuing.
- **False alarm, intact signal:** an alarm of a few days, −0.27 pp a year on that path.
- **Failure, one-year break at IC 0.10, CUSUM fallback:** the alarm comes just as the signal
  returns and is never released; −1.13 pp a year.

## Limits

- Single assets and synthetic processes. The results say what each rule needs from the market,
  not whether any real market supplies it.
- The forecast model is linear with one loading; a real forecast can break in ways this
  family does not cover.
- The 2C break falls in 30 to 60% of the full path, warm-up included, not of the evaluated
  window as the protocol says (`CONFIRMATION_RESULTS.md` §5).
- The skill-misspecification result that ranks the active-drawdown rule first comes partly from a
  post-hoc check; a forward test is where it should be confirmed.
- Experiment 1's conclusions were rechecked after the v1.4 minimum-fee fix and none changed
  (`../exp1/CORRECTIONS_V14_2026-12-27.md`).
