# Experiment 4 correction round v2

Reviewed commit 897ea36. Review script: `review_phase4_experiment4.py` (base run and
`--paired --routing`), supplied by Brian on 2026-12-28. Every finding below was reproduced
before any code was changed, with the reviewer's script and with separate hand calculations.

The frozen protocol (`PROTOCOL.md`, `protocol.json`, SHA-256 checked by the scripts), its
hypotheses, margins, seeds and sample sizes are unchanged. The original results stay in
`results/` for audit. Corrected results are in `results_v2/`, produced by the same scripts with
the same seeds (`PROTOCOL.md` section 7: "Defects found after confirmation are fixed, the
affected cells re-run in full with the same seeds, and both versions reported").

Two kinds of output are kept apart in this note:

- **Corrected confirmation results**: `results_v2/confirm.json` and `results_v2/confirm_parts/`.
  These replace the v1 verdict file for reporting. The verdict rules are the frozen ones.
- **Supplementary diagnostics**: `results_v2/corrections_*.json`, written by
  `scripts/p4e4_corrections_v2.py`. They are not hypothesis tests and change no verdict.

## Summary

| # | Finding | Severity | Effect on results | Conclusions changed |
|---|---|---|---|---|
| 1 | Exposure-matched glide (EMG) lagged the policy by one month | P0 | H1b +0.275 → +0.003, H3b +0.254 → +0.011 (log %); verdicts Equivalent both times | The "small positive drift effect" explanation is retracted. Schedules and reserves are pure de-risking: no measurable timing part |
| 2 | Withdrawals: whole-share rounding left them unpaid; a $1 minimum fee was paid out of the withdrawal and sold stock repeatedly for no net proceeds | P0 | No confirmation hypothesis has withdrawals; exploration scenario D (expense shocks) rerun | None |
| 3 | TWR split at the wrong point when a withdrawal was paid at the open; MWR dated payments by proportional scaling of requests; non-unique IRRs entered means | P1 | No confirmation path had a withdrawal or a non-unique IRR | None |
| 4 | Income-risk attribution: "correlated job loss makes a reserve less attractive" | P1 | Paired controls show the opposite sign, +0.02 log %, negligible | The claim is withdrawn |
| 5 | Rebalancing attribution: savings credited to contribution routing | P1 | Matched controls: the selling rule drives nearly all savings; routing drives tracking | Wording of the H6 conclusion |
| 6 | Signal quality: raw 60% accuracy presented without its smoothed accuracy and base rate; H8d noise scale used the realised SD of the whole path | P1 | H8d +0.166 → +0.166 (log %); verdict Equivalent | The 60% figure is now stated as specific to this synthetic design |

Addendum v2.1 (2026-12-29, end of this note): forced sales for a withdrawal from several assets
were oversized (one rounded slice and one minimum fee per asset); fixed, no result changed.

All 18 frozen verdicts are the same after the corrections. 15 hypotheses are bit-identical;
H1b, H3b and H8d changed in value only.

## 1. EMG benchmark lag (P0)

**Finding.** The exposure-matched glide (EMG) is the benchmark for H1b and H3b. It is a
deterministic path of risky shares, calibrated on independent paths so that it holds, month by
month, the same average exposure as the policy. The v1 calibration recorded the exposure at the
close on the day contributions arrived, before that month's orders had filled. The glide then
traded to that exposure at the next month start. So the glide was one month behind: in the
first invested month it held 0% where the 12-month schedule held 8.3%.

**Root cause.** In `cashflow.py` the monthly exposure record was taken at the decision close
(`monthly_exp`), which is the state before the orders that the decision creates. The glide in
`exp4.py` used it as the target for the month that follows the fills, so it was matched to the
previous month's position.

**Reproduction.** Reviewer script, base run: H1b policy / benchmark mean exposure 90.87% /
89.21%, d_log +0.275; H3b 94.20% / 90.33%, d_log +0.254. Hand case (flat prices, no costs,
12 installments): schedule 8.33% in month 1, glide 0.0%; mean gap 8.33 points over the
first year. Calibration samples (`results_v2/corrections_emg.json`):

| Month | 1 | 2 | 3 |
|---|---|---|---|
| H1b v1 target (pre-trade close) | 0.0% | 8.38% | 16.76% |
| H1b v2 target (post-fill open) | 8.33% | 16.71% | 25.09% |
| H1b first close after the fills (reviewer's proxy) | 8.34% | 16.71% | 25.09% |
| H3b v1 target | 0.0% | 46.5% | 62.2% |
| H3b v2 target | 92.0% | 92.7% | 93.0% |

The v1 target was 1.66 points below the v2 target on average for H1b and 3.77 points for H3b.

**What the benchmark should match.** The policy's risky share as it stands once the month's
orders have filled. Orders are decided at a close and fill at the next open, so the matching
point is the open of the first session of the month, after fills, valued at the open. This is
causal: it uses only the calibration paths, which are generated with seeds that the
confirmation never uses (`seed × 31 + 1000 + batch`), and the glide never sees the evaluation
path. It is the same quantity as the reviewer's "first post-fill close" up to one session of
price movement (mean absolute difference 0.0004 points for H1b).

**Fix.** `cashflow.py` now also records `monthly_exp_post`, the risky share at the open after
that session's fills. `exp4.calibrate(..., basis="post_fill")` is the default and builds the
glide from it. `basis="pre_trade"` reproduces v1 exactly for audit; any other value raises.
The reviewer's numbers were not used anywhere in the code; the corrected numbers come from the
calibration.

**Remaining mismatch and its sources.** After the fix the mean exposures are:

| | Policy | Glide v1 | Glide v2 |
|---|---|---|---|
| H1b | 90.872% | 89.214% | 90.869% |
| H3b | 94.200% | 90.333% | 94.063% |

- H1b: 0.003 points, which is calibration noise.
- H3b: 0.14 points. The reserve policy trades at any close where a drawdown level fires, while
  the glide trades only at month starts, so within a month the policy's exposure drifts from
  the month-start value. The gap is about 0.03 points at month starts and grows to about 0.28
  points by month end. A glide that also rebalanced daily would remove it but would no longer
  be a simple passive benchmark; the gap is 3% of the margin and is reported, not removed.
- Across paths the reserve's exposure at a month start has an SD of 3.1 points (0.2 for H1b).
  A deterministic glide matches only the cross-path mean. The path-dependent part is exactly
  the timing that H1b and H3b are meant to measure, so it stays in the comparison.

**Regression coverage** (`tests/test_p4e4_corrections_v2.py`):
`test_glide_matches_flat_price_twelve_installment_schedule_every_session` (flat price, zero
cost, 12 installments: the v2 glide equals the schedule's exposure at every session; the v1
glide is 0 in month 1 and 8.33 points low),
`test_glide_matches_flat_price_with_costs_close_to_schedule`,
`test_calibrate_post_fill_matches_mean_exposure_on_random_paths` (post-fill gap < 0.3 points,
pre-trade gap > 1 point, bad basis raises).

**Note on the review script.** After the fix, the script's flat-price hand case still prints a
year-mean gap of 8.33 points. That line builds the glide from `monthly_exp`, the pre-trade
record, which is kept unchanged so that v1 can be reproduced. Built from `monthly_exp_post`,
the field that `calibrate` now uses, the same flat-price case gives a gap of 0.0 points. All of
the script's other checks agree with the corrected engine.

**Before and after** (log %, confirmation, same seeds; interval includes calibration SE):

| | v1 Δ | v1 interval | v2 Δ | v2 interval | Verdict v1 / v2 |
|---|---|---|---|---|---|
| H1b | +0.275 | [+0.240, +0.311] | +0.003 | [−0.002, +0.008] | Equivalent / Equivalent |
| H3b | +0.254 | [+0.220, +0.289] | +0.011 | [−0.023, +0.045] | Equivalent / Equivalent |

Exploration (`results_v2/explore_delay.json`, 12-month schedule against its glide, log %):

| Market | v1 | v2 |
|---|---|---|
| A1 positive premium, 1 / 5 / 10 years | +0.29 / +0.25 / +0.23 | −0.01 / 0.00 / 0.00 |
| A2 zero premium | −0.11 | 0.00 |
| A3 negative premium | −0.41 | +0.01 |
| T1 up trend / T2 down trend | +0.38 / −0.99 | +0.05 / +0.05 |
| MR2 fast reversion | +0.13 | −0.16 |
| C2 early crash, slow recovery | −3.04 | +0.04 |
| C4 sideways | −0.35 | −0.16 |

Standard errors are 0.005 to 0.016 in v2.

**Impact on conclusions.**

- Retracted: "a fixed-dollar schedule has a mild momentum tilt relative to the glide path that
  earns +0.25 to +0.28 in a rising market". That gain, its sign flip in A2 and A3 and the
  large values in T2 and C2 were the one-month lag: a glide that holds less stock one month
  later than the policy wins when prices fall and loses when they rise.
- Now: in IID markets the 12-month schedule and the 10% reserve have no measurable timing part
  (H1b +0.003 ± 0.002 SE; H3b +0.011 ± 0.011 SE). They are temporary de-risking and nothing
  else. In mean-reverting and sideways markets the schedule's timing part is slightly negative
  (−0.16), probably because the glide restores a fixed share after a fall, which buys more
  before a reversion than a fixed-dollar installment does. None of these is near the margin.
- Unchanged: H1a (schedule against investing now) and every other verdict.

Mechanism decomposition (`results_v2/mech_decomp.json`, supplementary seeds, log %):

| Case | Total | Exposure v1 → v2 | Timing v1 → v2 |
|---|---|---|---|
| D1 12-month schedule vs now, A1 5 y | −1.248 | −1.536 → −1.248 | +0.288 → −0.001 |
| D2 10% reserve vs on arrival, A1 10 y | −0.925 | −1.163 → −0.911 | +0.238 → −0.014 |
| D3 regime gate 60% vs on arrival, A7 10 y | +0.726 | −0.113 → −0.060 | +0.840 → +0.786 |
| D4 contributions-only vs monthly, M1 10 y | +0.119 | −0.091 → −0.000 | +0.210 → +0.119 |

With the order reversed (interest removed first) D1's timing is +0.003 in v2 against +0.457 in
v1, so the order dependence of the timing part has essentially gone. D3's information part
(+0.735, against the same rule with a coin-flip signal) does not use the glide and is unchanged.
Figures: `confirmation.png` and `information.png` were regenerated from `results_v2`; the other
figures use unchanged data and are identical.

## 2. Withdrawal execution (P0)

**Finding.** Ten $100 shares, no cash, a $50 withdrawal request, constant prices, zero spread.

- Case A (whole shares, no fees): the engine sold nothing and left the $50 unpaid for ever.
- Case B (fractional shares, $1 minimum fee): it paid $49, left $1 unpaid, and then sold $1 of
  stock every session to cover the $1, paying the $1 fee each time. After 252 sessions: $49
  paid, $1 unpaid, $301 of forced sales, $252 of commissions, account value $699.

**Root cause.** The forced sale was sized to the cash shortfall without the cost of the sale.
With whole shares, 0.5 of a share rounded down to 0. With a minimum fee, the fee took the whole
of a $1 sale, so each session's sale raised nothing and the shortfall never closed. Nothing
stopped a sale whose net proceeds were zero.

**Fix** (`cashflow.py`, withdrawal step):

- The amount to pay each session is the pending balance plus any new request.
- `_sale_qty` sizes a sale so that its net proceeds cover the gap: gross ≥ max(gap ÷ (1 −
  rate), gap + minimum fee), rounded up to a whole share where shares are whole.
- `_raise_cash` sells pro rata across the open assets first and then, for any remainder, from
  the largest holding (v2.1 changes the order and size for several assets: see the addendum).
  It skips assets that are closed and any sale whose net proceeds would be
  zero or less.
- Cash is never negative; an unpaid remainder stays pending and is paid from later
  contributions or sales; a request larger than the account sells everything once and waits
  for deposits.
- Actual payments are recorded with their session (`pay_j`), which section 3 uses.

**After the fix:** case A sells one share, pays $50 and keeps $50 of cash (account $950); case B
sells $51 of stock, pays $50 and $1 of commission (account $949); in both one sale, nothing
unpaid.

**Regression coverage:** `test_withdrawal_whole_shares_rounds_the_sale_up`,
`test_withdrawal_minimum_commission_is_part_of_the_sale`,
`test_withdrawal_proportional_and_minimum_costs_pay_in_full` (four cost settings),
`test_withdrawal_multi_asset_closed_asset_and_pending_across_sessions` (one asset closed; all
assets closed for three sessions, paid when they reopen),
`test_withdrawal_larger_than_account_then_contributions_pay_the_rest`,
`test_no_sale_when_net_proceeds_would_be_zero`, and a randomized property test
(`test_withdrawals_random_property`, 30 cases) checking that wealth is conserved to rounding,
cash and wealth stay non-negative, paid plus unpaid equals requests, and the number of
withdrawal sales is bounded so no repeated fee-only sales occur.

**Impact.** No confirmation hypothesis has withdrawals, so no verdict can move. Exploration
section 4 (scenario D with expense shocks) was rerun: every terminal-wealth result is unchanged
to two decimals (expense shocks are large relative to one share, so the rounding and fee loops
rarely bit there). TWR, MWR, NAV drawdown and purchase counts moved, MWR by up to 0.35 points.
In the cells with shocks and no emergency fund up to 85% of paths have a possibly non-unique IRR;
those are now excluded from the MWR means and counted instead.

## 3. TWR, MWR and accounting (P1)

**Findings.**

1. $1,000 invested, $500 withdrawn at the open, the rest gains 10% that day: the engine
   reported a TWR of 5% instead of 10%.
2. A cash-only account at 5% a year with a partly paid withdrawal reported an MWR of 3.80%.
3. IRRs flagged as possibly non-unique entered the reported means, though the accounting
   specification excludes them.

**Root causes.** (1) The withdrawal was paid at the open, but the TWR subperiod was split only
at the close, so the day's return was measured on the value before the payment. (2) The MWR
reconstructed payments by scaling each request by the share paid overall, and dated them at
the request, not at the payment. (3) The summary averaged every finite IRR whatever its status.

**Fix.**

- TWR links three factors per session: overnight (open ÷ previous close), the forced sale's
  cost at the open (value after the sale ÷ value before), and the day after the payment
  ((close − deposits) ÷ (value after the sale − payment)). A day whose base is effectively zero
  contributes a factor of 1. Deposits still arrive at the close and never count as return.
- MWR uses the actual payments and the sessions they were paid in (`pay_j`); the
  proportional-scaling proxy was removed.
- `CF.mwr_mean` averages status 0 only; status 1 (non-unique) and status 2 (undefined) are
  counted and reported but excluded. If no path is status 0 the mean is NaN, not a number.
- `ACCOUNTING_SPEC.md` (revision v2) states the formulas, the payment record and the
  difference between mark-to-market wealth (cash plus holdings at the close) and terminal
  liquidation wealth (cash plus holdings sold at the bid with commission, the primary measure).

**Regression coverage:** `test_twr_withdrawal_at_open_is_a_subperiod_break` (10% exactly),
`test_twr_unchanged_without_withdrawals_and_drain_loses_only_costs`,
`test_mwr_uses_actual_payments_and_their_dates` (5% exactly; a late payment still status 0),
`test_nonunique_irr_is_excluded_from_means`,
`test_mark_to_market_and_liquidation_differ_by_exit_costs_only`.

**Impact.** No confirmation path had a withdrawal or an undefined or non-unique IRR (status
counts 0 in all 18 cells, v1 and v2), so TWR, MWR and every verdict are unchanged there.

## 4. Income-risk attribution (P1)

**Finding.** The report said that job loss arriving in downturns makes a tactical reserve less
attractive, from an unpaired comparison of different income processes.

**Analysis.** Same market paths, same $1,000 additive floor inside the log, three income
arms (`results_v2/corrections_income.json`; SE across 1,000-path chunks, 8 chunks for H7's 8,000 paths):

| 10% reserve vs invest on arrival (A1, 10 y) | Δ log % | SE |
|---|---|---|
| Steady income | −0.784 | 0.025 |
| Job loss correlated with drawdowns (H7) | −0.762 | 0.026 |
| Same job-loss histories shuffled across paths | −0.780 | 0.024 |
| Correlated − steady | +0.022 | 0.002 |
| Interaction: correlated − shuffled | +0.019 | 0.004 |
| Shuffled − steady (lower total income alone) | +0.004 | 0.003 |

Without the floor the interaction is +0.019 as well. The shuffled arm keeps the same
unemployment months and total contributions (mean $111,846 against $121,000 for steady pay)
but breaks the link to the market path.

**Conclusion.** The interaction is real in this model and its sign is the opposite of the
claim: correlated job loss makes the reserve's loss slightly smaller. A likely reason is that
the policy that invests on arrival loses its contributions at the bottom, while the reserve
still has cash to deploy there. It is 0.02 log points against a 0.5 margin, so economically negligible. The
supported statement is that a reserve loses about the same with or without correlated job
loss. The earlier "−0.98 against −0.84" exploration contrast compared different random income
draws and is withdrawn.

## 5. Rebalancing attribution (P1)

**Finding.** The report credited contribution-led rebalancing's savings to the way new cash is
allocated. The comparison changed the selling rule and the allocation rule at once.

**Analysis.** Five arms on the same path seeds (`results_v2/corrections_rebal.json`):
monthly calendar rebalancing with proportional purchases (the H6 benchmark); never sell with
proportional or water-fill purchases (water-fill sends cash to the most underweight assets
first); a 5-point band, contributions first, with proportional or water-fill purchases.

Denominators: "capital" is the starting holdings plus all later deposits (H6a $120,000 +
$120,000; H6b $1,200,000 + $120,000). Sold, realised gain and trading cost are 10-year totals
divided by capital. TE is the ex-ante tracking error: at each close, d is the gap between
actual and target weights and Σ the true annual covariance of the simulated assets; TE is the
average over sessions of sqrt(d'Σd), annualised (it is not the realised SD of active returns).
Max drift is the largest absolute weight gap in points. The starting holdings are
at target; drift comes from returns.

H6a ($120k start, $1k a month, 10 years):

| Arm | Mean liquidation $ | Cost, bp of capital | Sold / capital | Realised gain / capital | TE | Max drift |
|---|---|---|---|---|---|---|
| Monthly, proportional | 359,971 | 14.5 | 1.067 | 0.193 | 0.13% | 2.9 |
| Never sell, proportional | 364,403 | 2.7 | 0 | 0 | 1.20% | 12.9 |
| Never sell, water-fill (H6a policy) | 361,089 | 2.7 | 0 | 0 | 0.54% | 7.6 |
| Band, proportional | 360,497 | 5.6 | 0.261 | 0.087 | 0.47% | 6.4 |
| Band, water-fill | 360,354 | 3.9 | 0.113 | 0.047 | 0.38% | 5.8 |

H6b ($1.2M start, $1k a month):

| Arm | Mean liquidation $ | Cost, bp of capital | Sold / capital | Realised gain / capital | TE | Max drift |
|---|---|---|---|---|---|---|
| Monthly, proportional | 2,172,079 | 18.8 | 1.654 | 0.287 | 0.13% | 2.9 |
| Never sell, proportional | 2,202,411 | 0.5 | 0 | 0 | 1.35% | 14.3 |
| Never sell, water-fill | 2,197,387 | 0.5 | 0 | 0 | 1.18% | 12.8 |
| Band, proportional | 2,176,693 | 4.6 | 0.376 | 0.125 | 0.46% | 6.3 |
| Band, water-fill (H6b policy) | 2,176,487 | 4.2 | 0.335 | 0.117 | 0.45% | 6.2 |

Paired differences (log %, SE across the four 1,000-path chunks, as stored in
`corrections_rebal.json`): H6a never-sell water-fill vs never-sell proportional −0.40
(0.01); never-sell proportional vs monthly +0.54 (0.03). H6b band water-fill vs band
proportional −0.01 (0.01); band proportional vs monthly +0.14 (0.02). Two of these SEs were
misstated before v2.2 (0.05 and 0.02); section 6 of the v2.2 addendum gives both SE methods.

**Conclusion.**

- The cost, sale and realised-gain savings come from the selling rule. In H6b the band alone
  removes 14.2 of the 14.6 bp of cost saved and almost all of the reduction in selling;
  water-fill adds 0.4 bp and 0.04 of capital less sold. In H6a every dollar of saving comes
  from not selling; water-fill does not change cost.
- Water-fill's job is tracking. With no selling it halves tracking error at $120k (1.20% to
  0.54%) and cuts maximum drift from 12.9 to 7.6 points. At $1.2M, where $1k a month is 1% of
  wealth a year, it barely helps (1.35% to 1.18%).
- The terminal-wealth differences are drift, not skill: letting winners grow without selling
  holds more of the assets that rose. Water-fill gives up that drift (−0.40 at $120k) because
  it keeps the mix nearer target. Cost savings are worth about 0.08 log points of wealth.

## 6. Signal quality and H8d causality (P1)

**Signal accuracy** (`results_v2/corrections_signals.json`). The regime signal's stated
accuracy is per session and its errors are independent. The policy smooths it over 21
sessions. Regimes are very persistent: bull mean 500 sessions, bear 190, about 7 switches in
10 years, bull 72% of the time.

| | Raw daily accuracy | 21-session smoothed accuracy | Always-bull accuracy |
|---|---|---|---|
| H8b | 60.0% | 85.6% | 72.3% |
| H8c | 55.0% | 70.5% | 72.8% |

So H8b's signal identifies the current regime correctly 86% of the time after smoothing, well
above the 72% of always guessing "bull"; H8c's is below that base rate. "60% accuracy" is the
input to this synthetic design, not a threshold for real trading forecasts: with less
persistent regimes or correlated errors the same raw accuracy is worth much less (exploration
section 6: about half as much with error persistence 0.9).

**H8d noise scale.** The valuation signal's noise was scaled by the realised SD of the value
deviation over each whole simulated path, so a change to future prices changed past signals.
The reviewer found 1,062 of 10,100 past gate decisions changed by a future-only perturbation.
v2 scales the noise by the stationary SD implied by the generating model (0.10 for MR1,
`exp4.value_noise_scale`), which is known before the path starts; an environment without a
positive, finite stationary SD raises an error.

**Regression coverage:** `test_valuation_signal_noise_scale_is_ex_ante_and_causal` (future
perturbation leaves every earlier signal identical),
`test_regime_signal_raw_accuracy_is_the_stated_accuracy`.

**Before and after:** H8d +0.16635 → +0.16622 log %, interval [+0.157, +0.176], Equivalent
both times. 0.08% of decisions changed sign between v1 and v2. Exploration `info` value cells
moved by at most 0.004 log %.

## 7. Impact on conclusions

- **Unchanged**: every frozen verdict; invest available capital when it arrives; waiting for
  dips, tactical reserves and accelerated buying lose without validated information;
  contribution-led rebalancing costs nothing in terminal wealth.
- **Corrected**: schedules and reserves have no timing part in IID markets, not a small
  positive one. The "momentum tilt" explanation is retracted.
- **Corrected**: correlated job loss does not make a reserve worse; the effect is negligible
  and of the opposite sign.
- **Corrected**: contribution-led rebalancing saves costs and taxable sales through its selling
  rule (sell only outside a band, contributions first); routing new cash to underweight assets
  is what keeps tracking error down.
- **Clarified**: the regime-signal threshold is about 86% smoothed regime accuracy in a very
  persistent synthetic regime model, not a general 60% rule.
- At a 0.25% margin H1b and H3b are now Equivalent rather than Inconclusive
  (`results_v2/mech_margin.json`).

## 8. Remaining limitations

- The glide matches the policy's mean exposure at month starts. H3b keeps a 0.14-point
  within-month gap, and the glide cannot match the cross-path spread of exposure.
- Forced sales for withdrawals follow a fixed rule (largest holding first, pro rata only when
  one holding cannot cover the need or splitting is free); they do not use target weights or
  tax lots, and settlement is same-day.
- Exploration scenario D is the only place withdrawals occur. The corrected engine has been
  tested on them but no frozen hypothesis covers them.
- The regime and valuation signals are stylised; their accuracy numbers do not transfer to
  real forecasts.
- The decomposition in `MECHANISM_SENSITIVITY.md` still depends on the order of its steps for
  the exposure and interest parts; the timing part no longer does.

## Reproduction

From the repository root:

```
uv run python scripts/p4e4_confirm.py
uv run python scripts/p4e4_explore.py all
uv run python scripts/p4e4_mechanism.py all
uv run python scripts/p4e4_mechanism.py margin
uv run python scripts/p4e4_corrections_v2.py
uv run python scripts/p4e4_math_check.py
uv run python scripts/p4e4_figures.py
uv run pytest tests/test_p4e4_corrections_v2.py
```

The scripts write to `docs/phase4/exp4/results_v2/` (set `P4E4_RESULTS` to write elsewhere).

## Addendum v2.1 (2026-12-29): multi-asset withdrawal sale size

**Finding (coordinator review of 38756f1).** The v2 fix still sized a pro rata slice in every
asset from the original need, and rounded each slice up separately. Four holdings of $1,000
($100 shares), no cash, $50 requested, constant prices, zero spread:

| Case | v2 | v2.1 |
|---|---|---|
| Whole shares, no fee | 4 shares sold ($400), 4 sales | 1 share ($100), 1 sale |
| Fractional, $1 minimum | $54 sold, 4 sales, $4 of fees | $51 sold, 1 sale, $1 |
| Whole shares, $1 minimum | 4 shares, $4 of fees | 1 share, $1 |
| Fractional, $1 minimum, twelve monthly $50 requests | 48 sales, $48 of fees | 12 sales, $12 |
| Whole shares, no fee, $3,000 requested | $3,200 sold | $3,000 sold, pro rata |

All five were reproduced before the change. Every v2 case paid in full and conserved wealth;
the defect was excess selling and fees, not lost money.

**Root cause.** Pass 1 of `_raise_cash` split the need over every tradable holding with no
regard to the minimum fee or the share size, and did not recompute the shortfall between
sales, so rounding up in each asset added up.

**Fix** (`cashflow._raise_cash`). Holdings are taken largest first by market value at the open.
The need is spread pro rata over the `k` largest, with `k` the larger of the fewest holdings
that cover it and the number of slices of at least `G_min` it can be cut into (`G_min` = minimum
fee ÷ commission rate, unbounded with a minimum fee and no rate, zero with no minimum fee, and
with whole shares at least the largest share price held). The shortfall is recomputed before
each sale and selling stops once it is covered. The remainder pass, the closed-asset handling,
the no-zero-proceeds rule and the drain behaviour are unchanged. Trade-off: fees and rounding
first, mix second. A need one holding can cover is one sale from the largest holding; a larger
need, or one where splitting costs nothing, is spread pro rata. `ACCOUNTING_SPEC.md` section 2
states the rule and the trade-off. With one asset the rule is the v2 rule.

**Regression coverage** (`tests/test_p4e4_corrections_v2.py`, seven new tests, eleven cases):
`test_small_withdrawal_from_four_assets_is_one_sale` (the three cost settings above),
`test_small_withdrawal_sells_the_largest_holding`,
`test_twelve_monthly_withdrawals_four_assets_pay_one_fee_each`,
`test_fee_free_fractional_withdrawal_keeps_the_mix`,
`test_large_withdrawal_is_pro_rata_and_stops_once_covered` (three cost settings),
`test_withdrawal_sizing_unchanged_with_one_asset`, and a 300-case randomized check that the need
is met, no holding is sold twice in one payment, and a need the largest holding covers alone is
one sale when a minimum fee applies. The earlier withdrawal tests, the 30-case property test
and the single-asset, closed-asset and full-drain cases pass unchanged.

**Impact: none on results.** Withdrawals come only from the income model's expense shocks
(`env4.uncertain_income`: a withdrawal arises only when a shock exceeds the emergency fund and
that month's pay). Confirmation H7 has no shocks, so none of its paths has a withdrawal; no
other hypothesis has withdrawals. The exploration income cells run on single-asset markets
(A1, A7, C2, MR1). A check ran H7 and the four no-emergency-fund shock cells (the ones with the
most withdrawals, about 5,700 to 5,800 paying paths each over all policies) on 600 paths with
the v2 and v2.1 code: every per-path field was identical bit for bit. So no confirmation or
exploration result was rerun, and `results_v2/` is unchanged.

Also fixed: "none showed a advantage" in `RECOMMENDATION_MEMO.md` now reads "an advantage".

Full suite after v2.1: 1,414 passed (1,403 before, plus the eleven new cases); ruff clean.

## Addendum v2.2 (2026-12-29): final targeted corrections (review of 1e401db)

The reviewer's diagnostic `review_phase4_experiment4_v21.py` was run unmodified on 1e401db
before any change. Seven checks failed; all pass on v2.2 (the script exits 0 with an empty
failed-check list).

### 1. Multi-asset withdrawals near full liquidation

**Finding.** v2.1 measured each holding's capacity by market value at the open, so the spread
and the commission were missing from it, and it re-entered pass 2 on holdings already sold.
Cases from the review (constant prices, no cash):

| Case | Capacity after costs | v2.1 | v2.2 |
|---|---|---|---|
| $500 and $50 holdings ($10, $5 shares), $1 fee, $548 requested (exactly the full net value) | 548.00 | paid 547.18, 0.82 left pending | paid in full, 2 sales |
| Same, $547 requested | 548.00 | paid, 3 sales (one asset sold twice) | paid, 2 sales, $1 left as cash |
| $1,000 and $100 at $5, $5 fee, $1,089 requested, fractional and whole shares | 1,090.00 | 4.00 left pending | paid in full, 2 sales |
| $1,000 and $1,000 at $100, $5 fee, 10 bp commission, 3 bp half spread, $994.50 requested, fractional and whole | 994.70 in one holding | 2 sales, 2 fees | 1 sale, 1 fee |
| Grid: $538.00 to $548.00 by $0.01 on the first case (1,001 requests) | 548.00 | 100 partly unpaid, 879 with three sales | 0 unpaid, none above two sales |

**Root cause.** Coverage used `shares x open`, not proceeds after the half spread and
max(proportional commission, minimum commission); a holding left with a remainder below the
minimum fee could not be sold profitably and was stranded; pass 2 could sell an asset again.

**Fix** (`cashflow._raise_cash`, `cashflow._net_value`). Capacity is net liquidation value
(NLV), with the spread and the larger commission. Holdings are ranked and the need is split in
proportion to NLV; `k` uses the NLV cumulative sum. Each asset is sold at most once per session;
a remainder worth no more than its own minimum commission at the bid (fractional: also 0.1% of
the holding or less) is sold with the holding. Pass 2 covers only holdings not yet sold. A
request no larger than the total NLV is paid in full that session; a larger one sells everything
and pays exactly the total NLV. Trade-off: to avoid a stranded sliver, a request just below
full liquidation sells the whole account and keeps the few dollars left as cash. Cash stays
non-negative, wealth is conserved to rounding and whole shares stay whole (checked in the
tests). `ACCOUNTING_SPEC.md` section 2 states the rule.

### 2. Turnover and forced sales

`turnover` always excluded the forced sales that pay withdrawals; the definition did not say so.
It is now stated, and forced sales are reported on the same scale as `turnover_forced` (forced
notional / mean wealth per year; all trading = the sum). Commission and spread totals include
every trade. The computation of `turnover` is unchanged, so no reported turnover moved.

### 3. Starting holdings in whole-share mode

v2.1 carried a fractional starting holding into a whole-share account ($1,050 at $100 became
10.5 shares). v2.2 holds `floor` whole shares and the remainder as cash ("cash in lieu", reported
as `holdings0_cash`); starting weights must be non-negative and sum to 1. No confirmation or
exploration cell starts with holdings in whole-share mode (H6a and H6b use fractional shares;
H9 and the small-account cells start from zero), so no result changes.

### 4. H7 chunk count

Section 4 said the income SEs used 16 chunks. H7 has 8,000 paths in 1,000-path chunks, so 8.
The table values were already computed on 8 chunks and are unchanged.

### 5. Tracking-error definition

Section 5 called TE "the time-series SD of the active return". The reported TE (`te_cov`) is the
ex-ante tracking error: at each close, `d` is the gap between actual and target weights and `Σ`
the true annual covariance of the simulated assets; TE is the average over sessions of
`sqrt(d'Σd)`. Section 5 and `ACCOUNTING_SPEC.md` now say this. The numbers are unchanged.

### 6. H6 standard errors

Two paired SEs in section 5 did not match `corrections_rebal.json`: H6a never-sell water-fill
vs never-sell proportional was written 0.05 (stored 0.013) and H6b band water-fill vs band
proportional 0.02 (stored 0.012). Section 5 now quotes the stored values. The stored SEs are
between-chunk: the SD of the four 1,000-path chunk means divided by 2, with 3 degrees of
freedom, so the SE estimate is itself imprecise. The frozen confirmation uses path-level SEs
(`exp4.paired`). `scripts/p4e4_se_check.py` reruns the same arms on the same seeds and stores
both in `results_v2/se_check_h6.json` (the means and chunk SEs reproduce the stored file
exactly):

| Paired difference (log points x 100) | Mean | SE, 4 chunks | SE, 4,000 paths |
|---|---|---|---|
| H6a never-sell water-fill vs never-sell proportional | −0.405 | 0.013 | 0.047 |
| H6a never-sell proportional vs monthly | +0.541 | 0.033 | 0.069 |
| H6a band proportional vs monthly | +0.086 | 0.002 | 0.021 |
| H6a never-sell water-fill vs monthly (the H6a policy) | +0.136 | 0.024 | 0.032 |
| H6b band water-fill vs band proportional | −0.012 | 0.012 | 0.018 |
| H6b band proportional vs monthly | +0.143 | 0.023 | 0.024 |
| H6b band water-fill vs monthly (the H6b policy) | +0.131 | 0.024 | 0.024 |

The path-level SEs are the better estimate and are larger where the chunk SE rested on chance
agreement between four chunks. No conclusion changes: the water-fill drift cost at $120k is
8.5 path SEs from zero, the band effect is 4 path SEs, and the H6b allocation effect is within
one SE of zero either way. The H6a and H6b policy rows match the confirmation's path-level SEs
(0.032 and 0.024: the half-widths of the H6a and H6b intervals in `CONFIRMATION_RESULTS.md`,
0.096 and 0.072, divided by z = 2.991).

### 7. Impact on results

Withdrawals arise only in the exploration income cells with expense shocks (single-asset
markets A1, A7, C2, MR1). With one asset the v2.2 sale is the v2 sale. All eight shock cells were
rerun with v2.2 (`P4E4_RESULTS` set to a scratch folder, 2,000 paths each); every value stored in
`results_v2/explore_income.json` is identical to its six reported decimals. Per path, a few
values differ from v2 by floating-point rounding only (at most about 4e-11 dollars on wealth of
about $100k). The rerun is saved beside the original as `results_v2/explore_income_v22.json`,
which adds the `turnover_forced` column; the original file is untouched. H7 (no shocks) and the
other hypotheses have no withdrawals. The frozen protocol, the 18 confirmation verdicts and
every v1 and v2 result are unchanged.

### 8. Regression coverage

`tests/test_p4e4_corrections_v22.py` (20 tests): the six review cases, the 1,001-request
boundary grid, the coverage arithmetic with spread and the larger commission, an infeasible
request (pays exactly the total NLV, rest pending), 1,600 randomized near-liquidation cases
across four seeds (one to five assets, prices $1 to $500, half spreads 0 to 30 bp per asset,
commission 0 to 25 bp, minimum fee $0 to $10, fractional and whole shares; needs just inside,
at and above the boundary), checking full payment when feasible, exactly the NLV when not,
at most one sale per asset, no remainder at or below the minimum fee, cash non-negative,
conservation and whole shares), the single-asset sale size, `turnover_forced`, whole-share
starting holdings, and starting-weight validation. The v2 and v2.1 tests pass unchanged.

Full suite after v2.2: 1,434 passed (1,414 + 20); ruff clean.
