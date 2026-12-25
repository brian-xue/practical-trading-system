# Phase 4 — Experiment 1 final report: cost-aware dynamic position management

Branch `research/phase4-dynamic-trading`. Protocol frozen in commit 452e5a4 before
confirmation. All evidence is synthetic; there is no historical evidence in this experiment.

**Status (2026-12-25): closed.** Three simulator correction rounds followed this report
(`CORRECTIONS_BUGFIX_2026-12-25.md`, `CORRECTIONS_V12_2026-12-25.md`,
`CORRECTIONS_V13_2026-12-25.md`). No confirmed conclusion changed; the only narrowed statement
is the exploratory $1,000-account claim (now a minimum-fee effect). The numbers below are the
frozen v1 results; corrected reruns are in `results/v1_1_bugfix/` and `results/v1_2/`.

Evidence labels used below: **[theory]** analytical results or literature; **[demo]**
constructed demonstrations; **[explore]** exploratory simulations (300 paths per cell, many
policies, chosen after looking); **[confirm]** the frozen confirmation (4,000 paired paths per
cell, fixed candidates and tests); **[history]** none in this round.

## 1. Question and answer in one paragraph

Can deciding *how* to move toward a target portfolio improve net wealth growth without new
predictive information? In this simulated market, only a little, and only through costs.
Weekly full rebalancing to the Phase 3 target was already a good position-management rule at
5 bp. Above roughly 13 bp, rebalancing monthly (or moving a cost-scaled fraction of the gap)
added about 2 pp a year by trading less [confirm]. No-trade bands, asymmetric speeds,
hysteresis and benefit thresholds did not help [explore, confirm]. The large gain, 3.4 to
6.3 pp a year, came from smoothing the *forecast* before building the target [confirm], which
is a forecasting-layer change and depends on forecast errors being short-lived. The most
costly failure, a signal that stops working, is not addressed by any adjustment-speed rule.

## 2. Answers to the brief's twelve questions (§20)

### 1. What was implemented and independently validated?

- **Corrections to the first-round demonstrations (brief §3):** grid capacity diagnostics
  separated into six measures (the reviewer's 13.13% / 0.78695 / 11.91% reproduce); the band
  claim corrected to "lower in 21 of 24 configurations"; same-close demos labelled
  theoretical; the stop benchmark now pays the same costs; strict JSON writer and checker
  for every Phase 4 output. Seven frozen Phase 3 JSON files still contain NaN and were left
  untouched (owner decision). Details: `EXECUTION_AND_ACCOUNTING_AUDIT.md` §1.
- **Phase 4.0 closed-loop framework** (`src/pts/portfolio/position/`): decision at close t,
  orders sized from decision-time quantities, fills at the next open, drift observed before
  each decision, mandatory risk reductions separated from discretionary trades, whole shares
  and minimum fees, no spending of unavailable proceeds. A transparent reference path and a
  vectorised path agree to 1e-12. In Phase 3 mode it reproduces Phase 3's `execute_fast`
  path by path (41.51× turnover against Phase 3's 41.67×, the gap being path sampling).
  `CLOSED_LOOP_ARCHITECTURE.md`.
- **Policies A–I** behind one interface; J deferred with reasons.
- **Reviewer reproduction (§13):** all six reviewer numbers reproduced to the second decimal
  (table in §3 below).
- **Tests:** position-management, simulator and demo tests plus strict-JSON validation; full
  suite result in `README.md`.
- **Targeted literature review:** 12 practitioner entries across eight independent sources (most read directly, secondary ones labelled), academic results
  separated by quadratic versus proportional costs (`TARGETED_LITERATURE_REVIEW.md`).

### 2. What actually caused the previous high turnover?

Of Phase 3's 41.6× a year [explore]:

- **Target movement is 98% of it; price drift under 2%** (exact accounting split).
- **Where the trades land (accounting split):** 29.3× (about 70%) comes from names entering
  and leaving the eligible set, because the eligibility rule (forecast > 0) sits where the
  forecast crosses zero most often; 12.2× (about 30%) from weight changes among names held.
- **What noise causes (separate ablation):** with a noise-free forecast turnover falls to
  29.2×, about 30% lower, and predictable capture nearly doubles.
- These are two different splits. The similar shares are a coincidence, and some of the
  crossings are themselves caused by noise, so crossings are not "signal turnover".
- Caps, gross changes and whole-share rounding are minor.

So most unnecessary trading enters *before* the target exists, which is why execution-side
controls (bands, drift rules) had little to work on. `TURNOVER_DECOMPOSITION.md`.

### 3. Which dynamic trading policies worked?

| Policy | Where it helped | Size [confirm] | Class |
|---|---|---|---|
| Monthly full rebalancing | costs above ~13 bp; slow signals | +2.09 pp at 20 bp; +4.91 pp with a 60-session signal | D conditional on cost (observable) |
| Cost-scaled partial adjustment | costs above ~8.5 bp | +1.96 pp at 20 bp | D conditional on cost |
| Weekly full rebalancing (baseline) | costs ~2–10 bp, small accounts | best pure position rule at 5 bp and in the $10,000 account | baseline |
| Forecast EWMA (5 or 10 sessions), with or without partial 0.5 | base market, both costs | +3.4 to +6.3 pp | A, but forecasting layer |

### 4. Which policies failed, and why?

- **Daily full adjustment:** −5.9 pp at 5 bp, −29 pp at 20 bp; it follows noise.
- **No-trade bands (C, D, E):** bands act on drift, which is under 2% of turnover. To-boundary
  bands leave stale positions (gross drifts to 0.85); forcing exits brings turnover back to
  125×. Confirmed −3.6 / −16.1 pp; still −2.4 / −15.8 pp against weekly at matched exposure.
- **Partial adjustment at a fixed speed:** never catches up with an old target; at equal
  turnover it loses slightly to calendar rebalancing; collapses with minimum fees (−19 pp in
  C9).
- **Hysteresis:** cuts turnover at most 11%; delays real exits too.
- **Asymmetric speeds:** they change average exposure (0.26 or 1.00 gross); after matching
  exposure they lose.
- **Minimum-benefit rule:** needs a calibrated expected-return scale; drifts to high gross;
  worse when given the true signal persistence.
- **Kalman smoothing with estimated parameters:** worse than a fixed EWMA (−0.6 / −2.5 pp).

### 5. How much net economic value came from reduced costs?

For the pure position rules, all of it [confirm]. Every slower rule gave up gross return and
won only when costs saved exceeded it. At 20 bp: monthly saved 6.2 pp of costs and gave up
4.1 pp of gross return (net +2.1); cost-scaled partial saved 4.7 and gave up 2.9 (net +1.8).
At 5 bp the same rules saved too little (monthly +1.5 saved, −4.1 gross). For forecast
smoothing about 80% of the gain at 5 bp, and about half at 20 bp, was higher gross capture
rather than cost savings. `ECONOMIC_ATTRIBUTION.md`.

### 6. How much predictive information was lost through slower adjustment?

Gross predictable capture kept, relative to weekly [confirm]: partial 0.2 kept 87%,
cost-scaled partial at 20 bp 65%, monthly 52% with the base 6.6-session signal but 91% with a
60-session signal. The information lost by waiting is set by how much the signal decays
during the wait. Forecast smoothing kept 132–140% of weekly's capture: it gained
information by removing noise.

### 7. Which conclusions survive realistic execution delays?

All of them. The formal timeline (decide at close, fill at next open) changes Phase 3's
headline by under 0.01 pp in a market without an overnight move; with 30–50% of the move
overnight, full and partial rules lose 0.2–0.5 pp and the ordering is unchanged [explore,
reviewer reproduction]. A one-session stale forecast (C3) costs 0.4–1.1 pp for every rule and
changes no classification except partial 0.2 moving from "inferior" to "no robust
improvement" [confirm]. The one-day lag in the reviewer's single-asset test costs about
1.1 pp for full adjustment and 0.8 pp for partial 0.2 at both cost levels.

### 8. Does dynamic management change the Phase 3 allocation ranking?

No [confirm]. Capped linear beat equal-eligible weight under weekly, monthly and smoothed
management at 5 bp and 20 bp (+0.6 to +2.8 pp, SE 0.04). Top-3 selection and capped linear
were within 0.2–0.8 pp and changed places with cost; that order was not a pre-registered test
and no ordering is claimed. Better position management raised every target's result without
reordering capped linear and equal weight. No Phase 3 correction is needed.

### 9. How sensitive are the conclusions to forecast quality and market regime?

- **Cost level** decides the best speed (break-evens: daily worse than weekly above ~1 bp;
  monthly better above ~13 bp).
- **Signal persistence** shifts it: monthly beats weekly above 13 bp at half-life 5 but above
  2 bp at half-life 60.
- **Forecast strength** pushes the optimal speed faster: with a strong signal weekly beats
  monthly by 6 pp at 5 bp; with a weak one they tie.
- **Forecast-error persistence** decides whether smoothing helps at all (C4: the gain
  disappears).
- **Account size and fee structure** can reverse the ranking (C9).
- **Volatility level, clustering, jumps, duplicates, stress costs** did not change the ordering.
- **Signal breakdown and inversion** produce the largest losses; slow rules lose least only
  because they trade least.

### 10. What remains uncertain?

1. Whether real forecasts have short-lived errors (smoothing helps) or persistent ones
   (it does not). This is the single most important unknown, and it can be measured on
   historical forecasts without fitting thresholds.
2. Real cost structure: spreads, impact, stress widening, settlement timing.
3. Whether a skill monitor can detect signal breakdown early enough to pay for its false
   alarms.
4. Whether bands help in slow strategic allocations, which were not tested.
5. Simulator dependence: one-factor market, linear costs, ten assets, no overnight move in the
   base environment.

### 11. Which policies deserve future historical or forward validation?

- **Frequency selection by cost** (weekly at low cost, monthly at high cost): cheap to
  validate, low risk, robust in every cell.
- **Forecast smoothing** — first as a measurement of forecast-error persistence on real
  forecasts, then as a forecasting-layer change if errors prove short-lived.
- **Minimum trade size for small accounts**: needed before any real deployment.
- Not recommended for validation: bands on signal-driven targets, asymmetric speeds,
  hysteresis, the benefit rule, Kalman smoothing with estimated parameters.

### 12. What should be carried into Experiment 2?

- The closed-loop runner and its state interface (cost basis, holding duration and peaks are
  already in the state design).
- The signal-breakdown and inversion environments (C6, C7) as primary test cells.
- A portfolio-level forecast-skill monitor as a candidate exit rule beside single-position
  stops.
- Weekly rebalancing on the capped linear target as the default execution baseline, and
  monthly as the high-cost baseline.
- The rule that information-driven exits must be compared with exposure-matched benchmarks
  that pay the same costs.

## 3. Reviewer sensitivity test (§13), reproduced

Single asset, 2,000 paths, 10 years, half-life 5, σ 20%, daily R² 0.5%, log growth %:

| Setup | Cost | Full | α 0.2 | Reviewer |
|---|---:|---:|---:|---|
| Original | 5 bp | 6.96 | 5.30 | 6.96 / 5.30 |
| Weight drift | 5 bp | 6.96 | 5.31 | 6.96 / 5.31 |
| Drift + one-day lag | 5 bp | 5.89 | 4.55 | 5.89 / 4.55 |
| Formal next open, no overnight move | 5 bp | 6.96 | 5.31 | — |
| Formal next open, 30% overnight | 5 bp | 6.65 | 5.09 | — |
| Formal next open, 50% overnight | 5 bp | 6.43 | 4.94 | — |
| Original | 20 bp | 0.84 | 3.29 | 0.84 / 3.29 |
| Weight drift | 20 bp | 0.84 | 3.29 | 0.84 / 3.29 |
| Drift + one-day lag | 20 bp | −0.23 | 2.54 | −0.23 / 2.54 |
| Formal next open, no overnight move | 20 bp | 0.84 | 3.29 | — |
| Formal next open, 30% overnight | 20 bp | 0.53 | 3.07 | — |
| Formal next open, 50% overnight | 20 bp | 0.31 | 2.92 | — |

Weight drift changes nothing in a one-asset problem whose target is recomputed daily. A
one-day lag is the expensive assumption: it treats the signal as a full day late. Under the
formal timeline the forecast is current at the decision and only the overnight part of the
next day's move is lost, so the cost of realism is 0.2–0.5 pp, not 1.1 pp. The conclusion
that partial adjustment beats full adjustment at 20 bp and loses at 5 bp holds in every row.

## 4. Unexpected findings and failed hypotheses

- Bands, the textbook answer for proportional costs, were the worst family after daily
  trading. The theory assumes the target is fixed and drift is the problem; here the target
  moves and drift is negligible.
- The first band implementation left names in the portfolio for years after their target hit
  zero, quietly raising exposure to 0.85. The return looked acceptable until exposure was
  matched.
- Giving the benefit rule the true signal persistence made it worse.
- The Kalman filter, the most principled smoother, lost to a fixed five-session average.
- Every pre-registered prediction held, including the C4 reversal, which was stronger than
  predicted (smoothing turned slightly negative).
- In the small account, partial adjustment did not just lose a little; it lost 19 pp a year,
  because many small orders each paid the minimum fee.

## 5. Documents

`README.md` lists every file. Main results: `CONFIRMATION_RESULTS.md`,
`ECONOMIC_ATTRIBUTION.md`, `POLICY_COMPARISON.md`, `ROBUSTNESS_AND_FAILURE_MODES.md`,
`PRACTICAL_DECISION_RULES.md`, `DECISION_MEMO.md`.
