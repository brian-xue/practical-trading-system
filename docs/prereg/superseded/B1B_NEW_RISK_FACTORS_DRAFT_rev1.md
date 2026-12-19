# B-1b New risk-factor disclosure (10-K Item 1A): pre-registration DRAFT

Status: **DRAFT 1, 2026-12-18, for Brian's review. Not frozen; nothing runs.** No return, realised
volatility outcome or text-feature-against-outcome statistic has been read for any filing-text
family. This draft follows the B-1b design in TRACK_B_FILING_TEXT_PILOT (Drive, revision 5,
section 3), changed only for what B-0 measured; changes are marked **[change]** and listed in
section 8.

## 1. Hypothesis and mechanism

**H-B1b (primary for B-1b: risk).** Among S&P 500 members, a larger share of new sentences in a
firm's 10-K Item 1A, relative to its prior 10-K, predicts higher realised volatility over the next
quarter, beyond a HAR forecast. A newly added risk disclosure reveals a risk that management now
judges material (Kravet and Muslu 2013; Campbell, Chen, Dhaliwal, Lu and Steele 2014).

**H-B1b-r (secondary: return).** The same measure predicts lower next-month returns if investors
under-react (Cohen, Malloy and Nguyen 2020 find Item 1A changes carry the strongest signal). A
return result alone cannot move forward unless it survives the B-1 secondary correction.

The volatility outcome is expected to be the stronger one; a volatility result is useful for
position sizing and Track D even if the return result is null.

## 2. Data and point-in-time construction

As B-1a (`B1A_DISCLOSURE_SIMILARITY_DRAFT.md`, section 2): point-in-time S&P 500 members, original
10-K filings only, first usable one session after acceptance (UTC-corrected), parser v3 frozen
(SHA-256 `ec8181f5...df076`), status ok only, prior comparable 10-K, rolling 3-year point-in-time
boilerplate removed using the corpus as of the current filing, numbers masked, as-of SIC.

- **Section.** 10-K Item 1A only **[change]**. 10-Q Part II Item 1A is excluded as text: about 30%
  of those sections carry text, a third say "no material change", and 2020 alone reaches 78%
  (B-0). Whether a 10-Q updates its risk factors at all may be reported as a descriptive flag,
  not tested.

## 3. Measure [change: computed on parser v3 sentences]

- **New-sentence share.** The share of the current Item 1A's sentences (at least 6 words, after
  boilerplate removal and number masking) that do not appear in the prior 10-K's Item 1A, from
  `pts.text.measures`. Sentences are split on v3 text, in which a sentence is no longer cut at HTML
  source line breaks (DQ-31).
- **Why the parser matters most here.** Under v1, source line breaks split sentences, and a
  re-flowed HTML file the next year split them elsewhere, so unchanged sentences looked new: the
  median new-sentence share was 0.723 under v1 and 0.589 under v2, with a Spearman correlation of
  only 0.73 between them (`reports/b0/parser_impact__20261216-5cad21be81a9.json`). The v2-to-v3
  change is in `reports/b0/parser_v3_report.md`. B-1b uses v3 only and reports the v2 measure as a
  parser sensitivity; no v1 feature is used.
- **Sensitivities.** Removed-sentence share; 1 minus Jaccard similarity of sentence sets; new share
  without boilerplate removal.
- **Regulatory breaks.** Regulation S-K modernisation (effective 9 November 2020) added a
  risk-factor summary and encouraged headings, so many 2021 "new" sentences are reorganisation.
  The measure is ranked within filing-quarter cohorts, and 2020 (pandemic risks) and 2021 are
  reported separately as well as pooled. If the 2021 cohort's median new share is more than twice
  the 2017-2019 median, the primary test is also reported without 2021 (both fixed now; the primary
  remains the pooled test).

## 4. Tests

- **Volatility (primary for B-1b).** Outcome: realised volatility over the 63 sessions after the
  first usable session, from daily total returns. Model: a firm-level HAR forecast (daily, weekly,
  monthly realised volatility as of the first usable session), the Stage 1 H-3 estimator
  (`src/pts/forecast/vol.py`, HAR fitted on an expanding window),
  plus the new-sentence rank. Test: one-sided Newey-West t on the monthly cross-sectional slope of
  the rank, controlling for the HAR forecast. Continue rule: partial t >= 2.0.
- **Return (secondary).** One-sided Newey-West test that the monthly partial rank IC between the
  new-share rank (higher share, lower expected return, so the rank is reversed) and next-month
  return is positive, after the eight E-1 price features, the A-2 fundamentals and the B-1a
  similarity.
- **Multiplicity.** Benjamini-Hochberg across the B-1 secondaries at q <= 0.10.
- **Block and power.** Discovery 2017-2021, once; same confirmation path and pooling rule as B-1a.
  About 500 10-Ks a year give roughly 2,500 filings in discovery; the realised power for the
  volatility slope is computed from the HAR residual dispersion on pre-2017 data that involves no
  text feature, and reported before the run.

## 5. Continue and stop rules

- **Continue** to the replication block only if the volatility partial t >= 2.0 after HAR on
  discovery.
- **Stop** if the volatility partial t < 1.0 or the sign is reversed. A return result alone is
  reported and cannot move forward unless it passes the BH correction.

## 6. Coverage

10-K Item 1A status ok: 95.74% under v3 at 150 companies (B-0, unchanged from v2;
`reports/b0/parser_impact__20261216-5cad21be81a9__v2_v3.json`); year-over-year pairs with a measure
are reported before the run. Firms without a usable Item 1A in
both filings of a pair have no measure and are not ranked; rates by year and SIC division are
reported. Quality flags are reported, never used to exclude.

## 7. What B-1b does not do

No heading-level parsing (headings were not validated in B-0; sentence sets were). No tone,
language model or peer-relative measure. No change to any threshold after an outcome is read.

## 8. Changes from the Track B design, for Brian to accept or reject

1. 10-K Item 1A only; 10-Q Item 1A dropped as text.
2. The measure is computed on parser v3 sentences, with the parser-version sensitivity reported.
3. A fixed rule for reporting the 2021 reorganisation cohort.
4. The volatility outcome window fixed at 63 sessions after the first usable session.

## 9. Before freezing

As B-1a section 10, plus the HAR specification file (lags, estimation window, winsorisation) taken
from the Stage 1 H-3 code and hashed in the config.
