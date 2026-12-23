# Phase 3 portfolio layer: interfaces and semantics (M1–M2)

Status: research configuration, 2026-12-23. Engineering only. Nothing here places orders,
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
| Asset without a valid fill price | not traded that session; left out of sizing equity |

## 4. Multi-sleeve accounting (`accounting.py`)

One `rebalance` call:

1. **Capital transfers.** Each listed sleeve's equity is moved to `budget × E` through
   residual cash. If unchanged sleeves have grown so that budgets cannot all be met, the
   transfers are scaled down; nothing borrows.
2. **Desired trades per sleeve**, from sleeve weights × sleeve capital, after the no-trade
   band (per sleeve, on sleeve weights) and the dust threshold.
3. **Buy scaling.** Sells come first. Each sleeve's buys are scaled so its cash stays ≥ 0,
   using an upper bound on the cost it can be charged. Deficits are funded first from
   residual cash, then from other sleeves, and recorded as transfers.
4. **Netting per asset.** Sells S and buys B across sleeves. `crossed = min(S, B)` moves
   between sleeves at the day's fill price (the **internal transfer price**). Only
   `|B − S|` trades externally. Example from the brief: sleeve A sells 100, sleeve B buys
   80 → external sale of 20, 80 crossed, cost charged on 20 shares only.
5. **Costs.** The existing `CostModel` (half spread + impact) is applied once, to the
   external quantity, and allocated to the sleeves on the net side in proportion to their
   share of it. Crosses cost nothing and change no sleeve's equity at the transfer price.
6. **External book.** An independent `ExternalBook` changes only through market fills,
   costs and interest. `check_invariants` compares it with the sum of sleeve books.

Options: `participation` caps the external quantity at a fraction of ADV (the unfilled
part is not carried over and is recorded as a shortfall); `round_shares` truncates to whole
shares; `cash_rate` accrues interest on every cash account.

### Invariants checked every session

- portfolio equity = cash + marked positions (external book);
- sleeve shares sum to external shares, per asset;
- sleeve cash + residual cash = external cash;
- sum of sleeve equity + residual cash = portfolio equity;
- costs charged externally = costs allocated to sleeves (each cost counted once);
- no negative cash and no short position anywhere.

Tolerances: shares 1e-9; money `1e-6 + 1e-9 × equity` dollars; weights 1e-9.
Internal transfers are tested to leave total equity unchanged at the transfer price.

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

1. The buy-scaling cost bound is conservative with several sleeves: a sleeve may hold a
   little uninvested cash (of the order of its cost estimate) that an exact solve would
   invest. With one sleeve it reproduces the simulator exactly.
2. Partial fills from the participation cap are dropped, not carried to the next session.
   There is no order book or order persistence (none is in scope before M5).
3. The transfer price is the fill price. Crossing sleeves therefore both avoid the spread;
   the saving is not split or attributed. Exact attribution of a cross to a "better" side
   is not defined by the existing simulator.
4. Constraints apply to targets, not to drifted weights. The engine reports drift; it does
   not trade to correct it between scheduled rebalances.
5. The caller builds targets and applies constraints (including passing `fixed` for
   unchanged sleeves). `run_portfolio` does not call the allocator or constraints itself.
6. Prices are the same adjusted prices the existing simulator uses. No separate corporate
   action, dividend or currency handling is added.
7. Tiny sleeve trades below `dust × sleeve capital` (default 1e-9) are skipped. The existing
   simulator makes such trades; the difference is below 1e-9 of equity and is tested.
8. Liquidity limits need ADV in dollars. Without volume data the limit sets the asset to 0.
