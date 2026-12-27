# Phase 4 Experiment 2: failure modes

Where each family of rules fails, why, and whether a trader could see it coming. Synthetic
paths; numbers from `CONFIRMATION_RESULTS.md` and `results/confirm_tables.md` unless stated.

## 1. Exits and re-entry

### 1.1 The trend filter under mean reversion

The 200-day filter sells after a fall and buys after a rise. Under mean reversion that is the
wrong side of every swing: −4.34 pp a year against the matched constant, −5.75 against
buy-and-hold, with 3.20 pp of that from timing information of the wrong sign (`ATTRIBUTION_AND_SENSITIVITY.md` §1). Its mean maximum drawdown is 16.9 pp deeper than the matched constant's. The
trader cannot tell from the price alone, in real time, whether a fall is the start of a trend
or a swing that will revert; the rule's sign depends on that unobservable.

Representative path: `figures/fig6_trajectories_exits.png`, third column (median path, −4.6 pp
a year). The filter crosses its average dozens of times in ten years and loses ground on most crossings.

### 1.2 Whipsaw is the normal case, not the exception

Between 42% and 72% of exits are followed by a price at or above the exit close 63 sessions
later in every environment, close to the unconditional chance of a positive quarter. Exits
carry almost no information about the next quarter, even in the environments where they pay.
They pay in trend_strong and regime_bear only because the losses avoided on the minority of
correct exits are larger than the gains missed on the majority of wrong ones. A trader judging
a stop by how often it was "right" will abandon it when it works and keep it when it does not.

### 1.3 Waiting for proof of recovery fails in fast recoveries

Re-entry rules that wait for calm (volatility normalisation), for a trend (price above a moving
average) or for a recovery above the exit price all buy back late after a V-shaped fall:
volatility-normalised re-entry averages −2.33 pp over the 13 exits in v_recovery, against
+1.86 in regime_bear. Gradual rebuilding over 21 sessions loses a further 1.2 pp there. The
only re-entry rule that does well in v_recovery is the fixed 21-session cooldown, because it
does not wait for evidence. [v2 correction: that holds only for the frozen episode shape, a
15-session fall and a 30-session recovery. With a one-session fall it loses 0.9 to 6.7 pp a year
against its matched constant, and with a 10-session recovery after a 5- or 15-session fall
2.2 to 2.8 pp; see `CORRECTIONS_V2_2026-12-27.md` §5.] No rule does well in both v_recovery and regime_bear; which of the
two a fall is cannot be seen when it starts.

### 1.4 Immediate re-entry wastes the exit

A trailing stop with immediate re-entry sells and buys back the next session at a similar price,
paying costs twice and avoiding almost nothing (right column of the trajectory figure, −0.1 pp a
year; about 15 exits in ten years on average, 1.5 a year). It is within ±0.25 pp of the matched constant everywhere
except v_recovery (+0.57) and mean_reversion (−0.44), and it loses 0.5 to 0.7 pp at 20 bp.

### 1.5 Small steps under a minimum fee

The progressive reduction rule cuts in 5% steps. In a $10,000 account with whole shares and a
$1 minimum fee each step costs proportionally more; the rule loses a further 0.3 to 0.8 pp a
year there (S4). After the v1.4 simulator fix this is a real cost of small orders, not the
repeated-sale artefact corrected in `exp1/CORRECTIONS_V14_2026-12-27.md`.

### 1.6 A good median can hide a long bad stretch

The second column of the trajectory figure is the 10th-percentile path of the trend filter in
the strong trend, its best environment: it trails the matched constant for about seven of the ten
years, by up to 25% in year three, before ending +0.4 pp a year ahead. A real trader would very likely have dropped the rule
in year three. The probability of underperforming buy-and-hold over ten years is in
`results/confirm_tables.md` §9: 0.28 for this rule in the strong trend, and 0.48 to 0.94
elsewhere.

## 2. Signal breakdown detection

### 2.1 Detection comes a year or more after the break

At realistic skill the detector needs a long record to tell a broken forecast from bad luck.
With the false-alarm rate fixed at 20% of intact paths over ten years, the switch rules detect
an inversion at IC 0.10 a median 196 to 207 sessions after it (about 9 months), at IC 0.05 after
423 to 475 sessions (about two years). A signal that only vanishes is found later still (463 to
731 sessions), and a slow decay later again (690 to 734 at IC 0.10). At IC 0.02 nothing is found
in time to matter: an inversion that the oracle would turn into +0.70 pp a year yields +0.18 to
+0.21. This is not a flaw of one method; every detector tested faces the same signal-to-noise
limit, because the forecast's daily contribution is tiny compared with the daily return noise.

### 2.2 Gradual responses react to noise

The Bayesian and change-point rules that scale exposure continuously were in alarm (posterior
below their trigger) at some point on 79 to 95% of intact paths. They react sooner to a real
break (94 to 407 sessions) but pay for it every year the signal is fine: with an intact signal
they lose 0.29 to 0.31 pp a year at IC 0.05 and 0.53 to 0.57 at IC 0.10 at design skill, and
1.76 to 1.83 at IC 0.10 when the trader overstates its skill twofold. Under inversion the extra
speed buys nothing: +0.85 to +0.90 at IC 0.05, against +0.89 to +1.00 for the switch rules. Not
a candidate.

### 2.3 Temporary failures are caught late and released late

When the signal fails for one year and then returns, the detectors catch it on only 24 to 40%
of paths, a median 170 to 378 sessions after the failure began, often after the signal is back.
CUSUM and the rolling mean then wait 298 to 318 sessions to resume after a temporary inversion at
IC 0.10, and 1 to 11% of paths never resume within the window. The active-drawdown rule resumes
after 97 sessions. [Correction v2: these counts mixed alarms raised after the signal was back
and zeros from paths never in alarm. Counted correctly, only 3 to 21% of zero-skill or weak
inverted failures get a timely alarm and 57 to 80% get none; among paths in alarm when the
signal returned, the active-drawdown rule resumes after a median 160 to 555 sessions (237 at
temporary inversion IC 0.10), CUSUM after 451 to 928, the rolling mean after 430 to 746. See
`CORRECTIONS_V2_2026-12-27.md` §4.] Every response loses in temporary cells: CUSUM and the rolling mean 0.41 to 0.80 pp a year at
IC 0.10, the active-drawdown rule 0.11 to 0.22. Against a failure that cures itself, the best
response is usually none.

### 2.4 Suspending to cash

Moving to cash on an alarm drops the benchmark position as well as the forecast. In every one of
the 18 cells suspension is worse than falling back to the benchmark weight with the same
detector on the same paths (−0.12 to −1.39 pp a year), and with an intact signal it is worse than
continuing at every IC, by more than the margin at IC 0.05 and 0.10 (`CONFIRMATION_RESULTS.md` §3.1). The forecast
can break; the market premium does not break with it.

### 2.5 Calibration needs the skill you do not know

Every threshold was set so that 20% of intact paths raise a false alarm. That calibration needs
intact paths, and intact paths need the true skill. A trader who believes its IC is twice the
truth and calibrates on that belief raises false alarms on 62 to 95% of intact paths with CUSUM
or the rolling mean and loses 0.55 to 1.72 pp a year (post-hoc check, `CONFIRMATION_RESULTS.md`
§6). The frozen S7 family hid this because it calibrated at the true IC. Overstated skill is the
usual direction in practice: backtested ICs shrink out of sample.

### 2.6 A regime model that cannot be calibrated

The two-state Gaussian HMM on the forecast's realised contribution was dropped before the run:
its threshold reached the search bound at some settings and could not hit the false-alarm
target. Fitting a regime model to a series whose regimes differ by a few hundredths of a standard
deviation a day mostly fits noise. It was not tested and is not recommended.

### 2.7 A weak forecast that inverts

At IC 0.02, the strategy that traded the forecast and then lost it to an inversion ended worse
than a trader who never used it, with every detector (−0.22 to −0.31 pp a year against holding
the benchmark weight throughout). The weak pre-break skill earns less than the inverted signal
costs during the year or more before any alarm. If a forecast's measured IC is that small, the
honest response is not a detector but not trading it.

### 2.8 Representative breakdown paths

`figures/fig7_trajectories_breakdown.png` shows three paths at IC 0.10, each the median, by gain
against continuing, among the paths where the rule raised an alarm: the active-drawdown fallback
after an inversion (+2.21 pp a year against continuing: it falls back about a year after the
break and stays out), the same rule on an intact path (a false alarm of a few days that costs
0.27 pp a year on that path), and a CUSUM fallback on a one-year failure (−1.13 pp a year: the
alarm comes just as the signal returns and is never released, so the trader sits at the
benchmark weight for the last four years while the forecast works again). Illustration only, on 200 fresh paths; not evidence.
