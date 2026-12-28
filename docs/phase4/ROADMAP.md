# Phase 4 — Prioritised roadmap

Status: proposal 2026-12-24; updated 2026-12-25 after Experiment 1 (section 5) 2026-12-27 after Experiment 2 (section 6) 2026-12-28 after Experiment 3 (section 7, with correction rounds 7.1 and 7.2) and 2026-12-28 after Experiment 4 (section 8). Effort in working sessions of the kind used in Phase 3. Every
experiment gets a frozen protocol before confirmation. No step involves real-money or paper
trading, real-market threshold fitting or paid data.

## 1. Priorities and why

The first round's main finding is that dynamic rules add expected value through three channels
only: lower costs, a genuine forecast of persistence or reversion, and information about the
asset. The roadmap measures those channels in order of expected decision value per unit of work.

| Order | Step | Channel | Why now | Effort |
|---|---|---|---|---|
| P4.0 ✓ | Closed-loop runner and position state; regression test that immediate adjustment reproduces Phase 3 path by path | — | every later step needs it; small | 1–2 |
| P4.1 ✓ | **Experiment 1**: cost-aware tracking (partial adjustment, cost-scaled bands, eligibility hysteresis) on Phase 3 environments | costs | strongest theory; D5 already positive; may change Phase 3 rankings | 2–3 |
| P4.2 ✓ | **Experiment 2** (done 2026-12-27, `exp2/`): stops and exits against exposure-matched benchmarks under i.i.d., momentum, regimes and gaps; whipsaw, missed-recovery and loss-avoided accounting; filter-based benchmark | persistence | the brief's high-priority question; settles when stops are worth their cost | 3–4 |
| P4.3 ✓ | **Experiment 3** (done 2026-12-28, `exp3/`): dip buying and grids with inventory caps and invalidation under uncertain mean reversion, moving levels and impairment | reversion | the motivating question of the phase; decides whether any concave rule deserves forward research | 2–3 |
| P4.4 ✓ | **Experiment 4** (done 2026-12-28, `exp4/`): entry and deployment with cash flows (lump sum, DCA, dip waiting, tactical cash, evidence-based scaling, contribution-led rebalancing); TWR, MWR, contribution-adjusted wealth | premium, information | needed before any real deployment plan; mostly confirms known results | 1–2 |
| P4.5 | Thesis-based management design with the Forward Research process: thesis records, invalidation, review dates (no trades, no sealed forecasts) | information | links Phase 4 to the industry-research track; mostly process | 1–2 |
| P4.6 | Synthetic intraday paths (only if P4.2 or P4.3 results depend on intraday fills) | — | avoid building it unless a decision needs it | 1–2 |
| P4.7 | Phase 4 synthesis, method adoption table, blog article(s) | — | close the phase | 1–2 |

Usable minimum: P4.0–P4.3 plus a short synthesis, about 9–12 sessions.

## 2. Dependencies

```
P4.0 ──► P4.1 ──► (Phase 3 ranking check)
   ├───► P4.2 ──► P4.6 (only if needed)
   ├───► P4.3 ──► P4.6 (only if needed)
   └───► P4.4
P4.5 runs alongside, with no code dependency.
P4.7 after the experiments it summarises.
```

Phase 4 stays separate from paper-trading work (`docs/phase3/PAPER_TRADING_READINESS.md`).
If paper trading starts, its operational track (P1) uses simple scheduled portfolios; Phase 4
rules enter it only after a confirmed synthetic result and Brian's decision.

## 3. Rejected or deprioritised

| Direction | Status | Reason |
|---|---|---|
| Grid trading as a return source | rejected | zero expected value under martingales, negative with a premium, short-convexity tails (D3, theory) |
| "Volatility harvesting" as a return source | rejected | a variance effect on median growth, not expected wealth (D2; Hayley et al.) |
| Uncapped averaging down, martingale-style doubling | rejected | ruin risk; impairment |
| Optimising stop distances, grid spacing or bands on real prices | rejected | brief and standing rules; low signal-to-noise; would contaminate later forward tests |
| Take-profit rules without a valuation model | deprioritised | negative under a premium or momentum |
| Value averaging | deprioritised | mixes a cash-flow choice with averaging down; requires unlimited outside cash |
| CPPI and portfolio drawdown stops as return tools | deprioritised | convex insurance with gap risk; kept only as constraints if Brian sets a floor |
| Volatility targeting as a return tool | deprioritised | Cederburg et al.: lower real-time CER in most cases; kept as a risk-stability tool |
| Universal portfolios, stochastic portfolio theory | deprioritised | slow convergence; edge is a size tilt |
| Full POMDP / dynamic-programming solvers | deferred | one toy problem at most, only if Experiment 2 shows a large gap to the filter benchmark |
| Reinforcement learning, neural policies | deferred | no baseline yet; too little data per parameter |
| Limit order book or exchange simulator | deferred | not needed for close-triggered rules |
| Tax-aware rebalancing | deferred | tax engine deferred; needs account details |

## 4. What would change the plan

- If P4.0's regression test fails, fix that before any experiment.
- If Experiment 1 changes the Phase 3 Kelly-versus-linear conclusion, record it as a correction
  to the Phase 3 research defaults (dated, not retroactive).
- If Experiment 2 finds stops pay only under persistence levels far above those reported for
  equities, recommend no stop rules except explicit constraints and close the stop question.
- If Experiment 3 finds dip buying needs reversion that is both strong and stable, recommend
  dropping concave rules from forward consideration unless a forecast model supplies the level.

## 5. Update after Experiment 1 (2026-12-25)

P4.0 and P4.1 are done (`exp1/FINAL_REPORT.md`). Changes to the plan:

- **P4.2 Experiment 2 gains a second question.** Besides stops on a single position, it should
  test a portfolio-level *forecast-skill monitor*: reduce gross or fall back to a slow
  benchmark when realised forecast skill collapses. Experiment 1 showed that no adjustment
  rule notices a dead or inverted signal (cells C6, C7), and that this is where the largest
  avoidable losses were.
- **Forecast smoothing moves to the forecasting layer.** Its large gain is conditional on
  short-lived forecast errors. Before any adoption, the persistence of real forecast errors
  must be measured on the forecasts actually used (a historical check, not a threshold fit).
- **Small-account execution becomes an explicit design input.** Minimum trade size and
  order-count budgets dominate at $10,000 and below; P4.4 (deployment with cash flows) should
  include them.
- **No change to the Phase 3 allocation default** (capped linear stays ahead of equal weight
  under every manager). No Phase 3 correction is needed.
- **Bands are dropped for signal-driven portfolios.** They may still be the right tool for a
  slow strategic allocation; that case is not on the roadmap.
- **Policy J (control-theoretic benchmark)** stays deferred.

## 6. Update after Experiment 2 (2026-12-27)

P4.2 is done (`exp2/FINAL_REPORT.md`). Changes to the plan:

- **The stop question is closed for single positions**, as section 4 anticipated. Exits pay
  only above a return persistence that one asset's history cannot measure. No stop or exit
  rule is recommended as a return source. A portfolio drawdown cap stays available as an
  explicit constraint, with its cost stated, if Brian sets a drawdown limit.
- **Forecast-skill monitoring is worth keeping, in one form.** Detection pays only against a
  lasting inversion and only when the forecast had real skill (IC 0.05 or more): at IC 0.10 a
  switch to the benchmark weight recovered about 85% of an oracle's gain, at IC 0.05 about 60%.
  The active-drawdown fallback is the one rule that stayed near zero cost when the trader
  overstated its own skill; it is the candidate for forward validation beside a real forecast.
  Suspending to cash, gradual Bayesian or change-point scaling, and HMM regime detection are
  dropped. The monitor needs an honest out-of-sample IC before it can be calibrated, so it waits
  for a forecast worth monitoring.
- **P4.6 (intraday paths) stays unneeded.** No Experiment 2 result depends on intraday fills:
  every rule is close-triggered with next-open execution, and the gap paths were included.
- **Policy J and full POMDP solvers stay deferred.** The gap between the implementable rules
  and the oracle is small except under signal inversion, where simple switch rules already
  capture most of it.

### 6.1 Correction round v2 (2026-12-27)

A review of 407b957 found four problems (`exp2/CORRECTIONS_V2_2026-12-27.md`). After the fixes:

- **The drawdown cap is a limit with a breach rate, not a floor.** Enforced on executed wealth it
  breached 20% on 1 of 24,000 paths (by 0.3 pp) and 10% on 7 (by up to 5 pp), through
  single-session moves that a close-decided rule cannot react to. Corrected 2026-12-28 (Experiment
  2 closeout and Experiment 3 correction round): the one 20% breach was a fat-tailed session with
  an intraday fall of about 33.6% and an overnight move of −0.14%; at 10%, six of the seven
  breaches crossed on a large intraday move and one on an overnight gap. v2's "overnight gaps"
  attribution was wrong (`exp2/CLOSEOUT_2026-12-28.md` section 1).
- **No default cooldown.** The 21-session cooldown pays only when a fall lasts about as long as
  the cooldown; across 16 fall and recovery lengths it was worse than the matched constant in 6.
  Any cooldown in a forward test needs a stated reason for its length.
- **Detection is reported in four classes** (timely, already on, after the recovery, never). The
  active-drawdown fallback is unchanged economically with a causal per-path start and stays the
  forward candidate; temporary failures are mostly detected late or not at all.
- **P4.3 (Experiment 3) is next and is not started.** Experiment 2's mean-reversion
  environment, where every exit lost, is the mirror image of Experiment 3's question; its
  environments and accounting can be reused.
- **A historical persistence check** (measuring the monthly autocorrelation of the assets
  actually held, with its uncertainty, without fitting any threshold) would tell whether any
  asset is anywhere near the break-even. It needs Brian's yes, like the forecast-error check
  from Experiment 1.

## 7. Update after Experiment 3 (2026-12-28)

P4.3 is done (`exp3/FINAL_REPORT.md`). Experiment 2 was closed first (`exp2/CLOSEOUT_2026-12-28.md`).
Changes to the plan:

- **No dip-buying or grid strategy goes forward.** Without price-level predictability no policy beat a
  constant mix at the same exposure by the 0.25 pp margin (11 policies in 3 markets; at most +0.06 pp).
  With reversion the gains are real but are lost to trends, structural breaks and estimation error, and
  slow reversion implies return autocorrelation (about −0.02 monthly) that one ten-year test on one asset
  cannot detect (corrected in 7.1).
- **One weak candidate, CORE70_dip**, passed the frozen candidate rule with small gains (−0.15 to +0.31 pp
  a year in the hidden-regime markets) and trails buy-and-hold without reversion. It is not proposed for
  forward observation. A historical falsification test (`exp3/HISTORICAL_VALIDATION_PROPOSAL.md`, not run)
  would measure reversion on assets chosen for an economic reason and run the frozen policies unchanged;
  it needs Brian's yes.
- **P4.6 (intraday paths) stays unneeded.** A conservative and a path-based limit-fill model differed by at
  most 0.3 pp a year and never changed a sign; the grids tested trade rarely.
- **The three experiments agree.** Costs and exposure choice matter; exits (Experiment 2) and dip buying
  (Experiment 3) are mirror images that each pay only with predictability established outside the price
  series. P4.4 (deployment with cash flows) and P4.5 (thesis-based management) remain; P4.7 (synthesis)
  can follow at any time. Experiment 4 is not started.
- **Relative value between assets with an economic link** is the only reversion source this experiment
  found worth a separate proposal; it is not on the roadmap until such a spread is identified.


### 7.1 Correction round v2 (2026-12-28)

A review of Experiment 3 found three execution-engine defects and a parameterization error
(`exp3/CORRECTIONS_V2_2026-12-28.md`). After the fixes:

- **The confirmation verdicts are identical.** The three engine defects (minimum-commission
  affordability, a commission that could disappear at the cash boundary, and a liquidity spread at the
  open that used that session's close) were fixed with regression and property tests, and every affected
  run was repeated; the largest change in a tested statistic was about 1e-14 pp.
- **"Deviations of about 20% or more" is withdrawn.** It was an innovation volatility, not a deviation
  size. What pays is a combination of reversion speed and deviation size, and the region differs by policy
  (`exp3/BOUNDARIES_V2.md`). The two cells v1 drew its slow boundaries from are inconclusive at 2,000
  paths.
- **Detectability is narrower than v1 said.** Slow reversion near the boundary (monthly autocorrelation
  about −0.02) cannot be detected by one ten-year autocorrelation test; fast reversion that also pays
  (−0.09 to −0.36) is detected with 80% power only at about −0.29 or stronger, half-life 10 sessions
  (v3 power analysis; v2 said about −0.18). The point that reversion must be established independently of the returns to be
  traded still stands.
- **CORE70_dip is weaker than v1 reported** (`exp3/CORE70_DIP_ROBUSTNESS.md`, post hoc): its dip timing
  is about zero without reversion, and its results against buy-and-hold come from the cash it holds.
  The frozen verdict is kept; it is still not proposed for forward observation.
- **The historical falsification proposal is revised** (revision 2): stationary deviation size and
  half-life with intervals, per-policy maps, the passive-hold benchmark (replaced in revision 3, section
  7.2), a power check, an explicit
  inconclusive outcome, and relative value as a separate design. It is not run and needs Brian's yes.

### 7.2 Final correction round v3 (2026-12-28)

A second review found one more engine defect, a benchmark mismatch in the proposal and an informal
power argument (`exp3/CORRECTIONS_V3_2026-12-28.md`). After the fixes:

- **The confirmation verdicts are identical again.** Floating-point rounding made some exactly funded
  whole-share orders look a few ulps too expensive (2,651 of 19,001 in the review's sweep); the check now
  accepts a cost within 8 ulps of the cash, debits at most the cash and keeps the full commission.
  Integer starting capital no longer fails. The largest change in any rerun number was 3e-11.
- **One benchmark from screening to final test.** The exposure-matched monthly mix is the primary
  benchmark for every policy, with mean log growth difference as the estimand. The passive hold credits
  any trading policy with the rebalancing gain under reversion (up to 8 pp a year in the fastest cells),
  so it stays a secondary comparison only. Against the mix, CORE70_dip clears the margin in 13 of 31
  reverting cells (20 of 31 against the passive hold).
- **Power, measured.** A ten-year monthly autocorrelation test at 5% has the right size and reaches 80%
  power only at monthly autocorrelation of about −0.29 or stronger. It can confirm 2 to 4 of each
  policy's paying cells, all at half-life 10 sessions.
- **The historical falsification proposal is revised again** (revision 3): selection without price
  data, identification, benchmark calibration and one out-of-sample evaluation as separate frozen
  stages; a no-interpolation rule for estimates between grid points; Holm correction; a power gate. It
  is not run and needs Brian's yes.
- **Experiment 3 is ready to close.** No conclusion changed; detectability weakened and the reading of
  CORE70_dip's timing against the passive hold changed.

## 8. Update after Experiment 4 (2026-12-28)

P4.4 is done (`exp4/FINAL_REPORT.md`, `exp4/RECOMMENDATION_MEMO.md`). 17 of 18 frozen hypotheses came
out as predicted. Changes to the plan:

- **Default deployment is settled.** Without predictive information, invest capital and contributions
  when they arrive. A 12-month schedule cost 1.2 log points of terminal wealth over 5 years (about 2.2% of
  mean wealth), waiting for a 10% dip
  8.3%, a 10% tactical reserve 0.8 to 0.9% over 10 years. A 3-month schedule is within the 0.5% margin.
  A schedule's whole effect is the exposure it does not hold (revision v2: against a glide matched
  after each month's fills the remainder is +0.003, interval containing zero).
- **Contribution-led rebalancing is the practical result.** Same terminal wealth as monthly calendar
  rebalancing, about 80% lower trading cost, no sales or about 80% less selling, no realised gain or
  about 60% less, at a tracking error of about
  0.5% instead of 0.13%. The savings come from the selling rule; sending new cash to underweight
  assets is what holds tracking error down (v2 attribution). It is the one Experiment 4 rule worth a historical check on the
  SPY/EFA/IEF/GLD portfolio and, later and only with Brian's approval, a shadow arm. The shadow
  configuration is not changed.
- **Conditional deployment joins exits and dip buying** as a rule that pays only with validated
  predictive information (about 60% daily regime accuracy with independent errors in the synthetic
  design, where regimes last hundreds of sessions and the smoothed signal is right 86% of the time
  against a 72% base rate; not a threshold for real forecasts). All four experiments now agree: costs, exposure and cash management matter; timing pays only
  with information established outside the price series.
- **Remaining steps.** P4.5 (thesis-based management, process only) and P4.7 (synthesis) remain; P4.6 stays
  unneeded. Decisions left to Brian from Experiment 4: the strategic allocation and emergency fund (not
  research questions), and whether to run the historical check of contribution-led rebalancing.
- **Revision v2 (correction round on 897ea36).** Two P0 defects (lagged exposure-matched glide;
  withdrawal execution) and four P1 issues were fixed and every affected run repeated; all 18 frozen
  verdicts are unchanged. Details: `exp4/CORRECTIONS_V2.md`.
