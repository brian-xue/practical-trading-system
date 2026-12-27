# Phase 4 Experiment 2: attribution and sensitivity

Where the results in `CONFIRMATION_RESULTS.md` come from, how much persistence an exit needs, and
how the conclusions move with costs, account size, the comparison used and the skill the trader
assumes. Synthetic paths; pp a year of log growth unless stated otherwise.

> **Correction v2 (2026-12-27).** The numbers below are the frozen v1 results and are left as
> they were. Two of them are revised in `CORRECTIONS_V2_2026-12-27.md`: the drawdown cap is now
> enforced on executed wealth (it costs 0.01 to 0.04 pp more and is a limit with a breach rate,
> not a floor), and the 21-session cooldown rows hold only for falls about as long as the
> cooldown (§5 there). The active-drawdown numbers are unchanged within 0.008 pp.

## 1. Where the result comes from (attribution, 5 bp)

Each candidate's yearly log growth against buy-and-hold is split into four parts that add up
exactly:

- **Exposure**: the exposure-matched constant minus buy-and-hold. What holding less of the
  asset on average costs or earns, with no timing at all.
- **No-information timing**: the candidate's own weight series replayed on another path
  (shuffled) minus the matched constant. What moving the weight around costs when the moves
  carry no information about this path: volatility drag of a varying weight plus trading
  costs. It is negative by construction where the weight varies.
- **Timing information**: the candidate minus its shuffled weights. The only part that comes
  from the rule reading the path it trades.
- Trading costs are reported beside it (cost drag at 5 bp minus at 0 bp); they sit inside the
  first three parts, mostly in the no-information part.

| Policy and environment | Total vs B&H | Exposure | No-info timing | Timing information | Cost drag |
|---|---:|---:|---:|---:|---:|
| 200-day trend filter, iid_drift | −2.18 | −1.47 | −0.79 | +0.07 | 0.46 |
| 200-day trend filter, trend_strong | +3.91 | −1.43 | −0.84 | +6.17 | 0.32 |
| 200-day trend filter, mean_reversion | −5.75 | −1.42 | −1.14 | −3.20 | |
| trailing 10% + 21-session cooldown, iid_drift | −0.61 | −0.39 | −0.22 | +0.01 | 0.13 |
| trailing 10% + 21-session cooldown, trend_strong | +1.06 | −0.30 | −0.41 | +1.77 | |
| trailing 10% + 21-session cooldown, regime_bear | +1.60 | | | +2.07 | |
| trailing 10% + 21-session cooldown, impairment | +1.40 | | | +1.97 | |
| trailing 10% + 21-session cooldown, v_recovery | +1.39 | | | +2.09 | |
| 20% drawdown cap, iid_drift | −2.27 | −2.22 | | | |

(pp a year; empty cells are in `results/confirm_tables.md` §8. Exposure and no-information
parts barely depend on the environment for a given rule, so they are shown once per rule.)

Three things follow.

1. **Without persistence the whole loss is exposure plus the cost of moving the weight.** The
   timing-information part is +0.07 and +0.01 pp in iid_drift, inside two standard errors of
   zero: the rules read nothing useful from an IID path, as they should not. The 200-day filter
   gives up 1.47 pp by holding 62% of the asset and another 0.79 pp by varying that 62%.
2. **Where exits pay, the gain is timing information, and it has to clear a fixed toll.** The
   200-day filter's timing part in trend_strong (+6.17) is larger than its total (+3.91)
   because it first pays 1.43 for exposure and 0.84 for moving the weight. The trailing stop
   pays a smaller toll (about 0.7 pp) and earns a smaller timing gain (about 1.8 to 2.1 pp).
   The toll is the same in every environment; only the timing part changes with persistence.
3. **Costs are a small part at 5 bp.** The trend filter's cost drag is 0.32 to 0.53 pp, the
   trailing stops' 0.11 to 0.27. At 20 bp they quadruple, which is what moves the S3 counts.
   Costs are not why exits fail without persistence; exposure and volatility drag are.

So the honest description of a stop that "worked" in a backtest is: it paid a fixed toll of
about 0.7 to 2.3 pp a year and was repaid by return persistence on that path. Whether it was
repaid depends on the persistence, not on the stop.

## 2. How much persistence an exit needs (exploration sweep, 300 paths, 5 bp)

The sweep varied the trend persistence (AR(1) coefficient 0.95 to 0.998 of a latent drift and
its share of return variance 0.1% to 3%) and the bear-regime depth. Each environment is
summarised by its measured monthly return autocorrelation ρ and monthly Sharpe ratio. These
are exploration paths, used here only to locate a break-even; the confirmation environments
(trend_weak ρ ≈ 0.04, trend_strong ρ ≈ 0.12) sit inside the range.

| Policy | Break-even ρ vs the matched constant | Break-even ρ vs buy-and-hold |
|---|---:|---:|
| 200-day trend filter | about 0.01 to 0.03 | about 0.04 to 0.08 (ρ near the monthly Sharpe, 0.04 to 0.10 here) |
| trailing 10% + recovery | about 0.01 | about 0.03 to 0.06 |
| fixed 10% + cooldown | about 0.00 to 0.01 | about 0.01 to 0.03, but gains stay under 0.5 pp until ρ > 0.1 |

Below ρ ≈ 0.01 every rule loses to buy-and-hold, by 1.3 to 2.6 pp for the trend filter. This
matches Kaminski and Lo (2014): a stop adds expected return only when the return
autocorrelation exceeds a threshold of the order of the Sharpe ratio per period.

The practical problem is measurement. The standard error of a monthly autocorrelation
estimated from ten years of one asset is about 1/√120 ≈ 0.09, three to ten times the break-even
values. A single asset's history cannot tell a ρ of 0.02 (exits lose against buy-and-hold) from
0.10 (the trend filter gains 2 to 5 pp). This is why the protocol does not tune any threshold on
historical returns, and why the decision rules (`DECISION_RULES.md`) do not depend on a persistence estimate.

The break-even is not one number: at the same ρ, a slow AR(1) drift (φ = 0.998) pays an exit
more than a fast one (φ = 0.95), and a deep bear regime pays at a lower ρ than a shallow trend.
The ranges above cover the sweep's 35 environments.

## 3. Sensitivity

### 3.1 Trading costs (S3, 20 bp instead of 5 bp)

| | Better | Equivalent | Worse |
|---|---:|---:|---:|
| 5 bp (P1) | 43 | 50 | 51 |
| 20 bp (S3) | 34 | 25 | 84 |

(Below-margin classes counted with their side; one S3 cell is inconclusive.) The trend filter
loses 2.1 to 2.3 pp a year against its matched constant in the IID environments at 20 bp and
keeps only trend_strong (+4.35) and regime_bear (+0.81). Immediate re-entry, which trades the
most for the least, loses 0.5 to 0.7 pp in most environments and 1.4 in mean reversion. Rules
that trade rarely (fixed 10% + cooldown, the drawdown cap) move by about 0.1 pp in most
environments. Costs decide whether a marginal exit pays, not whether
a bad one does.

### 3.2 Account size (S4, $10,000, whole shares, $1 minimum fee)

Within about 0.05 pp of the 5 bp cell for most candidates. The drawdown cap loses 0.1 to 0.25 pp
more and progressive reduction 0.3 to 0.8 pp more: both move the position in small steps, and
each small order pays the $1 minimum fee. Experiment 1's v1.4 correction
(`../exp1/CORRECTIONS_V14_2026-12-27.md`) is in force; this cost is real, not the repeated-sale
artefact it removed.

### 3.3 The comparison used

The same policies look very different depending on the benchmark:

| Comparison | Better | Worse | Why it matters |
|---|---:|---:|---|
| Buy-and-hold (S1) | 30 | 77 | the bar a real investor faces; exits hold less of a rising asset |
| Volatility-matched constant (S2) | 38 | 58 | a constant of the same volatility holds more of the asset than the exposure-matched one |
| Exposure-matched constant (P1) | 43 | 51 | isolates timing from exposure |
| Own weights on another path (S5) | 55 | 13 | isolates timing information from the cost of moving the weight |

A rule that "reduced drawdown" against buy-and-hold usually did so by holding less; against the
exposure-matched constant most exit rules have a deeper drawdown where returns do not persist
(`CONFIRMATION_RESULTS.md` §2.3).

### 3.4 Forecast strength and the skill the trader assumes (2C)

- **IC level.** At IC 0.02 nothing a detector does is distinguishable from continuing, even under
  inversion (+0.18 to +0.21 against an oracle +0.70). The value of detection grows with the skill
  being protected: under inversion +0.9 at IC 0.05, +2.5 at IC 0.10.
- **Assumed skill × 0.5, frozen S7.** Everything quieter: gradual rules equivalent almost
  everywhere, switch-rule inversion gains intact (+0.86 to +1.00 at IC 0.05, +2.49 to +2.59 at IC 0.10).
- **Assumed skill × 2, frozen S7.** Gradual rules lose 1.7 to 1.8 pp with an intact signal at IC
  0.10. Switch rules lose less, but only because their thresholds were calibrated at the true IC.
- **Assumed skill × 2, calibrated at the assumed skill (post-hoc, `CONFIRMATION_RESULTS.md`
  §6).** CUSUM and the rolling mean alarm on 62 to 95% of intact paths and lose 0.55 to 1.72 pp,
  like the gradual rules. The active-drawdown rule loses 0.20 to 0.34 pp and keeps its inversion
  gain. It is the only response whose cost stays near the margin when the trader overstates its
  own skill.

### 3.5 What does not change the conclusions

- Fat tails, volatility clustering and overnight crash gaps leave the IID result unchanged: no
  exit beats its matched constant (`CONFIRMATION_RESULTS.md` §2.1).
- Execution at the next open, not at the stop price: every rule is close-triggered with
  next-session execution, gaps included; no result assumes a fill at the threshold.
