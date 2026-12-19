# B-1a Year-over-year disclosure similarity ("lazy prices"): pre-registration (frozen revision 3.1)

Status: **FROZEN 2026-12-19, revision 3.1** (approved by Brian 2026-12-19 16:03Z). At freezing no
return, price outcome or text-feature-against-return statistic has been read for any filing-text
family (period registry: no text family has any access). Revision 1 (2026-12-18, by the local
agent) is kept at `docs/prereg/superseded/B1A_DISCLOSURE_SIMILARITY_DRAFT_rev1.md` and revision 2
(earlier the same day) at `..._rev2.md`, revision 3 at `..._rev3.md`. Section 11 lists every change and why; revision 3 changed
only the inference rule (change 9), after a 200-replication synthetic null check; revision 3.1 (change 10) aims the issuer-aware
test at the primary estimand, makes equivalence robust and keeps the family size fixed, before the independent validation
(`docs/prereg/B1_VALIDATION_DESIGN.md`). The machine-readable version of everything below is
`configs/experiments/b1_primary.yaml`; the code is `scripts/b1_run.py` and `src/pts/text/b1_*.py`.

config sha256: `5325cc99621805b23280e3bb6bc69e5a3c8ef15c8c05fb8bf895e64942150699`

Bound inputs: text corpus `20261219-9937b0a1a223`, facts `20261216-5cad21be81a9`, prices `20261218-9f8669cb0850`, aux `20261216-68454a05e4e7`; signal set `750e6b2799bd4e2161394b38f60636b37781cb1498824ceb85bc9022c1cc14fa`, event set `856d7681113c23f8b0e7c33c4e2e230e0c8da0cb5d556a892f5fe70424778dc0` (inputs report `reports/b1/inputs__20261219-9937b0a1a223.json`). This file's own SHA-256 is in the ledger row B1-freeze-0001 and is given to `scripts/b1_run.py real` on the command line.

## 1. Hypothesis and mechanism

**H-B1a.** Among point-in-time S&P 500 members, firms whose latest periodic filing is more similar
to their prior comparable filing have higher next-month returns than firms whose filing changed
more, after conventional price and fundamental characteristics. Mechanism (Cohen, Malloy and
Nguyen 2020): firms rarely rewrite filings, a rewrite often carries bad news, and investors
under-react because the change is hard to find. Their sample ends in 2014; McLean and Pontiff
(2016) suggest about 30% post-publication decay. A realistic partial rank IC is 0.01 to 0.02.

Direction is fixed: higher similarity, higher return. One-sided.

## 2. Periods and validation policy

| Use | Period | Status |
|---|---|---|
| Text construction (boilerplate history, comparable prior filings, TF-IDF document frequency) | filings accepted 2012-01-01 to 2021-12-31 | allowed; text only, no return |
| Predictive discovery (signals formed and returns measured) | formation 2017-01-31 to 2021-11-30, returns through 2021-12-31 | the one historical evaluation |
| 2008-2016 price panel | n/a | infeasible on free data; closed, not reopened |
| 2022-2026 | n/a | locked historical validation; not used by any text family |
| Independent confirmation | after a separate forward specification is frozen | prospective only |

- The availability of older SEC text is not evidence that a return panel exists for those years.
  The period registry records this (`TEXT_INPUT_POLICY` in `src/pts/period_registry.py`).
- The corpus fetches text from 2012, not 2008: the boilerplate window is 3 years, so a 2016 prior
  filing needs text from 2013 on. Text from 2008-2011 would change no feature in the discovery
  window.
- There is no historical replication block. A promising discovery result can only become a
  candidate for a separately frozen prospective evaluation (section 7).

## 3. Data and point-in-time construction

- **Universe.** Point-in-time S&P 500 members (the A-3 membership file) at each formation date.
  All members are ranked, financials included (primary); the non-financial complete-case sample is
  a sensitivity. One row per issuer and month (revision 3.1): where an issuer has several listed
  share classes (for example GOOG and GOOGL), only the class with the highest 63-session dollar
  volume at formation is kept (ties and missing values by symbol), for the IC, the inference and
  the economics alike.
- **Documents.** Original 10-K and 10-Q filings. Amendments (10-K/A, 10-Q/A) are never used, never
  replace the original and never serve as a comparable filing.
- **Times.** Acceptance time is read as UTC and converted to New York time (DQ-13), with the
  exchange calendar including early closes and holidays (`pts.data.edgar`).
  - `executable_session`: the first session whose 09:30 open is at least 30 minutes after
    acceptance.
  - `usable_session`: the session after `executable_session` (one full session of processing).
  - A filing enters the signal at the first formation date on or after its `usable_session`.
  - A filing with no acceptance time uses the filing date with the same rule
    (`edgar.date_only_executable`), the most conservative reading.
- **Sections, parser v3 frozen.** `pts.text.sections` version `sections-v3`, module SHA-256
  `ec8181f5a36d540f4827c2e744a208b5932b9d24295465c245439c060c4df076`
  (`reports/b0/parser_v3_freeze.json`). 10-K: Item 7 MD&A and Item 1A. 10-Q: Part I Item 2 MD&A.
  10-Q Part II Item 1A is excluded (about 30% of those sections carry text; B-0). A section counts
  only with status ok (at least 250 words).
- **Comparable prior filing** (`pts.text.filings.prior_comparable`). 10-K: the firm's previous
  original 10-K. 10-Q: the original 10-Q for the same fiscal quarter one year earlier. Only filings
  usable before the current filing's acceptance are eligible.
- **Fiscal-year changes.** A pair whose report dates are more than 45 days away from 365 days apart
  is flagged `fiscal_change` (a fiscal-year change or transition period). The pair is kept in the
  primary and dropped in a sensitivity.
- **Boilerplate.** Sentences used by at least 5 distinct companies in filings accepted strictly
  before the current filing, within a rolling 3-year window, are removed from both documents of a
  pair, using the corpus as of the current filing (B-0 Amendment 1). Appending later filings never
  changes an earlier feature (tested). Numbers are masked.
- **Industry.** As-of SIC from FSDS (`pts.data.sic.pit_sic`), never today's SIC.
- **Prices.** Snapshot `20261218-9f8669cb0850` (patch 2), with `configs/data/price_corrections.yaml`
  and `configs/data/corporate_actions.yaml` applied; both files' hashes are bound at the freeze.

## 4. Signal

- **Filing value.** Cosine similarity between term-frequency vectors of the current and prior
  comparable section, stop words removed, after boilerplate removal and number masking.
  - 10-K: the mean of MD&A and Item 1A similarity, weighted by each section's word count in the
    current filing after boilerplate removal, over the sections present with status ok in both
    filings. One section alone is used if only one pair exists.
  - 10-Q: MD&A similarity.
  - A filing with no section pair has no value. It is not filled and the firm has no signal for as
    long as that filing is its latest.
- **Cohort rank.** Each filing is ranked within its cohort: the same form and the same report-date
  calendar quarter. Only filings usable on or before the formation date take part, so a rank never
  uses a filing that was unavailable then. A cohort with fewer than 30 filings is pooled with the
  previous quarter's cohort; if it still has fewer than 30, its filings have no rank. Ranks lie in
  [-0.5, 0.5]. Ranking within cohorts keeps 10-K and 10-Q levels apart and absorbs disclosure
  shifts that hit every firm at once.
- **Monthly signal.** At each month-end session, each member's signal is the cohort rank of its
  most recent original 10-K or 10-Q usable by that date.
  - Maximum staleness 183 days from `usable_session`. An older filing gives no signal; there is no
    fall-back to an earlier filing.
  - An unchanged filing is carried month to month until a newer filing arrives or it exceeds 183
    days. Each month is one observation. A sensitivity uses only firm-months whose filing first
    became usable in that month (`fresh`).
- **Minimum cross-section.** A month with fewer than 30 names with signal, label and price
  controls is skipped.

## 5. Tests

**Label.** Next-month total return from the formation month-end close to the next month-end
close, from the patched snapshot. Returns after 2021-12-31 are never read (asserted in the code).

**Primary information test.** Each month, the Spearman correlation between next-month return and
the residual of the similarity rank after regressing it on the controls (partial rank IC).
- Price controls (ranks): mom_12_1, mom_6_1, rev_1m, vol_252, vol_63, max_ret_21, high_52w,
  dollar_vol_63.
- Fundamental controls (ranks): gross profitability, ROA, net share issuance, book-to-market, from
  point-in-time XBRL facts. A missing fundamental rank is set to 0 (the cross-sectional median) and
  one missing-indicator column is added. Firms are never dropped for missing fundamentals; a firm
  without price controls is dropped for that month.
- Statistic: one-sided Newey-West t on the mean monthly partial IC, lag 3, p from Student t with
  months minus 1 degrees of freedom. Lag 3 is floor(4(T/100)^(2/9)) for T = 59 months, and covers the
  serial correlation from signals carried for up to 6 months.
- Second inference: a moving-block bootstrap of the monthly ICs (6-month blocks, 10,000 draws,
  seed 20261219), one-sided p.
- Third inference (revision 3.1): issuer x month two-way clustered t of the mean monthly partial
  IC itself (`b1_eval.monthly_ic_twoway`). With the residual and the label ranked and standardised
  within each month, the mean IC is a weighted sum of firm-month products (weight 1/(T N_t)), so its
  variance can be clustered by issuer and by month (Cameron, Gelbach and Miller 2011, ranks treated
  as fixed). The month part is the usual time-series variance; the issuer part sees persistent
  issuer effects that a series of monthly ICs cannot. One-sided p from Student t with min(issuers,
  months) - 1 degrees of freedom. All three must pass (section 6). Revision 3's pooled firm-month
  regression t (raw residual, firm-month weights) estimates a slightly different quantity and is
  kept as a reported diagnostic only.
- About 59 months.

**Economic test (secondary, BH family).** Top fifth by signal, equal weight, minus all names with a
signal at equal weight, rebalanced monthly. Cost: 3 bp half-spread on each side of every change in
active weight. One-sided Newey-West test that the mean net active return exceeds 0.10% a month.
Reported with gross and net means, turnover, cost, break-even half-spread, by-year means.

**Equivalence (revision 3.1).** TOST on the mean partial IC with margin ±0.02, Student t reference,
using the largest of the Newey-West, block-bootstrap and two-way issuer standard errors. If any of them
is missing, equivalence is not shown (stop_insufficient). The Newey-West-only TOST is reported as a diagnostic.

**Reported diagnostics (no decision rides on them except as section 6 says).**
- IC by year (2017-2021) and number of positive years.
- Sensitivities, each with the same test, none can replace the primary: raw TF cosine; point-in-time
  TF-IDF cosine; full-document cosine (full documents carry exhibits and tables and were not
  validated in B-0); MD&A only; Item 1A only; parser v2; sector-neutral ranks (within SIC
  division); fresh filings only; fiscal-change pairs dropped; non-financial complete-case.

## 6. Decision framework

Outcomes are mutually exclusive and assigned by `pts.text.b1_eval.classify`:

| Outcome | Rule |
|---|---|
| stop_equivalent | t < 1 and the robust TOST shows the IC inside ±0.02 |
| stop_insufficient | t < 1 and equivalence not shown. Not evidence of absence |
| inconclusive | t ≥ 1 but not supported: any of the Holm-adjusted primary, bootstrap or issuer-clustered p ≥ 0.05 |
| supported_small | all three pass after Holm; net active return point estimate below 0.10% a month |
| supported_meaningful | all three pass and the net point estimate reaches 0.10% a month, but an eligibility check fails |
| eligible_prospective | supported_meaningful and every eligibility check passes |

- **Eligibility checks:** two-way issuer t (the third inference) ≥ 1.645; positive IC in at least 3 of 5 years; the net
  economic secondary passes after BH.
- **t between 1 and the critical value:** inconclusive, never support and never a stop.
- **Opposite sign:** t < 1 is a stop for the registered direction. If t ≤ −1.645 it is flagged as
  `opposite_sign_beyond_critical`. It is never turned into a reversed strategy; it can only seed a
  new, separately frozen hypothesis.
- **Significant but small:** supported_small. A point estimate above 0.10% is not the same as
  evidence that the true effect exceeds 0.10%. The one-sided p of "net return > 0.10%" is reported
  as `threshold_p` and `threshold_exceeded_with_confidence`, separately from the point-estimate
  rule.
- **Evidence levels.**
  - Level 0: stop or inconclusive.
  - Level 1: statistically supported predictive information.
  - Level 2a: economically meaningful historical net return.
  - Level 2b: eligible for a prospective evaluation.
  - Level 3, independently demonstrated profitability, is never reached from history. It needs a
    separately frozen prospective record.
- **What eligible_prospective permits:** drafting a forward specification for Brian's approval.
  Nothing else.

## 7. Hypothesis family and multiple testing

- **Primary family:** {B-1a, B-1b volatility}. Two separate scientific claims (returns,
  volatility) tested once on the same discovery window. Holm at family-wise 0.05, one-sided, applied
  separately to the primary, the bootstrap and the issuer-clustered p-values; a hypothesis is
  supported only if all three Holm decisions pass (revision 3). A missing or undefined p counts as 1
  in Holm and in BH (revision 3.1), so a failed computation never shrinks a family.
- **Secondary family:** {B-1b return, B-1b forecast out-of-sample, B-1a net economic}.
  Benjamini-Hochberg at q 0.10. A secondary can never rescue a failed primary.
- **Sensitivities and diagnostics** are not tested for decisions and are not corrected.
- **Why this family:** B-1a and B-1b make different claims about different outcomes, so neither
  is a robustness check of the other; one Holm family keeps the chance of any false primary claim
  at 5%. The secondaries are claims about magnitude or usefulness that only matter if a primary
  holds, so a false discovery rate fits them.

## 8. Power (analytic; assumptions stated; computed before any outcome)

Monthly partial-IC standard deviation 0.079 (A-3 calibration on the same universe), 59 months,
one-sided α = 0.025 (the first Holm step).

| Serial-correlation inflation | SE | MDE at 80% | Power at IC 0.01 | 0.02 | 0.03 | TOST pass if IC = 0 |
|---|---|---|---|---|---|---|
| 1.0 | 0.0103 | 0.029 | 0.16 | 0.49 | 0.83 | 0.24 |
| 1.2 | 0.0123 | 0.035 | 0.13 | 0.37 | 0.68 | 0.00 |

- B-1a is underpowered for the realistic effect of 0.01 to 0.02. The likely honest outcomes are
  inconclusive or stop_insufficient; equivalence at ±0.02 is unlikely to be shown even if the true
  IC is 0.
- That is accepted, not fixed by relaxing thresholds. The admission MDE for event studies (1.0%)
  does not apply to an IC test; this table is the B-1a admission evidence.
- **Synthetic Monte Carlo** of the actual pipeline, 200 replications per world, 199 bootstrap
  draws, seeds 1101-1300 (`reports/b1/synthetic/b1_primary__synthetic__seed101.json`,
  `reports/b1/synthetic/NULL_SIZE_CHECK.md`). Rejection rates after Holm at family-wise 0.05:

  | Rule | Null B-1a | Null B-1b | Null family (nominal 0.05) | Planted B-1a | Planted B-1b |
  |---|---|---|---|---|---|
  | analytic test alone | 0.060 | 0.070 | 0.125 | 0.950 | 1.000 |
  | analytic and bootstrap (revision 2) | 0.060 | 0.040 | 0.100 | 0.930 | 1.000 |
  | analytic, bootstrap and issuer-clustered (revision 3) | 0.040 | 0.010 | 0.050 | 0.915 | 1.000 |

  - Revision 2's rule falsely rejected at least one primary in 10% of null worlds, twice the
    nominal 5% (20 of 200; binomial 95% interval about 6% to 15%). Revision 3 holds the family at
    5% (10 of 200) and costs about 1.5 points of power in the planted world.
  - Longer Newey-West lags do not fix it: B-1a null rejection was 6.0%, 7.5% and 8.5% at lags 3, 6
    and 12, and the null IC autocorrelation is near zero (−0.03 at lag 1).
  - **Correction (revision 3.1).** Revision 3 attributed the excess to a constant per-world offset
    from persistent issuer effects. Follow-up measurements on the same seeds do not support that:
    the excess is unchanged with no issuer effect, and it disappears when the same worlds get fresh
    labels (`reports/b1/validation/REV2_DIAGNOSIS.md`). The likeliest explanation is Monte Carlo
    variation in 200 worlds plus a small downward bias of the Newey-West SE. The independent
    validation (1,000 new null worlds) reports revision 2's rule next to the locked one.
  - B-1a alone under revision 3 is 4.0% (8 of 200; interval about 2% to 8%), still above 2.5% in
    point estimate; the family-wise rate is the controlled quantity.
  - The planted world (partial IC about 0.045) is far stronger than the realistic 0.01 to 0.02, so
    the table above, not these simulations, is the power evidence. The synthetic worlds check the
    code and the rule's size under one dependence model; real dependence may differ.
- **Independent validation of revision 3.1 (simulated, 2026-12-19;
  `reports/b1/validation/VALIDATION_REPORT.md`).** Rule locked before the run, 6,200 new worlds,
  all six pre-set pass marks met. Family-wise false support 3.1% (1,000 baseline worlds); B-1a
  alone 1.9%. Power of the complete rule at 450 firms: statistical support 16%, 31%, 70% and 99.5%
  at IC 0.005, 0.01, 0.015 and 0.03 (67% at 0.02 with 300 firms); prospective eligibility 1%, 4%,
  25%, 35% and 94.5%. These replace the analytic table above as the power evidence, under the
  generator's assumptions.
- The effective sample size is mostly the number of months (59), not firm-months: one IC per month
  absorbs common shocks. It is not fully independent of issuers, though: with strong persistent
  issuer effects the time-series SEs were about 20% too small in the validation, which is what the
  two-way leg corrects.

## 9. Regulatory and market breaks

- **Regulation S-K modernisation (effective 9 November 2020).** It changed Item 1A (summaries,
  headings) and MD&A for filings after that date, so many filings look less similar to their
  priors without news. Within-cohort ranking compares each filing only with filings of the same
  form and report quarter, so a change that hits the whole cohort shifts no rank. IC by year shows
  2021 separately.
- **COVID-19 (2020).** No months are excluded and no special rule applies; 2020 appears in the
  by-year IC and in the positive-years check. Excluding it after the fact would be a choice made
  with knowledge of the period.

## 10. Coverage and missing data (from B-0, 150 companies, v3)

- Status ok: 10-K MD&A 89.9% (MD&As incorporated by reference to Exhibit 13 are not ok), 10-K
  Item 1A 95.7%, 10-Q MD&A 95.3%.
- Year-over-year pairs with a measure: 86.1%.
- The full-corpus readiness report (`reports/b1/corpus_readiness__<snapshot>.md`) restates these on
  all members before the freeze.
- Missing-signal rates are reported by year, form and SIC division. Quality flags are reported and
  never used to exclude a filing.

**Known extraction sensitivity (preserved from B-0).**
- v1 to v2: aggregate cosine barely moved, but 47% of sections changed cosine decile and 70%
  changed new-sentence-share decile, mainly because v1 cut sentences at HTML source line breaks
  (DQ-31).
- v2 to v3: 0.48% and 0.41%.
- B-1a uses v3 only, reports v2 as a sensitivity, and records any difference as parser sensitivity,
  never as a result.

## 11. Changes from revision 1

1. **Historical replication removed.** Revision 1 planned replication on 2012-2016, then the locked
   2022-2026 block, and a rule for pooling the two. Both conflict with the approved policy: the
   2008-2016 price panel is closed as infeasible, 2022-2026 is locked, and confirmation is
   prospective only (Brian, 2026-12-17 and 2026-12-19). Section 2 replaces them.
2. **Continue/stop rules replaced.** Revision 1's "continue if t ≥ 2 and replication has 80% power;
   stop if t < 1" depended on the removed replication and left t between 1 and 2 undefined, and
   mixed a p < 0.05 rule with a t ≥ 2 rule. Section 6 gives one complete framework.
3. **Staleness.** Revision 1 carried a 10-K for 12 months and a 10-Q for 4. Revision 2 uses the
   latest filing of either form, at most 183 days old, with no fall-back. A 10-Q normally replaces
   the 10-K within about 3 months, so a 12-month carry would mostly never bind and would keep a
   stale 10-K for firms whose 10-Qs failed to parse.
4. **Cohort definition fixed:** form and report-date quarter, pooled with the previous quarter below
   30, ranked only among filings usable by the formation date.
5. **Universe and controls specified:** all members ranked; missing fundamentals set to the median
   with an indicator; non-financial complete-case as a sensitivity.
6. **Inference specified:** Student t references, Newey-West lag justified, block bootstrap
   required to agree, Holm over the two primaries.
7. **Dropped sensitivity:** revision 1's "usable two sessions after acceptance" sensitivity. With
   month-end formation it would move only filings usable in a month's last session, and the
   primary already waits 30 minutes plus a full session.
8. **2021 separate reporting** is kept as the by-year IC; the Regulation S-K and COVID treatment is
   stated in section 9.
9. **Revision 3: issuer-clustered test required to agree.** The 200-replication synthetic null
   check (section 8) showed revision 2's analytic-plus-bootstrap rule rejecting a true null primary
   in 10% of worlds against a nominal 5%. Both of its tests resample or weight by month and miss a
   persistent issuer effect. Requiring the issuer-clustered test as a third agreeing inference
   brings the family to 5%. Measured on synthetic data only; no outcome was read. The
   issuer-clustered eligibility check (t ≥ 1.645) stays and is now implied.

10. **Revision 3.1 (before the independent validation).** (a) The third B-1a inference targets
    the primary estimand: a two-way issuer x month clustered t of the mean monthly IC replaces the
    pooled firm-month regression t, which weights firm-months instead of months and uses the raw
    residual; the pooled t stays as a diagnostic. (b) Equivalence needs TOST to pass with the
    largest available SE (Newey-West, bootstrap, two-way issuer), so an understated time-series SE
    cannot produce stop_equivalent. (c) A missing p counts as 1 in Holm and BH instead of being
    dropped (a confirmed code defect). (d) The revision 3 explanation of the 200-world result is
    corrected (section 8). Decided before any validation replication; no outcome was read.
    (e) Added during the code audit, after the lock: one row per issuer and month (section 3).
    The code counted each listed share class of one issuer separately in the IC while the
    economics already kept one; both now keep the most liquid class. It has no effect on the
    synthetic validation worlds, which have one row per issuer and month.

## 12. Freezing record

All four steps below were done on 2026-12-19, plus the combined-filing point-in-time check (`reports/b1/combined_filings_check__20261219-9937b0a1a223.json`); the freeze is ledger row B1-freeze-0001. The real run is the single historical look.

1. Brian's review of this revision and of the independent validation report
   (`reports/b1/validation/VALIDATION_REPORT.md`).
2. The full corpus built on the Mac (`scripts/b1_corpus.py`) and its readiness report read against
   the B-0 thresholds (no new thresholds).
3. `scripts/b1_run.py inputs` passing, then the exact corpus and facts snapshot ids and the binding
   hashes (signal set, event set, price corrections, corporate actions) written into the config.
4. Freeze: this file's SHA-256 and the config SHA-256 recorded in the ledger. The real run is a
   separate approval.
