# X1 | What Luna recovered from 26 SEC documents

31 December 2026 · Phase 6 exploratory pilot · [Local run 14e25c0](https://github.com/brian-xue/practical-trading-system/blob/14e25c0e1b108379b28f504597e75c295eb9e81c/docs/phase6_7/results/x1_luna_summary.md) · [Preflight 062d8dc](https://github.com/brian-xue/practical-trading-system/blob/062d8dcd61ac2a62ab6e94019be739076d912ae6/docs/phase6_7/results/x1_preflight_summary.md)

**Keep Luna as the first reader for this pilot. Keep paid escalation on hold.**
Of 101 cases where the deterministic table reader failed to locate a row
or interpret it, Luna supplied 95 answers with a quote and header. Of
those, 92 also agreed with the structured candidate under the specified
checks. Review the evidence before trusting answers downstream. The main
open questions are which answers refer to the right accounting line and
how much time verification takes.

**Blind review.** This report uses public counts only. Keep local answers,
audit examples and source comparisons closed until both blind passes are
complete. No new download, field edits or model run are needed.

## What changed on the same text

The local coordinator reported one isolated gpt-6-luna pass at low effort per
document. The run used the original 14 periodic filings and 12 earnings
releases. Every document had seven numeric questions. The local coordinator
attests to model identity and isolation. GitHub contains aggregates only.

| Measure | Result | What it measures |
|---|---:|---|
| Regex answers | 4/182 (2.2%) | Baseline numeric coverage |
| Luna answers | 131/182 (72.0%) | Net increase of 127 answers, 69.8 percentage points |
| Quote and header checks | 130/131 (99.2%) | Textual support among returned answers |
| Quote, header and eligible candidate checks | 111/182 (61.0%) | Share of all numeric questions with this evidence |
| Same checks among eligible questions | 111/120 (92.5%) | Agreement conditional on a usable reference and input spelling |
| Same checks among answers | 111/131 (84.7%) | Share of answers that can clear the whole screen |

The quote must occur in the input after whitespace normalization and pass
the signed-number check. The supplied header must occur somewhere in the
input. These tests cannot link a column heading to a particular cell.
The candidate check adds compatible unit dimension, normalized amount,
fiscal label and explicit time basis. Relative tolerance is 0.5% for most
amounts and 1% for diluted EPS. The issuer supplies both the text and
XBRL, so a shared error can survive every check.

## Did the improvement reach the difficult tables?

| Original diagnosis | Rows | Regex answers | Luna with quote and header | Also consistent | Answered but inconsistent | Abstained |
|---|---:|---:|---:|---:|---:|---:|
| Could not locate a row | 65 | 1 | 59 | 58 | 1 | 6 |
| Row interpretation unclear | 36 | 1 | 36 | 34 | 2 | 0 |
| Combined | 101 | 2 | 95 | 92 | 3 | 6 |

The 92 agreements represent 91.1% of the difficult set. All six eligible
abstentions came from missing rows. The public report cannot identify
which of amount, unit, period or basis explains the three discrepancies.

The other 19 eligible cases all passed the screen. They include the 16
provisional matches, **two cases where the matching table was lost from the
input and one prior table disagreement**. These last three still need source
review. A number elsewhere in a report and an unrelated header could pass.

| Document kind | Answers | Eligible matches | Other eligible cases, all matched | Difficult cases matched | Minimum contributing documents in difficult set |
|---|---:|---:|---:|---:|---:|
| Periodic | 74/98 | 64/68 | 12 | 52/56 | 12 of 14 |
| Release | 57/84 | 47/52 | 7 | 40/45 | 9 of 12 |

These splits follow by subtraction. The preflight lists the difficult rows
in each document. Four periodic misses can exhaust at most two documents
because the three smallest counts are 1, 1 and 3. One release had zero
difficult rows. Among the rest, the smallest counts are 2, 2 and 4, so five
misses can exhaust at most two more. **At least 21 of 26 documents**
therefore contributed an agreement on a difficult row. This is a lower
bound from the public margins. The actual document count is private.

The 12 releases reuse later periodic references for retrospective checking.
The 111 matches count document questions. They can include the same
issuer-field twice and cannot establish what was known on release day.
Only one 10-K was present.

## Which questions remain open?

| Preflight eligibility | Consistent answers | Other answers | Abstentions | Invalid | Total |
|---|---:|---:|---:|---:|---:|
| Eligible | 111 | 3 | 6 | 0 | 120 |
| Spelling only in longer filing | — | 1 | 12 | 0 | 13 |
| No recognized spelling even in full text | — | 4 | 16 | 0 | 20 |
| No recognized tag for accession | — | 5 | 15 | 0 | 20 |
| Competing current values | — | 7 | 2 | 0 | 9 |
| All | 111 | 20 | 51 | 0 | 182 |

Only three of the 20 answers outside the full screen failed an available
candidate comparison. The other 17 lack an eligible comparison, including
16 with a quote and header. The single quote-check failure falls in periodic
cash and equivalents without a recognized tag. Each of those three marginal
groups contains the sole gap. The aggregate cannot distinguish a missing
span from a signed-number failure.

**45 of 51 abstentions (88.2%)** also lack an eligible comparison. This
includes 12 of the 13 questions whose target spelling fell outside the
input. An abstention may be appropriate. Test an answer-blind window that
keeps a table, date headings and units together before paying another model
to read the same truncated input. The Luna run tested extraction from
supplied text. Its ability to select passages from full HTML remains untested.

| Field | Answered / 26 | Consistent / eligible | Provisionally scored |
|---|---:|---:|---:|
| Revenue | 20 | 17/19 | 0 |
| Net income | 23 | 22/24 | 0 |
| Diluted EPS | 23 | 23/23 | 0 |
| Operating cash flow | 17 | 16/17 | 4 |
| Cash and equivalents | 20 | 15/16 | 12 |
| Noncurrent long-term debt | 14 | 6/6 | 0 |
| Shares outstanding | 14 | 12/15 | 0 |

- **Debt** accounts for 8 of the 17 answers without an eligible comparison.
  All six eligible debt rows matched. Inspect noncurrent debt, current
  maturities and consolidated scope before interpreting the remaining eight.
- **Diluted EPS** had 23 agreements and no provisional score. Check GAAP
  versus adjusted EPS and the correct period in a sample of agreements.
- **Shares** had three of the nine eligible misses. Compare the actual
  outstanding count at the cover date with period-end shares and exclude
  weighted averages. Marginal counts cannot assign the three misses to
  abstentions versus disagreements.

## How far the scores go

On the pre-existing 16 provisional rows Luna scored **16/16**, against
**0/16** for regex. These rows cover just 12 documents from seven issuers.
Twelve concern cash, for which regex had no pattern. On four operating
cash-flow questions regex abstained twice and failed the period check twice.
All three scored periodic cash-flow answers from Luna explicitly gave a
year-to-date basis. The scored rows had no reported Luna unit, scale,
period or value violations.

This subset represents 8.8% of numeric questions and favors rows that the
table reader could already verify provisionally. **None of the 101 difficult
rows had a score.** In total, 166 numeric questions, 14 fiscal labels and
52 owner questions remain unscored. One response outside the numeric set was
invalid. Its field and cause are absent from the aggregate. Overall accuracy,
hallucination rate and performance on qualitative judgements remain unknown.

## Spending and next checks

1. **Preserve the blind work.** Complete the original 52 owner labels and
   20 repeats after the seven-day interval. Preserve the ten seeded audits
   separately from targeted diagnostics. Keep the original disputed-field
   rules and record exposure to any answers.
2. **After both passes, investigate the exceptions from the cached run.**
   Under `runs/ai/x1_luna_v1/`, use the private `evaluation.json` and
   corresponding `jobs/Dxx/response.json` alongside the original source.
   Start with the original 12 priority cases. Include all 20 answers outside the full screen and
   six eligible abstentions. The union is 31 numeric questions. Seven
   competing-value answers already occur among the 20, leaving two
   competing-value abstentions, two lost tables and one disagreement to add.
   Inspect the one invalid response separately. Keep the individual cases local.
3. **Check successes too.** Sample the 92 difficult agreements independently
   of the exception list. Inspect the actual line, dated column, scale,
   GAAP scope and duration. Record false matches and minutes per check.
   The 32 targeted checks above would take about 64 minutes at the earlier
   two-minute assumption, before overlap with seeded audits. This excludes
   blind work, sampling successes and exhaustive review. No time saving has
   yet been measured.
4. **Revisit escalation only for a specific failure.** On these inputs the
   eligible agreement measure has room for at most nine additional matches
   out of 120 if all current matches hold. A stronger reader might also
   catch false agreements, which this measure would miss. Require reviewed
   evidence of incremental benefit and time saved after rechecking. The
   Codex run used no separate provider API runner. Codex usage, latency and
   dollar cost were not measured. No flagship or alternate small model ran.

No protocol, thresholds, labels, sample or deployment changed. See the
[decision](X1_PREFLIGHT_DECISION.md), [local method](X1_LUNA_LOCAL.md) and
[preflight analysis](X1_PREFLIGHT.md).

## Reproduce from GitHub alone

Run from the repository root with Python 3.12. This reconciles the public
tables and recomputes the coverage, field splits and document bounds. It
does not replay private predictions or issue network requests.

```sh
python3 experiments/ai/x1_pilot/analyze_luna.py
```
