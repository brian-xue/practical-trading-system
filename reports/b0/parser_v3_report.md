# B-0 parser v3 (Amendment 7): correction, regression, independent check, readiness

2026-12-18. Text only: no price, return or volatility outcome was read. Parser v1 and v2 and all
their results are preserved (`pts.text.sections_v1`, `pts.text.sections_v2`; the v2 report is
`parser_v2_report.md`, the 28/30 fresh validation `fresh_validation/`).

## 1. Summary

- Two general rules fix both fresh-validation failures: parenthesised item letters ("ITEM 7(A)."),
  and next-item lines that continue past their title with a dash and more text (pointers such as
  "Item 8. Financial Statements and Supplementary Data – Note 26 includes ...").
- The registered corpus check (every v2/v3 change read) found two interactions of the second rule
  before the freeze, fixed with the same rule's logic: index pointer lines used as section starts,
  and filers who write "title – first sentence" headings. Reading those changes also exposed 10
  older overruns that started at index lines: 7 already in v1 and 3 made worse by v2 (DQ-33).
- Regression: 60 of 60 development fixtures. Only fresh samples 6 and 14 change, and both now
  match their filing boundaries.
- Independent 15-section check of frozen v3 (seed 20261221): **15 of 15** on the AI-assisted read,
  no truncation or overrun, gate (14 of 15) passed and settled. None of the 15 contained the
  corrected patterns, so this is a regression and generalisation screen, not evidence that the
  failure rate is below 1%.
- Corpus: v3 changes 28 of 15,032 sections in original filings (0.19%), every one read and every one
  a correction. Feature ranks are essentially unchanged from v2 (section 5), unlike v1 to v2.

## 2. Corrections (`src/pts/text/sections.py`, frozen at 2bbf7c1, SHA-256 `ec8181f5...df076`)

| Rule | What it does | Why |
|---|---|---|
| 3 | `7(A)`, `7 (a)`, `7( A )`, `1(A)` read as 7A and 1A, for starts and ends | AMR writes "ITEM 7(A)." (fresh sample 6, 7 AMR 10-Ks) |
| 4 (ends) | A next-item line whose title is followed on the same line by a dash and at least two words, other than the item's own disposition ("continued", "not applicable", "none", "omitted", "reserved", "the information required by this item"), is a pointer, not an end | Marathon and Noble MD&As contain "Item 8 ... – Note 26 includes ..." and "– Supplementary Oil and Gas Information" (fresh sample 14) |
| 4 (starts) | A start line of that shape is used only if no other start exists | Found by the corpus check: Noble's front index lines became long spans under rule 4 |
| 4 (exception) | Not applied to the end of a section whose own start heading is "title – text" | Found by the corpus check: U.S. Bancorp 10-Qs write every Part II heading that way |

No company, accession or year appears in the parser. Tests: `tests/test_sections_v3.py` (verbatim
AMR and Marathon HTML, synthetic variants, and controls: headings with trailing periods, em dashes,
a trailing dash alone, "(continued)", "– Not applicable", "– None", "– The information required by
this item ...", a colon subtitle, an unusual title, a heading split over blocks, a hyphenated
title, an Item 8 subtitle on the next line, v2's cross-reference rules, 10-Q sections unchanged).

## 3. Regression on the 60 development fixtures

`parser_v3_regression__20261216-5cad21be81a9.json`: 60 of 60.
- Pilot 30: all match the independently established boundaries (as under v2).
- Fresh 30: the 28 that passed are identical to v2. Sample 6: 11,812 → 10,730 words, now ending
  right before "ITEM 7(A).". Sample 14: 17,820 → 17,904 words, now ending at the real Item 7A and
  keeping the Note 26 paragraph.
These are development fixtures and say nothing about generalisation.

## 4. Corpus check: every changed section (150 companies, 7,743 documents, 2008-2021)

`parser_impact_changed__20261216-5cad21be81a9__v2_v3.csv` (28 original-filing sections) plus
Lilly's two 2008 amendments, 30 in all. Each was read against the filing.

| Class | Sections | Words v2 → v3 | Who |
|---|---|---|---|
| A. Rule 3: v2 overran into Item 7(A) | 7 | 159,244 → 85,118 | AMR 10-K MD&A 2008-2014 (the 2014 overrun was 68,149 words; 2008 and 2009 are missing under v1) |
| B. Rule 4 end: v2 stopped at a pointer line | 13 | 178,565 → 218,612 | Marathon 10-K MD&A 2012-2021 (10); Noble 2017-2019 (2018 and 2019 short → ok) |
| C. Rule 4 start: v2 began at an index pointer line and overran | 10 | 306,048 → 166,544 | AMR 2016 Item 1A (ran to the end of the document); Lilly 2008 10-K/A and 10-Q/A MD&A; Noble 2012-2016 MD&A and 2012-2013 Item 1A |

Every v3 section in the 30 starts at the body heading and ends at the real next heading, with no
other real item heading inside (checked with a wide item-line inventory). Class C was not a known
failure: 7 of the 10 were identical under v1, and 3 were made worse by v2 (Lilly's 2008 10-K/A
MD&A, which v1 had right at 11,527 words, and Noble 2015 and 2016). No 10-Q MD&A or 10-Q risk-factor
section changed.

The two interactions found and fixed before the freeze (first run: 31 changes, then 34): without
the start rule, nine Noble MD&As grew by 8,000-27,000 words of Items 1A-6; without the exception,
four U.S. Bancorp 10-Q Item 1A sections overran to Item 6.

## 5. Text-feature readiness, v2 to v3 (`parser_impact__20261216-5cad21be81a9__v2_v3.json`)

| | v1 → v2 (kept as recorded) | v2 → v3 |
|---|---|---|
| Sections changed, original filings | 6.7% | 0.19% (28) |
| Documents changed | 10.1% | 0.35% (26) |
| ok rate, 10-K MD&A | 85.3% → 89.8% | 89.83% → 89.94% |
| ok rate, 10-K Item 1A / 10-Q MD&A / 10-Q Item 1A | 92.7/91.3/30.1% → 95.7/95.3/30.6% | unchanged (95.74/95.28/30.56%) |
| Missing rate, any section | fell in every section | unchanged |
| Cosine median | 0.9912 → 0.9926 | 0.9925 → 0.9926 |
| Cosine pairs moving > 0.01 | 7.9% | 0.07% |
| Cosine rank correlation within cross-sections, median (min) | 0.90 (0.54) | 1.000 (0.978) |
| Cosine: sections changing decile / moving ≥ 3 deciles | 47% / 7% | 0.48% / 0.05% |
| Cosine top / bottom decile retention | not measured | 99.7% / 99.4% |
| New-sentence share median | 0.723 → 0.589 | 0.590 → 0.590 |
| New share rank correlation, median (min) | 0.70 (0.31) | 1.000 (0.987) |
| New share: changing decile / moving ≥ 3 deciles | 70% / 21% | 0.41% / 0.03% |
| New share top / bottom decile retention | not measured | 99.6% / 100% |
| Boilerplate share median | 0.52% → 0.66% | 0.66% → 0.66% (Spearman 1.0) |

Distributions under v2 and v3 (pairs, 3-year rolling point-in-time corpus): cosine p5/p25/p50/p75/p95
= 0.964/0.986/0.993/0.996/0.999 in both; new-sentence share 0.192/0.423/0.590/0.727/0.876 (v2) and
0.192/0.423/0.590/0.726/0.875 (v3).

**Two kinds of instability.** The large v1-to-v2 rank changes come from correcting known extraction
errors, above all sentences cut at HTML source line breaks (DQ-31): they are corrections, and v1
features are not used. The v2-to-v3 changes are confined to the 30 sections of section 4, each a
corrected boundary; no regression was found among them. What the measure moves is extraction correctness, not which version predicts returns,
which nobody has examined.

**Stable averages, unstable ranks.** From v1 to v2 the median cosine moved by 0.0014 while half the
cross-section changed decile: cosine is packed near 1, so differences of a few thousandths reorder
firms (DQ-34). B-1 ranks, so parser changes are judged on ranks.

Quality flags (diagnostic only) under v3: incomplete last sentence 0; possible cross-reference stop
0; embedded next heading 78 (v2: 82); abrupt length change 87 (91); short against history 73 (74);
v2/v3 parse disagreement 13 sections (0.09%).

## 6. Point-in-time leakage and boilerplate under v3

Recomputed with frozen v3, offline (`scripts/b0_v3_readiness_audit.py`; report
`v3_readiness/text_audit__20261216-5cad21be81a9__n150.json`; same 150 companies and 7,743 documents,
no fetch failures). The v1 run of the same check (`text_audit__20261216-5cad21be81a9__n150.json`)
stays as the historical record; its sentence-level figures are not evidence about v3.

| 150 companies | v1 (historical) | v3 |
|---|---|---|
| Look-ahead vs rolling window: cosine Spearman | 0.9992 | 0.9999 |
| Look-ahead vs rolling: p90 absolute cosine difference | 0.0002 | 0.0001 |
| Boilerplate share, rolling window: median (p90) | 0.52% (3.47%) | 0.66% (8.97%) |
| Boilerplate share, mean | 1.49% | 2.64% |
| Scale curve, median share at 60/90/120/150 companies | 0.31/0.39/0.45/0.52% | 0.50/0.53/0.62/0.66% |
| Projected median share at 500 companies (gate 5%) | 0.78% | 0.87% |
| Change coverage (pairs with a measure) | 84.8% | 86.1% |
| Median year-over-year cosine: raw TF / no stop words / PIT TF-IDF | 0.991 / 0.952 / 0.972 | 0.993 / 0.962 / 0.976 |
| Same section, different company: raw / no stop words | 0.895 / 0.467 | 0.895 / 0.494 |
| Identical sentences, exact (median) | 23.1% | 31.4% |
| Rank correlation of raw TF cosine with no-stop-word / TF-IDF cosine | 0.946 / 0.933 | 0.932 / 0.924 |

All Amendment 4 criteria hold under v3 (projected boilerplate under 5%, look-ahead Spearman at
least 0.95, p90 difference at most 0.02, storage and time within the gates). No threshold was set
or changed after these figures. What moved, and why: with whole sentences (no HTML line-break
fragments), more sentences repeat across companies and across years, so the boilerplate share and
the identical-sentence share rise and the p90 boilerplate share more than doubles; the look-ahead
leak stays negligible. The three similarity measures rank filings a little less alike under v3
(0.93 and 0.92), which makes the B-1 choice of a primary measure, made before any return is read,
matter slightly more.

## 7. Human verification

Rows 6, 14 and 23 of the fresh validation: `fresh_validation/human_review_rows_6_14_23.md`, labels
to `fresh_validation/human_labels__rows_6_14_23.csv` (separate from the AI labels; blank until
Brian reads them). The gate is decided, so they confirm or correct labels and cannot change it. The
optional blind audit rows of the 15-section check are 1, 6, 9, 13 and 14
(`amendment7_check/sample.csv`).

## 8. Limitations

- 15 sections, none with the corrected patterns: with 15 of 15, the 95% interval for the pass rate
  is about 78% to 100%. The 1% figure for the old patterns comes from a corpus search, not a sample.
- The independent converter shares the parser's heading vocabulary; the wide item-line inventory
  reduces, but does not remove, shared blind spots.
- The corpus check finds errors only where v2 and v3 differ. An error both versions share and no
  sample hit remains unseen, as class C was until this check.
- 19 plain-text filings (of 7,743) were in no reviewed sample.
- Corpus: 150 S&P 500 companies, 2008-2021. B-1's full corpus repeats the coverage and look-ahead
  checks.

## 9. Files and commits

2bbf7c1 (parser v3, tests, regression, procedure), 6e81fc4 (freeze record), ebf7cc1 (15-section
sample, before review); this report and the review, readiness and documentation in the following
commit. Scripts: `b0_parser_v3_regression.py`, `b0_amendment7_check.py`, `b0_parser_impact.py`
(`--versions v3`, `--old v2 --new v3`), `b0_v3_readiness_audit.py`.
