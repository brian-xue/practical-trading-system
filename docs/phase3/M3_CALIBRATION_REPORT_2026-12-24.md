# M3.0 calibration and validation report, update of 2026-12-24

Harness `m3.0/2026-12-24`. Supersedes the parts of
[M3_CALIBRATION_REPORT_2026-12-23.md](M3_CALIBRATION_REPORT_2026-12-23.md) listed in §5; the
rest of that report (generator checks, Monte Carlo precision, runtime) still holds and is not
repeated. Synthetic data only. Environment as before: Linux container, 4 CPUs, Python
3.13.18, numpy 2.5.5, pandas 3.1.2, scipy 1.18.1 (from `uv.lock`).

Labels: **[V]** measured here; **[D]** derived; **[A]** assumption.

## 1. Review findings: reproduced, assessed, fixed

| Finding | Reproduced | Assessment | Fix | Evidence |
|---|---|---|---|---|
| 1.1 Exposure-matched benchmark timing | Yes, exactly: one asset, +0.1% a day, no vol or cost, daily rebalance, 5 sessions, warm-up 1: strategy 25.19%, old benchmark 16.79% | Valid. The benchmark applied the previous close's exposure to the full close-to-close return; a strategy entering at the open was compared with a benchmark that missed the entry session's intraday move | Benchmark split at the open (overnight exposure × gap, post-trade intraday exposure × open-to-close, cash on the uninvested part); new cost-adjusted implementable benchmark | `tests/test_m3_timing.py`: reproduction now gives excess −1.4e-14; one-asset identity for any strategy, rebalance interval and engine-constrained execution; 120 random policies clean (§3) |
| 1.2 Oracle uses `mu[t+1]` including the gap before the fill | Yes: an asset whose only edge is an overnight event before the fill was chosen by the oracle | Valid, and wider than stated: the selection statistics had the same misalignment, and the oracle used the raw (not excess) return, so it invested in zero-edge environments | Oracle and selection statistics use `expected_hold`: fill open to exit open, cash subtracted, future latent states by their conditional expectation, regime held at its current value for the oracle | 9 deterministic tests (isolated overnight event, intraday compounding, multi-session holds, expected vs realized future states, current vs actual regime, perfect foresight open-to-open) |
| 1.3a `from_weights` drops negative and NaN weights | Yes | Valid | `ValueError` for non-finite or negative weights before negligible ones are filtered, in `from_weights` and `from_targets` | 6 parametrized tests |
| 1.3b Inverse-vol perturbation test fails across environments | Not reproduced here (identical on this machine), mechanism confirmed: a column-sliced view and a copy can differ by about 1e-16 in pairwise summation | Valid concern | Decision comparison with tolerance 1e-12 (four orders of magnitude above double-precision rounding at these magnitudes, ten below any real decision change of a perturbed future); the set of assets selected must still match exactly | `_same_decision` in `tests/test_m3_harness.py` |
| 1.3c "51 round trips, 5 bp, about 2.5% drag" | The arithmetic: 5 bp × 51 = 2.55% | The figure was one-way turnover (sum of buys and sells over equity), not round trips; the drag was right | `turnover_ann` documented as one-way, `round_trips_ann` = half of it added | `test_turnover_is_one_way_and_round_trips_are_half` |
| 1.3d Zero-equity paths | Yes: `evaluate_path` raised; the engine raised a stale-price error on a zero price | Valid | Total loss kept as a path with log growth −inf and terminal multiple 0; `p_ruin` reported; engine treats a zero price as a worthless delisting | 5 tests incl. mixed ruined and surviving paths |

## 2. Generator unchanged [V]

`run_calibration(n_paths=200)`: seed 20261223 passes 32 of 32 checks with max |z| 2.36
(identical to the 2026-12-23 run, as expected: the generator did not change); seed 20261224
passes 32 of 32 with max |z| 3.32.

## 3. Adversarial checks of the new code [V]

- 120 random cases (1–4 assets, 30–90 sessions, rebalance every 1–5 sessions, fast and
  engine mode, random partial weights, events in 30% of cases): with one asset the gross
  benchmark reproduced the strategy to 1e-9 in all; no negative or non-finite equity.
- 80 random cases (2–5 assets, linear costs 0–30 bp, gross 1.0 and 0.6): an equal-weight
  strategy equals its implementable benchmark to 1e-9 in all.
- Script: `runs/adv/adv1224.py` (scratch, not committed).

## 4. Smoke grid rerun (14 environments, 500 fast paths, 100 engine paths) [V]

Same seeds and specifications as 2026-12-23. Market paths are identical; only evaluation
and the oracle changed. Full numbers: `docs/phase3/m3/smoke_summary.json`.

What changed:

| Item | 2026-12-23 | 2026-12-24 | Why |
|---|---|---|---|
| e01 zero premium, zero alpha: parameter oracle growth | −0.30% (traded like EW) | +2.00% (cash) | It now sees excess returns; with zero edge it holds cash, as an oracle should |
| e12 calibrated events: event rule selection precision | 0.012 | 1.00 | Selection statistics now cover the gaps a position carries; before, they ignored events |
| e12: event rule selected true edge (annualised) | 0.003 | 5.64 | Same |
| e13 overconfident events: precision | 0.010 | 0.93 | Same; the overconfident rule takes some negative-EV events |
| Parameter oracle growth, signal environments (e03, e04, e06–e08, e11) | — | changes of −0.4 to +0.4 points | Holding-interval expectation instead of next-session |
| Oracle selected true edge, signal environments | 0.18–0.22 | 0.15–0.18 | Gap before the fill no longer credited |
| Perfect foresight excess over the gross benchmark (log growth as a fraction per year; 1.05 = 105 points) | 1.05–5.41 | 0.97–4.88 | Benchmark now earns the entry session; the change is about 0.05–0.08 (5–8 points) in the continuous environments and 0.53 in the event environments |
| Excess over the gross benchmark, ordinary policies | | changes below 0.1 point | The old error scaled with the expected gap return at entries, small for these specifications |

What did not change: growth of every ordinary policy (identical to four decimals), their
turnover, the ranking of policies in every environment, and every conclusion of the
2026-12-23 smoke summary except the oracle and event-rule statements above.

Why the benchmark error was large in the reviewer's case and small here [D]: the old
benchmark missed the intraday move of the entry session and wrongly included the gap
before it. With a deterministic drift both are positive and add up at every rebalance. In
the smoke environments the expected gap and intraday returns are a few basis points a
day and entries are a small share of sessions held, so the error was below 0.1 point a
year for ordinary policies. For the perfect-foresight oracle, which by construction enters
just before large moves, it was about 5 points a year in the signal environments and 53
points in the event environment.

## 5. Statements in the 2026-12-23 report and memo that are corrected

1. "51 round trips a year" (threshold rule): 51 is one-way turnover, about 25.5 round
   trips. The 2.5% cost drag was right.
2. "Parameter oracle gets `true_mu` only": it gets the expected excess return over the
   holding interval it can earn, conditional on the state at the decision close.
3. Known limitation 5 ("selection statistics ignore overnight gaps"): removed; they now
   score event rules.
4. "Symmetric overconfidence affects only sizing": true only for symmetric payoffs with no
   cost and no hurdle. See [m3/EVENT_CALIBRATION.md](m3/EVENT_CALIBRATION.md).
5. The selection-grid figures (precision by noise ratio, top-1 winner's curse by N) are
   recomputed in §6.

## 6. Selection grid rerun [V]

Same 96 cells, 200 paths, seeds as before (`docs/phase3/m3/selection_grid.json`). Precision,
false-positive rate, winner's curse, growth, excess over equal weight and turnover are identical
to the 2026-12-23 run in every cell (maximum difference 0): the old figures stand (precision 0.85
→ 0.75 → 0.65 → 0.58 as the noise ratio rises from 0.5 to 4; top-k curse rising with N). One
statistic changed: the true edge of the selected assets is now measured over the interval the
position can earn, as excess over cash, and is on average 18% lower (for example top-k at noise
ratio 4: 0.088 → 0.072 at N = 5, 0.163 → 0.134 at N = 50, annualised). The old one-session
measure is kept as `true_edge_session_selected_ann` and equals the old values exactly.

## 7. Monte Carlo and ruin

Ruin is now reported, not an error. In every smoke environment `p_ruin` = 0 (no leverage, no
total-loss assets in those specifications); the tests construct ruined paths explicitly.
Under ruin the mean log growth over all paths is −inf and the report gives the ruin
probability, the median, tail means including ruined paths, and the survivors' mean labelled
as conditional.

## Editorial note (2026-12-24, later the same day)

The table in §4 gave the perfect-foresight excess as "1.05–5.41" and "0.97–4.88" without units.
These are annualised log growth as a fraction (1.05 = 105 percentage points), and the range spans
both the continuous and the event environments. The unit and the size of the change were added to
that row; no number changed. A blog draft had read the range as percentage points.
