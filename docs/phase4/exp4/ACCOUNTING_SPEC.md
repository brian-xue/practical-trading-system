# Experiment 4 cash-flow accounting specification

Implementation: `src/pts/portfolio/position/cashflow.py` (engine), `env4.py` (markets and
flows), `policies4.py` (policies), `exp4.py` (experiment harness and paired statistics).
Tests: `tests/test_p4e4_cashflow.py`.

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

1. **Open.** A withdrawal requested at the previous close is paid from cash; if cash is short,
   every risky asset is sold pro rata to cover it (with costs) and the sale is recorded as forced
   selling; a request that still cannot be met is recorded as unpaid. Then the orders decided at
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

## 5. Reported measures

All are per path, then averaged or summarized across paths. "Contributions" means all external
money put in, including the time-zero lump and any initial holdings.

| Measure | Definition |
|---|---|
| Terminal liquidation wealth | cash + holdings sold at the final close with costs |
| Total contributions | sum of external contributions (time zero included) |
| Net investment gain | liquidation + withdrawals paid - contributions |
| Contribution-adjusted wealth | liquidation / contributions; also liquidation minus the never-invest shadow account with the same flows |
| Real terminal wealth | liquidation / price index at the end (inflation 2.5% a year unless the environment sets another) |
| TWR | geometric mean of flow-free daily returns `(W_t - C_t)/(W_{t-1} - D_t) - 1`, annualized; also the annualized mean log |
| MWR | annual XIRR of investor flows (deposits negative) and terminal liquidation; status 0 unique, 1 more than one sign change (possibly non-unique, reported), 2 undefined (no root, e.g. no deposits); never filled in |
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
same costs). The calibration standard error is the spread of the four batch estimates of the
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
  means, never replaced.
* Tracking error with no target (single asset): not reported.
* A comparison where both policies are identical on a path contributes zero, not a missing
  value.
* Calibration that ends with exposure 0 (a policy that never invests): the EMG is the cash
  account.
