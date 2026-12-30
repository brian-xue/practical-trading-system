# Corrections, revision 5.3 (2026-12-30)

A check of revision 5.2 (commit dc47294) before the X1 lock found four gaps. Each was reproduced
and fixed. No floor, ceiling, margin or decision rule was lowered. Nothing was run against a real
API, and no frozen result, forward record or sealed forecast was touched.

## Evidence

- `tests/test_ai_eval_rev53.py`: 20 tests. All 20 fail on dc47294 (run with the new test file
  copied into a worktree at that commit, with the imports of new functions made tolerant so that
  each test fails on its own) and all 20 pass on revision 5.3.
- `scripts/p6_rev53_before_after.py` runs the same cases through each commit's code, with a stub
  provider that cuts off one answer at the cap; output in
  `docs/phase6_7/results/p6_rev53_before_after.json`. The table below quotes it.
- `scripts/p6_ai_costs_rev53.py`, output `docs/phase6_7/results/p6_ai_costs_rev53.json`: per-run
  costs with the new caps and the restated month schedule.

| Case | Revision 5.2 | Revision 5.3 |
|---|---|---|
| X1 answer cap (tokens, thinking included) | 1,500 | 4,000 |
| X2 answer cap | 300 | 1,000 |
| X1 answer cut off at the cap: outcome of its fields | `schema_failure` | `truncated` |
| Same run: numeric schema-failure rate (3 filings, 1 cut off) | 0.333 | 0.0 (cut-off answer left out) |
| Same run: cut-off items listed in the summary | not reported | `c0-periodic` |
| Same run: provider stop value kept in the record | not recorded | `max_tokens` |
| Resend of cut-off items only | not available | `--resend-truncated N` |
| 45 of 48 numbers right against the 0.98 floor | `not_shown` | `fails` |
| 42 of 48 guidance values right against 0.90 | `not_shown` | `fails` |
| 1 of 40 absent numbers invented against the 2% ceiling | `not_shown` | `fails` |
| 48 of 48 numbers right | `not_shown` | `not_shown`, `screening_only` (needs 149) |
| guidance_revision, 30 stated all right, 10 absent none invented | `not_shown` | `not_shown`, `screening_only` (ceiling needs 149 absent) |

## 1. Answers cut off by the output cap scored as model failures

Haiku 5.5, Sonnet 5.6 and Opus 5.6 think by default, and the adapter sends effort low. On all three
providers the output cap includes thinking: Anthropic `max_tokens`, OpenAI `max_output_tokens`
(reasoning included) and Google `maxOutputTokens` (thought tokens included, per Google's thinking
guide, read 2026-12-30). X1's cap was 1,500 tokens for a 10-field answer of about 800 to 900. A
cut-off answer failed to parse, every field scored `schema_failure`, the group read `fails`, a rerun
replayed the same answer from the record, and nothing said why.

Fixed:
- Caps sized for thinking: X1 4,000, X2 1,000, X6 summary 3,000, X6 quiz 6,000 (`adapters.CAPS`).
- Every record keeps the provider's stop value; `max_tokens`, `model_context_window_exceeded`,
  `incomplete:max_output_tokens` and `MAX_TOKENS` count as cut off (`is_truncated`). Batch records
  keep it too.
- A cut-off X1 answer scores `truncated` on each field, is left out of every rate and is listed
  under `truncated_items`. A field kind with any cut-off answer gets `incomplete`, never a verdict.
  A cut-off X2 item gets no severity, is flagged and left out; the summary says `complete: false`.
- `run.py --resend-truncated N` resends only the cut-off items, at twice the cap (at most 16,000),
  at most twice per item, at standard price and through the month's ledger. If more than N items
  qualify it sends nothing and says so, because a cut-off rate that high is a cap problem for the
  owner. Each resend has its own call id, so a replay never returns the cut-off answer. Repeat
  items (`#r2`) are not resent.
- X6: a cut-off summary stops the builder with nothing written; a cut-off quiz is asked again once
  at twice the cap.
- Costs restated: typical output now counts thinking at low effort (an assumption); the upper bound
  is every call at its whole cap plus a resend reserve (5 items per X1 run, 10 per X2 run). The work
  no longer fits four months within $10, so it spreads over five (see the checklist). The Anthropic
  batch reservation, all requests at their caps at once, is $4.99 for Sonnet X1 (run cap at least
  $5), $6.02 for Sonnet X2 and $8.27 for Opus X1.

## 2. "fails" meant two different things

`x1/PROTOCOL.md` said a tier fails when the point estimate is on the wrong side of the floor. The
code needed the whole interval on the wrong side, so 45 of 48 (0.9375, interval 0.846 to 0.983)
against 0.98 read `not_shown`. The code now follows the protocol: `fails` when the point estimate is
on the wrong side, `meets` when the conservative bound clears the floor or ceiling, `not_shown`
otherwise. X1's and X2's protocols and the execution checklist state the same rule, and a test
checks that they do.

## 3. guidance_revision could never pass on X1

Its 2% hallucination ceiling needs 149 releases with no guidance and its 0.90 floor needs 29 that
state guidance; X1 has about 40 releases in all. The ceiling stays. X1 now marks guidance_revision
`screening_only`, as for numbers and periods: a tier can be dropped for it, not adopted, and
adopting one needs a later confirmation set of about 150 companies with its own approval. The
summary reports, per field kind, `decidable` (`pass_possible` or `screening_only`), the reason, and
the counts of companies with and without the field. Qualitative fields can still pass on X1 with
29 or more companies.

## 4. The decision did not say what a yes commits Brian to

The X1 question on the task did not say that the builders and the labelling run on Brian's Mac
(about 3 hours; SEC pages are not reachable from the cloud sessions), that the floors are chosen
before the lock, or that month 1 to 4 results are provisional until the month 5 Opus reference.
`EXECUTION_CHECKLIST_REV5_3.md` section 7 states the three steps and the provisional status, and the
task's question repeats them.

## What did not change

The floors (0.98 numbers and periods, 0.90 guidance and qualitative), the 2% ceiling, the 2-point
flagship margin, the 0.95 run-to-run agreement, X2's and X6's decision rules, the conservative
interval, the X1 data design and every earlier result.
