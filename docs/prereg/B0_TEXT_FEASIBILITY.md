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
