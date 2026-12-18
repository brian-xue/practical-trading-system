# B-0 Amendment 7 (PROPOSED, not adopted): bounded correction for two 10-K heading styles

Status: **proposal, 2026-12-18.** Not in force until Brian adopts it. Parser version 2 stays frozen
(`reports/b0/parser_v2_freeze.json`) until then. No price or return is read.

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
