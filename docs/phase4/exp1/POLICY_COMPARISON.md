# Experiment 1 — Policy comparison

One table per policy family from the brief (§6, families A–J): what was tested, what it
did, and why it was kept or dropped. Exploration numbers are 300-path cells (seed 20261227);
confirmation numbers are the frozen 4,000-path cells (seed 20261228). All results are
synthetic. Base market: ten assets, 6.6-session signal half-life (AR 0.9), forecast noise
1.5 times the signal, capped linear target at 70% gross, next-open execution.

## 1. Summary

| Family | Rule | Verdict | Main reason |
|---|---|---|---|
| A | Immediate adjustment (daily, weekly, monthly) | **Weekly is the baseline to beat; monthly wins at high cost; daily loses above ~1 bp** | Calendar frequency is the cheapest and most robust speed control |
| B | Constant partial adjustment | **Not better than calendar rebalancing at equal turnover**; cost-scaled version kept as conditional | Never catches up fully with an old target; collapses in small accounts |
| C | No-trade band, trade to target | **Rejected** | Bands act on drift, which is under 2% of turnover here |
| D | No-trade band, trade to boundary | **Rejected** | Leaves stale positions; forcing exits restores the turnover |
| E | Cost-aware adaptive band | **Rejected** | Inherits the band's stale-position problem; gains come from extra exposure |
| F | Forecast and target smoothing | **Forecast EWMA kept (forecasting layer); target smoothing is partial adjustment or tranching under another name** | Removes noise before the target exists |
| G | Eligibility hysteresis | **Rejected as a standalone rule** | Cuts daily turnover by at most 11% |
| H | Asymmetric buy/sell speeds | **Rejected** | The effect is a change in average exposure, not timing |
| I | Minimum expected trade benefit | **Rejected** | Same drift-to-high-gross problem as bands; worse with true parameters |
| J | Control-theoretic benchmark | **Deferred** | Theory needs quadratic costs and a known signal model; see architecture doc §8 |

## 2. Family A — immediate adjustment

Confirmation, log growth (C1 5 bp / C2 20 bp): daily 3.06 / −26.25; weekly 8.96 / 2.73;
monthly 6.43 / 4.82. Exploration speed surface: at 0 bp daily wins in every half-life; at
5 bp weekly wins at half-lives 5 and 20 and monthly at 60 and 120; at 20 bp monthly wins at
every half-life from 5 up. Timing luck is controlled by giving each path its own rebalance offset (path p trades on
offset p mod 5 or p mod 21), so reported means average over offsets; the spread between
offsets was not reported separately.

## 3. Family B — partial adjustment

At equal turnover discrete lower-frequency rebalancing slightly beats exponential partial
adjustment (base 20 bp: monthly 4.77% at 10.8× turnover against partial 0.05 4.18% at 9.2×).
Partial 0.2 at weekly-like turnover (35×) lost 0.6 pp at 5 bp and was equivalent at 20 bp.
The **cost-scaled** rule (α = clip(0.2·√(5 bp / ĉ), 0.02, 1) with ĉ the policy's own cost
estimate, so α is 1 at zero cost, 0.2 at 5 bp and 0.1 at 20 bp; the square-root shape and
the 0.2 anchor were fixed before confirmation) gained +1.96 pp at 20 bp and is a usable
conditional rule, because cost is known at decision time.

Failure: with whole shares and a $1 minimum fee a partial step is often less than one share
or costs more than it is worth. Partial 0.2 fell to −11.7% a year in the $10,000 account (C9).
Any partial rule needs a minimum trade size.

## 4. Families C, D, E — bands

Bands to target barely change daily turnover (195× → 185× at a 5 pp band). Bands to the
boundary cut it to 85× but leave residual positions in names whose target became zero; gross
drifts to 0.85 against a 0.70 target. With a forced exit at zero target (the confirmed
variant) gross falls to 0.57 and turnover returns to 125×. Confirmed result: −3.58 pp (5 bp)
and −16.14 pp (20 bp) against weekly; −2.41 and −15.84 pp against weekly at the same average
gross. Cost-aware bands (E: half-width c·(ĉ·V/σ²)^(1/3), with V the variance rate of the gap from target moves and drift; the small-cost asymptotics of Whalley–Wilmott and Rogers) behaved the same way.

Why the textbook result does not transfer: no-trade regions are optimal when the target is
fixed or slow and positions drift away from it. Here the target itself moves with a noisy,
short-lived forecast; 98% of turnover is target movement (`TURNOVER_DECOMPOSITION.md`). A band
cannot tell a real target change from a noisy one.

Where bands would help: a slow strategic allocation with price drift as the main source of
deviation, such as a fixed-weight ETF portfolio. That case is outside this experiment.

## 5. Family F — smoothing

| Rule | Layer | Result |
|---|---|---|
| Target EWMA | position | Algebraically partial adjustment without drift; not a separate finding |
| Target moving average of 5 (tranching) | position | ≈ weekly rebalancing (8.58% vs 8.55% at 5 bp) |
| Forecast EWMA 5 / 10 | forecasting | +3.4 to +4.4 pp at 5 bp, lower turnover; best rule in exploration and confirmation |
| Forecast EWMA 5 + partial 0.5 | forecasting + position | +4.07 / +6.28 pp confirmed |
| Forecast Kalman (estimated) + partial 0.5 | forecasting + position | Worse than plain EWMA 5 + partial (−0.62 / −2.52 pp) |

Forecast smoothing wins because the forecast's error is short-lived (i.i.d. here) while the
signal lasts 6.6 sessions; averaging a few days removes noise faster than it delays the
signal. It fails when errors are persistent (C4: EWMA 10 −0.76 pp vs weekly) and in small
accounts with minimum fees (C9). Because it changes the forecast, it belongs to the
forecasting layer; Experiment 1 reports it but does not count it as a position-management
discovery.

## 6. Family G — eligibility hysteresis

Entry at forecast z > 0.5, exit at z < 0 reduced daily turnover from 195× to 174× and raised
capture slightly, but still lost about 4 pp to weekly at 5 bp. Combined with partial 0.2 it
came within 0.2 pp of weekly. Widening the dead zone delays genuine exits as well as noisy
ones, because a short-lived signal really does change sign often: even a noise-free forecast keeps
29.2× of the 41.6× turnover.

## 7. Family H — asymmetric adjustment

| Rule | Average gross | Log growth (5 bp) |
|---|---:|---:|
| Buy 0.2, sell 1.0 | 0.26 | 3.34% |
| Buy 1.0, sell 0.2 | 1.00 | 7.82% |
| Weekly at gross 0.85 | 0.85 | 9.67% |
| Weekly at gross 1.0 | 1.00 | 10.43% |

Asymmetric speeds change how much the portfolio holds on average. Once exposure is matched,
weekly symmetric rebalancing is better. The hypothesis "sell fast because losses compound"
has no support in a market where the forecast is equally informative in both directions; it
may matter for information-driven exits (stop-loss, thesis invalidation), which are
Experiment 2.

## 8. Family I — minimum expected benefit

The rule trades only if forecast × trade − risk penalty − cost − uncertainty allowance > 0.
With observable estimates it drifted to 0.85–0.88 gross and looked good at 20 bp only because
it stopped trading and held more market. Given the true signal persistence (oracle
diagnostic) it did worse (3.38% vs 5.15% at 5 bp) because it then believed more trades were
worth making. A benefit rule depends on a calibrated expected-return scale, which a z-score
forecast does not have.

## 9. Family J — deferred

A Gârleanu–Pedersen style controller needs quadratic costs and a known linear signal model.
Our costs are proportional, the signal enters through a nonlinear capped-linear sizing rule,
and the forecast's persistence is estimated with error (the Kalman results show what that
costs). Implementing it would mainly test our parameter estimates. The cheaper finding is
already available: aiming at a smoothed forecast and trading partially (EWMA 5 + partial 0.5)
is the practical version of "aim in front of the target and trade a fraction of the gap".

## 10. Candidates carried to confirmation and why

Daily (shows the cost of following too closely), weekly (baseline, Phase 3 behaviour),
monthly (lower-frequency benchmark), partial 0.2 (simple partial rule), cost-scaled partial
(the only informed adaptive position rule worth testing), band 5 pp to boundary with zero
exit (best band; with its exposure-matched benchmark), and three forecast-smoothing rules
reported as forecasting-layer results. Dropped before confirmation: target smoothing
(duplicate), hysteresis, asymmetric rules, cost-aware bands, benefit rule (reasons above).
The highest exploratory policy (forecast EWMA 5 alone, 12.93%) was not advanced on its own;
EWMA 10 and EWMA 5 + partial 0.5 were chosen as the broader-region versions.
