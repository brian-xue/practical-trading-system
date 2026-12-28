# Experiment 4 exploration results

Status: exploratory. Seeds 411000 to 418999 (disjoint from the confirmation seeds in
`PROTOCOL.md`). These numbers chose the confirmation hypotheses; they are not the confirmed
results. Machine-readable output: `results_v2/explore_<section>.json` (revision v2; the v1 files stay in
`results/`), produced by `uv run python scripts/p4e4_explore.py all` from the repository root.
Revision v2 changed only the cells that use the exposure-matched glide or the valuation signal;
every other cell is identical (`CORRECTIONS_V2.md`).

Conventions used throughout (definitions in `ACCOUNTING_SPEC.md`):

- **d_log**: mean over paths of ln(W_X / W_B), the paired log ratio of terminal liquidation wealth
  of the whole household account (cash included), in percent. +1.00 means policy X ends about 1%
  richer than benchmark B in the typical (geometric) sense.
- **EW**: difference in mean terminal wealth, as a percent of total external contributions.
- **P(trail)**: share of paths on which X ends below B.
- Standard errors in brackets are path standard errors (plus calibration error where an
  exposure-matched glide is involved). With 2,000 single-asset paths a cell's SE is typically
  0.01 to 0.3 points.
- Default market A1: one risky asset, 5% expected excess return, 18% volatility, IID, cash 2%,
  inflation 2.5%. Costs 2 bp commission plus 3 bp half-spread, fractional shares, no minimum fee,
  next-open execution. Scenario A is $100,000 at time 0; scenario B is $1,000 a month; scenario C
  adds existing holdings.

## 1. Q1: invest a lump sum now, or spread it out?

Scenario A, A1, $100,000.

| Policy | 1 year d_log | 5 years d_log | 10 years d_log | 5 y EW | 5 y P(trail) | 5 y change in 5% quantile |
|---|---|---|---|---|---|---|
| 3 equal monthly installments | −0.25 | −0.17 | −0.21 | −0.6 | 0.52 | +1.0 |
| 6 installments | −0.70 | −0.41 | −0.46 | −1.3 | 0.52 | +1.0 |
| 12 installments | −1.52 | −0.96 | −1.02 | −2.8 | 0.55 | +2.3 |
| 24 installments | −2.42 | −2.36 | −2.47 | −6.1 | 0.59 | +4.1 |
| 12, weekly | −1.66 | −1.08 | −1.14 | −3.0 | 0.55 | +2.4 |
| 50% now, rest over 12 | −0.65 | −0.36 | −0.39 | −1.4 | 0.55 | +1.3 |
| Geometric declining over 12 | −0.54 | −0.30 | −0.35 | −1.1 | 0.53 | +0.9 |
| Back-loaded 12 | −2.13 | −1.44 | −1.49 | −3.7 | 0.55 | +2.4 |
| Volatility-paced (target 12) | −1.98 | −1.98 | −2.14 | −5.5 | 0.59 | +4.2 |

Expected-wealth cost matches the analytic formula (`MATH_FOUNDATIONS.md` section 12: 2.24% engine
against 2.26% analytic for 12 months at one year).

**Where the cost comes from.** Each schedule was compared with an exposure-matched glide (EMG): a
path that holds, every month, the schedule's average risky fraction (calibrated on independent
paths) and is rebalanced monthly. Splitting 12-month DCA against lump sum at 5 years:

| Market | DCA12 vs lump | exposure part (EMG vs lump) | rest (DCA12 vs EMG) | v1 rest |
|---|---|---|---|---|
| A1 IID +5% | −0.96 | −0.96 | +0.00 (0.005) | +0.25 |
| A2 IID 0% | +1.00 | +1.00 | +0.00 (0.005) | −0.11 |
| A3 IID −3% | +2.75 | +2.74 | +0.01 (0.005) | −0.41 |
| A5 high vol | −0.96 | −0.97 | +0.01 (0.01) | +0.31 |
| A6 fat tails, GARCH | −1.68 | −1.66 | −0.01 (0.01) | +0.32 |
| A7 hidden regimes | +0.46 | +0.43 | +0.04 (0.01) | −0.00 |
| T1 up-trend | −1.46 | −1.51 | +0.05 (0.01) | +0.38 |
| T2 down-trend | +5.99 | +5.94 | +0.05 (0.01) | −0.99 |
| MR1 slow reversion | −1.96 | −1.93 | −0.03 (0.005) | +0.36 |
| MR2 fast reversion | −1.14 | −0.98 | −0.16 (0.005) | +0.13 |
| C1 early fast crash | +11.98 | +12.09 | −0.11 (0.01) | −0.58 |
| C2 early slow crash | +14.21 | +14.17 | +0.04 (0.02) | −3.03 |
| C3 late crash | −1.17 | −1.17 | +0.00 (0.005) | +0.26 |
| C4 sideways | +1.34 | +1.50 | −0.16 (0.01) | −0.35 |
| C5 impairment | +0.10 | +0.09 | +0.01 (0.01) | +0.07 |
| I2 cash 5%, premium 3% | −0.35 | −0.34 | −0.01 (0.005) | +0.10 |

Revised in v2 (`CORRECTIONS_V2.md` section 1; `results_v2/explore_delay.json`). The v1 glide
was one month behind the schedule, and the "v1 rest" column was that lag: a glide that holds
less stock a month later than the policy gains when prices fall and loses when they rise, which
is why v1's remainder had the sign of the drift. With the glide matched to the exposure after
each month's fills, DCA's whole result, good or bad, is the exposure it does not hold. The
remainder is zero within its SE in IID markets and at most 0.16 in either direction elsewhere;
it is slightly negative where prices revert (MR2, C4, C1). The v1 explanation, a small momentum
effect of dollar schedules, is retracted.

Findings:

- Lump sum ends richer on 55% of A1 paths with 12-month DCA, not the "about two-thirds" quoted
  from Vanguard. The win rate depends on the premium's Sharpe ratio over the deployment window
  (about Φ(SR·√(average delay))); A1's Sharpe of 0.28 is lower than the historical 60/40 Sharpe
  behind the published figure. The expected-wealth cost is the robust number; the win rate is not.
- DCA's risk benefit is real but is the benefit of temporarily lower exposure: the 5% quantile
  rises by about 2 points at 5 years and less at 10 years, and mean drawdown falls by 1.6 points.
- DCA wins whenever the expected excess return over the deployment window is not positive (A2, A3,
  T2) or a large crash falls inside the window (C1, C2). Those are statements about the market,
  not about the schedule; the schedule cannot know which market it is in.
- Weekly and monthly installments over the same span are practically identical; front-loaded,
  geometric and 50%-now hybrids cost less because they hold more exposure sooner.
- Volatility pacing (deploy slower when realised volatility is high) cost as much as 24-month DCA
  for a 12-month target: high volatility does not predict lower returns in A1.

## 2. Q2: wait for a dip?

Scenario A, $100,000, 5-year horizon. "Start" measures the dip from today's price; "peak" from the
highest price since today; "mw12" forces investment after 12 months if the dip has not come.
Cash earns 2% while waiting.

A1 (IID, +5%):

| Rule | d_log | EW | P(dip arrives) | mean wait if it arrives (yr) | price paid / today | never invested |
|---|---|---|---|---|---|---|
| 5% below today | −4.51 | −8.3 | 0.79 | 0.51 | 0.944 | 21% |
| 10% below today | −8.67 | −15.9 | 0.61 | 0.91 | 0.894 | 39% |
| 15% below today | −11.09 | −20.3 | 0.47 | 1.31 | 0.845 | 53% |
| 20% below today | −13.23 | −24.2 | 0.35 | 1.73 | 0.795 | 65% |
| 10% below today, forced at 12 months | −2.46 | −4.7 | 0.43 | 0.37 | 1.054 | 0% |
| 10% below the running peak | −1.52 | −3.0 | 1.00 | 0.49 | 1.036 | 0% |
| 20% below the running peak | −7.05 | −13.4 | 0.91 | 1.79 | 1.083 | 10% |

- When the dip arrives the investor does buy cheaper (+13% log gain over the lump sum at 10%),
  but on the paths where it never arrives the investor is left holding cash and loses 42% (log)
  against the lump sum at 10%. The second effect dominates: 39% of paths never see a 10% fall
  below today's price within five years.
- A dip measured from the running peak always arrives but often after a rally: at 10% the
  average purchase price is 3.6% above today's price, and the investor pays more than today on
  45% of paths. After a 30% rally (16% of paths at 10%), the "10% dip" buys at 1.33 × today's
  price. This is the mechanism the brief asked about, and it is common.
- A 12-month forced deadline caps the damage (−2.46 at 10%) but still loses: the investor buys
  above today's price on half of the paths.
- Reversal conditions. Waiting wins in C1 (early crash), C4 (sideways) and A2 (no premium, log
  terms only; EW about 0). In MR2 (fast reversion) a 10% peak rule is slightly positive (+0.79) and
  everything measured from today loses.

## 3. Q3 and Q4: a tactical reserve funded from contributions

Scenario B ($1,000 a month for 10 years) and C ($50,000 plus $1,000 a month). "TacticalR" keeps a cash
reserve with target R × account wealth, filled from new cash only, and deploys a third of it when
the drawdown from the trailing 252-session high first reaches 10%, 20% and 30% (re-armed, with
the target reset, after a new 252-session high). "buffer10" keeps 10% in cash
and never deploys it. Values are d_log against investing every contribution on arrival.

| Market (B) | T5 | T10 | T20 | T30 | T10 refill by selling | buffer10 | gate on value | gate on trend | batch every 3 months |
|---|---|---|---|---|---|---|---|---|---|
| A1 IID +5% | −0.45 | −0.88 | −1.64 | −2.33 | −1.15 | −1.56 | −1.02 | −0.39 | −0.30 |
| A2 IID 0% | +0.30 | +0.55 | +0.94 | +1.25 | +0.72 | +1.13 | +0.44 | +0.24 | +0.15 |
| A6 fat tails | −0.75 | −1.45 | −2.72 | −3.85 | −1.61 | −1.78 | −1.56 | −0.24 | −0.28 |
| A7 regimes | −0.43 | −0.81 | −1.42 | −1.91 | −0.86 | −0.12 | −1.08 | +0.48 | −0.02 |
| MR1 slow reversion | −0.24 | −0.50 | −1.05 | −1.61 | −0.81 | −1.85 | −0.46 | −0.91 | −0.35 |
| MR2 fast reversion | +0.32 | +0.34 | +0.18 | −0.09 | +0.51 | −1.07 | +1.10 | −1.62 | −0.30 |
| C1 early fast crash | −0.43 | −0.79 | −1.40 | −1.91 | −1.19 | −1.73 | −0.73 | −0.73 | −0.27 |
| C2 early slow crash | −0.92 | −1.75 | −3.21 | −4.40 | −2.36 | −2.71 | −1.86 | +0.40 | −0.21 |
| C4 sideways | +1.34 | +2.26 | +3.58 | +4.55 | +3.54 | +2.14 | +3.54 | −2.12 | +0.13 |
| C5 impairment | +0.03 | +0.05 | +0.03 | −0.02 | +0.06 | +0.09 | −0.14 | −0.13 | −0.05 |
| I2 cash 5% | −0.08 | −0.16 | −0.36 | −0.56 | −0.28 | −0.34 | −0.44 | −0.11 | −0.11 |

Scenario C ($50,000 plus $1,000 a month) gives mostly the same signs: tactical10 −0.99 in A1,
+0.67 in A2, −0.52 in C1, −1.66 in C2, +2.54 in C4. The exceptions are the value gate in C1
(+0.61, against −0.73 in B) and the larger reserves in C5 (tactical30 +0.24 against −0.02).
All values are in `results_v2/explore_reserve.json`.

- The cost grows almost linearly with the reserve: about −0.45 points per 5% of contributions
  held back in A1 over 10 years, and it grows with the horizon (T10 in A1: −0.47 at 5 years,
  −0.81 at 10, −1.49 at 20, −2.07 at 30).
- In A1 the T10 reserve deployed 11.5 times in 10 years and sat empty for about 285 sessions; it
  still cost 0.88. Against its exposure-matched glide the timing part was −0.01 (A1), +0.51
  (MR1), −0.76 (A7), +0.02 (C2) after the v2 correction (v1: +0.23, +0.75, −0.68, +0.15; SE 0.02
  to 0.03): buying after drawdowns has timing value only where prices revert, and even in MR1
  the exposure cost is larger.
- An early crash (C1, C2) does not rescue the reserve: monthly contributions already buy the
  crash, and the reserve is small next to them.
- The reserve wins only where the premium is zero (A2), in a range-bound market (C4) or with fast
  reversion (MR2, small reserves only). Those are the markets where any cash wins.

## 4. Q7: income that disappears in downturns

Scenario B, 10 years, a separate 6-month emergency fund outside the account. Income loss: 0.5% a
month base hazard of a 6-month job loss, rising to 8% a month while the market is 20% or more
below its 12-month high; "shocks": random expenses of 12 months' contribution at 0.2 a year, paid
from the emergency fund first and then by selling from the account. Withdrawals can drain the
account to zero, so every value in this section is ln((W_X + F) / (W_B + F)) with F = $1,000
(one month of contribution); see section 10.

| Market | income case | T10 | T30 | buffer10 | gate on trend |
|---|---|---|---|---|---|
| A1 | steady | −0.84 | −2.21 | −1.51 | −0.37 |
| A1 | job loss correlated with drawdowns | −0.98 | −2.59 | −1.72 | −0.39 |
| A1 | + expense shocks | −0.68 | −1.83 | −1.15 | −0.34 |
| A1 | + shocks, no emergency fund | −0.73 | −1.92 | −1.31 | −0.38 |
| A7 | steady | −0.77 | −1.85 | −0.21 | +0.40 |
| A7 | job loss correlated | −0.68 | −1.64 | +0.10 | +0.34 |
| A7 | + expense shocks | −0.55 | −1.44 | +0.23 (0.09) | +0.56 |
| C2 | job loss correlated | −1.66 | −4.19 | −2.53 | +0.43 |
| MR1 | job loss correlated | −0.47 | −1.52 | −1.73 | −0.85 |

Standard errors are 0.04 to 0.06 for T10, 0.10 to 0.15 for T30, 0.06 to 0.10 for buffer10 and
0.02 to 0.06 for the trend gate. Accounts drained to below 1% of contributions: at most 2 of
2,000 paths in any cell (A7 with shocks).

- Revised in v2 (`CORRECTIONS_V2.md` section 4). Each income case in this table was run on its
  own market seeds, so rows are not paired and their differences mix the income process with
  different market paths. v1 read "−0.98 against −0.84" as correlated job loss making a reserve
  worse. A paired check on the confirmation's H7 design (same market paths, same floor, plus a
  control that shuffles the same job-loss histories across paths) found the opposite sign and a
  negligible size: correlated job loss makes the reserve's loss 0.02 log points smaller (SE
  0.004). The claim is withdrawn. Correlated loss averaged 8.8 unemployed months in 10 years in
  A1, 11.8 in A7, against 6.9 for independent loss.
- When expense shocks force sales from the account, cash already in the account can reduce
  forced selling at low prices. The rows with shocks show smaller reserve costs (A1 T10 −0.68),
  but they are not paired with the rows without shocks, so the size of that effect is not
  measured here. In A7 a plain 10% buffer that is never deployed came out at +0.23 (SE 0.09),
  below the 0.5 margin. That is a liquidity effect, and it belongs to the emergency-fund
  decision, not to dip buying. The protocol keeps the emergency fund outside the account and
  never lets it buy dips.
- The withdrawal fixes of v2 (`CORRECTIONS_V2.md` section 2) left every value in this table
  unchanged to two decimals; only TWR, MWR and drawdown figures moved.
- The trend gate's small gain in A7 and C2 (+0.3 to +0.6) is the same regime persistence that
  section 6 measures with an explicit signal; it reverses in MR1 (−0.85).
- An earlier version of this table reported +1.57 for the A7 buffer and +1.91 for the trend gate
  with shocks. Both came from one path on which the immediate policy ended at exactly $0 and the
  log ratio was taken without a floor. The corrected values are above; the old file is kept as
  `results/explore_income_before_floor_fix.json`.

## 5. Q5 and Q6: contributions instead of selling

Four assets (synthetic SPY/EFA/IEF/GLD analogue, target 40/20/30/10), $1,000 a month, 10 years,
existing holdings H at target. Benchmark: monthly calendar rebalancing. TE: annualised tracking
error of the held weights against the target weights.

| H (contributions / wealth a year) | Policy | d_log vs monthly | TE | sells a year | realised gains / contributions |
|---|---|---|---|---|---|
| $12k (100%) | monthly rebalance | 0 | 0.14% | 13.2 | 9.6% |
| | contributions only (water-fill) | +0.02 | 0.27% | 0 | 0 |
| | contributions first, sell only past a 5-point band | +0.04 | 0.25% | 0.06 | 0.9% |
| | buy-and-hold, proportional contributions | +0.24 | 0.92% | 0 | 0 |
| $120k (10%) | monthly rebalance | 0 | 0.13% | 20.1 | 18.2% |
| | contributions only | +0.11 | 0.54% | 0 | 0 |
| | contributions first + 5-point band | +0.07 | 0.38% | 0.27 | 4.4% |
| | annual rebalance | +0.06 | 0.43% | 1.7 | 8.5% |
| | buy-and-hold | +0.44 | 1.19% | 0 | 0 |
| $1.2M (1%) | monthly rebalance | 0 | 0.13% | 23.2 | 28.8% |
| | contributions only | +0.79 | 1.23% | 0 | 0 |
| | contributions first + 5-point band | +0.27 | 0.45% | 0.76 | 12.1% |
| | buy-and-hold | +0.91 | 1.41% | 0 | 0 |

- Contributions alone keep tracking error within about 0.3 to 0.5% while annual contributions
  are at least 10% of wealth; at 1% they are nearly as loose as buy-and-hold. This matches the
  analytic feasibility condition (`MATH_FOUNDATIONS.md` 11.1).
- "Contributions first, then sell only what is outside a 5-point band" keeps TE at 0.25 to 0.45%
  at every portfolio size with less than one sale a year and a fraction of the realised gains,
  against 13 to 23 sales a year for monthly rebalancing.
- Log wealth differences between rebalancing rules are small (under 0.5 points) except
  buy-and-hold and, for large portfolios, contributions-only (+0.79 at $1.2M), whose higher
  terminal wealth is the extra equity weight they drift into, not a better method. In M4 (one asset trends away) buy-and-hold gained 4.1 for the same reason, with
  1.3% TE.
- Cost savings are small at 5 bp costs (monthly rebalancing paid 14 bp of capital, meaning
  starting holdings plus deposits, over 10 years at $120k, contributions-only 3 bp) and larger at 20 bp (57 bp against 11 bp). The main benefit is fewer taxable sales, which this experiment reports but
  does not price.
- Revised in v2 (`CORRECTIONS_V2.md` section 5): matched controls that hold the selling rule
  fixed show that the cost, sale and realised-gain savings come from the selling rule (never sell,
  or sell only outside a band); routing new cash to the most underweight asset mainly lowers
  tracking error (1.20% to 0.54% with no selling at $120k) and adds little to the savings.

## 6. Q8: what information would make conditional deployment pay?

A7 (hidden bull/bear regimes) with a synthetic daily regime signal of chosen accuracy; and MR1/MR2
with a noisy observation of the hidden valuation deviation (noise in units of its stationary SD).

| Signal | Lump sum, scale in on signal | Lump sum, gate | Monthly contributions, gate |
|---|---|---|---|
| zero skill (accuracy 0.50) | +0.26 (0.18) | −0.09 | −0.02 (0.01) |
| accuracy 0.52 | +0.32 | +0.04 | +0.10 |
| accuracy 0.55 | +1.04 | +0.43 | +0.26 |
| accuracy 0.60 | +1.57 | +0.85 | +0.73 (0.03) |
| accuracy 0.70 | +1.86 | +2.24 | +1.64 |
| accuracy 0.60, errors persistent (ρ 0.9 / 0.99) | +0.82 / +0.51 | +0.57 / +0.41 | |
| oracle (true regime) | +1.99 | +2.86 | +2.06 |

Valuation gate, monthly contributions (d_log vs immediate):

| Noise (× deviation SD) | MR1 slow, true value | MR2 fast, true value | price-only proxy (MR1 / MR2 / A1) |
|---|---|---|---|
| 0 | +1.11 | +2.07 | −0.39 / +1.10 / −0.85 |
| 0.5 | +0.63 | +1.11 | |
| 1 | +0.17 | +0.46 | |
| 2 | +0.02 | +0.14 | |

- A daily regime signal needs about 55 to 60% accuracy with independent errors to clear 0.5% of
  terminal wealth for monthly savers; persistent errors cut the value roughly in half. These
  accuracies are per session in a model with very persistent regimes (bull mean 500 sessions,
  bear 190, bull 72% of the time). The policy smooths the signal over 21 sessions, which turns
  60% daily accuracy into 86% accuracy on the current regime and 55% into 71%, below the 72% of
  always guessing "bull" (`CORRECTIONS_V2.md` section 6). The numbers describe this synthetic
  design and are not a threshold for real forecasts.
- A valuation estimate must have error smaller than about half of the true deviation's SD. A
  price-only proxy works only in the fast-reverting market and costs money otherwise.
- "Scale in after favourable moves" (pyramiding) and "after adverse moves" (averaging down)
  carry no regime information. Across the five accuracy cells in A7 they gave +0.1 to +1.0
  (standard errors about 0.3) and −0.5 to −1.1, so averaging down was consistently negative in a
  market where losses persist, and pyramiding was not reliably positive.

## 7. Small accounts (Part 8)

A1, 5 years, monthly contributions.

| Contribution | Execution | batch 2 | batch 3 | batch 6 (d_log vs investing each month) |
|---|---|---|---|---|
| $100 | fractional, no minimum fee | −0.14 | −0.30 | −0.72 |
| $100 | fractional, $1 minimum fee | +0.36 | +0.39 | +0.11 |
| $100 | whole shares at $100, $1 fee | +0.17 | +0.22 | −0.05 |
| $500 | fractional, $1 minimum fee | −0.04 | −0.14 | −0.55 |
| $2,000 | fractional, $1 minimum fee | −0.11 | −0.24 | −0.68 |

Four assets, whole shares, $1 minimum fee, 5 years, measured against monthly calendar
rebalancing: never selling and buying all four in proportion gained +0.41 (0.11) at $250 a month;
putting each month's $250 into the single most underweight asset gained +0.49 (0.01); water-filling
across several assets lost −0.04 (0.01). At $1,000 a month the three were +0.24, +0.26 and −0.03.
The gain comes from avoiding the fees on monthly sales and from paying one purchase fee a month;
why water-filling lost (more purchases, more rounding cash) was not isolated.

- Batching pays only where a fixed fee is a large fraction of the purchase (about 1% or more).
  With fractional shares and no minimum fee, each month of average delay costs about 0.3 points
  (batch 2 delays the average dollar half a month and cost 0.14).

## 8. Sequence of returns and horizons

Three deterministic 10-year price paths with the same start and end price (+50%):

| Path | Lump $100k: wealth | TWR | Monthly $1k: wealth | TWR | MWR |
|---|---|---|---|---|---|
| crash early, then recovery | $150.0k | 4.14% | $203.9k | 4.15% | 10.1% |
| steady rise | $149.8k | 4.13% | $149.1k | 4.10% | 4.1% |
| rise, then late crash | $149.8k | 4.13% | $114.7k | 4.09% | −1.1% |

For a saver, the same market return can leave anything from $115k to $204k from the same
$121k of contributions. TWR is identical across the three because it measures the market, not
the saver; MWR and wealth show the saver's outcome. Sequence risk in accumulation is concentrated
at the end, when the balance is largest. No deployment rule in this experiment changes that
materially (12-month scheduling and a 10% reserve moved the late-crash result by less than 1%).

Horizon (scenario B, A1): the reserve and buffer costs compound with time (buffer10: −0.82 at 5
years, −4.62 at 30), while 3-month batching stays at about −0.29 because its delay does not grow.

## 9. Checks against the expectations stated before simulation

| Expectation (LITERATURE_REVIEW.md) | Exploration |
|---|---|
| E1: schedules lower mean wealth by about premium × delay and lower risk by the exposure they forgo; timing about zero | Holds for wealth and risk. Timing is zero within its SE in IID markets after the v2 correction (v1 reported +0.25, an artefact of a lagged glide). |
| E2: waiting for a 10% dip costs more than 2% over 5 years | Holds by a wide margin: −8.7 log, −15.9% EW when never forced. |
| E3: accelerating from a parked reserve does not beat investing on arrival without predictability | Holds in IID with a positive premium; reverses in zero-premium, sideways and fast-reversion markets, which are cases of predictability or no premium. |
| E4: contributions alone remove selling while contributions are 10-20% of wealth and lose TE control at a few percent | Holds. Contribution-first with a band keeps control at all sizes with under one sale a year. |

Two results contradict common practitioner statements: the lump-sum win rate depends strongly on
the assumed Sharpe ratio (55%, not two-thirds, at 0.28), and a dip measured from the running peak
often buys above today's price.

## 10. Defects found during exploration

- **TWR on a drained account (engine, fixed).** When a withdrawal emptied the account, the daily
  time-weighted return divided by (wealth before the session − withdrawal), which approached zero,
  so the selling cost of the forced sale became a −100% return and TWR collapsed for the whole
  path (scenario D cells showed TWR of −2% to −9% a year in a +5% market). Flows are now treated
  as occurring at the end of the session for the unitised value: r = (W − contributions +
  withdrawals) / W_previous − 1. Results without withdrawals are unchanged. Regression test:
  `test_full_drain_by_withdrawal_is_not_a_total_loss` (fails on the old engine, passes now).
- **Log of zero wealth (analysis, fixed).** With withdrawals an account can end at exactly $0,
  and ln(0) was replaced by ln(1e-9) ≈ −20.7, so a single drained path dominated a 2,000-path
  mean (A7 with shocks: +1.57 for the buffer, trimmed mean +0.24). Scenario D comparisons now
  use a stated floor of one month's contribution and report the share of drained paths; the
  certainty equivalents use the same floor. Cells without withdrawals are unaffected (floor 0).
- Two analysis details were fixed before the first runs: the first-passage limit test used too
  small a dip for the numerical grid (replaced with a monotonicity check), and the explore
  script's dip diagnostics separate "arrived" from "forced".
