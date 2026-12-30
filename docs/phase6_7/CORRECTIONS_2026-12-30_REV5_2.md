# Corrections, revision 5.2 (2026-12-30)

Revision 5.1 (commit a267cb4) built and tested X1, X2 and X6 end to end, but its tests used a stub
that copied the gold. A review walked through Brian's own steps from the builder to the decision
with a model that answers sensibly, and found seven faults. Each was checked here, reproduced and
fixed. The same walk through X6 found four more of the same kind. No floor, margin or decision rule
was lowered; one rule (what X1 can show) was stated openly, before any lock.

Nothing was run against a real API. No frozen result, forward record or sealed forecast was
touched.

## Evidence

- `tests/test_ai_eval_rev52.py`: 28 tests. All 28 fail on a267cb4 (run with the new test file
  copied into a worktree at that commit, with the imports of new functions made tolerant so that
  each test fails on its own) and all 28 pass on revision 5.2.
- `scripts/p6_rev52_before_after.py` scores the same cases with each commit's code; output in
  `docs/phase6_7/results/p6_rev52_before_after.json`. The table below quotes it.
- `scripts/p6_ai_costs_rev52.py`, output `docs/phase6_7/results/p6_ai_costs_rev52.json`: the
  restated month schedule.

| Case | Revision 5.1 | Revision 5.2 |
|---|---|---|
| Interval for 5 of 5 companies correct | [1.00, 1.00] | [0.549, 1.00] |
| Interval for 48 of 48 | [1.00, 1.00] | [0.9395, 1.00] |
| Interval for 0 of 3 | [0.00, 0.00] | [0.00, 0.632] |
| Verdict for a perfect score on 48 companies against a 0.98 floor | passes (lower bound 1.00) | `not_shown` |
| going_concern_language: gold "no", answer "no" with no quote | unsupported | correct |
| going_concern_language: gold "no", answer "not stated" | false_abstention | correct |
| Guidance period answered as `FY2026_guidance` against `FY2026` | wrong_period | correct |
| Guidance value answered as `"$520"` | wrong_unit | correct |
| Blank unit in `labels.csv` | passes `make_gold.py` and `freeze.py`, then scoring raises TypeError after the batch is paid | `make_gold.py` lists the problem and writes nothing |

## The seven faults from the review

### 1. X1's pass rule could be met with almost no evidence

Before: every interval was a percentile bootstrap over companies. With no errors, every resample is
perfect, so the interval is [1, 1] at any sample size, and a perfect score on 5 companies cleared a
0.98 floor. `PROTOCOL.md` also said a 0.98 floor "can be shown only if nearly every document is
right"; in fact about 48 companies cannot show it at all.

After: each bound is the more conservative of the bootstrap and the exact one-sided 95%
Clopper-Pearson bound over companies (`scoring.exact_bounds`, `cluster_bootstrap`). Each floor gets a
verdict per tier and group (`x1_verdicts`): `meets`, `fails`, `not_shown` or `no_data`, written into
the summary; only `meets` passes. `min_clusters_to_show` gives the sample sizes: a 0.98 floor needs
149 companies with no error (236 with one); a 0.90 floor needs 29, 46 or 61 with 0, 1 or 2 errors.
X1 at about 48 companies is therefore a screening stage for numbers, periods and hallucination: it
can drop a tier, not adopt one. The floors are unchanged. Brian may instead choose floors that 48
companies can show, before the lock (execution checklist, decision 2).

Tests: `test_small_perfect_sample_does_not_show_a_high_floor`, `test_what_48_companies_can_show`,
`test_verdicts_separate_not_shown_from_passes_and_fails`.

### 2. An interrupted Anthropic batch could not be collected

Before: one failed poll raised; rerunning the command refused because the calls were "already on
the ledger"; `--retry-uncertain` sent and paid for the batch again; answers were written only after
the whole loop, so a crash while collecting lost them; one unreadable result line raised and
stopped the run.

After: the batch state (`out/<exp>_<model>_batch.json`) records the batch id, model, tasks and calls.
Running the same command again finds an open batch and collects it without a new reservation or
request (`AnthropicBatch.resume`). Polls retry 5 times, then stop with "not collected yet" and keep
the state. Each answer is written as it is read, before its ledger line is settled; a rerun after a
crash settles only what is not settled yet. An unreadable result line goes to
`<state>.unreadable.jsonl` and its call is charged as uncertain. The budget now reloads pending
charges from the ledger.

Tests: `test_interrupted_batch_is_collected_on_rerun_without_paying_again` (with and without
`--retry-uncertain`: exactly one batch request and three settled calls), `test_crash_while_collecting_keeps_answers_and_rerun_settles_once`,
`test_unreadable_result_lines_do_not_stop_the_run`, `test_budget_reloads_pending_charges`.

### 3. going_concern_language scored about 0% on healthy companies

Before: a correct "no" with no quote was scored unsupported, and "not stated" was a false
abstention, so a model that read a healthy company's filing correctly scored near zero on the field.

After: for this field absence is the answer. Gold "no" with an answer "no" is correct with or
without a quote; "not stated" counts as "no"; a "yes" still needs a quote. Labels must be found,
"yes" or "no". The system prompt and the sheet say so.

Test: `test_going_concern_no_needs_no_quote_and_abstention_counts_as_no`.

### 4. A blank or unknown unit crashed scoring after the batch was paid for

Before: `make_gold.py` accepted any unit, and `freeze.py` sealed it; the scorer raised on the first
row with that unit, which comes after the paid run.

After: `make_gold.py` checks every row before writing and lists all problems at once: unknown field,
bad label, found without a number, a unit that is blank or not one of the field's units, guidance
without a period or with a badly written one, not_stated rows with a value, unit or period, and
not_stated for going concern.

Test: `test_make_gold_refuses_bad_labels_before_writing` (10 bad rows; `gold.json` not written).

### 5. No period format, and no rule for range guidance

Before: the sheet asked for "the period" with no format, so `FY 2027`, `fy2027` and
`FY2027_guidance` would all be marked wrong against `FY2027`; nothing said what to do with "between
$515 and $525 million".

After: the sheet and the system prompt say: range guidance at its midpoint with the range as the
quote; the period the guidance is for, written like `Q1FY2027` or `FY2027` in the company's fiscal
calendar. Periods are compared after removing spaces, upper-casing and dropping a `_guidance` suffix,
and values after removing `$`, `%` and thousands separators.

Tests: `test_guidance_period_suffix_dollar_sign_and_range_midpoint` and
`test_manual_walk_build_to_decision_with_a_sensible_model`, which builds a fixture release with
range guidance, labels it as a person would (`No`, `520`, `USD_millions`, `FY 2026`), makes the
gold, freezes it, runs a batch with a model that reads the document with regular expressions, and
checks that every answer is scored correct and every verdict is `not_shown` or `no_data`, never a
pass.

### 6. X2 labelling unblinded the labeller

Before: `labels.csv` held only item ids, and the text sat in `items.jsonl` beside the rule's flag
and the item's source, so reading an item meant seeing whether the rule flagged it and whether it
came from a price move.

After: `experiments/ai/x2/label.py` shows one item at a time (position, id, form, day, 8-K items,
text), saves each answer as typed, resumes where it stopped and can export one text file per item.
The "did this item cause the move" question is a separate pass (`--cause`) that runs only once every
held-out item has a severity and writes `cause.csv`, never `labels.csv`. `make_gold.py` adds
`is_cause_of_move` for anchor items. The builder had also written five values into the four-column
sheet; fixed.

Tests: `test_labels_sheet_and_viewer_are_blind`, `test_label_tool_saves_each_answer_and_resumes`,
`test_cause_pass_waits_for_severities_and_feeds_gold`.

### 7. Month 1 included work that could not run in month 1

Before: month 1 was X1 Haiku and Sonnet plus X2 Haiku ($2.12 typical, $2.46 upper), but X2 needs
its held-out labels sealed first, and the card question asked about starting "X1 month 1".

After: month 1 is X1 only ($2.04 typical, $2.34 upper, $5 prepayment); X2 Haiku moves to month 3.
Totals are unchanged within a cent ($14.42 typical, $21.39 upper, $24.30 cash). The checklist puts
the free build, the labelling, `make_gold.py`, `freeze.py` and the dry runs before any paid call.

Test: `test_month_one_is_x1_only`.

## Four more of the same kind, found in X6

1. No blind grading sheet existed, and `answers.jsonl` stores the condition next to each answer.
   `experiments/ai/x6/grade.py` writes a shuffled sheet with opaque row numbers and no company,
   filing or condition, and `--finish` checks every row before writing `grades.csv`.
2. `session.py` saved a document only after its last answer, so a stop mid-quiz lost the reading
   time, and reading again would spoil the measure. Each answer is now saved as typed, and the same
   command resumes at the next question without timing again.
3. A typo in the forecast probability, or a reading time of zero (a stray Enter), crashed
   `score.py` at the end. The probability is asked again until it is a number from 0 to 1, and a
   reading under 60 seconds restarts the clock.
4. `score.py` quietly scored fewer questions when a grade was missing. It now stops with a list.

Tests: `test_x6_interrupted_session_keeps_reading_time_and_resumes`,
`test_x6_stray_enter_restarts_the_clock`,
`test_x6_grading_sheet_is_blind_and_finish_checks_before_writing`.

## Also fixed along the way

- The offline replay adapter recorded placeholder answers to the answer log, which a later paid
  run would have replayed as if they were model answers. It no longer records.

## Remaining limits

- The "sensible model" is a regular-expression reader over fixture filings. It shows that correct
  answers are scored correct through the whole chain; it says nothing about how a real model will do.
- Batch polling and collection are tested against a stub that fails and recovers as described in
  Anthropic's documentation, not against the real service.
- The scorer itself still raises on a blank unit; the guard is in `make_gold.py`, before gold is
  written and sealed.
- The blind sheets remove written cues, not memory.
