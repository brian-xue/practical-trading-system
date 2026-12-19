# B-0 fresh validation of parser v2 (Amendments 5 and 6)

Date 2026-12-18. Reviewer: claude-opus-5-5 (reviewer_type `ai_assisted`). No price or return read.
**This is an AI-assisted review with targeted human verification (Amendment 5). It is not a
human validation of all 30 sections.**

## Result

| | AI pass | Final (so far) | Gate |
|---|---|---|---|
| All 30 | 28 | 28 (range 27-30 until rows 6, 14, 23 are verified) | **passes (at least 27 of 30)**, decided: even if the pending pass (row 23) fails, 27 remain |
| 10-K MD&A | 13 of 15 | | |
| 10-Q MD&A | 8 of 8 | | |
| 10-K risk factors | 5 of 5 | | |
| 10-Q risk factors | 2 of 2 | | |

Score file: `fresh_score.json` (`scripts/b0_score_spot_check.py --amended`). Labels:
`fresh_labels_ai_assisted.csv` (ai_* columns filled; human_* columns blank for Brian).

Per stratum, with 95% Clopper-Pearson intervals: 10-K MD&A 13/15 (60%-98%); 10-Q MD&A 8/8
(63%-100%); risk factors 7/7 (59%-100%); all 30, 28/30 (78%-99%). The strata are small; these bound nothing tightly.

**Material problems flagged regardless of the pass rate** (Amendment 5 GO rule):
- **Substantial overrun, systematic:** sample 6 (AMR 2013). See below; 7 AMR 10-Ks in the corpus.
- **Failure pattern in two or more sections, systematic:** sample 14 (Marathon 2021), a
  cross-reference stop; 10 Marathon 10-Ks and Noble Energy 2018 in the corpus.

Both are 10-K MD&A only. Version 1 fails both samples identically, so v2 did not introduce them.
A bounded correction is proposed in `docs/prereg/B0_AMENDMENT7_PARSER_CORRECTION_PROPOSAL.md`.
The parser was not changed in response to this sample.

## Procedure

- Sample drawn by `scripts/b0_fresh_validation.py draw` (committed in `71c9b76` before the draw;
  sample committed in `0adc1cf` before review). Frame: v2 ok sections of original filings of the
  150 B-0 companies, the 30 pilot accessions excluded. Seed 20261219; no cap had to be relaxed;
  30 distinct companies, 12 filing years (2008-2021, none from 2012 or 2018), 7 SIC divisions.
  Three companies also appear in the pilot with different filings (CIK 1020569, 1070750, 1593034).
  All 30 documents are HTML; no plain-text filing was drawn (19 of 7,743 corpus documents are
  plain text), so this sample says nothing about them.
- Blind audit subset (seed 20261220): rows 2, 9, 13, 26, 27. Optional. If Brian labels them
  without looking at the AI labels, any AI pass he fails voids the AI read.
- Evidence (`scripts/b0_fresh_validation.py evidence`; local packs in
  `data/b0_audit/fresh_validation/`): each document re-read from the SHA-256-verified store, the
  section extracted with frozen v2, the filing's own boundaries found with the independent stdlib
  converter of `scripts/b0_ai_boundary_check.py`, plus the heading inventory and the text on both
  sides of each boundary. Every section's start line, last text, next text and the item headings
  inside it were read, not only the agreement figures.
- The independent parse agreed exactly (letters and digits) with v2 on 29 of 30. That agreement
  was not taken as proof: it also agreed on sample 14, which is wrong. It disagreed on sample 6,
  where it failed itself (it ran to the end of the document).

## Per section

| n | stratum | CIK | accession | start ok | end ok | confidence | words (v2) | words (independent) | |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 10-K mdna | 354950 | 0001193125-11-076501 | yes | yes | high | 7189 | 7189 |  |
| 2 | 10-K mdna | 9389 | 0001558370-19-000909 | yes | yes | high | 8246 | 8246 | audit |
| 3 | 10-K mdna | 891024 | 0000891024-16-000012 | yes | yes | high | 5479 | 5479 |  |
| 4 | 10-K mdna | 72903 | 0001140361-13-008903 | yes | yes | high | 16994 | 16994 |  |
| 5 | 10-K mdna | 914208 | 0000914208-17-000328 | yes | yes | high | 27646 | 27646 |  |
| 6 | 10-K mdna | 6201 | 0000006201-13-000023 | yes | **no** | high | 13102 | 50917 |  |
| 7 | 10-K mdna | 715957 | 0001564590-21-008442 | yes | yes | high | 16616 | 16616 |  |
| 8 | 10-K mdna | 875045 | 0000875045-17-000009 | yes | yes | high | 16442 | 16442 |  |
| 9 | 10-K mdna | 55067 | 0001628280-19-001864 | yes | yes | high | 18207 | 18207 | audit |
| 10 | 10-K mdna | 1020569 | 0001047469-09-002067 | yes | yes | high | 15410 | 15410 |  |
| 11 | 10-K mdna | 1070750 | 0001193125-09-040623 | yes | yes | high | 22502 | 22502 |  |
| 12 | 10-K mdna | 912242 | 0000912242-15-000005 | yes | yes | high | 12819 | 12819 |  |
| 13 | 10-K mdna | 11544 | 0000011544-15-000010 | yes | yes | high | 13390 | 13390 | audit |
| 14 | 10-K mdna | 1510295 | 0001510295-21-000027 | yes | **no** | high | 20017 | 20017 |  |
| 15 | 10-K mdna | 1043604 | 0001043604-20-000021 | yes | yes | high | 7667 | 7667 |  |
| 16 | 10-Q mdna | 816284 | 0000950123-09-028388 | yes | yes | high | 7949 | 7949 |  |
| 17 | 10-Q mdna | 78814 | 0000078814-13-000032 | yes | yes | high | 5898 | 5898 |  |
| 18 | 10-Q mdna | 1442145 | 0001442145-17-000045 | yes | yes | high | 7599 | 7599 |  |
| 19 | 10-Q mdna | 882095 | 0000882095-14-000024 | yes | yes | high | 4775 | 4775 |  |
| 20 | 10-Q mdna | 1038357 | 0001038357-21-000053 | yes | yes | high | 8644 | 8644 |  |
| 21 | 10-Q mdna | 921738 | 0001104659-10-043036 | yes | yes | high | 10337 | 10337 |  |
| 22 | 10-Q mdna | 720005 | 0000720005-16-000144 | yes | yes | high | 25254 | 25254 |  |
| 23 | 10-Q mdna | 20171 | 0000950123-08-005314 | yes | yes | medium | 7535 | 7535 |  |
| 24 | 10-K risk_factors | 1491675 | 0001491675-14-000008 | yes | yes | high | 5979 | 5979 |  |
| 25 | 10-K risk_factors | 50104 | 0000950134-09-004250 | yes | yes | high | 3285 | 3285 |  |
| 26 | 10-K risk_factors | 1492633 | 0001564590-20-007004 | yes | yes | high | 10774 | 10774 | audit |
| 27 | 10-K risk_factors | 1053112 | 0001140361-11-010213 | yes | yes | high | 6579 | 6579 | audit |
| 28 | 10-K risk_factors | 927066 | 0001193125-10-040773 | yes | yes | high | 8071 | 8071 |  |
| 29 | 10-Q risk_factors | 1593034 | 0001593034-15-000034 | yes | yes | high | 921 | 921 |  |
| 30 | 10-Q risk_factors | 72207 | 0000072207-16-000104 | yes | yes | high | 369 | 369 |  |

Word counts here split on whitespace (as the evidence script does); the parser's own counts in
`sample.csv` are lower. Evidence and boundary text for every row are in the labels file.

Note on sample 4 (Xcel Energy 2013 10-K): version 1 returned status short (12 words); v2 recovers
the whole MD&A. The frame only holds v2 ok sections, so this sample cannot show v2 sections that
v2 itself marks short or missing; coverage changes are measured on the corpus instead.

## Human-review shortlist (only ambiguous or materially problematic rows)

**Row 6, AMR Corp 10-K for 2012, MD&A.** end_ok no.
<https://www.sec.gov/Archives/edgar/data/6201/000000620113000023/amr-10kx20121231.htm>
- Extracted start: `ITEM 7. / MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS / Chapter 11 Progress`
- Filing's correct end: the line `ITEM 7(A).` followed by `QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK` (after page 57, `RPM—Revenue Passenger Mile...`).
- Extracted end: `... totaled $745 million and $833 million, respectively. / 59`, just before `ITEM 8. CONSOLIDATED FINANCIAL STATEMENTS`.
- So about 1,190 words of Item 7(A) (market risk: fuel, foreign currency, interest rates) are inside the MD&A.

**Row 14, Marathon Petroleum 10-K for 2020, MD&A.** end_ok no (minor).
<https://www.sec.gov/Archives/edgar/data/1510295/000151029521000027/mpc-20201231.htm>
- Extracted end: `... We utilized the 2020 mortality tables from the U.S. Society of Actuaries.`
- Next line (taken as the end): `Item 8. Financial Statements and Supplementary Data – Note 26 includes detailed information about the assumptions used to calculate the components of our annual defined benefit pension ...` (a sentence inside the MD&A).
- Filing's correct end: `ITEM 7A. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK`, about 84 words later, after `ACCOUNTING STANDARDS NOT YET ADOPTED / As discussed in Item 8. ... – Note 3 ...` and page 85.

**Row 23, Chubb Corp 10-Q for Q1 2008, MD&A.** pass, medium confidence (absence judgement).
<https://www.sec.gov/Archives/edgar/data/20171/000095012308005314/y57359e10vq.htm>
- Extracted start: `Item 2 — Management's Discussion and Analysis of Financial Condition and Results of Operations`
- Extracted end: `... We intend to use the balance of the net proceeds for general corporate purposes.`, then `Item 4 — Controls and Procedures`.
- Check: the filing has no Part I Item 3 (contents: Item 1, Item 2, Item 4; body: Item 1 — at 3.7%, Item 2 — at 29.5%, Item 4 — at 94.8%). If an Item 3 exists anywhere between Item 2 and Item 4, this row fails.

Readable full copies with boundary markers can be generated as for the pilot review on request
(local only).

## Limitations

- An AI reviewer; the extractor is also AI-assisted work. The independent parse shared the
  sample 14 blind spot. Only a blind human audit measures the AI's false-pass rate here, and it has
  not been done.
- 30 sections; per-stratum counts of 2 to 15.
- The frame excludes sections v2 marks short or missing, so the sample measures boundary accuracy
  of sections v2 accepts, not coverage. Coverage is in the corpus impact report.
- No plain-text filing was drawn.

---

**Later (2026-12-18, Amendment 7; this report's content above is unchanged).** Brian adopted
Amendment 7. Parser v3 corrects both failures of this validation: sample 6 now ends immediately
before "ITEM 7(A)." (10,730 words) and sample 14 at the real Item 7A, keeping the "Item 8 ... -
Note 26 includes" paragraph (17,904 words). The 28/30 result above is the result for v2 and stays
as recorded. Human verification of rows 6, 14 and 23: `human_review_rows_6_14_23.md`, labels in
`human_labels__rows_6_14_23.csv` (separate from the AI labels). Parser v3 results:
`reports/b0/parser_v3_report.md` and `reports/b0/amendment7_check/`.
