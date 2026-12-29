# Experiment 4 failure modes and limitations

This file lists where each recommendation can fail, what the experiment cannot show, and the
defects found along the way. It is written for someone deciding how far to trust
`RECOMMENDATION_MEMO.md`.

## 1. Where the recommended defaults can fail

| Recommendation | Fails when | Size of the failure in this experiment |
|---|---|---|
| Invest available capital on arrival | The expected excess return over the next months is zero or negative (A2, A3, C1, C4, T2), or a crash arrives early | A2: a 12-month schedule gains +1.2 log points over 5 years; C1 (35% crash early): waiting for a dip wins. On any single path the lump sum trails a 12-month schedule 44% of the time in A1 and in the worst 5% of paths it trails by 14 log points or more. |
| Up to 3 months of scheduling is harmless | The schedule is stretched (6-24 months) or repeated for every contribution | 12 months costs 1.2, 24 months 2.6 log points; batching every contribution for 3 months costs about 0.3 a year of accumulation, every year. |
| No tactical reserve | Returns are predictable (fast mean reversion, observable regimes) and the reserve is driven by a signal with tested skill | MR2: a 10% reserve gains +0.27 to +0.30 for a new saver; the value gate +1.06. Both fade as wealth grows. |
| Rebalance with contributions first | Contributions become small relative to wealth (below about 5-10% a year) or the target changes abruptly | Tracking error rises from 0.13% (monthly) to 0.5% and the most overweight asset cannot be brought back without a sale. Contributions-first with a band fixes this at under one sale a year. |
| Route small contributions to the most underweight asset | Fees are proportional only and whole shares are not a constraint | The gain is mostly whole-share residual cash and minimum fees: with fractional shares and no minimum fee it is close to zero. |

## 2. What the experiment cannot show

- **Synthetic markets only.** Every environment is a model. The premium (5% excess in A1), the
  volatility (18%) and the crash shapes are chosen, not estimated. The direction of the main
  results follows from the identity in `MATH_FOUNDATIONS.md` section 2 and does not depend on
  these values, but the sizes do: the cost of delay scales with the premium, the win rate with
  the Sharpe ratio.
- **No historical validation.** Historical lump-sum versus DCA studies (Vanguard 2012 and 2023,
  Morningstar) exist and agree on direction; this experiment did not re-run them and did not fit
  anything to history.
- **One investor, no taxes, no labour-supply response.** Realised gains are reported as a
  diagnostic only. A taxable investor with large embedded gains would value contribution-led
  rebalancing more than this experiment's cost measure shows. Income is exogenous; the investor
  does not work more after losses.
- **Utility is reported, not optimised.** Certainty equivalents at relative risk aversion 3 and 6
  are shown as secondary measures. At risk aversion 6 every lower-exposure policy looks better,
  because the 100% equity target is above the Merton share (`MATH_FOUNDATIONS.md` section 5).
  That says the target is wrong for such an investor, not that the deployment rule is good.
- **Behaviour is not modelled.** Regret, abandoning a plan after a loss and the comfort of a
  schedule are discussed from the literature (`LITERATURE_REVIEW.md` section 7). The experiment
  measures how often and by how much each rule trails the alternative, which is the raw material
  of regret, but not whether a real person would stick with the plan.
- **Signal designs are stylised.** The regime signal (independent daily errors with a stated
  accuracy, optionally persistent) and the noisy valuation estimate are constructed. Real signals
  have unknown accuracy, decay and correlated errors. The thresholds in section 6 of
  `EXPLORATION_RESULTS.md` and H8 are thresholds for these designs only.
- **The exposure-matched glide is an approximation.** It matches the cross-path mean share of
  wealth at risk after each month's fills, not each path's dollar exposure, and it rebalances
  monthly while schedules never sell (`MATH_FOUNDATIONS.md` section 6). Revision v2 removed a
  one-month lag in the glide that had produced v1's apparent timing gains of +0.25 to +0.28 in
  H1b and H3b; with it removed they are +0.003 and +0.011, both intervals containing zero. A
  within-month exposure gap of up to 0.14 points remains for the reserve (H3b), because the
  reserve deploys on drawdown days that a month-level glide cannot follow
  (`CORRECTIONS_V2.md` section 1). In the multi-asset case the glide matches only total risky
  exposure, so X − EMG there is an allocation difference, not timing.
- **Decomposition depends on order.** Removing cash interest before or after splitting exposure
  from timing changes the two parts by up to 1 point (`MECHANISM_SENSITIVITY.md` section 1). Signs
  and rankings do not change.
- **Win rates are fragile.** The probability that the lump sum beats a schedule (55.6% in A1 over
  5 years) depends on the assumed Sharpe ratio and says nothing about the size of the gap. The
  expected-wealth and log-wealth differences are the robust numbers.

## 3. Statistical limits

- The margin δ = 0.5% of terminal wealth was chosen before confirmation (`PROTOCOL.md` section
  3). At δ = 0.25% two Equivalent verdicts become Inconclusive (four in v1, before the glide fix) and two become Better; at δ = 1%
  four Worse verdicts become Equivalent (`CONFIRMATION_RESULTS.md` section 6). The conclusions on
  dip waiting, long schedules and large reserves hold at every margin tried; those on a 10%
  reserve hold up to about 0.75%.
- Seven Equivalent verdicts have intervals that exclude zero. They are real, small effects in this
  model, reported with their sign. "Equivalent" means "smaller than the margin", not "zero".
- H9's result (Equivalent) was not one of the outcomes the frozen decision rule named. The reading
  in `CONFIRMATION_RESULTS.md` section 4 was written after the result was seen and is labelled so.
- Exploration and confirmation used disjoint seeds; mechanism studies used a third set. All
  environments and policies were fixed before confirmation; no confirmation result was used to
  choose a policy.

## 4. Defects found and fixed

| Defect | Where | Effect | Fix and test |
|---|---|---|---|
| TWR collapsed when a withdrawal drained the account | cash-flow engine | Scenario D cells showed a TWR of −2% to −9% a year in a +5% market | Flows treated as end-of-session for the unit value; `test_full_drain_by_withdrawal_is_not_a_total_loss` |
| Log of zero wealth replaced by ln(1e-9) | analysis | One drained path dominated a 2,000-path mean (+1.57 instead of a trimmed +0.24) | Stated floor of one month's contribution in scenario D only; drained-path share reported; the pre-fix result is kept as `results/explore_income_before_floor_fix.json` |
| Mechanism margin reader keyed on the wrong field | mechanism script | Would have reported no verdict change at any margin | Fixed before `mech_margin.json` was written |

None of these touched the confirmation: the engine fix was made during exploration, before the
protocol was frozen, and confirmation H7 used the stated floor from the start. No defect was
found in the confirmation code.

## 4b. Defects found by the independent review of 897ea36 (revision v2)

| Defect | Where | Effect | Fix and regression test |
|---|---|---|---|
| Exposure-matched glide calibrated on exposure before the month's fills and applied a month later | `exp4.calibrate` | H1b +0.275 and H3b +0.254 were lag artefacts; now +0.003 and +0.011 | Calibrate on post-fill exposure (`basis="post_fill"`); `test_glide_matches_flat_price_twelve_installment_schedule_every_session` and two more |
| Withdrawals with whole shares sold nothing; with a minimum fee, $1 sales repeated every session and paid $252 of fees | `cashflow` withdrawal step | Scenario D accounts: unpaid withdrawals, fee leakage | Sales sized to cover their own fees, whole shares rounded up, no sale with zero net proceeds, pending balance carried; eight withdrawal tests including a randomized property test |
| A small withdrawal from several holdings sold a rounded slice of each and paid one minimum fee per holding (v2.1) | `cashflow` withdrawal step | Four $1,000 holdings, $50 needed: 4 shares sold or $4 of fees; no result affected (every withdrawal cell holds one asset) | Largest holding first, as few sales as the costs justify, shortfall recomputed before each sale; seven tests (eleven cases) including a 300-case randomized check |
| Coverage counted market value, not proceeds after spread and the larger commission; one asset could be sold twice; slivers below the minimum fee were left (v2.2) | `cashflow` withdrawal step | Feasible requests near full liquidation left up to the minimum fee unpaid (100 of 1,001 grid needs), or used three sales (879 of 1,001); no result affected | Capacity on net liquidation value, each asset sold at most once per session, a remainder at or below the minimum fee is sold with the holding; review cases, a 1,001-need grid and 1,600 randomized near-liquidation cases with mixed prices, spreads and commissions (`test_p4e4_corrections_v22.py`) |
| Turnover did not say that forced sales are excluded; fractional starting holdings were carried into whole-share accounts (v2.2) | `cashflow` metrics, start | Clarity only; no cell starts with holdings in whole shares | `turnover_forced` reported separately; whole shares at the start with cash in lieu, starting weights validated; four tests |
| TWR counted a withdrawal at the open as a loss of the day; MWR reconstructed payments by scaling requests; non-unique IRRs in means | `cashflow` metrics | TWR 5% instead of 10%; cash-only MWR 3.80% instead of 5% | Subperiod break at the open, actual payments and dates, status-0 IRRs only; three tests |
| Income-risk claim from an unpaired comparison | analysis | Claim's sign was wrong; effect 0.02 points | Paired three-arm check; claim withdrawn |
| Rebalancing savings credited to contribution allocation | analysis | Savings come from the selling rule | Matched five-arm controls |
| H8d noise scaled by each path's whole-horizon SD | `exp4` valuation signal | Future prices changed past signals (1,062 of 10,100 decisions) | Stationary SD known ex ante; future-perturbation causality test |

Old and new numbers are side by side in `CORRECTIONS_V2.md`. No frozen verdict changed.

## 5. Open questions this experiment leaves

- How large is the premium an individual should plan with? The cost of every delay rule scales
  with it. This is a financial assumption for Brian, not a research result.
- Does any real, observable signal identify the regime about as well as the synthetic 60% daily
  signal does after smoothing (86% against a 72% base rate, in regimes lasting hundreds of
  sessions), or give a valuation estimate with error well below the deviation's own SD? The 60%
  figure is an input of this design, not a threshold for real forecasts. Experiment 3 and the
  Experiment 3 power analysis suggest that detecting such predictability from ten years of data
  is hard.
- How much is contribution-led rebalancing worth after taxes? That needs the deferred tax engine.
