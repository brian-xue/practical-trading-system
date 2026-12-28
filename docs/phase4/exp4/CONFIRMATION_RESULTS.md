# Experiment 4 confirmation results

Protocol `exp4-confirm-v1` (`PROTOCOL.md`, frozen in commit 82ef882 before any confirmation run).
Synthetic data only. Machine-readable results: `results_v2/confirm.json` (merged) and
`results_v2/confirm_parts/H*.json` (one file per hypothesis), produced by
`uv run python scripts/p4e4_confirm.py` from the repository root. The script checks the SHA-256 of
`PROTOCOL.md` and `protocol.json` before it runs.

**Revision v2 (correction round, see `CORRECTIONS_V2.md`).** Three defects were fixed after the
first confirmation run and every hypothesis was re-run with the same seeds, as `PROTOCOL.md`
section 7 requires. 15 hypotheses are bit-identical. H1b, H3b and H8d changed in value; no
verdict changed. The v1 values are kept in `results/` and shown beside the v2 values below. The
main change: the exposure-matched glide used by H1b and H3b was one month behind the policy, and
the small positive "timing" part it produced (+0.25 to +0.28) was that lag, not an effect of the
schedule.

**17 of 18 verdicts match the exploration prediction.** The exception is H9, which the protocol
predicted as "Better or Inconclusive" and which came out Equivalent: a small, precisely measured
gain that stays inside the 0.5% margin.

## 1. How to read the table

- Δ: mean paired ln(W_X / W_B) of terminal household liquidation wealth (cash included), in
  percent. F = $1,000 inside the log for H7 only (scenario D), as the protocol fixes.
- Interval: Δ ± 2.991 × SE, simultaneous over the 18 hypotheses (Bonferroni, two-sided 5%). For
  the EMG benchmarks (H1b, H3b) the calibration SE from 4 independent batches is added in
  quadrature; it was at most 0.002 points. The glide is calibrated to the policy's risky share
  at the open after each month's fills (v2; v1 used the share before the fills).
- Verdict rule (margin δ = 0.5%): Better if the lower bound > +0.5; Worse if the upper bound
  < −0.5; Equivalent if the whole interval lies in [−0.5, +0.5]; otherwise Inconclusive.
- "Excludes 0" marks Equivalent results whose interval does not contain zero: the effect is real
  in this model but smaller than the margin. That is not the same as "no effect".

## 2. Verdicts

| ID | Comparison (X vs B) | Δ (%) | Simultaneous 95% interval | Verdict | Predicted | Note |
|---|---|---|---|---|---|---|
| H1a | $100k, 12-month schedule vs invest now (A1, 5 y) | −1.248 | [−1.478, −1.018] | Worse | Worse | |
| H1b | 12-month schedule vs its exposure-matched glide | +0.003 | [−0.002, +0.008] | Equivalent | Equivalent | v1 +0.275 [+0.240, +0.311] |
| H1c | 3-month schedule vs invest now | −0.192 | [−0.284, −0.100] | Equivalent | Equivalent | excludes 0 |
| H2a | wait for 10% below today, no deadline, vs invest now | −8.272 | [−9.056, −7.489] | Worse | Worse | |
| H2b | wait for 10% below today, buy after 12 months anyway | −2.415 | [−2.797, −2.034] | Worse | Worse | |
| H3a | $1k/month, 10% tactical reserve vs invest on arrival (A1, 10 y) | −0.874 | [−0.953, −0.795] | Worse | Worse | |
| H3b | 10% reserve vs its exposure-matched glide | +0.011 | [−0.023, +0.045] | Equivalent | Equivalent | v1 +0.254 [+0.220, +0.289] |
| H3c | 10% reserve vs invest on arrival, fast reversion (MR2) | +0.295 | [+0.240, +0.349] | Equivalent | Equivalent | excludes 0 |
| H4 | 30% reserve vs invest on arrival (A1) | −2.196 | [−2.394, −1.998] | Worse | Worse | |
| H5 | $50k + $1k/month, 10% reserve vs invest on arrival | −0.903 | [−0.988, −0.818] | Worse | Worse | |
| H6a | 4 assets, $120k + $1k/month: contributions only vs monthly rebalance | +0.136 | [+0.040, +0.232] | Equivalent | Equivalent | excludes 0 |
| H6b | 4 assets, $1.2M + $1k/month: contributions first + 5-point band vs monthly | +0.131 | [+0.059, +0.203] | Equivalent | Equivalent | excludes 0 |
| H7 | job loss correlated with drawdowns: 10% reserve vs invest on arrival | −0.762 | [−0.840, −0.684] | Worse | Worse | |
| H8a | regimes, zero-skill signal gate vs invest on arrival | −0.022 | [−0.038, −0.007] | Equivalent | Equivalent | excludes 0 |
| H8b | regime signal accuracy 0.60 | +0.681 | [+0.640, +0.722] | Better | Better | |
| H8c | regime signal accuracy 0.55 | +0.284 | [+0.262, +0.305] | Equivalent | Equivalent | excludes 0 |
| H8d | slow reversion, value estimate with noise of 1 deviation SD | +0.166 | [+0.157, +0.176] | Equivalent | Equivalent | excludes 0; v1 +0.166 (noise scale now ex ante) |
| H9 | 4 assets, $250/month, whole shares, $1 fee: most-underweight vs monthly | +0.455 | [+0.435, +0.475] | Equivalent | Better or Inconclusive | contradiction, see section 5 |

No path was drained in H7 (share of paths with wealth below 1% of contributions: 0 for both
policies), so the F = $1,000 floor did not affect any path's ranking. No IRR was undefined or
non-unique in any cell, and no hypothesis has withdrawals, so the v2 fixes to withdrawals, TWR
and MWR (`CORRECTIONS_V2.md` sections 2 and 3) change nothing here.

## 3. Secondary measures (reported, not tested)

All rows: X minus B unless a pair is shown as X / B.

| ID | P(X trails B) | Δ 5% quantile (% of contributions) | Δ CE, RRA 3 / 6 (log %) | Mean exposure X / B | Δ cash interest (% of contr.) | Δ max drawdown of NAV (points) |
|---|---|---|---|---|---|---|
| H1a | 0.556 | +2.02 | +0.62 / +3.26 | 0.909 / 1.000 | +0.92 | −1.45 |
| H1c | 0.525 | +0.28 | +0.23 / +0.99 | 0.983 / 1.000 | +0.17 | −0.26 |
| H2a | 0.353 | +8.97 | −0.32 / +9.31 | 0.508 / 1.000 | +5.14 | −13.65 |
| H2b | 0.473 | +1.61 | −0.25 / +1.87 | 0.854 / 1.000 | +1.47 | −1.73 |
| H3a | 0.583 | +1.45 | +0.32 / +1.27 | 0.942 / 0.998 | +0.73 | −1.76 |
| H3c | 0.376 | +1.71 | +0.97 / +1.58 | 0.952 / 0.998 | +0.59 | −1.65 |
| H4 | 0.581 | +3.20 | +0.62 / +3.02 | 0.852 / 0.998 | +1.76 | −4.76 |
| H5 | 0.587 | +1.51 | +0.57 / +1.70 | 0.948 / 1.000 | +0.93 | −1.66 |
| H7 | 0.566 | +1.58 | +0.39 / +1.34 | 0.942 / 0.998 | +0.72 | −1.78 |
| H8a | 0.544 | +0.16 | +0.18 / +0.76 | 0.983 / 0.998 | +0.06 | −0.48 |
| H8b | 0.275 | +1.24 | +1.34 / +2.79 | 0.977 / 0.998 | +0.09 | −1.63 |
| H8c | 0.342 | +0.46 | +0.58 / +1.15 | 0.984 / 0.998 | +0.05 | −0.89 |
| H8d | 0.229 | +0.35 | +0.19 / +0.21 | 0.992 / 0.998 | +0.03 | −0.33 |

Read the certainty equivalents with care: at relative risk aversion 6 every policy that holds
less stock looks better, because for that investor 100% stock is too much risk in A1 (the
Merton share at RRA 6 is 0.05 / (6 × 0.18²) ≈ 26%). That says the investor's strategic exposure
is wrong, not that the schedule or reserve is a good tool. An investor with that much risk
aversion should hold a lower fixed allocation; `MATH_FOUNDATIONS.md` section 5 shows that a
fixed lower allocation dominates a temporary one in expected utility under IID returns.

**Lump sum against the 12-month schedule (H1a), in more detail.** Lump sum ended richer on 55.6%
of 16,000 paths. Mean terminal wealth was 1.412 × contributions against 1.381; the 5% quantile
0.678 against 0.698; the worst 1% of paired outcomes was a 23% (log) regret for lump sum. The
schedule's mean exposure over the 5 years was 0.909.

**Rebalancing with contributions (H6a, H6b, H9).**

| ID | Sold / capital X / B | Realised gains / capital X / B | Trading costs, bp of capital X / B | Tracking error to target X / B | Max weight drift X / B |
|---|---|---|---|---|---|
| H6a | 0 / 1.07 | 0 / 0.193 | 2.7 / 14.5 | 0.54% / 0.13% | 7.6 / 2.9 points |
| H6b | 0.33 / 1.65 | 0.117 / 0.287 | 4.2 / 18.8 | 0.45% / 0.13% | |
| H9 | 0 / 0.02 | 0 / 0.003 | 47.8 / 83.6 | 0.62% / 0.66% | |

"Capital" is the starting holdings plus every later deposit over the horizon (H6a, 10 years:
$120,000 + $120,000; H6b, 10 years: $1,200,000 + $120,000; H9, 5 years: $0 + $15,000). The
starting holdings are at the target mix, so all drift comes from returns. Sold, realised gain
and costs are totals over the horizon. The engine counts the starting holdings as a deposit at
time zero, which is why the result files call this denominator "contributions".

In H9 the monthly-rebalance benchmark held 6.1% of the account in cash on average (whole shares,
four $62.50 purchases a month) against 1.7% for the most-underweight rule; its mean exposure was
0.939 against 0.983.

## 4. Decisions under the frozen rules (`PROTOCOL.md` section 7)

- **Default deployment.** H1a and H2a are Worse, so the no-information default is to invest
  available capital on arrival. H1c is Equivalent, so a schedule of up to 3 months is an
  acceptable comfort choice at negligible cost (−0.19%, within the margin). A 12-month schedule is
  a risk preference that costs about 1.2 log points of terminal wealth after 5 years in A1 (about 2.2% of mean wealth). H2b is Worse:
  waiting for a dip with a deadline is not recommended either.
- **What a schedule is.** H1b and H3b are Equivalent: schedules and reserves are temporary
  de-risking. After the v2 correction both intervals contain zero (+0.003 and +0.011), so there
  is no measurable timing part at all. In H1b the schedule's whole −1.18 against investing now
  is the exposure it does not hold (glide against invest now: −1.18).
- **Tactical cash.** H3a, H4, H5 and H7 are Worse: a tactical reserve is not recommended without
  validated predictive information, in accumulation, with mixed capital, or with job loss that
  arrives in downturns. H3c is Equivalent: even fast mean reversion did not make a 10% reserve pay
  by the margin (+0.30).
- **Information.** H8a Equivalent confirms the zero-skill control (−0.02). H8b Better (+0.68) and
  H8c Equivalent (+0.28) place the required daily regime accuracy between 55% and 60% for this
  signal design. That design has very persistent regimes, and its errors are independent, so
  the policy's 21-session smoothing turns 60% daily accuracy into 86% accuracy on the current
  regime (55% into 71%, below the 72% of always guessing "bull"); `CORRECTIONS_V2.md` section 6.
  The 60% figure is an input of this synthetic model, not a general threshold for real
  forecasts. H8d Equivalent (+0.17) means a valuation estimate whose error equals the
  deviation's own SD is not enough. Conditional deployment is listed as requiring independently
  validated information of at least that quality.
- **Rebalancing with contributions.** H6a and H6b are Equivalent: contribution-led rebalancing
  costs nothing in terminal wealth against monthly calendar rebalancing (both intervals are
  slightly positive). The recommendation rests on the secondary measures: no sales (H6a) or a
  fifth of the sales, about 80% less (H6b), no realised gain (H6a) or about 60% less (H6b), and
  about 80% lower trading cost, against a tracking error of 0.45 to 0.54% instead of 0.13%.
  Matched controls (`CORRECTIONS_V2.md` section 5) show that the savings come from the selling
  rule (never sell, or sell only outside a 5-point band); sending new cash to the most
  underweight asset is what keeps tracking error down (1.20% to 0.54% with no selling at
  $120k), and it adds little to the savings (4.6 to 4.2 bp at $1.2M).
- **H9.** The frozen rules covered Better and Inconclusive but not Equivalent. Applying their
  intent: the gain is confirmed positive (+0.46%, interval [+0.44, +0.48]) and confirmed smaller
  than the margin. Routing small contributions to the most underweight asset is therefore a
  cost-saving option with a real but small wealth gain in this setting, not a confirmed gain by
  the margin. This reading was written after the result was seen and is labelled as such.

## 5. Results that differ from the expectations

1. **H9 (Equivalent instead of Better or Inconclusive).** Exploration gave +0.49 with SE 0.01;
   confirmation gave +0.455 with SE 0.007. The interval is narrow enough to sit entirely inside
   the margin. Exploration's point estimate was close to 0.5 and the protocol said so; the
   confirmation sample was large enough to resolve it. Most of the gain is the 4.4 points of
   extra exposure (the benchmark's whole-share residual cash) and 36 bp of saved costs, which is
   an execution and cash-management gain, not a rebalancing-method gain.
2. **Retracted in v2: "the non-exposure part of a schedule is positive, not zero (H1b, H3b)".**
   v1 measured +0.25 to +0.28 and explained it as a mild momentum tilt. Both were wrong: the
   glide was one month behind the policy, so it held less stock when prices rose (a gain for the
   policy in A1) and less when they fell (a loss for the policy in A2, A3, T2 and C2). With the
   glide aligned, H1b is +0.003 and H3b +0.011, both intervals containing zero, as the
   literature review expected under IID returns. The exposure part of H1b is −1.18, not −1.46.
3. **Lump sum wins 55.6% of the time, not about two-thirds.** The published two-thirds figure
   comes from historical 60/40 portfolios with a higher Sharpe ratio over the deployment window
   than A1's 0.28. The win rate is a weak statistic: it depends on the assumed Sharpe ratio and
   says nothing about the size of wins and losses. The expected-wealth cost is the robust number.
4. **Small Equivalent effects excluding zero.** H1c, H3c, H6a, H6b, H8a, H8c and H8d are all
   Equivalent with intervals that exclude zero. With 4,000 to 16,000 paths the confirmation
   resolves effects of 0.02 to 0.3 points. These are real differences in this model and are
   reported with their sign; the protocol's margin says they are too small to change a default
   rule.

## 6. Margin sensitivity (supplementary, `results_v2/mech_margin.json`)

The verdicts were re-read at other margins and without the multiple-comparison adjustment. This
is a check on how much the conclusions depend on the chosen δ; it does not replace the frozen
verdicts.

| Change | Verdicts that move |
|---|---|
| δ = 0.25% | H1c and H3c become Inconclusive; H8c and H9 become Better (v1 also listed H1b and H3b as Inconclusive; with their corrected values near zero they stay Equivalent) |
| δ = 1% | H3a, H5, H7 and H8b become Equivalent |
| δ = 0.5%, unadjusted z = 1.96 | none |

So the conclusions that rest on a "Worse" verdict for a 10% reserve (H3a, H5, H7) depend on the
margin being no larger than about 0.75%; the 30% reserve (H4), dip waiting (H2a, H2b) and the
12-month schedule (H1a) stay Worse at every margin tried. The regime-signal threshold moves with
the margin: at 0.25% an accuracy of 0.55 is enough, at 1% even 0.60 is not.
