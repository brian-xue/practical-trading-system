# Experiment 3: strategy taxonomy and market catalog

Code: `src/pts/portfolio/position/policies3.py` (policies), `env3.py` (markets),
`inventory.py` (execution and accounting), `exp3.py` (the catalog below). All policies are causal:
they see only past closes and opens, their own book and fills. The two `ORACLE_*` policies read the
hidden state and are reported separately as theoretical upper benchmarks.

## 1. Economic mechanism of each family

| Family | What it does | Where a gain could come from | Where it loses |
|---|---|---|---|
| 4A baselines | Hold, cash, constant mix, DCA | Exposure to the premium; rebalancing (median, not mean) | Exposure to drawdowns |
| 4B dip buying | Core weight plus tranches bought at drawdown thresholds, sold on recovery | Mean reversion after declines; added exposure bought low | Breaks and long declines: maximal inventory at the worst time; lower average exposure in up-trends |
| 4C grids | Buy a unit per level down, sell a unit per level up | Oscillation (short-gamma harvest, MATH Q5) | Trends either way; leaving the grid |
| 4D core plus tactical | A fixed core, a smaller grid or dip sleeve | Same as 4B/4C on a smaller book; keeps trend participation | Same, scaled by the sleeve |
| 4E continuous | Target weight falls with the estimated deviation from fair value; no-trade band | Mean reversion with sizing proportional to the signal | Estimation error of fair value; breaks |
| 4F | Constant mix whose purchases pause in a 12-month downtrend (Man Group "strategic rebalancing" idea) | Avoids buying into persistent declines | Misses rebounds; whipsaw |
| Oracles | Growth-optimal weight from the true model | Upper bound of what the information could be worth | Not implementable |

## 2. Policy catalog (39 policies)

Default parameters are set once from the mathematics and the earlier experiments, not tuned on
results. Capital $100,000, fractional shares unless stated.

| Name | Family | Parameters |
|---|---|---|
| BH | 4A | 100% bought at the first open, held |
| CASH | 4A | 0% |
| CM60_monthly | 4A | 60% constant mix, rebalanced every 21 sessions |
| CM60_band5 | 4A | 60%, rebalanced when the weight drifts more than 5 pp |
| DCA12 | 4A | 100% target invested in 12 monthly tranches, then held |
| DIP_peak_dollar | 4B | Core 50%; tranches of 15% of capital at drawdowns of 10/20/30% from the running peak; each sold when the drawdown recovers to 2.5% |
| DIP_peak_share | 4B | As above, tranche fixed in shares at the initial price |
| DIP_proportional | 4B | Extra weight = 25% × drawdown / 10%, capped at 100% |
| DIP_vol_adjusted | 4B | Thresholds scaled by EWMA vol / 18% |
| DIP_moving_avg | 4B | Decline measured from the 200-session average; thresholds 8/15/25% |
| DIP_fair_value | 4B | Decline from an EWMA fair value of log price (half-life 126); 8/15/25% |
| DIP_average_down | 4B | Tranches never sold (pure averaging down) |
| DIP_cash_reserve | 4B | 20% of capital never spent |
| DIP_inventory_cap | 4B | Total exposure capped at 80% |
| DIP_trend_gate | 4B | No new tranche while the 12-month return is negative |
| DIP_invalidate45 | 4B | Drawdown over 45%: sell all tranches, no new ones until recovery |
| GRID_geo_fixed | 4C | Geometric, 5% spacing, 5 levels each side, all capital in the grid (starts 50% invested), resting limit orders 2 levels deep |
| GRID_arith_fixed | 4C | As above, arithmetic levels |
| GRID_geo_close | 4C | Target units from the close, market order next open |
| GRID_recenter | 4C | Rebuilt around the close when the price leaves the range |
| GRID_moving_center | 4C | Centre = EWMA of price (half-life 63), close-based |
| GRID_vol_scaled | 4C | Spacing = EWMA daily vol × √21 at each recentre |
| GRID_asymmetric | 4C | Buys every 5%, sells every 10% |
| GRID_inventory_cap | 4C | At most 7 of 10 units |
| GRID_invalidate | 4C | 10% below the lowest level: sell all, pause 63 sessions, recentre |
| GRID_tight | 4C | 2% spacing, 10 levels each side |
| CORE50_grid / CORE70_grid / CORE90_grid | 4D | Core 50/70/90% held; the rest in a 5% grid |
| CORE70_dip | 4D | Core 70%; dip tranches of 10% |
| DEV_linear | 4E | w = 0.6 − 0.2 z, z = deviation of log price from an EWMA fair value (half-life 126) in units of its EWMA sd; 5 pp no-trade band |
| DEV_convex | 4E | w = 0.6 − 0.1 sign(z) z² |
| DEV_wide_band | 4E | 15 pp no-trade band |
| DEV_gated | 4E | No weight increase while the 12-month return is negative |
| DEV_core80 | 4E | w = 0.8 − 0.15 z |
| KELLY_estimated | 4E | Half Kelly from a rolling 504-session AR(1) of log price (reversion shrunk 50% toward none) and a 4% drift prior |
| CM60_trend_gated | 4F | 60% target, purchases paused in a 12-month downtrend |
| ORACLE_kelly | oracle | Half Kelly from the true conditional mean and variance |
| ORACLE_stale_params | oracle | True deviation, but the half-life and drift of the state at the start of the path |

Extra variants used only in the mechanism experiments (Part 6, `scripts/p4e3_mech.py`): daily,
weekly and monthly versions of the deviation rule and the close-based grid (`Every` wrapper),
`OracleDev` (the deviation rule with the true fair value), invalidation thresholds 25–60%,
grid spacings 1–10%.

## 3. Market catalog (31 environments)

Log price = fundamental F + deviation X + overlay O. F is a random walk with excess drift μ over
cash (rf = 2%); X is an AR(1) with half-life `hl` and innovation vol `x_vol` (annualised), absent
when `hl` is None; overlays are deterministic shapes in **log** units placed at random times. A
quarter of the diffusion variance falls overnight. 252 warm-up sessions, then 10 years.

| Group | Name | Description |
|---|---|---|
| A | A1_disc_martingale | μ = 0 (earns the cash rate on average) |
| A | A2_iid_premium | μ = 6%, σ = 18% |
| A | A3_price_martingale | μ = −2% (price flat on average) |
| A | A4_zero_log_drift | μ = −0.38% (median price flat) |
| A | A5_fat_tails | Student-t (4 dof) shocks, μ = 6% |
| A | A6_garch | GJR-GARCH volatility clustering, μ = 6% |
| A | A7_regime_vol | Hidden calm/stress volatility regimes (0.7× / 1.8×), μ = 6% in both |
| B | B1_stable_value | Fundamental nearly fixed (3% vol), μ = 0, deviation hl 60, 25% |
| B | B2_growing_value | Fundamental 12% vol, μ = 6%; deviation hl 60, 20% |
| B | B3_weak_mr | hl 250, 12% |
| B | B4_strong_mr | hl 15, 30% |
| B | B5_time_varying_mr | Hidden switching between reversion (hl 40) and none |
| C | C1_up_momentum | Persistent drift shocks (trend component) |
| C | C2_down_trend | μ = −12% |
| C | C3_momentum_then_reversal | Momentum for half the path, then reversion |
| C | C4_temporary_bear | 45% log fall over 180 sessions, recovery over 360 |
| C | C5_equilibrium_shift | Permanent fair-value jumps, 0.25 per year, mean −25% |
| C | C6_permanent_impairment | 60% log fall over 60 sessions, no recovery |
| C | C7_repeated_breaks | 0.5 breaks per year, mean −15% |
| C | C8_mr_disappears | Reversion until 45% of the path, then none |
| C | C9_mr_to_momentum | Reversion, then momentum with zero drift |
| D | D1_overnight_crash | 35% log fall in one overnight gap, recovery over 120 sessions |
| D | D2_intraday_crash | Same fall inside one session |
| D | D3_slow_decline | 60% log decline over 750 sessions, permanent |
| D | D4_false_recoveries | 55% net fall in four legs with 60% bounces |
| D | D5_vol_expands_in_declines | Strong leverage effect (GJR γ = 0.20) |
| D | D6_suspension_illiquidity | Suspensions (0.5 per year, 5 sessions), spreads widen ×(1 + 4 × drawdown/50%), 50% overnight crash |
| D | D7_delisting | 15% chance per path of delisting at 3% of the last price |
| E | E1_hidden_mr_trend_distress | Hidden reversion / trend / distress (−25%, double vol, −15% entry jump) |
| E | E2_hidden_mr_on_off | Hidden reversion on and off |
| E | E3_mr_with_rare_impairment | Reversion with a rare absorbing impairment (−50% jump) |
