# 03 The mathematics of sizing when the inputs are unknown

**Main result: the formula for the best position size is easy, and its input is not.** A strong
strategy (a Sharpe ratio of 0.4) needs more than six years of data before full Kelly on its estimated
mean is expected to beat cash, and 25 years before the mean is known to within half its own size.

Everything here is mathematics: it follows from the stated assumptions and says nothing about whether
markets meet them. Numbers come from `src/pts/research/position_sizing/theory.py` and are checked by
`tests/test_ps_theory.py`, several of them against direct simulation.

Notation: `mu` is the yearly mean return above cash, `s` yearly volatility, `S = mu/s` the Sharpe ratio,
`f` the fraction invested, `T` years of data, `c` the multiple of true Kelly held.

## 1. Four different things called "performance"

| Quantity | Formula at a constant fraction `f` | What raises it |
|---|---|---|
| Arithmetic expected return | `f mu` | more exposure, without limit |
| Growth of typical (median) wealth | `f mu - f²s²/2` | exposure up to `f* = mu/s²` (Kelly), then it falls |
| Sharpe ratio | `mu/s` | nothing about `f`: it is the same at every size |
| Chance of ever falling to a share `a` of wealth | `a^(2/c - 1)` | less exposure |

So a Sharpe ratio can't choose a position size, and mean wealth always votes for more. Mean wealth
divided by median wealth is `exp(f²s²T/2)`. With 16% volatility over 20 years that is 1.3 at 100%
invested, 2.8 at 200% and 10 at 300%: with borrowing, the average is carried by a few lucky paths.

Against the best growth, half Kelly keeps 75%, quarter Kelly 44%, and twice Kelly keeps none. The chance
of ever losing half is 50% at full Kelly, 12.5% at half and 0.8% at quarter, **if the inputs are right**.

## 2. Estimated inputs

Suppose the mean is estimated from `T` years and the variance is known. The estimate has error `s/√T`.
Holding `k` times the estimated Kelly fraction gives expected growth

    G(k) = k S² - (k²/2)(S² + n/T)

for `n` assets with joint Sharpe ratio `S` (derivation: put `f = k·mu_hat/s²` into the growth formula and
take the expectation; the square of the error adds `1/T` per asset). Three consequences:

- **Best multiplier:** `k* = S²/(S² + n/T)`. It is always below one. This is the cleanest case for fractional Kelly.
- **Time to beat cash at full Kelly:** `T > n/S²`. At half Kelly it is a third of that.
- **More names make it worse** unless they add Sharpe ratio as fast as they add parameters.

| True Sharpe | Years | Full Kelly, %/yr | Half Kelly | Quarter Kelly | Best multiplier | With true inputs |
|---|---|---|---|---|---|---|
| 0.2 | 10 | -3.0 | 0.3 | 0.6 | 0.29 | 2.0 |
| 0.2 | 30 | 0.3 | 1.1 | 0.8 | 0.55 | 2.0 |
| 0.4 | 5 | -2.0 | 3.5 | 2.9 | 0.44 | 8.0 |
| 0.4 | 10 | 3.0 | 4.8 | 3.2 | 0.62 | 8.0 |
| 0.4 | 30 | 6.3 | 5.6 | 3.4 | 0.83 | 8.0 |
| 1.0 | 10 | 45.0 | 36.3 | 21.6 | 0.91 | 50.0 |

With a joint Sharpe ratio of 0.5 spread over 10 stocks, full Kelly needs 40 years to beat cash and even
half Kelly needs 13. These figures allow shorting and borrowing. Limits such as "long only, no borrowing,
25% per name" cut the damage a great deal, and the simulations use them.

The result agrees with Kan and Zhou (2007) and Wyner (2012), and is rederived here.

### How precise must the mean be?

An error of `e` (relative) in the mean loses `e²` of the growth. Being 50% off costs 25%; being 100% off
costs everything. The same error in variance costs `(e/(1+e))²`: 50% too high costs 11%. Variance is also
far easier to estimate, because more frequent data helps with variance and does nothing for the mean.

| True Sharpe | Years until the error is half the mean | A quarter of the mean |
|---|---|---|
| 0.2 | 100 | 400 |
| 0.4 | 25 | 100 |
| 1.0 | 4 | 16 |

### Wrong sign

The estimated mean has the wrong sign with probability `Φ(-S√T)`.

| True Sharpe | 3 years | 10 years | 20 years | 50 years |
|---|---|---|---|---|
| 0.1 | 43% | 38% | 33% | 24% |
| 0.2 | 37% | 26% | 19% | 8% |
| 0.4 | 24% | 10% | 4% | 0.2% |

A full Kelly position with the right size and wrong sign *loses* `3S²/2` a year: three times what the
right one would have gained.

## 3. How far to shrink toward a simple baseline

Let the baseline be a fixed fraction `f0` and the estimate `f_hat`, unbiased with variance `1/(s²T)`.
The best weight on the estimate is

    k* = D²/(D² + 1/T),   D = s |f* - f0|

- The estimate beats the baseline outright only when its variance is below `(f* - f0)²`: when the
  baseline is further from the truth than the estimate's own noise.
- Example: true premium 4%, volatility 16%, baseline 100% invested. With 10 years of data the estimate
  deserves a weight of **8%**, with 30 years 20%, with 100 years 45%.

**Selecting among names is harder.** If true alphas differ by 3% a year and own-risk is 30%, ten years of
past returns deserve a weight of 9%, and using it perfectly adds about 0.05% a year per name. Past average
returns can't support stock-by-stock sizing.

## 4. When is fractional Kelly justified?

It depends on what "uncertain" means.

1. **The estimate is unprocessed.** Yes. Full Kelly on a mean properly shrunk toward cash *is*
   fractional Kelly on the raw mean.
2. **The mean is already a proper posterior mean and you maximise log wealth.** No further cut is needed.
   For a log investor the remaining uncertainty about the mean drops out of the answer.
3. **Risk aversion above one.** Yes. With risk aversion `g`, posterior mean `m` and posterior variance `v`,
   the best constant fraction is `m/(g s² + (g-1) v H)`. Uncertainty about the mean now counts, and counts
   more over a long horizon `H`, because one wrong mean hurts every year. With a 4% posterior mean, 16%
   volatility and risk aversion 4 it falls from 38% at one year to 28% at 20 years.
4. **A limit on drawdown.** Yes: `a^(2/c - 1)` gives the multiple for any chosen limit. This is a preference.
5. **The model may be wrong or may change.** Yes, by an amount mathematics can't supply.

So "half Kelly because of uncertainty" is right as a repair for raw estimates and as a taste for smaller
losses. It is double counting when the mean has already been shrunk and the investor has log utility.

Estimation raises the real chance of loss. At Sharpe 0.4 with 10 years of data, half Kelly halves wealth
at some point with probability 19%, not the textbook 12.5%; quarter Kelly 4%, not 0.8%.

## 5. Without any estimate of expected returns

**Worst case over the mean.** If the mean may be anywhere in `m ± d`, the long-only fraction that is best in
the worst case is `max(0, m - d)/s²`: **cash whenever the estimate is within `d` of zero.** With one
standard error and 10 years of a 16% asset, `d` is 5% a year, more than the usual guess of the whole equity
premium. Worst-case reasoning on past returns alone puts a typical investor in cash.

**Equal weight is the worst-case answer across names.** *Proposition.* Suppose the set of possible mean
vectors and covariances is unchanged when names are relabelled, and utility is concave in the weights. Then
for any given total exposure, equal weights maximise worst-case utility. *Proof.* Take any weights `w` and
average them over all relabellings: the result is equal weight. Worst-case utility is the same for every
relabelling of `w`, and it is concave as a minimum of concave functions, so at the average it is at least
as large. ∎

This is why 1/N is hard to beat: it is what you get when you have no reason to prefer one name. To leave
it you need information that breaks the symmetry, such as known differences in volatility or a validated
forecast. The proposition fixes the *split*. It leaves the *total* open.

**Smallest worst regret over the total.** If the premium lies between `lo` and `hi`, the fraction with the
smallest worst regret is `(lo + hi)/(2 s²)`, before limits. For 0% to 6% at 16% volatility that is 117%, so fully
invested without borrowing. For worst-case *value* the same range gives 0%. **The same knowledge gives two
opposite answers, and the choice between them is a preference.** No amount of analysis here settles the
total for Brian.

## 6. Can sizing help without predicting direction?

Yes, in limited ways. None of them is alpha.

| Mechanism | Growth gain | When it disappears |
|---|---|---|
| Less variance drag: moving from equal weight to inverse volatility | `½ × (reduction in portfolio variance)`; 0.04% a year for 10 names with own-risk of 20-40% | always small for diversified holdings |
| Spreading one bet over several | `½ s²(1 - 1/N)(1 - r)` at the same mean; large from 1 to 5 names | correlation `r` near one |
| Holding less when volatility is high | up to `(S²/2)(exp(4v²) - 1)`, `v` the spread of log volatility: 1.4 to 3.9% a year for v of 0.30 to 0.45 at S = 0.25, **with unlimited borrowing** | if the premium rises with variance, the gain is zero. Without borrowing only a small part is reachable |
| Cutting losses from ruin: caps | protects against one name going to zero | never, but it costs upside in winners |
| Lower total exposure | reduces losses one for one, and lowers growth when `c < 1` | it is a choice of risk, not a skill |

Resetting to fixed weights doesn't raise expected wealth unless prices revert. It changes the spread of
outcomes: less concentration, lower variance. Buying more of what fell is a bet on reversal and buying more
of what rose is a bet on momentum. With neither, the two differ only in concentration.

## 7. One new position next to existing ones

Let the existing portfolio have volatility `p` and the new name mean `m`, volatility `v` and correlation `r`
with the portfolio. Funded from cash, the first dollar raises growth only if `m > r v p`, and the best size is

    w = (m - r v p)/v²

Example: a 35% volatility stock with correlation 0.6 to a 16% portfolio must earn more than **3.4% a year above
cash** to deserve any money. At 5% the best size is 13%; at 4% it is 5%. The standard error of its mean after ten
years is 11% a year, so history can't tell these cases apart. Funded by selling the portfolio instead, the test is
`m - m_p > r v p - p²`. What can be measured is `r v p`, the position's contribution to risk, and this is
why a limit on shared risk is more dependable than a size from an expected return.

**At once or gradually?** With a positive premium and no timing skill, waiting costs the premium on the
uninvested part. Phase 4 Experiment 4 measured this (an immediate purchase beats twelve monthly parts by
about 2.2% of mean wealth and wins on 56% of paths). Going gradually is a way of holding less for a while.

## 8. Correlated bets

Ten bets sized with an assumed correlation of 0.2 when the truth is 0.6 hold `(1 + 9×0.6)/(1 + 9×0.2)` =
**2.3 times** the intended Kelly multiple. Full Kelly then has negative growth. Half Kelly is pushed to
1.14 times Kelly and keeps 98% of the growth, with more than twice the variance it intended.
The number of independent bets is `N/(1 + (N-1)r)`: at `r = 0.5`, five names count as 1.7 and fifty as 2.0.
Adding names in one theme adds almost nothing.

## 9. Means that change

If the mean drifts like a random walk with yearly variance `q`, a window of `T` years has squared error
`s²/T + qT/3`, smallest at `T* = s√(3/q)`. For 16% volatility the best window is **28 years** if the mean drifts by
1% a year, 14 years at 2% and 7 at 4%. The remaining error is then still 4.3%, 6.1% and 8.6% a year: as
large as the premium. Shorter windows are right when things change, and even then they know little.

A strategy can't detect a break in time. Seeing a fall in the mean of 5% a year at two standard errors with
16% volatility takes about 40 years. Protection against change has to come from limits that hold whatever the
estimate says.

## 10. Counterexamples: optimal in theory, bad in practice

1. **The crash not yet seen.** A strategy makes 1% a month above cash and loses 60% once in ten years on
   average. In five years of data the crash is absent with probability 61%, in ten years 37%. The estimated Kelly
   fraction is then unlimited. The true one is 82%, and at 150% growth is -5% a year.
2. **The best of twenty.** Twenty stocks with *no* alpha, 30% own-risk and five years of data: the best has an
   apparent alpha of **25% a year** on average. Kelly sizes that as a position of nearly three times wealth.
3. **More names, same knowledge.** Joint Sharpe 0.5, ten years. Full Kelly over 1 asset grows 7.5% a year;
   over 10 assets it *loses* 37.5%.
4. **Near twins.** Two stocks with correlation 0.99: the optimiser goes long one and short the other on a
   difference in means that is pure noise. Long-only limits turn this into an all-or-nothing choice between them.
5. **Right direction, wrong size.** A correct forecast held at more than twice Kelly loses money.

## 11. Events

An event with a zero average move and size `J` costs a holder of weight `w` about `w²J²/2` in growth. Four
reports a year with 8% moves cost a 10% position **0.013% a year**. At 30% and 12% moves it is 0.26%.
Trimming before reports therefore can't add visible growth at normal sizes. Its purpose is a *limit* on the
loss from one day. This agrees with Part 1: the calculator is a loss limit, not a source of return.

## 12. Forecasts from people or models

Let stated forecasts `x` have calibration slope `b`: on average the truth is `b x`. Sizing at `k x/s²` gives growth
`(k b - k²/2)(spread of x)²/s²`:

- **Growth is positive only if `b > k/2`**, and best at `k = b`. The calibration slope *is* the right Kelly multiple.
- An overconfident source that is right in direction and doubles its forecasts has `b = 0.5`: full-size betting on it earns nothing.
- **Sources with shared errors.** If `m` sources agree but their errors have correlation `r`, the information
  stops growing at the equivalent of `1/r` sources. Ten, fifty or a thousand add nothing after that.
- **Proof takes time.** With forecasts spread by 8% a year and outcomes by 35%, showing that `b = 0.5` is above zero
  (80% power, 5% one-sided) takes about **470 independent resolved yearly forecasts**; `b = 1` takes 120.
  Showing that half-size betting pays when `b = 0.5` takes 1,900.

## Limits of this analysis

Growth formulas are second-order approximations with continuous resetting. They ignore costs, taxes and fat tails,
which make high exposure worse. Means are treated as the only unknown in most formulas; adding unknown covariances
makes estimated rules worse. The simulations in [05](05_COMPARATIVE_RESULTS.md) include these features.
