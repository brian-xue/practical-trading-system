# Phase 3 M1–M2 validation

Engineering checks only. Synthetic results show that the code behaves as specified. They
are not historical evidence and not evidence of profitability. No historical strategy
backtest was run.

## Commands

From the repository root:

```bash
uv sync --frozen --all-extras          # environment from uv.lock
uv run python -m pytest tests/test_portfolio_*.py -q
uv run python -m pytest tests/test_portfolio_*.py -q -W error   # no warnings allowed in the portfolio layer
uv run ruff check src tests scripts
uv run python -m pytest -q             # whole suite (about 6 min alone on 4 cores)
```

All synthetic fixtures use fixed seeds; reruns are identical.

## What is covered

| File | Tests | Covers |
|---|---|---|
| `test_portfolio_accounting.py` | 30 | single sleeve equals the existing simulator (fill × band grid); hand calculation; opposing orders (sell 100 / buy 80 → external sale 20); complete and partial internal netting; cost charged once; changing budgets; unchanged and inactive sleeves; cash-only; cash interest; insufficient cash; no-trade band; missing price; drift; repeated identical inputs; participation shortfall; whole shares; 8 random multi-sleeve runs; checker catches broken books; strict mode raises; input validation |
| `test_portfolio_allocation.py` | 41 | equal and different volatility; volatility floor; insufficient history; stale prices; missing observation; no eligible / one eligible; conflicting masks; causality by perturbing later prices; determinism; single-name across sleeves; overlapping drivers; infeasible full investment; liquidity and unknown ADV; gross; simultaneously binding limits; fixed exposure and drift breach; 25 random constraint sets (always feasible, only scale down, deterministic) |
| `test_portfolio_synthetic.py` | 9 | V-a no eligible sources → cash, no trades; equal-risk assets; heterogeneous volatility (equal weight: one asset carries > 70% of variance; inverse vol: each 17–35%); correlated and duplicated assets (inverse vol puts > 85% of variance on one driver; a driver cap fixes it and leaves the rest in cash, no redistribution); V-c pure-noise eligibility with 10 bp costs (turnover > 10× buy-and-hold, costs exactly turnover × rate); overlapping driver limits at every rebalance; 30% and 100% overnight gaps (loss = pre-gap weight × move, not the stress number); end-to-end causality and identical reruns |
| `test_portfolio_execution.py` | 97 | realized-proceeds funding: the reviewer's illiquid rotation (rebalance and engine); restricted sells / restricted buys / both; multi-sleeve overlap; crossing with external partial fills; commissions, spread, impact and minimum commission; zero liquidity; whole shares; budget cuts and liquidation under illiquidity; missing ADV; 60 seeded random multi-sleeve runs (cash ≥ 0, conservation, determinism). Prices: carried marks, stale limit (raise / flag), delisting at a value and at zero, non-positive prints, missing opens (no fill, no close substitute), legacy policy, `missing_price_report`. Timing: future-dated targets, key outside the index, duplicate / unsorted / misaligned inputs, last-session decision, perturbation of later opens, closes and volumes, irregular calendar, identical reruns. Audit: NaN targets, post-trade breach flag, cost split by fills |

| `test_portfolio_constrained.py` | 124 | final M1–M2 round: whole-share execution (the reviewer's lost share, every count 1–400 at four prices, integer boundaries, costs and minimum commissions, competing sleeves, crossing with partial fills, repeated rebalances, rounding bias, an exhaustive maximality grid) and risk headroom (the reviewer's 99% gross case, every scenario in the brief, engine `realized` exposure, 80 random books with overlapping limits) |

## Results on 2026-12-23, first round (superseded)

80 new tests passed; the whole suite could not run because the container lacked
`scipy`, `exchange_calendars` and a Parquet engine. That environment problem is fixed below.

## Results on 2026-12-23, correction round

Environment: cloud container, 4 cores, Linux x86-64; `uv sync --frozen --all-extras` from
the committed `uv.lock`; uv 0.11.32, Python 3.13.18, pandas 3.1.2, numpy 2.5.5, scipy
1.18.1, ruff 0.17.7. Seeds are fixed in each test (synthetic fixtures 0–59 and named
seeds); the 300-run engine fuzz in the audit used seeds 0–299.

| Run | Result |
|---|---|
| Portfolio tests (accounting, allocation, synthetic, execution) | 177 passed; also with `-W error` |
| Whole suite, this branch at 4e9228d | **718 passed, 0 failed** (1,136 s while a second suite ran beside it) |
| Whole suite, unchanged `main` (51caa7e), same environment | 541 passed, 0 failed, the same 4,826 warnings (336 s alone). 718 − 541 = 177, exactly the portfolio tests this branch adds |
| Whole suite, this branch before the corrections (57e4f88) | 621 passed (`-W default`) |
| `ruff check src tests scripts` | all checks passed |
| Engine fuzz, 300 seeded runs with gaps, bad prints, missing ADV, costs, delistings | 0 failures (cash ≥ 0, no shorts, finite equity, strict invariants) |

Classification: no pre-existing failures, no environment failures, no regressions, no new
correctness failures in the full suite. The earlier 72 failures were all environment
failures (missing packages), confirmed by their passing here unchanged.

Warnings: every warning in the full suite comes from two older modules, not from this
branch: `pts/data/panel.py:80` (pandas `Pandas4Warning`, `fillna(pd.Timestamp.max)` on a
`datetime64[us]` column; 4,800 occurrences across the E-1, E-2, E-RR, panel and
corrections tests) and `pts/evaluate.py:94` (`sqrt` of a negative variance estimate). Both
modules feed frozen research results and are outside the M1–M2 scope, so they were not
changed. The panel fix would be a cast of the fill value to the column's unit; it should
not change results but would need its own check before it touches frozen code.

Synthetic experiments (V-a, equal risk, heterogeneous volatility, correlated and
duplicated assets, V-c pure noise with costs, overlapping drivers, gaps) are in
`test_portfolio_synthetic.py` and all pass unchanged under the corrected engine.

## Results on 2026-12-23, final M1–M2 round

Same environment as the correction round. Seeds: constrained random books 5000–5079 in the
suite and 5000–7999 outside it; engine fuzz 0–199.

| Run | Result |
|---|---|
| Portfolio tests (five files) | 301 passed; also with `-W error` |
| Whole suite, this branch (uncommitted tree on a4b0d2c, committed unchanged) | **842 passed, 0 failed**, 4,826 warnings, 323 s alone. 842 − 718 = 124, exactly the new constrained tests |
| `ruff check src tests scripts` | all checks passed |
| Random constrained books, 3,000 seeds (outside the suite) | 0 failures |
| Engine fuzz, 200 seeds | 0 failures |

Classification: no failures of any kind. The warnings are the same 4,826 from
`pts/data/panel.py:80` and `pts/evaluate.py:94` as on `main`. The three bugs this round's
tests found were in its own new code and are listed in the audit, §8.2.

## Deferred to M3+

V-b (explicit expected returns and an eligibility policy that consumes them), V-d
(positive-edge synthetic signals), Kelly and loss-budget sizing, scenario-loss limits by
driver, regime shifts, fat tails beyond the gap test, liquidity shocks, strategy decay.
