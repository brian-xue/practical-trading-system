# B-1a Year-over-year disclosure similarity ("lazy prices"): pre-registration DRAFT

Status: **DRAFT 1, 2026-12-18, for Brian's review. Not frozen; nothing runs.** No return, price
outcome or text-feature-against-return statistic has been read for any filing-text family
(period registry: no text family has any access). This draft follows the B-1a design in
TRACK_B_FILING_TEXT_PILOT (Drive, revision 5, section 3), changed only for what B-0 measured about
extraction, coverage and point-in-time construction. Each change from that design is marked
**[change]** and listed in section 9 for Brian to accept or reject.

## 1. Hypothesis and mechanism

**H-B1a.** Among S&P 500 members, firms whose new periodic filing is less similar to their prior
comparable filing ("changers") have lower subsequent returns than firms whose filing is nearly
unchanged. Mechanism (Cohen, Malloy and Nguyen 2020): firms rarely rewrite their filings; a
rewrite often carries bad news; investors under-react because the change is hard to find in a
long, mostly unchanged document. The published effect is mostly on the short side; their sample ends
in 2014, and McLean and Pontiff (2016) suggest about 30% decay after publication. A
realistic shrunk partial rank IC is 0.01 to 0.02.

## 2. Data and point-in-time construction

- **Universe.** Point-in-time S&P 500 members (the A-3 membership file), at each month end.
- **Documents.** Original 10-K and 10-Q filings (amendments are separate later events and never
  replace the original). Each is first usable at the open of the first session after its SEC
  acceptance time plus one session (primary), plus two sessions (sensitivity); acceptance time is
  read as UTC and converted to New York time (DQ-13), with the early-close calendar.
- **Sections, parser v3 frozen [change].** `pts.text.sections` version `sections-v3`, module
  SHA-256 `ec8181f5a36d540f4827c2e744a208b5932b9d24295465c245439c060c4df076`
  (`reports/b0/parser_v3_freeze.json`). 10-K: Item 7 MD&A and Item 1A; 10-Q: Part I Item 2 MD&A.
  10-Q Part II Item 1A is excluded as text (about 30% of sections carry text; B-0). A section
  counts only with status ok (at least 250 words). B-0 validated these sections (pilot 28/30 under
  v1 with its two failures fixed; fresh 28/30 under v2; Amendment 7 check 15/15 under v3); it did
  not validate full-document text, which also carries exhibits and financial tables.
- **Prior comparable filing.** The firm's previous original filing of the same form type and
  fiscal period type (10-K to prior 10-K; 10-Q to the 10-Q for the same fiscal quarter a year
  earlier), as `pts.text.filings.prior_comparable` defines it.
- **Boilerplate.** Sentences used by at least 5 distinct companies in filings accepted strictly
  before the current filing, within a rolling 3-year window (`pts.text.pit.BoilerplateIndex`), are
  removed from both documents of a pair, using the corpus as of the current filing (Amendment 1).
  Numbers are masked.
- **Industry.** As-of SIC from FSDS (`pts.data.sic.pit_sic`), never today's SIC.

## 3. Signal [change: section-level primary; similarity measure named]

- **Primary measure.** For each filing, the cosine similarity between the term-frequency vectors of
  the current and prior comparable section, **stop words removed**, after boilerplate removal and
  number masking. 10-K: MD&A and Item 1A each, combined as the word-weighted mean of the sections
  present in both filings; 10-Q: MD&A. Rationale (TEXT_POINT_IN_TIME_AUDIT 3D): raw term-frequency
  cosine is dominated by function words (unrelated companies already score 0.895; without stop
  words 0.470), so the stop-word-free cosine separates firm-specific change better. Named now,
  before any return is read (B-0 gate 3a).
- **Sensitivities (reported, cannot replace the primary).** Raw TF cosine (the B-0 and original
  paper measure); point-in-time TF-IDF cosine; full-document similarity; each section alone; parser
  v2 instead of v3 (the parser-version sensitivity; section 7).
- **Ranking.** Each month end, the latest usable filing's similarity per firm (a 10-K is carried for
  at most 12 months, a 10-Q for at most 4), ranked cross-sectionally among firms with a value, as
  of that date (`asof_rank`). Ranks are computed within filing-quarter cohorts and pooled, so the
  2020 Regulation S-K change (effective 9 November 2020) cannot read as news; 2021 10-Ks are also
  reported separately.

## 4. Tests

- **Information test (primary).** One-sided Newey-West test (as in A-3) that the mean monthly partial
  rank IC between the similarity rank and next-month total return is positive. Partial means after
  the eight E-1 price features and the A-2 fundamentals (gross profitability, ROA, net share issuance,
  book-to-market), as in A-3. Rule: p < 0.05.
- **Economic test (secondary).** A tilt portfolio toward high similarity against scored equal
  weight, as A-3, full costs. One-sided test of active return against a 0.10% a month margin; TOST
  for equivalence. Reported with factor exposures, a sector-neutral version, SPY and RSP, and the
  deflated Sharpe ratio.
- **Block.** Discovery on 2017-2021, once. This block lies after the published sample (CMN end in
  2014). Replication on 2012-2016 (inside the published sample, so project-uninspected but not
  post-publication) only if the continue rule passes and the history panel exists; the locked
  2022-2026 block only after that. Whether to pool the two confirmation blocks is fixed before the
  first is read.
- **Power.** Monthly IC volatility about 0.079 (A-3), so 60 months give a standard error near
  0.010: IC 0.02 has well under 50% power. Discovery is a feasibility-tier test: a pass is a lead,
  a fail reads "not established on 2017-2021 at the power available".

## 5. Continue and stop rules

- **Continue** if the discovery partial IC is positive with t >= 2.0 and, after empirical-Bayes
  shrinkage over the B-1 family, the replication block has at least 80% power.
- **Stop** if the partial IC t is below 1.0 or its sign is reversed; the direction is recorded as
  null, with no variants tried.

## 6. Coverage and missing data (from B-0, 150 companies, v3)

Status ok under v3 at 150 companies: 10-K MD&A 89.9% (by-reference MD&As in Exhibit 13 are not
ok), 10-K Item 1A 95.7%, 10-Q MD&A 95.3%; year-over-year change coverage 86.1% of pairs
(`reports/b0/parser_impact__20261216-5cad21be81a9__v2_v3.json`,
`reports/b0/v3_readiness/`). The share of firm-months with a signal is reported again on the B-1
corpus before the run. A firm-month without a usable filing has no signal and is not ranked; it
is not filled. Missing-signal rates are reported by year and SIC division. Quality flags
(`pts.text.quality`) are reported for the signal sample and never used to exclude a filing.

## 7. Known extraction sensitivity (preserved from B-0)

Correcting the parser changed the feature ranks substantially although aggregate cosine barely
moved: v1 to v2, cosine Spearman 0.90 within cross-sections and 47% of sections changed decile,
mostly because v1 cut sentences at HTML source line breaks (DQ-31). The v2-to-v3 change is
reported in `reports/b0/parser_v3_report.md`. B-1a therefore (a) uses v3 only, (b) reports the
partial IC under v2 as a sensitivity, and (c) records any difference as parser sensitivity, never
as a result. No v1 feature is used.

## 8. What B-1a does not do

No tone measure (licence undecided), no language model, no industry-relative peer measure (B-1e),
no 10-Q risk-factor text. No threshold or test in this draft changes after any return is read.

## 9. Changes from the Track B design, for Brian to accept or reject

1. Section-level primary (MD&A and Item 1A) instead of full-document similarity, because B-0
   validated sections, not whole documents. Full-document similarity becomes a sensitivity.
2. Stop-word-free TF cosine named as the primary similarity measure (B-0 gate 3a), raw TF and
   TF-IDF as sensitivities.
3. Parser v3, frozen, named by SHA-256; the parser-version sensitivity is reported.
4. 10-Q Part II Item 1A excluded as text.
5. Ranks within filing-quarter cohorts for the 2020 Regulation S-K break.

## 10. Before freezing

- Brian's review of this draft (Track B gate 7).
- The B-1 corpus (all S&P 500 members' 10-K and 10-Q filings 2008-2021, about 28,000 documents)
  fetched and parsed with v3; storage and time against the approved limits; the four-window
  look-ahead comparison and the boilerplate scale recomputed on it (B-0 gate 2) and stated here.
- Config file with hash, the run script's preflight checks, and ledger rows, as for C-1.
