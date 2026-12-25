# Experiment 1 — Confirmation results

Protocol `exp1-confirmation-v1` (`CONFIRMATION_PROTOCOL.md`, runner `scripts/p4e1_confirm.py`),
committed and pushed in 452e5a4 before any confirmation path was simulated. The run used seed
20261228 (4,000 paired paths per cell) and seed 20261229 (2,000 paths per ranking cell), took
626 s on four cores, and completed on the first attempt; no repeat and no change to the runner.
Output: `results/confirmation.json`. Tables below are printed from that file by
`scripts/p4e1_report_tables.py`.

**Evidence type.** Synthetic, frozen-protocol confirmation. Every number is a property of the
simulated market in `EXPERIMENTAL_DESIGN.md` (one-factor, ten assets, AR(1) signal with noisy
forecasts, linear costs, next-open execution). Nothing here is historical evidence.

Policies marked **[F]** change the forecast before sizing. They are forecasting-layer findings,
reported beside position management because the protocol required it, not position-management
results.

## 1. Outcome by candidate

| Candidate | C1 (5 bp) | C2 (20 bp) | Overall class |
|---|---|---|---|
| Daily, full | E inferior (−5.90 pp) | E inferior (−28.98) | **E no robust improvement** |
| Monthly, full | E inferior (−2.54) | A economic (+2.09) | **D conditional on cost** |
| Partial 0.2 | E inferior (−0.60) | E equivalent (+0.38, inside ±0.5) | **E no robust improvement** |
| Partial, cost-scaled | E inferior (−0.60, same rule as partial 0.2 at 5 bp) | A economic (+1.96) | **D conditional on cost** |
| Band 5 pp to boundary, zero exit | E inferior (−3.58) | E inferior (−16.14) | **E** |
| Forecast EWMA 10 [F] | A (+3.38) | A (+5.35) | **Robust (forecasting layer)** |
| Forecast EWMA 5 + partial 0.5 [F] | A (+4.07) | A (+6.28) | **Robust (forecasting layer)** |
| Forecast Kalman + partial 0.5 [F] | A (+3.45) | A (+3.77) | **Robust (forecasting layer)** |

Against the four claims of the protocol:

1. **Daily immediate following is expensive: confirmed.** −5.9 pp at 5 bp and −29 pp at 20 bp
   against weekly, at 4.7 times the turnover. At zero cost it would have been +1.8 pp.
2. **Slower trading helps only above some cost, and the right speed depends on cost:
   confirmed, with a qualification.** No pure position rule beat weekly at 5 bp. At 20 bp
   monthly (+2.09 pp) and the cost-scaled partial rule (+1.96 pp) did, with lower drawdowns.
   The fixed partial 0.2 rule was equivalent to weekly at 20 bp. The cost-scaled rule is the
   only candidate that is never worse than partial 0.2 and is better at 20 bp, but it still
   loses 0.6 pp to weekly at 5 bp. The condition (the cost level) is observable at decision
   time, so this is a usable conditional finding (class D), not a universal improvement.
3. **No-trade bands do not help on a noisy target: confirmed.** The band lost to weekly in
   both cells and to its exposure-matched weekly benchmark by 2.4 pp (5 bp) and 15.8 pp
   (20 bp). Its turnover (125× a year) is three times weekly.
4. **Forecast smoothing captures more signal at lower turnover: confirmed in the base market,
   not in general.** All three smoothing rules won by 3.4–6.3 pp with 5–36% less turnover and
   lower drawdowns. The Kalman version lost to the plain 5-session EWMA in both cells (−0.62,
   −2.52 pp), so estimating more parameters did not help. In C4, where forecast errors are
   persistent, the gain disappeared (−0.76 to +0.32 pp), and in the small account (C9) all
   three lost 3–7 pp.

## 2. Predictions written before the run

| Prediction (protocol §8) | Result |
|---|---|
| Daily inferior in C1 and C2 | Yes |
| Monthly inferior in C1, better in C2 | Yes (−2.54, +2.09) |
| Partial 0.2 slightly worse than weekly in C1, close in C2 | Yes (−0.60, +0.38) |
| Cost-scaled = partial 0.2 in C1, better than weekly in C2 | Yes (+1.96) |
| Band inferior in both, also against its exposure-matched benchmark | Yes |
| Forecasting rules better by 3–6 pp in both | Yes (3.38–6.28) |
| Kalman + partial worse than EWMA 5 + partial, more so at 20 bp | Yes (−0.62, −2.52) |
| Forecasting gains much smaller in C4 | Stronger than predicted: EWMA 10 is 0.76 pp worse than weekly |
| C5: capture near zero, cheaper policies ahead only by costs saved | Yes |

Every prediction held. That is partly a sign of how stable this simulator is between seeds
(exploration standard errors were already about 0.2 pp), and it means confirmation added
precision, not surprises. It does not test whether the simulator resembles real markets.

## 3. Primary family (Holm–Bonferroni over 20 tests)

One-sided tests ask whether the candidate is better than weekly; p = 1 means it was worse.

| Test | Diff pp | SE | 95% CI | Holm p | Side |
|---|---:|---:|---|---:|---|
| C1 Daily, full vs weekly | -5.90 | 0.06 | [-6.02, -5.78] | 1 | greater |
| C1 Monthly, full vs weekly | -2.54 | 0.07 | [-2.67, -2.40] | 1 | greater |
| C1 Partial 0.2 vs weekly | -0.60 | 0.04 | [-0.69, -0.52] | 1 | greater |
| C1 Partial, cost-scaled vs weekly | -0.60 | 0.04 | [-0.69, -0.52] | 1 | greater |
| C1 Band 5 pp to boundary vs weekly | -3.58 | 0.06 | [-3.69, -3.46] | 1 | greater |
| C1 Forecast EWMA 10 [F] vs weekly | +3.38 | 0.06 | [+3.26, +3.50] | 0 | greater |
| C1 Forecast EWMA 5 + partial 0.5 [F] vs weekly | +4.07 | 0.06 | [+3.96, +4.18] | 0 | greater |
| C1 Forecast Kalman + partial 0.5 [F] vs weekly | +3.45 | 0.05 | [+3.35, +3.55] | 0 | greater |
| C1 Kalman+partial vs EWMA5+partial | -0.62 | 0.03 | [-0.67, -0.57] | 8.7e-115 | two-sided |
| C1 band vs weekly at 0.58 gross | -2.41 | 0.05 | [-2.51, -2.31] | 0 | two-sided |
| C2 Daily, full vs weekly | -28.98 | 0.06 | [-29.10, -28.86] | 1 | greater |
| C2 Monthly, full vs weekly | +2.09 | 0.07 | [+1.95, +2.23] | 1.2e-192 | greater |
| C2 Partial 0.2 vs weekly | +0.38 | 0.04 | [+0.29, +0.46] | 4.1e-17 | greater |
| C2 Partial, cost-scaled vs weekly | +1.96 | 0.05 | [+1.87, +2.05] | 0 | greater |
| C2 Band 5 pp to boundary vs weekly | -16.14 | 0.06 | [-16.26, -16.03] | 1 | greater |
| C2 Forecast EWMA 10 [F] vs weekly | +5.35 | 0.06 | [+5.23, +5.47] | 0 | greater |
| C2 Forecast EWMA 5 + partial 0.5 [F] vs weekly | +6.28 | 0.06 | [+6.18, +6.39] | 0 | greater |
| C2 Forecast Kalman + partial 0.5 [F] vs weekly | +3.77 | 0.05 | [+3.66, +3.88] | 0 | greater |
| C2 Kalman+partial vs EWMA5+partial | -2.52 | 0.03 | [-2.57, -2.46] | 0 | two-sided |
| C2 band vs weekly at 0.58 gross | -15.84 | 0.05 | [-15.94, -15.74] | 0 | two-sided |

## 4. Every cell

Class labels follow protocol §6 (margin 0.5 pp; A requires gross within 5% and drawdown not
worse by more than 2 pp). In secondary cells (C3–C9) the labels use unadjusted intervals.
"Capture" is the part of the return attributable to the true predictable component
(diagnostic, uses latent values). Daily 5% expected shortfall was between −1.5% and −1.7% for
every policy except daily full and the band at 20 bp, and is omitted from the tables; it is in
the JSON.

### C0: base, 0 bp (diagnostic (frictionless reference))

| Policy | Log growth % (SE) | Diff vs weekly, pp [95% CI] | Turnover x/yr | Gross | Max DD % | P(DD>20%) | Cost drag % | Capture % | Class |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Weekly, full (baseline) | 11.04 (0.12) | — | 41.6 | 0.68 | 16.2 | 0.21 | 0.00 | 8.18 | baseline |
| Daily, full | 12.82 (0.12) | +1.78 [+1.66, +1.90] | 195.1 | 0.69 | 15.4 | 0.17 | 0.00 | 9.99 | A economic |
| Monthly, full | 6.96 (0.12) | -4.08 [-4.21, -3.94] | 10.8 | 0.68 | 18.4 | 0.33 | 0.00 | 4.26 | E inferior |
| Partial 0.2 | 10.11 (0.11) | -0.93 [-1.01, -0.84] | 35.1 | 0.68 | 15.1 | 0.16 | 0.00 | 7.15 | E inferior |
| Partial, cost-scaled | 12.82 (0.12) | +1.78 [+1.66, +1.90] | 195.1 | 0.69 | 15.4 | 0.17 | 0.00 | 9.99 | A economic |
| Band 5 pp to boundary | 11.64 (0.10) | +0.61 [+0.49, +0.72] | 125.2 | 0.57 | 12.5 | 0.06 | 0.00 | 9.19 | A? economic but exposure or drawdown differs |
| Weekly at 0.58 gross (band benchmark) | 9.58 (0.10) | -1.45 [-1.50, -1.41] | 35.8 | 0.57 | 13.7 | 0.11 | 0.00 | 7.09 | benchmark (not a candidate) |
| Forecast EWMA 10 [F] | 13.76 (0.12) | +2.72 [+2.61, +2.84] | 28.4 | 0.69 | 14.9 | 0.15 | 0.00 | 10.82 | A economic |
| Forecast EWMA 5 + partial 0.5 [F] | 14.37 (0.12) | +3.34 [+3.23, +3.44] | 26.8 | 0.69 | 14.5 | 0.13 | 0.00 | 11.45 | A economic |
| Forecast Kalman + partial 0.5 [F] | 14.38 (0.12) | +3.35 [+3.24, +3.45] | 39.5 | 0.69 | 14.3 | 0.12 | 0.00 | 11.51 | A economic |

### C1: base, 5 bp (primary)

| Policy | Log growth % (SE) | Diff vs weekly, pp [95% CI] | Turnover x/yr | Gross | Max DD % | P(DD>20%) | Cost drag % | Capture % | Class |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Weekly, full (baseline) | 8.96 (0.12) | — | 41.6 | 0.68 | 17.3 | 0.27 | 2.08 | 8.18 | baseline |
| Daily, full | 3.06 (0.12) | -5.90 [-6.02, -5.78] | 195.2 | 0.69 | 21.2 | 0.50 | 9.76 | 9.99 | E inferior |
| Monthly, full | 6.43 (0.12) | -2.54 [-2.67, -2.40] | 10.8 | 0.68 | 18.7 | 0.35 | 0.54 | 4.26 | E inferior |
| Partial 0.2 | 8.36 (0.11) | -0.60 [-0.69, -0.52] | 35.1 | 0.68 | 16.0 | 0.20 | 1.75 | 7.15 | E inferior |
| Partial, cost-scaled | 8.36 (0.11) | -0.60 [-0.69, -0.52] | 35.1 | 0.68 | 16.0 | 0.20 | 1.75 | 7.15 | E inferior |
| Band 5 pp to boundary | 5.38 (0.10) | -3.58 [-3.69, -3.46] | 125.2 | 0.57 | 15.9 | 0.21 | 6.26 | 9.20 | E inferior |
| Weekly at 0.58 gross (band benchmark) | 7.80 (0.10) | -1.17 [-1.21, -1.12] | 35.8 | 0.57 | 14.7 | 0.14 | 1.79 | 7.09 | benchmark (not a candidate) |
| Forecast EWMA 10 [F] | 12.34 (0.12) | +3.38 [+3.26, +3.50] | 28.4 | 0.69 | 15.6 | 0.18 | 1.42 | 10.82 | A economic |
| Forecast EWMA 5 + partial 0.5 [F] | 13.03 (0.12) | +4.07 [+3.96, +4.18] | 26.8 | 0.69 | 15.0 | 0.15 | 1.34 | 11.45 | A economic |
| Forecast Kalman + partial 0.5 [F] | 12.41 (0.12) | +3.45 [+3.35, +3.55] | 39.5 | 0.69 | 15.2 | 0.16 | 1.97 | 11.52 | A economic |

### C2: base, 20 bp (primary)

| Policy | Log growth % (SE) | Diff vs weekly, pp [95% CI] | Turnover x/yr | Gross | Max DD % | P(DD>20%) | Cost drag % | Capture % | Class |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Weekly, full (baseline) | 2.73 (0.12) | — | 41.6 | 0.69 | 21.5 | 0.51 | 8.33 | 8.19 | baseline |
| Daily, full | -26.25 (0.12) | -28.98 [-29.10, -28.86] | 195.4 | 0.69 | 56.0 | 1.00 | 39.07 | 9.99 | E inferior |
| Monthly, full | 4.82 (0.12) | +2.09 [+1.95, +2.23] | 10.8 | 0.68 | 19.9 | 0.42 | 2.16 | 4.26 | A economic |
| Partial 0.2 | 3.10 (0.11) | +0.38 [+0.29, +0.46] | 35.1 | 0.68 | 19.5 | 0.41 | 7.02 | 7.15 | E equivalent (no improvement) |
| Partial, cost-scaled | 4.68 (0.11) | +1.96 [+1.87, +2.05] | 17.9 | 0.68 | 18.1 | 0.33 | 3.58 | 5.30 | A economic |
| Band 5 pp to boundary | -13.42 (0.10) | -16.14 [-16.26, -16.03] | 125.3 | 0.57 | 37.6 | 0.95 | 25.07 | 9.20 | E inferior |
| Weekly at 0.58 gross (band benchmark) | 2.43 (0.10) | -0.30 [-0.34, -0.26] | 35.8 | 0.57 | 18.4 | 0.35 | 7.17 | 7.10 | benchmark (not a candidate) |
| Forecast EWMA 10 [F] | 8.08 (0.12) | +5.35 [+5.23, +5.47] | 28.4 | 0.69 | 17.8 | 0.31 | 5.68 | 10.82 | A economic |
| Forecast EWMA 5 + partial 0.5 [F] | 9.01 (0.12) | +6.28 [+6.18, +6.39] | 26.8 | 0.69 | 17.0 | 0.26 | 5.36 | 11.45 | A economic |
| Forecast Kalman + partial 0.5 [F] | 6.49 (0.12) | +3.77 [+3.66, +3.88] | 39.5 | 0.69 | 18.4 | 0.34 | 7.89 | 11.52 | A economic |

### C3: base, 5 bp (robustness (stale signal))

| Policy | Log growth % (SE) | Diff vs weekly, pp [95% CI] | Turnover x/yr | Gross | Max DD % | P(DD>20%) | Cost drag % | Capture % | Class |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Weekly, full (baseline) | 8.12 (0.12) | — | 41.6 | 0.68 | 17.8 | 0.30 | 2.08 | 7.37 | baseline |
| Daily, full | 2.07 (0.12) | -6.05 [-6.17, -5.93] | 195.1 | 0.69 | 22.0 | 0.53 | 9.76 | 8.99 | E inferior |
| Monthly, full | 6.10 (0.12) | -2.02 [-2.16, -1.88] | 10.8 | 0.68 | 18.9 | 0.36 | 0.54 | 3.87 | E inferior |
| Partial 0.2 | 7.65 (0.11) | -0.47 [-0.55, -0.38] | 35.1 | 0.68 | 16.4 | 0.23 | 1.75 | 6.44 | E no robust improvement |
| Partial, cost-scaled | 7.65 (0.11) | -0.47 [-0.55, -0.38] | 35.1 | 0.68 | 16.4 | 0.23 | 1.75 | 6.44 | E no robust improvement |
| Band 5 pp to boundary | 4.46 (0.10) | -3.66 [-3.77, -3.54] | 125.2 | 0.57 | 16.6 | 0.25 | 6.26 | 8.28 | E inferior |
| Weekly at 0.58 gross (band benchmark) | 7.08 (0.10) | -1.04 [-1.08, -1.00] | 35.8 | 0.57 | 15.1 | 0.17 | 1.79 | 6.39 | benchmark (not a candidate) |
| Forecast EWMA 10 [F] | 11.25 (0.12) | +3.13 [+3.02, +3.25] | 28.4 | 0.69 | 16.1 | 0.20 | 1.42 | 9.74 | A economic |
| Forecast EWMA 5 + partial 0.5 [F] | 11.89 (0.12) | +3.77 [+3.66, +3.88] | 26.8 | 0.69 | 15.5 | 0.18 | 1.34 | 10.31 | A economic |
| Forecast Kalman + partial 0.5 [F] | 11.31 (0.12) | +3.19 [+3.08, +3.29] | 39.3 | 0.69 | 15.7 | 0.18 | 1.96 | 10.39 | A economic |

### C4: noise_persistent, 5 bp (conditional (persistent forecast errors))

| Policy | Log growth % (SE) | Diff vs weekly, pp [95% CI] | Turnover x/yr | Gross | Max DD % | P(DD>20%) | Cost drag % | Capture % | Class |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Weekly, full (baseline) | 9.57 (0.12) | — | 29.3 | 0.68 | 16.9 | 0.26 | 1.47 | 8.18 | baseline |
| Daily, full | 9.16 (0.12) | -0.41 [-0.49, -0.33] | 73.7 | 0.69 | 17.2 | 0.27 | 3.68 | 9.98 | E equivalent (no improvement) |
| Monthly, full | 6.51 (0.12) | -3.06 [-3.18, -2.95] | 10.3 | 0.68 | 18.7 | 0.35 | 0.52 | 4.28 | E inferior |
| Partial 0.2 | 8.98 (0.12) | -0.59 [-0.65, -0.54] | 22.3 | 0.68 | 16.4 | 0.23 | 1.11 | 7.15 | E inferior |
| Partial, cost-scaled | 8.98 (0.12) | -0.59 [-0.65, -0.54] | 22.3 | 0.68 | 16.4 | 0.23 | 1.11 | 7.15 | E inferior |
| Band 5 pp to boundary | 9.31 (0.11) | -0.26 [-0.34, -0.19] | 37.5 | 0.60 | 14.6 | 0.14 | 1.88 | 8.59 | C risk |
| Weekly at 0.58 gross (band benchmark) | 8.34 (0.10) | -1.23 [-1.27, -1.19] | 25.4 | 0.57 | 14.3 | 0.13 | 1.27 | 7.10 | benchmark (not a candidate) |
| Forecast EWMA 10 [F] | 8.81 (0.12) | -0.76 [-0.85, -0.67] | 15.0 | 0.69 | 17.4 | 0.29 | 0.75 | 6.62 | E inferior |
| Forecast EWMA 5 + partial 0.5 [F] | 9.24 (0.12) | -0.33 [-0.41, -0.25] | 17.5 | 0.69 | 17.0 | 0.26 | 0.88 | 7.20 | B operational |
| Forecast Kalman + partial 0.5 [F] | 9.89 (0.12) | +0.32 [+0.26, +0.38] | 41.9 | 0.69 | 16.4 | 0.22 | 2.09 | 9.08 | E equivalent (no improvement) |

### C5: zero_info, 5 bp (negative control (no information))

| Policy | Log growth % (SE) | Diff vs weekly, pp [95% CI] | Turnover x/yr | Gross | Max DD % | P(DD>20%) | Cost drag % | Capture % | Class |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Weekly, full (baseline) | 0.78 (0.12) | — | 41.6 | 0.68 | 23.0 | 0.58 | 2.08 | 0.00 | baseline |
| Daily, full | -6.92 (0.12) | -7.71 [-7.82, -7.59] | 195.2 | 0.69 | 31.0 | 0.84 | 9.76 | 0.00 | E inferior |
| Monthly, full | 2.17 (0.12) | +1.39 [+1.25, +1.52] | 10.8 | 0.68 | 21.6 | 0.51 | 0.54 | 0.00 | A economic |
| Partial 0.2 | 1.21 (0.11) | +0.42 [+0.34, +0.51] | 35.1 | 0.68 | 20.9 | 0.47 | 1.75 | 0.00 | C risk |
| Partial, cost-scaled | 1.21 (0.11) | +0.42 [+0.34, +0.51] | 35.1 | 0.68 | 20.9 | 0.47 | 1.75 | 0.00 | C risk |
| Band 5 pp to boundary | -3.81 (0.10) | -4.59 [-4.71, -4.48] | 125.3 | 0.57 | 24.3 | 0.65 | 6.26 | 0.00 | E inferior |
| Weekly at 0.58 gross (band benchmark) | 0.70 (0.10) | -0.08 [-0.12, -0.04] | 35.8 | 0.57 | 19.8 | 0.42 | 1.79 | 0.00 | benchmark (not a candidate) |
| Forecast EWMA 10 [F] | 1.53 (0.12) | +0.74 [+0.63, +0.86] | 28.4 | 0.69 | 22.3 | 0.55 | 1.42 | 0.00 | A economic |
| Forecast EWMA 5 + partial 0.5 [F] | 1.59 (0.12) | +0.80 [+0.69, +0.91] | 26.9 | 0.69 | 22.0 | 0.54 | 1.34 | 0.00 | A economic |
| Forecast Kalman + partial 0.5 [F] | 0.90 (0.12) | +0.11 [+0.01, +0.22] | 39.5 | 0.69 | 22.5 | 0.56 | 1.98 | 0.00 | E equivalent (no improvement) |

### C6: signal_vanishes, 20 bp (deterioration)

| Policy | Log growth % (SE) | Diff vs weekly, pp [95% CI] | Turnover x/yr | Gross | Max DD % | P(DD>20%) | Cost drag % | Capture % | Class |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Weekly, full (baseline) | -1.38 (0.12) | — | 41.6 | 0.69 | 25.5 | 0.69 | 8.33 | 4.08 | baseline |
| Daily, full | -31.25 (0.12) | -29.87 [-29.99, -29.75] | 195.4 | 0.69 | 61.8 | 1.00 | 39.07 | 4.99 | E inferior |
| Monthly, full | 2.67 (0.12) | +4.05 [+3.91, +4.18] | 10.8 | 0.68 | 21.5 | 0.50 | 2.16 | 2.12 | A economic |
| Partial 0.2 | -0.49 (0.11) | +0.89 [+0.80, +0.97] | 35.1 | 0.68 | 23.0 | 0.58 | 7.02 | 3.56 | A economic |
| Partial, cost-scaled | 2.02 (0.11) | +3.39 [+3.30, +3.48] | 17.9 | 0.68 | 20.3 | 0.45 | 3.59 | 2.63 | A economic |
| Band 5 pp to boundary | -18.02 (0.10) | -16.64 [-16.76, -16.53] | 125.4 | 0.57 | 44.5 | 0.99 | 25.07 | 4.60 | E inferior |
| Weekly at 0.58 gross (band benchmark) | -1.13 (0.10) | +0.25 [+0.20, +0.29] | 35.8 | 0.57 | 22.0 | 0.54 | 7.17 | 3.54 | benchmark (not a candidate) |
| Forecast EWMA 10 [F] | 2.62 (0.12) | +4.00 [+3.88, +4.12] | 28.4 | 0.69 | 22.2 | 0.54 | 5.69 | 5.36 | A economic |
| Forecast EWMA 5 + partial 0.5 [F] | 3.25 (0.12) | +4.63 [+4.52, +4.74] | 26.9 | 0.69 | 21.5 | 0.51 | 5.37 | 5.70 | A economic |
| Forecast Kalman + partial 0.5 [F] | 0.71 (0.12) | +2.08 [+1.97, +2.19] | 39.5 | 0.69 | 23.6 | 0.61 | 7.90 | 5.73 | A economic |

| Policy | after_break log growth % (SE) |
|---|---:|
| Weekly, full (baseline) | -5.40 (0.17) |
| Daily, full | -36.30 (0.17) |
| Monthly, full | 0.65 (0.17) |
| Partial 0.2 | -4.03 (0.16) |
| Partial, cost-scaled | -0.56 (0.16) |
| Band 5 pp to boundary | -22.67 (0.14) |
| Weekly at 0.58 gross (band benchmark) | -4.61 (0.15) |
| Forecast EWMA 10 [F] | -2.82 (0.17) |
| Forecast EWMA 5 + partial 0.5 [F] | -2.48 (0.17) |
| Forecast Kalman + partial 0.5 [F] | -5.06 (0.17) |

### C7: signal_inverts_6m, 5 bp (deterioration)

| Policy | Log growth % (SE) | Diff vs weekly, pp [95% CI] | Turnover x/yr | Gross | Max DD % | P(DD>20%) | Cost drag % | Capture % | Class |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Weekly, full (baseline) | 6.24 (0.12) | — | 41.6 | 0.68 | 19.9 | 0.43 | 2.08 | 5.45 | baseline |
| Daily, full | -0.26 (0.12) | -6.50 [-6.62, -6.38] | 195.2 | 0.69 | 25.5 | 0.70 | 9.76 | 6.66 | E inferior |
| Monthly, full | 5.03 (0.12) | -1.21 [-1.35, -1.07] | 10.8 | 0.68 | 20.0 | 0.43 | 0.54 | 2.86 | E inferior |
| Partial 0.2 | 5.98 (0.11) | -0.25 [-0.34, -0.17] | 35.1 | 0.68 | 18.2 | 0.33 | 1.75 | 4.77 | E equivalent (no improvement) |
| Partial, cost-scaled | 5.98 (0.11) | -0.25 [-0.34, -0.17] | 35.1 | 0.68 | 18.2 | 0.33 | 1.75 | 4.77 | E equivalent (no improvement) |
| Band 5 pp to boundary | 2.32 (0.10) | -3.91 [-4.03, -3.80] | 125.2 | 0.57 | 19.7 | 0.43 | 6.26 | 6.14 | E inferior |
| Weekly at 0.58 gross (band benchmark) | 5.43 (0.10) | -0.81 [-0.85, -0.76] | 35.8 | 0.57 | 17.0 | 0.27 | 1.79 | 4.73 | benchmark (not a candidate) |
| Forecast EWMA 10 [F] | 8.70 (0.12) | +2.47 [+2.35, +2.59] | 28.4 | 0.69 | 18.7 | 0.36 | 1.42 | 7.18 | A economic |
| Forecast EWMA 5 + partial 0.5 [F] | 9.20 (0.12) | +2.96 [+2.86, +3.07] | 26.8 | 0.69 | 18.4 | 0.35 | 1.34 | 7.62 | A economic |
| Forecast Kalman + partial 0.5 [F] | 8.55 (0.12) | +2.32 [+2.21, +2.42] | 39.5 | 0.69 | 18.7 | 0.36 | 1.97 | 7.66 | A economic |

| Policy | inversion log growth % (SE) | after log growth % (SE) |
|---|---:|---:|
| Weekly, full (baseline) | -7.10 (0.30) | 8.94 (0.21) |
| Daily, full | -16.88 (0.29) | 3.01 (0.21) |
| Monthly, full | -1.87 (0.30) | 6.59 (0.21) |
| Partial 0.2 | -5.76 (0.27) | 8.37 (0.19) |
| Partial, cost-scaled | -5.76 (0.27) | 8.37 (0.19) |
| Band 5 pp to boundary | -13.00 (0.24) | 5.35 (0.17) |
| Weekly at 0.58 gross (band benchmark) | -6.15 (0.25) | 7.79 (0.18) |
| Forecast EWMA 10 [F] | -9.41 (0.30) | 12.35 (0.21) |
| Forecast EWMA 5 + partial 0.5 [F] | -9.85 (0.30) | 13.00 (0.21) |
| Forecast Kalman + partial 0.5 [F] | -10.57 (0.29) | 12.36 (0.21) |

### C8: hl60, 20 bp (slow signal)

| Policy | Log growth % (SE) | Diff vs weekly, pp [95% CI] | Turnover x/yr | Gross | Max DD % | P(DD>20%) | Cost drag % | Capture % | Class |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Weekly, full (baseline) | 4.90 (0.13) | — | 38.7 | 0.69 | 20.4 | 0.46 | 7.74 | 9.80 | baseline |
| Daily, full | -25.37 (0.13) | -30.27 [-30.39, -30.16] | 191.4 | 0.69 | 55.0 | 1.00 | 38.29 | 10.02 | E inferior |
| Monthly, full | 9.81 (0.13) | +4.91 [+4.78, +5.04] | 9.5 | 0.68 | 17.2 | 0.27 | 1.91 | 8.96 | A economic |
| Partial 0.2 | 6.02 (0.12) | +1.11 [+1.03, +1.20] | 32.8 | 0.68 | 18.1 | 0.33 | 6.56 | 9.60 | A economic |
| Partial, cost-scaled | 8.81 (0.12) | +3.91 [+3.82, +4.00] | 16.4 | 0.68 | 16.1 | 0.22 | 3.27 | 9.11 | A economic |
| Band 5 pp to boundary | -12.31 (0.12) | -17.21 [-17.32, -17.09] | 121.1 | 0.57 | 36.5 | 0.93 | 24.22 | 9.43 | E inferior |
| Weekly at 0.58 gross (band benchmark) | 4.32 (0.11) | -0.59 [-0.63, -0.54] | 33.4 | 0.57 | 17.4 | 0.30 | 6.67 | 8.50 | benchmark (not a candidate) |
| Forecast EWMA 10 [F] | 15.07 (0.13) | +10.17 [+10.06, +10.28] | 19.0 | 0.69 | 14.8 | 0.14 | 3.79 | 15.97 | A economic |
| Forecast EWMA 5 + partial 0.5 [F] | 14.93 (0.13) | +10.03 [+9.92, +10.13] | 19.1 | 0.69 | 14.7 | 0.14 | 3.82 | 15.88 | A economic |
| Forecast Kalman + partial 0.5 [F] | 14.35 (0.13) | +9.45 [+9.33, +9.56] | 17.8 | 0.69 | 15.0 | 0.16 | 3.56 | 15.01 | A economic |

### C9: base, 5 bp (small account (whole shares, $10k, $1 minimum fee))

| Policy | Log growth % (SE) | Diff vs weekly, pp [95% CI] | Turnover x/yr | Gross | Max DD % | P(DD>20%) | Cost drag % | Capture % | Class |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Weekly, full (baseline) | 7.64 (0.13) | — | 41.6 | 0.68 | 18.2 | 0.32 | 3.37 | 8.18 | baseline |
| Daily, full | -6.41 (0.16) | -14.05 [-14.21, -13.89] | 195.2 | 0.69 | 31.0 | 0.79 | 18.95 | 9.99 | E inferior |
| Monthly, full | 6.11 (0.12) | -1.53 [-1.67, -1.39] | 10.8 | 0.68 | 19.0 | 0.37 | 0.85 | 4.26 | E inferior |
| Partial 0.2 | -11.68 (0.17) | -19.32 [-19.47, -19.17] | 33.8 | 0.72 | 36.9 | 0.88 | 20.86 | 6.53 | E inferior |
| Partial, cost-scaled | -11.68 (0.17) | -19.32 [-19.47, -19.17] | 33.8 | 0.72 | 36.9 | 0.88 | 20.86 | 6.53 | E inferior |
| Band 5 pp to boundary | -1.40 (0.12) | -9.04 [-9.16, -8.92] | 125.3 | 0.57 | 22.2 | 0.52 | 12.95 | 9.20 | E inferior |
| Weekly at 0.58 gross (band benchmark) | 6.23 (0.11) | -1.41 [-1.45, -1.36] | 35.8 | 0.57 | 15.7 | 0.19 | 3.33 | 7.10 | benchmark (not a candidate) |
| Forecast EWMA 10 [F] | 4.53 (0.14) | -3.11 [-3.24, -2.97] | 28.4 | 0.69 | 20.4 | 0.44 | 9.13 | 10.82 | E inferior |
| Forecast EWMA 5 + partial 0.5 [F] | 3.41 (0.15) | -4.23 [-4.36, -4.10] | 25.4 | 0.73 | 22.2 | 0.52 | 10.39 | 10.84 | E inferior |
| Forecast Kalman + partial 0.5 [F] | 0.97 (0.16) | -6.67 [-6.81, -6.54] | 37.6 | 0.73 | 24.2 | 0.60 | 12.79 | 10.88 | E inferior |

## 5. What the secondary cells add

- **C3 stale forecast (one session late).** Every policy lost about 0.4–1.1 pp; the ordering
  did not change. Weekly still beat every pure position rule; partial 0.2 moved from
  "inferior" to "no robust improvement" (−0.47 pp).
- **C4 persistent forecast errors.** Turnover fell for every rule (weekly 29× instead of 42×)
  because a persistent error does not reverse every day. Daily full adjustment was within
  0.41 pp of weekly, and forecast smoothing lost its edge. Smoothing helps when forecast
  errors are short-lived; when they persist, smoothing only adds delay. Whether errors are
  persistent can be estimated from the forecast's own autocorrelation, but only noisily
  (the Kalman version, which does exactly that, was the best of the three here, +0.32 pp).
- **C5 no information.** Forecast capture is zero for every policy, as it must be. The
  remaining 0.8% log growth for weekly is the 5% market premium at 68% exposure minus 2.1%
  costs and the variance drag. Every difference between policies equals the cost difference
  plus noise: monthly gains +1.39 pp because it pays 1.5 pp less in costs. The labels
  "A economic" and "C risk" in this cell are mechanical and mean only "trades less". No
  policy created wealth from noise; the martingale check of the audit holds here too.
- **C6 signal vanishes at session 630, 20 bp.** After the break every policy loses money
  except monthly (+0.65% a year), because there is nothing left to capture and each rule
  pays its own turnover cost. Weekly loses 5.4% a year after the break, the band 22.7%,
  daily 36.3%. No rule in this experiment detects that the signal has died; slow rules just
  waste less. Figure 9 shows the same on exploration paths.
- **C7 signal inverts for six months, 5 bp.** During the inversion monthly loses least
  (−1.9% a year, against −7.1% for weekly and −9.9% for EWMA 5 + partial 0.5): a slow rule
  follows a wrong forecast more slowly. After the inversion the smoothing rules recover
  fastest (13.0% against 8.9%). Over the whole window smoothing is still ahead by 3 pp. Slow
  adjustment protects against a forecast that turns wrong only in proportion to how slowly
  it follows any forecast, good or bad.
- **C8 slow signal (half-life 60), 20 bp.** The largest gains: monthly +4.91 pp and smoothing
  +10 pp against weekly. When the true signal is slow and the forecast noise fast, the
  weekly rule spends almost all its turnover on noise.
- **C9 small account ($10,000, whole shares, $1 minimum fee per order).** Every daily rule
  collapses because it sends about 2,500 small orders a year and each pays the $1 minimum:
  partial 0.2 loses 19.3 pp against weekly and runs at 0.72 gross because whole-share rounding
  keeps positions it meant to cut. Weekly (363 orders a year) loses only 1.3 pp relative to
  its fractional-share result. For a small account the order count, not the turnover, is the
  binding cost, and the right policy is a low-frequency full rebalance. Accounting scale and
  policy economics are reported together here only because the protocol tested them in one
  cell.

## 6. Does dynamic management change the Phase 3 allocation ranking?

**R1: base market, 5 bp, 2,000 paths**

| Target | Weekly, full (baseline) | Monthly, full | Forecast EWMA 5 + partial 0.5 [F] |
|---|---:|---:|---:|
| equal_eligible | 6.92 (turnover 36, gross 0.68) | 5.40 (turnover 9, gross 0.68) | 9.94 (turnover 28, gross 0.69) |
| capped_linear | 8.49 (turnover 42, gross 0.68) | 6.22 (turnover 11, gross 0.68) | 12.57 (turnover 27, gross 0.69) |
| top3 | 8.68 (turnover 44, gross 0.68) | 6.30 (turnover 11, gross 0.68) | 12.79 (turnover 33, gross 0.69) |
| fixed_fractional | 3.88 (turnover 16, gross 0.35) | 3.00 (turnover 4, gross 0.35) | 5.45 (turnover 11, gross 0.35) |

Capped linear minus equal-eligible: Weekly, full (baseline) +1.57 pp (SE 0.04); Monthly, full +0.82 pp (SE 0.04); Forecast EWMA 5 + partial 0.5 [F] +2.63 pp (SE 0.04)

**R2: base market, 20 bp, 2,000 paths**

| Target | Weekly, full (baseline) | Monthly, full | Forecast EWMA 5 + partial 0.5 [F] |
|---|---:|---:|---:|
| equal_eligible | 1.46 (turnover 36, gross 0.69) | 3.99 (turnover 9, gross 0.68) | 5.71 (turnover 28, gross 0.69) |
| capped_linear | 2.25 (turnover 42, gross 0.69) | 4.61 (turnover 11, gross 0.68) | 8.54 (turnover 27, gross 0.69) |
| top3 | 2.05 (turnover 44, gross 0.69) | 4.58 (turnover 11, gross 0.68) | 7.79 (turnover 33, gross 0.69) |
| fixed_fractional | 1.51 (turnover 16, gross 0.35) | 2.37 (turnover 4, gross 0.35) | 3.85 (turnover 11, gross 0.35) |

Capped linear minus equal-eligible: Weekly, full (baseline) +0.79 pp (SE 0.04); Monthly, full +0.62 pp (SE 0.04); Forecast EWMA 5 + partial 0.5 [F] +2.82 pp (SE 0.04)

Capped linear beats equal-eligible weight under every position manager and both costs
(+0.62 to +2.82 pp, standard errors 0.04). Top-3 and capped linear are within 0.2–0.8 pp of
each other; their order changes with cost (top-3 first at 5 bp, capped linear first at 20 bp),
and this difference was not a pre-registered test, so no ordering between them is claimed.
Fixed fractional runs at half the gross exposure and is not comparable on growth. Better
position management raises every target's result (by about 3–4 pp for capped linear with
forecast smoothing) but does not reorder capped linear and equal weight. The Phase 3 default
(capped linear) stands.

## 7. Limits of this confirmation

- One simulated market family. The base forecast has noise 1.5 times the signal and
  short-lived errors; every smoothing result depends on that (C4 shows how much).
- Open[t+1] equals close[t], so there is no overnight gap between decision and fill. The
  audit estimates that an overnight share of 0.3 of daily variance costs 0.2–0.3 pp and does
  not change the ordering; it was not part of this protocol.
- Costs are linear in traded value; no market impact. At 20 bp and 125× turnover the band's
  losses would be larger, not smaller, with impact.
- The exposure-matched benchmark matches the band's average gross only.
- Paired standard errors treat paths as independent draws from the same simulator; they say
  nothing about model error.
