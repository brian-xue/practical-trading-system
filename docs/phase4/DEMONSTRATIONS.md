# Phase 4 — Constructed demonstrations

Status: 2026-12-24. **Every result here is synthetic.** Paths come from stated
data-generating processes or are drawn by hand; none of this is market evidence.
Label: [T] where a demo checks a theorem, [S-c] for a constructed path, [S-e] for a
many-path synthetic run.

Reproduce:

```
uv run --frozen python scripts/p4_demos.py --paths 20000 --figdir docs/phase4/figures
```

Output: `docs/phase4/demos/p4_demos.json` (seed 20261224; runs in about 30 seconds on 4
CPUs). Checks: `tests/test_p4_demos.py` (25 tests).

Common conventions: daily steps, 252 per year; trades fill at the daily close, which is the
only observed price; cash earns zero; no taxes; costs as stated. All economic comparisons use
**marked-to-market total wealth**.

Benchmark note. An "exposure-matched" benchmark holds one constant weight, equal to the
strategy's average exposure **across all paths and days**. An earlier draft matched each path
to its own realised average exposure. That uses hindsight: a grid holds more stock on paths
that fell, so a path-by-path match loads the benchmark into the losing paths and makes the
grid look about 10 percentage points better than it is. The ensemble-level match is fixed
before the paths are seen and is the one reported.

---

## D0. Under a martingale, no rule changes expected wealth [T, S-e]

GBM with zero drift (a martingale), volatility 30%, one year, 20,000 paths.

| Rule | Mean terminal wealth (SE) | Median | 5th percentile | Median max drawdown |
|---|---|---|---|---|
| Buy-and-hold | 1.0019 (0.0022) | 0.961 | 0.584 | 28.8% |
| Constant mix 50%, daily | 1.0010 (0.0011) | 0.991 | 0.773 | 15.2% |
| Grid, 5% spacing, 10 levels | 1.0000 (0.0006) | 1.014 | 0.830 | 3.0% |
| Trailing stop 15%, 21-day cooldown | 1.0020 (0.0020) | 0.954 | 0.631 | 26.4% |
| DCA, 12 monthly tranches | 1.0004 (0.0013) | 0.982 | 0.730 | 18.4% |

Every mean is within two standard errors of 1.000, as §3 of `MATH_FOUNDATIONS.md` requires.
The rules differ only in how they spread the same expected wealth across paths. The grid's
median is the highest because it earns small amounts on most paths; 85% of grid paths show a
positive realised profit, yet 23% end below the starting capital, and its average exposure is
low, so its drawdown numbers mostly reflect holding little stock.

---

## D1. The one-cycle identity, and what happens without the recovery [T]

Stock falls by `x`, the portfolio rebalances to weight `w`, the stock returns to its start.

| w | x | Formula `1 + w(1−w)x²/(1−x)` | Direct simulation | If the move repeats: rebalanced | If the move repeats: buy-and-hold |
|---|---|---|---|---|---|
| 0.5 | 10% | 1.00278 | 1.00278 | 0.9025 | 0.9050 |
| 0.5 | 20% | 1.01250 | 1.01250 | 0.8100 | 0.8200 |
| 0.5 | 30% | 1.03214 | 1.03214 | 0.7225 | 0.7450 |
| 0.5 | 50% | 1.12500 | 1.12500 | 0.5625 | 0.6250 |
| 0.5 | −20% (up then back) | 1.00833 | 1.00833 | 1.2100 | 1.2200 |

The gain needs the reversal. When the same move repeats instead, rebalancing ends behind
buy-and-hold in every row, by more as the move grows: it bought before the second fall, or sold
before the second rise.

---

## D2. Constant mix wins in oscillation and loses in trends [S-c, S-e]

Deterministic one-year paths, 50% risky weight, daily rebalancing, no costs.

| Path | Constant mix | Buy-and-hold 50/50 | Asset alone |
|---|---|---|---|
| ±10% monthly oscillation, ends flat | **1.0141** | 1.0000 | 1.0000 |
| Steady rise of 50% | 1.2248 | **1.2500** | 1.5000 |
| Steady fall of 40% | 0.7747 | **0.8000** | 0.6000 |
| Rise of 50% with ±10% oscillation | 1.2421 | **1.2500** | 1.5000 |

Constant mix beats buy-and-hold only on the path that oscillates without going anywhere. In
either trend it loses, including the falling trend, where it keeps buying. Adding oscillation
to the rising trend narrows the gap but does not close it.

Stochastic version: an asset with zero expected log growth (`μ = σ²/2`, `σ = 40%`, its median
price stays flat), 10 years, monthly rebalancing, 5,000 paths.

| | Constant mix 50% | Buy-and-hold 50/50 | Theory |
|---|---|---|---|
| Mean annual log growth | **2.00%** (SE 0.09) | 1.75% (SE 0.10) | constant mix: σ²/8 = 2.00% |
| Median terminal wealth | **1.224** | 1.001 | |
| Mean terminal wealth | 1.498 | **1.631** | 1.492 / 1.613 |
| 5th percentile | 0.420 | **0.560** | |
| P(max drawdown ≥ 30%) | 94.5% | 99.6% | |

"Volatility harvesting" is real in the median and in log growth, and it is paid for with lower
expected wealth and a worse left tail. Buy-and-hold keeps half its money in cash forever, which
is the floor its 5th percentile reflects; constant mix keeps buying the falling asset.

---

## D3. A grid can book profits while wealth falls [S-c, S-e]

A long-only geometric grid: 10 levels spaced 5% apart below the starting price, each worth 10%
of capital; it starts in cash, buys a lot when the close reaches an empty level, and sells that
lot one level higher. When every level is filled, it has no cash left (cash exhaustion).

**Constructed path** (`p4_grid_realized_vs_wealth.png`): the price halves over two years with a
±5% oscillation every 15 days.

| | Value |
|---|---|
| Asset at the end | 0.486 of its start |
| Completed round trips | 20 |
| Cumulative realised profit | **+13.1%** of capital |
| Unrealised loss on held lots | −34.4% |
| Total wealth change | **−21.3%** |
| Cash exhausted | yes |

![Grid realised profit versus marked-to-market wealth](figures/p4_grid_realized_vs_wealth.png)

Every closed trade made money. The account lost a fifth of its value. A record of closed trades
alone would show a 100% win rate.

**Many paths** (two years, 10,000 paths per environment; matched benchmark = constant weight
at the grid's ensemble-average exposure, rebalanced daily).

| Environment | Grid mean wealth | Matched mean | Grid 1st pct | Matched 1st pct | Mean log gap vs matched (SE) | P(realised > 0) | P(realised > 0 and wealth < start) | P(cash exhausted) |
|---|---|---|---|---|---|---|---|---|
| Martingale, σ 40% | 0.999 | 0.998 | 0.362 | 0.687 | −1.8% (0.2) | 93% | 29% | 44% |
| 6% premium, σ 40% | 1.026 | 1.030 | 0.408 | 0.745 | −1.7% (0.2) | 91% | 22% | 38% |
| Mean-reverting around a fixed level (half-life 20 days) | **1.152** | 1.010 | 1.043 | 0.995 | +13.1% (0.04) | 100% | 0% | 0% |
| Mean-reverting around a level falling 30% a year | 0.955 | 0.785 | 0.764 | 0.704 | +19.2% (0.05) | 100% | 70% | 100% |

Reading the table:

- **Martingale and premium worlds.** The grid has the same expected wealth as a constant
  position of the same average size, a lower typical log outcome, and a much worse 1% tail
  (0.36 against 0.69). Its worst 1% loss is about five times its average realised profit.
  This is the short-convexity profile in `MATH_FOUNDATIONS.md` §6.
- **Genuine mean reversion around a stable level.** The grid earns a large, reliable profit.
  The mechanism is the mean reversion, which is a forecastable property of returns. A grid
  is one crude way to trade it.
- **Mean reversion around a falling level.** The grid beats a constant position of the same
  average size, because it starts in cash and builds its position late, but it still loses
  money, books profits on every path, and runs out of cash on all of them. Oscillation does
  not protect against a moving equilibrium.

---

## D4. Stop-losses: lower drawdown, lower growth, unless returns are persistent [S-e]

Fully invested; exit at the close when the price falls a set fraction below its peak since
entry; wait 21 sessions in cash, then re-enter. 10 bp per side. Ten years, 5,000 paths.
Matched benchmark = constant weight at the stop rule's ensemble-average exposure.

| World | Rule | Mean annual log growth | Median max DD | Stops per year | Avg exposure | vs matched, pp/yr (SE) | vs buy-and-hold, pp/yr (SE) | Matched: median max DD |
|---|---|---|---|---|---|---|---|---|
| i.i.d., 6% premium, σ 20% | buy-and-hold | 4.11% | 43.8% | | 100% | | | |
| | 10% trailing | 3.00% | 41.8% | 2.1 | 83% | **−0.68 (0.04)** | −1.11 (0.04) | **37.4%** |
| | 20% trailing | 3.81% | 43.3% | 0.6 | 95% | −0.20 (0.02) | −0.30 (0.02) | 42.2% |
| i.i.d., 6% premium, σ 40% | buy-and-hold | −2.28% | 78.1% | | 100% | | | |
| | 10% trailing | −2.43% | 69.4% | 5.1 | 57% | **−3.08 (0.09)** | −0.16 (0.12) | **54.8%** |
| | 20% trailing | −2.30% | 75.2% | 2.1 | 83% | −1.58 (0.07) | −0.03 (0.08) | 70.0% |
| Regime switching (bull 15%/15%, bear −25%/35%) | buy-and-hold | 4.92% | 47.6% | | 100% | | | |
| | 10% trailing | **5.93%** | **38.7%** | 1.8 | 85% | **+1.47 (0.04)** | +1.01 (0.05) | 42.0% |
| | 20% trailing | 5.48% | 43.9% | 0.6 | 95% | +0.69 (0.03) | +0.56 (0.03) | 45.9% |

![Stop rules against exposure-matched benchmarks](figures/p4_stops_vs_matched.png)

Three findings, each matching Kaminski and Lo (2014):

1. **With i.i.d. returns a stop costs growth.** It does reduce the median drawdown relative to
   buy-and-hold, but simply holding less stock all the time reduces it further, and loses less
   growth. At σ 20%, the 10% stop has median drawdown 41.8%; the constant 83% position has
   37.4% and 0.68 pp a year more growth.
2. **At high volatility, a stop looks harmless against buy-and-hold** (−0.16 pp) because
   holding 100% of a 40%-volatility asset is itself costly in log terms; against the matched
   position it loses 3.1 pp a year. Comparisons against buy-and-hold flatter any rule that
   reduces average exposure.
3. **With persistent regimes, the stop pays.** It exits early in bear regimes, which last
   long enough to make the exit worthwhile, and beats both buy-and-hold and the matched
   position. The value comes from the regime persistence, which is a forecastable property of
   returns. The rule has no edge without it.

---

## D5. Adjustment speed toward a moving target [S-e]

Excess return `r_t = s_{t−1} + e_t`; the signal `s` follows an AR(1) with half-life 5 or 60
days and explains 0.5% of daily variance; the target weight is `0.5 + s / (γ σ_e²)` with
`γ = 3`, clipped to [0, 1]; the position moves a fraction `α` of the way each day, optionally
only when the gap exceeds a 10-point band. 2,000 paths × 10 years. The number reported is the
arithmetic mean annual excess return of the position net of costs (not log growth).

| Signal half-life | Cost per side | α = 1 | α = 0.5 | α = 0.2 | α = 0.1 | α = 0.05 | α = 0.02 | Static 50% |
|---|---|---|---|---|---|---|---|---|
| 5 days | 5 bp | **6.96%** | 6.77% | 5.30% | 3.81% | 2.43% | 1.19% | 0.08% |
| 5 days | 20 bp | 0.84% | 3.07% | **3.29%** | 2.59% | 1.73% | 0.88% | 0.08% |
| 60 days | 5 bp | 8.18% | **8.31%** | 8.15% | 7.77% | 7.06% | 5.51% | 0.03% |
| 60 days | 20 bp | 6.38% | 7.24% | **7.52%** | 7.32% | 6.76% | 5.33% | 0.03% |

Turnover per year at α = 1: 41 (fast signal) and 12 (slow signal); at α = 0.2: 13 and 4.2.

- Full adjustment is best only when costs are low relative to the signal's speed.
- With a fast signal and 20 bp costs, moving a fifth of the way each day earns four times as
  much as full adjustment: partial adjustment smooths the noisy part of the target.
- With a slow signal, the penalty for slow adjustment is small over a wide range of α; the
  slow signal tolerates slow trading, as Gârleanu and Pedersen predict.
- The fixed 10-point band lowered net return in every cell here; a band sized to costs and
  signal speed is an experiment, not a default.

This is the most encouraging demo for Phase 4: it is the one place where position management
adds value without any extra forecast, by spending less to follow the same forecast.

---

## D6. Lump sum versus dollar-cost averaging an existing sum [S-e]

One year, 20,000 paths, σ 16%, DCA invests the remaining cash in 12 equal steps 21 sessions
apart.

| World | P(lump sum ends ahead) | Lump sum mean / median / 5th pct | DCA mean / median / 5th pct |
|---|---|---|---|
| 6% premium | 59.6% | 1.061 / 1.048 / 0.805 | 1.033 / 1.026 / 0.875 |
| Martingale | 46.9% | 1.000 / 0.987 / 0.759 | 1.000 / 0.994 / 0.848 |

DCA of an existing sum is a lower average exposure during the deployment year. With a positive
premium it gives up expected return in exchange for a narrower distribution; under a martingale
the means are equal. Vanguard's historical study (Finlay and Zorn 2023) reports lump sum ahead
in about 68% of rolling one-year windows for a 100% equity portfolio, larger than our 60%
because realised equity returns in their sample were higher than the 6% assumed here.

---

## What the demonstrations establish

| Retail intuition | Demo | Verdict |
|---|---|---|
| "Rebalancing harvests volatility for free." | D0, D2 | False in expectation; it buys median growth with mean and left tail. |
| "A grid that wins most trades is profitable." | D3 | False; realised profit and wealth can move in opposite directions. |
| "Stops limit losses and improve returns." | D4 | Gaps defeat the limit (tested in `tests/test_p4_demos.py`); returns improve only with persistence. |
| "Buying dips beats buying now." | D6 | False on average with a positive premium. |
| "Trade toward the target as fast as possible." | D5 | False when costs are material; slow adjustment earns more net. |

These are illustrations of mechanisms. Phase 4's synthetic experiments (see
`EXPERIMENTAL_DESIGN.md`) are where mechanisms are measured with frozen protocols.
