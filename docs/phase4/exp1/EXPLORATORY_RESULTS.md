# Experiment 1 — Exploratory results (Stage B)

Evidence type: **synthetic, exploratory**. 300 paired paths per cell, seed 20261227, formal
timeline (decide at close t, fill at the next open). Paired standard errors against the weekly
baseline are 0.15–0.26 pp. These results chose the confirmation candidates; they are not the
evidence for any claim. Full output: `results/exploration.json` (103 cells).

Notation: log growth is annualised log growth of marked-to-market wealth, in %. "A5" is the
Phase 3 policy (full move to target every fifth session). Unless the name says weekly or
monthly, a rule decides **every session**, so it should be compared with daily immediate (A1)
as well as with A5.

## 1. Main findings

1. **Following the target every day is ruinous at realistic costs.** Daily immediate gains
   1.9 pp over weekly at 0 bp but loses 5.8 pp at 5 bp and 28.8 pp at 20 bp, with turnover of
   195× a year. Weekly rebalancing is already a large implicit buffer.
2. **The right speed depends mostly on cost and on how long the signal lasts.** With the base
   6.6-session signal: at 0–1 bp fast adjustment wins; at 5 bp weekly full rebalancing or
   partial 0.2–0.33; at 10–20 bp monthly rebalancing or partial 0.05–0.1; at 50 bp the slowest
   rules. Slower signals push the best rule slower: at half-life 60–120 monthly rebalancing
   wins from 5 bp up.
3. **At equal turnover, discrete lower-frequency rebalancing slightly beats exponential
   partial adjustment** (base, 20 bp: monthly 4.77% at 10.8× vs partial 0.05 4.18% at 9.2×;
   hl60, 5 bp: monthly 11.30% vs partial 0.1 10.93%). Partial adjustment never catches up
   fully with an old target; periodic full rebalancing does.
4. **No-trade bands do not help here.** Bands to target barely reduce daily turnover (195× to
   185× at 5 pp) because about 70% of turnover lands on names entering and leaving the target (and a
   noise-free forecast would cut turnover by about 30%, a separate ablation); drift is under 2% (`TURNOVER_DECOMPOSITION.md`). Bands to the
   boundary cut turnover more but leave residual positions in names whose target became zero:
   gross drifts to 0.85 against a 0.70 target and positions are held for years. Forcing a full
   exit at a zero target restores the exposure (0.57) but brings turnover back to 125×. Every
   band lost to weekly rebalancing at every cost from 5 bp up.
5. **Cost-aware bands (E) and the minimum-benefit rule (I) inherit the band problem.** Both
   drift to 0.85–0.88 gross. Their returns at 20 bp look better than other daily rules only
   because they stop trading and hold more market. Giving the benefit rule the true signal
   persistence made it worse (3.38% vs 5.15% at 5 bp), because it then trades more.
6. **Hysteresis is a weak fix.** Entry and exit thresholds that differ cut daily turnover by
   at most 11% (in 0.5 / out 0: 174×), raise capture, but still lose 4 pp to weekly at 5 bp.
   Combined with partial 0.2 it was within 0.2 pp of weekly.
7. **Asymmetric speeds are exposure bets.** Buying slowly and selling fast holds 0.26 gross
   (3.34%); buying fast and selling slowly holds 1.00 gross (7.82%). Neither difference is a
   timing effect: weekly rebalancing at gross 0.85 and 1.0 earns 9.67% and 10.43%.
8. **Target smoothing duplicates partial adjustment.** A target EWMA is algebraically a
   partial-adjustment rule without drift; a 5-session moving average of targets (tranching)
   is close to weekly rebalancing (8.58% vs 8.55%).
9. **Smoothing the forecast is the largest gain, and it is a forecasting change.** A 5-session
   EWMA of the forecast before sizing earns 12.93% at 5 bp (+4.4 pp over weekly) with lower
   turnover than daily following, because it removes i.i.d. forecast noise before the target
   is built. EWMA 5 + partial 0.5 earns 12.61% at 5 bp and 8.58% at 20 bp (+6.3 pp) at 27×
   turnover. The gain grows with signal half-life (hl120, 20 bp: EWMA 20 16.8% vs weekly 4.7%)
   and nearly disappears when forecast errors are persistent (noise AR 0.9, 5 bp: EWMA 5 9.50%
   vs weekly 9.33%).
10. **The Kalman filter with estimated parameters underperforms a fixed EWMA**, especially at
    20 bp (1.21% alone, 6.03% with partial 0.5, vs 8.58% for EWMA 5 + partial 0.5). Its
    estimated gain follows the noise more closely and trades more.
11. **The ordering is stable across market environments** (volatility levels, clustering,
    jumps, duplicates, correlation stress, signal deterioration): forecast smoothing first,
    weekly or monthly next depending on cost, bands and asymmetric rules last.
12. **In the zero-information control only costs matter.** Monthly beats weekly by 1.7 pp at
    5 bp, purely from lower costs; no policy captures predictable return.
13. **Small accounts change the ranking.** With whole shares at $1,000 partial rules freeze
    (a partial step is less than one share) and a $1 minimum fee destroys every frequently
    trading rule (weekly −21.8%). At $10,000 with a $1 fee, partial rules fall to between −7% and −14% a
    year while weekly falls only from 8.55% to 7.23%. At $100,000 scale effects are negligible.
    *Correction (results v1.1, 2026-12-25): the $1,000 numbers were affected by a rounding error
    that let whole-share orders exceed the 30% cap. Corrected, the ranking changes only with a
    minimum fee: without one, forecast smoothing with partial 0.5 earns 9.7% at $1,000 (v1: 4.4%),
    above weekly's 8.5%; with a $1 fee, partial 0.33 earns −8.6% (v1: +1.7%) and smoothing with
    partial 0.5 −3.4% (v1: +2.4%). The $10,000 and $100,000 numbers move by at most 0.05 pp. See
    `CORRECTIONS_BUGFIX_2026-12-25.md` §4.3.*
    *v1.2 (2026-12-25): the second set of simulator corrections moves these cells by at most
    0.14 pp; the statement is unchanged (`CORRECTIONS_V12_2026-12-25.md` §5).*
14. **A one-session stale forecast costs about 0.7 pp** for weekly rebalancing and 1.3 pp for
    forecast smoothing at 5 bp; the ordering does not change.
15. **Cost misestimation affects only rules that use the cost estimate** (E and I).

## 2. Base cell, all policies (b1)

| Policy | log growth 0 bp | 5 bp | 20 bp | Δ vs A5 at 5 bp (SE) | Δ at 20 bp (SE) | turnover ×/yr | mean gross | pred. capture |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A1 immediate daily | 12.56 | 2.80 | -26.52 | -5.75 (0.22) | -28.84 (0.22) | 195.2 | 0.69 | 10.00 |
| A5 immediate weekly | 10.63 | 8.55 | 2.31 |  |  | 41.6 | 0.69 | 8.23 |
| A21 immediate monthly | 6.93 | 6.39 | 4.77 | -2.16 (0.26) | +2.46 (0.26) | 10.8 | 0.69 | 4.32 |
| B partial 0.05 | 6.01 | 5.55 | 4.18 | -3.00 (0.19) | +1.87 (0.19) | 9.2 | 0.67 | 3.53 |
| B partial 0.1 | 7.80 | 6.90 | 4.22 | -1.65 (0.17) | +1.90 (0.17) | 17.9 | 0.68 | 5.31 |
| B partial 0.2 | 9.64 | 7.89 | 2.63 | -0.67 (0.16) | +0.31 (0.16) | 35.1 | 0.68 | 7.17 |
| B partial 0.33 | 10.80 | 7.92 | -0.73 | -0.64 (0.16) | -3.04 (0.16) | 57.6 | 0.68 | 8.33 |
| B partial 0.5 | 11.59 | 7.17 | -6.09 | -1.38 (0.17) | -8.40 (0.17) | 88.4 | 0.69 | 9.10 |
| B partial 0.75 | 12.20 | 5.32 | -15.35 | -3.23 (0.19) | -17.66 (0.19) | 137.7 | 0.69 | 9.68 |
| C band abs 0.01 to target | 12.56 | 2.83 | -26.42 | -5.73 (0.22) | -28.73 (0.22) | 194.7 | 0.69 | 10.00 |
| C band abs 0.02 to target | 12.55 | 2.89 | -26.15 | -5.67 (0.22) | -28.46 (0.22) | 193.3 | 0.69 | 10.00 |
| C band abs 0.05 to target | 12.46 | 3.28 | -24.31 | -5.27 (0.22) | -26.62 (0.22) | 183.6 | 0.69 | 9.92 |
| C band rel 0.25 to target | 12.46 | 2.90 | -25.81 | -5.65 (0.22) | -28.13 (0.22) | 191.2 | 0.68 | 9.91 |
| C band rel 0.5 to target | 11.72 | 2.73 | -24.26 | -5.82 (0.22) | -26.57 (0.22) | 179.7 | 0.66 | 9.38 |
| D band abs 0.01 to boundary | 11.98 | 3.51 | -21.92 | -5.04 (0.21) | -24.23 (0.21) | 169.3 | 0.71 | 9.37 |
| D band abs 0.02 to boundary | 11.35 | 4.09 | -17.72 | -4.46 (0.20) | -20.03 (0.20) | 145.2 | 0.75 | 8.68 |
| D band abs 0.05 to boundary | 9.27 | 5.05 | -7.64 | -3.50 (0.20) | -9.95 (0.20) | 84.5 | 0.85 | 6.42 |
| E cost band c=0.05 | 12.42 | 3.82 | -16.57 | -4.74 (0.20) | -18.88 (0.20) | 158.6 | 0.73 | 9.11 |
| E cost band c=0.1 | 12.42 | 4.56 | -8.75 | -4.00 (0.20) | -11.06 (0.20) | 125.7 | 0.77 | 8.13 |
| E cost band c=0.2 | 12.42 | 5.29 | 0.98 | -3.26 (0.21) | -1.34 (0.24) | 71.7 | 0.88 | 5.97 |
| E cost band c=0.4 | 12.42 | 5.03 | 3.57 | -3.52 (0.25) | +1.26 (0.26) | 12.9 | 0.99 | 2.47 |
| F forecast EWMA 3 | 15.71 | 12.72 | 3.75 | +4.17 (0.19) | +1.44 (0.19) | 59.8 | 0.69 | 13.30 |
| F forecast EWMA 5 | 15.10 | 12.93 | 6.41 | +4.37 (0.20) | +4.10 (0.20) | 43.4 | 0.69 | 12.58 |
| F forecast EWMA 10 | 13.38 | 11.96 | 7.68 | +3.41 (0.21) | +5.37 (0.22) | 28.5 | 0.69 | 10.81 |
| F forecast EWMA 20 | 11.22 | 10.27 | 7.42 | +1.72 (0.22) | +5.10 (0.22) | 19.1 | 0.69 | 8.56 |
| F target EWMA 3 | 9.75 | 7.93 | 2.47 | -0.62 (0.16) | +0.16 (0.16) | 36.4 | 0.69 | 7.24 |
| F target EWMA 5 | 8.55 | 7.39 | 3.90 | -1.17 (0.16) | +1.59 (0.16) | 23.2 | 0.69 | 6.01 |
| F target EWMA 10 | 6.81 | 6.19 | 4.32 | -2.36 (0.17) | +2.01 (0.17) | 12.5 | 0.69 | 4.24 |
| F target MA 5 (tranching) | 10.69 | 8.58 | 2.25 | +0.02 (0.15) | -0.07 (0.16) | 42.2 | 0.69 | 8.21 |
| F target MA 20 (tranching) | 7.03 | 6.42 | 4.58 | -2.14 (0.17) | +2.26 (0.17) | 12.2 | 0.69 | 4.46 |
| G hysteresis in 0.25 out -0.25 | 12.65 | 4.46 | -20.15 | -4.09 (0.22) | -22.46 (0.22) | 163.8 | 0.68 | 10.20 |
| G hysteresis in 0.5 out 0.0 | 13.23 | 4.53 | -21.59 | -4.02 (0.23) | -23.91 (0.23) | 174.0 | 0.65 | 10.81 |
| G hysteresis in 0.5 out -0.5 | 12.80 | 6.03 | -14.29 | -2.52 (0.21) | -16.60 (0.21) | 135.3 | 0.68 | 10.42 |
| G hysteresis in 0.0 out -0.5 | 12.00 | 4.81 | -16.79 | -3.74 (0.21) | -19.10 (0.21) | 143.8 | 0.70 | 9.56 |
| H asym buy 0.2 sell 1.0 | 6.04 | 3.34 | -4.78 | -5.22 (0.31) | -7.09 (0.31) | 54.1 | 0.26 | 4.94 |
| H asym buy 1.0 sell 0.2 | 12.53 | 7.82 | -6.27 | -0.73 (0.25) | -8.59 (0.26) | 94.1 | 1.00 | 9.42 |
| H asym buy 0.2 sell 0.5 | 7.98 | 5.66 | -1.30 | -2.89 (0.23) | -3.61 (0.23) | 46.4 | 0.41 | 6.32 |
| I benefit gamma=10 | 12.56 | 4.23 | 0.00 | -4.32 (0.26) | -2.31 (0.45) | 5.1 | 0.98 | 1.33 |
| I benefit gamma=25 | 12.56 | 5.15 | 2.98 | -3.40 (0.21) | +0.67 (0.24) | 73.9 | 0.87 | 5.96 |
| I benefit gamma=50 | 12.56 | 4.48 | 2.57 | -4.07 (0.20) | +0.26 (0.25) | 126.5 | 0.77 | 8.10 |
| I benefit gamma=100 | 12.56 | 3.78 | -5.95 | -4.77 (0.20) | -8.27 (0.21) | 158.9 | 0.73 | 9.09 |
| I benefit gamma=25 ORACLE phi | 12.56 | 3.38 | -13.45 | -5.17 (0.21) | -15.76 (0.20) | 174.7 | 0.71 | 9.51 |
| F forecast Kalman (observable) | 14.98 | 11.54 | 1.21 | +2.98 (0.19) | -1.10 (0.22) | 68.9 | 0.69 | 12.63 |
| F forecast Kalman + B partial 0.5 | 13.85 | 11.89 | 6.03 | +3.34 (0.18) | +3.71 (0.19) | 39.2 | 0.68 | 11.48 |
| F forecast Kalman + B partial 0.33 | 12.86 | 11.40 | 7.02 | +2.85 (0.18) | +4.71 (0.18) | 29.3 | 0.68 | 10.50 |
| F forecast Kalman weekly | 10.68 | 9.04 | 4.12 | +0.49 (0.10) | +1.81 (0.10) | 32.8 | 0.69 | 8.42 |
| D band abs 0.01 to boundary, zero exit | 12.37 | 3.41 | -23.50 | -5.14 (0.21) | -25.82 (0.21) | 179.2 | 0.66 | 9.91 |
| D band abs 0.02 to boundary, zero exit | 12.15 | 3.94 | -20.72 | -4.61 (0.21) | -23.03 (0.21) | 164.2 | 0.64 | 9.79 |
| D band abs 0.05 to boundary, zero exit | 11.29 | 5.03 | -13.77 | -3.52 (0.21) | -16.09 (0.21) | 125.3 | 0.57 | 9.21 |
| E cost band c=0.1, zero exit | 12.52 | 4.30 | -14.71 | -4.25 (0.21) | -17.02 (0.21) | 151.9 | 0.62 | 9.62 |
| E cost band c=0.2, zero exit | 12.52 | 5.10 | -7.58 | -3.45 (0.21) | -9.89 (0.24) | 116.7 | 0.55 | 8.93 |
| E cost band c=0.4, zero exit | 12.52 | 4.52 | -3.13 | -4.03 (0.27) | -5.45 (0.31) | 65.8 | 0.36 | 6.45 |
| I benefit gamma=25, zero exit | 12.56 | 5.13 | -0.63 | -3.42 (0.22) | -2.94 (0.41) | 117.6 | 0.55 | 8.99 |
| I benefit gamma=50, zero exit | 12.56 | 4.31 | -5.44 | -4.24 (0.21) | -7.75 (0.27) | 152.3 | 0.62 | 9.65 |
| A5 weekly at gross 0.85 | 12.03 | 9.67 | 2.59 | +1.12 (0.09) | +0.28 (0.09) | 47.2 | 0.82 | 9.32 |
| A5 weekly at gross 1.0 | 13.00 | 10.43 | 2.71 | +1.87 (0.18) | +0.39 (0.18) | 51.5 | 0.94 | 10.12 |
| F forecast EWMA 5 + B partial 0.5 | 13.95 | 12.61 | 8.58 | +4.05 (0.20) | +6.26 (0.20) | 26.9 | 0.69 | 11.43 |
| F forecast EWMA 5 + D band 0.02 | 13.26 | 11.97 | 8.09 | +3.42 (0.20) | +5.78 (0.20) | 25.9 | 0.76 | 10.55 |
| G hysteresis 0.5/0 + B partial 0.2 | 10.11 | 8.35 | 3.06 | -0.21 (0.16) | +0.75 (0.17) | 35.3 | 0.64 | 7.74 |
| band 0.02 then partial 0.5 | 11.10 | 6.83 | -5.98 | -1.72 (0.17) | -8.29 (0.17) | 85.4 | 0.71 | 8.53 |
| B partial 0.2 weekly | 5.65 | 5.27 | 4.13 | -3.28 (0.17) | +1.82 (0.17) | 7.6 | 0.67 | 3.17 |


## 3. Speed, band and smoothing surfaces (b2)

### speed

| env | cost | A1 daily | A5 weekly | A21 monthly | B partial 0.05 | B partial 0.1 | B partial 0.2 | B partial 0.33 | B partial 0.5 | B partial 0.75 | best |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| hl1 | 0 | 12.70 | 6.31 | 3.42 | 3.48 | 4.38 | 5.91 | 7.56 | 9.30 | 11.24 | A1 immediate daily |
| hl1 | 1 | 10.59 | 5.85 | 3.31 | 3.38 | 4.19 | 5.53 | 6.93 | 8.32 | 9.73 | A1 immediate daily |
| hl1 | 5 | 2.12 | 4.02 | 2.87 | 3.00 | 3.41 | 3.99 | 4.38 | 4.42 | 3.71 | B partial 0.5 |
| hl1 | 10 | -8.48 | 1.72 | 2.32 | 2.52 | 2.45 | 2.06 | 1.19 | -0.46 | -3.84 | B partial 0.05 |
| hl1 | 20 | -29.70 | -2.89 | 1.22 | 1.55 | 0.52 | -1.80 | -5.19 | -10.22 | -18.93 | B partial 0.05 |
| hl1 | 50 | -93.59 | -16.76 | -2.09 | -1.34 | -5.27 | -13.38 | -24.35 | -39.56 | -64.33 | B partial 0.05 |
| hl5 | 0 | 12.62 | 10.16 | 6.14 | 5.45 | 7.16 | 9.11 | 10.44 | 11.39 | 12.16 | A1 immediate daily |
| hl5 | 1 | 10.66 | 9.74 | 6.03 | 5.36 | 6.98 | 8.75 | 9.85 | 10.50 | 10.78 | B partial 0.75 |
| hl5 | 5 | 2.80 | 8.05 | 5.60 | 4.99 | 6.25 | 7.33 | 7.52 | 6.93 | 5.23 | A5 immediate weekly |
| hl5 | 10 | -7.03 | 5.93 | 5.05 | 4.52 | 5.35 | 5.55 | 4.60 | 2.46 | -1.72 | A5 immediate weekly |
| hl5 | 20 | -26.72 | 1.69 | 3.96 | 3.60 | 3.53 | 1.99 | -1.24 | -6.47 | -15.61 | A21 immediate monthly |
| hl5 | 50 | -85.98 | -11.07 | 0.67 | 0.81 | -1.93 | -8.70 | -18.77 | -33.31 | -57.39 | B partial 0.05 |
| hl20 | 0 | 12.57 | 11.72 | 10.05 | 8.68 | 10.21 | 11.33 | 11.87 | 12.20 | 12.44 | A1 immediate daily |
| hl20 | 1 | 10.65 | 11.33 | 9.95 | 8.60 | 10.05 | 10.99 | 11.32 | 11.34 | 11.09 | B partial 0.5 |
| hl20 | 5 | 2.95 | 9.75 | 9.54 | 8.25 | 9.37 | 9.65 | 9.09 | 7.90 | 5.69 | A5 immediate weekly |
| hl20 | 10 | -6.67 | 7.77 | 9.04 | 7.82 | 8.52 | 7.98 | 6.31 | 3.60 | -1.07 | A21 immediate monthly |
| hl20 | 20 | -25.95 | 3.81 | 8.03 | 6.95 | 6.83 | 4.63 | 0.74 | -5.02 | -14.60 | A21 immediate monthly |
| hl20 | 50 | -83.97 | -8.10 | 4.99 | 4.36 | 1.75 | -5.44 | -15.98 | -30.90 | -55.27 | A21 immediate monthly |
| hl60 | 0 | 12.58 | 12.30 | 11.77 | 10.91 | 11.74 | 12.22 | 12.42 | 12.52 | 12.58 | B partial 0.75 |
| hl60 | 1 | 10.66 | 11.91 | 11.67 | 10.83 | 11.58 | 11.89 | 11.87 | 11.67 | 11.24 | A5 immediate weekly |
| hl60 | 5 | 3.01 | 10.37 | 11.30 | 10.50 | 10.93 | 10.58 | 9.68 | 8.27 | 5.87 | A21 immediate monthly |
| hl60 | 10 | -6.56 | 8.44 | 10.82 | 10.09 | 10.11 | 8.95 | 6.94 | 4.01 | -0.84 | A21 immediate monthly |
| hl60 | 20 | -25.73 | 4.58 | 9.87 | 9.27 | 8.48 | 5.67 | 1.46 | -4.51 | -14.26 | A21 immediate monthly |
| hl60 | 50 | -83.43 | -7.06 | 7.02 | 6.80 | 3.59 | -4.16 | -15.00 | -30.11 | -54.63 | A21 immediate monthly |
| hl120 | 0 | 12.59 | 12.39 | 12.24 | 11.70 | 12.18 | 12.43 | 12.52 | 12.58 | 12.60 | B partial 0.75 |
| hl120 | 1 | 10.68 | 12.01 | 12.15 | 11.61 | 12.02 | 12.10 | 11.98 | 11.73 | 11.26 | A21 immediate monthly |
| hl120 | 5 | 3.03 | 10.47 | 11.78 | 11.29 | 11.37 | 10.80 | 9.79 | 8.33 | 5.90 | A21 immediate monthly |
| hl120 | 10 | -6.54 | 8.55 | 11.31 | 10.89 | 10.57 | 9.17 | 7.06 | 4.08 | -0.80 | A21 immediate monthly |
| hl120 | 20 | -25.69 | 4.71 | 10.39 | 10.08 | 8.96 | 5.92 | 1.60 | -4.42 | -14.21 | A21 immediate monthly |
| hl120 | 50 | -83.35 | -6.87 | 7.59 | 7.67 | 4.12 | -3.85 | -14.80 | -29.97 | -54.53 | B partial 0.05 |

turnover:
A1 immediate daily: 211.7 ; A5 immediate weekly: 45.9 ; A21 immediate monthly: 11.0 ; B partial 0.05: 9.7 ; B partial 0.1: 19.3 ; B partial 0.2: 38.5 ; B partial 0.33: 63.7 ; B partial 0.5: 97.5 ; B partial 0.75: 150.7 (hl1,0)

### bands

| env | cost | A1 daily | A5 weekly | C band abs 0.01 to target | C band abs 0.02 to target | C band abs 0.05 to target | D band abs 0.01 to boundary | D band abs 0.02 to boundary | D band abs 0.05 to boundary | D band abs 0.01 to boundary, zero exit | D band abs 0.02 to boundary, zero exit | D band abs 0.05 to boundary, zero exit | best |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| hl5 | 0 | 12.62 | 10.16 | 12.62 | 12.60 | 12.51 | 12.03 | 11.39 | 9.27 | 12.43 | 12.20 | 11.31 | C band abs 0.01 to target |
| hl5 | 1 | 10.66 | 9.74 | 10.66 | 10.66 | 10.66 | 10.32 | 9.93 | 8.42 | 10.62 | 10.55 | 10.05 | C band abs 0.01 to target |
| hl5 | 5 | 2.80 | 8.05 | 2.83 | 2.87 | 3.27 | 3.50 | 4.07 | 5.00 | 3.41 | 3.92 | 4.99 | A5 immediate weekly |
| hl5 | 10 | -7.03 | 5.93 | -6.98 | -6.86 | -5.99 | -5.03 | -3.25 | 0.73 | -5.63 | -4.36 | -1.34 | A5 immediate weekly |
| hl5 | 20 | -26.72 | 1.69 | -26.61 | -26.36 | -24.51 | -22.11 | -17.92 | -7.82 | -23.71 | -20.94 | -14.02 | A5 immediate weekly |
| hl5 | 50 | -85.98 | -11.07 | -85.72 | -85.05 | -80.28 | -73.52 | -62.02 | -33.51 | -78.13 | -70.83 | -52.14 | A5 immediate weekly |

turnover:
A1 immediate daily: 196.4 ; A5 immediate weekly: 42.3 ; C band abs 0.01 to target: 195.9 ; C band abs 0.02 to target: 194.5 ; C band abs 0.05 to target: 184.8 ; D band abs 0.01 to boundary: 170.5 ; D band abs 0.02 to boundary: 146.4 ; D band abs 0.05 to boundary: 85.4 ; D band abs 0.01 to boundary, zero exit: 180.5 ; D band abs 0.02 to boundary, zero exit: 165.5 ; D band abs 0.05 to boundary, zero exit: 126.6 (hl5,0)

### smoothing

| env | cost | A1 daily | A5 weekly | F f-EWMA 3 | F f-EWMA 5 | F f-EWMA 10 | F f-EWMA 20 | F f-Kalman (observable) | F f-Kalman + B partial 0.5 | F f-Kalman + B partial 0.33 | best |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| hl1 | 0 | 12.70 | 6.31 | 10.97 | 9.63 | 7.99 | 6.62 | 13.08 | 9.56 | 7.75 | F forecast Kalman (observable) |
| hl1 | 5 | 2.12 | 4.02 | 6.67 | 6.26 | 5.59 | 4.95 | 5.08 | 5.48 | 4.95 | F forecast EWMA 3 |
| hl1 | 20 | -29.70 | -2.89 | -6.25 | -3.88 | -1.64 | -0.09 | -18.96 | -6.79 | -3.45 | F forecast EWMA 20 |
| hl5 | 0 | 12.62 | 10.16 | 15.06 | 14.25 | 12.48 | 10.26 | 14.80 | 13.41 | 12.26 | F forecast EWMA 3 |
| hl5 | 5 | 2.80 | 8.05 | 11.94 | 11.95 | 10.94 | 9.22 | 10.83 | 11.17 | 10.59 | F forecast EWMA 5 |
| hl5 | 20 | -26.72 | 1.69 | 2.57 | 5.04 | 6.32 | 6.10 | -1.11 | 4.43 | 5.59 | F forecast EWMA 10 |
| hl20 | 0 | 12.57 | 11.72 | 17.45 | 17.54 | 16.69 | 14.96 | 16.11 | 15.64 | 15.20 | F forecast EWMA 5 |
| hl20 | 5 | 2.95 | 9.75 | 14.79 | 15.71 | 15.59 | 14.28 | 14.03 | 14.45 | 14.31 | F forecast EWMA 5 |
| hl20 | 20 | -25.95 | 3.81 | 6.82 | 10.23 | 12.29 | 12.24 | 7.80 | 10.90 | 11.63 | F forecast EWMA 10 |
| hl60 | 0 | 12.58 | 12.30 | 18.40 | 18.92 | 18.74 | 17.98 | 17.92 | 17.74 | 17.56 | F forecast EWMA 5 |
| hl60 | 5 | 3.01 | 10.37 | 15.88 | 17.25 | 17.79 | 17.43 | 16.34 | 16.86 | 16.91 | F forecast EWMA 10 |
| hl60 | 20 | -25.73 | 4.58 | 8.33 | 12.23 | 14.95 | 15.78 | 11.61 | 14.20 | 14.93 | F forecast EWMA 20 |
| hl120 | 0 | 12.59 | 12.39 | 18.53 | 19.12 | 19.26 | 18.88 | 18.55 | 18.48 | 18.38 | F forecast EWMA 10 |
| hl120 | 5 | 3.03 | 10.47 | 16.04 | 17.48 | 18.35 | 18.36 | 17.10 | 17.67 | 17.79 | F forecast EWMA 20 |
| hl120 | 20 | -25.69 | 4.71 | 8.60 | 12.58 | 15.62 | 16.82 | 12.73 | 15.24 | 15.99 | F forecast EWMA 20 |
| noise_persistent | 0 | 12.52 | 10.79 | 11.36 | 10.55 | 9.23 | 7.69 | 12.53 | 11.63 | 10.86 | F forecast Kalman (observable) |
| noise_persistent | 5 | 8.83 | 9.33 | 10.03 | 9.50 | 8.47 | 7.14 | 8.88 | 9.53 | 9.29 | F forecast EWMA 3 |
| noise_persistent | 20 | -2.24 | 4.93 | 6.02 | 6.35 | 6.20 | 5.51 | -2.08 | 3.25 | 4.58 | F forecast EWMA 5 |

turnover:
A1 immediate daily: 211.7 ; A5 immediate weekly: 45.9 ; F forecast EWMA 3: 86.1 ; F forecast EWMA 5: 67.6 ; F forecast EWMA 10: 48.2 ; F forecast EWMA 20: 33.7 ; F forecast Kalman (observable): 160.1 ; F forecast Kalman + B partial 0.5: 81.7 ; F forecast Kalman + B partial 0.33: 56.0 (hl1,0)


## 4. Market and signal environments (b3), log growth %

| cell | cost | A1 daily | A5 weekly | A21 monthly | B partial 0.1 | B partial 0.2 | B partial 0.33 | D band abs 0.02 to boundary | E cost band c=0.1 | F f-EWMA 5 | F f-EWMA 10 | F target MA 5 (tranching) | G hysteresis in 0.5 out 0.0 | H asym buy 0.2 sell 1.0 | I benefit gamma=25 | F f-EWMA 5 + B partial 0.5 | F f-Kalman (observable) | F f-Kalman + B partial 0.5 | D band abs 0.02 to boundary, zero exit | E cost band c=0.2, zero exit | A5 weekly at gross 1.0 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| zero_info (zero_info) | 5 | -7.20 | 0.33 | 2.07 | 1.59 | 0.72 | -0.41 | -4.59 | -3.57 | 0.35 | 1.15 | 0.37 | -6.27 | -1.60 | -0.78 | 1.18 | -1.09 | 0.41 | -5.84 | -3.82 | 0.31 |
| zero_info (zero_info) | 20 | -36.54 | -5.92 | 0.44 | -1.10 | -4.55 | -9.06 | -26.40 | -15.62 | -6.17 | -3.13 | -5.96 | -32.41 | -9.72 | 2.61 | -2.86 | -11.42 | -5.46 | -30.52 | -15.22 | -7.42 |
| weak (weak) | 5 | -2.20 | 4.44 | 4.21 | 4.23 | 4.29 | 3.75 | -0.25 | 0.49 | 6.64 | 6.56 | 4.48 | -0.87 | 0.87 | 2.18 | 6.89 | 5.23 | 6.15 | -0.95 | 0.64 | 5.36 |
| weak (weak) | 20 | -31.53 | -1.81 | 2.59 | 1.54 | -0.97 | -4.90 | -22.06 | -12.18 | 0.12 | 2.28 | -1.86 | -27.00 | -7.25 | 2.75 | 2.86 | -5.10 | 0.28 | -25.62 | -11.40 | -2.36 |
| strong_diag (strong_diag) | 5 | 12.80 | 16.82 | 10.85 | 12.34 | 15.13 | 16.29 | 12.78 | 12.70 | 25.49 | 22.76 | 16.78 | 15.33 | 8.29 | 11.20 | 24.05 | 24.16 | 23.39 | 13.73 | 14.05 | 20.59 |
| strong_diag (strong_diag) | 20 | -16.52 | 10.59 | 9.24 | 9.66 | 9.87 | 7.65 | -9.03 | -1.87 | 18.98 | 18.49 | 10.45 | -10.79 | 0.17 | 3.70 | 20.02 | 13.84 | 17.53 | -10.92 | 0.08 | 12.88 |
| noise_persistent (noise_persistent) | 5 | 8.83 | 9.33 | 6.51 | 7.18 | 8.60 | 9.28 | 8.77 | 8.88 | 9.50 | 8.47 | 9.24 | 9.60 | 7.07 | 8.93 | 8.91 | 8.88 | 9.53 | 9.25 | 9.22 | 11.49 |
| noise_persistent (noise_persistent) | 20 | -2.24 | 4.93 | 4.96 | 5.16 | 5.25 | 4.55 | 1.52 | 2.60 | 6.35 | 6.20 | 4.79 | 0.72 | 2.44 | 2.76 | 6.28 | -2.08 | 3.25 | 1.10 | 3.65 | 6.11 |
| noise_correlated (noise_correlated) | 5 | 4.82 | 9.33 | 6.39 | 7.22 | 8.50 | 8.82 | 5.98 | 6.32 | 13.51 | 12.39 | 9.27 | 5.95 | 3.98 | 6.46 | 13.06 | 11.92 | 12.06 | 5.89 | 6.68 | 11.47 |
| noise_correlated (noise_correlated) | 20 | -20.46 | 3.81 | 4.92 | 4.87 | 3.96 | 1.40 | -11.96 | -4.99 | 7.76 | 8.59 | 3.68 | -15.78 | -3.09 | 2.95 | 9.39 | 3.04 | 7.02 | -14.82 | -4.25 | 4.61 |
| noisier (noisier) | 5 | -2.67 | 4.85 | 4.51 | 4.64 | 4.72 | 4.10 | -0.61 | 0.30 | 9.14 | 9.44 | 4.94 | -1.10 | 0.68 | 2.69 | 9.63 | 6.08 | 7.07 | -1.36 | 0.40 | 5.89 |
| noisier (noisier) | 20 | -35.73 | -1.87 | 2.87 | 1.78 | -1.02 | -5.47 | -25.57 | -13.83 | -0.18 | 3.17 | -1.88 | -31.13 | -8.02 | 1.53 | 4.21 | -4.50 | 1.33 | -29.65 | -13.42 | -2.46 |
| signal_vanishes (signal_vanishes) | 5 | -2.22 | 4.44 | 4.24 | 4.22 | 4.28 | 3.73 | -0.26 | 0.51 | 6.62 | 6.52 | 4.46 | -0.89 | 0.86 | 2.19 | 6.88 | 5.19 | 6.12 | -0.97 | 0.65 | 5.37 |
| signal_vanishes (signal_vanishes) | 20 | -31.55 | -1.80 | 2.62 | 1.54 | -0.99 | -4.92 | -22.07 | -12.15 | 0.11 | 2.24 | -1.87 | -27.02 | -7.26 | 2.84 | 2.84 | -5.13 | 0.25 | -25.63 | -11.37 | -2.36 |
| signal_decays (signal_decays) | 5 | -2.22 | 4.44 | 4.25 | 4.21 | 4.27 | 3.72 | -0.27 | 0.50 | 6.61 | 6.51 | 4.46 | -0.90 | 0.86 | 2.18 | 6.87 | 5.19 | 6.11 | -0.97 | 0.64 | 5.36 |
| signal_decays (signal_decays) | 20 | -31.55 | -1.81 | 2.63 | 1.53 | -1.00 | -4.93 | -22.08 | -12.16 | 0.09 | 2.23 | -1.88 | -27.03 | -7.26 | 2.82 | 2.83 | -5.14 | 0.24 | -25.64 | -11.38 | -2.36 |
| signal_inverts_6m (signal_inverts_6m) | 5 | -0.55 | 5.81 | 5.01 | 5.14 | 5.50 | 5.14 | 1.19 | 1.86 | 8.73 | 8.34 | 5.84 | 0.91 | 1.69 | 3.18 | 8.80 | 7.29 | 8.04 | 0.67 | 2.13 | 7.05 |
| signal_inverts_6m (signal_inverts_6m) | 20 | -29.88 | -0.44 | 3.39 | 2.46 | 0.24 | -3.51 | -20.62 | -11.02 | 2.21 | 4.07 | -0.49 | -25.21 | -6.43 | 2.97 | 4.77 | -3.04 | 2.17 | -24.00 | -10.10 | -0.67 |
| edge_drifts (edge_drifts) | 5 | 3.17 | 8.89 | 6.61 | 7.14 | 8.18 | 8.24 | 4.42 | 4.87 | 13.38 | 12.34 | 8.89 | 4.93 | 3.52 | 5.41 | 13.03 | 12.00 | 12.32 | 4.31 | 5.45 | 10.86 |
| edge_drifts (edge_drifts) | 20 | -26.15 | 2.65 | 4.98 | 4.46 | 2.92 | -0.40 | -17.39 | -8.48 | 6.87 | 8.06 | 2.56 | -21.19 | -4.59 | 3.06 | 9.00 | 1.67 | 6.45 | -20.35 | -7.28 | 3.13 |
| high_vol (high_vol) | 5 | 1.43 | 7.07 | 5.07 | 5.71 | 6.64 | 6.65 | 2.57 | 2.64 | 11.53 | 10.60 | 7.29 | 3.23 | 3.10 | 2.59 | 11.25 | 10.02 | 10.44 | 2.70 | 3.61 | 7.77 |
| high_vol (high_vol) | 20 | -27.91 | 0.82 | 3.44 | 3.02 | 1.38 | -2.00 | -19.27 | -14.72 | 4.96 | 6.27 | 0.92 | -22.92 | -5.02 | -3.29 | 7.20 | -0.35 | 4.56 | -21.98 | -12.14 | 0.02 |
| low_vol (low_vol) | 5 | 3.33 | 9.15 | 6.90 | 7.41 | 8.41 | 8.45 | 4.70 | 5.67 | 13.48 | 12.49 | 9.12 | 5.03 | 3.44 | 5.01 | 13.15 | 12.16 | 12.49 | 4.43 | 5.54 | 11.49 |
| low_vol (low_vol) | 20 | -25.98 | 2.91 | 5.28 | 4.73 | 3.15 | -0.19 | -17.10 | -3.21 | 6.99 | 8.24 | 2.81 | -21.08 | -4.68 | 0.00 | 9.12 | 1.85 | 6.63 | -20.22 | -4.36 | 3.78 |
| vol_clustering (vol_clustering) | 5 | 2.83 | 8.59 | 6.43 | 6.93 | 7.92 | 7.95 | 4.13 | 4.60 | 12.96 | 11.99 | 8.61 | 4.54 | 3.35 | 5.19 | 12.64 | 11.57 | 11.92 | 3.97 | 5.12 | 10.47 |
| vol_clustering (vol_clustering) | 20 | -26.49 | 2.35 | 4.81 | 4.25 | 2.66 | -0.69 | -17.69 | -8.66 | 6.44 | 7.72 | 2.28 | -21.58 | -4.77 | 3.09 | 8.61 | 1.24 | 6.06 | -20.69 | -7.54 | 2.75 |
| jumps (jumps) | 5 | 1.12 | 6.84 | 4.59 | 5.17 | 6.14 | 6.17 | 2.24 | 2.60 | 11.17 | 10.22 | 6.80 | 2.99 | 2.72 | 2.91 | 10.83 | 9.72 | 10.07 | 2.37 | 3.73 | 7.99 |
| jumps (jumps) | 20 | -28.20 | 0.60 | 2.96 | 2.48 | 0.88 | -2.47 | -19.58 | -11.38 | 4.65 | 5.93 | 0.46 | -23.14 | -5.40 | 0.90 | 6.80 | -0.61 | 4.20 | -22.29 | -9.10 | 0.26 |
| duplicates (duplicates) | 5 | 2.34 | 8.09 | 6.05 | 6.60 | 7.51 | 7.49 | 3.70 | 4.18 | 12.34 | 11.34 | 8.14 | 4.18 | 3.18 | 4.84 | 12.05 | 10.67 | 11.09 | 3.55 | 4.82 | 9.91 |
| duplicates (duplicates) | 20 | -26.38 | 1.98 | 4.46 | 3.97 | 2.36 | -0.97 | -17.52 | -8.69 | 5.91 | 7.12 | 1.95 | -20.97 | -4.78 | 2.88 | 8.07 | 0.58 | 5.38 | -20.51 | -7.48 | 2.33 |
| stress (stress) | 5 | 2.85 | 8.60 | 6.44 | 6.94 | 7.92 | 7.96 | 4.14 | 4.61 | 12.97 | 12.00 | 8.62 | 4.55 | 3.35 | 5.21 | 12.65 | 11.58 | 11.93 | 3.98 | 5.13 | 10.48 |
| stress (stress) | 20 | -26.48 | 2.36 | 4.82 | 4.25 | 2.66 | -0.69 | -17.67 | -8.65 | 6.45 | 7.72 | 2.29 | -21.58 | -4.77 | 3.07 | 8.62 | 1.25 | 6.07 | -20.68 | -7.53 | 2.76 |

## 5. Robustness: staleness, cost errors, stress costs, account scale (b4), log growth %

*v1 numbers, kept as frozen. Corrected values for the two $1,000 rows and the stale-signal Kalman
columns are in `results/v1_1_bugfix/exploration.json` and `CORRECTIONS_BUGFIX_2026-12-25.md` §4.*

| cell | cost | A1 daily | A5 weekly | A21 monthly | B partial 0.1 | B partial 0.2 | B partial 0.33 | D band abs 0.02 to boundary | E cost band c=0.1 | F f-EWMA 5 | F f-EWMA 10 | F target MA 5 (tranching) | G hysteresis in 0.5 out 0.0 | H asym buy 0.2 sell 1.0 | I benefit gamma=25 | F f-EWMA 5 + B partial 0.5 | F f-Kalman (observable) | F f-Kalman + B partial 0.5 | D band abs 0.02 to boundary, zero exit | E cost band c=0.2, zero exit | A5 weekly at gross 1.0 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| stale signal (one-session lag) (base) | 5 | 1.41 | 7.87 | 5.89 | 6.36 | 7.13 | 7.01 | 2.96 | 3.54 | 11.64 | 10.87 | 7.73 | 3.19 | 2.77 | 4.52 | 11.44 | 10.37 | 10.81 | 2.71 | 4.10 | 9.77 |
| costs underestimated 2x (base) | 5 | 2.80 | 8.55 | 6.39 | 6.90 | 7.89 | 7.92 | 4.09 | 4.29 | 12.93 | 11.96 | 8.58 | 4.53 | 3.34 | 4.48 | 12.61 | 11.54 | 11.89 | 3.94 | 4.86 | 10.43 |
| costs overestimated 2x (base) | 5 | 2.80 | 8.55 | 6.39 | 6.90 | 7.89 | 7.92 | 4.09 | 4.84 | 12.93 | 11.96 | 8.58 | 4.53 | 3.34 | 5.00 | 12.61 | 11.54 | 11.89 | 3.94 | 5.22 | 10.43 |
| stress: costs x4 at full stress (stress) | 5 | 2.51 | 8.53 | 6.42 | 6.91 | 7.86 | 7.86 | 3.89 | 4.38 | 12.89 | 11.95 | 8.55 | 4.25 | 3.25 | 5.04 | 12.60 | 11.45 | 11.86 | 3.70 | 4.92 | 10.40 |
| stale signal (one-session lag) (base) | 20 | -27.92 | 1.63 | 4.28 | 3.68 | 1.88 | -1.64 | -18.85 | -9.54 | 5.13 | 6.59 | 1.40 | -22.94 | -5.35 | 2.96 | 7.41 | 0.12 | 4.97 | -21.95 | -8.42 | 2.05 |
| costs underestimated 2x (base) | 20 | -26.52 | 2.31 | 4.77 | 4.22 | 2.63 | -0.73 | -17.72 | -11.72 | 6.41 | 7.68 | 2.25 | -21.59 | -4.78 | 2.57 | 8.58 | 1.21 | 6.03 | -20.72 | -9.99 | 2.71 |
| costs overestimated 2x (base) | 20 | -26.52 | 2.31 | 4.77 | 4.22 | 2.63 | -0.73 | -17.72 | -5.48 | 6.41 | 7.68 | 2.25 | -21.59 | -4.78 | 0.00 | 8.58 | 1.21 | 6.03 | -20.72 | -5.36 | 2.71 |
| stress: costs x4 at full stress (stress) | 20 | -27.83 | 2.07 | 4.74 | 4.13 | 2.42 | -1.08 | -18.68 | -9.34 | 6.15 | 7.52 | 2.00 | -22.79 | -5.14 | 3.05 | 8.43 | 0.76 | 5.79 | -21.82 | -8.16 | 2.41 |
| whole shares, $1,000, $1 minimum fee (base) | 5 | -75.39 | -21.77 | 0.06 | 0.15 | 1.87 | 1.71 | -71.55 | -69.50 | -27.52 | -14.41 | -37.28 | -75.21 | -13.25 | -61.76 | 2.35 | -49.51 | 2.04 | -71.55 | -62.26 | -17.30 |
| whole shares, $1,000, no minimum fee (base) | 5 | 2.70 | 8.65 | 6.31 | 0.24 | 2.80 | 3.84 | 3.96 | 4.41 | 12.93 | 11.95 | 8.85 | 4.41 | 1.21 | 5.17 | 4.42 | 11.46 | 4.31 | 3.95 | 5.20 | 9.51 |
| whole shares, $10,000, $1 minimum fee (base) | 5 | -6.78 | 7.23 | 6.08 | -7.35 | -12.41 | -13.55 | -4.44 | -3.83 | 4.76 | 4.04 | -6.57 | -0.46 | -12.41 | -1.72 | 2.85 | 3.43 | 0.40 | -4.51 | -1.54 | 9.44 |
| whole shares, $10,000, no minimum fee (base) | 5 | 2.79 | 8.55 | 6.39 | 6.15 | 7.61 | 7.73 | 4.08 | 4.57 | 12.92 | 11.96 | 8.58 | 4.54 | 3.32 | 5.16 | 12.26 | 11.55 | 11.55 | 3.94 | 5.11 | 10.33 |
| whole shares, $100,000, $1 minimum fee (base) | 5 | 2.69 | 8.54 | 6.39 | 5.49 | 7.03 | 7.35 | 3.94 | 4.22 | 12.63 | 11.57 | 8.03 | 4.45 | 3.03 | 4.90 | 12.03 | 11.28 | 11.31 | 3.85 | 5.02 | 10.39 |
| whole shares, $100,000, no minimum fee (base) | 5 | 2.80 | 8.55 | 6.39 | 6.89 | 7.88 | 7.91 | 4.09 | 4.56 | 12.93 | 11.96 | 8.58 | 4.53 | 3.34 | 5.15 | 12.58 | 11.54 | 11.86 | 3.94 | 5.10 | 10.42 |


## 6. Caveats

- 300 paths per cell: differences under about 0.5 pp between neighbouring rules are not
  resolved. The surfaces are read for their shape, not their maxima.
- Selecting the best of 60 policies per cell on 300 paths overstates the winners. The
  confirmation uses new seeds and a fixed short list.
- weak, signal_vanishes and signal_decays have the same average signal loading over the
  evaluation window, so their whole-period numbers are nearly identical; the confirmation adds
  window metrics after the break.
- The stress environment rarely triggers its correlation rise (see the audit), so it is close
  to vol_clustering.
- The base market has no overnight component; see the audit and confirmation cell C3.
