# B-0 parser correction and validation (Amendments 5-7): report

Date 2026-12-18. Text only: no price or return was read, no B-1 experiment was started, and the
locked 2022-2026 window was not read. B-0 is not a trial and adds no ledger row.

## 1. Confirmed root causes

Confirmed by Brian on 2026-12-18 (`reports/b0/ai_review/human_confirmation__20261216-5cad21be81a9.csv`).

1. **Premature termination (pilot sample 17, NRG Energy 10-K for 2008, MD&A).** Version 1 kept the
   HTML source's own line breaks as text lines. A paragraph wrapped in the source as
   `... See also Part II,` / `Item 7 — Liquidity and Capital Resources, and` /
   `Part II, Item 7a — Quantitative and` / `Qualitative Disclosures about Market Risk for a further discussion.`
   therefore produced a text line starting `Item 7a`, which matched the end pattern. The MD&A was
   cut to 2,267 words out of 24,872 (91% missing; 92% on whitespace word counts).
2. **Tag-split heading (pilot sample 19, Host Hotels 10-K for 2015, MD&A).** The Item 7A heading is
   written `Ite</font><font ...>m&#160;7A.` Version 1 treated `<font>` as a block element, so the
   heading became two lines, `Ite` and `m 7A. ...`, and was never seen. The MD&A ran through
   Item 7A: 26,585 words against 25,102 (1,866 whitespace words of Item 7A included).
3. **Found during the corpus comparison: sentence fragmentation.** The same cause as (1) splits
   ordinary sentences at the source's line breaks, and the change measures split sentences at line
   breaks. Version 1 sections have median sentence length 18 words against 24 in v2; 36% of v1
   sections have more than 20% unfinished lines against 11% in v2; v1 discards about 11% of words as
   fragments shorter than 6 words against 5%. Sentence-level measures (new and removed sentence
   share, boilerplate) were distorted in v1. Nothing was concluded from them.
4. **Also found: start at a cross-reference.** The same cause made v1 start some sections at a
   wrapped cross-reference (`Item 1A. Risk Factors" in our 2012 Annual Report ...`), producing
   sections of up to 189,352 words.

## 2. Corrections (parser v2, frozen at `3cfd450`)

`src/pts/text/sections.py` (`sections-v2`); version 1 kept unchanged as `sections_v1.py`, still
used by C-0 and C-1.
- **HTML normalisation.** Inline tags (font, span, b, i, inline XBRL) are removed without a
  break; block tags (p, div, br, tr, li, headings, table) end a line; table cells are separated by
  a space; source line breaks inside a block are spaces; non-breaking, thin and zero-width spaces
  are normalised; `<pre>` and plain-text filings (including those with SGML `<TABLE>`/`<S>`/`<C>`
  markers) keep their lines.
- **End headings.** A line starting with the next item's number ends the section unless there is
  positive evidence it is a reference: it continues an unfinished previous line (ending in a comma
  or a connecting word), carries cross-reference wording on the heading line ("see", "for further
  discussion", "of this report", ...), or is a long line without the item's expected title. An
  unusual title still ends the section. Fallback to v1's rule if nothing is accepted (2 of 10,580
  ok sections end at the document end; none uses the fallback).
- No company, accession or year in the code. Development used only the pilot sections and
  synthetic fixtures.
- Tests: `tests/test_sections_v2.py` (25 tests: the verbatim NRG and Host HTML in
  `tests/fixtures/b0_sections/`, wrapped and in-sentence references, nested inline tags, inline
  XBRL, odd spaces, run-in and two-line headings, table-of-contents controls, missing Item 3 and
  Item 7A, risk-factor and 10-Q controls, plain text). `tests/test_text_quality.py` (5).
- Diagnostics: `src/pts/text/quality.py`, never used to exclude (section 6).

## 3. Original 30 samples (now development fixtures; not evidence of generalisation)

`reports/b0/parser_regression__20261216-5cad21be81a9.json`. Reference: the independent
boundaries of the AI review, compared on letters and digits.

| | v1 | v2 |
|---|---|---|
| Boundaries identical to the reference | 28 / 30 | 30 / 30 |
| Classification changed | | samples 17 and 19 only |

- Sample 17: 2,267 → 24,872 words (reference 24,872). Sample 19: 26,585 → 25,102 (reference 25,103).
- Previously passing samples: no boundary change. Word counts moved by 1 to 11 words in 7 of
  them, because words split by inline tags now count once (largest: sample 26, 10,269 → 10,258).
- No new extraction error among the 30.

## 4. Fresh validation (Amendments 5 and 6)

Details: `reports/b0/fresh_validation/fresh_validation_report.md`.
- Procedure committed before the draw (`71c9b76`), sample committed before review (`0adc1cf`).
- **AI-assisted pass: 28 of 30. Gate (27 of 30) passes and is already decided**: the only pending
  pass (row 23, an absence judgement) cannot change it.
- By stratum: 10-K MD&A 13/15; 10-Q MD&A 8/8; 10-K risk factors 5/5; 10-Q risk factors 2/2.
- Failures, both 10-K MD&A, both identical under v1:
  - row 6 (AMR 2013): heading `ITEM 7(A).` not read as Item 7A; about 1,190 words of Item 7A
    included (substantial overrun);
  - row 14 (Marathon Petroleum 2021): stops at `Item 8. Financial Statements and Supplementary
    Data – Note 26 includes ...`, a sentence inside the MD&A; about 84 words (0.5%) lost.
- Human verification pending: rows 6, 14, 23. Optional blind audit: rows 2, 9, 13, 26, 27.

## 5. Corpus-wide impact (150 companies, 7,743 documents, v1 against v2)

`reports/b0/parser_impact__20261216-5cad21be81a9.json` and `..._extremes__...csv`. Both parsers
together took 154 seconds on 7 processes.

- **Affected:** 1,006 of 15,032 sections of original filings (6.7%) change boundary or status, in
  757 of 7,516 documents (10.1%).

| Section | ok v1 | ok v2 | missing v1 | missing v2 |
|---|---|---|---|---|
| 10-K MD&A | 85.3% (91.4% excl. by reference) | 89.8% (96.8% excl. by reference) | 2.2% | 0.8% |
| 10-K Item 1A | 92.7% | 95.7% | 2.8% | 1.5% |
| 10-Q MD&A | 91.3% | 95.3% | 3.7% | 2.8% |
| 10-Q Item 1A | 30.1% | 30.6% | 13.4% | 12.3% |

- Status moves are almost all towards ok (short→ok 314, missing→ok 107); 21 ok sections become
  short, 8 no_material_change and 2 by_reference.
- **Words (ok sections):** median 7,578 → 7,616; 99th percentile 39,501 → 35,254.
- **Extreme changes, investigated:**
  - 93 ok sections at least doubled: 98% had ended at a cross-reference under v1 (the NRG pattern).
  - 83 ok sections at least halved: 30% were v1 overruns past an embedded next heading (the Host
    pattern); the rest, read case by case for a sample of them, were v1 sections starting at a wrapped
    cross-reference and running far past the section (up to 189,352 words).
  - Of the ok sections that v2 makes short, no_material_change or by_reference, the eight read were correct
    reclassifications (a 10-Q that only says there is no material change, an annual report
    incorporated by reference), except Noble Energy's 2018 10-K MD&A, which v2 cuts at an index
    line inside the MD&A (pattern B below); v1 was also wrong there (1,729 of roughly 25,000 words).
- **Change measures (8,601 year-over-year pairs, primary point-in-time corpus):**

| Measure | median v1 | median v2 | Spearman v1-v2 | share changed by > 0.01 |
|---|---|---|---|---|
| cosine | 0.9912 | 0.9926 | 0.896 | 7.9% |
| Jaccard | 0.750 | 0.765 | 0.941 | 30.4% |
| new-sentence share | 0.723 | 0.589 | 0.728 | 70.6% |
| removed-sentence share | 0.715 | 0.590 | 0.748 | 70.2% |
| boilerplate share | 0.52% | 0.66% | 0.704 | 29.9% |

- **Rankings** within (year, form, section) cross-sections: cosine Spearman median 0.90 (minimum
  0.54), 47% of sections change decile, 7% move three or more; new-sentence share median 0.70
  (minimum 0.31), 70% change decile, 21% move three or more. The sentence measures change most
  because of the fragmentation fix (root cause 3), not because of boundaries.
- **Boilerplate scale (Amendment 4) under v2:** median removed share 0.66% at 150 companies
  against 0.52% under v1. The Amendment 4 projection was not refitted; scaling its 0.78% at 500
  companies by the same ratio gives about 1%, against the 5% gate (rough, not a fitted figure).
- **New systematic errors:** none introduced by v2 was found. Two pre-existing 10-K patterns
  remain (section 7).

## 6. Diagnostics (`pts.text.quality`; ok sections of original filings)

| Flag | v1 | v2 |
|---|---|---|
| ends in an incomplete sentence | 199 (2.0%) | 0 |
| possible cross-reference stop | 189 (1.9%) | 0 (by construction: v2 refuses those lines) |
| embedded next-item heading | 381 (3.7%) | 82 (0.8%) |
| abrupt length change vs prior filing (x3) | 206 (2.0%) | 91 (0.9%) |
| short vs the issuer's own history | 132 (1.3%) | 74 (0.7%) |
| v1/v2 disagreement > 10% | 821 sections (5.5%) | |

- The history flags are point in time (only filings available earlier). They exclude nothing.
- The embedded-heading flag caught all 7 AMR, 8 Marathon and 9 Noble sections, but its precision
  is low: in a check of six other flagged companies, five were legitimate market-risk sub-sections
  inside the MD&A or "See Item 7A ..." sentences. It is a review prompt only.

## 7. Remaining material issues and the proposed correction

Two 10-K MD&A heading styles, each one issuer's, both failing identically under v1
(`docs/prereg/B0_AMENDMENT7_PARSER_CORRECTION_PROPOSAL.md`):
- **A. `ITEM 7(A).`** 7 AMR 10-Ks, 2008-2014. Overruns of 750-1,082 words in six and 68,149 words
  in the 2014 10-K.
- **B. `Item 8. Financial Statements ... – Note 26 includes ...`** 10 Marathon 10-Ks, 2012-2021
  (a short closing passage lost); Noble Energy 2018 (section cut to 129 words, status short).

Together about 1% of the 1,687 ok 10-K MD&A sections. The proposed correction is two general
rules (parenthesised item letters; a next-item line that continues after its title with a dash
and further text is a reference), checked on all 60 fixture sections, the corpus diff and 15 new
10-K MD&A sections. It is not applied: v2 is frozen, and the amendment needs Brian's adoption.

## 8. Remaining limitations

- The fresh validation is an AI read with targeted human checks, not a human validation; no blind
  audit has been labelled, so the AI's false-pass rate here is unmeasured.
- 30 sections bound the error rate loosely (28/30: 78%-99%); 2 to 15 per stratum.
- The independent reference parser shares at least one blind spot with the extractor (pattern B).
- No plain-text filing was in the fresh sample (19 of 7,743 corpus documents).
- "Intended content" is judged from boundaries, headings and word counts, not by reading every
  paragraph.
- B-0's earlier sentence-level figures (boilerplate share, look-ahead comparison, new-sentence
  measures) were computed with v1. The look-ahead criterion was not recomputed under v2.

## 9. Recommendation

**B-0 spot-check gate: met under the amended procedure** (28 of 30, at least 27, decided).

**B-0 not closed yet.** Under Amendment 5 a substantial overrun and a repeated failure pattern
keep the affected form and section (10-K MD&A) out of B-1 until resolved, even though the gate
passes.
- 10-Q MD&A and 10-K Item 1A: no failure in either sample and no pattern found in the corpus;
  usable under v2.
- 10-K MD&A: held until Amendment 7 is adopted, applied and checked.
- Every B-1 text measure must use v2 (or its successor). The v1 sentence measures are not usable.

B-1a and B-1b pre-registration drafts are not written yet; per the instruction they follow once no
material extraction issue remains.
