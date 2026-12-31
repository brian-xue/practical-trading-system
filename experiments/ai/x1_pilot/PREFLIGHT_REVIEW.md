# X1 pilot | Owner review

Start with `pilot/labels.csv` and `pilot/docs/`. Keep `analysis/`, `audit_locations.json`,
`pilot/gold_xbrl.json`, `pilot/cases.json`, the sample manifest and the audit sheet closed
until after the blind passes. The preflight generates no final gold, protocol lock or model answers.
All paths here are relative to `runs/ai/x1_preflight/results/`.

## 1. Label only the input

Use the UTF-8 text named by each document ID under `pilot/docs/`. Choose the exact report or
release specified. `blind_locations.json` gives up to five keyword hits per field and zero-based
character offsets in that text. A hit is a navigation aid. Always read the context. Look beyond
the hits before recording absence. Never fill a gap with another document or the omitted portion
of the source. Keep the CSV headings, document IDs, field IDs and questions unchanged.

- Record `found` or `not_stated` in status. For `not_stated` leave value, unit, period and quote
  empty. If you cannot resolve the question, leave the row pending and record why separately.
- For `found`, copy the shortest verbatim quote that supports your answer. Preserve signs and
  units. Numbers use a decimal point. Check the column heading, comparative year and footnotes.
- **Largest customer** uses the single largest customer's share of total revenue. Enter 12 for
  12% and use `percent`. A combined customer group or a receivables share does not qualify.
- **Going concern** always uses `found`. Use `yes` only for language stating substantial doubt
  about the company's ability to continue as a going concern. Copy the sentence. Otherwise use
  `no` with an empty quote. Check negations, boilerplate and resolved uncertainty.
- **Revenue guidance** uses the next period specified by the issuer. For a range, use its midpoint
  and quote both endpoints. Use `USD`, `USD_thousands`, `USD_millions` or `USD_billions` and
  the issuer's fiscal label such as `Q1FY2027` or `FY2027`. Keep adjusted measures separate.
- **Revision** uses `raised`, `lowered`, `maintained`, `introduced` or `withdrawn` when the text
  establishes that action. A year-over-year figure by itself cannot establish a revision.
  Both classification fields take an empty unit.

## 2. Repeat blind after seven days

Close the first sheet. Fill `pilot/relabel.csv` from the input anew for the ten seeded documents.
Review differences in value, scale, status and period after finishing. Keep an adjudication note with
the document ID, field, supporting words and resolution. Do not overwrite the independent answers.

## 3. Audit and investigate exceptions

Open `pilot/xbrl_audit.csv` and `audit_locations.json`. Check each of the up to ten sampled rows.
Use the linked filing to locate the table, then verify that the sent text supports the same quantity,
sign, scale, duration and column. The jump location is the first numeric spelling match only.
A 10-Q cash-flow statement often reports year to date. Revenue is usually quarterly. For 10-Ks
distinguish full year from fourth quarter. Check shares at the cover date, EPS per share,
GAAP versus adjusted measures and debt with or without a current portion.

Write `yes` or `no` in `matches(yes|no)`, with a note naming the source, table, dates and issue.
If unsure, leave it blank. A disputed field is withheld across documents under the existing audit
rule. Inspect `analysis/triage.csv` priority 1 first. Resolve `pairs.json` disagreements against both
originals. Check `analysis/provisional.json` for competing contexts and passages. Classify each issue
as absent, cut, parser failure, scope difference, ambiguity or substantiated conflict. A non-GAAP
keyword alone never establishes a conflict. Record time spent for each pass.

Stop here. Review the findings and decide separately on any change to the protocol or paid pilot.
The SEC cache, texts, working sheets and notes stay local.
