# Experiment 4 final report: capital deployment, dollar-cost averaging and cash-flow-aware portfolio management

Phase 4, Experiment 4 (P4.4). Synthetic simulation and literature review only; no historical
market data was used or fitted. Branch `research/phase4-dynamic-trading`.

**Revision v2 (correction round on commit 897ea36, `CORRECTIONS_V2.md`).** Two P0 defects (a
one-month lag in the exposure-matched glide; withdrawals that were left unpaid or paid in
repeated fee-only sales) and four P1 issues (TWR and MWR with withdrawals, income-risk
attribution, rebalancing attribution, signal accuracy and an ex-post noise scale in H8d) were
fixed. Every affected result was re-run with the same seeds. All 18 frozen verdicts are
unchanged. Changed conclusions: schedules and reserves have no timing part at all (not a small
positive one); correlated job loss does not make a reserve worse; rebalancing savings come from
the selling rule, tracking from where new cash goes. Original results stay in `results/`,
corrected ones are in `results_v2/`.

## 1. Summary

1. **Without predictive information, invest available capital when it arrives.** Spreading
   $100,000 over 12 months cost 1.2 log points of terminal wealth after 5 years in a market with a
   5% premium (H1a, confirmed Worse); waiting for a 10% dip cost 8.3 (H2a). A 3-month schedule is
   within the 0.5% margin (H1c, Equivalent) and is an acceptable comfort choice.
2. **A schedule is temporary de-risking, not timing.** Against a benchmark holding the same
   exposure month by month, the 12-month schedule and a 10% reserve differ by +0.003 and +0.011,
   both intervals containing zero (H1b, H3b; v1 reported +0.25 to +0.28 from a lagged benchmark).
   Their whole effect, good or bad, is the exposure they do not hold.
3. **Tactical cash costs money in accumulation.** A 10% or 30% reserve funded from contributions
   was Worse for a monthly saver, with mixed capital and with job loss arriving in downturns (H3a,
   H4, H5, H7). Job loss that coincides with downturns changes the reserve's cost by only 0.02
   log points. Even fast mean reversion did not make a 10% reserve pay by the margin (H3c).
4. **Conditional deployment needs real information.** A zero-skill signal gate is Equivalent to
   investing on arrival (H8a); a regime signal of 60% daily accuracy with independent errors is
   Better (+0.68, H8b); 55% is not enough (H8c); a valuation estimate with error equal to the
   deviation's spread is not enough (H8d). In this model's very persistent regimes, 60% daily
   accuracy smoothed over a month identifies the regime 86% of the time; 55% gives 71%, below
   the 72% of always guessing "bull". These are properties of the synthetic design, not a
   threshold for real forecasts.
5. **Contributions should do the rebalancing.** Contribution-led rebalancing matched monthly
   calendar rebalancing in terminal wealth (H6a, H6b Equivalent). With contributions large enough it
   needed no sales and realised no gain (H6a); where some selling remained it sold about 80% less and
   realised about 60% less gain (H6b). Trading cost was about 80% lower in both, at a tracking error of 0.45 to
   0.54% instead of 0.13%. The savings come from the selling rule (no sales, or sales only outside
   a band); sending new cash to the most underweight asset is what keeps tracking error low.
6. **Small accounts gain from execution, not timing.** With whole shares and a $1 minimum fee,
   putting each $250 contribution into the most underweight of four assets gained +0.46 (H9),
   confirmed positive but below the margin; the gain is saved fees and less idle cash.

17 of the 18 frozen hypotheses came out as predicted. H9 was Equivalent where Better or
Inconclusive was expected.

## 2. What was done

| Stage | Output |
|---|---|
| Literature review (before any simulation) | `LITERATURE_REVIEW.md`: about 30 linked sources, each labelled theory, empirical, practitioner or hypothesis; expectations E1 to E4 stated in advance |
| Mathematics | `MATH_FOUNDATIONS.md`: a self-financing account with external flows; answers to Part 3 Q1 to Q10; hand-checkable examples H1 to H7 verified against the engine (`results/math_checks.json`) |
| Accounting | `ACCOUNTING_SPEC.md`: the household account as boundary; terminal liquidation wealth, contributions, net gains, TWR, MWR (undefined and non-unique IRRs flagged), unitised drawdown, exposure-matched glide, decomposition |
| Taxonomy | `TAXONOMY.md`: 4A to 4E policy families with each conditional rule's eligibility, amount, carry-forward, replenishment and behaviour at target; single-asset and multi-asset environments; scenarios A to D |
| Engine | `src/pts/portfolio/position/cashflow.py` (household account with external flows, reusing the Experiment 3 execution model: whole or fractional shares, minimum fees, spreads, next-open fills), `env4.py`, `policies4.py`, `exp4.py`; 35 test functions in `tests/test_p4e4_cashflow.py` and `tests/test_p4e4_analytics.py` |
| Exploration | `EXPLORATION_RESULTS.md`, `results_v2/explore_*.json` (seeds 41xxxx; v1 in `results/`) |
| Frozen protocol | `PROTOCOL.md` and `protocol.json` (commit 82ef882, before any confirmation run) |
| Confirmation | `CONFIRMATION_RESULTS.md`, `results_v2/confirm.json` (seeds 44xxxx, 4,000 to 16,000 paths per hypothesis; v1 in `results/`) |
| Mechanism and sensitivity | `MECHANISM_SENSITIVITY.md`, `results_v2/mech_*.json` (seeds 45xxxx, supplementary; v1 in `results/`) |
| Corrections v2 | `CORRECTIONS_V2.md`, `results_v2/corrections_*.json`, `scripts/p4e4_corrections_v2.py`, `tests/test_p4e4_corrections_v2.py` |
| Interpretation | `DECISION_FRAMEWORK.md`, `FAILURE_MODES.md`, `RECOMMENDATION_MEMO.md`, figures in `figures/` |

**Estimand and margin.** The primary estimand is the mean paired log ratio of terminal household
wealth, ln(W_X / W_B), on identical price paths and identical cash flows. It is the expected
growth-rate difference over the horizon, which penalises losses more than expected wealth does and
does not reward pure leverage. The margin δ = 0.5% of terminal wealth was chosen from the sizes a
person would act on (over 5 years, about 0.1 point a year of extra cost, roughly the gap between a
cheap and an ordinary index fund, and close to the cost of delaying a lump sum by one month;
`PROTOCOL.md` section 3), not carried over from Experiment 3's 0.25 pp a year, which was a growth-rate margin for
trading rules. Verdicts use simultaneous intervals over 18 hypotheses (z = 2.99). Expected wealth,
medians, lower quantiles, expected shortfall, certainty equivalents, TWR, MWR, drawdown, exposure,
costs, sales and realised gains are reported as secondary measures.

## 3. Answers to the eight research questions (Part 6)

### Q1. Should available capital be invested immediately?

Yes, when nothing predicts returns. In A1 (5% premium, 18% volatility) over 5 years:

| Deployment | d_log vs now | Mean wealth vs now (% of invest-now mean) | P(trails now) | 5% quantile change | Mean NAV drawdown |
|---|---|---|---|---|---|
| 3 months | −0.2 | −0.4% | 0.52 | +1.0 | −0.2 pt |
| 12 months | −1.2 (H1a) | −2.2% | 0.56 | +2.0 | −1.5 pt |
| 24 months | −2.6 | −4.6% | 0.58 | +4.1 | −3.2 pt |

Mean wealth change is in percent of the invest-now mean (`mech_dist.json`, 8,000 paths). An earlier
version of this table showed −0.6%, −3.1% and −6.1%; those were differences in points of contributed
capital, not percent of mean wealth (`CORRECTIONS_2026-12-28.md`).

The cost matches theory: about the premium times the average delay (`MATH_FOUNDATIONS.md`
section 3; 2.24% simulated against 2.26% analytic for 12 months at one year). The risk reduction is
real but is the risk of the exposure not held (section 6 there; H1b). The worst regret is large in
both directions: in 1% of paths the 12-month schedule trails by 23 log points; in 1% it leads by 22.
The lump sum's win rate (55.6%) is lower than the often-quoted two-thirds because it depends on the
assumed Sharpe ratio (0.28 here); the expected cost is the robust number.

### Q2. Should an investor wait for a dip?

No. Waiting for a fall below today's price (A1, 5 years, cash earning 2%):

| Dip | P(arrives in 5 y) | Mean wait if it arrives | Price paid / today if it arrives | Never invested | d_log vs now |
|---|---|---|---|---|---|
| 5% | 0.79 | 0.5 y | 0.94 | 21% | −4.5 |
| 10% | 0.61 | 0.9 y | 0.89 | 39% | −8.7 (H2a: −8.3) |
| 15% | 0.47 | 1.3 y | 0.85 | 53% | −11.1 |
| 20% | 0.35 | 1.7 y | 0.80 | 65% | −13.2 |

When the 10% dip comes, the investor gains about 13 log points over investing now; when it never
comes, they lose about 42. Cash interest (+5% of the capital over the wait) does not close the gap.
Under IID returns the purchase discount adds nothing to expected wealth: a stopping rule cannot
change the expected future return, so the whole cost is the expected delay (`MATH_FOUNDATIONS.md`
section 8, formula 8.1).

A dip measured from the running peak always arrives but often after a rally. At 10% the average
purchase price was 3.6% above today's price, and the investor paid more than today on 45% of
paths. After a 30% rally (16% of paths) the "10% dip" bought at 1.33 times today's price. A
12-month deadline caps the cost (H2b: −2.4) but still loses. Waiting won only where the premium was
zero or a crash was built into the path (A2, C1, C4).

### Q3. Should recurring contributions be accelerated during declines?

Not from a reserve built out of earlier contributions. With identical deposits and dates, a 10%
reserve deployed in thirds at 10%, 20% and 30% drawdowns cost 0.87 log points over 10 years (H3a)
and trailed investing on arrival in 58% of paths. It deployed about 11 times in 10 years. Its
whole cost is the exposure it does not hold (−0.91); the timing part is −0.01 (revision v2,
`MECHANISM_SENSITIVITY.md` section 1; v1 reported +0.24 timing and −1.16 exposure from a lagged
benchmark). It won in zero-premium, sideways and fast-reverting
markets, which are cases of no premium or of predictability (`EXPLORATION_RESULTS.md` section 3).
Plain monthly investment already buys more shares when prices are low.

### Q4. How much tactical cash should be retained?

None for opportunity, absent validated information. The cost grows almost linearly with the
reserve and with time:

| Reserve (A1, $1,000 a month) | 10 years d_log | Notes |
|---|---|---|
| 5% | −0.45 | |
| 10% | −0.87 (H3a) | 30 years: −2.07 |
| 20% | −1.64 | |
| 30% | −2.20 (H4) | lower 5% quantile +3.2, mean drawdown −4.8 pt |

Cash held for risk management (a lower allocation) and cash held for opportunities are different
things. The first is a strategic choice that a fixed allocation does better (`MATH_FOUNDATIONS.md`
section 5); the second has no value under IID returns beyond the same risk reduction (section 11,
formula 11.2). Cash held for liquidity is a third thing: it belongs in the emergency fund.

### Q5. How does portfolio size change the answer?

The ratio of annual contributions to wealth sets how much any rule for new money matters. A 10%
reserve's effect on the whole account, good or bad, shrinks as the ratio falls: in the
fast-reverting market a value gate's +1.06 for a new saver becomes +0.10 at a ratio of 1%; in A1
the reserve's cost falls from −0.9 to −0.35 (`MECHANISM_SENSITIVITY.md` section 3). For
rebalancing, contributions alone hold tracking error within about 0.3 to 0.5% while they are at
least 10% of wealth a year; at 1% they are nearly as loose as never rebalancing. Early in
accumulation, deployment of new money is the decision; later, it is a rebalancing decision
(`MATH_FOUNDATIONS.md` section 9).

### Q6. Can contributions replace active selling?

Largely, while contributions are large relative to wealth. The condition is C ≥ max_i V_i/w_i − W
(`MATH_FOUNDATIONS.md` 11.1, checked exactly on 20,000 random portfolios). With four assets and
$1,000 a month:

| Holdings | Rule | Value sold / capital | Realised gain / capital | Trading cost / capital | TE |
|---|---|---|---|---|---|
| $120k | monthly calendar | 1.07 (share of wealth sold) | 0.193 | 14.5 bp | 0.13% |
| $120k | contributions only (H6a) | 0 | 0 | 2.7 bp | 0.54% |
| $1.2M | monthly calendar | 1.65 | 0.287 | 18.8 bp | 0.13% |
| $1.2M | contributions first, 5-point band (H6b) | 0.33 | 0.117 | 4.2 bp | 0.45% |

Values are 10-year totals divided by capital, meaning the starting holdings plus all later
deposits ($240,000 for H6a, $1,320,000 for H6b). Terminal wealth was the same within the margin
in both cases. The main benefit is fewer taxable sales, which this experiment reports but does
not price.

Matched controls that keep the selling rule and change only where new cash goes (revision v2,
`CORRECTIONS_V2.md` section 5) separate the two mechanisms. The savings in cost, sales and
realised gains come from the selling rule: in H6b the band alone removes 14.2 of the 14.6 bp of
cost saved, and water-fill purchases add 0.4 bp. Sending new cash to the most underweight asset
is what controls tracking: with no selling at $120k it cuts tracking error from 1.20% to 0.54%
and the largest drift from 12.9 to 7.6 points. At $1.2M, where contributions are 1% of wealth a
year, it barely helps (1.35% to 1.18%).

### Q7. What happens when income and market risk are correlated?

The answer does not change. With job loss whose hazard rises sixteen-fold when the market is 20%
below its high, the 10% reserve cost 0.76 (H7) and trailed in 57% of paths. A paired check on the
same market paths (revision v2, `CORRECTIONS_V2.md` section 4) gives −0.78 with steady pay and
−0.78 when the same job-loss histories are shuffled across paths. The correlation itself changes
the reserve's cost by +0.02 (SE 0.004): real in this model, opposite in sign to the v1 claim, and
negligible against the 0.5 margin. v1 said correlated job loss makes a reserve worse, from an
unpaired exploration contrast (−0.98 against −0.84) that compared different random draws; that
claim is withdrawn. Where expense shocks force sales, cash in the account can reduce forced
selling; that is a liquidity effect and belongs to the emergency fund, which the experiment kept
outside the account.

### Q8. What is the value of information?

| Information (monthly saver, 10 years) | d_log vs on arrival |
|---|---|
| Regime signal, 50% accuracy (zero skill) | −0.02 (H8a) |
| 55% (71% smoothed; always-bull is 72%) | +0.28 (H8c, below the margin) |
| 60%, independent errors (86% after 21-session smoothing) | +0.68 (H8b, Better) |
| 60%, persistent errors (ρ 0.9 / 0.99) | about half (exploration) |
| Oracle | +2.06 (exploration) |
| Valuation estimate, error = 1 deviation SD, slow reversion | +0.17 (H8d) |
| Valuation estimate, error 0.5 SD | +0.63 (exploration) |

Of the 60% signal's +0.73 total in the decomposition, +0.74 is information (against the same rule
with a coin-flip signal) and the exposure part is −0.06 (`MECHANISM_SENSITIVITY.md` section 1;
v1 −0.11). The
threshold depends on the margin: at 0.25% a 55% signal would pass; at 1% even 60% would not.

## 4. Part 3 mathematical questions

The derivations are in `MATH_FOUNDATIONS.md`; the short answers:

| # | Question | Answer | Section |
|---|---|---|---|
| 1 | Expected cost of delay under IID, positive premium | Factor exp(−μτ) per dollar delayed τ years; 12-month equal DCA costs 2.26% of expected wealth at μ = 5% | 3 |
| 2 | Zero or negative premium | Same formula with the sign of μ; at μ = 0 every policy has the same expected wealth and the lump sum has more variance | 4 |
| 3 | When gradual deployment raises expected utility | When the 100% target exceeds the Merton share μ/(γσ²); but a fixed lower allocation dominates the schedule | 5 |
| 4 | How much of DCA's risk reduction is lower exposure | All of it within measurement error; against a glide matched to the exposure after each month's fills the difference is +0.003 (H1b, v2; v1's +0.25 came from a lagged glide) | 6 |
| 5 | When delay raises expected terminal wealth | Only when the expected excess return over the delay is negative given what is known | 7 |
| 6 | What information conditional deployment needs | A signal that predicts lower returns during the wait; thresholds in Q8 above | 7, Q8 |
| 7 | Contributions relative to wealth | Optimal risky dollars min(W, e*(W + L)); the ratio sets how much a rule for new money matters | 9 |
| 8 | Is future income a bond? | When it is safe or unrelated to markets; not when job loss coincides with downturns or income is cointegrated with stocks | 10 |
| 9 | Rebalancing through contributions alone | Feasible iff C ≥ max V_i/w_i − W; about 9% of wealth a year absorbs a one-SD year of 60/40 drift | 11 |
| 10 | Marginal value of cash | Proportional to −(μ − γσ²e): positive only above the Merton share; no extra value for opportunities under IID | 11 |

## 5. Accounting checks

Deposits never appear as returns: TWR is computed on a unitised NAV with flows at the end of the
session, and three deterministic paths with the same +50% terminal price gave identical TWR (4.1%)
for a saver whose wealth ranged from $115k to $204k and whose MWR ranged from −1.1% to 10.1%
(`EXPLORATION_RESULTS.md` section 8). Wealth is conserved to rounding in every test, the engine
reduces to the no-flow engine when contributions are zero, and changing future prices or future
contributions does not change past decisions (`tests/test_p4e4_cashflow.py`). No confirmation path
was drained and no IRR was undefined or non-unique.

Revision v2 (`ACCOUNTING_SPEC.md` revision v2, `CORRECTIONS_V2.md` sections 2 and 3) fixed three
accounting defects that affect only accounts with withdrawals, which exist only in exploration
scenario D. Withdrawals are now paid in full by sales sized to cover their own fees (whole shares
rounded up, no sale whose net proceeds would be zero), and an unpaid balance stays pending. TWR
treats a withdrawal at the open as a subperiod break. MWR uses the amounts actually paid on the
dates they were paid. IRRs flagged as non-unique are excluded from reported means, as the
specification required. Terminal wealth in scenario D was unchanged to two decimals; MWR moved
by up to 0.35 points.

## 6. Results that contradict the initial expectations

1. The lump sum wins 55.6% of the time, not about two-thirds (Sharpe-ratio dependence).
2. A dip measured from the peak often buys above today's price (45% of paths at 10%).
3. Retracted in v2. v1 reported a small positive non-exposure part for schedules (+0.25 to +0.29).
   It came from a benchmark that lagged the schedule by one month; with the lag removed it is
   zero within its SE (+0.003, +0.011).
4. H9 was Equivalent, not Better: the gain is real (+0.46) but smaller than the margin.
5. In the hidden-regime market a permanent 10% cash buffer gained up to +0.72 for large accounts.
   That is because the log-optimal stock share there is about 0.6, below 100%; it is a strategic
   allocation effect, not dip buying (`MECHANISM_SENSITIVITY.md` section 3).

## 7. Defects found

Two, both during exploration and before the protocol was frozen: TWR collapsed when a withdrawal
drained the account (engine, fixed with a regression test), and the log of a zero terminal wealth
dominated scenario D means (analysis, fixed with a stated floor and the pre-fix file kept). A third,
in the mechanism script's margin reader, was fixed before its output was written. Details:
`FAILURE_MODES.md` section 4.

An independent review of commit 897ea36 found six more, all corrected in revision v2 under the
protocol's defect procedure (`PROTOCOL.md` section 7) with old and new results side by side in
`CORRECTIONS_V2.md`:

| Finding | Severity | Effect on frozen verdicts |
|---|---|---|
| Exposure-matched glide lagged the schedule by one month | P0 | H1b, H3b values to about zero; verdicts unchanged |
| Withdrawals unpaid with whole shares; repeated fee-only sales with minimum fees | P0 | None (no withdrawals in confirmation) |
| TWR and MWR with withdrawals; non-unique IRRs in means | P1 | None |
| Income-risk claim from an unpaired comparison | P1 | None; claim withdrawn |
| Rebalancing savings attributed to contribution allocation | P1 | None; attribution revised |
| Signal accuracy reported raw only; H8d noise scaled by the whole path's SD | P1 | H8d +0.166 to +0.166; verdict unchanged |

## 8. Limitations

Synthetic markets with chosen premia; no taxes; behaviour and regret discussed, not modelled;
stylised signals; the exposure-matched glide matches the cross-path mean exposure month by month,
not each path's exposure, and leaves a within-month gap of up to 0.14 points for H3b; the
decomposition depends on order; the margin choice moves several verdicts. `FAILURE_MODES.md` has the full list.

## 9. Reproduction

From the repository root (commands in `README.md`):

```
uv run python scripts/p4e4_math_check.py
uv run python scripts/p4e4_explore.py all
uv run python scripts/p4e4_confirm.py
uv run python scripts/p4e4_mechanism.py all
uv run python scripts/p4e4_mechanism.py margin
uv run python scripts/p4e4_corrections_v2.py
uv run python scripts/p4e4_figures.py
```

Revision v2: every script writes to `results_v2/` by default (set `P4E4_RESULTS` to choose another
folder); the original v1 results stay in `results/`.
