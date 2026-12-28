# Experiment 3: mathematical foundations of dynamic trading with finite capital

Status: research note, Phase 4 Experiment 3, 2026-12-28. Every number marked **[E#]** is computed by
`scripts/p4e3_math_checks.py` and stored in `results/math_checks.json`; the small examples can also be
checked by hand. Evidence class: **theory** (derivations) and **exact or Monte Carlo calculation** on
toy models. Nothing here is empirical evidence about real markets.

## 1. Setup and notation

One risky asset with price `S_t`, cash earning `r` (continuous, per year). A strategy holds `θ_t`
shares chosen with information available at `t` (predictable). Wealth `W_t = C_t + θ_t S_t`.

**Self-financing with costs.** Over a step `[t, t+1]`:

```
W_{t+1} = W_t (1 + r_d) + θ_t (S_{t+1} - S_t (1 + r_d)) - κ |θ_{t+1} - θ_t| S_{t+1}
```

where `r_d` is the per-step cash rate and `κ` the one-way proportional cost (spread plus
commission). With weight `w_t = θ_t S_t / W_t` and simple return `R_{t+1}`:

```
W_{t+1} / W_t = 1 + r_d + w_t (R_{t+1} - r_d) - cost_t.
```

No external cash, no leverage (`0 ≤ w_t ≤ 1`), no shorting. In continuous time with
`dS/S = (r + μ) dt + σ dZ` (μ = **excess** arithmetic drift over cash):

```
dW / W = r dt + w (μ dt + σ dZ)        (before costs)
d ln W = (r + w μ - w² σ² / 2) dt + w σ dZ.
```

**Discounted wealth.** Let `B_t = e^{rt}` and `W̃ = W/B`, `S̃ = S/B`. Then `dW̃ = θ_t dS̃` (before
costs): discounted wealth is the gains process of `S̃`. This one line carries most of the results.

### 1.1 Three different "no-drift" processes (and why the cash rate matters)

These are routinely confused. They differ by exactly the cash rate and the volatility term.

| Name | Condition | Meaning | μ at r = 2%, σ = 18% |
|---|---|---|---|
| Discounted martingale | μ = 0 | `E[S_T] = S_0 e^{rT}`: risky asset earns the cash rate on average | 0 |
| Price martingale | r + μ = 0 | `E[S_T] = S_0`: price flat on average, **worse** than cash | −2.00% |
| Zero log drift | r + μ − σ²/2 = 0 | median price flat; mean price rises at σ²/2 | −0.38% **[E2]** |

"The price goes nowhere in the long run" usually describes zero log drift (the median path is flat).
That asset still has positive arithmetic drift σ²/2 in nominal terms, but a **negative** excess drift
whenever `σ²/2 < r`. Experiment 3 always states μ as excess over cash (`results` use rf = 2%).

## 2. Ten questions

### Q1. Can volatility alone create positive expected excess wealth?

**No.** If `S̃` is a martingale (μ = 0), then for any bounded predictable `θ`, `W̃` is a martingale
(a discrete stochastic integral of a martingale), so `E[W_T] = W_0 e^{rT}` before costs and
`E[W_T] < W_0 e^{rT}` after any positive cost. This holds for every rule: dip buying, grids,
rebalancing, stops, any frequency, any size, any information that does not predict `S̃`. It needs no
distributional assumption (fat tails, GARCH, regime-switching volatility all keep it), only that the
discounted price is a martingale with respect to the trader's information.

Monte Carlo check (200,000 paths, ±10% steps with mean zero, rf = 0) **[E3]**: a deviation rule ends
at mean wealth 1.00055 (SE 0.00123); a dip rule (all in below the start, cash above) at 1.00101
(SE 0.00100). Both equal 1 within sampling error. The dip rule's median is exactly 1.0 and it gains
on only 49.8% of paths.

What volatility *can* change is the **shape** of the distribution (median, log growth, tails) at a
fixed mean. Section Q2.

### Q2. Can rebalancing raise geometric growth without raising expected terminal wealth?

**Yes, and under positive drift it usually lowers expected wealth while raising median wealth.**

For a constant mix `w` under geometric Brownian motion:

```
g_CM(w) = r + w μ - w² σ² / 2                 (log growth, per year)
E[W_T]_CM = W_0 exp((r + w μ) T)
```

Buy-and-hold starting at weight `w` (`w` of wealth in the asset, never traded):

```
E[W_T]_BH(w) = W_0 e^{rT} (1 - w + w e^{μT}).
```

By convexity of `x ↦ e^{x μ T}`, `e^{wμT} ≤ 1 − w + w e^{μT}`: the constant mix has the **lower** mean
whenever μ ≠ 0. Its log growth is higher than the weighted average of the two assets' log growths by
the "rebalancing bonus" `w(1−w) σ²/2`. The bonus is a median effect bought with a lower mean.

**Shannon's demon, exact** **[E1]**. A coin doubles or halves the asset each period (prob 1/2),
cash earns 0, 10 periods.

| | Mean wealth | Median wealth |
|---|---|---|
| Buy-and-hold (100%) | 1.25^10 = 9.313 | 1.000 |
| 50/50 rebalanced each period | 1.125^10 = 3.247 | 1.5^5 × 0.75^5 = 1.802 |

Hand check: per period the asset's mean factor is (2 + 0.5)/2 = 1.25; the 50/50 mix gives
1.5 or 0.75, mean 1.125, geometric mean √(1.5 × 0.75) = 1.0607, so log growth 0.0589 per period.
The mix beats buy-and-hold on 62.3% of paths and loses about two thirds of the mean.
Bouchey et al.'s CFA Institute post uses the same coin; its comment thread notes the mean point
(see `LITERATURE_REVIEW.md`).

**The demon against cash.** Under zero log drift (Section 1.1), `g(w) = r + w(σ²/2 − r) − w²σ²/2`,
maximised at `w* = 1/2 − r/σ²` (clipped to [0, 1]). At r = 2%, σ = 18%: w* < 0, so the best long-only
choice is **cash** (log growth 2.0% vs 1.405% for 50/50 and 0% for 100%) **[E2]**. The demon beats
cash only if `σ > √(2r) = 20%`; the gain is `(σ²/2 − r)² / (2σ²)`:

| σ | Best weight | Log-growth gain over cash |
|---|---|---|
| 30% | 0.278 | 0.35% per year |
| 60% | 0.444 | 3.56% per year |
| 80% | 0.469 | 7.03% per year |

Under a **price** martingale (μ = −r) the 100% asset has log growth −σ²/2 = −1.62% and the 50/50
mix +0.595%, both below cash at 2.0% **[E2]**.

So "harvesting volatility from a flat-median asset" pays in the median only when volatility is very
high relative to the cash rate, and it never raises expected wealth above cash.

### Q3. When does a strategy beat buy-and-hold just by holding a different average exposure?

Always check this first. If the excess drift is μ > 0, expected wealth rises with average exposure;
a strategy that holds less than 100% loses mean wealth to buy-and-hold even with no timing at all.
If μ < 0 (falling markets, impairment, price-martingale assets), any strategy that keeps cash
"outperforms" buy-and-hold for the same reason.

Dip-buying strategies start below full exposure and *raise* exposure after declines, so they look
best in markets that fall and stay down for a while (cash was right) or that fall and recover (the
added exposure was bought low). Neither is timing skill until compared to a benchmark with the same
average exposure.

Decomposition used throughout Experiment 3 (annualised mean log growth, paired paths):

```
policy − BH = [BHw − BH]       exposure and cash      (buy the matched exposure once and hold)
            + [EM − BHw]       rebalancing             (constant mix at the matched exposure)
            + [P_gross − EM]   timing                  (policy before costs vs constant mix)
            + [P_net − P_gross] costs
```

`EM` is calibrated on a separate seed to the policy's average exposure, so the timing term is not
fitted on the evaluation paths. Mean reversion is then isolated as `timing − timing in the same
shocks with the reversion removed` (`env3.with_hl(None)`).

### Q4. Does realizing many small profits improve total wealth?

**No.** Total profit is an accounting identity:

```
W_T − W_0 = realized P&L + unrealized P&L + interest − costs     (any cost-basis convention)
```

Selling a winner moves profit from "unrealized" to "realized"; wealth changes only by the cost of
the trade (and tax, outside this model). A strategy can show 100% winning closed trades and lose
money, because the losing lots are never closed. The engine checks this identity on every path
(tolerance about 1e-8) and every report shows realized, unrealized, marked-to-market and
liquidation value separately.

Hand example (grid in Q5, path 100 → 90 → 100 → 90 → 80): realized P&L **+10** on one closed lot,
yet wealth **−40**, because four units are held at 80 **[E4]**.

### Q5. Grid trading and selling convexity

Let the strategy hold `q(S)` shares as a function of price, decreasing in `S` (buy as it falls,
sell as it rises). Define `V(S) = ∫ q(s) ds`, so `V' = q` and `V'' = q' ≤ 0`: **V is concave**.
By Itô's formula, ignoring cash interest and costs:

```
W_T − W_0 = ∫ q dS = [V(S_T) − V(S_0)] + ½ ∫ |V''(S_t)| σ_t² S_t² dt.
              (inventory: concave payoff)   (harvest: grows with realized variance)
```

This is exactly the P&L of a **short-gamma (short straddle) position, delta-hedged**: the harvest is
the theta earned from realized variance; the concave inventory term is the loss on large moves in
either direction (holding many units after a fall, few after a rise). Under a discounted martingale
the two cancel in expectation (Q1): `E[harvest] = V(S_0) − E[V(S_T)] ≥ 0` by Jensen. A grid
**sells the volatility it appears to harvest**. It gains in expectation only if prices oscillate
more, or trend less, than a martingale with the same variance would: that is mean reversion.

**Hand example on a lattice** **[E4]**. Levels 80, 90, 100, 110, 120; hold 2 shares at 100, one more
per level down, one fewer per level up (4 at 80, 0 at 120). The static inventory value relative to
100 is V(80) = −50, V(100) = 0, V(120) = +30; buy-and-hold of 2 shares is linear: −40, 0, +40. Each
completed round trip between adjacent levels adds +10.

| Path | Grid wealth change | Inventory V(S_T) | Round trips × 10 | Buy-and-hold (2 shares) | Realized (LIFO) |
|---|---|---|---|---|---|
| 100, 90, 100, 90, 100, 110, 100 | +30 | 0 | +30 | 0 | +30 |
| 100, 90, 100, 90, 80 | −40 | −50 | +10 | −40 | +10 |
| 100, 110, 100, 110, 120 | +40 | +30 | +10 | +40 | +40 |
| 100, 90, 80 | −50 | −50 | 0 | −40 | 0 |

Martingale check by hand: two ±10 steps with probability 1/2. Ending prices 80, 100, 120 with
probabilities 1/4, 1/2, 1/4: `E[V] = ¼(−50) + ½(0) + ¼(30) = −5`. Round trips happen on up-down and
down-up (probability 1/2), each +10: `E[harvest] = +5`. Total expected gain **0**, as Q1 requires;
after costs it is negative.

### Q6. Finite capital and inventory limits

Finite cash means `q(S)` is bounded: `q ≤ Q_max` below the grid and `q ≥ 0` above. Outside the band
`V` is linear, so the harvest stops while the inventory loss continues: below the grid the book is
a full position with an average cost above the market; above the grid it is cash and misses the rally.
Under a driftless log Brownian motion with σ = 18%, the probability that the price falls at least
25% below a fixed grid's centre at some point is 11.0% within one year, **61.3% within ten years**,
and 22.3% for a 50% fall within ten years (reflection principle, `2Φ(−a/(σ√T))`) **[E5]**. A fixed
grid is therefore not a stationary strategy over long horizons: it either recentres (and realizes
the inventory loss) or stops harvesting. Finite capital also forces a choice of increments: a
progressive dip ladder that spends its cash on the first 30% fall has nothing left for the next 30%.

### Q7. Trading frequency: volatility capture against execution costs

With log spacing `d`, a driftless log price with variance σ² per year crosses `d`-spaced levels
about `σ²/d²` times per year: 8,100 round trips at d = 0.2%, 324 at 1%, 13 at 5% (σ = 18%)
**[E6]**. Two normalisations matter:

* **Fixed size per trade.** Profit per round trip ≈ `d − 2κ`, so the gross-minus-cost harvest per
  year ∝ `(d − 2κ)/d²`, maximised at `d = 4κ` (0.2% at κ = 5 bp) and zero at the break-even
  `d = 2κ` (0.1%) **[E6]**.
* **Fixed inventory range** (the realistic case: total units over the band are set by capital).
  Gross harvest ≈ σ²Q/B independent of spacing (Q = total inventory, B = band width in log), and
  cost ≈ 2κσ²Q/(Bd). Net = (σ²Q/B)(1 − 2κ/d): any spacing well above 2κ keeps most of the gross;
  finer spacing only adds cost.

Neither formula creates expected value under a martingale: they describe how much of the short-gamma
premium survives costs, not whether the premium is positive.

### Q8. Is there an analytically justified optimal interval, spacing or increment?

Only under a specified model and objective.

* **GBM, proportional costs, log or CRRA utility** (Davis–Norman; Gerhold, Muhle-Karbe and
  Schachermayer): the optimal policy is a **no-trade band** around the frictionless weight θ*,
  with total width ≈ `(6 θ*²(1 − θ*)²/γ)^{1/3} κ^{1/3}`, and the welfare cost of costs is
  `O(κ^{2/3})`. Example: θ* = 0.6, κ = 5 bp, γ = 1: width ≈ (6 × 0.0576)^{1/3} × 0.0794 ≈ 5.6
  percentage points, i.e. about ±2.8 pp. The band exists to **save cost while tracking a fixed
  target**; it adds no return over the frictionless constant mix.
* **OU log price, known parameters** (Bertram 2010; Leung and Li 2015; Lipton and López de Prado
  2020): optimal entry and exit thresholds are explicit functions of the half-life, the deviation
  volatility, the cost and the objective (expected return per unit time, Sharpe, or a stopping
  problem with discounting). They require the equilibrium level and the reversion speed.
* **Mean-reversion timing with a linear rule** `w = w̄ − k z`, `z = X/σ_X` (X = deviation of log price
  from fair value, AR(1) coefficient φ per day): expected gain before costs ≈ `k (1 − φ) σ_X` per day
  (× 252 per year). With k = 0.2 **[E7]**:

| Half-life (days) | Deviation vol (annual innovation) | σ_X | Gain per year |
|---|---|---|---|
| 20 | 15% | 0.037 | 6.27% |
| 60 | 15% | 0.063 | 3.62% |
| 250 | 15% | 0.127 | 1.77% |
| 60 | 5% | 0.021 | 1.21% |

Hand check (hl 60, 15%): φ = 0.5^{1/60} = 0.98851, 1 − φ = 0.01149; σ_X = (0.15/√252)/√(1 − φ²) =
0.00945/0.1512 = 0.0625; gain = 0.2 × 0.01149 × 0.0625 × 252 = 0.0362. This is an **oracle**
number (true fair value and φ); Experiment 3 measures how much survives estimation (Section 6.6).

### Q9. What information does an optimal policy need?

The timing gain of any policy against its constant-mix twin is

```
E[Σ_t (w_t − w̄)(m_t − m̄)],      m_t = E[R̃_{t+1} | F_t]  (conditional excess return)
```

so the policy needs **the conditional mean**, not volatility: the sign and rough size of `m_t`, and
how it co-moves with what the trader can see. For mean reversion that means the level of fair value
(to measure the deviation) and the reversion speed (to scale the response and decide when a fall is
an opportunity rather than a new level). For permanent breaks it also needs to tell a deviation
from a change in fair value, which is the hard part (Part 7). Volatility forecasts only matter for
sizing and cost control (Kelly: `w* = m/σ²`).

### Q10. What survives model misspecification?

Robust (no parametric model needed):

1. Under a discounted martingale every strategy has expected excess wealth ≤ 0 after costs (Q1).
2. Realized P&L is not economic P&L (Q4).
3. Any price-dependent buy-low/sell-high rule is short convexity; its gain needs negative serial
   dependence (Q5, a pathwise identity).
4. Rebalancing trades mean for median under positive drift (Q2, convexity argument).
5. Exposure differences must be removed before calling anything timing (Q3).

Fragile (depend on the model): optimal grid spacing, band width, thresholds, the OU-optimal entry
and exit levels, the size of the mean-reversion gain, and the value of averaging down.

## 3. Two further hand examples

**Averaging-in (Ernie Chan's example)** **[E9]**. Budget $4; a futures price has fallen to $2 and
will revert to $3; with probability p it first dips to $1. Expected profits: (A) averaging in, 1
contract at $2 and 2 more at $1 if the dip comes, `1 + 4p`; (B) all in now, 2 contracts at $2, `2`;
(C) all on the dip, 4 contracts at $1, `8p` (nothing bought otherwise). At p = 0.1: 1.4 / 2.0 / 0.8;
at p = 0.25: 2 / 2 / 2; at p = 0.5: 3 / 2 / 4. Because `A = (B + C)/2`, averaging in is never
strictly best: it hedges ignorance of p, and beats "all now" only when p > 1/4.

**One structural break against years of harvest** **[E8]**. Suppose a dip or grid book earns h per
year of harvest and holds inventory I (fraction of wealth) that suffers a permanent loss L when a
break arrives at rate λ per year. Expected net per year ≈ `h − λ I L`.

| h | I | λ | L | Net per year |
|---|---|---|---|---|
| 2% | 30% | 0.05 | 50% | +1.25% |
| 2% | 30% | 0.10 | 70% | −0.10% |
| 1% | 50% | 0.05 | 50% | −0.25% |

One break with I = 30% and L = 50% removes 0.15 of wealth, **7.5 years** of a 2% harvest. The
inventory size at the moment of the break, not the average inventory, is what matters, and dip
strategies hold the most inventory exactly when a break has just happened.

## 4. What this predicts for the simulations

1. Group A (no predictability): no policy beats its matched constant mix in mean log growth by more
   than costs; median-raising effects appear with lower mean wealth.
2. Group B (mean reversion): timing gains scale with `(1 − φ) σ_X` and fall with estimation error;
   continuous deviation rules should capture more than discrete grids for the same turnover.
3. Group C/D (trends, breaks): inventory strategies lose relative to matched exposure; losses scale
   with inventory at the break.
4. Group E (hidden regimes): gains depend on the share of time in reversion and on how quickly the
   rule stops buying after a regime change.

The exploration and confirmation results test these predictions on synthetic paths only.
