# Experiment 4 mechanism and sensitivity analysis

Status: **supplementary**, run after the confirmation and not part of it (`PROTOCOL.md` section 8).
Seeds 451000 to 454999, disjoint from exploration (41xxxx) and confirmation (44xxxx). Results:
`results_v2/mech_<section>.json` (revision v2; v1 files kept in `results/`), produced by `uv run python scripts/p4e4_mechanism.py all` from the
repository root (sections `decomp`, `dist`, `traj`, `ratio`, `margin` can be run one at a time).
Figures: `scripts/p4e4_figures.py` writes `figures/*.png` from the stored JSON only.

Units as elsewhere: d_log is the mean paired log ratio of terminal household wealth in percent.

**Revision v2.** The glide is now calibrated on the exposure after each month's fills
(`CORRECTIONS_V2.md` section 1). Only the decomposition (section 1) and the margin table
(section 5) changed; `mech_dist`, `mech_traj` and `mech_ratio` are identical to v1.

## 1. Decomposition of differences (`mech_decomp.json`)

Each case is run four times on the same paths: as specified, with zero trading costs, with zero
cash interest (prices unchanged, cash earns nothing), and with both removed. The exposure part is
EMG − B, the timing part X − EMG, where EMG is the exposure-matched glide calibrated on 4,000
independent paths. The information part (case D3) is X minus the same policy driven by a
zero-skill signal.

| Case | Total | Exposure (EMG − B) | Timing (X − EMG) | Cash interest | Trading costs | Other |
|---|---|---|---|---|---|---|
| D1: $100k over 12 months vs now, A1, 5 y | −1.248 (0.108) | −1.248 (v1 −1.536) | −0.001 (v1 +0.288) | +0.908 | 0.000 | |
| D2: $1k/month, 10% reserve vs on arrival, A1, 10 y | −0.925 (0.037) | −0.911 (v1 −1.163) | −0.014 (v1 +0.238) | +0.603 | +0.005 | |
| D3: regime gate, accuracy 0.60, vs on arrival, A7, 10 y | +0.726 (0.020) | −0.060 (v1 −0.113) | +0.786 (v1 +0.840) | +0.091 | 0.000 | information +0.735; zero-skill gate vs B −0.009 |
| D4: 4 assets, $120k + $1k/month, contributions only vs monthly, M1, 10 y | +0.119 (0.044) | −0.000 (v1 −0.091) | +0.119 (v1 +0.210) | 0.000 | +0.096 | monthly − buy-and-hold −0.444 (−0.347 at zero cost) |

Glide exposure now equals the policy's mean exposure to three decimals in D1 (0.909 against
0.909; v1 0.892), D3 (0.971 against 0.978 for X, v1 0.941) and D4; for D2 it is 0.941 against
0.942 (v1 0.903).

How to read it:

- **Cash interest** is the total's change when interest is removed (total − total at zero
  interest). For D1, the schedule's cash earns +0.91 points; without it the schedule would cost
  2.16 points, not 1.25.
- **Costs and interest do not interact** (interaction ≤ 0.001 in every case), so their order does
  not matter.
- **The exposure/timing split barely depends on the order after v2.** With interest removed
  first, D1's exposure part is −2.160 and its timing part +0.003; D2's are −1.520 and −0.014.
  In v1 the two orders differed by up to 1 point (D1 −2.614 and +0.457), because the lagged
  glide held less stock than the schedule and so the interest on its idle cash was booked to
  timing. With the glide holding the same exposure, timing is zero within error in both orders.
  The interest is part of the exposure decision: the idle cash earns it because it is not in
  stock.
- **D3 is the one case where timing is the main term.** The gate holds about the same exposure
  as investing on arrival (0.978 against 0.998), so the exposure part is small (−0.06). Its gain
  is information: the same rule with a coin-flip signal ends at −0.009.
- **D4: the gain from contributions-only rebalancing is cost and a little drift.** Of +0.119,
  +0.096 is saved trading cost (zero-cost total +0.023). Total risky exposure is the same, so the
  whole difference sits in the "timing" column, but it is not timing: the multi-asset EMG matches
  only total risky exposure, so X − EMG here is the allocation difference of letting the weights
  drift between contributions. Monthly rebalancing itself costs 0.44 points
  against never rebalancing (0.35 at zero cost), which is the drift premium of letting stocks
  grow beyond 40% in a market where they have the highest expected return; it buys a tracking
  error of 0.13% instead of 1.18%.

## 2. Distributions of terminal wealth (`mech_dist.json`, figure `lump_vs_dca.png`)

$100,000, 5 years, 8,000 paths per cell.

| Schedule | A1 (+5%): mean wealth / $100k | A1 d_log vs now | A1 P(trails now) | A1 mean NAV drawdown | A2 (0%): d_log vs now | A2 P(trails now) |
|---|---|---|---|---|---|---|
| Invest now | 1.416 | 0 | | 32.0% | 0 | |
| 3 months | 1.411 | −0.17 | 0.52 | 31.8% | +0.21 | 0.48 |
| 6 months | 1.402 | −0.51 | 0.54 | 31.4% | +0.53 | 0.47 |
| 12 months | 1.385 | −1.19 | 0.56 | 30.6% | +1.20 | 0.46 |
| 24 months | 1.351 | −2.63 | 0.58 | 28.8% | +2.41 | 0.44 |
| 50% now, rest over 12 months | 1.401 | −0.48 | 0.56 | 31.1% | +0.72 | 0.46 |

The figure shows what the table compresses: the gap to investing now is centred near zero for a
3-month schedule (SD about 4 points) and spreads to an SD of about 14 points for 24 months. Most of the
schedule's effect on any single path is noise; its expected effect is the small, steady cost
above. With a zero premium (A2) the same schedules gain the same amounts in log terms, because the
lump sum's extra volatility then has no compensation.

## 3. Contribution-to-wealth ratio (`mech_ratio.json`, figure `contribution_ratio.png`)

$1,000 a month for 10 years on top of existing holdings H, 2,000 paths per cell. The ratio is the
starting annual contribution over the starting portfolio ($12,000 / H). Values are d_log against
investing on arrival, with cash share in brackets.

| Market | Policy | H = 0 | $12k (1.0) | $60k (0.2) | $120k (0.1) | $300k (0.04) | $1.2M (0.01) |
|---|---|---|---|---|---|---|---|
| A1 | 10% tactical reserve | −0.84 (5.8%) | −0.89 | −0.88 | −0.94 | −0.61 | −0.35 (1.9%) |
| A1 | 10% buffer, never deployed | −1.48 (10.1%) | −1.69 | −1.80 | −2.01 | −1.49 | −0.68 (3.8%) |
| A1 | value gate (price-only proxy) | −0.96 | −0.77 | −0.44 | −0.31 | −0.13 | −0.04 |
| MR2 | 10% tactical reserve | +0.27 | +0.28 | +0.16 | +0.06 | −0.12 | −0.25 |
| MR2 | value gate | +1.06 | +1.04 | +0.75 | +0.58 | +0.32 | +0.10 |
| A7 | 10% tactical reserve | −0.79 | −0.80 | −0.81 | −0.60 | −0.45 | −0.13 |
| A7 | 10% buffer, never deployed | −0.25 | −0.14 | −0.00 | +0.35 | +0.72 | +0.61 |
| A7 | value gate | −0.98 | −0.90 | −0.53 | −0.32 | −0.17 | −0.06 |

Standard errors 0.01 to 0.12. What the grid shows:

- **Rules for new money fade as wealth grows.** The reserve and the gate act only on cash that
  contributions bring in (holdings start fully invested and nothing is sold to refill the
  reserve), so as the ratio falls their cash share falls and their effect on the whole account
  shrinks toward zero, good or bad. In MR2 the value gate's +1.06 for a new saver is +0.10 for
  someone with $1.2M. The ratio is the right state variable for "how much does a deployment rule
  matter", as `MATH_FOUNDATIONS.md` section 9 predicts.
- **The A7 buffer result is a strategic-allocation effect, not timing.** In A7 the mean excess
  return is about 2.4% a year and the mean variance about 0.038, so the log-optimal stock share is
  about 0.6. A permanent 10% cash buffer moves the account toward that share and raises expected
  log wealth once it is large in dollars (+0.72 at $300k). It does this without ever deploying
  the cash. The same effect would come from a lower fixed allocation; it says nothing about
  buying dips. In A1, where the log-optimal share is above 1, the buffer always costs.
- **Lower-tail wealth improves almost everywhere** (5% quantile up by 0.1 to 5 points), because
  every one of these rules holds more cash. That is the exposure trade-off again.

## 4. Representative trajectories (`mech_traj.json`, figure `trajectories.png`)

400 paths per scenario; the paths shown are those at the 10th, 50th and 90th percentile of the
immediate policy's terminal wealth, with every policy run on the same path and the same deposits.

- With $1,000 a month (rows 1 and 2) the three policies are hard to tell apart on any path: the
  reserve and the buffer are a few thousand dollars in an account that reaches $100k to $300k.
  The account's shape is set by the market path and the deposits.
- With a $100k lump sum (row 3), waiting for a 10% dip below today's price leaves the account in
  cash, growing at 2%, on the median and 90th-percentile paths: the dip never came. On the
  10th-percentile path the dip came early and the waiting rule ended ahead. This is the shape of
  H2a: a small chance of a moderate win against a large chance of a large loss.

## 5. Margin sensitivity (`mech_margin.json`)

Reported in `CONFIRMATION_RESULTS.md` section 6. Revision v2 changed two cells: at a 0.25%
margin H1b and H3b are now Equivalent instead of Inconclusive, because their corrected values are
about zero. In short: verdicts based on large effects
(dip waiting, 12-month schedule, 30% reserve) hold at every margin from 0.25% to 1%; the 10%
reserve's "Worse" holds up to about 0.75%; the regime-signal accuracy threshold moves with the
margin (0.55 is enough at 0.25%, 0.60 is not enough at 1%).

## 6. Sensitivity results from exploration that were not re-run

These come from `EXPLORATION_RESULTS.md` (exploration seeds, 2,000 paths) and were not
confirmed. They are listed here because the recommendations mention them.

- Horizon: reserve and buffer costs grow with the horizon (10% reserve in A1: −0.47 at 5 years,
  −0.81 at 10, −1.49 at 20, −2.07 at 30); batching contributions every 3 months stays at about
  −0.3 at every horizon.
- High cash yield (I2: cash 5%, premium 3%): every cost shrinks by about 40%, none changes sign.
- Persistent signal errors (autocorrelation 0.9 or 0.99) cut the value of a 60%-accurate regime
  signal roughly in half.
- Small accounts with a $1 minimum fee: batching $100 contributions two or three months at a time
  gains about +0.4; at $500 or more batching costs again.
