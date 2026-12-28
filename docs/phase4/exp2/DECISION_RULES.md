# Phase 4 Experiment 2: practical decision rules

Rules a trader can apply without knowing the market's hidden state, drawn from the frozen
confirmation (`CONFIRMATION_RESULTS.md`) and, where marked, the post-hoc check. They rest on
synthetic paths. None of them is tuned to historical returns, and none is approved for paper or
live trading; rule 2.6 names the one candidate worth a forward test.

## 1. Exits and re-entry

1. **Size first, stop second.** If the reason for a stop is to limit a drawdown, hold a smaller
   constant position. Without return persistence a smaller constant gives more growth and a
   smaller drawdown than any exit rule of the same average exposure (`CONFIRMATION_RESULTS.md` §2.3).
2. **Use an exit only as an explicit constraint, not as a return source.** The one rule that
   lowered the drawdown against its fair comparison is the portfolio drawdown cap, at a cost of
   0.4 to 3.6 pp a year against buy-and-hold. Compute it on executed wealth after fees
   (`ExecutedDrawdownCap`, v2) and treat it as a soft limit: at 20% it was breached on 1 of
   24,000 paths by 0.3 pp, at 10% on 7 paths by up to 5 pp, ~~through next-open fills and gaps~~. [Closeout 2026-12-28] Those breaches came from single-session moves that a close-decided rule cannot react to: the 20% breach was a 33.6% intraday fall, and six of the seven 10% paths crossed on an intraday move; one was an overnight gap (`CLOSEOUT_2026-12-28.md` §1).
   Adopt it only if Brian sets a drawdown limit he will not cross, and state the cost and the
   breach rate next to the limit.
3. ~~**Never re-enter immediately after a stop.**~~ [Closeout 2026-12-28] **Do not expect immediate re-entry to help where exits pay.** Immediate re-entry was the worst re-entry rule
   in 5 of 7 grid environments and never better than the matched constant outside the V-shaped
   recovery. (Inside V-shaped episodes of other lengths it was not worse in 13 of 16 cells, so
   this rule rests on the twelve confirmation environments, not on the episode grid.) [Closeout 2026-12-28] Read it as: where returns persist, immediate re-entry wastes the exit; after short V-shaped falls it is not shown to be harmful. Neither makes any stop worth using.
4. **No default cooldown.** [v2 correction; the frozen rule "pair a stop with a 21-session
   cooldown" is withdrawn.] Across 16 fall and recovery lengths the 21-session cooldown was worse
   than its matched constant in 6 cells, by up to 6.7 pp a year; a cooldown helps only when its
   length is close to the fall's, which cannot be known in advance. Every stop lost when the fall
   was a ~~one-session gap~~ one-session fall. [Closeout 2026-12-28] The episode falls in env2 are intraday, not overnight gaps; the economics for a close-decided stop are the same. If a stop is ever used, choose the cooldown from the episode lengths of
   the asset itself, measured out of sample, and report its loss when the fall takes one session.
5. **Do not use the 200-day trend filter as an overlay on a single position** unless there is
   outside evidence of a monthly return autocorrelation above about 0.08, the top of its
   break-even against buy-and-hold. It is the largest winner
   in a strong trend (+5.3 pp) and the largest loser under mean reversion (−4.3 pp), and pays
   0.3 to 0.5 pp a year in costs at 5 bp, two to four times that at 20 bp.
6. **Prefer full exits to partial cuts only when persistence is established.** A half cut is a
   half dose of the same bet, not a safer version; it does not change the sign of the result.
7. **Volatility-normalised re-entry is for slow bear regimes only.** It fails in fast V-shaped
   recoveries (−2.3 pp mean over exits), which a trader cannot tell apart in advance.
8. **Do not fit stop distances, cooldown lengths or re-entry thresholds on historical returns.**
   The persistence that decides whether they pay cannot be measured on one asset's history
   (standard error about 0.09 against break-evens of 0.01 to 0.08).

## 2. Signal breakdown

1. **Keep trading a forecast whose recent record looks poor unless a calibrated detector says
   otherwise.** With an intact signal, every detector costs something, and no response that
   reacts to a short bad run pays for itself. A bad quarter is not evidence of a broken signal at
   realistic skill.
2. **Fall back to the benchmark weight, never to cash.** Suspension was worse than the benchmark
   fallback with the same detector in all 18 cells (−0.12 to −1.39 pp a year).
3. **Use a switch, not a dial.** Gradual Bayesian or change-point scaling was in alarm on 79 to
   95% of intact paths and lost 0.29 to 0.57 pp a year there, with no gain under inversion.
4. **Calibrate the alarm on a conservative skill estimate.** If the threshold has to be set from
   intact paths at an assumed IC, assume less skill than the backtest shows. Understating skill
   costs about a quarter of the inversion gain; overstating it twofold made CUSUM and the rolling
   mean alarm on 62 to 95% of intact paths and lose up to 1.7 pp a year (post-hoc check).
5. **Keep recording the forecast while out.** The fallback holds the benchmark weight but keeps
   scoring the forecast on paper; resumption depends on that record (active-drawdown rule:
   ~~back in once the hypothetical drawdown has recovered by half~~ [Closeout 2026-12-28] back in once the hypothetical drawdown is below half the threshold; median 97 sessions after a
   temporary inversion at IC 0.10). [Correction v2: 237 sessions, counting only paths in alarm
   when skill returned; 160 to 555 across the temporary cells. Expect one to two years out
   after a failure that has already passed.]
6. **The one candidate for forward validation:** the active-drawdown fallback. It tracks the
   drawdown of the forecast's own hypothetical active P&L, ~~z(t−1)·r(t)/σ(t−1)~~ [Closeout 2026-12-28] a(t) = (w_act(t−1) − w0)·r(t), the return of the forecast's tilt away from the benchmark weight (w_act = clip(w0 + κ·z̄, 0, 1), w0 0.5, κ 0.25, z̄ the 5-session EWMA of the standardised forecast, r the close-to-close log return), measured as (max A − A)/√(252·v) with A the cumulative active P&L and v a 252-session-half-life EWMA of a². It falls back to
   the benchmark weight when that drawdown passes a threshold set for a 20% ten-year false-alarm
   rate, and resumes when the drawdown is back below half the threshold. It captured 60% (IC 0.05) and 85% (IC 0.10) of the
   oracle's inversion gain, was never worse than continuing by more than the margin in any P2 or
   S7 cell (worst −0.22 pp a year), and lost ~~only~~ 0.20 to 0.34 pp a year in the post-hoc check
   with an overstated skill. [Closeout 2026-12-28] Three of those post-hoc cells exceed the 0.25 pp margin (−0.25, −0.26, −0.34; `CLOSEOUT_2026-12-28.md` §4): it is the least fragile detector tried, not one that stays inside the margin under misspecification. Its statistic does not use the assumed skill. Only its threshold
   does, through the intact paths it is calibrated on, and a wrong threshold costs it little.
7. **Do not trade a forecast whose measured IC is near 0.02** in this setting. No detector protects it in time,
   and after an inversion it ended worse than never trading it. [Closeout 2026-12-28] This holds for one asset, this tilt (κ 0.25 around 0.5), ten-year synthetic paths and 5 bp; it is not a general floor for forecasts spread over many assets or traded more cheaply.
8. **Do not build a regime-switching model for this purpose.** It could not be calibrated to a
   false-alarm target here, and at these signal-to-noise levels it fits noise.

## 3. What these rules do not cover

- A forecast that drifts slowly or simply fades. Detection gained at most +0.07 pp a year there,
  and the oracle at most +0.19: there is little to save.
- Which IC a real forecast has. The rules above need an honest out-of-sample IC estimate,
  shrunk toward zero, before any forward test.
- Taxes, position limits across many assets, and options. Single-asset paths only.
