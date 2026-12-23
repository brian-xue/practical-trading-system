# Phase 3 M1–M2 correctness audit, 2026-12-23

Scope: `src/pts/portfolio/` on `feat/phase3-portfolio-core`, after the independent review
of 57e4f88. Each reviewer finding was reproduced before it was fixed. The repro scripts
below run from the repository root with `uv run python`.

Severity scale: **P0** gives wrong money or uses information that was not yet available;
**P1** gives a wrong result in reachable cases; **P2** misleads or hides a problem;
**P3** cosmetic or conservative.

## 1. Reviewer findings

| # | Finding | Reproduced | Verdict | Fix |
|---|---|---|---|---|
| R1 | Rotation from an illiquid asset buys with unrealized proceeds: $100k in A, A can sell $1k, target B → cash −$99k, `AccountingError` | yes, exactly (−$99,000) | **P0, confirmed** | new execution sequence (§3) |
| R2 | A missing close turns a fully invested portfolio into a ~100% drawdown and back | yes: equity 100,000 → 0 → 100,000 | **P0, confirmed** | price policy (§4) |
| R3 | `PortfolioTargets` dated after its schedule key is accepted | yes: targets dated Jan 4 ran under key Jan 1 | **P0, confirmed** | engine rejects any mismatch |
| R4 | `next_open` falls back to the same day's close when the open is missing | yes | **P1, confirmed** with one qualification: the close is from the execution session, so it is not look-ahead, but one rebalance then mixes open and close fills | fallback removed by default; kept only in `PricePolicy.legacy()` |
| R5 | Pandas deprecation warnings | partly: none came from `src/pts/portfolio` under pandas 3.1.2 with `-W error`; two warnings in the full suite come from older modules (`pts/data/panel.py:80` Pandas4Warning, `pts/evaluate.py:94` RuntimeWarning) | confirmed for legacy modules, not for the portfolio layer | portfolio calls made explicit (`pct_change(fill_method=None)`); legacy modules left untouched (frozen research code) |

No reviewer finding was rejected. R4 and R5 are narrowed, as stated.

Minimal repro for R1–R3 (before the fix; after the fix R1 ends with cash ≥ 0 and a recorded
participation shortfall, R2 stays flat at 100,000, R3 raises `ValueError`):

```python
import pandas as pd
from pts.backtest.costs import CostModel
from pts.portfolio import PortfolioTargets, run_portfolio
idx = pd.bdate_range("2024-01-01", periods=6)
close = pd.DataFrame({"A": 100.0, "B": 100.0}, index=idx)
vol = pd.DataFrame({"A": 1e9, "B": 1e9}, index=idx); vol.iloc[2:, 0] = 10.0
free = CostModel(0.0, impact_coef=0.0)
sched = {idx[0]: PortfolioTargets(idx[0], {"s": {"A": 1.0}}, {"s": 1.0}),
         idx[2]: PortfolioTargets(idx[2], {"s": {"B": 1.0}}, {"s": 1.0})}
run_portfolio(close, close, sched, cost_model=free, volume=vol, participation=1.0, adv_window=1)  # R1
c2 = close.copy(); c2.iloc[3, 0] = float("nan")
run_portfolio(c2, c2, {idx[0]: sched[idx[0]]}, cost_model=free).equity                            # R2
run_portfolio(close, close, {idx[0]: PortfolioTargets(idx[3], {"s": {"A": 1.0}}, {"s": 1.0})},
              cost_model=free)                                                                     # R3
```

## 2. Findings from the independent review

| # | Sev. | Finding | Repro | Fix / status |
|---|---|---|---|---|
| A1 | P1 | `PortfolioTargets` accepted NaN and inf weights and NaN or negative budgets; NaN weights passed `sum ≤ 1` checks because comparisons with NaN are false | `PortfolioTargets(d, {"s": {"A": nan}}, {"s": 1.0})` | rejected at construction (`test_non_finite_targets_and_budgets_are_rejected`) |
| A2 | P1 | With a participation limit set, an asset with missing or zero ADV had **unlimited** capacity in execution, while `constraints.py` gave it zero. Two layers disagreed | volume NaN, participation 0.1 → full fill | execution now treats unknown ADV as zero capacity, reason `adv_unavailable` |
| A3 | P1 | A minimum commission larger than the sale proceeds could leave a sleeve with negative cash | 1 share at $0.50, min commission $1 | the sale is skipped, reason `cost_exceeds_proceeds` |
| A4 | P2 | Realized post-trade weights were never compared with the limits. A target that met every limit could be left breaching after a partial fill, with no record | first decision 0.4 in A against a 0.3 cap; second complies on paper but A sells only $1k | optional `post_trade_constraints`; `post_trade_breach` flag with the shortfalls (`test_post_trade_breach_is_recorded_when_a_sale_cannot_fill`) |
| A5 | P2 | A decision on the last session was silently dropped (no next session to execute in) | schedule key = last index | `decision_not_executed` flag |
| A6 | P2 | Assets that could not trade were left out of sizing equity, so a missing open on one holding shrank every other target | A half the book, A's open missing, buy B 0.5 → B sized on $50k | sizing uses the previous session's valid marks (`ref_marks`); legacy convention kept only under `PricePolicy.legacy()` |
| A7 | P3 | External cost was split by desired quantity, not filled quantity, under integer rounding | 3 shares split 2/1 between two equal sleeves | split by fills (`test_cost_follows_filled_shares_with_integer_split`) |
| A8 | P3 | Engine accepted a non-monotone or duplicated index and an `open_`/`volume` panel on another index | duplicate timestamp | `ValueError` before any trade |

Checked and found correct: overlapping driver tags (each tag counts the full weight; limits
only scale down, so one cut cannot break another, 25 random sets plus fuzz); fixed exposures
of unchanged sleeves; inactive sleeves (budget 0 liquidates, cash to residual); extreme
weights (one asset at 1.0, many at 1e-9); determinism (identical reruns, order of eligible
names irrelevant).

## 3. Execution redesign (R1, A2, A3)

The old sequence moved sleeve capital, scaled buys against an estimate, then netted. The
estimate assumed every planned sale would fill. The new sequence plans fills first and
spends only money that the plan actually produces:

1. Size each sleeve from `budget × equity` (no cash moves yet).
2. Desired deltas per sleeve and asset (band, dust, rounding).
3. Capacity per asset = `participation × ADV ÷ price`; unknown or zero ADV → 0.
4. For a given vector of buy scales λ: cross `min(S, B)` internally at the fill price, send
   the net to the market capped by capacity, fill the market side pro rata (integer
   largest-remainder split when rounding). Cost comes from `CostModel` on the actual
   external quantity and is allocated by fills.
5. Feasibility: each sleeve's post-trade cash must be covered by its own proceeds plus
   residual cash plus other sleeves' surplus above their targets. Short sleeves' λ are cut
   and the plan is recomputed. The first pass reproduces the existing simulator's single
   scale exactly; later passes shrink by a small factor; after a fixed number of passes
   buys are set to zero, then sales that cannot cover their own fees are dropped. The loop
   has a hard bound and raises `AccountingError` if it is ever exceeded (it never was in
   60 seeded tests plus 300 fuzz runs).
6. Fills are applied sells first, then buys. Cash moves between sleeves only after fills,
   from realized amounts: deficits funded from residual cash, then donors pro rata;
   surplus above target returned to residual; top-ups from residual, with a note if short.
7. Every unfilled quantity is recorded with a reason (`participation`, `adv_unavailable`,
   `cash`, `cost_exceeds_proceeds`, `no_execution_price`), and the (sleeve, asset)
   residual exposure is listed in `StepReport.residual`.

Nothing was loosened: tolerances, strict mode and every invariant are as before.

## 4. Missing and invalid prices (R2, R4)

Policy, `pricing.py`, default `PricePolicy()`:

| Situation | Valuation | Execution | Diagnostics |
|---|---|---|---|
| Temporarily missing close | last valid close, carried causally | no trade if the execution price is missing | `mark_age`, `stale_value`, `stale_mark` flag |
| Suspended / halted | same as missing (indistinguishable in a price panel) | none | same; becomes an error after the limit |
| Stale beyond `max_stale_sessions` (default 5) | `on_stale_limit="raise"` → `StalePriceError`; `"carry_flagged"` → keep the mark, flag every session | none | `stale_beyond_limit` |
| Delisting | only through an explicit `Delisting(date, final_value)` event: shares become cash at `final_value` at the start of that session | none after | `delisted` |
| Confirmed worthless | `Delisting(date, 0.0)`; the only way a holding is valued at zero | none | `delisted`, value 0 |
| Missing execution price | — | no trade, reason `no_execution_price` (no close substitute) | shortfall |
| Missing valuation price, never seen | held → `StalePriceError`; not held → ignored | — | — |
| Non-positive or non-finite print | treated as missing | treated as missing | — |

Carry-forward reads only past closes (tested by perturbing later prices and volumes).
Returns use `pct_change(fill_method=None)`; the inverse-volatility estimator drops missing
returns rather than filling them; ADV and volatility are lagged one session.

Effect on statistics: carrying a mark removes the false −100%/+∞ pair, so drawdown,
volatility and expected shortfall are no longer dominated by data gaps. A carried mark
does show zero return for the gap and a catch-up move afterwards, which understates
volatility a little during the gap; `stale_value` lets a report exclude or flag those
sessions. Allocation inputs are unchanged (they already dropped missing returns).

## 5. Legacy simulator: left unchanged

`src/pts/backtest/simulator.py` still values a missing close at 0 (`np.nan_to_num`, line
110) and fills at the same day's close when the open is missing (line 92). It was **not**
modified: every Stage 1 and Stage 2 result was produced with it, and changing its
semantics would silently change frozen results.

Proposed compatibility path (not implemented; needs Brian's decision):

1. Run `pts.portfolio.missing_price_report(close)` on each snapshot used by a published
   result. If no held asset has a missing close and no rebalance fell on a missing open,
   the result is unaffected and nothing changes.
2. If some are affected, add `price_policy` to `simulate` with default `"legacy"` so every
   recorded run reproduces bit for bit, record `simulator_version` in new ledger rows, and
   rerun nothing that is frozen. New research would pass the new policy explicitly.

The portfolio engine's single-sleeve equivalence test uses `PricePolicy.legacy()`, so it
still proves the new accounting matches the simulator under the simulator's conventions.

## 6. Feasibility levels

`StepReport` and the engine now keep three things apart:

- **Target feasibility:** `constraints.apply_constraints` → `ConstraintLog` (unchanged).
- **Executable feasibility:** shortfalls with reasons and `residual` exposure per rebalance.
- **Realized feasibility:** optional `post_trade_constraints` check on post-trade weights,
  flagged as `post_trade_breach` with the shortfalls that caused it. Drift between
  rebalances is still reported, not traded.

## 7. Open items

- Partial fills are not carried to the next session (no order persistence before M5).
- Halt versus missing data cannot be told apart from prices alone; a halt calendar would
  need a data source we do not have for free.
- The feasibility loop is iterative, not an exact solve. With several sleeves it can leave
  a little cash uninvested (bounded by the shrink factor); with one sleeve it equals the
  simulator.
