# Experiment 4 policy and environment taxonomy

Code: `src/pts/portfolio/position/policies4.py` (policies), `exp4.py` (environments, flows).
Every policy decides at a close and trades at the next open. "Pool" means the cash present at
time zero (a lump sum); "new cash" means contributions that arrive later. Unless stated, a
policy invests new cash immediately, so policies that differ only in how they treat the pool
face identical contribution streams.

## 1. Policies

### 4A Baselines

| Name | Rule |
|---|---|
| `cash_only` | Never invests. |
| `immediate` | Invests all available cash at the next open: the pool and every contribution. Multi-asset: in target proportions. |
| `passive_w` | Invests a fraction w of the pool and of each contribution, never rebalances, the rest stays in cash: the calibrated lower-exposure buy and hold. |
| `fixed_mix(mode)` | Risky share of wealth in target weights. Modes: `none` (buy and hold), `contrib` (contribution-only rebalancing, never sells), `contrib_first` (contributions first, then sells only if drift still exceeds a band at the calendar date), `monthly` / `quarterly` / `annual` (full rebalance), `threshold` (full rebalance when any weight drifts more than a band), `partial` (monthly, a fraction of the way to target). |
| `glide` (EMG) | Exposure-matched benchmark: risky share follows a calibrated monthly path, rebalanced monthly. |

### 4B Scheduled deployment of the pool

| Name | Rule |
|---|---|
| `sched{m}` | Equal installments every month over m months (3, 6, 12, 24); the remaining pool earns interest and the last installment empties it. |
| `sched{m}_weekly` | Same over m months, every 5 sessions. |
| `front{m}`, `back{m}` | Linearly decreasing or increasing installment sizes. |
| `geo{m}` | Installments decline geometrically (ratio g). |
| `hybrid{f}_{m}` | Invest a fraction f at once, the rest in equal installments over m months. |
| `batch{k}` | Recurring income only: hold contributions and invest everything every k months (the "invest each contribution immediately" question). |

### 4C Conditional deployment

Every conditional rule answers the six questions the brief asks.

| Name | Eligible when | Amount | If the opportunity never arrives | Carry-forward | Replenishment | At target |
|---|---|---|---|---|---|---|
| `dip{d}_start` | Close at least d below today's price | Whole pool | Stays in cash forever (`max_wait` = none) or invested after `max_wait` months | n/a (one decision) | n/a | Fully invested; new cash immediate |
| `dip{d}_peak` | Close at least d below the highest close since today | Whole pool | Same | n/a | n/a | Same |
| `tactical{r}` | Drawdown from the trailing 1-year high first reaches 10%, 20%, 30% | Remaining reserve / levels left | Reserve stays in cash (the policy's cost) | Used levels stay used until re-arm | Reserve target r x wealth restored from new cash only (`contrib`) or by selling at the re-arm (`sell`); re-arm at a new 1-year high | Fully invested until re-arm |
| `buffer{r}` | Never (permanent cash buffer, `tactical` with no levels) | n/a | n/a | n/a | New cash keeps cash at r x wealth | Constant r cash |
| `delay_high{x}` | Price more than x below its 1-year high, or cash idle for `max_wait` months | All idle cash | Invested at `max_wait` | Idle cash accumulates | n/a | Immediate once eligible |
| `volpace` | Every month | Pool / base_months x min(2, target vol / realized 3-month vol) | Rest invested at `max_months` | Unused pool rolls forward | n/a | Fully invested |
| `gate_trend` | Price above its 200-session average, or `max_wait` | All idle cash | Invested at `max_wait` (12 months) | Idle cash accumulates | n/a | Immediate while the gate is open |
| `gate_value` | Price at least `thr` below its 1-year average in logs, or `max_wait` | All idle cash | Same | Same | n/a | Same |
| `sched_accel{m}_{d}` | Monthly installments; all that is left when the price is d below today's | Installment, or the rest | Schedule completes | n/a | n/a | Fully invested |

### 4D Evidence-based scaling (pool only)

`scale(f0, mode)`: invest f0 at once, the rest in `steps` monthly increments, each taken only
when the evidence allows; after `max_wait` months the rest goes in regardless (or stays in cash).

| Mode | Increment taken when | Role |
|---|---|---|
| `scheduled` | Every month | Control: scaling with no evidence (= hybrid schedule) |
| `signal` | Synthetic signal of controlled skill, averaged, is positive | Information-based scaling; skill swept from 0 (control) upward |
| `favorable` | Price at least x above today's | Confirmation by price |
| `adverse` | Price at least x below today's | Averaging down |
| `oracle` | Hidden regime is the good one | Upper bound (reads the hidden state) |

The synthetic signal is generated from the hidden state with a given daily accuracy, lag and
error persistence (`env4.regime_signal`); a zero-skill signal has the same statistical
properties but no relation to the state.

### 4E Multi-asset contribution allocation (fixed target weights)

| Allocation of new cash | Rule |
|---|---|
| `prop` | In target proportions |
| `most_under` | All of it to the asset furthest below its target in dollars |
| `waterfill` | Minimize squared dollar distance to target after the purchase (exact target when (11.1) holds) |
| `min_te` | Minimize post-trade ex-ante tracking error with the asset covariance (projected gradient) |

These combine with the `fixed_mix` modes: contribution-only, contribution-first then sell,
calendar (monthly, quarterly, annual), threshold bands, and partial (cost-aware, after
Experiment 1's finding that a partial move dominates full rebalancing above roughly 13 bp).

## 2. Environments

Single asset (`exp4.single_env`). Arithmetic excess drift `mu` over cash, annual volatility 18%
unless stated, cash rate 2%, inflation 2.5%.

| Key | Description | Purpose |
|---|---|---|
| A1_iid_pos | IID, mu 5% | Base case |
| A2_iid_zero | IID, mu 0 | No premium |
| A3_iid_neg | IID, mu -3% | Negative premium |
| A4_low_vol | IID, vol 10%, mu 3% | Low volatility |
| A5_high_vol | IID, vol 30%, mu 8% | High volatility |
| A6_fat_garch | Student-t (4 dof) with GARCH clustering, mu 5% | Fat tails, clustering |
| A7_hidden_regimes | Bull (mu 9%, vol x0.8) and bear (mu -15%, vol x1.6) Markov regimes, mean durations 500 and 190 sessions | Hidden regimes, regime signals |
| T1_up_trend | mu 5% with momentum (AR 0.995 on a 0.25% share of daily variance) | Persistent trends, up |
| T2_down_trend | mu -10% with the same momentum | Persistent trends, down |
| MR1_slow | Mean reversion: half-life 160 sessions, stationary deviation SD 10% | Slow reversion |
| MR2_fast | Half-life 20 sessions, stationary SD 5% | Fast reversion |
| C1_early_crash_fast | 35% fall over 40 sessions early in the window, recovered in 160 | Early crash, fast recovery |
| C2_early_crash_slow | 40% fall over 120 sessions early, recovery over 4 years | Early crash, slow recovery |
| C3_late_crash | 35% fall near the end, no recovery | Late crash, sequence risk |
| C4_sideways | Zero log drift, vol 6% plus reversion (half-life 60, SD 10%) | Extended sideways |
| C5_impairment | Permanent breaks: 10% a year, -30% each | Permanent impairment |
| C6_zero_log_drift | Price has zero log drift | Distinguishes zero premium from a flat price |
| I1_inflation | Inflation 5% | Real wealth |
| I2_high_cash_yield | Cash 5%, mu 3% | High cash yield |

Multi-asset (`exp4.multi_env`), synthetic analogues with assumed parameters, not estimates:

| Key | Assets and target | Purpose |
|---|---|---|
| M1_four_asset | US equity / international equity / bonds / gold, 40/20/30/10 (the shadow portfolio's weights) | Main rebalancing case |
| M2_two_asset | Equity / bonds, 60/40, correlation -0.2 | Feasibility formula check |
| M3_corr_regimes | Four assets with an inflation regime in which stock-bond correlation turns positive | Changing correlations |
| M4_dispersion | US equity mu 8%, international 0 | Persistent drift: contributions can never catch up |
| M5_crash_jumps | Four assets, Student-t, common crash jumps | Joint crashes |

Deterministic constructions: same-terminal-price paths with different orderings (a fall then a
rise, a rise then a fall, a straight line) for sequence-of-returns risk during accumulation.

Horizons: 1 and 3 years for lump-sum deployment; 5, 10, 20 and 30 years for accumulation, chosen
per question rather than crossed with every environment.

## 3. Scenarios (flows)

| Scenario | Flows |
|---|---|
| A, lump sum | $100,000 at time zero |
| B, recurring | $500, $1,000 or $2,000 a month from month 1 |
| C, mixed | $10k + $1k, $50k + $1k, $100k + $2k a month; or existing holdings plus contributions |
| D, uncertain | Variable pay, job loss (base hazard, higher in drawdowns of more than 20%), 6-month unemployment, liquidity shocks paid first from an emergency fund outside the account |

These are experimental configurations, not assumptions about any person's finances.
