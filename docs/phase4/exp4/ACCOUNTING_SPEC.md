# Experiment 4 cash-flow accounting specification

Implementation: `src/pts/portfolio/position/cashflow.py` (engine), `env4.py` (markets and
flows), `policies4.py` (policies), `exp4.py` (experiment harness and paired statistics).
Tests: `tests/test_p4e4_cashflow.py`, `tests/test_p4e4_corrections_v2.py`.

Revision v2 (2026-12-28, correction round on 897ea36): withdrawal execution, TWR at a
withdrawal, MWR dating of payments, exclusion of possibly non-unique IRRs and the EMG exposure
basis were corrected. Sections 2, 4, 5, 7 and 9 describe the corrected engine; the v1 behaviour
is recorded in `CORRECTIONS_V2.md`.

Revision v2.1 (2026-12-29, coordinator review of 38756f1): the size and order of forced sales
across several assets (section 2, step 1, and section 9). No confirmation or exploration result
changed: every cell with withdrawals holds one asset (`CORRECTIONS_V2.md` section 10).

## 1. Boundary

The account is the whole household investment account: up to N risky assets plus the cash
waiting to be invested. External contributions and withdrawals are the only flows that cross
the boundary. Emergency savings are **outside** the account: in Scenario D the emergency fund is
a separate balance that pays expenses during unemployment and refills from income; it never
becomes investable cash and a policy cannot see it. Long only; no borrowing, leverage, margin,
short sales or access to income before it arrives.

## 2. Timeline of a session

A one-year warm-up gives every rolling statistic a history; "time zero" is the last warm-up
close. On the flow grid `j = 0..n`, `j = 0` is time zero, so a lump sum is the contribution at
`j = 0`. Each later session t:

1. **Open.** A withdrawal requested at the previous close (plus any part of an earlier request
   still pending) is paid from cash. If cash is short, tradable risky assets are sold to raise
   the shortfall **net of costs**: each sale is sized so that its proceeds after the half spread,
   the proportional commission and the minimum commission cover its share of the shortfall, and
   with whole shares the quantity is rounded **up** (v1 rounded down, so a $50 request against
   $100 shares sold nothing). **Selling order (v2.1):** tradable holdings by market value at
   the open, largest first (ties in asset order). The shortfall is spread pro rata over the `k`
   largest holdings, where `k` is the larger of (a) the fewest of the largest holdings whose value
   covers it and (b) how many slices of at least `G_min` it can be cut into. `G_min` is the
   smallest slice worth a separate sale: `fee_min / commission rate` (below it the minimum fee
   binds, so one more sale costs one more minimum fee; unbounded when the rate is zero and a
   minimum fee applies; zero when there is no minimum fee), and with whole shares at least the
   largest share price held (a smaller slice rounds up to a whole share in every asset). Before
   each sale the remaining shortfall is recomputed, so selling stops once it is covered and
   rounding in one asset reduces the next sale. Anything still missing (a closed asset, a
   holding too small) is then taken from the largest remaining tradable holding down. A sale
   whose proceeds would not exceed its own commission is never placed, so a small remainder
   cannot trigger a fee-only sale every session (the v1 defect).
   **Trade-off chosen:** fees and rounding first, mix second. A withdrawal small enough for one
   holding to cover is one sale from the largest holding: one minimum fee and at most one share
   of rounding, at the cost of a temporary drift of at most the withdrawal's size in that one
   holding (largest first means the holding sold is usually the most overweight one when the
   targets are equal, and repeated small withdrawals rotate across holdings; later contributions
   correct the drift without selling). A withdrawal too large for one holding, or one where
   splitting costs nothing (fractional shares, no minimum fee), is spread pro rata, which keeps
   the mix. Target weights are not used here, so the rule does not seek the most overweight
   asset when targets are unequal. With one asset the rule is the v2 rule unchanged. (v2 sized a
   pro rata slice in every asset from the original need: a $50 request on four $1,000 holdings
   at $100 sold four whole shares ($400), or paid four $1 minimum fees.) Closed assets
   are not sold; what cannot be paid stays pending and is retried at the next open, before that
   open's orders, and later contributions pay it first. Actual payments and their sessions are
   recorded; a request still pending at the end is reported as unpaid. Then the orders decided at
   the previous close fill at this open: sells first, then buys in asset order. Each asset's fill
   uses the Experiment 3 v3 order book (`inventory.Book`), so minimum commissions, whole shares,
   exact-budget orders and the float-robust affordability check apply unchanged. A closed asset
   (holiday or suspension) fills nothing and the order lapses; the policy decides again at the
   next close.
2. **Close.** Cash earns one session of the cash rate. The contribution dated this session is
   credited (it earns interest from the next session). A withdrawal request is recorded.
3. **Decision.** The policy sees prices, its holdings, cash and flows up to this close (never
   later) and returns signed dollar orders for the next open.

Contributions arrive on the 21-session grid for monthly income (weekly: every 5 sessions).
Several contributions on one date add. Market closures are drawn per asset; a contribution on a
closed day is credited as cash and waits.

## 3. Costs and execution

| Setting | Default | Small-account variants |
|---|---|---|
| Commission | 2 bp of notional | minimum fee $1 per order |
| Half spread | 3 bp (asset-specific multiplier) | same |
| Shares | fractional | whole shares |
| Minimum trade | $25 (orders below are not sent) | $100 |
| Order budget | none | at most k executed orders per asset per 21 sessions |
| Cash buffer | policies spend at most 99.8% of cash | same |

Costs are paid at the fill: commission and half-spread raise a buy's cost basis and reduce a
sale's proceeds. Settlement is same-day for cash (T+1 settlement would only shift each buy by one
session and is not modelled separately; the decision-to-fill lag is already one session). No
taxes; realized gains and selling are reported as diagnostics.

## 4. Identities checked by the tests

* **Conservation:** terminal liquidation wealth = sum of contributions - withdrawals paid +
  interest + realized P&L + unrealized P&L (costs inside the P&L terms). Checked on random paths.
* **Deposits are not returns:** a contribution changes wealth and leaves the unit value
  unchanged on its day; a contributions-only, never-invest account has TWR equal to the cash
  rate.
* **Reduction:** with only a time-zero lump, no contributions and a buy-once policy, the engine
  reproduces the no-cash-flow Experiment 3 engine to floating-point precision.
* **Causality:** changing prices or contributions after session t leaves every decision and fill
  up to t unchanged.
* **Exact budgets:** whole-share orders that are exactly affordable fill (Experiment 3 v3 rule).
* **Cash never negative:** at every session and path.
* **Withdrawals:** requests = paid + still pending; a forced sale always raises more than its
  fee; whole-share sales are rounded up; a paying session places at most one sale per holding
  in the pro rata round and at most one remainder round (checked on random multi-asset paths
  with closures, whole shares and minimum fees); a need that the largest holding covers alone,
  with a minimum fee and no proportional commission, is one sale (v2.1, random check).
* **Hand cases:** $500 withdrawn at the open then +10% gives TWR 10%; a cash-only account at 5%
  with a partly paid request gives MWR 5%; a flat-price, zero-cost 12-installment schedule and
  its glide hold the same exposure in every session.

## 5. Reported measures

All are per path, then averaged or summarized across paths. "Contributions" means all external
money put in, including the time-zero lump and any initial holdings.

| Measure | Definition |
|---|---|
| Terminal liquidation wealth | cash + holdings sold at the final close with costs (half spread and the larger of the proportional and minimum commission per asset); every terminal-wealth comparison uses it, so it is below mark-to-market wealth by the exit costs |
| Total contributions | sum of external contributions (time zero included) |
| Net investment gain | liquidation + withdrawals paid - contributions |
| Contribution-adjusted wealth | liquidation / contributions; also liquidation minus the never-invest shadow account with the same flows |
| Real terminal wealth | liquidation / price index at the end (inflation 2.5% a year unless the environment sets another) |
| Mark-to-market wealth | cash + shares x close; used for every daily return and drawdown |
| TWR | chain-linked subperiod returns; a session with a withdrawal paid at its open is split at the payment: `1 + r_t = (O_t / W_{t-1}) x (S_t / O_t) x ((W_t - C_t) / (S_t - D_t))`, with `O_t` the wealth marked at the open before payment, `S_t` after any forced sale (its costs fall in this factor), `D_t` the amount actually paid and `C_t` the contribution credited at the close; without a withdrawal it reduces to `(W_t - C_t)/W_{t-1}`. Annualized geometric mean, also the annualized mean log. (v1 divided by `W_{t-1} - D_t` and so counted the payment as a loss on the day: 5% instead of 10% in the hand case.) |
| MWR | annual XIRR of the investor's flows: deposits negative on their dates, withdrawals positive **as actually paid, on the session paid** (v1 scaled requests in proportion to the total paid, which misdated partial payments: 3.80% instead of 5% in the hand case), terminal liquidation positive. Status 0 unique, 1 more than one sign change (possibly non-unique), 2 undefined (no root, e.g. no deposits). Means use status 0 only; status 1 and 2 are counted and reported separately, never filled in (v1 averaged status 1 in) |
| Mean and median terminal wealth | across paths |
| P(trail) | share of paths where the policy's liquidation is below the benchmark's |
| Lower tail | 5% quantile of liquidation/contributions; expected shortfall = mean below that quantile |
| Unitized maximum drawdown | on the unit value (TWR index), so deposits cannot repair it; raw-wealth drawdown shown only as an illustration |
| Time underwater | share of sessions more than 5% below the unit-value peak; longest spell below the peak |
| Exposure and cash utilization | mean risky value / wealth; mean cash / wealth; exposure path by month |
| Turnover and costs | traded notional / mean wealth per year; commissions and spread in dollars |
| Purchases and sales | executed buy and sell orders; notional sold voluntarily and forced |
| Tracking error | mean distance of weights from target; ex-ante tracking error `sqrt(d' S d)` with the true covariance; maximum absolute drift |
| Regret | paired log ratio of the policy to the benchmark on the same path: its 1% quantile and minimum (worst-case regret), and its 99% quantile (best-case gain); where a section says so, regret against the best of a fixed set of feasible alternatives on each path |
| Certainty equivalent | CRRA, `gamma` = 3 and 6, on liquidation/contributions, as a % difference from the benchmark's |

## 6. Paired comparisons and the primary estimand

Every comparison runs the policies on the **same** price paths, the **same** flows, the same
interest and the same evaluation date (common random numbers; `exp4.run_cell`). The primary
estimand for "policy X versus benchmark B" is the mean paired log wealth ratio
`E[ln(liq_X / liq_B)]`, with a path-level standard error. Expected-wealth differences, P(trail),
quantiles, certainty equivalents and drawdown are secondary and always shown next to it. The log
estimand is chosen because the mean wealth ratio is dominated by a few paths and a log
difference is directly a percentage of terminal wealth; it is reported with, not instead of, the
expected-wealth difference, which can have the opposite sign (Q3 of the math note).

## 7. Exposure-matched benchmark (EMG)

For a policy X, run it on `K = 4` independent batches of calibration paths (seeds disjoint from
the evaluation seeds), average its risky share of wealth by month, and freeze that path. The
EMG holds exactly that risky share at each month start (in target weights, rebalanced monthly,
same costs).

**Which exposure is matched (v2).** The glide rebalances at the open of session `21m + 1`, so
it must match the policy's risky share at that same instant: after the open's fills, including
the orders the policy decided at the close of session `21m` when that month's contribution
arrived (`CFResult.monthly_exp_post`). v1 used the share at the close of `21m`, before those
orders filled, so each month's glide target was the policy's previous month: a 12-month
schedule's glide sat at 0% in the first month and about 1.7 points below the schedule on
average. With the post-fill basis the mean exposures agree to within 0.003 points (H1b) and
0.14 points (H3b); the H3b remainder arises inside each month, because the tactical policy
also trades at closes between month starts while the glide trades only at month starts. The
calibration remains causal: it uses only the independent calibration paths, and on each path
the post-fill share depends on information up to the decision close. `exp4.calibrate(...,
basis="pre_trade")` reproduces v1 for audit only. The calibration standard error is the spread of the four batch estimates of the
paired estimand divided by 2, added in quadrature to the path standard error.

## 8. Decomposition of a difference against the immediate-investment baseline

```
X - Imm = (X - EMG_X)  +  (EMG_X - Imm)
          timing           exposure and cash
```

The exposure-and-cash part is split further using quantities the engine records directly:
interest earned on idle cash, transaction costs, and a remainder (premium forgone by holding
less risk, plus the rebalancing difference between a monthly-rebalanced glide and the policy's
own trading). The information component is measured separately in Q8 by comparing a policy that
uses a signal of given skill with the same policy fed a zero-skill signal of identical
statistical properties. These splits are path-wise additive in logs, but the EMG depends on the
policy (its exposure path), so the order of decomposition matters: matching mean exposure share
is not matching mean dollar exposure, and the residual "timing" term includes the covariance of
exposure with wealth (MATH_FOUNDATIONS section 6). Every report states which order was used.

## 9. Undefined and degenerate cases

* XIRR undefined (status 2) or possibly non-unique (status 1): counted and excluded from MWR
  means (`cashflow.mwr_mean`), never replaced. A mean with no status-0 path is reported as
  missing.
* Withdrawal larger than the account: everything tradable is sold once (one minimum fee per
  asset held), the proceeds are paid, the rest stays pending and is paid from later contributions.
  An account with nothing left has a TWR factor of 1 for the session it is drained at no
  further cost.
* Tracking error with no target (single asset): not reported.
* A comparison where both policies are identical on a path contributes zero, not a missing
  value.
* Calibration that ends with exposure 0 (a policy that never invests): the EMG is the cash
  account.
