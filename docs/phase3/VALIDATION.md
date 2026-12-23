# Phase 3 M1–M2 validation

Engineering checks only. Synthetic results show that the code behaves as specified. They
are not historical evidence and not evidence of profitability. No historical strategy
backtest was run.

## Commands

From the repository root:

```bash
uv run python -m pytest tests/test_portfolio_accounting.py tests/test_portfolio_allocation.py tests/test_portfolio_synthetic.py -q
uv run ruff check src/pts/portfolio tests/test_portfolio_accounting.py tests/test_portfolio_allocation.py tests/test_portfolio_synthetic.py
uv run python -m pytest -q   # whole suite
```

All synthetic fixtures use fixed seeds; reruns are identical.

## What is covered

| File | Tests | Covers |
|---|---|---|
| `test_portfolio_accounting.py` | 30 | single sleeve equals the existing simulator (fill × band grid); hand calculation; opposing orders (sell 100 / buy 80 → external sale 20); complete and partial internal netting; cost charged once; changing budgets; unchanged and inactive sleeves; cash-only; cash interest; insufficient cash; no-trade band; missing price; drift; repeated identical inputs; participation shortfall; whole shares; 8 random multi-sleeve runs; checker catches broken books; strict mode raises; input validation |
| `test_portfolio_allocation.py` | 41 | equal and different volatility; volatility floor; insufficient history; stale prices; missing observation; no eligible / one eligible; conflicting masks; causality by perturbing later prices; determinism; single-name across sleeves; overlapping drivers; infeasible full investment; liquidity and unknown ADV; gross; simultaneously binding limits; fixed exposure and drift breach; 25 random constraint sets (always feasible, only scale down, deterministic) |
| `test_portfolio_synthetic.py` | 9 | V-a no eligible sources → cash, no trades; equal-risk assets; heterogeneous volatility (equal weight: one asset carries > 70% of variance; inverse vol: each 17–35%); correlated and duplicated assets (inverse vol puts > 85% of variance on one driver; a driver cap fixes it and leaves the rest in cash, no redistribution); V-c pure-noise eligibility with 10 bp costs (turnover > 10× buy-and-hold, costs exactly turnover × rate); overlapping driver limits at every rebalance; 30% and 100% overnight gaps (loss = pre-gap weight × move, not the stress number); end-to-end causality and identical reruns |

## Results on 2026-12-23 (cloud container, Python 3.13)

- New portfolio tests: 80 passed.
- `ruff check` on the new files: clean. Whole repository: one pre-existing finding in
  `src/pts/methods/c1_event.py` (B008), unrelated and left untouched.
- Whole suite in the container: 406 passed, 1 skipped, 47 failed, 25 errors. Every failure
  and error traces to modules missing from the container (`exchange_calendars`, `scipy`,
  and no Parquet engine), not to this change, which only adds new files. The suite should
  be run on a machine with the project's full environment (`uv run`) to confirm.

## Deferred to M3+

V-b (explicit expected returns and an eligibility policy that consumes them), V-d
(positive-edge synthetic signals), Kelly and loss-budget sizing, scenario-loss limits by
driver, regime shifts, fat tails beyond the gap test, liquidity shocks, strategy decay.
