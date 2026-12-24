# When probability miscalibration changes selection (paired experiments)

Version 1, 2026-12-24. Answers review Part 2. Script: `scripts/m3_event_calibration.py`
(`events`, `portfolio`, `plot`). Results: `event_calibration_events.json`,
`event_calibration_portfolio.json`, `event_calibration_slope.png` in this folder.

Labels: [Math] derivation, [Sim] simulation, [Assumption].

## 1. Correction of the earlier claim

The 2026-12-23 calibration report and memo said that symmetric overconfidence "affects only
sizing". That is too broad. It holds only in one special case: symmetric payoffs, no cost,
no hurdle, so that the break-even probability is exactly 0.5, the fixed point of the slope
transform. Outside that case, a calibration slope different from 1 moves the selection
threshold and changes which events a fixed-size rule takes. The earlier experiments also
changed slope, noise and seeds together; the experiments below change one thing at a time
on identical events.

## 2. Setup

Binary events with payoff +up or −down and true probability p. Stated probability
p_s = clip(0.5 + slope (p − 0.5) + bias + noise z, 0.01, 0.99). The rule takes the event, at
a fixed size, if p_s · up − (1 − p_s) · down − cost > hurdle.

[Math] Write b = (down + cost + hurdle)/(up + down), the correct probability cut. Without
noise, the rule selects {p > p_t} with p_t = 0.5 + (b − 0.5 − bias)/slope. So:

- slope alone changes selection if and only if b ≠ 0.5;
- slope < 1 (underconfidence) moves p_t away from 0.5, beyond b: it misses profitable
  events when b > 0.5 and takes losers when b < 0.5;
- slope > 1 (overconfidence) moves p_t toward 0.5: it takes losers when b > 0.5;
- an additive bias shifts p_t by −bias/slope, whatever the payoffs;
- random noise changes selection near the cut in both directions.

The loss of true expected value per event is the integral of |EV(p)| over p between b and
p_t, which the script computes in closed form and checks against simulation (largest
absolute error 1.2e-5 per event, within Monte Carlo error).

Environments: symmetric ±15% with p uniform on [0.30, 0.70] (b = 0.5 without cost) and
asymmetric +10%/−20% with p uniform on [0.45, 0.90] (b = 2/3). 400,000 events per
environment, seed 20261224. Every variant uses the same p, outcomes and noise draws; the
reference for each variant is the calibrated, noise-free rule with the same cost and
hurdle.

## 3. Event-level results [Sim, paired; true EV and realized differences in bp per event]

Changed = share of events whose decision differs from the calibrated rule. FD = false
discoveries (negative-EV events taken), as a share of all events. Missed = profitable
events skipped, as a share of all events (for hurdle rows, profitable but below the hurdle
also counts as missed, including for the calibrated rule).

### Calibration slope (no bias, no noise)

| Environment | Slope | Cost / hurdle | Changed | Missed | FD | ΔTrue EV | ΔRealized (SE) |
|---|---|---|---|---|---|---|---|
| symmetric | any | none | 0 | 0 | 0 | 0 | 0 |
| symmetric | 0.5 | cost 1% | 8.4% | 8.4% | 0 | −4.2 | −4.4 (0.7) |
| symmetric | 1.5 | cost 1% | 2.7% | 0 | 2.7% | −0.5 | −1.0 (0.4) |
| symmetric | 0.5 | hurdle 2% | 16.7% | 33.4% | 0 | −50.0 | −48.2 (1.0) |
| symmetric | 1.5 | hurdle 2% | 5.6% | 11.1% | 0 | **+9.4** | +9.3 (0.6) |
| symmetric | 2.0 | hurdle 2% | 8.4% | 8.3% | 0 | **+12.7** | +12.8 (0.7) |
| asymmetric | 0.5 | none | 37.0% | 37.0% | 0 | −92.6 | −92.0 (1.3) |
| asymmetric | 0.75 | none | 12.3% | 12.3% | 0 | −10.2 | −9.2 (0.8) |
| asymmetric | 1.5 | none | 12.4% | 0 | 12.4% | −10.3 | −10.4 (0.8) |
| asymmetric | 2.0 | none | 18.7% | 0 | 18.7% | −23.5 | −24.2 (1.0) |
| asymmetric | 0.5 | cost 1% | 44.4% | 44.4% | 0 | −132.9 | −133.8 (1.3) |
| asymmetric | 2.0 | cost 1% | 22.2% | 0 | 22.2% | −33.4 | −34.0 (1.1) |
| asymmetric | 1.5 | hurdle 2% | 17.2% | 0 | 2.5% | **+14.4** | +13.2 (0.9) |

The positive rows are not a benefit of overconfidence in general. With a hurdle, the rule
"EV > hurdle" skips events that are profitable but below the hurdle; overconfidence
lowers the effective cut and recovers some of them. Measured against true EV (not
against the hurdle), that helps. Measured against the hurdle's purpose (only take events
that clear an opportunity cost), it breaks the hurdle. Which reading applies depends on
why the hurdle exists.

### Additive bias and random noise (slope 1, no cost, no hurdle)

| Environment | Variant | Changed | Missed | FD | ΔTrue EV | ΔRealized (SE) |
|---|---|---|---|---|---|---|
| symmetric | bias −0.05 (pessimistic) | 12.5% | 12.5% | 0 | −9.4 | −9.5 (0.8) |
| symmetric | bias +0.05 (optimistic) | 12.5% | 0 | 12.5% | −9.4 | −10.1 (0.8) |
| symmetric | bias ±0.10 | 25% | 25% / 0 | 0 / 25% | −37.5 | −37 (1.2) |
| symmetric | noise 0.05 | 9.9% | 5.0% | 5.0% | −9.2 | −8.5 (0.7) |
| symmetric | noise 0.10 | 19.6% | 9.8% | 9.8% | −34.7 | −33.4 (1.0) |
| symmetric | noise 0.20 | 31.7% | 15.9% | 15.8% | −77.9 | −75.7 (1.3) |
| asymmetric | bias ±0.05 | 11% | 11% / 0 | 0 / 11% | −8.3 to −8.4 | −7.5 / −8.6 |
| asymmetric | noise 0.10 | 17.5% | 8.7% | 8.8% | −31.8 | −31.3 (0.9) |
| asymmetric | noise 0.20 | 29.6% | 15.0% | 14.6% | −78.7 | −78.5 (1.2) |

Losses grow with the square of the error: doubling bias or noise roughly quadruples the
lost EV, because the marginal events near the cut are worth little and the events further
away are worth more [Math: EV is linear in p, so the loss integral is quadratic].

Brier score does not track this. In the symmetric no-cost case, slope 0.5 has a worse Brier
score than the calibrated forecast (0.2401 vs 0.2369) and an expected calibration error of
0.049, but loses nothing. A forecast can be badly calibrated and harmless for a threshold
decision, or well calibrated on average and costly (noise).

## 4. Portfolio level [Sim, 300 paths, common random numbers]

The M3.0 harness, 5 assets, 504 sessions, cash 2%, 6 events per asset per year, 5 bp one-way
cost, daily decisions, fixed 25% weight per selected event (`StatedEventEW(weight_each=0.25)`),
warm-up 63 sessions. Same market seed for every variant: only the stated probabilities
differ. Growth is annualised log growth; SE is the Monte Carlo SE of the mean across paths.

| Environment | Variant | Growth (SE) | Max drawdown | Mean invested | Precision | Selected true edge (ann.) |
|---|---|---|---|---|---|---|
| symmetric | calibrated | 0.122 (0.006) | -13.1% | 1.50% | 1.00 | 7.54 |
| symmetric | cash | 0.020 (0.000) | n/a | n/a | n/a | n/a |
| symmetric | equal weight (all assets) | -0.021 (0.011) | n/a | n/a | n/a | n/a |
| symmetric | slope_0.6 | 0.122 (0.006) | -13.1% | 1.50% | 1.00 | 7.54 |
| symmetric | slope_1.5 | 0.122 (0.006) | -13.1% | 1.50% | 1.00 | 7.54 |
| symmetric | bias_+0.05 | 0.110 (0.007) | -15.8% | 1.86% | 0.80 | 5.67 |
| symmetric | bias_-0.05 | 0.118 (0.006) | -10.7% | 1.12% | 1.00 | 9.42 |
| symmetric | noise_0.10 | 0.092 (0.006) | -14.1% | 1.48% | 0.81 | 5.91 |
| asymmetric | calibrated | 0.151 (0.005) | -11.2% | 1.55% | 1.00 | 8.80 |
| asymmetric | cash | 0.020 (0.000) | n/a | n/a | n/a | n/a |
| asymmetric | equal weight (all assets) | 0.002 (0.010) | n/a | n/a | n/a | n/a |
| asymmetric | slope_0.6 | 0.119 (0.004) | -6.7% | 0.80% | 1.00 | 13.08 |
| asymmetric | slope_1.5 | 0.143 (0.006) | -13.5% | 1.91% | 0.81 | 6.74 |
| asymmetric | bias_+0.05 | 0.145 (0.006) | -13.3% | 1.88% | 0.82 | 6.93 |
| asymmetric | bias_-0.05 | 0.143 (0.005) | -9.4% | 1.22% | 1.00 | 10.69 |
| asymmetric | noise_0.10 | 0.128 (0.005) | -11.9% | 1.53% | 0.84 | 7.35 |

The SEs are per variant across paths. Because all variants share every market path, event
and noise draw, their differences are paired and much more precise than these SEs suggest;
identical numbers mean identical decisions on every path.

What the portfolio level adds to the event level: realized growth and drawdown at a fixed
size. In the symmetric environment the slope changes nothing (identical decisions on every
path). Optimistic bias costs 1.2 points of annual growth, pessimistic bias 0.4 points and
noise 3.1 points. In the asymmetric environment underconfidence (slope 0.6) costs 3.2
points by skipping profitable events, while it halves the time invested and lowers the
drawdown (−6.7% against −11.2%); overconfidence (slope 1.5) costs 0.8 points and deepens
the drawdown to −13.5% by taking losers; noise costs 2.3 points.

Note the selected true edge column: underconfidence raises the average quality of what is
selected (13.1 against 8.8) while lowering total value. Per-pick quality and total value
can move in opposite directions, as in the selection study.

## 5. Conclusions

1. [Math] With fixed sizes, miscalibration changes selection whenever the break-even
   probability is not the transform's fixed point: asymmetric payoffs, costs or hurdles
   make that the usual case, not the exception.
2. [Sim] At the same probability error, asymmetric payoffs made underconfidence about nine
   times as costly as overconfidence (slope 0.5 vs 1.5: −93 vs −10 bp per event), because
   the profitable region sits far from 0.5.
3. [Sim] Random noise is the most damaging error of a given size: it creates false
   discoveries and misses at once.
4. [Sim] Brier score and calibration error do not measure decision cost. Evaluation of
   forecasts for a threshold rule should report decision flips and lost EV beside Brier.
5. [Assumption] Uniform true probabilities and independent events. With true
   probabilities concentrated near the cut, every error costs more decisions but less EV
   per decision.

No Kelly sizing was used; all of this is selection with fixed sizes.
