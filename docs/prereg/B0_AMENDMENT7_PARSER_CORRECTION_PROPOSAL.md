# B-0 Amendment 7 (ADOPTED 2026-12-18): bounded correction for two 10-K heading styles

Status: **adopted by Brian, 2026-12-18**, with the bounded parser v3 correction and the 15-section
re-check authorised. The proposal text below is kept as written; the adoption record, the
implementation and what the registered checks found are at the end. Parser v2 and all v2 results
(including the 28/30 fresh validation and the two failure patterns) are preserved. No price or
return is read.

## Why

The fresh validation of parser v2 (Amendment 6) passed the gate, 28 of 30
(`reports/b0/fresh_validation/fresh_validation_report.md`). Both failures are 10-K MD&A
sections, and each turned out to be one issuer's heading style repeated across years:

| Pattern | Fresh sample | Corpus (150 companies, v2) | Size |
|---|---|---|---|
| A. Parenthesised item letter, "ITEM 7(A)." | sample 6 (AMR 2013) | 7 of 1,687 ok 10-K MD&As, all AMR, 2008-2014 | overrun 750-1,082 words in six; 68,149 words in the 2014 10-K |
| B. A next-item line that points into that item, "Item 8. Financial Statements and Supplementary Data – Note 26 includes ..." or "– Supplementary Oil and Gas Information (Unaudited)" | sample 14 (Marathon Petroleum 2021) | 10 Marathon 10-Ks 2012-2021 (a short closing passage; 84 words in 2021, the others not measured); Noble Energy 2018 (its 2019 MD&A is also short under both versions; cause not examined), where the line opens an index inside the MD&A and the section is cut to 129 words (status short) | 0.5% lost (Marathon); about 99% lost (Noble, excluded as short) |

Pattern A is a substantial overrun and pattern B a failure seen in two or more sections, so under
Amendment 5 B-1 does not use 10-K MD&A until this is resolved. Version 1 has both failures too
(identical boundaries on samples 6 and 14); v2 did not introduce them.

## Correction (two rules, no company, accession or year in the code)

1. **Item numbers with a parenthesised letter.** `7(A)`, `1(A)`, `7 (a)` read as `7A`, `1A`, both
   for section starts and for end headings.
2. **A next-item line that points into the item is a reference.** An end candidate whose expected
   title is followed on the same line by a dash and further text (a note, a sub-heading or a
   sentence) is treated as a cross-reference, not as the heading. A heading followed by a dash and
   nothing else, or by its own title only, is unchanged.

## How it would be checked (fixed before any new sample is drawn)

- Regression: the 30 pilot sections, the 30 fresh sections (now development fixtures too) and the
  existing tests must give identical boundaries except samples 6 and 14 of the fresh set, which
  must then match their filing boundaries. Synthetic tests for both rules and controls (a real
  heading followed by a dash and its title only; "Item 7A" unchanged).
- Corpus: re-run `scripts/b0_parser_impact.py` as v2 against v3; every changed section is listed.
  The AMR, Marathon and Noble sections must change as intended, and any other change is read.
- Fresh check: 15 new 10-K MD&A sections drawn with a new seed (20261221) under the Amendment 6
  procedure, excluding all 60 sections already used, reviewed under Amendment 5. Pass: at least 14
  of 15, with no severe truncation or substantial overrun.
- Then B-0 closes for 10-K MD&A and the B-1a and B-1b pre-registration drafts are written.

## What it does not change

Thresholds, the 30-section result already recorded, version 1 (frozen for C-0 and C-1) and the
rule that development uses only spot-check and synthetic material.

## Adoption record (2026-12-18)

Brian approved this amendment and authorised: the two corrections without issuer, accession or
year exceptions; negative controls for real headings with punctuation, subtitles and formatting
variations; the regression on all 60 development fixtures; reading every corpus-level change; the
15-section check with seed 20261221 and the 14-of-15 criterion; and recomputing the text-feature
readiness metrics under the final parser. Human labels stay separate from AI labels.

## Implementation (parser v3, before the freeze)

1. **Rule 1 as proposed.** `7(A)`, `7 (a)`, `7( A )` and `1(A)` read as 7A and 1A, for starts and ends.
2. **Rule 2 as proposed,** with two details fixed in the code before any corpus run:
   - a dash is an en dash, an em dash, or a hyphen with a space before it (a hyphen inside a word,
     "Market-Risk", is not a dash);
   - "further text" is at least two words that are not the item's own disposition ("continued",
     "not applicable", "none", "omitted", "reserved", "removed", "the information required by this
     item ...", "this item ..."). A heading followed by its disposition is the heading, as the
     proposal intended for "a dash and nothing else".
3. **Two additions found by the registered corpus comparison (v2 against v3), before the freeze.**
   The first v3 run changed 31 sections. Reading each one found two interactions of rule 2 that the
   synthetic tests had not covered:
   - **Pointer-like starts.** Noble Energy's 10-Ks open with a cross-reference index: "Item 7.
     Management's Discussion and Analysis ... - Critical Accounting Policies", then "Item 8. ... -
     Supplementary Oil and Gas Information". Under v2 the second line closed the first; under rule 2
     it is (correctly) a pointer, so the index line ran through Items 1A to 6 and won as the longest
     candidate (2010-2016, overruns of 8,000-17,000 words). Rule 2 is the same test for a start: a
     start line whose title is followed by a dash and further text points into the section, and is
     used only when no other start exists.
   - **Filers who write "title - first sentence" headings.** U.S. Bancorp's 10-Qs put each item's
     first sentence on the heading line ("Item 2. Unregistered Sales of Equity Securities and Use of
     Proceeds - The following table ..."). Rule 2 refused those real headings and the risk-factor
     section overran to Item 6 (4 sections). When a section's own start heading is written as title,
     dash and text, the next heading is written the same way, so rule 2 is not applied to that
     section's end (v2's end rule holds).
   Both additions are general (no issuer, accession or year), apply the adopted rule's own test,
   and were made before the freeze and before any new sample was drawn. With them, the corpus
   comparison changes 30 sections, every one read and every one a correction (section "Corpus
   check" below and `reports/b0/parser_v3_report.md`). Tests: `tests/test_sections_v3.py`.

## Regression (registered check)

60 of 60 development fixtures pass (`reports/b0/parser_v3_regression__20261216-5cad21be81a9.json`):
the 30 pilot sections match their independent boundaries; the 28 fresh sections that passed are
identical to v2; fresh sample 6 now ends immediately before "ITEM 7(A)." (10,730 words, 1,082
fewer) and fresh sample 14 at the real Item 7A heading, keeping the "Item 8 ... - Note 26 includes"
paragraph (17,904 words, 84 more). These are development fixtures, not evidence of generalisation.

## Corpus check (registered)

Final v3 against v2: 28 original-filing sections and 2 amendments change, all read, all
corrections: 7 AMR overruns into Item 7(A) (rule 1); 13 premature stops at pointer lines (10
Marathon, Noble 2017-2019; rule 2 at ends); 10 overruns from index pointer lines used as starts
(AMR 2016 Item 1A, Lilly 2008 amendments, Noble 2012-2016; rule 2 at starts). Of the last 10, 7 were
identical under v1 and 3 were made worse by v2. `reports/b0/parser_impact_changed__20261216-5cad21be81a9__v2_v3.csv`.

## 15-section check (registered)

Frozen v3 (2bbf7c1, freeze record 6e81fc4); sample drawn after the freeze (ebf7cc1; frame 1,657
sections, no cap relaxed, 15 companies, 9 years, 6 SIC divisions). AI-assisted review: 15 of 15,
all high confidence, no truncation or overrun; gate (14 of 15) passed and settled. All 15 v3
sections are identical to v2: none contained the corrected patterns. Files:
`reports/b0/amendment7_check/`. With that, B-0 closes (B0_TEXT_FEASIBILITY.md, "Result of
Amendment 7").
