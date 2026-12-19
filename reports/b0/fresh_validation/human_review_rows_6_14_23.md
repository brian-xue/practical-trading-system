# Human verification: fresh-validation rows 6, 14 and 23

These are the three rows that Amendment 5 sends to a human: rows 6 and 14 failed the AI-assisted
review of parser v2, and row 23 passed at medium confidence. The gate is already decided
(28 of 30, `fresh_score.json`, final pass range 27 to 30), so these labels cannot change it. They
confirm or correct the AI labels.

Record your labels in `human_labels__rows_6_14_23.csv`, not in the AI file
(`fresh_labels_ai_assisted.csv` stays as the AI wrote it). Each row asks about the **v2**
extraction the fresh validation judged. For rows 6 and 14 there is an optional pair of columns for
the **v3** extraction, which Amendment 7 changed.

Each box below shows only what is needed: the text just before the section start, the first
words, the last words and the text right after the end, for v2 and (rows 6 and 14) v3, plus the
filing's own item headings in order. Positions are fractions of the document text. Open the filing
at the URL and use your browser's find to check a quoted line.

---

## Row 6. AMR Corp 10-K for 2012 (CIK 6201, 0000006201-13-000023), MD&A

URL: https://www.sec.gov/Archives/edgar/data/6201/000000620113000023/amr-10kx20121231.htm

**The filing's item headings in the body:** ITEM 6 (0.347) · **ITEM 7. (0.356)** · **ITEM 7(A). (0.511)** · ITEM 8. CONSOLIDATED FINANCIAL STATEMENTS (0.526)

**AI label for v2:** start ok, **end not ok** (runs through Item 7(A) to Item 8; about 1,080 words of Item 7(A) included).

| | v2 (judged) | v3 |
|---|---|---|
| text before start | "...included in Item 7, "Management's Discussion and Analysis" and the notes to the consolidated financial statements. / 38" | same |
| first words | "ITEM 7. / MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS / Chapter 11 Progress" | same |
| last words | "...interest expense ... during the years ended December 31, 2012 and 2011 totaled $745 million and $833 million, respectively. / 59" | "...RPMs are also referred to as "traffic." / 57" |
| text after end | "ITEM 8. CONSOLIDATED FINANCIAL STATEMENTS / Page / Report of Independent Registered Public Accounting Firm" | "ITEM 7(A). / QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK / Market Risk Sensitive Instruments and Positions" |
| words | 11,812 | 10,730 |

**What to check:** search the filing for `ITEM 7(A)`. If the MD&A should end there, v2's end is wrong and v3's is right.

---

## Row 14. Marathon Petroleum 10-K for 2020 (CIK 1510295, 0001510295-21-000027), MD&A

URL: https://www.sec.gov/Archives/edgar/data/1510295/000151029521000027/mpc-20201231.htm

**The filing's item headings in the body:** ITEM 6 (0.308) · **ITEM 7. (0.312)** · **ITEM 7A. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK (0.543)** · ITEM 8 (0.563)

**AI label for v2:** start ok, **end not ok** (stops at a sentence inside the MD&A's critical accounting estimates that begins with Item 8's title; about 84 words lost).

| | v2 (judged) | v3 |
|---|---|---|
| text before start | "...Excludes debt obligations of Speedway, which have been reclassified as liabilities held for sale. / 48 / Table of Contents" | same |
| first words | "ITEM 7. MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS / All statements in this section..." | same |
| last words | "...We utilized the 2020 mortality tables from the U.S. Society of Actuaries." | "...certain new financial accounting pronouncements will be effective for our financial statements in the future. / 85 / Table of Contents" |
| text after end | "Item 8. Financial Statements and Supplementary Data – Note 26 includes detailed information about the assumptions used..." | "ITEM 7A. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK / General" |
| words | 17,820 | 17,904 |

**What to check:** search for `Note 26 includes`. It is a sentence in the MD&A, not the Item 8 heading; the MD&A's real end is the ITEM 7A heading about two pages later.

---

## Row 23. Chubb Corp 10-Q for Q1 2008 (CIK 20171, 0000950123-08-005314), MD&A

URL: https://www.sec.gov/Archives/edgar/data/20171/000095012308005314/y57359e10vq.htm

**The filing's item headings, in its own table of contents:** Part I: Item 1 · **Item 2 (MD&A)** · **Item 4 (Controls and Procedures)**; Part II: Item 1A · Item 2 · Item 6. **There is no Item 3** in the contents or the body.
**In the body:** Item 1 (0.037) · **Item 2 — Management's Discussion and Analysis (0.296)** · **Item 4 — Controls and Procedures (0.948)** · Item 1A (0.960)

**AI label for v2 (and v3, identical):** start ok, end ok, **medium confidence**, because the pass depends on Item 3 being absent rather than missed.

| | v2 = v3 |
|---|---|
| text before start | "...$600 million of unsecured 6.5% senior notes due May 15, 2038. / Table of Contents / Page 12" |
| first words | "Item 2 — Management's Discussion and Analysis of Financial Condition and Results of Operations / Management's Discussion and Analysis ... addresses the finan..." |
| last words | "...Another $225 million of the net proceeds replaced cash utilized to repay the 3.95% notes referred to above. We intend to use the balance of the net proceeds for general corporate purposes." |
| text after end | "Item 4 — Controls and Procedures / As of March 31, 2008, an evaluation of the effectiveness of the design and operation of the Corporation's disclosure controls..." |
| words | 6,722 |

**What to check:** the table of contents near the top lists no Item 3; search the document for `Item 3`. Chubb's market-risk discussion sits inside its MD&A, so the MD&A correctly runs to Item 4.
