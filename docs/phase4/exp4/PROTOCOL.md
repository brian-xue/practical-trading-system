# Experiment 4 confirmation protocol (frozen)

Version `exp4-confirm-v1`. Written after exploration (`EXPLORATION_RESULTS.md`) and committed
before any confirmation run. The machine-readable copy is `protocol.json`; it records the SHA-256
of this file, and `scripts/p4e4_confirm.py` refuses to run if either file has changed. Synthetic
data only. Nothing here is fitted to historical data.

## 1. Purpose

Confirm, on fresh random seeds and larger samples, the exploration findings that the final
recommendations rest on. Confirmation tests only the hypotheses listed in section 4. Anything else
run after this protocol is labelled supplementary or post hoc.

## 2. Primary estimand

For a policy X and a benchmark B run on the same market paths with the same external cash flows,
the same execution model and the same evaluation date:

    Δ = E[ ln((W_X + F) / (W_B + F)) ]

- W is terminal household liquidation wealth: cash in the account plus all holdings sold at the
  final close net of spread and commission (`ACCOUNTING_SPEC.md` section 3). It includes cash
  waiting to be invested. External deposits are identical for X and B, so Δ contains no deposit.
- F = 0 in every cell without withdrawals, where W is strictly positive. In scenario D cells
  (uncertain income, rows marked "D") F = $1,000, one month of base contribution, because an
  account can be drained to zero by withdrawals and an undefined or extreme log ratio on one path
  would dominate the mean. The share of drained paths (W below 1% of contributions) is reported
  beside every such result.
- Δ is reported in percent of terminal wealth (Δ × 100). The estimator is the mean over P paired
  paths; its standard error is the sample SD over √P.

Why terminal log wealth and not annualised growth: the decisions studied here (when to deploy, how
much cash to keep, how to route contributions) change wealth through a limited window of exposure,
so their effect is a level shift in terminal wealth, not a growth-rate difference that compounds
forever. Log wealth weights proportional gains and losses symmetrically and equals the
certainty-equivalent comparison for an investor with log utility.

## 3. Margin, tests and multiple comparisons

- Economic margin δ = 0.5% of terminal wealth (Δ = ±0.005). Over a 5-year horizon this is the
  wealth effect of about 0.1 percentage point a year of extra cost, roughly the expense-ratio gap
  between a cheap and an ordinary index fund; over 10 years it is 0.05 point a year. It is also
  close to the expected cost of delaying a lump sum by one month at a 5% premium (0.42%,
  `MATH_FOUNDATIONS.md` section 3). A smaller difference would not change a default rule for an
  individual investor. Experiment 3's 0.25 pp a year margin is not reused: that was an annualised
  growth margin for trading rules that run indefinitely; these are bounded deployment decisions.
- Simultaneous intervals: Bonferroni over the m = 18 primary hypotheses, two-sided α = 0.05,
  z = 2.991 (`exp4.z_simultaneous(18)`). Interval = Δ ± z × SE.
- Verdicts, exhaustive and non-overlapping (endpoints as stated):
  - **Better**: lower bound > +δ.
  - **Worse**: upper bound < −δ.
  - **Equivalent**: lower bound ≥ −δ and upper bound ≤ +δ (the whole interval inside the margin,
    endpoints included).
  - **Inconclusive**: anything else. An interval that contains +δ or −δ is Inconclusive even when
    it excludes zero; the report then says on which side of zero it lies. Inconclusive is never
    read as equivalence.
- Calibrated benchmarks (EMG, below): the benchmark's exposure path is estimated on independent
  calibration paths in K = 4 batches; the calibration SE (SD of Δ across the 4 batch benchmarks
  over √4) is added to the path SE in quadrature before the interval is formed.

## 4. Primary hypotheses

Scenario labels follow `TAXONOMY.md`. Environments are those of `exp4.SINGLE_ENVS` and
`exp4.MULTI_ENVS`. Execution unless stated: fractional shares, 3 bp half spread, 2 bp commission,
no minimum fee, next-open execution of close-based decisions, cash at 2% (`cashflow.CFExec()`
defaults; cash rate from the environment). "Prediction" is what exploration suggests; the verdict rule decides, not the prediction.

| ID | Scenario, environment, horizon | X | B | Paths | Prediction |
|---|---|---|---|---|---|
| H1a | A, $100k lump, A1 IID +5%, 5 y | 12-month equal schedule | immediate | 16,000 | Worse |
| H1b | same | 12-month schedule | its exposure-matched glide (EMG) | 16,000 | Equivalent |
| H1c | same | 3-month schedule | immediate | 16,000 | Equivalent |
| H2a | A, $100k, A1, 5 y | wait for 10% below today, no deadline | immediate | 16,000 | Worse |
| H2b | same | wait for 10% below today, buy anyway after 12 months | immediate | 16,000 | Worse |
| H3a | B, $1,000 a month, A1, 10 y | tactical reserve 10% | invest on arrival | 8,000 | Worse |
| H3b | same | tactical reserve 10% | its EMG | 8,000 | Equivalent |
| H3c | B, $1,000 a month, MR2 fast reversion, 10 y | tactical reserve 10% | invest on arrival | 8,000 | Equivalent |
| H4 | B, $1,000 a month, A1, 10 y | tactical reserve 30% | invest on arrival | 8,000 | Worse |
| H5 | C, $50k + $1,000 a month, A1, 10 y | tactical reserve 10% | invest on arrival | 8,000 | Worse |
| H6a | four assets, holdings $120k at target + $1,000 a month, M1, 10 y | contributions only (water-fill), never sell | monthly calendar rebalancing | 4,000 | Equivalent |
| H6b | four assets, holdings $1.2M + $1,000 a month, M1, 10 y | contributions first, sell only outside a 5-point band | monthly calendar rebalancing | 4,000 | Equivalent |
| H7 (D) | B, income with job loss correlated with drawdowns, A1, 10 y | tactical reserve 10% | invest on arrival | 8,000 | Worse |
| H8a | B, $1,000 a month, A7 regimes, 10 y, zero-skill signal (accuracy 0.50) | signal gate | invest on arrival | 8,000 | Equivalent |
| H8b | same, accuracy 0.60, independent errors | signal gate | invest on arrival | 8,000 | Better |
| H8c | same, accuracy 0.55 | signal gate | invest on arrival | 8,000 | Equivalent |
| H8d | B, $1,000 a month, MR1 slow reversion, 10 y, valuation observed with noise 1 SD | valuation gate | invest on arrival | 8,000 | Equivalent |
| H9 | four assets, $250 a month from zero, M1, 5 y, whole shares, $1 minimum fee | contributions to the most underweight asset, never sell | monthly calendar rebalancing | 4,000 | Better or Inconclusive (exploration +0.49, near δ) |

Policy definitions are in `TAXONOMY.md` and `src/pts/portfolio/position/policies4.py`; the exact
constructor for each X and B is in `protocol.json`. In particular:

- Tactical reserve R: holds a cash reserve with target R × account wealth and invests all other
  cash at each close. A third of the reserve is deployed when the price's drawdown from its
  trailing 252-session high first reaches 10%, 20% and 30%; the levels re-arm, and the reserve
  target returns to R × wealth, when the price makes a new 252-session high. The reserve is
  refilled only from new cash (no selling), unused reserve carries forward, there is no deadline,
  and with all levels used the account is fully invested until the re-arm. Scenario C: the
  initial $50k is subject to the same rule (it enters as cash at time 0).
- Signal gate (H8a to H8c): invests all available cash when the 21-session average of the
  synthetic regime signal points to the good regime, otherwise holds it, never longer than 12
  months from when cash first became idle.
- Valuation gate (H8d): the same gate driven by a daily noisy observation of the hidden log
  deviation from fundamental value (noise in units of the deviation's stationary SD), invested
  when the observation says the price is below value.
- EMG: a policy that holds exactly the mean monthly exposure path of X (estimated on independent
  calibration paths) and invests the rest of the account on that glide path. X − EMG is the timing
  part, EMG − B the exposure part (`MATH_FOUNDATIONS.md` section 5).

## 5. Seeds and samples

- Confirmation seeds start at 440000: cell i uses seed 440000 + 100 × i; calibration batches use
  the seeds derived by `exp4.calibrate` (seed × 31 + 1000 + b), disjoint from every exploration
  seed (41xxxx).
- Paths per cell are in the table. Calibration: 8,000 paths per EMG (4 batches of 2,000).
- Power: from exploration standard errors scaled to these sizes, each "Worse" or "Better"
  prediction would reach its verdict with power of at least 90% if the exploration estimate were
  the truth (H1a: true −0.96, SE about 0.08, upper bound about −0.73). Each "Equivalent"
  prediction has an interval half-width of at most 0.12 points. H9 is deliberately included as
  a near-margin case; an Inconclusive verdict there is an informative outcome.

## 6. Secondary measures (reported, not tested)

For every primary cell: P(X trails B), the change in the 5% and 50% quantiles of terminal wealth,
expected-wealth ratio, certainty equivalents at relative risk aversion 3 and 6, maximum drawdown
of the unitised portfolio (time-weighted NAV) and of household wealth, time underwater, TWR, MWR
(with the count of undefined or non-unique IRRs), average exposure, cash interest, transaction
costs, turnover, purchases and sales, realised gains over contributions, and, for H6/H9, tracking
error against the target weights and the maximum weight drift. For H1 and H3 the EMG
decomposition (timing and exposure parts) is reported.

## 7. Decision rules for the recommendations

These rules fix in advance how each verdict is used in `RECOMMENDATION_MEMO.md`.

- **Default deployment (H1a, H1c, H2a, H2b):** if H1a and H2a are Worse, the no-information default
  is to invest available capital on arrival. If H1c is Equivalent, a schedule of up to 3 months is
  an acceptable comfort choice at negligible cost; a 12-month schedule is presented only as a risk
  preference with its cost stated. If H2b is Worse, waiting for a dip with a deadline is not
  recommended either.
- **What a schedule is (H1b, H3b):** if Equivalent, schedules and reserves are described as
  temporary de-risking (lower exposure), not timing. If H1b or H3b is Better or Worse, the memo
  reports a timing effect of that sign and its size.
- **Tactical cash (H3a, H4, H5, H7):** if Worse, a tactical reserve is not recommended without
  validated predictive information, in accumulation (B), mixed capital (C) or with correlated
  income loss (D). H3c Equivalent means even fast mean reversion does not make a 10% reserve pay
  by the margin.
- **Information (H8a to H8d):** H8a Equivalent confirms the zero-skill control. H8b Better and
  H8c Equivalent place the required daily regime accuracy between 55% and 60% for this signal
  design. H8d Equivalent means a valuation estimate with error equal to the deviation's own SD is
  not enough. Conditional deployment is then listed as requiring independently validated
  information of at least that quality.
- **Rebalancing with contributions (H6a, H6b, H9):** H6a/H6b Equivalent means contribution-led
  rebalancing costs nothing in terminal wealth against monthly calendar rebalancing; the
  recommendation then rests on the secondary measures (sales, realised gains, tracking error).
  H9 Better supports routing small contributions to one asset when a minimum fee applies;
  Inconclusive leaves it as a cost-saving option without a confirmed wealth gain.
- No hypothesis is re-run, re-sized or re-specified after its result is seen. Defects found after
  confirmation are fixed, the affected cells re-run in full with the same seeds, and both versions
  reported.

## 8. After confirmation (not confirmatory)

Sensitivity and mechanism studies, labelled supplementary: decomposition of differences into
exposure, cash interest, timing, rebalancing and costs (with the order of steps varied); the
contribution-to-wealth ratio grid for rebalancing; the dip-waiting table at larger samples;
horizon and scenario C sizes; small-account execution grids; scenario D variants (variable pay,
expense shocks, no emergency fund); forecast-quality grid.
