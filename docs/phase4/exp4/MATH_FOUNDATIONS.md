# Experiment 4 mathematical foundations

Phase 4, Experiment 4. Notation, the self-financing account with external cash flows, and
answers to the ten questions in Part 3 of the brief. Every numbered result states its
assumptions; section 12 lists the hand-checkable examples and where the simulation engine
reproduces them (`docs/phase4/exp4/results/math_checks.json`, produced by
`scripts/p4e4_math_check.py`).

## 1. The account

One household investment account (the accounting boundary of the brief, Part 7). Time t is a
session; the flow grid is j = 0..n after a one-year warm-up. Quantities per path:

| Symbol | Meaning |
|---|---|
| `S_i(t)` | close of asset i; `O_i(t)` its next open |
| `h_i(t)` | shares held (no shorting) |
| `M(t)` | uninvested cash (never negative; no borrowing) |
| `E(t) = sum_i h_i S_i` | invested capital at market value (dollars at risk) |
| `W(t) = M + E` | portfolio wealth |
| `e(t) = E / W` | exposure (risky share) |
| `C(t) >= 0` | external contribution credited at the close of t |
| `D(t) >= 0` | external withdrawal requested at the close of t, paid at the next open |
| `r` | cash rate per session; cash earns `M (1 + r)` each session |
| `k(t)` | transaction costs paid at t (commission + half-spread) |

Self-financing dynamics between two closes with orders filled at the open of t+1:

```
W(t+1) = M(t)(1 + r) + sum_i h_i(t) S_i(t+1) - k(t+1) + C(t+1) - D_paid(t+1)
```

with trades changing `h` and `M` by equal and opposite amounts before costs. External flows are
the only non-investment change in W. The engine's identity, checked on every test run, is

```
W_T = sum C - sum D_paid + interest + realized P&L + unrealized P&L
```

where costs sit inside realized and unrealized P&L (fees are added to the cost basis of a buy and
subtracted from sell proceeds).

**Unitised performance.** A unit value `u` is updated by the return net of flows,

```
1 + R(t) = (W(t) - C(t)) / (W(t-1) - D_paid(t))
```

so a deposit never shows up as return and cannot repair a drawdown. TWR is the geometric average
of `1 + R`; the drawdown and time-underwater statistics are computed on `u`, not on W.

**Money-weighted return.** The XIRR `y` solves `sum_j F_j (1 + y)^(-t_j) = 0` for investor-sign
flows (deposits negative, withdrawals and the terminal value positive). It is undefined when the
flows never change sign and may be non-unique with more than one sign change; both cases are
flagged per path, never silently filled.

## 2. The central identity under IID excess returns

Assume a continuous-time approximation with one risky asset whose excess return over cash has
drift `mu` and volatility `sigma`, independent increments, and a policy whose dollar exposure
`E(t)` depends only on information up to t (no look-ahead). Then

```
W_T = [sum of flows compounded at r] + integral_0^T e^{r(T-t)} E(t) (mu dt + sigma dB_t)   (2.1)
E[W_T] = [flows compounded at r] + mu * E[ integral_0^T e^{r(T-t)} E(t) dt ]               (2.2)
Var(W_T) >= sigma^2 E[ integral e^{2r(T-t)} E(t)^2 dt ]                                       (2.3)
```

(2.2) follows because `E[E(t) dB_t] = 0` for any adapted `E(t)` (the stochastic integral of an
adapted process has mean zero). It is the result that drives most of this experiment:

> **Under IID excess returns, expected terminal wealth depends on a deployment policy only
> through its expected discounted dollar exposure.** Timing, dips, averaging and signals that
> carry no information about future excess returns cannot add expected wealth; they can only move
> risk around.

The proof needs IID excess returns and no information in the signal, not normality. Fat tails and
volatility clustering keep (2.2) as long as the conditional mean excess return stays `mu`
(GARCH-type variance does not move the mean). Mean reversion, momentum, hidden regimes with
observable signals, and any return predictability break it, which is why those environments are
in the design (Part 5).

## 3. Question 1: the expected cost of delay (IID, mu > 0)

Investing one dollar `tau` years later instead of now, with cash earning r meanwhile, changes the
expected terminal wealth by the factor `exp(-mu tau)` (continuous compounding of the excess
drift; with discrete compounding `((1 + r)/(1 + r + mu))^tau`). For a schedule that invests
fractions `f_k` at delays `tau_k`:

```
E[W_DCA] / E[W_lump] = sum_k f_k exp(-mu tau_k)                                              (3.1)
```

Equal monthly installments over n months have average delay `(n - 1)/2` months. At `mu = 5%`:

| Deployment months | 3 | 6 | 12 | 24 |
|---|---|---|---|---|
| Expected wealth cost (%) | 0.42 | 1.03 | 2.26 | 4.64 |
| at `mu = 3%` | 0.25 | 0.62 | 1.36 | 2.82 |

These costs do not shrink with the horizon: they are a one-time level loss carried to the end.
The log (median-type) cost is smaller, about `(mu - sigma^2/2) x average delay` for a fully
invested target, because part of the lump sum's arithmetic advantage is volatility drag: at
`mu = 5%`, `sigma = 18%`, 12 months: `(0.05 - 0.0162) x 5.5/12 = 1.55%`.

## 4. Question 2: zero or negative excess return

(2.2) has the same sign as `mu`. With `mu = 0` every adapted policy has the same expected
terminal wealth as cash; the lump sum has more variance and therefore lower expected utility for
any risk-averse investor, and lower expected log wealth by about `sigma^2/2` per year of
exposure. With `mu < 0` delay raises expected wealth by the same formula with the sign reversed
(table above, last row of the analytic check). Note the distinction the brief asks for:
**zero excess return** (`mu = 0`: the price grows at the cash rate) is not **zero price drift**
(`mu = -r`) or **zero log drift** (`mu = sigma^2/2 - r`). Environments A2, A3 and C6 cover the
three.

## 5. Question 3: when gradual deployment raises expected utility

For CRRA utility with risk aversion `gamma`, IID returns and no income, the optimal exposure is the
constant Merton share

```
e* = mu / (gamma sigma^2)                                                                    (5.1)
```

At `mu = 5%`, `sigma = 18%`: `e* = 1.54/gamma`, i.e. 100% for `gamma <= 1.5`, 51% for
`gamma = 3`, 31% for `gamma = 5`. Two consequences:

1. If the lump sum's target (100% equity) is above `e*`, *any* move toward lower average exposure,
   DCA included, can raise expected utility even though it lowers expected wealth. Vanguard's
   2023 utility results (lump sum preferred at `gamma = 3`, cost averaging at `gamma = 10`) are this
   effect.
2. DCA is never the best way to get there. A constant allocation `e*` dominates any schedule that
   starts at 0 and ends at 100%: for the same mean exposure, (2.3) shows a deterministic exposure
   has the smallest variance, and a constant one has the best mean-variance trade-off over the
   horizon (Constantinides 1979; Hayley). So DCA is preferred to the lump sum only by an investor
   whose target is too aggressive for them, and that investor should change the target, not the
   timing.

## 6. Question 4: how much of DCA's risk reduction is lower exposure

From (2.1), with a deterministic schedule, `Var(W_T) ~ sigma^2 integral E(t)^2 dt`. A 12-month
equal DCA into a one-year horizon holds on average half its capital at risk, so its variance is
about `integral_0^1 t^2 dt / 1 = 1/3` of the lump's over the deployment year (ERN's 1.5 vs 2.0
units over a two-year window is the same calculation with a second year fully invested).

An exposure-matched glide (EMG) with the same mean exposure path removes the exposure component.
The residual X - EMG is what timing contributes. Two second-order terms remain even with no
predictability and must not be read as skill:

* **Dollar versus share matching.** EMG matches the mean *share* `E[e(t)]`; expected wealth
  depends on mean *dollars* `E[e(t) W(t)]`. A buy-and-hold schedule lets winners grow, so
  `e(t)` and `W(t)` are positively correlated, `E[eW] > E[e] E[W]`, and the schedule earns
  slightly more expected wealth than a monthly rebalanced glide with the same mean share (and
  carries correspondingly more risk).
* **Rebalancing versus drift.** EMG rebalances monthly; the schedule never sells. With a positive
  premium, letting a position drift up adds expected wealth and risk.

Both terms are small (section 12 reports them) and both raise risk with return; they are reported
as part of the timing component with that caveat.

**Which exposure to match (revision v2).** A schedule buys at the next open after each monthly
decision, so its share at risk jumps at the fill and is roughly flat until the next one. The glide
must therefore hold, from each month's first post-fill session, the mean share measured *after*
that month's fills on independent calibration paths. v1 measured the share after the deposit but
before the fill, which is the previous month's exposure; applied over the following month, the
glide sat one installment behind the schedule (8.33 points in a flat-price, 12-installment test).
A glide that holds less stock than the policy gains when prices fall and loses when they rise, so
v1's residual took the sign of the drift (+0.25 with a positive premium, −0.99 in a down-trend).
With post-fill matching the residual is zero within its error in IID markets (H1b +0.003), which
also shows that the two second-order terms above are negligible at these sizes. A month-level glide
cannot follow a rule that deploys on drawdown days, which leaves a within-month gap of up to 0.14
points for the 10% reserve (`CORRECTIONS_V2.md` section 1).

## 7. Question 5: when delaying increases expected terminal wealth

From (2.2), delay raises expected wealth only if the expected excess return over the delay is
negative, conditional on what the investor knows when deciding:

```
E[ integral e^{r(T-t)} (E_X(t) - E_lump(t)) mu_t dt ] > 0   where mu_t = E[excess return | info_t]
```

That needs either a negative unconditional premium (A3, T2, C3 with hindsight) or information that
predicts low future returns (a signal with skill, mean reversion that is observable, a known
regime). A dip trigger is a signal: it helps only if a fall predicts a higher future return
(mean reversion) and hurts if it predicts a lower one (momentum). Section 8 quantifies "waiting
for a dip" under IID.

## 8. Question 2 in the brief, Part 6: waiting for a dip

Policy: hold the lump in cash until the price closes `d` below today's price, then invest it all;
optionally invest anyway after `max_wait`. Under IID (GBM with arithmetic drift `r + mu`), with
`tau` the first time the price is `d` below today's price and `T` the horizon:

```
E[W_wait] / E[W_lump] = E[ exp(-mu min(tau, T)) ]                                            (8.1)
```

The purchase discount does not appear: shares bought at `(1 - d) S_0` after waiting `tau` have
the same expected terminal value as cash invested at `tau` at any price, because a stopping time
cannot change the expected future excess return (optional stopping). The whole cost is the
expected delay. The probability of arrival within `T` (continuous monitoring) is

```
P(tau <= T) = Phi((-a - nu T)/(sigma sqrt T)) + exp(-2 nu a / sigma^2) Phi((-a + nu T)/(sigma sqrt T)),
a = -ln(1 - d),  nu = r + mu - sigma^2/2                                                     (8.2)
```

and the probability it ever arrives is `exp(-2 nu a / sigma^2)`. At `mu = 5%`, `sigma = 18%`,
`r = 2%`:

| Drop below today's price | 5% | 10% | 15% | 20% |
|---|---|---|---|---|
| P(arrives within 1 yr) | 0.71 | 0.46 | 0.27 | 0.15 |
| P(arrives within 5 yr) | 0.81 | 0.64 | 0.49 | 0.37 |
| P(ever) | 0.84 | 0.70 | 0.58 | 0.48 |
| Expected wealth cost at 5 yr, never forced (%) | 6.0 | 10.6 | 14.2 | 16.8 |
| at 1 yr (%) | 2.1 | 3.5 | 4.2 | 4.6 |

Two definitions must be kept apart (Haghani and White 2017): a drop of d from **today's price**
(used above) and a drop of d from **the next peak** (the "correction" most people mean). The
second arrives more often but can occur above today's price: after a 30% rally, a 10% fall from
the new high leaves the price at `1.30 x 0.90 = 1.17` times today's, 17% above where the cash
could have been invested. The engine reports both rules (`ref = start` and `ref = peak`) and the
price paid relative to today's on every path.

## 9. Question 7: contributions relative to wealth

Let `L(t)` be the present value of future contributions (human capital, here only the part that
will be invested). With riskless contributions, the Merton investor holds risky dollars
`e* (W + L)`, capped by `W` without borrowing:

```
E*(t) = min( W(t), e* (W(t) + L(t)) )                                                         (9.1)
```

Early in accumulation `L >> W`, the cap binds and the optimal policy is "invest everything as it
arrives"; the timing of each contribution moves a tiny share of total lifetime exposure. Later,
`W >> L`, the investor holds `e* W` and the deployment of new money is a rebalancing decision.
The ratio `c = annual contributions / W` is the state variable the brief asks for: the dollar
consequence of any deployment rule for new money scales with `c`, while the consequence of the
policy for existing wealth (rebalancing, tactical cash) scales with 1. At `c = 1` (first year
with $12,000 a year on $12,000) a one-month delay of each contribution costs about
`mu/12 x 12,000 = $50`; at `c = 0.02` the same rule moves $2,500 of a $600,000 account.

## 10. Question 8: is future income a bond?

`L` is bond-like when contributions are certain or their risk is unrelated to markets: then `L`
adds a riskless asset to the household balance sheet and raises the optimal risky share of
financial wealth (Cocco, Gomes and Maenhout 2005). It fails when

1. **Job loss correlates with market declines.** Income stops when prices are low (Guvenen, Ozkan
   and Song 2014: the left tail of earnings changes widens in recessions). `L` then has a positive
   equity beta: `beta_L = Cov(dL/L, dS/S) / Var(dS/S) > 0`, and total household exposure is
   `E + beta_L L`.
2. **Income is cointegrated with the market** (Benzoni, Collin-Dufresne and Goldstein 2007): `L`
   is stock-like for the young.
3. **The investor works in the industry they invest in** (sector concentration).

The design consequence: a dip-buying rule funded by future contributions is a bet that income
continues exactly when markets fall. Scenario D's job-loss hazard rises when the asset is more
than 20% below its 12-month high; the emergency fund sits outside the account and is never
deployable cash.

## 11. Questions 9 and 10: rebalancing with contributions, and the marginal value of cash

**Feasibility (Question 9).** With holdings `V_i`, wealth `W`, target weights `w_i`, a
contribution `C` restores the target without selling if and only if every asset can be topped up
to `w_i (W + C)`, i.e.

```
C >= max_i V_i / w_i - W                                                                     (11.1)
```

(the most overweight asset sets the requirement). For two assets drifting by `delta` from
target `w`, the requirement is `C/W >= delta / w`. The weight of a two-asset mix drifts with
standard deviation about `w (1 - w) sigma_rel sqrt(t)` and mean `w(1 - w)(mu_1 - mu_2) t`, with
`sigma_rel^2 = sigma_1^2 + sigma_2^2 - 2 rho sigma_1 sigma_2`. For 60/40 stocks/bonds
(`sigma_1 = 16%`, `sigma_2 = 6%`, `rho = -0.2`): `sigma_rel = 18.2%`, one-year drift SD 4.4 pp
plus about 1 pp mean drift toward stocks. Absorbing a one-SD year of drift therefore needs
contributions of about `5.4/60 = 9%` of wealth per year; at 2% a year contributions can absorb
only about a fifth of a typical year's drift. Section 12 checks this boundary in simulation (Q6
results map tracking error and selling against `c`).

**Marginal value of cash (Question 10).** Under IID returns and CRRA utility, the marginal
certainty-equivalent value of moving one more dollar of wealth into cash is proportional to

```
-(mu - gamma sigma^2 e)                                                                       (11.2)
```

positive only while exposure `e` is above `e*`. Cash held "for opportunities" has no additional
value without return predictability: its benefit is exactly the risk reduction (11.2) and its
cost is `mu` per dollar-year in expected wealth. Cash held for liquidity is different: its value
is avoiding forced sales at bad prices when withdrawals arrive, which Scenario D measures through
forced selling and unpaid withdrawals.

## 12. Hand-checkable examples and engine verification

| # | Example | Hand result | Engine |
|---|---|---|---|
| H1 | Price 100 for a year, then 110 for a year, then 99 on the last close; deposits of 1,000 at the start and after one year; all invested at once | TWR = `0.99^(1/2) - 1 = -0.504%` a year; terminal = `(10 + 1000/110) x 99 = 1,890.0`; XIRR solves `-1000 (1+y)^2 - 1000 (1+y) + 1890 = 0` | exact (unit test `test_twr_hand_example`) |
| H2 | Zero return, zero cash rate, any policy | terminal = contributions, TWR = 0 | exact (unit tests) |
| H3 | Contributions with no trades | terminal = contributions + interest, TWR = cash rate | exact |
| H4 | 12-month equal DCA vs lump sum, `mu = 5%`, IID, 1-year horizon | expected wealth cost 2.26% (3.1) | 2.24% (SE 0.09) |
| H4b | Same, 3-month DCA | 0.42% | 0.38% (SE 0.04) |
| H5 | Wait for 5/10/15/20% below today's price, never forced, 1 year | cost 2.13 / 3.45 / 4.20 / 4.59%; P(arrive) 0.71 / 0.46 / 0.27 / 0.14 | 2.29 / 3.49 / 4.20 / 4.52% (SE 0.13-0.16); P 0.67 / 0.44 / 0.26 / 0.13 |
| H5b | Same, 5 years | 5.98 / 10.64 / 14.19 / 16.83%; P 0.81 / 0.64 / 0.49 / 0.37 | 6.45 / 11.51 / 15.14 / 17.29% (SE 0.27-0.34); P 0.78 / 0.61 / 0.47 / 0.36 |
| H5c | Mean price paid when the dip arrives, relative to today | `1 - d` at the trigger | 0.944 / 0.894 / 0.844 / 0.795: a little below the trigger, because the close that crosses it overshoots and the order fills at the next open |
| H6 | Same rules with `mu = 0` | cost 0 | all 12 cells within 2.2 SE of 0 (largest: 12-month DCA at 5 years, -0.21%, SE 0.09) |
| H7 | Contribution-only rebalancing: (11.1) vs the engine's water-filling allocator | exact | 0 mismatches in 20,000 random portfolios of 2-4 assets |

The engine numbers come from 12,000 paths per cell (environment A1 or A2, `sigma = 18%`,
`r = 2%`, default costs), written to `results/math_checks.json` by
`scripts/p4e4_math_check.py`. The 1-year results match the formulas within sampling error. At 5
years the dip rules cost 0.5 to 0.9 pp more than (8.1) and arrive 2-3 pp less often: the
formulas assume continuous monitoring, and a daily close that has to cross the trigger arrives
later and less often than a continuous path. The direction of that gap is the one theory
predicts; its size is not a defect. The 12-month DCA at 5 years sits 2.2 SE from the formula in
both A1 and A2; the two cells share their random numbers, so this is one 2.2 SE draw, not two.
