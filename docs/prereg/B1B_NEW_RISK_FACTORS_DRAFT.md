# B-1b New risk-factor disclosure (10-K Item 1A): pre-registration (frozen revision 3.1)

Status: **FROZEN 2026-12-19, revision 3.1** (approved by Brian 2026-12-19 16:03Z). At freezing no
return, realised-volatility outcome or text-feature-against-outcome statistic has been read for any
filing-text family. Revision 1 (2026-12-18, by the local agent) is kept at
`docs/prereg/superseded/B1B_NEW_RISK_FACTORS_DRAFT_rev1.md` and revision 2 at `..._rev2.md`.
Section 12 lists every change and why; revision 3 changed only the inference rule (change 9); revision 3.1 (change 10)
makes equivalence robust and keeps the family size fixed. Revision 3 is kept at `docs/prereg/superseded/B1B_NEW_RISK_FACTORS_DRAFT_rev3.md`.
Shared definitions (periods, documents, times, parser, boilerplate, prices, family) are in
`B1A_DISCLOSURE_SIMILARITY_DRAFT.md` revision 3, sections 2, 3 and 7, and apply here unchanged.

config sha256: `5325cc99621805b23280e3bb6bc69e5a3c8ef15c8c05fb8bf895e64942150699`

Bound inputs: text corpus `20261219-9937b0a1a223`, facts `20261216-5cad21be81a9`, prices `20261218-9f8669cb0850`, aux `20261216-68454a05e4e7`; signal set `750e6b2799bd4e2161394b38f60636b37781cb1498824ceb85bc9022c1cc14fa`, event set `856d7681113c23f8b0e7c33c4e2e230e0c8da0cb5d556a892f5fe70424778dc0` (inputs report `reports/b1/inputs__20261219-9937b0a1a223.json`). This file's own SHA-256 is in the ledger row B1-freeze-0001 and is given to `scripts/b1_run.py real` on the command line.

## 1. Hypotheses

**H-B1b (primary, risk).** Among point-in-time S&P 500 members, a higher share of new sentences in
a firm's 10-K Item 1A, relative to its prior 10-K, predicts higher realised variance over the next
63 sessions, beyond a HAR forecast. A newly added risk disclosure reveals a risk management now
judges material (Kravet and Muslu 2013; Campbell, Chen, Dhaliwal, Lu and Steele 2014). One-sided:
more new text, higher variance.

**H-B1b-r (secondary, return).** The same measure predicts lower next-month returns. In the B-1
secondary family (BH q 0.10). A return result alone cannot move anything forward.

A volatility result is worth having even with no return result: it is a candidate input for later
Stage 3 risk work. No Stage 3 experiment is part of B-1.

## 2. Periods

As B-1a section 2. Forecast origins from 2017-01-01; every target window ends on or before
2021-12-31, the last discovery session from the XNYS calendar (computed, not typed). No 2022-2026
return or volatility is read. Confirmation, if any, is prospective after a separate freeze.

## 3. Measure

- **Section.** 10-K Item 1A only, status ok in both the current and the prior comparable 10-K.
  10-Q Part II Item 1A is excluded (about 30% carry text, a third say "no material change", 78% in
  2020; B-0).
- **Sentences.** Parser v3 text, split into sentences, numbers masked, normalised; only sentences of
  at least 6 words count. Boilerplate sentences (section 3 of B-1a) are removed from both documents
  first.
- **Counting: unique sentences.** Each document is reduced to its set of distinct normalised
  sentences, so a sentence repeated within a document counts once.
  - new_share = |current set minus prior set| / |current set|.
  - The denominator is the number of distinct qualifying sentences in the current Item 1A after
    boilerplate removal. A pair whose current set is empty has no measure.
- **Event and rank.** One event per original 10-K with a measure. Its origin is the filing's
  `usable_session` (B-1a section 3). The event's x is the measure's cohort rank among 10-Ks of the
  same report-date quarter usable by the origin (pooled with the previous quarter below 30
  filings), in [-0.5, 0.5]. The issuer must be a point-in-time member at the origin. Where it has several listed share
  classes, its volatility comes from the alphabetically first one (revision 3.1).
- **Sensitivities (cannot replace the primary).** Removed-sentence share; 1 minus the Jaccard
  similarity of the two sets; new share without boilerplate removal; new share under parser v2;
  fiscal-change pairs dropped.

## 4. Outcome and eligibility

- **Target.** y = log of the mean squared daily total return over sessions u+1 to u+63, where u is
  the origin. Daily variance is floored at 1e-8 before the log.
- **HAR inputs at the origin.** lrv1, lrv5, lrv22 = log mean squared return over the last 1, 5 and 22
  sessions up to and including u (the same floor).
- **Ex-ante eligibility** (known at the origin): the origin is a session; all 22 HAR input returns
  exist; u+63 is on or before the last 2021 session. An event failing any of these is counted with
  its reason and excluded.
- **Outcome accounting** (Amendment 7 principle: never condition entry on future data): an
  eligible event whose window has at least 21 observed returns uses those; with fewer it is
  `outcome_missing`, counted, never imputed and never silently dropped. The count is reported by
  year.

## 5. Primary test

- **Model.** Pooled OLS of y on lrv1, lrv5, lrv22 and x with origin-month fixed effects.
  - The month effects absorb market-wide volatility shocks common to filers in the same month.
  - HAR enters as regressors estimated on the discovery events; a per-firm HAR needs years of
    history per firm and could not start in 2017.
- **Inference (primary).** Driscoll-Kraay standard error by origin month, lag 4. One-sided t
  against Student t with months minus 1 degrees of freedom.
  - Lag 4 covers the 63-session window (about 3 months of overlap between origins) plus one.
  - Driscoll-Kraay allows any cross-sectional correlation within a month and serial correlation
    across nearby months, which is the dependence the overlapping windows create.
- **Second inference.** Moving-block bootstrap over calendar months (6-month blocks, empty months
  included, 10,000 draws, seed 20261219), refitting the within estimator, one-sided p.
- **Third inference (revision 3).** Issuer-clustered t of the same within estimator, one-sided p
  from the normal. The primary, the bootstrap and the issuer-clustered p must each pass after Holm
  (B-1a section 7).
- **Effect scale.** β is the change in log variance from the bottom to the top of the cohort rank.
  The economic threshold is 0.10 (about a 5% change in volatility). The TOST equivalence margin is
  ±0.10. Revision 3.1: TOST uses the largest of the Driscoll-Kraay, bootstrap, issuer-clustered and
  issuer x quarter standard errors; if any is missing, equivalence is not shown (stop_insufficient).
  The Driscoll-Kraay-only TOST is reported as a diagnostic.

**Dependence diagnostics (reported).**
- Issuer-clustered t: now the third inference above (revision 3), because persistent issuer
  effects across distant months are the dependence the month-based errors miss.
- Two-way issuer × calendar-quarter clustered t.
- Non-overlapping sensitivity: one cross-sectional regression per year on February-April origins.
  Windows from different years do not overlap, giving 5 independent slopes. Required positive in
  at least 4 of 5 years for eligibility.
- Revision 1's test (monthly cross-sectional slopes with a Newey-West mean, months with at least
  30 events) as a sensitivity.
- The effective sample size is closer to the number of origin months and issuers than to the
  number of events; section 9 sets power on that basis.

**When the inference methods disagree.**
- Any of Driscoll-Kraay, the bootstrap and the issuer-clustered test fails after Holm: inconclusive.
- The non-overlapping yearly check fails: at most supported_meaningful.

## 6. Forecast comparison (pre-specified secondary and diagnostics)

- **Models.** Two fixed models:
  - Baseline: y on a constant, lrv1, lrv5, lrv22.
  - Augmented: the same plus x.
- **Fitting.** Both refitted by OLS at the start of each origin month on the same training rows,
  and both forecast the same events.
- **Maturity.** The training rows are events whose target window ended strictly before the month's
  first origin, so no training label extends past the forecast origin (asserted in the code and
  tested). A simple chronological split would not ensure this for a 63-session target.
- **Training size and preprocessing.** At least 200 training events before the first forecast. No
  preprocessing uses later data: ranks are cohort ranks as of each origin, and HAR inputs end at
  the origin.
- **Inferential secondary (BH family).** The squared-error differential on log variance, base
  minus augmented, event-weighted, with a month-clustered Driscoll-Kraay error and a Student t
  reference; one-sided. This is the out-of-sample R² against HAR: OOS R² = 1 − SSE_aug / SSE_base.
- **Pre-specified diagnostics, no decision.**
  - Mean absolute error differential.
  - QLIKE on the variance scale, with the forecast variance exp(prediction + s²/2) and the realised
    variance as target.
  - Mean bias and Mincer-Zarnowitz intercept and slope for each model.
  - OOS R² and QLIKE differential by year.
- **Why squared error is the inferential loss, chosen before any outcome.** On synthetic data (12
  seeds per world):
  - the QLIKE differential test rejected 17% of the time at 5% in a world with no effect;
  - the squared-error test rejected 8% there and 100% in the planted-effect world.
  - A month-equal-weighted version had almost no power because tiny months got equal weight.
  - No loss is selected after outcomes; all are reported.

**Four claims kept apart.**
1. A statistically significant incremental predictor (primary).
2. Better out-of-sample forecasts than HAR (forecast secondary).
3. Possible usefulness for risk management (a judgment made from 1 and 2 together, not tested).
4. Demonstrated portfolio improvement (not tested in B-1; Stage 3).

A significant coefficient alone establishes only claim 1. The synthetic "lagged" world checks that
the pipeline can tell claims 1 and 2 apart (section 10).

## 7. Return secondary (H-B1b-r)

- **Signal.** Monthly, as B-1a section 4: the latest 10-K's new-share cohort rank, maximum age 400
  days (annual filings), sign reversed so higher means lower expected return.
- **Test.** Partial rank IC against next-month return after the B-1a controls plus the B-1a
  similarity rank. One-sided Newey-West, lag 3, Student t. In the BH secondary family.

## 8. Decision framework

- The same six mutually exclusive outcomes and evidence levels as B-1a section 6, with:
  - the economic threshold 0.10 log variance per unit of rank on the point estimate;
  - `threshold_p` for "true β > 0.10" reported separately;
  - eligibility checks: at least 4 of 5 positive February-April yearly slopes; the forecast
    secondary passes after BH (the issuer-clustered test is now part of support, revision 3).
- t between 1 and the critical value is inconclusive.
- An opposite sign is a stop for the registered direction, flagged if t ≤ −1.645, never reversed.
- A lack of effect is claimed only if the robust TOST passes (stop_equivalent).
  In the validation (simulated) the robust TOST never passed for B-1b, even with a true β of 0:
  the largest standard error is about 0.085, too wide to fit inside ±0.10. Unless the real
  standard errors come out much smaller, a null B-1b result will read stop_insufficient or
  inconclusive, meaning not enough evidence either way, never "no effect".
- No historical result reaches level 3.

## 9. Power (analytic; assumptions stated)

About 2,000 eligible events assumed (500 10-Ks a year over 2017-2021, less ineligible windows: a
10-K usable after early October 2021 cannot complete 63 sessions). One-sided α 0.025; var(x) =
1/12 for a uniform rank. The residual sd and the design effect from dependence are unknown before
data, so a grid is shown:

| Residual sd | Design effect | SE | MDE at 80% | Power at β 0.05 | 0.10 | 0.15 | TOST pass if β = 0 |
|---|---|---|---|---|---|---|---|
| 0.3 | 1 | 0.023 | 0.065 | 0.58 | 0.99 | 1.00 | 0.99 |
| 0.3 | 2 | 0.033 | 0.092 | 0.33 | 0.86 | 1.00 | 0.84 |
| 0.3 | 4 | 0.047 | 0.130 | 0.19 | 0.58 | 0.90 | 0.39 |
| 0.4 | 1 | 0.031 | 0.087 | 0.36 | 0.90 | 1.00 | 0.89 |
| 0.4 | 2 | 0.044 | 0.123 | 0.21 | 0.63 | 0.93 | 0.48 |
| 0.4 | 4 | 0.062 | 0.174 | 0.12 | 0.36 | 0.68 | 0.00 |
| 0.5 | 1 | 0.039 | 0.109 | 0.25 | 0.73 | 0.97 | 0.65 |
| 0.5 | 2 | 0.055 | 0.154 | 0.15 | 0.45 | 0.78 | 0.14 |
| 0.5 | 4 | 0.078 | 0.217 | 0.09 | 0.25 | 0.49 | 0.00 |

- With 10-K origins concentrated in February to April, design effects of 2 to 4 are plausible. At
  the middle of the grid (sd 0.4, design effect 2) power at the economic threshold is about 0.63.
- The `inputs` run reports the real eligible count. The residual sd stays a grid: measuring it
  would need outcome-period or pre-2017 price data, and neither is used for planning.
- **Synthetic Monte Carlo** of the actual pipeline, 200 replications, 199 draws (B-1a section 8 has
  the table). B-1b null rejection after Holm: 7.0% for Driscoll-Kraay alone, 4.0% with the
  bootstrap (revision 2), 1.0% with all three (revision 3). Planted effect 0.25: 1.0 under every
  rule. The planted effect is far above the economic threshold, so it shows only that the rule can
  detect a large effect; the grid above is the power evidence. The revision 3 rule lowers real power
  somewhat below the grid, by an amount the synthetic data cannot pin down.
  Revision 3.1 corrects the cause given for the 200-world result (B-1a section 8) and replaces these
  figures with the independent validation (`reports/b1/validation/VALIDATION_REPORT.md`).
- **Independent validation of revision 3.1 (simulated, 2026-12-19).** All six pre-set pass marks
  met; B-1b false support 1.4% in 1,000 baseline worlds (Driscoll-Kraay alone 6.0%: its SE was
  0.066 against a true sd of 0.083). Power of the complete rule: statistical support 8% at β 0.05
  (450 firms), 15% at β 0.10 (300 firms), 43% at β 0.15 (450 firms); prospective eligibility 2% to
  6%. B-1b is underpowered at its economic threshold. The real run should have about 2,000 events
  against about 1,300 in the simulated worlds, which helps if the per-event dispersion is similar
  (an assumption). The threshold is not changed.

## 10. Synthetic checks of the pipeline (seed 11; `reports/b1/synthetic/`)

| World | B-1b t | Outcome |
|---|---|---|
| no effect | −0.13 | stop_equivalent |
| planted positive | 25.9; OOS R² 0.116 | eligible_prospective |
| planted negative | −63.5 | stop_insufficient, opposite sign flagged |
| lagged (in-sample association, no out-of-sample value) | 0.10 | stop_insufficient |

In the lagged world over seeds 20-35:
- Driscoll-Kraay rejects 19% of the time, and the bootstrap agrees with it.
- When it rejects (seed 20: t 3.26), the forecast secondary fails and the outcome is not
  eligible_prospective (a regression test).
- This is the case of a feature associated with the outcome in-sample that adds no forecast value.

## 11. Regulatory and market breaks

- **Regulation S-K modernisation (effective 9 November 2020).** It added a risk-factor summary and
  encouraged headings, so many 2021 "new" sentences are reorganisation.
  - The cohort rank compares 10-Ks of the same report quarter, so a shift common to the cohort
    moves no rank.
  - The primary is reported on all events and separately for origins before and after
    2020-11-09 (diagnostic).
- **COVID-19.** Pandemic risk factors were new for almost every 2020 10-K filed after February. No
  period is excluded; the yearly slopes show 2020 and 2021 on their own, and the month fixed effects
  absorb the volatility level of March-April 2020.

## 12. Changes from revision 1

1. **Historical replication and "same confirmation path" removed** (as B-1a change 1). The
   continue rule "volatility partial t ≥ 2 to go to replication" is replaced by section 8.
2. **Primary test revised before any outcome.** Revision 1 used a monthly cross-sectional slope
   with a Newey-West mean. 10-K origins cluster in February to April, so most months have too few
   events for a cross-section, and months with few events would get equal weight. The pooled
   month-fixed-effects regression with Driscoll-Kraay errors uses every event and handles the same
   dependence. Revision 1's test is kept as a sensitivity.
3. **HAR specified.** Revision 1 named the Stage 1 H-3 firm-level estimator. Revision 2 uses HAR
   inputs as pooled regressors, because a per-firm expanding fit cannot start in 2017 without
   pre-2017 outcome history inside the discovery estimand.
4. **Forecast comparison added** (section 6), with its inferential loss chosen on synthetic data
   only.
5. **The 2021 rule replaced.** Revision 1 reported the test without 2021 if the 2021 median new share
   exceeded twice the 2017-2019 median. Revision 2 always reports before and after the Regulation
   S-K date, and always shows yearly slopes, which needs no data-dependent trigger.
6. **Unique-sentence counting and the denominator stated** (section 3).
7. **Outcome accounting stated:** at least 21 observed returns, otherwise counted as missing, never
   imputed.
8. **Student t references** for few time clusters (about 59 origin months, uneven).
9. **Revision 3: issuer-clustered test required to agree** (as B-1a change 9). Revision 2 used it
   only as an eligibility check. The synthetic null check showed the B-1a and B-1b rules together
   rejecting at least one true null in 10% of worlds against 5%; requiring it brings that to 5%.

10. **Revision 3.1 (before the independent validation)**, as B-1a change 10: robust equivalence;
    a missing p counts as 1 in Holm and BH; the B-1b third inference is unchanged because the
    issuer-clustered t already targets the primary coefficient.

## 13. Freezing record

All four steps below were done on 2026-12-19, plus the combined-filing point-in-time check (`reports/b1/combined_filings_check__20261219-9937b0a1a223.json`); the freeze is ledger row B1-freeze-0001. The real run is the single historical look.

As B-1a section 12. The 200-replication null run is done (section 9).
