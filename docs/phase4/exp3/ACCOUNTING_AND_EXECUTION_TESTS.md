# Experiment 3: accounting and execution tests

`tests/test_p4e3_inventory.py`, 59 tests (several are parametrised over all policies or markets). They
check the inventory engine (`src/pts/portfolio/position/inventory.py`), the policies (`policies3.py`)
and the market catalog (`env3.py`). Run with:

```
uv run --frozen pytest tests/test_p4e3_inventory.py -q
```

The hand-checkable numbers in MATH_FOUNDATIONS.md (sections 2 and 3) are recomputed by
`scripts/p4e3_math_checks.py` into `results/math_checks.json`.

## 1. Accounting identities, by hand

| test | what it checks |
|---|---|
| `test_round_trip_costs_by_hand` | Buy 10 at 100 and sell 10 at 110 with a 3 bp half-spread and a 2 bp fee: realized P&L, commission and spread equal the hand values `10·110·0.9997·0.9998 − 10·100·1.0003·1.0002`, and unrealized P&L is zero after the sale |
| `test_identity_and_unrealized_by_hand` | Wealth = capital + realized + unrealized + interest; 50 shares bought at 100 and marked at 120 give unrealized +1,000 |
| `test_cash_interest_by_hand` | Interest accrues on cash only, three sessions at 0.1% give `10,000·1.001³` |
| `test_minimum_fee_and_whole_shares` | 9.7 shares floor to 9; the $1 minimum fee is charged; a buy that would use all cash leaves room for the fee; liquidation pays the fee again |
| `test_buy_capped_by_cash_no_leverage` | A buy for 500 shares fills 100 (all the cash), a sell for 1,000 sells only the 100 held: no leverage, no shorting |
| `test_liquidation_value_by_hand` | Liquidation wealth = marked wealth minus spread and commission on selling the whole inventory |
| `test_delisting_converts_to_cash_at_last_price` | A delisted position converts to cash at the last traded price; the loss becomes realized |
| `test_grid_round_trip_by_hand` | A one-level 10% geometric grid: a gap to 88 fills the buy at 88, not at the 90.9 level; a gap to 101 fills the sell at 101; average-cost realized P&L `unit·(101 − 94)` |
| `test_dca_invests_in_tranches` | A three-tranche DCA invests in exactly three fills, ending fully invested |
| `test_cash_out_years_by_hand` | The cash-exhaustion time is the first session cash falls under 1% of wealth |

## 2. Execution realism

| test | what it checks |
|---|---|
| `test_limit_touch_is_not_a_fill` | A limit order whose price is touched but not traded through by 10 bp does not fill; one traded through fills at the limit price |
| `test_limit_gap_through_fills_at_open` | A buy limit at 98 when the price opens at 90 fills at 90, the open, not at 98 |
| `test_no_round_trip_inside_a_bar` | In conservative mode a wide bar that crosses a buy at 95 and a sell at 105 fills at most one of them; in path mode both can fill, each at most once and in the order of the synthetic intraday path |
| `test_suspension_lapses_orders` | Orders for a suspended session lapse; nothing fills |
| `test_every_wrapper_sends_orders_only_every_k_sessions` | Weekly and monthly wrappers send orders only every k sessions while the inner policy still sees every session |
| `test_overnight_overlay_is_in_the_gap` | Overnight crash overlays move the open, not the intraday range (the Experiment 2 lesson) |

Close-based policies decide on the close and fill at the next open in every test and every run.

## 3. Information and invariance

| test | what it checks |
|---|---|
| `test_implementable_policies_never_see_truth` | No implementable policy receives the fair value, regime, drift, break time or future returns |
| `test_oracle_receives_truth_and_beats_bh_in_strong_mr` | Oracle policies receive the truth (as theoretical upper benchmarks) and behave as expected |
| `test_oracle_dev_reads_truth_and_ignores_no_reversion` | The oracle deviation rule does nothing when the truth has no reversion |
| `test_prefix_invariance` | Decisions up to session t do not change when later sessions change |
| `test_batch_invariance` | A path's result does not depend on which other paths are simulated with it |
| `test_policies_identity_and_bounds` | For every policy: the accounting identity holds, exposure stays in [0, 1], cash is never negative |

## 4. Market catalog

| test | what it checks |
|---|---|
| `test_env_conventions` | Mean discounted terminal price equals the start for a discounted martingale; median terminal price equals the start for zero log drift |
| `test_same_shock_counterfactual` | The no-reversion counterfactual used in the attribution reuses the same shocks |
| `test_catalog_states_are_all_visited` | Every hidden state of every market is in force for part of the evaluated sessions (guards against the E3 absorbing-start bug found in exploration) |

## 5. What the tests do not cover

- Intraday fill paths are synthetic (Brownian bridge between open and close). Real order books add
  queue position and adverse selection, which make resting fills worse than either mode here.
- Taxes, borrowing, dividends and corporate actions are not modelled.
- Trading suspensions and delistings are modelled only as the catalog defines them (D-group markets).
