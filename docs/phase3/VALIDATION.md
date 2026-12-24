# Phase 3 validation (M1–M2 on main, M3 on the feature branch)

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

## Results on 2026-12-23, M3.0 and M3.1 round

Same environment (uv 0.11.32, Python 3.13.18, pandas 3.1.2, numpy 2.5.5, scipy 1.18.1,
ruff 0.17.7, `uv sync --frozen --all-extras`). M3.0 and M3.1 add modules only; no M1–M2
source line changed in this round.

| Run | Result |
|---|---|
| `tests/test_m3_harness.py` | 36 passed, also with `-W error` |
| `tests/test_portfolio_scenario.py` | 24 passed, also with `-W error` |
| Whole suite, this branch | **902 passed, 0 failed**, 4,826 warnings, 351 s alone. 902 − 842 = 60, exactly the new M3 tests |
| `ruff check src tests scripts`; `ruff format --check` on new files | all passed |
| Generator calibration (`scripts/m3_smoke.py calib`), seeds 20261223, 20270101, 7 | 32/32 checks at each seed, max abs z 2.36 / 2.41 / 2.24 |
| Smoke grid, 14 environments × 500 paths, seeds 1000–1013 | completed; numbers in the design amendment §1–§5 and `docs/phase3/m3/smoke_summary.json` |
| Selection grid, 96 cells × 200 paths, seeds 5000 + cell | completed; `docs/phase3/m3/selection_grid.json` |
| Scaling, seed 9 | `docs/phase3/m3/scaling.json`; summary in the calibration report §4 |

Classification:

1. Pre-existing: the same 4,826 warnings from `pts/data/panel.py:80` and
   `pts/evaluate.py:94` as on `main`.
2. Environment: none.
3. Regression from this branch: one. `tests/test_portfolio_constrained.py` (added in the
   final M1–M2 round) imported `tests.test_portfolio_execution`, which only works when the
   repository root is on `sys.path` (`python -m pytest`). Plain `pytest` failed collection.
   The 842-pass figure above came from `python -m pytest`. Fixed by importing the sibling
   module directly; the file passes 124/124 both ways and the 902 figure above is plain
   `pytest`.
4. New correctness failures: the event rule's timing bug, found by the smoke grid and fixed
   with a regression test (review memo §3). No M1–M2 failure.

Commands:

```
uv sync --frozen --all-extras
uv run --frozen pytest -q
uv run --frozen pytest -q -W error tests/test_m3_harness.py tests/test_portfolio_scenario.py
uv run --frozen python scripts/m3_smoke.py calib --paths 200 --seed 20261223   # also 20270101, 7
uv run --frozen python scripts/m3_smoke.py smoke --paths 500
uv run --frozen python scripts/m3_smoke.py select --paths 200
uv run --frozen python scripts/m3_smoke.py scale
```

## Results on 2026-12-24, M3 correction and selection round

Same environment (uv 0.11.32, Python 3.13.18, pandas 3.1.2, numpy 2.5.5, scipy 1.18.1,
ruff 0.17.7, `uv sync --frozen --all-extras`). Changes: M3.0 harness timing, oracle, ruin
and turnover (`src/pts/portfolio/harness/`), weight validation in
`src/pts/portfolio/scenario.py`, new module `src/pts/selection/`. No M1–M2 engine line
changed.

| Run | Result |
|---|---|
| `tests/test_m3_harness.py` | 38 passed (36 before, 2 new), also with `-W error` |
| `tests/test_m3_timing.py` (new) | 31 passed, also with `-W error` |
| `tests/test_m3_scenario.py` | 24 passed, also with `-W error` |
| `tests/test_selection.py` (new) | 24 passed, also with `-W error` |
| Whole suite, this branch | **959 passed, 0 failed**, 4,826 warnings, 667 s (run beside the selection-grid job). 959 − 902 = 57, exactly the new tests (2 harness, 31 timing, 24 selection) |
| `ruff check src tests scripts`; `ruff format --check src tests scripts` | all passed |
| Generator calibration, seeds 20261223 and 20261224 | 32/32 at each, max abs z 2.36 / 3.32 |
| Adversarial checks (`runs/adv/adv1224.py`, scratch): 120 random policies, fast and engine; 80 linear-cost cases | 0 failures (one-asset benchmark identity and implementable-benchmark identity to 1e-9; equity finite and non-negative) |
| Smoke grid rerun, 14 environments × 500 paths, same seeds | completed; changes listed in `M3_CALIBRATION_REPORT_2026-12-24.md` §4 |
| Selection grid rerun, 96 cells × 200 paths | completed; only the selected-edge statistic changed (calibration report §6) |
| Event calibration (`scripts/m3_event_calibration.py`), seed 20261224 | event level 400,000 events per variant (paired); portfolio level 300 paths; closed form matched to 1.2e-5 |
| Opportunity selection study (`scripts/selection_study.py`), explore seed 20261224 × 2,000 paths, confirm seed 99991231 × 20,000 paths | 774 confirmed cells, all within 3 standard errors of the exploratory values; analytical values matched |

Classification:

1. Pre-existing: the warnings from `pts/data/panel.py:80` and `pts/evaluate.py:94`, as on
   `main`.
2. Environment: none.
3. Regressions from this branch: none found.
4. New correctness failures: the five review findings (all reproduced and fixed), plus two
   found while fixing them: the selection statistics shared the oracle's timing error, and the
   oracle used raw instead of excess returns. One test-only issue: the decision comparison in
   the inverse-volatility perturbation test now uses a 1e-12 tolerance (reason in the
   calibration report §1).

Commands added:

```
uv run --frozen pytest -q -W error tests/test_m3_harness.py tests/test_m3_timing.py tests/test_m3_scenario.py tests/test_selection.py
uv run --frozen python scripts/m3_event_calibration.py events
uv run --frozen python scripts/m3_event_calibration.py portfolio --paths 300
uv run --frozen python scripts/selection_study.py explore
uv run --frozen python scripts/selection_study.py confirm
```

## Results on 2026-12-24, M3.2 sizing, information fusion and protocol round

Same environment. Changes: A1 market mechanisms (`src/pts/portfolio/harness/dgp.py`), sizing
policies (`src/pts/portfolio/harness/sizing.py`), fixed-capital selection model
(`src/pts/selection/capital.py`), two-source fusion (`src/pts/fusion/`). No M1–M2 engine line
changed (`git diff --stat 222250f..HEAD` on the eight engine modules is empty).

| Run | Result |
|---|---|
| `tests/test_m32_env.py` (12), `test_m32_sizing.py` (11), `test_m32_capital.py` (6), `test_fusion.py` (9), all new | 38 passed, also with `-W error` |
| Whole suite, this branch | **997 passed, 0 failed**, the same 4,826 warnings, 297 s. 997 − 959 = 38, exactly the new tests |
| `ruff check src tests scripts` | all checks passed |
| `ruff format --check src tests scripts` | 265 files formatted; one file (`scripts/profitability_calcs.py`) would be reformatted. It is unchanged from `main` (51caa7e) and was left alone |
| A1 environment validation (`scripts/m3_env_validation.py`, 400 paths) | 21/21 checks pass; four only under stated absolute tolerances (SIZING_REPORT §1) |
| A3 fixed-capital study, 4,000 paths, seed 20261224, confirmation seed 99991231 | completed (`docs/phase3/m32/capital_results.json`) |
| A4 sizing study, 13 experiments × 500 paths (binary events 100) + one follow-up cell | completed in 2,029 s + 133 s (`docs/phase3/m32/sizing_results.json`) |
| B1 reproduction, 20,000 paths, seed 99991231 | matches the independent review within 0.001 in every reported cell (naive pooling 9.908 and 9.854 vs the review's 9.909 and 9.855; the rest identical) |
| Fusion robustness (`scripts/fusion_study.py`) | completed in about 4 minutes; closed forms matched (`F0_closed_forms`) |

Classification:

1. Pre-existing: the same warnings from `pts/data/panel.py:80` and `pts/evaluate.py:94`; the
   formatting of `scripts/profitability_calcs.py`.
2. Environment: none.
3. Regressions from this branch: none found.
4. New correctness failures: none in code. Two wording errors in the sizing report and article
   drafts were found in review and corrected before commit (decision memo §3).

Commands added:

```
uv run --frozen pytest -q -W error tests/test_m32_env.py tests/test_m32_sizing.py tests/test_m32_capital.py tests/test_fusion.py
uv run --frozen python scripts/m3_env_validation.py
uv run --frozen python scripts/m32_capital_study.py
uv run --frozen python scripts/m32_sizing_study.py --paths 500
uv run --frozen python scripts/m32_sizing_tables.py --md docs/phase3/m32/sizing_tables.md
uv run --frozen python scripts/fusion_study.py
```

## Status of Phase 3 components (updated 2026-12-24, editorial round; closeout changes marked)

The section that used to stand here ("Deferred to M3+", written in the M1–M2 rounds) still listed
Kelly sizing, loss-budget sizing, a slower test signal and a leverage-effect market as pending or not
authorized. All four were implemented in the M3.2 round. Its original text is kept at the end of this
section.

Where the code is. `main` now holds M1–M2 only: the eight modules in `src/pts/portfolio/`
(`accounting`, `allocation`, `constraints`, `engine`, `pricing`, `synthetic`, `types`, `__init__`) and
the five `tests/test_portfolio_*.py` files, merged at `d1d4cc3` on 2026-12-24 (see
`M1_M2_INTEGRATION_PLAN.md`). Everything else below is on `feat/phase3-portfolio-core` only and has
not been merged.

| status | component | where |
|---|---|---|
| implemented and tested | M1–M2 portfolio engine: accounting, constrained allocation (including driver caps), execution with whole shares and partial fills, pricing policy, causal timing | **main** and branch |
| implemented and tested | M3.0 synthetic harness, next-open timing, gross and implementable exposure-matched benchmarks, oracle definitions on the earnable interval, ruin handling | branch (`src/pts/portfolio/harness/`, `test_m3_harness.py`, `test_m3_timing.py`) |
| implemented and tested | M3.1 scenario-loss reporting and floor sensitivity | branch (`scenario.py`, `test_m3_scenario.py`) |
| implemented and tested | A1 market mechanisms: slowly evolving signals with half-lives and forecast horizons, GJR volatility clustering with a leverage effect, stress correlation, joint liquidity and volatility deterioration, regime-dependent forecast reliability, persistent forecast errors | branch (`harness/dgp.py`, `test_m32_env.py`); 21/21 environment checks, four under stated absolute tolerances |
| implemented and tested | A2 sizers: cash, equal weight, fixed fraction, scenario-loss budget, capped fractional Kelly (continuous and binary payoff models), inverse volatility; eligibility separated from sizing | branch (`harness/sizing.py`, `test_m32_sizing.py`) |
| implemented and tested | w = g q allocation framework: exposure schedules, relative-weight rules (equal, rank, linear, confidence, inverse vol, signal/vol, diagonal and covariance Kelly), shuffled and rank-preserving Kelly controls, vol and driver matching, common cap with redistribution; analytical equivalence tests including the one-factor identity | branch (`harness/gq.py`, `test_portfolio_gq.py`, 25 tests) |
| confirmed under a frozen protocol (synthetic) | Kelly decomposition: five primary comparisons in three cells (6,000 + 2 × 2,000 paths) | branch (`m32/KELLY_DECOMPOSITION.md`, `KELLY_CONFIRMATION_PROTOCOL.md`, `kelly_confirmation_results.json`) |
| implemented and tested | selection model, fixed-capital model, two-source fusion | branch (`src/pts/selection/`, `src/pts/fusion/`, tests) |
| implemented, only exploratorily evaluated | A3 fixed-capital comparisons, A4 sizing comparisons (500 paths, 100 for binary events, one seed), Opportunity Selection experiments, fusion robustness F1–F3, probability-calibration experiments | branch; reports in `docs/phase3/m32/`, `selection/`, `fusion/` |
| awaiting confirmation | any of the candidate 5,000-path comparisons in the decision memo §6.3; none has been run or chosen | owner's decision |
| **closeout 2026-12-24:** implemented and tested | support-level controls: within-support shuffle with persistent priorities, top-k with a borrowed k, fixed top-k, above-mean threshold (`QSupportShuffled`, `QTopK`, `QTopFixed`, `QAboveMean`); analytical tests that diagonal Kelly never drops an eligible asset and that one-factor equal-idio Kelly holds the top-k forecasts | branch (`harness/gq.py`, `test_portfolio_gq.py`, 32 tests) |
| **closeout 2026-12-24:** confirmed numbers, descriptive split | support decomposition of the frozen confirmation from saved per-path outputs (82% / 66% / 69% of Kelly's lead in the held set) | `m32/support_decomp_confirmation.json`, `m32/SELECTION_VS_SIZING.md` |
| **closeout 2026-12-24:** exploratory | reviewer's 200-path support follow-up (reproduced exactly) and the predefined forecast-only selection check | `m32/support_followup.json`, `m32/selection_standalone.json` |
| **closeout 2026-12-24:** closed | Phase 3 research; no further confirmation runs are planned (the 5,000-path candidates above are dropped, not pending) | `PHASE3_FINAL_REPORT.md` §11 |
| deferred | an exposure rule that does not depend on Kelly, and matched scenario-loss budgets (the exposure-matched control itself was run on 2026-12-24, see the row above); a market-premium estimate in the sizers (a financial assumption, owner's decision); volatility-contribution risk budgeting; versioning of the legacy simulator's missing-price behaviour; M3.3 and later | SIZING_REPORT §7.1; decision memo §6 |
| discontinued | uncapped Kelly; the feasible Kelly-shrinkage rule as a candidate sizer; estimating negative fusion weights from our own track record | decision memo §8 |

Original text of the replaced section (M1–M2 round, kept for the record):

> Kelly and loss-budget sizing, and scenario-loss limits by driver (M3.2 and later, not
> authorized). Now covered by the M3.0 harness as experiments rather than M1–M2 tests: V-b
> and V-d (forecast rules with explicit, noisy expected returns), regime shifts, fat tails
> and jumps, liquidity shocks and strategy decay. Total-loss paths are handled since 2026-12-24.
> Still open before M3.2:
> a slower test signal, a leverage-effect DGP (review memo §7).

## Results on 2026-12-24, editorial round

Documentation-only round on this branch (no code under `src/` changed; one audit script added,
`scripts/fusion_audit_pairs.py`, which reads existing outputs and writes
`docs/phase3/fusion/fusion_audit_pairs.json`).

- `uv run --frozen pytest`: **997 passed**, 4,826 warnings (the same legacy warnings as before),
  268.8 s.
- `ruff check`: all checks passed. `ruff format --check`: 266 files formatted, 1 would be
  reformatted (`scripts/profitability_calcs.py`, unchanged since before Phase 3; left as is).
- `main` after the M1–M2 merge (fresh clone at c66023b): 842 passed, ruff clean.
- Corrections made in this round: `docs/phase3/CORRECTIONS_2026-12-24.md`.

## Results on 2026-12-24, Phase 3 closeout round

Branch `feat/phase3-portfolio-core`, locked environment (`uv run --frozen`).

- The Kelly decomposition round (`d73fdc9`) ran the full suite with **1,022 passed** but did not record
  it here; recorded now.
- Closeout code (`1b0d828`): 4 relative-allocation rules for the support controls and 7 tests.
- `uv run --frozen pytest -q -p no:cacheprovider`: **1,029 passed**, 0 failed, 4,826 warnings (the same
  legacy warnings from `panel.py:80` and `evaluate.py:94`), 440.9 s. 1,029 = 1,022 + 7.
- `ruff check src tests scripts`: all checks passed. `ruff format --check src tests scripts`: only the
  pre-existing `scripts/profitability_calcs.py` (from `main`, untouched).
- Trial merge into `origin/main` (scratch worktree): no conflicts; see `M3_INTEGRATION_PLAN.md`.
- Layering: no stable portfolio module imports `harness`, `pts.selection` or `pts.fusion`; those two
  packages import only `harness.rng`.
- Critical invariants (cash conservation, no leverage, no spending of unrealized proceeds, risk-budget
  enforcement on executed positions, integer execution, missing and stale prices, delisting and total
  loss, decide-at-close / fill-at-next-open timing, benchmark split at the open, information
  boundaries, oracle isolation, deterministic replay) are each covered by named tests in
  `test_portfolio_*.py`, `test_m3_timing.py`, `test_m3_harness.py` and `test_portfolio_gq.py`; all pass
  in this run. No invariant code changed in this round.
- Fresh reproduction from configuration (no expensive confirmation rerun):
  - `scripts/m32_kelly_decomp.py repro` (seed 8741, 200 paths): every number identical to the committed
    `kelly_decomp_repro.json`; only `runtime_s` and `script_sha256` differ (the script gained later,
    non-numeric edits).
  - `scripts/m32_support_followup.py` and `scripts/m32_selection_standalone.py` were run twice; the
    second run reproduced the first (Kelly 9.317%, support agreement 95.56%).
