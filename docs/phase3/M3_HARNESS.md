# M3.0 synthetic experiment harness

Version `m3.0/2026-12-23` (`pts.portfolio.harness.HARNESS_VERSION`). Offline, synthetic,
no sizing rules. Code: `src/pts/portfolio/harness/`. Tests: `tests/test_m3_harness.py`.
Design: [M3_EXPERIMENTAL_DESIGN.md](M3_EXPERIMENTAL_DESIGN.md) and its
[amendment v1.1](M3_DESIGN_AMENDMENT_2026-12-23.md).

## 1. The six layers

| Layer | Object | Who may read it |
|---|---|---|
| 1 Hidden truth | `dgp.Truth`: expected returns by part (cash, premium, alpha, predictive, expected gap), realized shocks, true event probabilities and outcomes, regime labels | `evaluate_path` and oracle policies only |
| 2 Observable information | `dgp.Observable`: open, close, volume, forecasts, stated event probabilities, the event calendar | ordinary policies, sliced to the decision close |
| 3 Forecasts and estimates | `Observable.forecast` (truth + noise, generated); anything a policy computes from layer 2 | the policy |
| 4 Portfolio decisions | `decide_path` → {decision position: target weights or None} | runner |
| 5 Realized outcomes | `execute_fast` / `execute_engine` → `PathRun` (equity, weights, trades, costs, shortfalls) | evaluation |
| 6 Ex-post evaluation | `evaluate_path`, `summarize`, `paired` | reports |

`Observation` (what a policy receives) exposes the history up to and including the
decision close, the trading calendar (known in advance) and nothing else. Its `_o` field
is private; tests perturb every observable value after the decision close and check that
the decision is unchanged, for every ordinary policy (`test_future_perturbation_does_not_change_past_decisions`, `test_ordinary_policies_get_no_truth_and_no_future_rows`).

**Access levels.** Each policy declares `access`:

- `observable`: gets only the `Observation`.
- `parameter_oracle`: also gets the true expected returns for the coming holding period
  (`OracleInfo.true_mu`). An upper bound for a rule that knows the parameters, not the
  outcomes.
- `perfect_foresight`: also gets the realized holding-period returns
  (`OracleInfo.realized_hold`). An upper bound of the environment; never a benchmark.

The runner refuses to give truth to an `observable` policy (`_oracle` returns `None`).

## 2. Random numbers and reproducibility

- `rng.stream(seed, *name)` derives an independent `numpy.random.Generator` from
  `SeedSequence(seed, spawn_key=hash(name))`. Streams are named by purpose and path, e.g.
  `("path", 17, "factor")`, `("path", 17, "idio")`, `("path", 17, "forecast_noise")`.
- **A market path depends only on (MarketSpec, seed, path).** Policies draw no random
  numbers from the market streams; changing the number or order of policies does not
  change any path (`test_paths_depend_only_on_spec_seed_and_path`, `test_policy_order_and_count_do_not_change_results`).
- **Common random numbers.** Every policy in a run is evaluated on the same `World` for
  each path, so differences between policies are paired.
- `ExperimentConfig.experiment_id` is a hash of the market and execution settings (not the
  policies). `ExperimentResult.save(out)` writes `<out>/<name>-<id>/result.json`
  (configuration, policy parameters, summary, paired differences, timings and an
  environment block: harness version, Python, numpy, pandas, platform, git commit, UTC
  time) and `per_path.csv`.
- `replay(cfg, policy, path)` regenerates one path and returns the world, decisions and
  `PathRun` for inspection.

## 3. Data-generating process (`dgp.MarketSpec`)

Daily returns for each asset i:

    close_t = close_{t-1} (1 + gap_t)(1 + r_t),    open_t = close_{t-1} (1 + gap_t)
    r_t     = cash + beta_i (premium_regime + f_t) + alpha_i + k_t x_{i,t-1} + e_{i,t}

- `f_t`: common factor shock, vol `factor_vol` (or per regime); `e_{i,t}`: idiosyncratic,
  vol `idio_vol`. Normal or Student-t (`tails="t"`, scaled to unit variance).
- `x_{i,t}`: an AR(1) predictive state (`SignalSpec.persistence`, `pred_vol`); the
  forecast seen by policies is `x + noise`, with noise sd `noise_ratio × sd(x)` and noise
  correlation `noise_corr` across assets. `coef_before`, `coef_after`, `change_day`,
  `decay_days` let the true loading k change or decay (an edge that stops working).
- Overnight gaps: idiosyncratic and common jumps (`jump_prob`, `common_jump_prob`,
  log-normal sizes), stress shocks (`StressWindow.price_shock`), and binary events
  (`EventSpec`: rate `per_year`, true probability U[p_low, p_high], move +up or −down;
  the stated probability is `stated_slope × (p − 0.5) + 0.5 + stated_bias + noise`).
- Liquidity: log-normal volume around `adv_shares`; stress windows multiply it.
- Regimes: sequence of `Regime(start, premium, factor_vol, signal_scale)` with optional
  start jitter; `duplicates` makes exact copies of assets.

Calendars are synthetic business days from 2031-01-01, far from any real data.

## 4. Execution and timing

Timeline of one session t: the overnight gap from the close of t-1 to the open of t
(`gap_t`), then the open-to-close move (`r_t`). A decision made at the close of t fills at
the open of t+1. Cash earns `rf_t` during session t after the open's trades (both
executors use this convention).

Holding interval (`holding_window(n_days, t, h)`, revised 2026-12-24): a decision at the
close of t with rebalance interval h is held from the open of t+1 to the open of t+1+h (or
the last close if the path ends first). It earns the open-to-close moves of sessions
t+1 … t+h and the overnight gaps into t+2 … t+1+h. **The gap into t+1 happens before the
fill and is never part of what the decision can earn.** Earlier code and documents that
used the expected return of session t+1 including its gap were wrong (review finding 1.2;
CORRECTIONS below).

- `engine`: the corrected M1–M2 `run_portfolio` (one sleeve, invariants on, whole shares
  and participation limits available, `CostModel` with `cost_bps` as half spread). An asset
  whose price reaches zero is passed to the engine as a delisting with final value 0
  (added 2026-12-24); before, a zero price raised a stale-price error.
- `fast`: vectorised book, fractional shares, linear cost `cost_bps` per unit traded,
  no liquidity limits. A zero-priced asset is worth nothing and cannot be bought. Matches
  the engine to rounding with zero costs and within the cost term otherwise
  (`test_fast_book_matches_engine_without_costs`, `test_fast_book_matches_engine_within_cost_term`).

## 5. Evaluation (`evaluate_path`, `summarize`, `paired`)

Per path and policy: annualised log growth, terminal wealth multiple, arithmetic return,
volatility, Sharpe against cash, maximum drawdown, turnover, costs, mean invested weight
(overall, overnight and intraday), the attribution parts (`attr_cash`, `attr_premium`,
`attr_alpha`, `attr_predictive`, `attr_gap_expected`, `attr_cost`, `attr_noise`; they add up
to the arithmetic return), two benchmarks, selection statistics and engine shortfalls.

**Turnover terms.** `turnover_ann` is one-way: the annual sum of |traded notional| / equity
(buys plus sells). A full switch from one position to another counts 2.0 (sell 1.0, buy
1.0). `round_trips_ann = turnover_ann / 2`. `cost_drag_ann` is the annualised cost
divided by equity. With a linear cost of c per unit traded, `cost_drag_ann ≈ c ×
turnover_ann`: at 5 bp one-way, a one-way turnover of 51 gives about 2.5% a year. The
2026-12-23 calibration report called the 51 "round trips"; it is one-way turnover, about
25.5 round trips (corrected in M3_CALIBRATION_REPORT_2026-12-24).

**Benchmarks** (revised 2026-12-24, review finding 1.1).

- *Gross exposure-matched* (`exposure_matched_log_growth`, `excess_vs_exposure_matched`).
  Each session is split at the open: 1 + b_t = (1 + g_ov,t × gap_ew,t) × (1 + g_in,t ×
  r_ew,t + (1 − g_in,t) × rf_t). g_ov,t is the strategy's invested weight at the close of
  t-1 (carried through the gap), g_in,t its realized post-trade invested weight at the open
  of t, gap_ew and r_ew the equal-weight average gap and open-to-close move of all assets.
  It matches the realized exposure overnight and intraday separately and the cash accrual.
  It does not match asset choice, weights within the book, or costs (it pays none). The
  previous version applied the previous close's exposure to the whole close-to-close
  return, which credited a strategy that enters at the open with the gap it never held;
  with one asset rising 0.1% a day it reported 8.4 percentage points of excess growth that
  did not exist. With one asset and no costs the benchmark now reproduces any strategy
  exactly (`tests/test_m3_timing.py`).
- *Implementable* (`implementable_benchmark_log_growth`, `excess_vs_implementable`). An
  equal-weight book over live assets that trades only at the opens where the strategy
  trades, to the strategy's realized post-trade invested weight, pays the linear
  `cost_bps` on its own traded notional and drifts with prices between trades. It controls
  for exposure, rebalance dates, drift and linear costs. It does not model market impact or
  participation limits (its trades always fill).

**Selection statistics** (`_selection_stats`). An asset is truly attractive at a decision
if its true expected excess return over the decision's holding interval (above) is
positive, using the parameters in force in each session and expected (not realized) future
latent states. `sel_true_edge_selected` is that excess per session held, annualised;
`sel_true_edge_session_selected` uses only the fill session's open-to-close move. Because
the interval includes the gaps the position carries, the statistics now apply to event
rules as well as signal rules.

**Total loss** (added 2026-12-24). Equity at or below `RUIN_TOL` (1e-9) × capital is a
total loss. The path is kept: log growth −inf, terminal wealth multiple 0, ruin session
recorded; return statistics use sessions up to the ruin; benchmark and attribution metrics
are NaN. `summarize` reports `ruin.p_ruin` with its SE; the mean log growth over all paths
is −inf if any path is ruined (the true expected log growth), and `mean_survivors` is
labeled as conditional on survival; median and tail means include ruined paths. `paired`
compares log growth on paths both policies survive and reports how many paths each side
lost to ruin.

`summarize` gives mean, sd and Monte Carlo SE per metric (with `n` finite values beside
`n_paths`), 5% and 1% expected shortfall of annual log growth with the number of tail
paths and an asymptotic SE, and the probability of drawdowns beyond 20% and 40%.

## 6. Policies (baselines only; no sizing rules)

| Policy | Access | Rule |
|---|---|---|
| `Cash` | observable | all cash |
| `EqualWeight` | observable | 1/N, rebalanced |
| `BuyAndHold` | observable | 1/N at the first decision, then never trades |
| `InverseVol` | observable | weights ∝ 1/σ̂ over `lookback`, floor on σ̂ |
| `ForecastThresholdEW` | observable | equal weights on assets with forecast above a threshold |
| `ForecastTopKEW` | observable | equal weights on the k highest forecasts above a threshold (rank-based; shows multiple-comparison effects) |
| `StatedEventEW` | observable | equal weights on assets with an event in the first gap the new position carries, if the stated expected move clears a hurdle; optional fixed `weight_each` (capped so the total stays within gross) |
| `ParameterOracleThresholdEW` | parameter_oracle | the threshold rule fed the true expected excess return over the holding interval (`horizon="hold"`, default) or of the fill session alone (`"session"`); conditions on the state at the decision close and the regime then in force, never on future realized states |
| `PerfectForesightBest` | perfect_foresight | the asset with the best realized return from the fill open to the exit open, or cash if none beats cash over the same interval |

## 7. Calibration

`calibration.run_calibration(n_paths, seed)` checks the generated data against the
configuration: drift and vol per asset, factor correlation, Student-t kurtosis, jump
frequency and size, signal autocorrelation and theoretical IC, forecast noise correlation,
regime premia, event frequency and calibration of true probabilities, liquidity stress
volume, duplicate identity, and zero alpha attribution with a positive premium. Each check
is a z-score (or a binomial test) with |z| ≤ 4; with 32 checks the chance of any false
failure under a correct generator is about 0.2%. Results: [M3_CALIBRATION_REPORT_2026-12-23.md](M3_CALIBRATION_REPORT_2026-12-23.md).

## 8. Known limitations

1. The fast mode has no liquidity limits or whole shares; use engine mode for those.
2. No leverage effect (volatility rising after losses) and no crash-state correlation yet.
3. `StatedEventEW` assumes daily decisions; on a longer cadence it sees only events right
   after a rebalance date.
4. `expected_hold` approximates E[∏(1 + x_j)] by ∏(1 + E[x_j]); the neglected covariance
   terms are about 1e-6 per session pair at default settings and equal across assets with
   the same loading, so rankings do not change.
5. The parameter oracle does not foresee regime changes or scheduled loading changes; an
   "oracle" that did would be a different access level and is not provided.
6. The default test signal is fast (persistence 0.9 a day), so trading on it costs a lot;
   a slower signal should be added before E2.

## Corrections log

- 2026-12-24: exposure-matched benchmark split at the open (was close-to-close with the
  previous close's exposure); parameter oracle and selection statistics moved to the
  holding interval (were the session t+1 expected return including the gap before the
  fill); perfect-foresight oracle uses fill-open to exit-open; total-loss paths handled;
  turnover labelled one-way. Affected results recomputed in
  M3_CALIBRATION_REPORT_2026-12-24.md.

## 9. Commands

```bash
uv sync --frozen --all-extras
uv run --frozen pytest -q tests/test_m3_harness.py tests/test_m3_scenario.py
uv run --frozen python scripts/m3_smoke.py calib --paths 200 --seed 20261223
uv run --frozen python scripts/m3_smoke.py smoke --paths 500        # 14 environments
uv run --frozen python scripts/m3_smoke.py select --paths 200       # selection grid
uv run --frozen python scripts/m3_smoke.py scale                    # timing and memory
```

Outputs go to `runs/m3_smoke/` (gitignored). The small summaries used in the reports are
copied to `docs/phase3/m3/`.
