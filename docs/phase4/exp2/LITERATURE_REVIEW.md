# Phase 4 Experiment 2: literature and practitioner review

Exits, re-entry and signal-breakdown detection. Written on 2026-12-27, before the experiment design
was frozen. Its job is to say what the evidence already settles, where it disagrees, and which
methods deserve a place in the experiment.

## 1. What a stop-loss rule can and cannot do

**Kaminski and Lo, "When do stop-loss rules stop losses?"** (Journal of Financial Markets, 2014;
MIT working paper at dspace.mit.edu/handle/1721.1/114876). This is the cleanest theory and the
reference point for the whole experiment.

- They treat a stop-loss as an exit rule plus a re-entry rule together. Their rule S(γ, δ, J)
  exits when the cumulative J-period return falls below −γ and re-enters when the last one-period
  return is at least δ.
- They define the *stopping premium* as the change in expected return from adding the rule.
- Under a random walk the premium is −p_o·π ≤ 0, where p_o is the probability of being stopped
  out and π the risk premium given up. In other words, a stop costs money in proportion to the
  time spent out.
- Under AR(1) returns the premium is approximately Δμ/p_o ≈ −π + ρσ + η, with a sufficient
  condition for a gain of ρ ≥ SR (return autocorrelation at least the Sharpe ratio, on the period
  of the rule).
- Under regime switching it is positive if the probability of being in the low regime, given a
  stop, exceeds (μ₁ − r_f)/(μ₁ − μ₂). That requires the bad regime's drift to be below cash.
- Empirically (US equity futures and 10-year Treasury futures, 1993–2011), short-horizon stops
  lowered returns, while rules with horizons above about a month added roughly +1.5% a year,
  cut volatility by about 5 points and raised Sharpe by up to a fifth. The exit threshold and
  window mattered more than the re-entry threshold.

What this means for us: a stop adds value only through return persistence (momentum) or through
regimes whose bad state earns less than cash. In an IID market it can only reduce risk, and the
price of that is the premium given up while out. The experiment should reproduce the IID and
regime results before trusting anything else, and question 5 (how much persistence is needed) can
be checked against the ρ ≥ SR condition directly.

**Bailey and López de Prado, stop-outs under serial correlation** (arXiv 1408.1159), and their
optimal-trading-rule work on Ornstein-Uhlenbeck prices. Optimal profit-taking and stop-loss levels
depend on the half-life of mean reversion; under mean reversion a tight stop sells exactly when the
expected return is highest. They warn strongly that searching stop thresholds on historical paths
is a textbook route to overfitting. This is why our thresholds are fixed grids judged on synthetic
paths, never tuned on market history.

## 2. Empirical evidence on stops and trailing stops

- **Clare, Seaton, Smith and Thomas, "Breaking into the blackbox"** (summarised by Alpha Architect;
  S&P 500, 1988–2011). Simple moving-average trend rules are enough. Stop-loss overlays on top of
  a trend rule did not help: breakout stops, trailing stops 3–15% below the 200-day average, and
  stops on the purchase price. Their summary is that "the best stop-loss rule is actually a change
  in the trend signal itself". Monthly signals did as well as daily ones.
- **Dai, Marshall, Nguyen and Visaltanachoti (2019)**, as summarised by CXO Advisory. Trailing stops
  of 1–20% on US stocks, 1926–2016, reduce both returns and volatility. The effect on Sharpe ratios
  is mixed, and the results are before costs.
- **Han, Zhou and Zhu, "Taming momentum crashes"**, and Alpha Architect's replication. A 10% stop on
  the long momentum leg raised the monthly return only from 1.24% to 1.27% in the replication, much
  less than the original paper. Round-trip costs of 300–600 bp a year could erase it. There is a
  clear risk that the threshold was chosen in hindsight.
- **Daniel and Moskowitz, "Momentum crashes"** (NBER w20439). Momentum crashes happen in panic
  rebounds, right after large market falls, when the short side rallies. Dynamic scaling by
  forecast mean and variance roughly doubles the Sharpe ratio. This is a warning for re-entry: the
  biggest gains come in the rebound that a stopped-out trader is not holding.
- **Cederburg, O'Doherty, Wang and Yan** on volatility-managed portfolios. Most of the in-sample gains
  from scaling exposure by inverse volatility disappear out of sample, once the scaling parameter
  has to be estimated in real time. This bears on volatility-adjusted stops and on re-entry after
  "volatility normalisation".

Where the evidence agrees: after costs, stops mostly trade return for lower volatility; any gain
comes from persistence at horizons of a month or more; daily, tight stops lose. Where it
disagrees: the size of the gain for long-horizon rules (Kaminski-Lo find one, Clare et al. find
none over a trend rule), and whether trailing stops improve Sharpe at all.

## 3. Re-entry, hysteresis and optimal stopping

- **Dai, Zhang and Zhu, "Optimal trend following"** (hidden two-regime market, Wonham filter for
  P(bull)). The optimal policy is a pair of thresholds on the filtered probability: buy when
  P(bull) ≥ p_b and sell when P(bull) ≤ p_s, with p_b > p_s. One example at 0.1% cost gives
  0.948 and 0.796. The gap between the two is hysteresis that grows with costs. In 5,000
  simulated paths the rule earned 11.4% against 4.4% for buy-and-hold, and on S&P 500 data
  1972–2011 its Sharpe ratio was 0.217 against 0.128. The thresholds are sensitive to the assumed
  regime parameters.
- **Optimal stopping and quickest detection.** Shiryaev's disorder problem (see Peskir's papers on
  the disorder problem) gives the optimal rule for detecting a change in drift: stop when the
  posterior probability that the change has happened crosses a threshold. That is the Bayesian
  counterpart of CUSUM, and the HMM filter in our experiment is its two-way version, which can
  also signal recovery.
- **Grossman and Zhou (1993), drawdown constraints** (Mathematical Finance 3(3)). A portfolio that
  must keep wealth above α times its running maximum holds risky exposure in proportion to the
  cushion W − αM. This is a principled form of "progressive reduction": exposure falls smoothly as
  the drawdown grows and comes back as wealth recovers. It guarantees the floor only with
  continuous trading. With daily decisions and overnight gaps the floor can be broken.

What this means for us: re-entry is where hysteresis belongs. A band between the exit and the
re-entry levels stops the trader buying and selling around one threshold, and its width should
rise with costs. But the optimum depends on regime parameters nobody knows, which argues for
simple, wide hysteresis rather than fine-tuned levels.

## 4. Detecting a broken strategy

- **Robot Wealth / Sinclair (IBKR Campus, October 2025).** One month of returns cannot tell a dead
  strategy from a live one. At 10% expected return and 20% volatility, a single bad month has a
  p-value of about 0.12, and about 1 dead month in 13 lands in the live strategy's top decile.
  Their suggestion is gradual Bayesian resizing, not on-off switching.
- **Rej, Seager and Bouchaud, "You are in a drawdown. When should you start worrying?"** (arXiv
  1707.01457). For a strategy with Sharpe ratio SR, a 5% probability drawdown lasts about
  2.14·SR⁻² years and is about 1.50·SR⁻¹ volatility units deep. At SR 0.5 there is a 5% chance of a
  drawdown lasting 7 years or more with nothing wrong. Serial correlation makes drawdown rules
  calibrated on IID returns fire too often.
- **Morgan Stanley Private Wealth, "When good managers stumble"**, building on **Philips, Yashchin
  and Stein (2003)**. CUSUM charts on manager alpha are used in practice for decisions to fire a
  manager. The trade-off they describe is ours: firing a manager who would have recovered against
  keeping one whose edge has gone.
- **Giacomini and Rossi, forecast breakdown tests.** Their surprise-loss test compares out-of-sample
  losses with in-sample losses. A breakdown is a significant gap between the two. They
  recommend fixed estimation windows. The idea for us: monitor realised forecast skill against the
  skill the strategy claimed at design time.
- **Adams and MacKay, Bayesian online change-point detection** (arXiv 0710.3742). This tracks the
  posterior over the run length since the last change point, with a constant hazard rate. It gives
  a smooth estimate of the current segment's skill without choosing a window.
- **Harbourfront Quant (blog)** on alpha decay. Decay comes from publication, overfitting or
  structural change in the market. Backtests overstate the design skill, so a monitor that assumes
  the backtest IC will fire too often.
- **The Trigg tracking signal** (statistical process control for forecasts) is a smoothed error
  divided by smoothed absolute error. It is cheap and robust, but it carries the same signal as a
  rolling information coefficient.

Where the evidence agrees: at the skill levels of real trading signals, detection takes years, not
months. False alarms are frequent unless thresholds are set against the strategy's own drawdown
distribution. The cost of a false alarm (skill given up) and the cost of a late alarm (losses
during the breakdown) have to be compared in money, not in statistical power.

## 5. Implementation difficulties practitioners report

- **Threshold mining.** Every stop paper with a striking result fixes its thresholds after seeing
  the data, and replications shrink the effect (momentum stops, trailing stops).
- **Gaps.** Stops are filled at the next price, not at the stop. Overnight gaps and crashes make
  realised losses larger than the threshold, which removes much of the protection exactly when it
  is wanted.
- **Re-entry is usually ignored.** Most studies specify the exit and re-enter mechanically, often
  at the next signal. The cost of being out during the rebound is then invisible.
- **Costs and churn.** Tight stops around a noisy price trade repeatedly at one level. That is the
  case for hysteresis or a cooldown.
- **Misspecified monitors.** Detectors that assume the backtest skill, or IID returns, give false
  alarms. Detectors that are made conservative to avoid this react years late.

## 6. Methods chosen for the experiment, and why

| Method | In? | Reason |
|---|---|---|
| Fixed, trailing and volatility-scaled stops | yes | Requested; the main practitioner rules; Kaminski-Lo theory applies directly |
| Time exit, trend exit (SMA 50 and 200) | yes | The Clare et al. result ("the stop is the trend signal") must be tested against stops |
| Progressive reduction by drawdown | yes | Partial liquidation; the smooth alternative to an on-off stop |
| Grossman-Zhou drawdown control | yes | A principled progressive rule with a stated floor; its floor breaks with gaps |
| Smaller initial position (constant exposure) | yes, as benchmark | Separates timing value from simply holding less |
| Re-entry: immediate, cooldown, recovery, hysteresis, trend, volatility normalisation, gradual rebuild | yes | Requested; lets us split the effect of the exit rule from that of the re-entry rule |
| Wonham-filter trend thresholds | no, noted | Optimal only for a known two-regime model. Our regime environments already show whether a filter-type rule (the SMA filter) earns the regime premium. A filter tuned to the true parameters would be an oracle |
| CUSUM, rolling skill, Bayesian slope, BOCPD, two-state HMM, strategy drawdown rule | yes | Each represents a family (sequential test, window test, Bayesian, change point, regime filter, practitioner P&L rule) |
| Giacomini-Rossi surprise loss | no, covered | Equivalent here to a rolling skill test against the design skill (the rolling-mean detector) |
| Trigg tracking signal | no, covered | Same information as a rolling skill statistic |
| Bayesian gradual resizing | yes | The practitioner recommendation (Sinclair); answers whether gradual beats on-off |

Two methods outside the brief's list are worth implementing in later work if Experiment 2
supports the idea behind them:

1. **Exposure set by a drawdown budget** (Grossman-Zhou with a gap allowance), replacing stops
   entirely, if progressive reduction beats full liquidation.
2. **Monitoring the trading P&L against the strategy's own drawdown distribution** (Rej-Seager-
   Bouchaud), if detection on forecast skill turns out too slow. It is simpler than BOCPD and
   reads the quantity the owner actually feels.

## Sources

- Kaminski, K. and Lo, A. "When do stop-loss rules stop losses?" dspace.mit.edu/handle/1721.1/114876
- Clare, A., Seaton, J., Smith, P. and Thomas, S. "Breaking into the blackbox: trend following, stop losses and the frequency of trading" (summary at alphaarchitect.com)
- Dai, Marshall, Nguyen and Visaltanachoti (2019), trailing stops on US stocks (summary at cxoadvisory.com)
- Han, Y., Zhou, G. and Zhu, Y. "Taming momentum crashes: a simple stop-loss strategy"; Alpha Architect replication
- Daniel, K. and Moskowitz, T. "Momentum crashes", NBER w20439
- Cederburg, S., O'Doherty, M., Wang, F. and Yan, X. "On the performance of volatility-managed portfolios"
- Bailey, D. and López de Prado, M. "Stop-outs under serial correlation and the triple penance rule", arXiv 1408.1159
- Dai, M., Zhang, Q. and Zhu, Q. "Optimal trend following trading rules"
- Grossman, S. and Zhou, Z. "Optimal investment strategies for controlling drawdowns", Mathematical Finance 3(3), 1993
- Peskir, G. papers on the Shiryaev disorder problem
- Sinclair (Robot Wealth), IBKR Campus, October 2025, on detecting a dead strategy
- Rej, A., Seager, P. and Bouchaud, J.-P. "You are in a drawdown. When should you start worrying?", arXiv 1707.01457
- Morgan Stanley Private Wealth Management, "When good managers stumble"; Philips, Yashchin and Stein (2003) on CUSUM for manager monitoring
- Giacomini, R. and Rossi, B. "Detecting and predicting forecast breakdowns"
- Adams, R. and MacKay, D. "Bayesian online changepoint detection", arXiv 0710.3742
- Harbourfront Quant, on alpha decay
- Tracking signal (Trigg), statistical process control for forecasts
