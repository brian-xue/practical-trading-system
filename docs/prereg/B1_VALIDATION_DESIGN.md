# B-1 independent Monte Carlo validation: pre-registered design

Status: **written and committed before any validation replication was run** (2026-12-19). It
locks the decision rule being validated, the scenarios, their parameters, the seeds and the
acceptance criteria. No real filing-text feature has been compared with any return or volatility
outcome; every number this design produces comes from synthetic worlds.

Code: `scripts/b1_validate.py` (calibrate, run, summarize). Each replication builds a synthetic
world and runs the production functions `run_b1a`, `run_b1b`, `run_b1b_return` and `decide` from
`src/pts/text/b1_pipeline.py` with the locked configuration (`configs/experiments/b1_primary.yaml`,
synthetic control columns substituted by `scripts/b1_run.py synthetic_cfg`). Outputs:
`reports/b1/validation/` (calibration, raw rows per scenario, summary, report).

## 1. The locked rule (draft revision 3.1)

Revision 3 as Brian approved it on 2026-12-19, with three changes made before this validation and
for reasons stated here, not after seeing any validation result:

1. **B-1a issuer-aware test on the primary estimand.** Revision 3's third B-1a test was the
   issuer-clustered t of a pooled firm-month regression. That regression estimates a different
   quantity from the primary statistic: it uses the raw residual rather than its rank, weights every
   firm-month equally rather than every month equally, and so drifts from the mean monthly IC when
   the number of names changes. Revision 3.1 uses instead an issuer x month two-way clustered
   standard error of the equal-weighted mean of monthly partial Spearman ICs itself
   (`b1_eval.monthly_ic_twoway`; t reference with min(issuers, months) - 1 degrees of freedom).
   With ranks standardised within each month the mean IC is a weighted sum of firm-month products,
   so its variance can be clustered exactly like a regression coefficient's. The month part equals
   the usual time-series variance; the issuer part captures persistent issuer effects. The pooled
   regression stays in the report as a diagnostic. The eligibility check "issuer t >= 1.645" uses
   the same revision 3.1 statistic. B-1b's third test is unchanged (issuer-clustered t of the same
   within estimator, which already targets B-1b's primary coefficient).
2. **Dependence-robust equivalence.** stop_equivalent now needs TOST to pass with the largest of
   the available standard errors: for B-1a Newey-West, block bootstrap and the two-way issuer SE;
   for B-1b Driscoll-Kraay, block bootstrap, issuer-clustered and issuer x quarter. If any of them
   is missing, equivalence is not shown and the outcome is stop_insufficient. An understated
   time-series SE alone can no longer produce a claim of absence.
3. **The family is preserved.** A missing or undefined p (a failed computation) now counts as 1
   in Holm and in Benjamini-Hochberg instead of being dropped, so the other hypothesis is never
   tested against a smaller family (a confirmed defect: `primary_family` and the secondary BH
   skipped None, and a NaN would have broken Holm's ordering).

Unchanged: Holm at family-wise 0.05 over {B-1a, B-1b}, applied separately to the analytic,
bootstrap and issuer-aware p-values, all three required; the t >= 1 gate; the economic thresholds
(B-1a 0.10% a month net; B-1b 0.10); the TOST margins (B-1a ±0.02 IC; B-1b ±0.10); eligibility
checks; secondary family BH q 0.10; 10,000 production bootstrap draws, seed 20261219.

Configuration keys: `inference.b1a_issuer_test: monthly_ic_twoway`, `inference.robust_tost: true`.
The config SHA-256 and the code commit are those of the commit that adds this file; the summary
records the config SHA-256 again and the run refuses nothing silently.

## 2. What the revision 2 diagnosis got wrong

Revision 3 was motivated by 200 synthetic null worlds (seeds 1101-1300) in which revision 2's rule
falsely supported at least one primary in 10% of worlds. The drafts and the SP-36 note attributed
this to a persistent issuer effect. Follow-up diagnostics on the same development seeds
(`reports/b1/validation/REV2_DIAGNOSIS.md`) do not support that explanation:

- Measured: the B-1a null rejection rate and the spread of the t statistic are unchanged when the
  issuer effect is removed (issuer sd 0, 0.004 and 0.012 give t sd 1.26, 1.27, 1.26 and rejection
  5.5%, 6.0%, 6.0%).
- Measured: conditional on a world's signal, redrawing its labels 300 times gives a calibrated
  test; in the same 200 worlds the cross-world sd of the mean IC is 0.0091 with the original
  return stream and 0.0078-0.0080 with fresh labels or an unrelated stream. Excess variance that
  appears only with one particular set of random draws is the signature of sampling variation,
  not of a dependence structure.
- Measured: the 200-replication harness reused random streams across replications (world i's
  return stream was world i+1's filing stream; each world's bootstrap reused its filing stream).
  That does not bias any single world but makes replications less independent than they look.
- Interpretation (not established): the 10% was most likely Monte Carlo variation in a small
  sample (20 of 200; binomial interval 6% to 15%) plus the small downward bias of a Newey-West SE
  with about 60 months. This validation settles it: it reports the revision 2 and revision 3 rules
  on the same new worlds as the locked rule.

Revision 3.1's extra test is kept regardless, as Brian approved, because persistent issuer effects
are real in equity panels even if this synthetic world did not show them, and the issuer-aware test
is the only one of the three that can see them.

## 3. Seeds

- Validation replication i of scenario k: seed `10,000,000 + 1,000,000 k + 1,000 i`. Each world's
  streams use offsets below 1,000 (filings +0, returns +1, B-1b return control +9, B-1b world
  +100, B-1a bootstrap +500, B-1b bootstrap +600, sub-streams [seed, 11..14]), so no stream is
  reused within or across replications.
- Calibration: `9,000,000 + 1,000 i` (B-1a) and `9,500,000 + 1,000 i` (B-1b), i < 40.
- Disjoint from every earlier seed: tests (small integers), synthetic reports 7, 11, 20-35, 101,
  1101-1300 (plus offsets up to +100), C-1 and Stage 1 seeds (20261216-20261219).
- D0 reruns the first 200 worlds of S0 (same seeds) at 10,000 draws.

## 4. Scenarios

Effects are set on the estimands. Calibration (`calibrate`, own seeds, no inference used):
mean monthly partial IC per unit of the generator's return loading, and B-1b's beta_x as a
function of the generator's effect parameter (interpolated on a grid). Achieved effects are
reported from the replications themselves.

| Scenario | Reps | B-1a target IC | B-1b target beta | Dependence or design |
|---|---|---|---|---|
| S0 baseline null | 1,000 | 0 | 0 | baseline generator (300 firms) |
| S1 partial null | 400 | 0.02 | 0 | B-1b true null |
| S2 partial null | 400 | 0 | 0.10 | B-1a true null |
| S3 weak issuer | 300 | 0 | 0 | no issuer return effect; issuer volatility sd 0.15 |
| S4 strong issuer | 300 | 0 | 0 | issuer return sd 0.02 and persistent firm signal sd 0.08; issuer volatility sd 0.6 and persistent firm part of the new share sd 0.3 |
| S5 industry | 300 | 0 | 0 | 11 industries: monthly industry return shock sd 0.03, industry signal offset sd 0.05; industry volatility factor (AR 0.985, sd 0.04), industry part of the new share sd 0.2 |
| S6 time-varying volatility | 300 | 0 | 0 | B-1a market and idiosyncratic volatility follow one log AR(1) regime with a 2020 spike; B-1b market volatility innovations doubled |
| S7 unbalanced | 300 | 0 | 0 | 30% of firms enter late, 30% leave early, 10% more signals and 10% of B-1b features missing, 15% of firms stop trading |
| S8 correlated | 300 | 0 | 0 | B-1b new share correlates -0.5 with the B-1a similarity of the same 10-K |
| S9 correlated partial | 300 | 0 | 0.10 | as S8, B-1a true null |
| P1-P4 power | 200 each | 0.005, 0.010, 0.015, 0.030 | 0 | 450 firms (close to the real monthly cross-section) |
| P5-P6 power | 200 each | 0 | 0.05, 0.15 | 450 firms |
| T1 boundary | 300 | -0.02 | -0.10 | baseline |
| T2 beyond boundary | 300 | -0.025 | -0.125 | baseline |
| T3 boundary, strong issuer | 300 | -0.02 | -0.10 | as S4 |
| D0 draw count | 200 | 0 | 0 | S0's first 200 worlds at 10,000 draws |

Bulk replications use 1,999 bootstrap draws. The positive boundaries (+0.02, +0.10) are covered by
S1 and S2: stop_equivalent needs t < 1, which a true effect at the upper boundary almost never
gives, so the false-equivalence risk sits at the lower boundary (T1-T3).

The correlated scenarios correlate the two features at the filing level, as in real data (a filing
that changed a lot tends to add risk factors). They do not correlate the two outcomes; Holm controls
the family under any dependence, so these scenarios check the implementation, not the theorem.

## 5. Acceptance criteria (fixed now)

A support is any of supported_small, supported_meaningful, eligible_prospective. Intervals are
Clopper-Pearson 95%.

- **A1 baseline family-wise rate (S0):** lower bound of the interval for P(any false support) at
  most 0.05, and point estimate at most 0.065.
- **A2 baseline per hypothesis (S0):** lower bound at most 0.05 for each hypothesis.
- **A3 strong control under partial nulls (S1, S2, S9):** for the true-null hypothesis, lower
  bound of P(false support) at most 0.05.
- **A4 alternative dependence (S3-S8):** lower bound of the family-wise rate at most 0.05; a
  point estimate above 0.08 is flagged for caution even if the bound passes.
- **A5 false equivalence (S1 B-1a, S2 B-1b, T1-T3 both):** lower bound of P(stop_equivalent) at
  most 0.05 where the true effect is at or beyond the margin.
- **A6 draw count (D0 vs S0):** both outcomes identical in at least 98% of paired worlds and the
  family-wise rate within 1 point.

If any criterion fails: the failure is documented as found, the rule is **not** re-tuned on these
seeds, and any fix is a separate amendment with a new validation design and new seeds. Power
results (P1-P6, S1, S2) have no pass mark; they are reported as estimates of P(statistical support),
P(passing the economic threshold), P(prospective eligibility), P(inconclusive) and P(a stop,
including stop_equivalent).

## 6. Computation

About 5.5 seconds per replication on one core (world generation dominates), 4 workers: about
6,000 replications in 2.5 hours. The summary reports the elapsed time.

## 7. Limits stated in advance

- Synthetic worlds are stylised. Passing shows the rule controls error under these dependence
  structures, not under every real one.
- The B-1b synthetic sample (300 to 450 firms, about 1,300 to 2,000 eligible events) and its
  residual noise are assumptions; real power can differ.
- B-1a's economic threshold is a net return; its pass rate in the power scenarios depends on the
  generator's return scale, which is an assumption, so P(economic threshold) is illustrative.
