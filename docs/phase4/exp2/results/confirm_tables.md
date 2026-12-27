# Experiment 2 — confirmation tables

Protocol `exp2-confirmation-v1`. 2A/2B: 2000 paired paths per environment, seed 31227003; 2C: 1500 paths, seed 31327003, thresholds calibrated on seed 31227005 (1000 intact paths). Differences are yearly log growth in percentage points (pp). Class codes: B better, W worse (Holm p < 0.05 and at least 0.25 pp), = equivalent (90% CI inside ±0.25 pp), b / w better / worse below the margin, ? inconclusive; ↓ / ↑ mean maximum drawdown at least 2 pp lower / higher.

## 1. Class counts per family

| Family | Tests | B | b | = | w | W | ? |
|---|---:|---:|---:|---:|---:|---:|---:|
| P1 primary: candidate vs exposure-matched constant, 5 bp | 144 | 42 | 1 | 50 | 10 | 41 | 0 |
| S1: candidate vs buy-and-hold, 5 bp | 144 | 30 | 0 | 34 | 0 | 77 | 3 |
| S2: candidate vs volatility-matched constant, 5 bp | 144 | 36 | 2 | 48 | 5 | 53 | 0 |
| S3: candidate vs exposure-matched constant, 20 bp | 144 | 31 | 3 | 25 | 2 | 82 | 1 |
| S4: candidate vs exposure-matched constant, small account | 144 | 40 | 1 | 49 | 10 | 44 | 0 |
| S5: candidate vs its own weights on other paths, 5 bp | 144 | 53 | 2 | 68 | 1 | 12 | 8 |
| P2 primary: breakdown response vs continuing, design skill | 108 | 11 | 0 | 60 | 4 | 33 | 0 |
| S6: breakdown response vs the benchmark fallback, design skill | 108 | 84 | 5 | 10 | 5 | 4 | 0 |
| S7: breakdown response vs continuing, assumed skill x0.5 | 108 | 11 | 0 | 77 | 4 | 16 | 0 |
| S7: breakdown response vs continuing, assumed skill x2 | 108 | 12 | 1 | 53 | 4 | 38 | 0 |

## 2. P1 primary: candidate minus exposure-matched constant, 5 bp

| Policy | IID, no premium | IID, drift | IID, fat tails | weak trend | strong trend | mean reversion | deep bear regime | mild bear regime | vol clustering | crash gaps | V recoveries | impairment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | -0.82 W↑ | -0.71 W↑ | -0.76 W↑ | +1.06 B↑ | +5.34 B↓ | -4.34 W↑ | +1.89 B↓ | -0.41 W↑ | -0.61 W↑ | -0.84 W↑ | -0.57 W↑ | +0.75 B |
| trailing10%+re_recover+0% | -0.38 W↑ | -0.24 w↑ | -0.26 W | +0.16 = | +2.62 B↓ | -2.07 W↑ | +1.16 B↓ | -0.00 = | -0.19 = | -0.26 W | -0.22 w | +1.37 B↓ |
| trailing10%+re_recover+5% | -0.43 W↑ | -0.41 W↑ | -0.37 W↑ | +0.93 B↑ | +4.29 B↓ | -3.72 W↑ | +1.75 B↓ | +0.08 =↑ | -0.19 w↑ | -0.47 W↑ | -0.83 W↑ | +0.77 B↑ |
| trailing10%+re_cooldown21d | -0.28 W↑ | -0.22 w↑ | -0.21 w | +0.27 B | +1.36 B | -1.34 W↑ | +1.81 B↓ | +0.15 = | -0.12 = | -0.34 W↑ | +1.76 B↓ | +1.74 B↓ |
| trailing10%+re_volnorm | -0.25 w | -0.23 w | -0.15 = | +0.10 = | +0.85 B | -1.07 W↑ | +3.80 B↓ | +0.61 B | -0.06 = | -0.32 W↑ | -2.46 W↑ | +1.94 B↓ |
| trailing10%+re_immediate | -0.19 = | -0.16 = | -0.15 = | -0.13 = | -0.09 = | -0.44 W | -0.04 = | -0.12 = | -0.12 = | -0.18 = | +0.57 B | +0.21 = |
| trailing5%+re_cooldown21d | -0.65 W↑ | -0.63 W↑ | -0.69 W↑ | -0.05 =↑ | +1.33 B | -1.89 W↑ | +2.22 B↓ | +0.01 =↑ | -0.44 W | -0.81 W↑ | +3.05 B | +1.18 B |
| voltrail3s+re_recover+0% | -0.25 w↑ | -0.18 = | -0.17 = | +0.20 b | +2.09 B↓ | -0.67 W | +0.28 B | -0.08 = | -0.16 = | -0.15 = | -0.24 w | +0.98 B↓ |
| fixed10%+re_cooldown21d | -0.06 = | -0.02 = | -0.02 = | +0.05 = | +0.51 B | -0.22 = | +0.34 B | +0.01 = | -0.00 = | -0.01 = | -0.29 W | +0.28 B |
| trailing10%_cut0.5+re_recover+0% | -0.14 = | -0.09 = | -0.10 = | +0.12 = | +1.34 B↓ | -0.91 W | +0.66 B↓ | +0.03 = | -0.04 = | -0.09 = | +0.01 =↓ | +0.75 B↓ |
| progressive5%-20%_f0 | -0.48 W↑ | -0.40 W | -0.42 W | +0.94 B | +4.85 B↓ | -3.72 W↑ | +2.39 B↓ | +0.10 = | -0.24 w | -0.48 W↑ | -0.52 W | +1.04 B↓ |
| ddcap20%_m3 | -0.08 = | -0.05 = | -0.05 = | +0.34 B↓ | +1.82 B↓ | -1.13 W | +0.82 B↓ | +0.09 =↓ | +0.00 =↓ | -0.06 = | -0.23 =↓ | +0.30 B↓ |

## 3. S1: candidate minus buy-and-hold, 5 bp

| Policy | IID, no premium | IID, drift | IID, fat tails | weak trend | strong trend | mean reversion | deep bear regime | mild bear regime | vol clustering | crash gaps | V recoveries | impairment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | +0.09 =↓ | -2.18 W↓ | -2.18 W↓ | -0.34 W↓ | +3.91 B↓ | -5.75 W | +1.01 B↓ | -2.21 W↓ | -1.99 W↓ | -2.23 W↓ | -1.91 W↓ | -0.58 W↓ |
| trailing10%+re_recover+0% | +0.08 =↓ | -0.64 W | -0.61 W | -0.33 W↓ | +1.81 B↓ | -2.60 W | +0.59 B↓ | -0.51 W↓ | -0.63 W↓ | -0.63 W | -0.64 W↓ | +0.48 B↓ |
| trailing10%+re_recover+5% | +0.66 B↓ | -2.31 W↓ | -2.19 W↓ | -1.04 W↓ | +2.15 B↓ | -6.14 W↓ | +0.32 B↓ | -2.14 W↓ | -1.97 W↓ | -2.36 W↓ | -2.69 W↓ | -1.22 W↓ |
| trailing10%+re_cooldown21d | +0.02 =↓ | -0.61 W | -0.57 W | -0.08 =↓ | +1.06 B↓ | -2.00 W | +1.60 B↓ | -0.32 W↓ | -0.48 W↓ | -0.72 W | +1.39 B↓ | +1.40 B↓ |
| trailing10%+re_volnorm | -0.05 = | -0.48 W | -0.39 W | -0.12 = | +0.69 B↓ | -1.51 W | +3.47 B↓ | +0.06 =↓ | -0.57 W↓ | -0.61 W | -2.80 W | +1.70 B↓ |
| trailing10%+re_immediate | -0.18 = | -0.17 = | -0.16 = | -0.14 = | -0.08 = | -0.48 W | -0.05 = | -0.13 = | -0.13 = | -0.19 = | +0.55 B | +0.20 = |
| trailing5%+re_cooldown21d | +0.06 =↓ | -1.85 W↓ | -1.80 W↓ | -1.18 W↓ | +0.28 ?↓ | -3.70 W↓ | +1.54 B↓ | -1.51 W↓ | -1.52 W↓ | -1.95 W↓ | +1.91 B↓ | +0.08 =↓ |
| voltrail3s+re_recover+0% | +0.06 =↓ | -0.41 W | -0.38 W | -0.11 =↓ | +1.52 B↓ | -0.81 W | +0.08 =↓ | -0.35 W | -0.39 W | -0.35 W | -0.49 W↓ | +0.40 B↓ |
| fixed10%+re_cooldown21d | -0.01 = | -0.05 = | -0.04 = | +0.02 = | +0.51 B | -0.25 W | +0.33 B | -0.02 = | -0.03 = | -0.04 = | -0.32 W | +0.26 B |
| trailing10%_cut0.5+re_recover+0% | +0.11 =↓ | -0.28 W | -0.27 W | -0.11 =↓ | +1.01 B↓ | -1.18 W | +0.42 B↓ | -0.22 =↓ | -0.26 W↓ | -0.27 W | -0.20 =↓ | +0.35 B↓ |
| progressive5%-20%_f0 | +0.29 B↓ | -1.47 W↓ | -1.44 W↓ | -0.16 ?↓ | +3.62 B↓ | -5.32 W↓ | +1.65 B↓ | -1.17 W↓ | -1.20 W↓ | -1.59 W↓ | -1.55 W↓ | -0.08 =↓ |
| ddcap20%_m3 | +0.96 B↓ | -2.27 W↓ | -2.21 W↓ | -1.81 W↓ | -0.41 ?↓ | -3.60 W↓ | -0.94 W↓ | -2.97 W↓ | -2.25 W↓ | -2.25 W↓ | -2.37 W↓ | -1.88 W↓ |

## 4. S2: candidate minus volatility-matched constant, 5 bp

| Policy | IID, no premium | IID, drift | IID, fat tails | weak trend | strong trend | mean reversion | deep bear regime | mild bear regime | vol clustering | crash gaps | V recoveries | impairment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | -0.52 W | -1.40 W | -1.43 W | +0.40 B↓ | +4.65 B↓ | -5.05 W↑ | +1.71 B↓ | -1.13 W | -1.02 W | -1.50 W | -1.18 W↓ | +0.13 =↓ |
| trailing10%+re_recover+0% | -0.20 w | -0.42 W | -0.43 W | -0.06 = | +2.25 B↓ | -2.32 W↑ | +1.01 B↓ | -0.18 = | -0.30 W | -0.43 W | -0.36 W↓ | +0.99 B↓ |
| trailing10%+re_recover+5% | -0.20 w | -1.22 W | -1.10 W | +0.12 =↓ | +3.45 B↓ | -4.85 W↑ | +1.40 B↓ | -0.74 W | -0.76 W | -1.27 W | -1.60 W | -0.05 =↓ |
| trailing10%+re_cooldown21d | -0.14 = | -0.41 W | -0.39 W | +0.09 = | +1.17 B↓ | -1.66 W↑ | +1.85 B↓ | -0.01 = | -0.15 = | -0.53 W | +1.63 B↓ | +1.59 B↓ |
| trailing10%+re_volnorm | -0.15 = | -0.36 W | -0.28 W | -0.02 = | +0.74 B↓ | -1.27 W↑ | +3.99 B↓ | +0.55 B↓ | -0.03 = | -0.47 W | -2.56 W | +1.84 B↓ |
| trailing10%+re_immediate | -0.18 = | -0.17 = | -0.15 = | -0.14 = | -0.09 = | -0.46 W | -0.04 = | -0.12 = | -0.12 = | -0.18 = | +0.57 B | +0.21 = |
| trailing5%+re_cooldown21d | -0.37 W | -1.22 W | -1.23 W | -0.61 W | +0.78 B↓ | -2.80 W↑ | +2.15 B↓ | -0.55 W | -0.70 W | -1.36 W | +2.51 B↓ | +0.66 B↓ |
| voltrail3s+re_recover+0% | -0.13 = | -0.29 W | -0.21 = | +0.06 = | +1.82 B↓ | -0.74 W | +0.21 b | -0.21 = | -0.24 w | -0.24 w | -0.31 W↓ | +0.73 B↓ |
| fixed10%+re_cooldown21d | -0.03 = | -0.04 = | -0.03 = | +0.03 = | +0.50 B | -0.24 w | +0.35 B | +0.00 = | +0.00 = | -0.03 = | -0.30 W | +0.27 B |
| trailing10%_cut0.5+re_recover+0% | -0.10 = | -0.13 = | -0.14 = | +0.07 = | +1.27 B↓ | -0.96 W | +0.69 B | +0.01 = | -0.03 = | -0.13 = | +0.01 =↓ | +0.69 B↓ |
| progressive5%-20%_f0 | -0.31 W | -0.70 W | -0.72 W | +0.60 B↓ | +4.41 B↓ | -4.26 W↑ | +2.43 B↓ | -0.12 =↓ | -0.30 W↓ | -0.82 W | -0.78 W↓ | +0.69 B↓ |
| ddcap20%_m3 | -0.06 =↓ | -0.10 = | -0.10 = | +0.27 B↓ | +1.70 B↓ | -1.22 W | +0.88 B↓ | +0.08 =↓ | +0.04 =↓ | -0.13 =↓ | -0.26 W↓ | +0.24 b↓ |

## 5. S3: candidate minus exposure-matched constant, 20 bp

| Policy | IID, no premium | IID, drift | IID, fat tails | weak trend | strong trend | mean reversion | deep bear regime | mild bear regime | vol clustering | crash gaps | V recoveries | impairment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | -2.30 W↑ | -2.12 W↑ | -2.06 W↑ | -0.19 ?↑ | +4.35 B↓ | -5.97 W↑ | +0.81 B↓ | -1.70 W↑ | -1.95 W↑ | -2.18 W↑ | -1.92 W↑ | -0.51 W↑ |
| trailing10%+re_recover+0% | -0.80 W↑ | -0.64 W↑ | -0.64 W↑ | -0.23 w↑ | +2.29 B↓ | -2.89 W↑ | +0.84 B | -0.32 W | -0.55 W | -0.68 W↑ | -0.66 W | +1.05 B |
| trailing10%+re_recover+5% | -0.60 W↑ | -0.64 W↑ | -0.58 W↑ | +0.74 B↑ | +4.15 B↓ | -4.14 W↑ | +1.60 B↓ | -0.11 =↑ | -0.39 W↑ | -0.71 W↑ | -1.08 W↑ | +0.57 B↑ |
| trailing10%+re_cooldown21d | -0.75 W↑ | -0.61 W↑ | -0.59 W↑ | -0.14 = | +0.92 B | -2.11 W↑ | +1.44 B↓ | -0.17 = | -0.48 W | -0.76 W↑ | +1.32 B↓ | +1.35 B↓ |
| trailing10%+re_volnorm | -0.74 W↑ | -0.65 W↑ | -0.54 W↑ | -0.34 W | +0.39 B | -1.91 W↑ | +3.54 B↓ | +0.33 B | -0.38 W | -0.76 W↑ | -2.92 W↑ | +1.54 B↓ |
| trailing10%+re_immediate | -0.72 W↑ | -0.61 W | -0.57 W | -0.60 W | -0.61 W | -1.41 W↑ | -0.55 W | -0.49 W | -0.55 W | -0.66 W | +0.00 = | -0.26 W |
| trailing5%+re_cooldown21d | -1.88 W↑ | -1.78 W↑ | -1.77 W↑ | -1.21 W↑ | +0.17 b↑ | -3.61 W↑ | +1.27 B↓ | -0.96 W↑ | -1.44 W↑ | -1.97 W↑ | +1.88 B↑ | +0.06 = |
| voltrail3s+re_recover+0% | -0.53 W↑ | -0.42 W↑ | -0.40 W | -0.05 = | +1.87 B↓ | -0.92 W↑ | +0.08 = | -0.29 W | -0.38 W | -0.37 W | -0.53 W | +0.78 B |
| fixed10%+re_cooldown21d | -0.14 = | -0.06 = | -0.05 = | -0.00 = | +0.42 B | -0.26 W | +0.28 B | -0.02 = | -0.04 = | -0.06 = | -0.34 W | +0.24 b |
| trailing10%_cut0.5+re_recover+0% | -0.35 W | -0.29 W | -0.29 W | -0.08 = | +1.17 B↓ | -1.33 W↑ | +0.50 B | -0.13 = | -0.22 w | -0.30 W | -0.21 = | +0.59 B↓ |
| progressive5%-20%_f0 | -1.41 W↑ | -1.27 W↑ | -1.20 W↑ | +0.12 = | +4.17 B↓ | -5.08 W↑ | +1.81 B↓ | -0.60 W | -0.99 W | -1.34 W↑ | -1.40 W | +0.25 B |
| ddcap20%_m3 | -0.17 = | -0.15 = | -0.14 = | +0.25 b↓ | +1.73 B↓ | -1.29 W | +0.73 B↓ | -0.01 =↓ | -0.09 =↓ | -0.16 = | -0.34 W↓ | +0.20 =↓ |

## 6. S4: candidate minus exposure-matched constant, small account

| Policy | IID, no premium | IID, drift | IID, fat tails | weak trend | strong trend | mean reversion | deep bear regime | mild bear regime | vol clustering | crash gaps | V recoveries | impairment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | -0.79 W↑ | -0.69 W↑ | -0.73 W↑ | +1.09 B↑ | +5.35 B↓ | -4.26 W↑ | +1.91 B↓ | -0.39 W↑ | -0.59 W↑ | -0.81 W↑ | -0.54 W↑ | +0.77 B |
| trailing10%+re_recover+0% | -0.36 W↑ | -0.23 w↑ | -0.26 W | +0.17 = | +2.64 B↓ | -2.05 W↑ | +1.17 B↓ | +0.00 = | -0.18 = | -0.26 W | -0.21 w | +1.38 B↓ |
| trailing10%+re_recover+5% | -0.40 W↑ | -0.38 W↑ | -0.35 W↑ | +0.96 B↑ | +4.31 B↓ | -3.64 W↑ | +1.77 B↓ | +0.10 =↑ | -0.16 =↑ | -0.44 W↑ | -0.79 W↑ | +0.79 B↑ |
| trailing10%+re_cooldown21d | -0.28 W↑ | -0.21 w↑ | -0.21 w | +0.28 B | +1.37 B | -1.31 W↑ | +1.81 B↓ | +0.15 = | -0.12 = | -0.33 W↑ | +1.76 B↓ | +1.74 B↓ |
| trailing10%+re_volnorm | -0.24 w | -0.23 w | -0.15 = | +0.10 = | +0.86 B | -1.06 W↑ | +3.79 B↓ | +0.61 B | -0.06 = | -0.31 W↑ | -2.44 W↑ | +1.93 B↓ |
| trailing10%+re_immediate | -0.18 = | -0.17 = | -0.16 = | -0.14 = | -0.09 = | -0.44 W | -0.05 = | -0.13 = | -0.13 = | -0.19 = | +0.56 B | +0.20 = |
| trailing5%+re_cooldown21d | -0.62 W↑ | -0.60 W↑ | -0.67 W↑ | -0.03 =↑ | +1.35 B | -1.83 W↑ | +2.22 B↓ | +0.02 =↑ | -0.42 W | -0.78 W↑ | +3.06 B | +1.20 B |
| voltrail3s+re_recover+0% | -0.24 w↑ | -0.17 = | -0.17 = | +0.21 b | +2.11 B↓ | -0.67 W | +0.29 B | -0.08 = | -0.16 = | -0.14 = | -0.24 w | +0.99 B↓ |
| fixed10%+re_cooldown21d | -0.06 = | -0.03 = | -0.03 = | +0.04 = | +0.51 B | -0.23 w | +0.34 B | -0.01 = | -0.02 = | -0.02 = | -0.30 W | +0.27 B |
| trailing10%_cut0.5+re_recover+0% | -0.14 = | -0.09 = | -0.10 = | +0.12 = | +1.34 B↓ | -0.91 W | +0.66 B↓ | +0.03 = | -0.04 = | -0.09 = | +0.00 =↓ | +0.74 B↓ |
| progressive5%-20%_f0 | -1.23 W↑ | -0.95 W↑ | -0.93 W↑ | +0.44 B | +4.49 B↓ | -4.36 W↑ | +2.09 B↓ | -0.31 W | -0.68 W | -1.02 W↑ | -1.05 W | +0.60 B↓ |
| ddcap20%_m3 | -0.25 w | -0.23 = | -0.20 = | +0.18 =↓ | +1.70 B↓ | -1.39 W | +0.69 B↓ | -0.07 = | -0.16 =↓ | -0.22 = | -0.41 W↓ | +0.14 =↓ |

## 7. S5: candidate minus its own weights on another path (timing information), 5 bp

| Policy | IID, no premium | IID, drift | IID, fat tails | weak trend | strong trend | mean reversion | deep bear regime | mild bear regime | vol clustering | crash gaps | V recoveries | impairment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | -0.05 = | +0.07 = | +0.04 = | +1.77 B↓ | +6.17 B↓ | -3.20 W↑ | +2.56 B↓ | +0.26 B↓ | +0.07 =↓ | -0.13 ? | +0.27 ?↓ | +1.47 B↓ |
| trailing10%+re_recover+0% | -0.02 = | -0.02 = | +0.03 = | +0.52 B | +3.22 B↓ | -1.44 W | +1.52 B↓ | +0.20 b | +0.09 = | +0.00 = | +0.20 b↓ | +1.68 B↓ |
| trailing10%+re_recover+5% | -0.09 = | -0.02 = | +0.17 ? | +1.32 B↓ | +4.79 B↓ | -3.01 W↑ | +2.13 B↓ | +0.38 B↓ | +0.13 ?↓ | -0.16 ? | -0.35 W↓ | +1.13 B↓ |
| trailing10%+re_cooldown21d | -0.00 = | +0.01 = | +0.04 = | +0.53 B | +1.77 B↓ | -0.70 W | +2.07 B↓ | +0.33 B | +0.13 =↓ | -0.05 = | +2.09 B↓ | +1.97 B↓ |
| trailing10%+re_volnorm | -0.01 = | -0.04 = | +0.08 = | +0.34 B | +1.21 B | -0.44 W | +4.09 B↓ | +0.82 B↓ | +0.19 ?↓ | -0.02 = | -2.10 W | +2.15 B↓ |
| trailing10%+re_immediate | +0.00 = | +0.00 = | -0.00 = | +0.06 = | +0.11 = | -0.09 = | +0.15 = | +0.03 = | +0.04 = | -0.01 = | +0.77 B | +0.37 B |
| trailing5%+re_cooldown21d | +0.05 = | -0.01 = | +0.05 = | +0.58 B | +2.13 B↓ | -0.62 W | +2.82 B↓ | +0.57 B↓ | +0.13 ?↓ | -0.18 ? | +3.75 B↓ | +1.76 B↓ |
| voltrail3s+re_recover+0% | -0.02 = | -0.00 = | -0.05 = | +0.40 B | +2.49 B↓ | -0.58 W | +0.55 B | +0.05 = | +0.05 = | -0.05 = | +0.02 =↓ | +1.22 B↓ |
| fixed10%+re_cooldown21d | -0.03 = | +0.02 = | +0.03 = | +0.09 = | +0.64 B | -0.21 = | +0.40 B | +0.05 = | +0.03 = | +0.01 = | -0.24 w | +0.30 B |
| trailing10%_cut0.5+re_recover+0% | -0.01 = | -0.01 = | +0.02 = | +0.26 B | +1.61 B↓ | -0.72 W | +0.79 B↓ | +0.11 = | +0.06 = | -0.00 = | +0.16 =↓ | +0.86 B↓ |
| progressive5%-20%_f0 | -0.01 =↓ | +0.08 =↓ | +0.08 =↓ | +1.38 B↓ | +5.49 B↓ | -2.93 W↑ | +2.83 B↓ | +0.43 B↓ | +0.13 =↓ | -0.10 =↓ | +0.07 =↓ | +1.46 B↓ |
| ddcap20%_m3 | -0.01 =↓ | +0.04 =↓ | +0.05 =↓ | +0.42 B↓ | +2.01 B↓ | -1.05 W↓ | +0.92 B↓ | +0.15 =↓ | +0.06 =↓ | -0.00 =↓ | -0.06 =↓ | +0.37 B↓ |

## 8. Attribution of the gap to buy-and-hold, 5 bp (pp a year)

Exposure = exposure-matched constant minus buy-and-hold. No-information trading = shuffled weights minus the matched constant (variance drag and costs of moving the position without timing value). Timing = candidate minus its shuffled weights. The three add up to the candidate's gap to buy-and-hold. Costs = candidate's cost drag at 5 bp minus at 0 bp.

| Policy | Environment | Gross | Total | Exposure | No-info trading | Timing | Costs |
|---|---|---:|---:|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | IID, no premium | 0.51 | +0.09 | +0.91 | -0.77 | -0.05 | 0.48 |
| trendsma200+re_trendsma200 | IID, drift | 0.62 | -2.18 | -1.47 | -0.79 | +0.07 | 0.46 |
| trendsma200+re_trendsma200 | IID, fat tails | 0.62 | -2.18 | -1.42 | -0.80 | +0.04 | 0.42 |
| trendsma200+re_trendsma200 | weak trend | 0.60 | -0.34 | -1.41 | -0.71 | +1.77 | 0.41 |
| trendsma200+re_trendsma200 | strong trend | 0.58 | +3.91 | -1.43 | -0.84 | +6.17 | 0.32 |
| trendsma200+re_trendsma200 | mean reversion | 0.60 | -5.75 | -1.42 | -1.14 | -3.20 | 0.53 |
| trendsma200+re_trendsma200 | deep bear regime | 0.67 | +1.01 | -0.89 | -0.67 | +2.56 | 0.35 |
| trendsma200+re_trendsma200 | mild bear regime | 0.68 | -2.21 | -1.81 | -0.67 | +0.26 | 0.42 |
| trendsma200+re_trendsma200 | vol clustering | 0.66 | -1.99 | -1.37 | -0.69 | +0.07 | 0.43 |
| trendsma200+re_trendsma200 | crash gaps | 0.62 | -2.23 | -1.39 | -0.71 | -0.13 | 0.44 |
| trendsma200+re_trendsma200 | V recoveries | 0.62 | -1.91 | -1.34 | -0.85 | +0.27 | 0.44 |
| trendsma200+re_trendsma200 | impairment | 0.63 | -0.58 | -1.33 | -0.72 | +1.47 | 0.41 |
| trailing10%+re_recover+0% | IID, no premium | 0.79 | +0.08 | +0.46 | -0.36 | -0.02 | 0.14 |
| trailing10%+re_recover+0% | IID, drift | 0.89 | -0.64 | -0.40 | -0.22 | -0.02 | 0.13 |
| trailing10%+re_recover+0% | IID, fat tails | 0.90 | -0.61 | -0.35 | -0.29 | +0.03 | 0.12 |
| trailing10%+re_recover+0% | weak trend | 0.84 | -0.33 | -0.49 | -0.36 | +0.52 | 0.13 |
| trailing10%+re_recover+0% | strong trend | 0.72 | +1.81 | -0.81 | -0.60 | +3.22 | 0.11 |
| trailing10%+re_recover+0% | mean reversion | 0.82 | -2.60 | -0.53 | -0.63 | -1.44 | 0.27 |
| trailing10%+re_recover+0% | deep bear regime | 0.77 | +0.59 | -0.57 | -0.36 | +1.52 | 0.11 |
| trailing10%+re_recover+0% | mild bear regime | 0.90 | -0.51 | -0.50 | -0.21 | +0.20 | 0.11 |
| trailing10%+re_recover+0% | vol clustering | 0.87 | -0.63 | -0.45 | -0.28 | +0.09 | 0.12 |
| trailing10%+re_recover+0% | crash gaps | 0.88 | -0.63 | -0.37 | -0.26 | +0.00 | 0.14 |
| trailing10%+re_recover+0% | V recoveries | 0.85 | -0.64 | -0.43 | -0.42 | +0.20 | 0.14 |
| trailing10%+re_recover+0% | impairment | 0.75 | +0.48 | -0.88 | -0.32 | +1.68 | 0.11 |
| trailing10%+re_recover+5% | IID, no premium | 0.34 | +0.66 | +1.09 | -0.34 | -0.09 | 0.06 |
| trailing10%+re_recover+5% | IID, drift | 0.52 | -2.31 | -1.90 | -0.39 | -0.02 | 0.08 |
| trailing10%+re_recover+5% | IID, fat tails | 0.53 | -2.19 | -1.82 | -0.55 | +0.17 | 0.07 |
| trailing10%+re_recover+5% | weak trend | 0.47 | -1.04 | -1.97 | -0.39 | +1.32 | 0.07 |
| trailing10%+re_recover+5% | strong trend | 0.42 | +2.15 | -2.14 | -0.50 | +4.79 | 0.05 |
| trailing10%+re_recover+5% | mean reversion | 0.40 | -6.14 | -2.42 | -0.72 | -3.01 | 0.14 |
| trailing10%+re_recover+5% | deep bear regime | 0.52 | +0.32 | -1.43 | -0.38 | +2.13 | 0.06 |
| trailing10%+re_recover+5% | mild bear regime | 0.61 | -2.14 | -2.22 | -0.30 | +0.38 | 0.07 |
| trailing10%+re_recover+5% | vol clustering | 0.57 | -1.97 | -1.78 | -0.32 | +0.13 | 0.07 |
| trailing10%+re_recover+5% | crash gaps | 0.51 | -2.36 | -1.88 | -0.31 | -0.16 | 0.08 |
| trailing10%+re_recover+5% | V recoveries | 0.50 | -2.69 | -1.86 | -0.49 | -0.35 | 0.09 |
| trailing10%+re_recover+5% | impairment | 0.48 | -1.22 | -1.99 | -0.37 | +1.13 | 0.07 |
| trailing10%+re_cooldown21d | IID, no premium | 0.87 | +0.02 | +0.30 | -0.28 | -0.00 | 0.16 |
| trailing10%+re_cooldown21d | IID, drift | 0.89 | -0.61 | -0.39 | -0.22 | +0.01 | 0.13 |
| trailing10%+re_cooldown21d | IID, fat tails | 0.89 | -0.57 | -0.36 | -0.25 | +0.04 | 0.12 |
| trailing10%+re_cooldown21d | weak trend | 0.88 | -0.08 | -0.35 | -0.26 | +0.53 | 0.14 |
| trailing10%+re_cooldown21d | strong trend | 0.88 | +1.06 | -0.30 | -0.41 | +1.77 | 0.14 |
| trailing10%+re_cooldown21d | mean reversion | 0.78 | -2.00 | -0.67 | -0.64 | -0.70 | 0.25 |
| trailing10%+re_cooldown21d | deep bear regime | 0.90 | +1.60 | -0.21 | -0.26 | +2.07 | 0.12 |
| trailing10%+re_cooldown21d | mild bear regime | 0.91 | -0.32 | -0.47 | -0.18 | +0.33 | 0.11 |
| trailing10%+re_cooldown21d | vol clustering | 0.90 | -0.48 | -0.36 | -0.25 | +0.13 | 0.12 |
| trailing10%+re_cooldown21d | crash gaps | 0.88 | -0.72 | -0.38 | -0.29 | -0.05 | 0.14 |
| trailing10%+re_cooldown21d | V recoveries | 0.87 | +1.39 | -0.37 | -0.32 | +2.09 | 0.15 |
| trailing10%+re_cooldown21d | impairment | 0.89 | +1.40 | -0.33 | -0.23 | +1.97 | 0.13 |
| trailing10%+re_volnorm | IID, no premium | 0.91 | -0.05 | +0.20 | -0.23 | -0.01 | 0.16 |
| trailing10%+re_volnorm | IID, drift | 0.93 | -0.48 | -0.25 | -0.19 | -0.04 | 0.14 |
| trailing10%+re_volnorm | IID, fat tails | 0.93 | -0.39 | -0.24 | -0.23 | +0.08 | 0.13 |
| trailing10%+re_volnorm | weak trend | 0.93 | -0.12 | -0.21 | -0.24 | +0.34 | 0.14 |
| trailing10%+re_volnorm | strong trend | 0.92 | +0.69 | -0.16 | -0.35 | +1.21 | 0.15 |
| trailing10%+re_volnorm | mean reversion | 0.85 | -1.51 | -0.44 | -0.63 | -0.44 | 0.27 |
| trailing10%+re_volnorm | deep bear regime | 0.85 | +3.47 | -0.33 | -0.29 | +4.09 | 0.09 |
| trailing10%+re_volnorm | mild bear regime | 0.90 | +0.06 | -0.55 | -0.20 | +0.82 | 0.10 |
| trailing10%+re_volnorm | vol clustering | 0.86 | -0.57 | -0.51 | -0.25 | +0.19 | 0.10 |
| trailing10%+re_volnorm | crash gaps | 0.91 | -0.61 | -0.29 | -0.29 | -0.02 | 0.14 |
| trailing10%+re_volnorm | V recoveries | 0.88 | -2.80 | -0.34 | -0.37 | -2.10 | 0.15 |
| trailing10%+re_volnorm | impairment | 0.92 | +1.70 | -0.24 | -0.21 | +2.15 | 0.13 |
| trailing10%+re_immediate | IID, no premium | 0.99 | -0.18 | +0.01 | -0.19 | +0.00 | 0.18 |
| trailing10%+re_immediate | IID, drift | 0.99 | -0.17 | -0.01 | -0.16 | +0.00 | 0.15 |
| trailing10%+re_immediate | IID, fat tails | 0.99 | -0.16 | -0.01 | -0.15 | -0.00 | 0.14 |
| trailing10%+re_immediate | weak trend | 0.99 | -0.14 | -0.01 | -0.19 | +0.06 | 0.15 |
| trailing10%+re_immediate | strong trend | 0.99 | -0.08 | +0.00 | -0.20 | +0.11 | 0.17 |
| trailing10%+re_immediate | mean reversion | 0.99 | -0.48 | -0.04 | -0.34 | -0.09 | 0.31 |
| trailing10%+re_immediate | deep bear regime | 0.99 | -0.05 | -0.01 | -0.19 | +0.15 | 0.17 |
| trailing10%+re_immediate | mild bear regime | 0.99 | -0.13 | -0.02 | -0.14 | +0.03 | 0.12 |
| trailing10%+re_immediate | vol clustering | 0.99 | -0.13 | -0.01 | -0.16 | +0.04 | 0.14 |
| trailing10%+re_immediate | crash gaps | 0.99 | -0.19 | -0.01 | -0.17 | -0.01 | 0.16 |
| trailing10%+re_immediate | V recoveries | 0.99 | +0.55 | -0.02 | -0.20 | +0.77 | 0.18 |
| trailing10%+re_immediate | impairment | 0.99 | +0.20 | -0.01 | -0.16 | +0.37 | 0.16 |
| trailing5%+re_cooldown21d | IID, no premium | 0.65 | +0.06 | +0.71 | -0.70 | +0.05 | 0.41 |
| trailing5%+re_cooldown21d | IID, drift | 0.68 | -1.85 | -1.23 | -0.62 | -0.01 | 0.38 |
| trailing5%+re_cooldown21d | IID, fat tails | 0.70 | -1.80 | -1.11 | -0.74 | +0.05 | 0.36 |
| trailing5%+re_cooldown21d | weak trend | 0.68 | -1.18 | -1.13 | -0.63 | +0.58 | 0.39 |
| trailing5%+re_cooldown21d | strong trend | 0.68 | +0.28 | -1.05 | -0.80 | +2.13 | 0.38 |
| trailing5%+re_cooldown21d | mean reversion | 0.52 | -3.70 | -1.81 | -1.28 | -0.62 | 0.58 |
| trailing5%+re_cooldown21d | deep bear regime | 0.73 | +1.54 | -0.68 | -0.60 | +2.82 | 0.32 |
| trailing5%+re_cooldown21d | mild bear regime | 0.73 | -1.51 | -1.52 | -0.56 | +0.57 | 0.32 |
| trailing5%+re_cooldown21d | vol clustering | 0.72 | -1.52 | -1.08 | -0.57 | +0.13 | 0.33 |
| trailing5%+re_cooldown21d | crash gaps | 0.68 | -1.95 | -1.15 | -0.63 | -0.18 | 0.38 |
| trailing5%+re_cooldown21d | V recoveries | 0.67 | +1.91 | -1.14 | -0.70 | +3.75 | 0.39 |
| trailing5%+re_cooldown21d | impairment | 0.68 | +0.08 | -1.11 | -0.58 | +1.76 | 0.38 |
| voltrail3s+re_recover+0% | IID, no premium | 0.87 | +0.06 | +0.31 | -0.23 | -0.02 | 0.09 |
| voltrail3s+re_recover+0% | IID, drift | 0.93 | -0.41 | -0.24 | -0.17 | -0.00 | 0.08 |
| voltrail3s+re_recover+0% | IID, fat tails | 0.94 | -0.38 | -0.21 | -0.12 | -0.05 | 0.08 |
| voltrail3s+re_recover+0% | weak trend | 0.90 | -0.11 | -0.31 | -0.19 | +0.40 | 0.08 |
| voltrail3s+re_recover+0% | strong trend | 0.78 | +1.52 | -0.57 | -0.40 | +2.49 | 0.08 |
| voltrail3s+re_recover+0% | mean reversion | 0.95 | -0.81 | -0.15 | -0.09 | -0.58 | 0.08 |
| voltrail3s+re_recover+0% | deep bear regime | 0.90 | +0.08 | -0.20 | -0.27 | +0.55 | 0.07 |
| voltrail3s+re_recover+0% | mild bear regime | 0.95 | -0.35 | -0.27 | -0.13 | +0.05 | 0.07 |
| voltrail3s+re_recover+0% | vol clustering | 0.93 | -0.39 | -0.23 | -0.21 | +0.05 | 0.07 |
| voltrail3s+re_recover+0% | crash gaps | 0.94 | -0.35 | -0.21 | -0.09 | -0.05 | 0.07 |
| voltrail3s+re_recover+0% | V recoveries | 0.91 | -0.49 | -0.25 | -0.27 | +0.02 | 0.09 |
| voltrail3s+re_recover+0% | impairment | 0.82 | +0.40 | -0.58 | -0.24 | +1.22 | 0.07 |
| fixed10%+re_cooldown21d | IID, no premium | 0.98 | -0.01 | +0.05 | -0.03 | -0.03 | 0.03 |
| fixed10%+re_cooldown21d | IID, drift | 0.99 | -0.05 | -0.02 | -0.05 | +0.02 | 0.01 |
| fixed10%+re_cooldown21d | IID, fat tails | 0.99 | -0.04 | -0.02 | -0.05 | +0.03 | 0.01 |
| fixed10%+re_cooldown21d | weak trend | 0.99 | +0.02 | -0.02 | -0.04 | +0.09 | 0.02 |
| fixed10%+re_cooldown21d | strong trend | 0.97 | +0.51 | -0.00 | -0.13 | +0.64 | 0.03 |
| fixed10%+re_cooldown21d | mean reversion | 0.99 | -0.25 | -0.04 | -0.01 | -0.21 | 0.01 |
| fixed10%+re_cooldown21d | deep bear regime | 0.98 | +0.33 | -0.02 | -0.06 | +0.40 | 0.02 |
| fixed10%+re_cooldown21d | mild bear regime | 0.99 | -0.02 | -0.02 | -0.04 | +0.05 | 0.01 |
| fixed10%+re_cooldown21d | vol clustering | 0.99 | -0.03 | -0.03 | -0.03 | +0.03 | 0.01 |
| fixed10%+re_cooldown21d | crash gaps | 0.99 | -0.04 | -0.02 | -0.03 | +0.01 | 0.01 |
| fixed10%+re_cooldown21d | V recoveries | 0.99 | -0.32 | -0.03 | -0.05 | -0.24 | 0.02 |
| fixed10%+re_cooldown21d | impairment | 0.99 | +0.26 | -0.02 | -0.02 | +0.30 | 0.01 |
| trailing10%_cut0.5+re_recover+0% | IID, no premium | 0.90 | +0.11 | +0.25 | -0.13 | -0.01 | 0.07 |
| trailing10%_cut0.5+re_recover+0% | IID, drift | 0.95 | -0.28 | -0.19 | -0.08 | -0.01 | 0.07 |
| trailing10%_cut0.5+re_recover+0% | IID, fat tails | 0.95 | -0.27 | -0.17 | -0.12 | +0.02 | 0.06 |
| trailing10%_cut0.5+re_recover+0% | weak trend | 0.92 | -0.11 | -0.22 | -0.15 | +0.26 | 0.07 |
| trailing10%_cut0.5+re_recover+0% | strong trend | 0.86 | +1.01 | -0.33 | -0.26 | +1.61 | 0.06 |
| trailing10%_cut0.5+re_recover+0% | mean reversion | 0.91 | -1.18 | -0.27 | -0.19 | -0.72 | 0.14 |
| trailing10%_cut0.5+re_recover+0% | deep bear regime | 0.88 | +0.42 | -0.24 | -0.13 | +0.79 | 0.06 |
| trailing10%_cut0.5+re_recover+0% | mild bear regime | 0.95 | -0.22 | -0.25 | -0.08 | +0.11 | 0.06 |
| trailing10%_cut0.5+re_recover+0% | vol clustering | 0.94 | -0.26 | -0.21 | -0.10 | +0.06 | 0.06 |
| trailing10%_cut0.5+re_recover+0% | crash gaps | 0.94 | -0.27 | -0.18 | -0.09 | -0.00 | 0.07 |
| trailing10%_cut0.5+re_recover+0% | V recoveries | 0.93 | -0.20 | -0.21 | -0.15 | +0.16 | 0.08 |
| trailing10%_cut0.5+re_recover+0% | impairment | 0.87 | +0.35 | -0.41 | -0.10 | +0.86 | 0.06 |
| progressive5%-20%_f0 | IID, no premium | 0.61 | +0.29 | +0.77 | -0.47 | -0.01 | 0.31 |
| progressive5%-20%_f0 | IID, drift | 0.71 | -1.47 | -1.07 | -0.48 | +0.08 | 0.29 |
| progressive5%-20%_f0 | IID, fat tails | 0.72 | -1.44 | -1.01 | -0.50 | +0.08 | 0.26 |
| progressive5%-20%_f0 | weak trend | 0.68 | -0.16 | -1.10 | -0.45 | +1.38 | 0.27 |
| progressive5%-20%_f0 | strong trend | 0.63 | +3.62 | -1.23 | -0.64 | +5.49 | 0.23 |
| progressive5%-20%_f0 | mean reversion | 0.56 | -5.32 | -1.60 | -0.78 | -2.93 | 0.46 |
| progressive5%-20%_f0 | deep bear regime | 0.71 | +1.65 | -0.74 | -0.44 | +2.83 | 0.20 |
| progressive5%-20%_f0 | mild bear regime | 0.77 | -1.17 | -1.27 | -0.34 | +0.43 | 0.23 |
| progressive5%-20%_f0 | vol clustering | 0.75 | -1.20 | -0.96 | -0.37 | +0.13 | 0.25 |
| progressive5%-20%_f0 | crash gaps | 0.69 | -1.59 | -1.11 | -0.38 | -0.10 | 0.29 |
| progressive5%-20%_f0 | V recoveries | 0.69 | -1.55 | -1.03 | -0.58 | +0.07 | 0.29 |
| progressive5%-20%_f0 | impairment | 0.68 | -0.08 | -1.11 | -0.42 | +1.46 | 0.26 |
| ddcap20%_m3 | IID, no premium | 0.39 | +0.96 | +1.04 | -0.07 | -0.01 | 0.03 |
| ddcap20%_m3 | IID, drift | 0.45 | -2.27 | -2.22 | -0.08 | +0.04 | 0.04 |
| ddcap20%_m3 | IID, fat tails | 0.46 | -2.21 | -2.16 | -0.10 | +0.05 | 0.04 |
| ddcap20%_m3 | weak trend | 0.44 | -1.81 | -2.15 | -0.08 | +0.42 | 0.04 |
| ddcap20%_m3 | strong trend | 0.40 | -0.41 | -2.23 | -0.20 | +2.01 | 0.03 |
| ddcap20%_m3 | mean reversion | 0.40 | -3.60 | -2.47 | -0.08 | -1.05 | 0.06 |
| ddcap20%_m3 | deep bear regime | 0.43 | -0.94 | -1.76 | -0.11 | +0.92 | 0.03 |
| ddcap20%_m3 | mild bear regime | 0.48 | -2.97 | -3.05 | -0.06 | +0.15 | 0.04 |
| ddcap20%_m3 | vol clustering | 0.46 | -2.25 | -2.26 | -0.05 | +0.06 | 0.04 |
| ddcap20%_m3 | crash gaps | 0.44 | -2.25 | -2.19 | -0.05 | -0.00 | 0.04 |
| ddcap20%_m3 | V recoveries | 0.45 | -2.37 | -2.14 | -0.17 | -0.06 | 0.04 |
| ddcap20%_m3 | impairment | 0.44 | -1.88 | -2.18 | -0.07 | +0.37 | 0.04 |

## 9. Risk: candidate minus buy-and-hold, 5 bp (maximum drawdown and daily 5% ES, pp)

| Policy | IID, no premium | IID, drift | IID, fat tails | weak trend | strong trend | mean reversion | deep bear regime | mild bear regime | vol clustering | crash gaps | V recoveries | impairment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | -12.1 / +0.31 | -5.5 / +0.21 | -5.7 / +0.32 | -12.0 / +0.24 | -26.0 / +0.30 | +1.6 / +0.31 | -18.9 / +0.64 | -6.2 / +0.26 | -8.2 / +0.39 | -5.9 / +0.30 | -11.0 / +0.29 | -12.9 / +0.25 |
| trailing10%+re_recover+0% | -4.7 / +0.15 | -1.2 / +0.06 | -1.3 / +0.08 | -3.8 / +0.10 | -14.4 / +0.23 | +0.4 / +0.13 | -11.1 / +0.44 | -2.3 / +0.09 | -3.0 / +0.16 | -1.9 / +0.11 | -6.1 / +0.15 | -11.3 / +0.21 |
| trailing10%+re_recover+5% | -19.2 / +0.69 | -9.0 / +0.35 | -9.1 / +0.48 | -15.7 / +0.44 | -30.3 / +0.62 | -4.0 / +0.64 | -23.2 / +0.94 | -8.7 / +0.35 | -11.1 / +0.50 | -9.6 / +0.49 | -13.3 / +0.45 | -16.8 / +0.46 |
| trailing10%+re_cooldown21d | -2.6 / +0.06 | -1.4 / +0.05 | -1.4 / +0.07 | -3.2 / +0.05 | -5.8 / +0.06 | -0.5 / +0.15 | -9.2 / +0.30 | -2.7 / +0.09 | -3.4 / +0.16 | -1.5 / +0.08 | -7.7 / +0.13 | -8.7 / +0.09 |
| trailing10%+re_volnorm | -1.4 / +0.04 | -0.6 / +0.03 | -1.0 / +0.05 | -1.9 / +0.03 | -3.7 / +0.04 | -0.1 / +0.10 | -18.7 / +0.58 | -5.0 / +0.16 | -5.9 / +0.28 | -0.9 / +0.06 | -2.0 / +0.12 | -8.6 / +0.08 |
| trailing10%+re_immediate | +0.4 / +0.00 | +0.3 / +0.00 | +0.3 / +0.00 | +0.2 / +0.00 | +0.0 / +0.00 | +0.6 / +0.01 | -0.2 / +0.03 | +0.1 / +0.01 | +0.1 / +0.02 | +0.3 / +0.01 | -1.4 / +0.02 | -1.2 / +0.01 |
| trailing5%+re_cooldown21d | -7.3 / +0.18 | -4.4 / +0.17 | -4.0 / +0.24 | -7.1 / +0.17 | -12.3 / +0.18 | -3.7 / +0.42 | -16.5 / +0.58 | -5.8 / +0.24 | -7.2 / +0.35 | -4.3 / +0.24 | -11.9 / +0.27 | -11.9 / +0.21 |
| voltrail3s+re_recover+0% | -3.0 / +0.09 | -0.7 / +0.03 | -0.8 / +0.05 | -2.8 / +0.06 | -11.4 / +0.18 | +0.3 / +0.03 | -3.9 / +0.16 | -0.9 / +0.04 | -1.4 / +0.07 | -0.9 / +0.05 | -4.4 / +0.09 | -8.5 / +0.14 |
| fixed10%+re_cooldown21d | -0.4 / +0.01 | -0.1 / +0.00 | -0.1 / +0.01 | -0.4 / +0.01 | -1.6 / +0.01 | +0.3 / +0.01 | -1.5 / +0.05 | -0.2 / +0.01 | -0.5 / +0.02 | -0.2 / +0.01 | -0.4 / +0.01 | -1.3 / +0.01 |
| trailing10%_cut0.5+re_recover+0% | -3.5 / +0.12 | -1.4 / +0.05 | -1.4 / +0.07 | -2.9 / +0.09 | -7.4 / +0.19 | -1.6 / +0.12 | -6.4 / +0.34 | -2.0 / +0.08 | -2.5 / +0.13 | -1.8 / +0.08 | -4.7 / +0.14 | -7.4 / +0.18 |
| progressive5%-20%_f0 | -12.8 / +0.39 | -8.0 / +0.28 | -7.8 / +0.36 | -13.2 / +0.31 | -26.1 / +0.37 | -5.3 / +0.61 | -21.7 / +0.75 | -8.9 / +0.31 | -10.1 / +0.43 | -8.6 / +0.38 | -12.6 / +0.38 | -15.3 / +0.33 |
| ddcap20%_m3 | -27.9 / +1.15 | -20.0 / +1.05 | -19.9 / +1.15 | -24.1 / +1.08 | -34.1 / +1.12 | -24.4 / +1.68 | -29.6 / +1.46 | -18.5 / +1.03 | -21.0 / +1.16 | -21.9 / +1.20 | -23.5 / +1.14 | -24.5 / +1.10 |

Probability of underperforming buy-and-hold over ten years (share of paths, 5 bp):

| Policy | IID, no premium | IID, drift | IID, fat tails | weak trend | strong trend | mean reversion | deep bear regime | mild bear regime | vol clustering | crash gaps | V recoveries | impairment |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | 0.51 | 0.78 | 0.79 | 0.58 | 0.28 | 0.94 | 0.48 | 0.82 | 0.76 | 0.78 | 0.76 | 0.60 |
| trailing10%+re_recover+0% | 0.74 | 0.89 | 0.88 | 0.80 | 0.57 | 0.95 | 0.66 | 0.88 | 0.85 | 0.87 | 0.86 | 0.61 |
| trailing10%+re_recover+5% | 0.49 | 0.82 | 0.82 | 0.70 | 0.48 | 0.94 | 0.60 | 0.85 | 0.80 | 0.82 | 0.83 | 0.71 |
| trailing10%+re_cooldown21d | 0.50 | 0.64 | 0.64 | 0.53 | 0.34 | 0.72 | 0.31 | 0.59 | 0.60 | 0.66 | 0.29 | 0.30 |
| trailing10%+re_volnorm | 0.51 | 0.64 | 0.63 | 0.55 | 0.37 | 0.70 | 0.20 | 0.50 | 0.62 | 0.64 | 0.90 | 0.25 |
| trailing10%+re_immediate | 0.66 | 0.67 | 0.65 | 0.64 | 0.58 | 0.71 | 0.53 | 0.63 | 0.60 | 0.69 | 0.19 | 0.37 |
| trailing5%+re_cooldown21d | 0.49 | 0.74 | 0.74 | 0.66 | 0.50 | 0.82 | 0.39 | 0.71 | 0.71 | 0.73 | 0.30 | 0.52 |
| voltrail3s+re_recover+0% | 0.79 | 0.90 | 0.90 | 0.81 | 0.60 | 0.96 | 0.81 | 0.91 | 0.89 | 0.89 | 0.89 | 0.63 |
| fixed10%+re_cooldown21d | 0.40 | 0.30 | 0.30 | 0.31 | 0.21 | 0.42 | 0.23 | 0.23 | 0.29 | 0.32 | 0.43 | 0.23 |
| trailing10%_cut0.5+re_recover+0% | 0.71 | 0.87 | 0.86 | 0.77 | 0.53 | 0.93 | 0.62 | 0.85 | 0.83 | 0.85 | 0.81 | 0.55 |
| progressive5%-20%_f0 | 0.52 | 0.80 | 0.81 | 0.60 | 0.29 | 0.96 | 0.44 | 0.79 | 0.77 | 0.79 | 0.80 | 0.59 |
| ddcap20%_m3 | 0.41 | 0.82 | 0.82 | 0.74 | 0.58 | 0.94 | 0.66 | 0.89 | 0.82 | 0.81 | 0.82 | 0.75 |

## 10. Exit episodes, 5 bp

Exits a year; share of time out; whipsaw share (closed episodes bought back above the exit); missed recovery and avoided loss (pp a year of log price move while out); churn share (re-exit within 10 sessions of a re-entry).

| Policy | Environment | Exits/yr | Out | Whipsaw | Missed | Avoided | Net avoided | Churn |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| trendsma200+re_trendsma200 | IID, drift | 4.72 | 0.38 | 0.90 | 5.43 | 2.96 | -2.47 | 0.69 |
| trendsma200+re_trendsma200 | strong trend | 3.34 | 0.42 | 0.87 | 3.74 | 7.14 | +3.40 | 0.70 |
| trendsma200+re_trendsma200 | mean reversion | 5.53 | 0.40 | 0.91 | 9.43 | 3.44 | -5.99 | 0.69 |
| trendsma200+re_trendsma200 | deep bear regime | 3.66 | 0.33 | 0.90 | 4.40 | 5.13 | +0.73 | 0.68 |
| trendsma200+re_trendsma200 | V recoveries | 4.54 | 0.38 | 0.89 | 5.29 | 3.06 | -2.23 | 0.67 |
| trendsma200+re_trendsma200 | impairment | 4.25 | 0.37 | 0.89 | 4.94 | 4.03 | -0.91 | 0.68 |
| trailing10%+re_recover+0% | IID, drift | 1.34 | 0.11 | 1.00 | 0.96 | 0.23 | -0.73 | 0.00 |
| trailing10%+re_recover+0% | strong trend | 1.13 | 0.28 | 1.00 | 0.77 | 2.14 | +1.37 | 0.00 |
| trailing10%+re_recover+0% | mean reversion | 2.76 | 0.18 | 1.00 | 2.96 | 0.28 | -2.68 | 0.02 |
| trailing10%+re_recover+0% | deep bear regime | 1.09 | 0.23 | 1.00 | 1.13 | 1.36 | +0.24 | 0.07 |
| trailing10%+re_recover+0% | V recoveries | 1.48 | 0.14 | 1.00 | 1.09 | 0.30 | -0.79 | 0.01 |
| trailing10%+re_recover+0% | impairment | 1.09 | 0.25 | 1.00 | 0.76 | 0.84 | +0.08 | 0.01 |
| trailing10%+re_recover+5% | IID, drift | 0.78 | 0.48 | 1.00 | 3.99 | 0.80 | -3.19 | 0.00 |
| trailing10%+re_recover+5% | strong trend | 0.52 | 0.58 | 1.00 | 2.48 | 3.53 | +1.05 | 0.00 |
| trailing10%+re_recover+5% | mean reversion | 1.47 | 0.60 | 1.00 | 8.12 | 0.92 | -7.20 | 0.02 |
| trailing10%+re_recover+5% | deep bear regime | 0.56 | 0.48 | 1.00 | 2.82 | 2.25 | -0.58 | 0.05 |
| trailing10%+re_recover+5% | V recoveries | 0.87 | 0.49 | 1.00 | 4.52 | 0.91 | -3.60 | 0.01 |
| trailing10%+re_recover+5% | impairment | 0.70 | 0.52 | 1.00 | 3.52 | 1.33 | -2.19 | 0.00 |
| trailing10%+re_cooldown21d | IID, drift | 1.33 | 0.11 | 0.54 | 2.82 | 2.13 | -0.70 | 0.00 |
| trailing10%+re_cooldown21d | strong trend | 1.47 | 0.12 | 0.45 | 2.44 | 3.41 | +0.97 | 0.00 |
| trailing10%+re_cooldown21d | mean reversion | 2.59 | 0.22 | 0.55 | 8.08 | 5.90 | -2.18 | 0.02 |
| trailing10%+re_cooldown21d | deep bear regime | 1.24 | 0.10 | 0.47 | 2.79 | 4.30 | +1.51 | 0.07 |
| trailing10%+re_cooldown21d | V recoveries | 1.51 | 0.13 | 0.48 | 2.89 | 4.17 | +1.28 | 0.01 |
| trailing10%+re_cooldown21d | impairment | 1.30 | 0.11 | 0.51 | 2.62 | 3.94 | +1.32 | 0.01 |
| trailing10%+re_volnorm | IID, drift | 1.39 | 0.07 | 0.54 | 2.03 | 1.54 | -0.48 | 0.00 |
| trailing10%+re_volnorm | strong trend | 1.57 | 0.08 | 0.46 | 1.80 | 2.50 | +0.70 | 0.00 |
| trailing10%+re_volnorm | mean reversion | 2.81 | 0.15 | 0.53 | 6.04 | 4.52 | -1.52 | 0.02 |
| trailing10%+re_volnorm | deep bear regime | 0.87 | 0.15 | 0.44 | 1.74 | 5.01 | +3.27 | 0.04 |
| trailing10%+re_volnorm | V recoveries | 1.55 | 0.11 | 0.59 | 4.48 | 1.60 | -2.88 | 0.01 |
| trailing10%+re_volnorm | impairment | 1.33 | 0.08 | 0.49 | 1.78 | 3.45 | +1.67 | 0.00 |
| trailing10%+re_immediate | IID, drift | 1.49 | 0.01 | 0.51 | 0.62 | 0.58 | -0.04 | 0.00 |
| trailing10%+re_immediate | strong trend | 1.75 | 0.01 | 0.48 | 0.67 | 0.74 | +0.07 | 0.00 |
| trailing10%+re_immediate | mean reversion | 3.23 | 0.01 | 0.51 | 2.02 | 1.84 | -0.17 | 0.02 |
| trailing10%+re_immediate | deep bear regime | 1.70 | 0.01 | 0.49 | 1.05 | 1.16 | +0.12 | 0.08 |
| trailing10%+re_immediate | V recoveries | 1.90 | 0.01 | 0.40 | 0.63 | 1.35 | +0.73 | 0.14 |
| trailing10%+re_immediate | impairment | 1.58 | 0.01 | 0.44 | 0.57 | 0.91 | +0.34 | 0.09 |
| trailing5%+re_cooldown21d | IID, drift | 3.89 | 0.32 | 0.55 | 8.27 | 6.18 | -2.10 | 0.10 |
| trailing5%+re_cooldown21d | strong trend | 3.90 | 0.32 | 0.50 | 7.79 | 7.83 | +0.04 | 0.12 |
| trailing5%+re_cooldown21d | mean reversion | 5.82 | 0.48 | 0.54 | 17.63 | 13.53 | -4.10 | 0.29 |
| trailing5%+re_cooldown21d | deep bear regime | 3.18 | 0.26 | 0.52 | 6.94 | 8.29 | +1.35 | 0.23 |
| trailing5%+re_cooldown21d | V recoveries | 3.93 | 0.33 | 0.51 | 7.94 | 9.59 | +1.65 | 0.11 |
| trailing5%+re_cooldown21d | impairment | 3.79 | 0.31 | 0.55 | 8.31 | 8.13 | -0.18 | 0.10 |
| voltrail3s+re_recover+0% | IID, drift | 0.81 | 0.07 | 1.00 | 0.58 | 0.13 | -0.45 | 0.00 |
| voltrail3s+re_recover+0% | strong trend | 0.77 | 0.21 | 1.00 | 0.53 | 1.70 | +1.17 | 0.00 |
| voltrail3s+re_recover+0% | mean reversion | 0.84 | 0.04 | 1.00 | 0.89 | 0.07 | -0.82 | 0.00 |
| voltrail3s+re_recover+0% | deep bear regime | 0.69 | 0.10 | 1.00 | 0.59 | 0.54 | -0.05 | 0.00 |
| voltrail3s+re_recover+0% | V recoveries | 0.98 | 0.09 | 1.00 | 0.73 | 0.16 | -0.57 | 0.00 |
| voltrail3s+re_recover+0% | impairment | 0.70 | 0.18 | 1.00 | 0.48 | 0.59 | +0.11 | 0.00 |
| fixed10%+re_cooldown21d | IID, drift | 0.11 | 0.01 | 0.53 | 0.24 | 0.19 | -0.05 | 0.00 |
| fixed10%+re_cooldown21d | strong trend | 0.31 | 0.03 | 0.38 | 0.41 | 0.90 | +0.49 | 0.00 |
| fixed10%+re_cooldown21d | mean reversion | 0.14 | 0.01 | 0.61 | 0.52 | 0.26 | -0.26 | 0.02 |
| fixed10%+re_cooldown21d | deep bear regime | 0.20 | 0.02 | 0.44 | 0.47 | 0.78 | +0.31 | 0.08 |
| fixed10%+re_cooldown21d | V recoveries | 0.16 | 0.01 | 0.60 | 0.66 | 0.33 | -0.34 | 0.02 |
| fixed10%+re_cooldown21d | impairment | 0.13 | 0.01 | 0.45 | 0.23 | 0.48 | +0.25 | 0.02 |
| trailing10%_cut0.5+re_recover+0% | IID, drift | 1.34 | 0.11 | 1.00 | 0.96 | 0.23 | -0.73 | 0.00 |
| trailing10%_cut0.5+re_recover+0% | strong trend | 1.13 | 0.28 | 1.00 | 0.77 | 2.14 | +1.37 | 0.00 |
| trailing10%_cut0.5+re_recover+0% | mean reversion | 2.76 | 0.18 | 1.00 | 2.96 | 0.28 | -2.68 | 0.02 |
| trailing10%_cut0.5+re_recover+0% | deep bear regime | 1.09 | 0.23 | 1.00 | 1.13 | 1.36 | +0.24 | 0.07 |
| trailing10%_cut0.5+re_recover+0% | V recoveries | 1.48 | 0.14 | 1.00 | 1.09 | 0.30 | -0.79 | 0.01 |
| trailing10%_cut0.5+re_recover+0% | impairment | 1.09 | 0.25 | 1.00 | 0.76 | 0.84 | +0.08 | 0.01 |

## 11. Exit x re-entry grid (descriptive, 1,000 paths, 5 bp)

Share of the variance of (policy minus exposure-matched) growth across the 13 x 7 full-exit grid explained by the exit rule, the re-entry rule and their interaction; then the same without immediate re-entry; then partial (cut half) minus full liquidation, both with recovery re-entry, mean over 13 exits (pp, vs matched exposure) and how many exits favour partial.

| Environment | Exit | Re-entry | Interaction | Exit (no immediate) | Re-entry (no immediate) | Partial − full | Exits favouring partial |
|---|---:|---:|---:|---:|---:|---:|---:|
| IID, no premium | 37% | 9% | 55% | 60% | 4% | +0.17 | 13/13 |
| IID, drift | 42% | 8% | 50% | 71% | 3% | +0.17 | 13/13 |
| IID, fat tails | 43% | 7% | 50% | 73% | 2% | +0.18 | 13/13 |
| weak trend | 7% | 28% | 65% | 28% | 36% | -0.10 | 0/13 |
| strong trend | 23% | 52% | 25% | 58% | 32% | -1.03 | 0/13 |
| mean reversion | 77% | 4% | 19% | 83% | 7% | +0.78 | 13/13 |
| deep bear regime | 26% | 40% | 34% | 56% | 28% | -0.19 | 0/13 |
| mild bear regime | 31% | 13% | 56% | 55% | 6% | +0.09 | 13/13 |
| vol clustering | 41% | 8% | 51% | 72% | 2% | +0.18 | 13/13 |
| crash gaps | 44% | 7% | 49% | 73% | 2% | +0.19 | 13/13 |
| V recoveries | 25% | 29% | 46% | 28% | 42% | +0.22 | 13/13 |
| impairment | 37% | 22% | 41% | 80% | 6% | -0.21 | 1/13 |

## 12. P2 primary: breakdown response minus continuing, design skill, 5 bp

| Environment | cusum_fallback | cusum_suspend | rollmean252_fallback | active_dd_fallback | bayes252_gradual | bocpd_gradual | oracle |
|---|---:|---:|---:|---:|---:|---:|---:|
| none_ic0.02 | -0.04 = | -0.25 w | -0.06 = | -0.02 = | -0.05 = | -0.08 = | +0.00 |
| none_ic0.05 | -0.15 = | -0.32 W | -0.16 = | -0.05 = | -0.29 W | -0.31 W | +0.00 |
| none_ic0.1 | -0.20 = | -0.32 W | -0.26 W | -0.05 = | -0.57 W | -0.53 W | +0.00 |
| decay_ic0.02 | +0.01 = | -0.25 W | -0.01 = | +0.01 = | -0.01 = | -0.01 = | +0.05 |
| decay_ic0.05 | +0.02 = | -0.47 W | -0.01 = | +0.01 = | -0.07 = | -0.10 = | -0.04 |
| decay_ic0.1 | -0.00 = | -0.80 W↓ | -0.02 = | +0.01 = | -0.24 w | -0.26 W | -0.31 |
| vanish_ic0.02 | +0.03 = | -0.28 W | +0.03 = | +0.03 = | +0.01 = | +0.03 = | +0.19 |
| vanish_ic0.05 | +0.04 = | -0.50 W | -0.01 = | +0.02 = | -0.05 = | -0.07 = | +0.12 |
| vanish_ic0.1 | +0.07 = | -0.95 W↓ | +0.03 = | +0.06 = | -0.14 = | -0.16 = | +0.16 |
| invert_ic0.02 | +0.21 = | -0.28 W | +0.18 = | +0.18 = | +0.12 = | +0.21 = | +0.70 |
| invert_ic0.05 | +1.00 B↓ | -0.12 =↓ | +0.89 B↓ | +0.90 B↓ | +0.85 B↓ | +0.90 B↓ | +1.51 |
| invert_ic0.1 | +2.57 B↓ | +1.18 B↓ | +2.52 B↓ | +2.55 B↓ | +2.47 B↓ | +2.39 B↓ | +3.01 |
| temporary_ic0.02 | -0.05 = | -0.23 w | -0.07 = | -0.04 = | -0.05 = | -0.08 = | +0.03 |
| temporary_ic0.05 | -0.19 = | -0.43 W | -0.23 w | -0.08 = | -0.27 W | -0.31 W | +0.02 |
| temporary_ic0.1 | -0.41 W | -0.71 W | -0.46 W | -0.11 = | -0.61 W | -0.59 W | +0.03 |
| temporary_invert_ic0.02 | -0.04 = | -0.31 W | -0.05 = | -0.03 = | -0.04 = | -0.07 = | +0.10 |
| temporary_invert_ic0.05 | -0.29 W | -0.72 W | -0.28 W | -0.13 = | -0.21 = | -0.28 W | +0.26 |
| temporary_invert_ic0.1 | -0.70 W | -1.33 W | -0.80 W | -0.22 = | -0.49 W | -0.48 W | +0.49 |

## S6: breakdown response vs the benchmark fallback, design skill

| Environment | cusum_fallback | cusum_suspend | rollmean252_fallback | active_dd_fallback | bayes252_gradual | bocpd_gradual |
|---|---:|---:|---:|---:|---:|---:|
| none_ic0.02 | +0.64 B | +0.43 B | +0.62 B | +0.65 B | +0.63 B | +0.60 B |
| none_ic0.05 | +1.88 B | +1.70 B↓ | +1.86 B | +1.97 B | +1.74 B | +1.71 B |
| none_ic0.1 | +4.14 B↓ | +4.02 B↓ | +4.08 B↓ | +4.29 B↓ | +3.76 B↓ | +3.80 B↓ |
| decay_ic0.02 | +0.27 B | +0.00 = | +0.25 b | +0.26 B | +0.24 b | +0.24 b |
| decay_ic0.05 | +0.86 B | +0.37 B | +0.83 B | +0.84 B | +0.76 B | +0.74 B |
| decay_ic0.1 | +2.05 B↓ | +1.25 B↓ | +2.03 B↓ | +2.06 B↓ | +1.81 B↓ | +1.80 B↓ |
| vanish_ic0.02 | +0.12 = | -0.19 w | +0.12 = | +0.11 = | +0.09 = | +0.11 = |
| vanish_ic0.05 | +0.75 B | +0.21 b | +0.71 B | +0.73 B | +0.66 B | +0.64 B |
| vanish_ic0.1 | +1.61 B | +0.60 B↓ | +1.57 B | +1.60 B | +1.40 B | +1.39 B |
| invert_ic0.02 | -0.22 w | -0.71 W | -0.25 W | -0.25 w | -0.31 W | -0.22 w |
| invert_ic0.05 | +0.30 B | -0.82 W↓ | +0.18 = | +0.20 = | +0.15 = | +0.19 = |
| invert_ic0.1 | +1.23 B | -0.16 w↓ | +1.19 B | +1.21 B | +1.13 B | +1.06 B |
| temporary_ic0.02 | +0.56 B | +0.38 B | +0.54 B | +0.57 B | +0.56 B | +0.53 B |
| temporary_ic0.05 | +1.62 B | +1.39 B | +1.58 B | +1.73 B | +1.55 B | +1.51 B |
| temporary_ic0.1 | +3.46 B↓ | +3.16 B↓ | +3.41 B↓ | +3.76 B↓ | +3.26 B↓ | +3.28 B↓ |
| temporary_invert_ic0.02 | +0.46 B | +0.19 b | +0.45 B | +0.47 B | +0.46 B | +0.43 B |
| temporary_invert_ic0.05 | +1.31 B | +0.87 B | +1.31 B | +1.46 B | +1.38 B | +1.32 B |
| temporary_invert_ic0.1 | +2.74 B↓ | +2.11 B↓ | +2.64 B↓ | +3.22 B↓ | +2.95 B↓ | +2.96 B↓ |

## S7: breakdown response vs continuing, assumed skill x0.5

| Environment | cusum_fallback | cusum_suspend | rollmean252_fallback | active_dd_fallback | bayes252_gradual | bocpd_gradual |
|---|---:|---:|---:|---:|---:|---:|
| none_ic0.02 | -0.04 = | -0.25 w | -0.06 = | -0.02 = | -0.02 = | -0.03 = |
| none_ic0.05 | -0.12 = | -0.25 W | -0.13 = | -0.05 = | -0.10 = | -0.10 = |
| none_ic0.1 | -0.14 = | -0.22 = | -0.16 = | -0.05 = | -0.14 = | -0.10 = |
| decay_ic0.02 | +0.01 = | -0.26 W | -0.01 = | +0.01 = | -0.00 = | -0.00 = |
| decay_ic0.05 | +0.01 = | -0.46 W | -0.01 = | +0.01 = | -0.02 = | -0.03 = |
| decay_ic0.1 | -0.01 = | -0.68 W↓ | -0.03 = | +0.01 = | -0.05 = | -0.06 = |
| vanish_ic0.02 | +0.03 = | -0.28 W | +0.03 = | +0.03 = | +0.00 = | +0.01 = |
| vanish_ic0.05 | +0.03 = | -0.47 W | -0.01 = | +0.02 = | -0.01 = | -0.02 = |
| vanish_ic0.1 | +0.05 = | -0.82 W↓ | +0.02 = | +0.06 = | -0.00 = | -0.02 = |
| invert_ic0.02 | +0.21 = | -0.28 W | +0.17 = | +0.18 = | +0.06 = | +0.10 = |
| invert_ic0.05 | +1.00 B↓ | -0.13 =↓ | +0.86 B↓ | +0.90 B↓ | +0.51 B | +0.63 B |
| invert_ic0.1 | +2.59 B↓ | +1.19 B↓ | +2.49 B↓ | +2.55 B↓ | +2.31 B↓ | +2.23 B↓ |
| temporary_ic0.02 | -0.05 = | -0.22 w | -0.06 = | -0.04 = | -0.02 = | -0.03 = |
| temporary_ic0.05 | -0.16 = | -0.35 W | -0.19 = | -0.08 = | -0.10 = | -0.10 = |
| temporary_ic0.1 | -0.25 w | -0.46 W | -0.28 W | -0.11 = | -0.17 = | -0.13 = |
| temporary_invert_ic0.02 | -0.05 = | -0.33 W | -0.05 = | -0.03 = | -0.02 = | -0.03 = |
| temporary_invert_ic0.05 | -0.23 = | -0.59 W | -0.24 w | -0.13 = | -0.07 = | -0.10 = |
| temporary_invert_ic0.1 | -0.34 W | -0.76 W | -0.46 W | -0.22 = | -0.10 = | -0.11 = |

## S7: breakdown response vs continuing, assumed skill x2

| Environment | cusum_fallback | cusum_suspend | rollmean252_fallback | active_dd_fallback | bayes252_gradual | bocpd_gradual |
|---|---:|---:|---:|---:|---:|---:|
| none_ic0.02 | -0.03 = | -0.22 w | -0.06 = | -0.02 = | -0.12 = | -0.18 = |
| none_ic0.05 | -0.14 = | -0.30 W | -0.20 = | -0.05 = | -0.72 W | -0.78 W |
| none_ic0.1 | -0.24 w | -0.41 W | -0.50 W | -0.05 = | -1.83 W | -1.76 W |
| decay_ic0.02 | +0.01 = | -0.24 w | -0.00 = | +0.01 = | -0.04 = | -0.05 = |
| decay_ic0.05 | +0.04 = | -0.40 W | -0.01 = | +0.01 = | -0.24 w | -0.26 W |
| decay_ic0.1 | +0.04 = | -0.71 W↓ | -0.05 = | +0.01 = | -0.82 W | -0.80 W |
| vanish_ic0.02 | +0.03 = | -0.26 W | +0.03 = | +0.03 = | +0.01 = | +0.03 = |
| vanish_ic0.05 | +0.04 = | -0.46 W | -0.01 = | +0.02 = | -0.18 = | -0.20 = |
| vanish_ic0.1 | +0.09 = | -0.80 W↓ | +0.03 = | +0.06 = | -0.57 W | -0.56 W |
| invert_ic0.02 | +0.19 = | -0.26 W | +0.18 = | +0.18 = | +0.25 b | +0.33 B |
| invert_ic0.05 | +0.93 B↓ | -0.06 =↓ | +0.91 B↓ | +0.90 B↓ | +1.00 B↓ | +0.97 B↓ |
| invert_ic0.1 | +2.37 B↓ | +1.12 B↓ | +2.53 B↓ | +2.55 B↓ | +2.18 B↓ | +2.15 B↓ |
| temporary_ic0.02 | -0.05 = | -0.21 = | -0.06 = | -0.04 = | -0.12 = | -0.17 = |
| temporary_ic0.05 | -0.21 = | -0.45 W | -0.27 W | -0.08 = | -0.67 W | -0.72 W |
| temporary_ic0.1 | -0.57 W | -0.98 W | -0.86 W | -0.11 = | -1.75 W | -1.66 W |
| temporary_invert_ic0.02 | -0.04 = | -0.28 W | -0.06 = | -0.03 = | -0.10 = | -0.15 = |
| temporary_invert_ic0.05 | -0.28 W | -0.66 W | -0.35 W | -0.13 = | -0.56 W | -0.62 W |
| temporary_invert_ic0.1 | -1.12 W | -1.88 W | -1.54 W | -0.22 = | -1.51 W | -1.38 W |

## 13. Detection statistics, design skill

False alarm = share of paths with an alarm before the break (intact paths: in ten years). Detected = share of broken paths alarmed after the break. Delay and recovery delay in sessions (median). For gradual rules 'alarmed' means the active part is scaled below half.

| Environment | Policy | False alarm | Detected | Delay | Recovery delay | Never resumed | Alarmed while intact |
|---|---|---:|---:|---:|---:|---:|---:|
| none_ic0.05 | cusum_fallback | 0.21 | – | – | – | – | 0.07 |
| none_ic0.05 | cusum_suspend | 0.21 | – | – | – | – | 0.07 |
| none_ic0.05 | rollmean252_fallback | 0.21 | – | – | – | – | 0.08 |
| none_ic0.05 | active_dd_fallback | 0.18 | – | – | – | – | 0.03 |
| none_ic0.05 | bayes252_gradual | 0.92 | – | – | – | – | 0.08 |
| none_ic0.05 | bocpd_gradual | 0.79 | – | – | – | – | 0.10 |
| none_ic0.1 | cusum_fallback | 0.22 | – | – | – | – | 0.05 |
| none_ic0.1 | cusum_suspend | 0.22 | – | – | – | – | 0.05 |
| none_ic0.1 | rollmean252_fallback | 0.24 | – | – | – | – | 0.06 |
| none_ic0.1 | active_dd_fallback | 0.20 | – | – | – | – | 0.01 |
| none_ic0.1 | bayes252_gradual | 0.95 | – | – | – | – | 0.09 |
| none_ic0.1 | bocpd_gradual | 0.91 | – | – | – | – | 0.08 |
| decay_ic0.05 | cusum_fallback | 0.06 | 0.64 | 870 | – | – | 0.02 |
| decay_ic0.05 | cusum_suspend | 0.06 | 0.64 | 870 | – | – | 0.02 |
| decay_ic0.05 | rollmean252_fallback | 0.11 | 0.49 | 724 | – | – | 0.06 |
| decay_ic0.05 | active_dd_fallback | 0.06 | 0.55 | 845 | – | – | 0.02 |
| decay_ic0.05 | bayes252_gradual | 0.66 | 0.97 | 396 | – | – | 0.08 |
| decay_ic0.05 | bocpd_gradual | 0.60 | 0.87 | 462 | – | – | 0.12 |
| decay_ic0.1 | cusum_fallback | 0.08 | 0.92 | 696 | – | – | 0.03 |
| decay_ic0.1 | cusum_suspend | 0.08 | 0.92 | 696 | – | – | 0.03 |
| decay_ic0.1 | rollmean252_fallback | 0.10 | 0.82 | 690 | – | – | 0.04 |
| decay_ic0.1 | active_dd_fallback | 0.08 | 0.80 | 734 | – | – | 0.01 |
| decay_ic0.1 | bayes252_gradual | 0.78 | 1.00 | 352 | – | – | 0.11 |
| decay_ic0.1 | bocpd_gradual | 0.77 | 0.98 | 407 | – | – | 0.12 |
| vanish_ic0.05 | cusum_fallback | 0.04 | 0.70 | 731 | – | – | 0.01 |
| vanish_ic0.05 | cusum_suspend | 0.04 | 0.70 | 731 | – | – | 0.01 |
| vanish_ic0.05 | rollmean252_fallback | 0.10 | 0.53 | 592 | – | – | 0.05 |
| vanish_ic0.05 | active_dd_fallback | 0.06 | 0.59 | 686 | – | – | 0.01 |
| vanish_ic0.05 | bayes252_gradual | 0.67 | 0.98 | 261 | – | – | 0.08 |
| vanish_ic0.05 | bocpd_gradual | 0.60 | 0.90 | 304 | – | – | 0.12 |
| vanish_ic0.1 | cusum_fallback | 0.06 | 0.97 | 476 | – | – | 0.02 |
| vanish_ic0.1 | cusum_suspend | 0.06 | 0.97 | 476 | – | – | 0.02 |
| vanish_ic0.1 | rollmean252_fallback | 0.09 | 0.90 | 463 | – | – | 0.04 |
| vanish_ic0.1 | active_dd_fallback | 0.08 | 0.89 | 501 | – | – | 0.01 |
| vanish_ic0.1 | bayes252_gradual | 0.79 | 1.00 | 172 | – | – | 0.11 |
| vanish_ic0.1 | bocpd_gradual | 0.78 | 1.00 | 188 | – | – | 0.11 |
| invert_ic0.05 | cusum_fallback | 0.05 | 0.98 | 461 | – | – | 0.02 |
| invert_ic0.05 | cusum_suspend | 0.05 | 0.98 | 461 | – | – | 0.02 |
| invert_ic0.05 | rollmean252_fallback | 0.09 | 0.90 | 423 | – | – | 0.05 |
| invert_ic0.05 | active_dd_fallback | 0.05 | 0.95 | 475 | – | – | 0.01 |
| invert_ic0.05 | bayes252_gradual | 0.67 | 1.00 | 158 | – | – | 0.08 |
| invert_ic0.05 | bocpd_gradual | 0.63 | 1.00 | 194 | – | – | 0.12 |
| invert_ic0.1 | cusum_fallback | 0.07 | 1.00 | 207 | – | – | 0.02 |
| invert_ic0.1 | cusum_suspend | 0.07 | 1.00 | 207 | – | – | 0.02 |
| invert_ic0.1 | rollmean252_fallback | 0.10 | 1.00 | 200 | – | – | 0.04 |
| invert_ic0.1 | active_dd_fallback | 0.08 | 1.00 | 196 | – | – | 0.01 |
| invert_ic0.1 | bayes252_gradual | 0.77 | 1.00 | 94 | – | – | 0.11 |
| invert_ic0.1 | bocpd_gradual | 0.75 | 1.00 | 94 | – | – | 0.12 |
| temporary_ic0.05 | cusum_fallback | 0.04 | 0.29 | 378 | 0 | 0.04 | 0.10 |
| temporary_ic0.05 | cusum_suspend | 0.04 | 0.29 | 378 | 0 | 0.04 | 0.10 |
| temporary_ic0.05 | rollmean252_fallback | 0.11 | 0.27 | 170 | 0 | 0.09 | 0.12 |
| temporary_ic0.05 | active_dd_fallback | 0.06 | 0.24 | 325 | 0 | 0.01 | 0.05 |
| temporary_ic0.05 | bayes252_gradual | 0.67 | 0.86 | 207 | 0 | 0.00 | 0.09 |
| temporary_ic0.05 | bocpd_gradual | 0.61 | 0.68 | 178 | 0 | 0.00 | 0.12 |
| temporary_ic0.1 | cusum_fallback | 0.07 | 0.40 | 228 | 0 | 0.02 | 0.11 |
| temporary_ic0.1 | cusum_suspend | 0.07 | 0.40 | 228 | 0 | 0.02 | 0.11 |
| temporary_ic0.1 | rollmean252_fallback | 0.10 | 0.40 | 206 | 0 | 0.05 | 0.12 |
| temporary_ic0.1 | active_dd_fallback | 0.07 | 0.34 | 216 | 0 | 0.00 | 0.03 |
| temporary_ic0.1 | bayes252_gradual | 0.78 | 0.91 | 153 | 0 | 0.00 | 0.12 |
| temporary_ic0.1 | bocpd_gradual | 0.75 | 0.82 | 142 | 0 | 0.00 | 0.10 |
| temporary_invert_ic0.05 | cusum_fallback | 0.06 | 0.44 | 250 | 0 | 0.10 | 0.17 |
| temporary_invert_ic0.05 | cusum_suspend | 0.06 | 0.44 | 250 | 0 | 0.10 | 0.17 |
| temporary_invert_ic0.05 | rollmean252_fallback | 0.10 | 0.40 | 200 | 0 | 0.14 | 0.18 |
| temporary_invert_ic0.05 | active_dd_fallback | 0.05 | 0.39 | 234 | 0 | 0.02 | 0.09 |
| temporary_invert_ic0.05 | bayes252_gradual | 0.67 | 0.92 | 140 | 0 | 0.00 | 0.12 |
| temporary_invert_ic0.05 | bocpd_gradual | 0.61 | 0.80 | 132 | 0 | 0.00 | 0.16 |
| temporary_invert_ic0.1 | cusum_fallback | 0.07 | 0.78 | 173 | 318 | 0.06 | 0.22 |
| temporary_invert_ic0.1 | cusum_suspend | 0.07 | 0.78 | 173 | 318 | 0.06 | 0.22 |
| temporary_invert_ic0.1 | rollmean252_fallback | 0.11 | 0.80 | 178 | 298 | 0.11 | 0.24 |
| temporary_invert_ic0.1 | active_dd_fallback | 0.07 | 0.74 | 155 | 97 | 0.01 | 0.10 |
| temporary_invert_ic0.1 | bayes252_gradual | 0.77 | 0.99 | 88 | 106 | 0.00 | 0.16 |
| temporary_invert_ic0.1 | bocpd_gradual | 0.75 | 0.97 | 88 | 71 | 0.00 | 0.15 |

## 14. Calibrated thresholds

- IC 0.02, assumed skill x1: cusum 70.2, rollmean252 2.85, active_dd 3.89, hmm_switch 0.5
- IC 0.02, assumed skill x0.5: cusum 64.5, rollmean252 2.7, active_dd 3.89, hmm_switch 0.5
- IC 0.02, assumed skill x2: cusum 84.5, rollmean252 3.15, active_dd 3.89, hmm_switch 0.5
- IC 0.05, assumed skill x1: cusum 54.9, rollmean252 2.78, active_dd 2.62, hmm_switch 0.5
- IC 0.05, assumed skill x0.5: cusum 46.2, rollmean252 2.42, active_dd 2.62, hmm_switch 0.5
- IC 0.05, assumed skill x2: cusum 84.4, rollmean252 3.56, active_dd 2.62, hmm_switch 0.131
- IC 0.1, assumed skill x1: cusum 41.9, rollmean252 2.82, active_dd 1.7, hmm_switch 0.358
- IC 0.1, assumed skill x0.5: cusum 32, rollmean252 2.07, active_dd 1.7, hmm_switch 0.5
- IC 0.1, assumed skill x2: cusum 91.3, rollmean252 4.37, active_dd 1.7, hmm_switch 0.0204
