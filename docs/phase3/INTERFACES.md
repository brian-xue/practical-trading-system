# Phase 3 portfolio layer: interfaces and semantics (M1–M2)

Status: research configuration, 2026-12-23 (execution, pricing and timing revised the same day after review; see
[CORRECTNESS_AUDIT_2026-12-23.md](CORRECTNESS_AUDIT_2026-12-23.md)). Engineering only. Nothing here places orders,
connects to a broker or claims that any strategy is profitable.

Code: `src/pts/portfolio/`. Corrections to the earlier design documents are in
[DESIGN_AMENDMENT_2026-12-23.md](DESIGN_AMENDMENT_2026-12-23.md).

## 1. Data flow

```
prices (close / open / volume)            signal layer (future, not in M2)
        |                                          |
        |                                eligibility mask per sleeve
        v                                          v
 allocation.allocate(...)  --------------->  PortfolioTargets (portfolio weights)
        |                                          |
        |                         constraints.apply_constraints(...)  -> ConstraintLog
        v                                          v
 engine.run_portfolio(open, close, {date: PortfolioTargets})
        |   for each session: fills at next open (or close), via accounting.rebalance
        |   check_invariants every session (strict mode raises)
        v
 PortfolioResult: equity, cash, positions, post-execution weights, external trades,
                  costs, sleeve equity (+ residual cash), per-sleeve costs, StepReports
```

Signals and allocation are separate (amendment §3). An allocator never sees expected
returns or synthetic ground truth; it sees an eligibility list and causal price data.

## 2. Units

| Quantity | Unit |
|---|---|
| Portfolio weight | holding value ÷ total portfolio equity, both at the same price |
| Sleeve weight | holding value ÷ that sleeve's equity (`SleeveTarget` uses these) |
| Budget | fraction of portfolio equity given to a sleeve at a rebalance |
| Residual cash | `CASH = "__cash__"`: equity not assigned to any sleeve |
| Constraint limits | portfolio weights on **targets** at the decision close |
| Liquidity limit | target dollars ≤ `max_adv_fraction` × trailing ADV dollars (lagged one day) |

Loss terms follow the amendment §2: invested weight, scenario loss, maximum possible loss.
M1–M2 compute only invested weight. A stress move is a scenario, not a bound.

## 3. Types (`types.py`)

| Type | Purpose |
|---|---|
| `SleeveTarget(sleeve, weights)` | sleeve weights, each ≥ 0, sum ≤ 1 |
| `Opportunity(asset, sleeve, eligible, drivers, expected_return, scenario_loss)` | future-facing input; M2 reads `eligible` and `drivers` only |
| `Budget(fractions)` | per-sleeve fractions of equity; sum ≤ 1; the rest is residual cash |
| `DriverLimit(driver, max_weight)` | cap on summed portfolio weight of assets tagged with `driver` |
| `ConstraintSet` | `long_only` (must be True), `max_gross` ∈ [0, 1], `max_single_name`, `driver_limits`, `drivers` (asset → set of tags), `max_adv_fraction` |
| `PortfolioTargets(date, weights, budgets)` | `weights[sleeve][asset]` in portfolio weights; `asset_totals()`, `sleeve_weights()` |
| `SleeveState(cash, shares)` / `PortfolioState(sleeves, residual_cash)` | virtual books per sleeve plus residual cash |
| `Tolerances` | reconciliation tolerances (below) |

### Semantics of missing, zero, unchanged and inactive

| Situation | Meaning |
|---|---|
| Asset absent from a sleeve's weights | target zero: sell it |
| Sleeve present with `weights={}` | sleeve wants all cash |
| Sleeve absent from `PortfolioTargets` on a rebalance date | **unchanged**: keeps its shares and capital, is not traded |
| Sleeve present with budget 0 | **inactive**: liquidated, its cash returns to residual cash |
| No `PortfolioTargets` on a date | no rebalance; positions drift with prices |
| Asset without a valid fill price | not traded that session (reason `no_execution_price`); sized at its previous valid mark |

## 4. Multi-sleeve accounting (`accounting.py`)

One `rebalance` call spends only money that its fills produce:

1. **Sizing.** Each listed sleeve is sized at `budget × E`, where E values untradeable
   holdings at the previous session's valid mark (`ref_marks`). No cash moves yet. If
   unchanged sleeves have grown so that budgets cannot all be met, sizing is scaled down.
2. **Desired trades per sleeve**, from sleeve weights × sleeve capital, after the no-trade
   band (per sleeve, on sleeve weights), the dust threshold and optional whole shares.
   With `round_shares=True` the target is a whole count, `floor(weight × capital ÷ price)`,
   taken with `_ifloor`, which snaps a value within 1e-12 (relative) below an integer up to
   that integer (amendment, addendum C). A held whole count that sits less than one share
   above a fractional target is kept rather than sold down by one share (whole-share band),
   so repeating the same targets with costs does not churn one share per session.
3. **Capacity.** With `participation` set, the market can take at most
   `participation × ADV ÷ price` shares of an asset; missing or zero ADV gives zero.
4. **Plan.** Per asset, sells S and buys B across sleeves: `min(S, B)` crosses between
   sleeves at the session's fill price (the internal transfer price, no cost); the net
   goes to the market, capped by capacity, filled pro rata across the sleeves on that side
   (largest-remainder split when rounding). Example: sleeve A sells 100, sleeve B buys 80 →
   80 crossed, external sale of 20, cost on 20 shares only.
5. **Feasibility.** Two tests, both on the realized plan. *Cash:* each sleeve's cash after
   the plan must be covered by its own realized proceeds, residual cash and other sleeves'
   surplus over their targets. *Risk headroom* (§4b): buys may not take a sleeve above its
   capital, or a portfolio limit above its level, beyond what the realized sales left in
   place. Each breached test proposes a scale for the buys it covers; each buy takes the
   smallest scale proposed (scales are not multiplied together), and the plan is
   recomputed. Sells are never scaled. In fractional mode the first pass equals the
   existing simulator's buy scale, including its `(1 − 1e-12)` factor. In whole-share mode
   there is no such factor: quantities are integers and the checks are exact on them, and
   after the loop shares are added back one at a time while the plan stays feasible. The
   loop has a hard bound and raises `AccountingError` if it is ever exceeded. A sale whose
   fees exceed its proceeds is dropped.
6. **Costs.** `CostModel` (half spread + impact + commissions and minimum commission) on the
   actual external quantity, once, allocated to the sleeves on that side by their fills.
7. **Apply and settle.** Fills are booked sells first, then buys. Cash then moves between
   sleeves from realized amounts: deficits from residual cash, then from donors pro rata;
   cash above a sleeve's target back to residual; top-ups from residual (a note records any
   top-up that residual cash could not cover).
8. **Record.** `StepReport.shortfalls` lists every unfilled quantity with a reason
   (`participation`, `adv_unavailable`, `cash`, `risk:<limit>`, `cost_exceeds_proceeds`,
   `no_execution_price`; several binding reasons are joined with `+`, for example
   `cash+risk:sleeve_budget:s`). A missed buy is never left without a reason (the last
   resort is `unattributed`, which the tests require never to appear).
   `StepReport.residual` lists the (sleeve, asset) exposure left different from target.
   `StepReport.exposure` gives gross exposure per sleeve and in total at four stages:
   `pre` (before trading), `target`, `executed` (after fills and costs) and, from the
   engine, `realized` (at the valuation close). Fills are not carried to the next session.

An independent `ExternalBook` changes only through market fills, costs, interest and
delisting cash; `check_invariants` compares it with the sum of sleeve books.

### Invariants checked every session

- portfolio equity = cash + marked positions (external book);
- sleeve shares sum to external shares, per asset;
- sleeve cash + residual cash = external cash;
- sum of sleeve equity + residual cash = portfolio equity;
- costs charged externally = costs allocated to sleeves (each cost counted once);
- no negative cash and no short position anywhere.

Tolerances: shares 1e-9; money `1e-6 + 1e-9 × equity` dollars; weights 1e-9.
Internal transfers are tested to leave total equity unchanged at the transfer price.

## 4b. Constraint semantics under constrained execution

Available cash is not available risk. When a sale cannot fill, the cash it would have
raised does not exist, and residual cash that the targets leave unallocated is not risk
capacity either. Four questions are kept apart:

| Level | Question | Where it is checked |
|---|---|---|
| Cash feasibility | Can the fills be paid for with realized money? | `rebalance` feasibility loop; invariants |
| Target risk feasibility | Do the targets respect the limits? | `apply_constraints` → `ConstraintLog` |
| Execution feasibility | Given blocked sales, may each buy go ahead without adding avoidable exposure? | `rebalance` risk headroom (`budget_headroom`, `limits`) |
| Realized risk feasibility | Do post-trade holdings respect the limits? | engine `post_trade_constraints` → `post_trade_breach`; `StepReport.exposure["realized"]` |

Kinds of constraint:

- **Hard execution constraints** always hold: long-only, no negative cash, no leverage,
  participation capacity, no trade without a valid execution price.
- **Sleeve capital budgets** (`PortfolioTargets.budgets`): with `budget_headroom=True`
  (default) a sleeve's buys may not take its holdings above
  `max(budget × E, holdings after its realized sales)`.
- **Portfolio risk limits** (`execution_limits: ConstraintSet` for gross, single name and
  drivers): buys may not take a group above `max(limit × post-trade equity, group
  exposure after realized external sales)`. Crossed shares move between sleeves and are
  neutral for these groups.
- **Soft allocation targets**: sleeve weights. Missing them is recorded, not enforced.

Kinds of breach:

- **Passive**: prices moved holdings above a limit. Not traded between rebalances; risk
  reducing sales are always allowed.
- **Unavoidable**: a sale could not fill, so an existing position stays above its target.
  Recorded as a `participation`, `adv_unavailable` or `no_execution_price` shortfall and in
  `residual`.
- **Avoidable**: a new purchase would add exposure on top of either kind above. Blocked;
  the buy is recorded with a `risk:<limit>` reason.

Residual cash stays usable where the targets ask for it: a budget increase, a new sleeve
or any purchase that keeps every group within its limit is funded as before. Turning
`budget_headroom` off and passing no `limits` restores the previous behaviour, which is
the only way to reach the 99% gross outcome of the reviewer's example.

Not covered: exposure that moves because of prices or costs after the fills (it shows in
`realized`), and limits given only to `apply_constraints` but not to `execution_limits`.

## 4a. Timing, prices and diagnostics (`engine.py`, `pricing.py`)

Timing contract:

- `schedule[d]` is a decision made with information up to the close of `d`.
  `schedule[d].date` must equal `d`, and `d` must be in the price index; otherwise
  `ValueError` before anything runs.
- The price index must be a unique, increasing `DatetimeIndex`; `open_` and `volume` must
  share it.
- Execution is on the next session at its open (`fill="next_open"`) or close
  (`fill="next_close"`). A decision on the last session is flagged `decision_not_executed`.
- Volatility and ADV are lagged one session; returns use `pct_change(fill_method=None)`.
- Marks are taken at each session's close, after fills and interest.

`PricePolicy` (default in brackets):

| Field | Meaning |
|---|---|
| `max_stale_sessions` [5] | how many sessions a held asset may be valued at its last valid close |
| `on_stale_limit` ["raise"] | `"raise"` → `StalePriceError`; `"carry_flagged"` → keep the mark, flag each session |
| `execution_fallback` ["none"] | `"close"` reproduces the old same-day-close fallback |
| `unpriced_marks` ["carry"] | `"zero"` reproduces the old zero mark |

`PricePolicy.legacy()` = `(0, "close", "zero")`, the existing simulator's conventions; it is
used only by the equivalence test. A valid price is finite and positive. A holding is valued
at zero only through `Delisting(date, final_value=0.0)`; any `Delisting` converts the
shares to cash at `final_value` at the start of that session.

`PortfolioResult` adds `mark_age` (sessions since the mark was observed), `stale_value`
(dollars of holdings at carried marks) and `flags` (`stale_mark`, `stale_beyond_limit`,
`delisted`, `decision_not_executed`, `post_trade_breach`). Passing
`post_trade_constraints=ConstraintSet(...)` checks realized weights after each rebalance.
`missing_price_report(close)` audits a price panel (missing closes, longest gap).

## 5. Allocation (`allocation.py`)

| Method | Rule |
|---|---|
| `cash_only` | every sleeve budget 0 |
| `equal` | 1/n of the sleeve among eligible assets (no data check) |
| fixed sleeve budgets | `Budget` fractions × sleeve weights |
| `inverse_vol` | weights ∝ 1 / σ, σ = std of daily returns over `lookback` sessions ending at the decision close |

`InverseVolConfig` defaults: lookback 63, minimum 40 returns, volatility floor 0.002
(daily), exclusion when the last valid price is more than 3 sessions old. Assets with no
price column, too little history or stale prices are excluded and logged in
`AllocationLog`. A single missing observation inside the window is dropped, not filled.
Only data up to the decision date is read (tested by perturbing later prices). Results do
not depend on the order of eligible names.

## 6. Hard constraints (`constraints.py`)

Applied to targets at the decision close, in this order: long-only (validated), single
name, liquidity (unknown ADV → 0), drivers (overlapping tags, repeated until all hold),
sleeve budgets (checked), gross.

Every step only **scales weights down**. Removed capital stays in cash and is never moved
to another asset or sleeve, so satisfying one limit cannot break another. An asset with
three driver tags counts fully against each of the three limits. Scenario losses by driver
are not summed (that belongs to M3+).

`fixed` passes the portfolio weights of unchanged sleeves: they count toward limits but are
never cut. If they alone break a limit, the adjustable weights in that group go to zero and
the log records a drift breach.

`ConstraintLog` keeps original and final targets, each adjustment (constraint, scope,
factor, reason), the binding constraints per (sleeve, asset), drift breaches and
`unallocated` weight. `violations()` is an independent checker used by the tests.

Target constraints are not post-execution limits. Weights drift between rebalances and
`PortfolioResult.weights` shows the drifted values.

## 7. Known limitations

1. The feasibility loop is iterative. With several sleeves it may leave a little cash
   uninvested that an exact solve would invest. With one sleeve, fractional shares and no
   limits it reproduces the simulator. When a portfolio-limit cut has to be shared among
   several buyers of one asset, it is shared pro rata by quantity, not optimized.
2. Partial fills from the participation cap are dropped, not carried to the next session.
   There is no order book or order persistence (none is in scope before M5).
3. The transfer price is the fill price. Crossing sleeves both avoid the spread; the saving
   is not split or attributed.
4. Target constraints are not post-execution limits. Drift is reported, and realized
   breaches are flagged if `post_trade_constraints` is given, but nothing trades between
   scheduled rebalances to correct them.
5. The caller builds targets and applies constraints (including passing `fixed` for
   unchanged sleeves). `run_portfolio` does not call the allocator or constraints itself.
6. Prices are the same adjusted prices the existing simulator uses. No separate corporate
   action, dividend or currency handling. A halt cannot be told apart from missing data.
7. Tiny sleeve trades below `dust × sleeve capital` (default 1e-9) are skipped.
8. Liquidity limits need ADV in dollars. Without volume data a liquidity limit or a
   participation cap sets the asset to zero.
9. The existing simulator (`pts.backtest.simulator`) keeps its old missing-price
   conventions on purpose; see the audit, §5.
10. Whole-share mode keeps a held count up to one share above a fractional target (the
    whole-share band). A sleeve can therefore sit up to one share's value above its
    capital without trading; this is passive and never funded by new purchases.

## 8. Scenario risk reporting, M3.1 (`scenario.py`)

Added 2026-12-23. **Reporting only:** nothing in this module resizes a position, filters
an asset or produces a target, and nothing reads an expected return or a forecast
(approved decision 8).

**Holdings.** `Holdings(stage, as_of, price_basis, equity, values)` holds dollar values per
`(sleeve, asset)` at one pricing timestamp and the denominator (`equity`, cash plus
holdings at the same marks). Builders: `from_state` (an engine `PortfolioState` at stated
marks), `from_positions`, `from_targets` (target weights × capital), `from_weights`.
`stage` is one of `pre`, `target`, `executed`, `realized`, `drifted` (or a free label);
`price_basis` names the prices used (decision close, fill price, valuation close). Cash
carries no shock.

**Scenario.** A map from asset to a simple-return shock (finite, ≥ −1), each asset once.
Builders:

| Builder | Shocks | Other assets |
|---|---|---|
| `single_asset(a, s)` | `a` at `s` | declared 0 (standalone stress) |
| `driver(d, s, tags)` | every asset tagged `d` at `s`, once even if it has several tags | declared 0 |
| `combined_drivers(name, {d: s}, tags)` | members of every stressed driver; an asset with several stressed tags takes the worst shock once, never the sum | declared 0 |
| `joint(name, pairs, default=None)` | as written; an asset listed twice is an error | **missing** unless the caller declares a default |
| `floor_all(f, assets)` | every listed asset at −f | declared 0 |

A missing shock is not a zero. A scenario that leaves a held asset missing is
*incomplete*: `loss` is `None` and two labelled bounds are reported (missing at 0 and
missing at −100%). **Single-asset and driver scenarios declare other assets at zero,
which understates the loss when assets are correlated;** write a joint scenario to state a
correlated stress.

**ScenarioResult.** `loss = −Σ wᵢ sᵢ` as a fraction of equity (positive = loss), with
`by_asset` and `by_sleeve` contributions that add exactly to `loss`.

**RiskReport** (`risk_report(holdings, scenarios, tags, liquidity)`), reported separately:

| Field | Meaning |
|---|---|
| `invested_weight`, `cash_weight`, `gross_exposure` | long-only, so gross = invested |
| `max_possible_loss` | every position to zero = invested weight; not a scenario |
| `driver_exposure` | each driver's own total weight; drivers overlap, **never sum them** |
| `untagged_weight` | weight with no driver tag |
| `scenarios` | one `ScenarioResult` each |
| `worst_scenario` | the maximum over complete scenarios, never a sum |
| `incomplete_scenarios` | names with a missing shock for a held asset |
| `days_to_exit`, `liquidity_missing` | value / (participation × ADV dollars); missing ADV is listed, not zero |
| `stale_assets`, `notes` | carried marks and other caveats |

**Stages.** `compare_stages({stage: report})` tabulates pre, target, executed, realized and
drifted risk side by side; `residual_exposure(actual, target)` lists what execution left
different from the target (trapped positions, shortfalls).

**Downside floors.** `floor_sensitivity(holdings, floors=FLOOR_GRID, tags)` with
`FLOOR_GRID = (0.20, 0.35, 0.50, 0.75, 1.00)` (approved decision 4): worst standalone
single-name loss, worst single driver at that floor, all names at that floor, and maximum
possible loss. The 50% floor is a reference point, not a calibrated limit.
`standard_scenarios` builds a small default set (each name at −50% alone, each driver at
−25% alone, total loss); these are stress assumptions chosen by the caller, not forecasts.

Tests: `tests/test_m3_scenario.py` (overlapping drivers counted once, joint scenarios,
total loss, cash-only, partly invested, an asset shared by sleeves, trapped positions,
passive breaches, malformed inputs, reconciliation of asset, sleeve and portfolio totals).

## 9. Synthetic experiment harness, M3.0

See [M3_HARNESS.md](M3_HARNESS.md). The harness drives the M1–M2 engine (`engine` mode)
or a vectorised book (`fast` mode); it adds no portfolio interface and changes no M1–M2
behaviour. Known limitations are listed there (§8).
