# 04 The simulation framework

Isolated research code. It reads no market data and imports nothing from the portfolio core or the shadow system. Event limits use the same formula as the corrected
Phase 7 rule (`budget / (1.65 x SD)`).

| File | Contents |
|---|---|
| `src/pts/research/position_sizing/theory.py` | Closed-form results used in [03](03_MATHEMATICS.md) |
| `envs.py` | 18 evaluation and 3 development markets |
| `policies.py` | The sizing rules, and a small optimiser for capped Kelly problems |
| `engine.py` | Estimation, decisions, trading, costs, wealth, metrics |
| `summary.py` | Averages, paired comparisons, intervals, matched comparisons |
| `ai_sizing.py`, `small_account.py` | Studies 07 and 08 |
| `scripts/ps_grid.py` | Development and frozen evaluation grids |
| `scripts/ps_followups.py`, `scripts/ps_posthoc.py` | Declared follow-ups; post hoc work |
| `tests/test_ps_framework.py`, `test_ps_theory.py`, `test_ps_followups.py` | 69 tests |

## How one path runs

1. Draw a market: ten stocks, ten years of daily history, twenty years to evaluate. Means, volatilities and alphas are fixed for a month.
2. At each month end a rule sees returns up to that close, stated forecasts and the dates of coming reports. It sees no true parameter.
3. It chooses weights. Costs of 5 basis points are charged on every dollar traded. Cash earns 3%.
4. Weights drift daily until the next decision.
5. Fifteen measures are recorded per path and rule. Nothing is annualised across paths before comparison.

## Fairness

| Risk of a false winner | Protection |
|---|---|
| Different luck | All rules run on the same paths; differences are taken path by path |
| More or less exposure | Each rule is also compared with equal weight at the same average exposure, at the exposure it had in *development* (feasible), and at equal volatility |
| Borrowing | No rule may exceed 100% in the main grid. Borrowing is a separate study at a 1.5% spread |
| Cash | Same rate for all |
| Seeing the future | Rules get copies that end at the decision close. Tests change the future and check that past weights don't move |
| Picking the winner afterwards | Twelve comparisons declared and committed before the run (commit `176fea0`), with intervals widened for twelve |
| Tuning to the test | Development markets and seeds are separate. No setting was changed after the grid |

After the run, `envs.py` and `policies.py` gained settings for the post hoc studies (regime length and depth, name cap), with the old values as defaults, and `engine.py` a
function that times recoveries. The final code reproduces the saved per-path evaluation results exactly.

The oracle rules read the true monthly means and covariances. They show the ceiling and aren't candidates.

## Where the requested environments are

| Requested | Environment or study |
|---|---|
| Drift but no alpha; zero excess return | `drift`; `zero` |
| Weak, unstable alpha; rare strong chances; wrong alpha | `weak_alpha`; `rare_strong`; `wrong_alpha` |
| Momentum and mean reversion | `momentum`; `reversal` |
| Volatility clustering | `vol_cluster`, and `vol_priced` where the premium rises with variance |
| Fat tails, asymmetric losses | `fat_tails` |
| Permanent loss; gaps; correlated crashes | `impairment`; `gaps`; `crashes` |
| Regimes; changing correlations | `regimes`; `corr_shift`, plus the wrong-correlation study |
| Confidence unrelated to accuracy | every environment except `conf_good` |
| Change after the estimation period | `premium_fall`, and the window study |
| Window length and recency | window study |
| Everything at once | `mixed`, the primary environment |

## Reproduce

```
export PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python -m pytest tests/test_ps_framework.py tests/test_ps_theory.py tests/test_ps_followups.py
python scripts/ps_grid.py dev
python scripts/ps_grid.py eval --workers 4        # roughly a quarter of an hour on four cores
python scripts/ps_followups.py
python scripts/ps_posthoc.py
```

Results land in `docs/position_sizing/results/`. It needs `numpy` and `scipy`.

## What it leaves out

Taxes, changing interest rates, market impact, delistings (a permanent 85% loss stands in), new listings, dividends as a separate flow, and investors who stop
after a bad year. Stocks have one common driver plus own-risk. Real markets have sectors and styles, so diversification looks a little better here than it is.
Returns within a month have no drift in parameters. A rule that looks good here has passed a first test and nothing more.
