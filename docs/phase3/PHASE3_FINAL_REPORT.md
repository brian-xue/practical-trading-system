# Phase 3 final report: portfolio construction and synthetic decision research

Date: 2026-12-24. Branch `feat/phase3-portfolio-core`. M1–M2 is on `main` (merge `d1d4cc3`);
everything else described here is on the branch, proposed for integration in
`M3_INTEGRATION_PLAN.md`. Status: **Phase 3 research closed.** No real-market backtest, no paper or
live trading, no change to frozen research, the Forward Research journal or sealed forecasts.

Evidence labels used below: **[T]** theory (derived, checked numerically); **[S-c]** synthetic,
confirmed under a frozen protocol on fresh seeds; **[S-e]** synthetic, exploratory; **[H]**
historical empirical evidence (earlier stages); **[U]** untested real-world hypothesis.

## 1. Why Phase 3 was started

Stage 1 tested seven hypotheses and Stage 2 about twenty more lines; none reached evidence level 1,
mostly because effects were small relative to what our data could detect [H]. On 2026-12-23 Brian
authorized Phase 3 **without** waiting for a validated strategy, on the reasoning that portfolio
construction and risk control have to exist and be trustworthy whatever the signal turns out to be,
and that they can be studied on synthetic markets where the truth is known. The authorization did
not relax the evidence needed to promote any strategy.

## 2. What earlier stages established and what they did not

| Established | Not established |
|---|---|
| A reproducible data and experiment pipeline (snapshots, ledger, frozen preregistrations, run guards) | Any tradable predictive signal in the tested families [H] |
| Honest negative results: C-1 inconclusive, B-1 stop, E-RR net Sharpe −0.25 [H] | Whether any edge exists that our free data can detect at useful power |
| Two forward-only records frozen (D-0, H-E2), first looks years away | Forward evidence of any kind (activation 2027-01-04 and 2027-02-01) |
| A legacy daily simulator good enough for research backtests | A portfolio engine that keeps cash, risk and execution correct under realistic frictions |

## 3. How the vocabulary developed

Phase 3 began with "allocation" as one step. It ended with six separate decisions, each of which was
found to matter on its own:

1. **Eligibility**: which candidates may be held at all (forecast above a threshold, data fresh).
2. **Selection**: which eligible candidates are actually held. The selection study showed this is a
   decision in its own right; the Kelly follow-up showed an optimizer can make it a second time.
3. **Relative allocation `q`**: how the invested capital is split among the held names.
4. **Gross exposure `g`**: how much of the portfolio is invested; `w = g · q`.
5. **Risk limits**: name caps, economic-driver caps, scenario-loss budgets, applied after 3 and 4.
6. **Execution**: integer shares, costs, fills at the next open, cash feasibility. The target `g` and
   the realized post-execution exposure differ, and the difference is logged.

Most corrections in Phase 3 came from discovering that a result attributed to one of these decisions
had in fact been produced by another: Kelly's "sizing" advantage was mostly exposure and then mostly
selection; the threshold rule's "best selections" were mostly more capital deployed.

## 4. Portfolio accounting architecture (on `main`)

`src/pts/portfolio`: `types` (targets, state, sleeves), `accounting` (cash and position ledger,
`check_invariants`, `rebalance`), `engine` (`run_portfolio`), `allocation` (inverse volatility,
cash-only), `constraints` (name caps, driver caps, risk-budget headroom), `pricing` (missing and stale
price policy), `synthetic` (test markets), and on the branch `scenario` (scenario-loss reporting).
Rules: sells before buys, no spending of unrealized sale proceeds, integer shares, long-only and
unlevered, fills at the next open, missing prices never marked at zero, stale prices terminate a
position after 5 sessions by default (diagnostic mode available). The legacy simulator was left
unchanged on purpose.

The research harness (`src/pts/portfolio/harness`: synthetic markets, policies, sizers, the `g·q`
framework, runner) sits beside the stable code. Nothing in the stable modules imports from the
harness, `pts.selection` or `pts.fusion` (checked 2026-12-24).

## 5. Major implementation failures and how they were found

| Failure | How found | Effect before the fix |
|---|---|---|
| Buys funded by sale proceeds not yet received | adversarial audit 2026-12-23 | negative cash in partial-fill cases |
| Missing price marked at zero | audit | artificial 100% drawdowns |
| Integer rounding that could never buy a single share of an expensive name | review 2026-12-23 | systematic underfill |
| Risk-budget check on targets, not on executed positions | review | a 50% risk budget realized as 99% exposure |
| Benchmark split at the close instead of the open | independent review 2026-12-24 | 8.4 points of artificial excess return |
| Oracle and selection statistics on raw instead of earnable excess returns | follow-up of the same review | oracle invested in the zero-edge market |
| "Symmetric overconfidence affects only sizing" | review | claim retracted: it changes selection once payoffs are asymmetric |
| "Correlated confirmation is negligible" | independent counterexample | corrected: valuable in principle, not estimable in practice |
| "With 10 to 20 resolved forecasts every fitted rule did worse" | review | corrected with the n = 10 / n = 20 split |
| Mean reported as median in the sizing report | review | relabelled throughout |

The lesson that recurs: **passing tests did not guarantee economic correctness.** Each of these was
caught by someone asking what a number meant economically, not by a failing unit test. 1,029 tests
now encode the fixes.

## 6. Synthetic experiment design and information boundaries

Markets are generated from documented processes (common factor, signal with set persistence and
noise, volatility clustering, leverage effect, stress correlation, liquidity deterioration, regimes)
whose statistical properties are validated before any policy is compared (`m32/env_validation.json`).
Decisions are made at the close of day t from information up to t and filled at the open of t+1.
Oracles are explicitly labelled and isolated. Every comparison uses common random numbers; paired
differences carry Monte Carlo standard errors. Confirmatory runs use protocols frozen and pushed
before the first confirmation path is simulated, fresh seeds and Bonferroni-corrected intervals.

## 7. Opportunity selection under uncertainty

**[T]** With fixed effort per candidate and a noise-aware rule, examining more candidates raises the
expected true quality of the pick even as the winner's curse grows; the useful breadth depends on the
ratio of estimation noise to the dispersion of true quality. **[S-c]** Confirmed on 20,000 paths.
**[S-e]** The earlier "best rule" ranking assigned one unit of capital per selected candidate; at fixed
total capital the threshold rule (largest summed value, 16.9 units) grew 0.42% a year against 3.22%
for top-5, and near-duplicates turned concentration into the main risk (54% on one driver). Driver
caps and volatility budgets removed most of that risk at equal growth. Outcome: screening protocol v2
(proposal, not adopted).

## 8. Information fusion and its limits

**[T]** Two measurements whose errors are highly correlated but differ in size allow cancellation of
the common error, with negative weights once the correlation exceeds the ratio of the smaller to the
larger error SD. **[S-e]** The independent counterexample reproduced within 0.001 (posterior 9.961 vs
screen-only 9.734 at ρ = 0.9). But the gain is worth at most about 0.4% of round value, fitted
covariance rules first beat the better source alone only after tens to hundreds of resolved
shortlisted forecasts in that simulation, and they lose when the correlation drifts. Heterogeneous
precision was worth about four times more than cancellation. **[U]** Whether human–AI disagreement
carries this kind of information in our own process is untested.

## 9. Position sizing and matched exposure

- **[S-e]** In the base market no non-oracle sizer beat equal weight on eligible names (10.17% mean
  annual log growth); capped raw half Kelly came within 0.1–0.9 pp with fewer drawdowns but lower
  invested capital.
- **[S-c]** At matched gross exposure, capped raw half Kelly beat equal weight on the same eligible
  names by **+2.07 pp** (6,000 paths, simultaneous 95% interval 1.98–2.16). Shuffling Kelly's weights
  across the eligible set lost 2.35 pp; Kelly's sorted weights assigned by forecast rank were
  equivalent to Kelly; capped linear weighting trailed Kelly by 0.33 pp at 5 bp with 2.6 pp fewer 20%
  drawdowns and was equivalent at 20 bp.
- **[S-c numbers, descriptive split]** About **82%** of the +2.07 pp sits in the change of held set
  (equal weight on Kelly's support: +1.692 pp) and 18% in the weights within it (+0.378 pp); 66% and
  69% in the 20 bp and heterogeneous-volatility cells.
- **[S-e]** The reviewer's follow-up reproduced exactly: equal weight on the top-k forecasts (k =
  Kelly's count) equals equal weight on Kelly's support (−0.03 pp, SE 0.05); the two supports agree
  in 95.6% of decisions, and **[T]** largely by construction (one common factor and near-equal
  idiosyncratic variances make the covariance Kelly support a forecast threshold). Within the support,
  random assignment of Kelly's weights is no better than equal weights.
- **[S-e]** Forecast-only rules at a constant 70% exposure: top-3 ≈ capped linear (−0.12 pp, SE 0.12);
  above-mean thresholds lose exposure under the 25% cap.

Full details: `m32/KELLY_DECOMPOSITION.md`, `m32/SELECTION_VS_SIZING.md`.

## 10. Evidence table

| Claim | Type | Experiment | Effect | Uncertainty | Scope limits | Implication |
|---|---|---|---|---|---|---|
| Portfolio construction cannot create edge; with zero edge, weighting amplifies noise | T, S-e | M3.2 zero-edge cell | Kelly −0.40 pp vs EW | 200 paths | synthetic | do not size aggressively on unproven forecasts |
| Kelly beats EW at matched exposure | S-c | KELLY_CONFIRMATION C1 | +2.07 pp/yr | 95% simult. CI 1.98–2.16 | one-factor market, 5 bp, cap 25% | weighting toward the forecast matters when the forecast is real |
| Most of that is a second selection | S-c numbers, ordered split | support decomposition | 82% / 66% / 69% | order-dependent, not causal | same | a forecast threshold or top-k captures it |
| Capped linear ≈ Kelly | S-c | C2 | −0.33 pp at 5 bp; equivalent at 20 bp | CI 0.29–0.38 | same | adopt capped linear as default relative allocation |
| Concentration alone is worth nothing | S-c | C4 shuffled | −2.35 pp, +8.4 pp DD20 | CI excludes 0 | same | concentration only helps if aligned with the forecast |
| Covariance adds little | S-c, S-e | C3 | +0.41 pp at 5 bp, 0 at 20 bp | CI | one-factor | defer covariance Kelly |
| Top-k agreement with Kelly is mostly mechanical | T, S-e | support follow-up | 95.6% agreement | 200 paths | one-factor, equal idio variance | do not read the agreement as evidence about real markets |
| Fixed total capital reverses selection rankings | S-e | capital study | threshold 0.42% vs top-5 3.22% | 2,000 paths | stylized | compare selection rules at fixed capital |
| Driver caps remove near-duplicate concentration risk | S-e | capital study | ES −48.6% → −30.7% | 2,000 paths | stylized | keep driver exposure limits |
| Negative-weight fusion is not practical here | T, S-e | fusion B3 | ≤ 0.4% of round value | simulation-specific thresholds | known-variance Gaussian world | discontinue |
| Turnover follows forecast-error persistence | S-e | M3.2 A4 | 57.6 → 21.2 turns/yr | 200 paths | synthetic | measure error persistence before cost assumptions |
| Exposure dominates relative weighting in risk | S-c | confirmation primary cell | fully invested EW vs at Kelly's g: +2.3 pp growth, +34 pp DD20 | CI | synthetic premium 5% | exposure rule is the open decision |
| Any real-world strategy is profitable | U | none | none | none | none | requires forward evidence |

## 11. Methods: adopted, retained, deferred, discontinued

| Method | Status | Reason |
|---|---|---|
| Equal weight over eligible names | **Adopted**: primary simple benchmark | the comparison every rule must beat |
| Capped linear positive-signal weighting | **Adopted**: default relative-allocation research policy | 84–100% of Kelly's lead, fewer drawdowns, one input |
| Fixed fractional sizing | **Adopted**: interpretable reference | transparent exposure, no estimation |
| Capped fractional Kelly | **Retained**: comparison method | close to linear; mostly its cap and support |
| Scenario-loss reporting | **Adopted**: risk tool | reports what a stress would cost before sizing by volatility |
| Economic-driver exposure limits | **Adopted**: risk tool | removed most near-duplicate concentration risk |
| Cash and abstention | **Adopted**: legitimate decisions | zero edge means no position |
| Inverse volatility | **Retained**: reference | existing stable allocation |
| Gross-exposure rule | **Open** | synthetic results depend on the assumed premium; personal drawdown tolerance unknown |
| Covariance Kelly | **Deferred** | revisit only with a multi-factor universe and new evidence |
| Additional unconstrained Kelly variants | **Discontinued** | uncapped Kelly doubles drawdown frequency; binary-event fragility |
| More sophisticated covariance-based fusion | **Discontinued** | gains below estimation noise at our forecast counts |
| Negative-weight fusion fitted from our forecast history | **Discontinued** | needs far more resolved forecasts than we will have; fails under correlation drift |
| Additional exact optimization infrastructure | **Discontinued** | exact capped solver was flatter and 0.9 pp worse |
| Further relative-sizing research without materially new evidence | **Discontinued** | remaining differences are within 0.3–0.4 pp and depend on the synthetic design |
| Rank weighting, diagonal Kelly, signal/vol, confidence weighting, shuffled controls | **Discontinued** as policies | indistinguishable from linear or worse; controls served their diagnostic purpose |

The separation that guides further work: **portfolio weights = gross exposure × relative
allocation.** The synthetic work has informed relative allocation. It has **not** established real
predictive alpha, the long-run market risk premium to assume, Brian's drawdown tolerance, a
production gross-exposure policy, or the profitability of any real strategy. No gross-exposure rule
is hard-coded anywhere.

## 12. Remaining uncertainties

- The total exposure decision, which depends on a premium assumption and a personal drawdown
  tolerance (Brian's decisions).
- Whether any of these synthetic mechanisms resemble a real market: one-factor structure, signal
  persistence and noise ratio were chosen, not estimated.
- Whether multi-factor or near-duplicate universes change the value of covariance-aware selection.
- How large real execution frictions are for the names a future strategy would trade.

**Closeout blockers:** none. The open items above are decisions or forward questions, not missing
Phase 3 work.

## 13. What only forward research and paper trading can teach

- Whether our data, scheduling and order generation work every trading day without intervention.
- How often real data are missing, stale or revised at decision time.
- How broker-reported paper fills compare with our modelled fills (useful for plumbing; paper fills
  are themselves simulated, so not a measure of real execution quality).
- Whether any forward hypothesis (H-E2, D-0, Track A forecasts) shows an edge once the frozen
  observation windows have passed.

## 14. Where the work is

Reports: `docs/phase3/` (this report, decision memos, VALIDATION, CORRECTIONS, M3_INTEGRATION_PLAN,
PAPER_TRADING_READINESS, INDUSTRY_RESEARCH_PLAN, CLOSEOUT_DECISION_MEMO), `docs/phase3/m32/`,
`docs/phase3/selection/`, `docs/phase3/fusion/`. Code: `src/pts/portfolio/` (stable and harness),
`src/pts/selection/`, `src/pts/fusion/`, scripts `scripts/m3*`, `scripts/m32_*`, `scripts/selection_*`,
`scripts/fusion_*`. AI assistance: experiments, code and drafts were produced by Claude agents under
Brian's direction; independent reviews were done by a separate reviewer and are labelled as such.
