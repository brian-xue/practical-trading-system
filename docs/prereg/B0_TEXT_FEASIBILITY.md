# B-0: filing text feasibility (pre-registration)

Status: fixed 2026-12-17, before the first run. Pipeline measurements only. No price or return
is read, so B-0 is not a trial and adds no ledger row.

## Question
Can we fetch, date and parse 10-K and 10-Q text for a sample of S&P 500 companies well enough
to support a predictive pilot (B-1)? B-0 answers only that. It says nothing about returns.

## Sample and window
- 60 S&P 500 member companies drawn from the XBRL CIK map with seed 20261217.
- 10-K and 10-Q filings (and their amendments, counted separately) filed 2008-01-01 to
  2021-12-31. Nothing from the locked 2022-2026 window is read, not even as text.
- Primary documents fetched once from SEC EDGAR at 5 requests a second into an immutable,
  SHA-256-manifested local store (data/raw/edgar_text/; never committed).

## What is measured
1. Filing counts, amendment share, document format (htm, txt, other) and inline XBRL share by year.
2. Timing: share with an acceptance timestamp, share accepted after 16:00 New York time, filing
   lag from period end.
3. Section extraction: 10-K Item 1A (risk factors) and Item 7 (MD&A); 10-Q Part I Item 2 (MD&A)
   and Part II Item 1A. Status per section: ok (at least 250 words), by_reference,
   no_material_change, not_applicable, short, missing. Rates by form, section and year.
4. Boilerplate: share of sentences removed as text shared by at least 5 companies in the same
   (year, form, section).
5. Year-over-year change measures against the prior comparable original filing: cosine
   similarity (TF on words), Jaccard, share of new sentences, share of removed sentences, log
   length change. Numbers are masked so a changed figure does not make a sentence new.
6. Coverage of the change measures, median cosine by year, Spearman correlations among them.
7. Optional tone measures, only if Brian supplies the Loughran-McDonald dictionary file with
   --lm (licence to be confirmed by him; the file is never committed).
8. Cost: requests, bytes, time, and the projection to the full S&P 500 and to the Russell 2000.

## Pass criteria (all needed before B-1 is pre-registered)
- Acceptance timestamp present for at least 99% of filings.
- 10-K Item 1A ok for at least 85% of 10-Ks filed from fiscal 2006 rules on (2008+ here).
- 10-K Item 7 ok for at least 85% of 10-Ks, excluding by_reference (MD&A in the annual report
  exhibit is counted and reported, not failed).
- 10-Q MD&A ok for at least 80% of 10-Qs.
- Change measures available for at least 80% of original filings after the first year.
- Spot check (data/b0_audit/spot_check.md): of 30 sections read by hand, at least 27 start and
  end at the right headings.
- Projected full S&P 500 run under 12 hours on the Mac and under 50 GB stored.

## If it fails
Report which step failed. A failure in extraction for one section drops that section from B-1;
it does not license tuning against returns. Fixes to the parser use only the spot-check text.

## Amendment 1 (2026-12-17, before the first run): point-in-time corpus statistics
Brian flagged that the first version grouped boilerplate by calendar year, form and section, so a
February filing could lose a sentence because four companies used it later that year. That is
corpus-level look-ahead. Fixed before any run:
- Boilerplate is computed with `src/pts/text/pit.py`. A sentence is boilerplate for a filing only
  if at least 5 companies used it in filings accepted at or before that filing's acceptance time.
  Primary window: the last 3 years (rolling). Expanding and prior-calendar-year windows are
  computed as comparisons. The old calendar-year grouping is computed only as a labelled
  look-ahead comparison, to measure how much it changed the measures.
- The prior comparable filing is transformed with the corpus as of the current filing, so both
  sides of a comparison use one historically available transformation.
- Document frequencies (TF-IDF) and cross-sectional reference sets have the same as-of
  interfaces (`DocFreqIndex`, `asof_cross_section`, `asof_rank`). Vocabulary and normalisation
  are fixed rules (lower case, number masking, word regex) with no fitted parameters.
- Tests (`tests/test_text_pit.py`) show that appending later documents cannot change any earlier
  feature, under each window, and that insertion order does not matter.
- Added to the report: `corpus_window_comparison` (boilerplate share, coverage, median cosine,
  Spearman correlation and 90th-percentile absolute difference of cosine against the primary
  window, and the computing time of each window).
Limitation: with 60 sampled companies, a 5-company threshold finds less boilerplate than it would
across the full S&P 500. The full run in B-1 will report the share at its own scale.

## Amendment 2 (2026-12-17, after the first run, before the hand read)
The first run wrote a spot-check sample of 24 sections, not the 30 this pre-registration names, and
kept it on the Mac only. The rerun writes 30 sections with the same seed and also saves the sheet
as `reports/b0/spot_check__<snapshot>.md` (public SEC filing text), so the hand read can be done
and recorded in the repository. No other part of the run changes.

## Amendment 3 (2026-12-17, audit before any B-1; no prices or returns read)
Measurements only; no pass criterion changes.
- **Storage.** The first run's `bytes_total` was `len(raw)`, the uncompressed size. The store keeps
  gzip files, so `scripts/b0_text_audit.py` measures on-disk bytes from the file system and reports
  raw size, compressed size, the ratio, section and feature storage, and a full S&P 500 projection
  against the 50 GB and 12-hour criteria.
- **Timestamps.** As in C-0 Amendment 3: the acceptance-time reading is chosen against filing dates
  (UTC fits), early closes are honoured, and the after-close share is recomputed.
- **Why cosine is about 0.99.** Text-only decomposition of year-over-year similarity: raw term
  counts, without stopwords, point-in-time TF-IDF, identical-sentence share with and without numbers
  masked, number-only changes, cosine on changed text alone, length ratios, and the same measures
  between different companies as a baseline. No returns are read.
- **Scale.** Boilerplate removal is timed and summarised at 15, 30, 45 and 60 companies to see
  whether its share and cost move with corpus size, before any full-universe run.
- **Hand read.** The 30-section check is recorded in `reports/b0/spot_check_labels__<snapshot>.csv`
  (start_ok, end_ok); the 27-of-30 threshold is unchanged.
- **Industry.** B-0 uses no industry classification. Any industry-relative B-1 measure must use the
  as-of SIC from `pts.data.sic.pit_sic`, never the current code.

## Amendment 4 (2026-12-17, before the run; no prices or returns read)
A boilerplate scale check at 150 companies, fixed before it runs. No earlier criterion changes.
- **Why.** The 60-company curve (Amendment 3) is a lower bound: the 5-company rule finds more
  boilerplate in a larger corpus. The check measures how far the share rises before any B-1 run.
- **Sample.** The 60 pilot companies stay as drawn (seed 20261217). Ninety are added from the
  remaining eligible S&P 500 companies (membership overlapping 2010-2021), allocated across SIC
  divisions in proportion to the remaining pool (largest remainder) and drawn at random within each
  division (seed 20261218). The division comes from each company's current SIC code in its
  submissions file. This departs from the as-of SIC wording of Amendment 3: the code is used only to
  spread the sample, never as a measure or feature, so a later code change cannot leak into any
  result. Size terciles are not used (assets are not available for every company at sampling time).
- **Measures.** Boilerplate share (median, 90th percentile, mean) and computing time at 60, 90, 120
  and 150 nested companies (the first 60 are the pilot); the four-window comparison and the cosine
  decomposition of Amendment 3 at 150 companies; on-disk storage and time.
- **Criteria (all needed for B-1a/B-1b to be pre-registered).**
  1. The median share is fitted as a + b·log(companies) on the four points and projected to 500
     companies (one year's index). The projected median must be under 5%.
  2. Against the rolling window, the look-ahead (calendar-year) grouping keeps Spearman ≥ 0.95 and a
     90th-percentile absolute cosine difference ≤ 0.02, as at 60 companies.
  3. Storage and time projected from the 150-company measurement stay within 50 GB and 12 hours.
- **If it fails.** B-1a and B-1b stay pending; the failure and its numbers are recorded. No
  threshold is moved after the run.
- **What it does not change.** The 30-section hand read (27 of 30) belongs to the pilot run; the
  extended run never writes or replaces that label file. Its report is
  `reports/b0/text_audit__<snapshot>__n150.json`.

## Amendment 5 (2026-12-18, adopted by Brian): AI-assisted validation, targeted human verification
Adopted in writing by Brian on 2026-12-18 ("Adopt the AI-assisted validation workflow through a
documented methodological amendment, preserving the original criteria and explaining the
change"). The proposal it adopts, with the changes below, is
`docs/prereg/B0_AMENDMENT5_AI_ASSISTED_VALIDATION_PROPOSAL.md` (kept as written). No price or
return is read.
- **What happened first.** An AI review of the 30 pilot spot-check sections (parser version 1)
  found 28 of 30 correct (`reports/b0/ai_review/ai_review__20261216-5cad21be81a9.md`). Its two
  failures (sample 17, NRG 10-K 2008 MD&A, cut short by a wrapped cross-reference; sample 19, Host
  Hotels 10-K 2015 MD&A, running through Item 7A because its heading is split by formatting tags)
  were read in the original filings and confirmed by Brian on 2026-12-18
  (`reports/b0/ai_review/human_confirmation__20261216-5cad21be81a9.csv`). Nobody has read the other
  28 by hand. That review is preserved as an AI read of version 1; it is never called a human
  validation, and the human label sheet `reports/b0/spot_check_labels__20261216-5cad21be81a9.csv`
  stays blank and unwritten by any AI process.
- **Departure from the original criterion, recorded as such.** The original pass criterion was a
  hand read of 30 sections with at least 27 correct. Because the two failures led to a parser fix
  (Amendment 6), the 30 pilot sections are now development and regression fixtures and cannot
  validate the fixed parser. By Brian's instruction, B-0's spot-check criterion is instead decided
  on a fresh sample of 30 sections under the workflow below, with the same threshold (27 of 30).
  This replaces the full hand read with an AI read plus targeted human verification; it is a
  change made after the first AI result was known, and every report of the B-0 result says so.
- **Workflow (as proposed, W1-W7), with these changes.**
  1. Sample: 30 sections, stratified (Amendment 6), drawn by a fixed seed before any review.
  2. Human verification covers every section the AI marks failed, uncertain, low or medium
     confidence, or flags (severe truncation, substantial overrun, uncertain boundary, systematic
     pattern), and nothing else. A blind audit subset of 5 is drawn with the sample and recorded;
     it is optional. If a human labels it, the void rule applies (any audited section the AI
     passed and the human failed voids the AI read; every section then gets a hand read).
  3. The gate (at least 27 of 30 final passes) is decided once every row needing a human has
     human labels, or earlier if no outcome of the rows still pending could change it.
  4. Pass rates are reported per stratum because the sample is stratified.
  5. Scoring: `scripts/b0_score_spot_check.py --amended` (rows carry ai_* and human_* labels,
     reviewer_type `ai_assisted`). The original human and AI modes are unchanged.
- **GO for B-1 also needs.** No material extraction problem left open: a severe truncation (more
  than half the section missing), a substantial overrun (more than about 1,000 words of another
  item) or a failure pattern seen in two or more sections is reported with a bounded corrective
  action even if the gate passes, and B-1 does not use the affected form and section until it is
  resolved.
- **Limitations** (detailed in the proposal): the AI reviewer and the extractor may share blind
  spots; with no blind audit, nothing measures the AI's false-pass rate on this task; 30 sections
  bound the failure rate only loosely (27 of 30 is consistent with a true rate up to about 26%);
  absence judgements (an item that does not exist) rest on a search finding nothing.

## Amendment 6 (2026-12-18, before the fresh sample is drawn): parser version 2
- **Parser.** `pts.text.sections` becomes version 2 (`sections-v2`). Version 1 is kept unchanged as
  `pts.text.sections_v1` so earlier results reproduce; C-0 and C-1 stay pinned to it. Version 2
  changes two things only, both traced to the confirmed failures:
  1. HTML normalisation: formatting tags inside a block (font, span, b, i, inline XBRL) no longer
     break a line or a word; paragraphs, divs, line breaks and table rows still do, and table cells
     are separated by a space. Source line breaks inside a paragraph are spaces. Plain-text filings
     keep their lines.
  2. End headings: a line starting with the next item's number ends the section unless there is
     positive evidence it is a reference: the previous line is unfinished and ends in a comma or a
     connecting word ("see", "and", "in", ...), the heading line carries cross-reference wording
     ("see", "for further discussion", "of this report", ...), or it is a long line without the
     item's expected title. Expected titles count as support, not as a requirement, so an unusual
     title still ends the section. If no end is accepted, version 1's rule is the fallback.
  No company, accession or year appears in the parser. Development used only the 30 pilot
  sections and synthetic fixtures (`tests/test_sections_v2.py`).
- **Freeze.** Version 2 is frozen at the commit recorded in
  `reports/b0/parser_v2_freeze.json` (commit id and SHA-256 of the module) before the fresh sample
  is drawn. It is not changed in response to the fresh sample. A material new failure there is
  documented with a proposed bounded correction, which would need its own amendment and a new
  sample.
- **Regression on the 30 pilot sections.** Reported in
  `reports/b0/parser_regression__20261216-5cad21be81a9.json`. These are development fixtures; their
  post-fix accuracy is not evidence that the fix generalises.
- **Fresh sample (fixed now, before it is drawn).** Script `scripts/b0_fresh_validation.py`.
  - Frame: original (non-amendment) 10-K and 10-Q filings of the 150 B-0 companies (Amendment 4),
    filed 2008-2021, cached in the local store, whose version 2 section status is ok (the frame of
    the original spot check). Every accession of the 30 pilot samples is excluded.
  - Strata: 15 10-K MD&A; 8 10-Q MD&A; 7 risk factors (5 10-K Item 1A, 2 10-Q Part II Item 1A).
  - Draw: the frame is sorted by (stratum, accession) and each stratum is permuted with
    `numpy.random.default_rng(20261219)` (one generator, strata in the order above). Candidates are
    taken in permuted order, skipping any whose company is already in the sample (30 distinct
    companies), any whose filing year already has its stratum's cap (2 a year for the 15, 1 a year
    for the others), and any that would put more than 40% of a stratum in one SIC division. If a
    stratum cannot be filled under the caps, the caps are relaxed in the order year, industry,
    and the relaxation is recorded.
  - Blind audit subset: 5 of the 30, `numpy.random.default_rng(20261220)`, recorded at the draw.
  - Format mix (htm or txt, inline XBRL or not) and year and industry spread are reported, not
    forced.
- **Review.** As in Amendment 5, with the evidence script generalised to any sample list
  (independent stdlib HTML conversion, word-count cross-check). Severe truncations, substantial
  overruns, uncertain boundaries and systematic patterns are flagged regardless of the pass rate.
- **Corpus impact.** `scripts/b0_parser_impact.py` parses every cached document of the 150
  companies with both versions and compares coverage, word counts, extreme length changes, change
  measures and rankings, missing rates and quality flags. Text only. Version 1 outputs are kept;
  version 2 outputs are written beside them.
- **Quality flags.** `pts.text.quality` adds diagnostic flags (abrupt length change, short against
  the issuer's own history, incomplete last sentence, embedded next heading, possible
  cross-reference stop, disagreement between parses). They never exclude a section. The history
  flags use only filings available before the one flagged. Any later use of a flag to exclude data
  needs its own amendment and a report of what it removes.

### Result of Amendments 5-6 (2026-12-18)
Fresh sample: 28 of 30 on the AI-assisted read; the gate (at least 27) passes and is decided before
human verification of rows 6, 14 and 23. Both failures are 10-K MD&A heading styles of one issuer
each (a substantial overrun and a repeated cross-reference stop), present in v1 too. Under
Amendment 5, 10-K MD&A stays out of B-1 until the correction proposed in
`docs/prereg/B0_AMENDMENT7_PARSER_CORRECTION_PROPOSAL.md` is adopted and checked; B-0 is not
closed. Report: `reports/b0/parser_v2_report.md`.

## Amendment 7 (2026-12-18, adopted by Brian; before the 15-section sample is drawn): parser version 3
Adopted as proposed in `docs/prereg/B0_AMENDMENT7_PARSER_CORRECTION_PROPOSAL.md`, which records the
adoption, the implementation and two additions found by the registered corpus comparison before
the freeze. In short:
- **Parser.** `pts.text.sections` becomes version 3 (`sections-v3`); version 2 is kept unchanged as
  `pts.text.sections_v2` (the 28/30 fresh validation and the v1/v2 corpus comparison reproduce
  with it), version 1 as `sections_v1`. Version 3 adds: (3) parenthesised item letters ("Item
  7(A)", "ITEM 1 (a)") read as 7A and 1A; (4) a next-item line whose title is followed on the same
  line by a dash and further text, other than the item's own disposition ("continued", "not
  applicable", "none", "the information required by this item ..."), is a pointer into that item,
  not an end. Rule 4 also applies to starts (a pointer-like start is used only when no other start
  exists) and is not applied to the end of a section whose own start heading is written as title,
  dash and text. No company, accession or year appears in the parser.
- **Freeze.** Version 3 is frozen at the commit recorded in `reports/b0/parser_v3_freeze.json`
  before the 15-section sample is drawn, and is not changed in response to that sample.
- **Regression.** All 60 development fixtures (30 pilot, 30 fresh): `reports/b0/parser_v3_regression__20261216-5cad21be81a9.json`.
  Not evidence of generalisation.
- **15-section check (fixed now).** Script `scripts/b0_amendment7_check.py`. Frame: 10-K MD&A
  sections with v3 status ok in original filings of the 150 companies, minus every accession of the
  60 earlier sections. Order: permutation of the accession-sorted frame with
  `numpy.random.default_rng(20261221)`; one section per company, at most 2 per filing year, at most
  6 per SIC division, relaxed (year, then industry) only if the sample cannot be filled. Optional
  blind audit subset of 5 with seed 20261222. Review under Amendment 5. Pass: at least 14 of 15,
  with no severe truncation (more than 50% of the section missing) and no substantial overrun
  (about 1,000 words or more of another item). This is a regression and generalisation screen; it
  cannot show that the failure rate is below 1%.
- **Readiness metrics.** The v2-to-v3 corpus comparison, and the point-in-time window comparison
  and boilerplate diagnostics recomputed with v3, are reported as measurements; no new thresholds
  are set after the fact. The earlier v1 sentence-level figures stay as historical records.

### Result of Amendment 7 (2026-12-18): B-0 closed
- Regression: 60 of 60 development fixtures; only fresh samples 6 and 14 change, both to their
  filing boundaries.
- Corpus check: 28 of 15,032 original-filing sections change under v3 (plus two amendments), every
  one read and every one a correction; 10 of them were older overruns from index lines (7 in v1, 3
  made worse by v2), found only by reading the diff.
- 15-section check of frozen v3: 15 of 15 on the AI-assisted read, no severe truncation or
  substantial overrun; the 14-of-15 gate passes and is settled (`reports/b0/amendment7_check/score.json`).
  None of the 15 contained the corrected patterns: a regression and generalisation screen only.
- Readiness under v3: feature ranks essentially unchanged from v2 (cosine and new-share rank
  correlation median 1.000, decile retention at least 99.4%); look-ahead and boilerplate criteria of
  Amendment 4 all hold (`reports/b0/parser_v3_report.md`, sections 5 and 6).
- **Decision.** No material extraction problem remains known. B-0 is closed for 10-K MD&A, 10-K
  Item 1A and 10-Q MD&A, with parser v3 frozen. 10-Q Part II Item 1A is not usable as text (about
  30% of sections carry text; a coverage fact, not an extraction error). Pending human verification
  of fresh rows 6, 14 and 23 cannot change any gate. The B-1a and B-1b pre-registration drafts are
  `docs/prereg/B1A_DISCLOSURE_SIMILARITY_DRAFT.md` and `B1B_NEW_RISK_FACTORS_DRAFT.md`, for Brian's
  review; nothing in B-1 runs before that.

### Closure confirmed (2026-12-19)
Brian approved closing B-0 under the amended validation procedure (Amendments 5 and 7) on
2026-12-19, after reviewing commit 505fdaf. An independent check of that commit found:
- the parser module hash equals the frozen value in `reports/b0/parser_v3_freeze.json`
  (`ec8181f5...df076`);
- the recorded counts (60/60 fixtures, 15/15 fresh sections, 28 + 2 corpus-level changes all read,
  v2-to-v3 rank correlation medians 1.000, decile movement 0.48% and 0.41%) agree across the
  reports;
- the full test suite passes.

No material correctness issue was found. Parser v3 is the reference implementation for B-1.

**Validation status, as recorded.**

| Check | Who | Status |
|---|---|---|
| 60 development fixtures | automated | 60/60 |
| 15 fresh 10-K MD&A sections (Amendment 7) | AI-assisted read (Amendment 5) | 15/15 |
| 30 corpus-level boundary changes | read by the local agent | all corrections |
| Pilot rows 17 and 19 (92% truncation; tag-split heading) | Brian, in the original filings | confirmed 2026-12-18 |
| Fresh rows 6, 14, 23 (`reports/b0/fresh_validation/human_labels__rows_6_14_23.csv`) | human | not done; materials remain available |
| Amendment 7 blind audit rows 1, 6, 9, 13, 14 | human | not done; optional |

AI-assisted validation is not independent human validation: the AI reviewer and the parser can
share blind spots. The pending human rows cannot change any gate. A human finding that a
section fails would be recorded as a data-quality incident and reported as a limitation of B-1;
it would not reopen the parser unless it showed a systematic error.

**Limitations carried to B-1 (backlog, no further parser work now).**
- MD&As incorporated by reference to Exhibit 13 are not extracted (10-K MD&A status ok 89.9%).
- 10-Q Part II Item 1A is not usable as text.
- Full-document text (exhibits, tables) was never validated; it is a B-1a sensitivity only.
- Headings inside Item 1A are not parsed; B-1b uses sentence sets.
- The 15-section screen cannot show an error rate below 1%.
