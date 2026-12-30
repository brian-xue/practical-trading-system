# Corrections, revision 5.4 (2026-12-30)

An independent review of revision 5.3 (commit a8f18c9, the probe script `review_phase6_7_rev53.py`)
found remaining gaps in X1 scoring, the spending controls, the E6 statistics and execution
integrity. Every finding was reproduced independently. None was challenged as wrong; three probe
sections no longer run as written on revision 5.4 because the data format changed on purpose (see
Evidence). No floor, ceiling, margin, alpha or decision rule was lowered. Nothing was sent to a
paid API, and no frozen result, forward record, sealed forecast or Track A file was touched.

This round also adds a small X1 pilot (`experiments/ai/x1_pilot/PILOT.md`), kept separate from the
confirmatory X1 dataset.

## Evidence

- **Regression tests.** `tests/test_ai_eval_rev54.py` (25 tests) and
  `tests/test_e6_bounded_rev54.py` (10 tests), one or more per reviewer counterexample. Copied into
  a worktree at a8f18c9 with tolerant imports, 23 of 25 and 9 of 10 fail there; all 35 pass on
  revision 5.4. The three that pass on a8f18c9 guard behaviour that already held (the period check
  once the gold carries a period; a partial batch kept pending across a restart; the per-card
  triangle-inequality bound).
- **Reviewer's probe, before and after.** Run unchanged on a8f18c9 and on revision 5.4; both
  outputs, with notes on the sections that stop, are in
  `docs/phase6_7/results/p6p7_rev54_review_probe_before_after.txt`.
- **Statistics.** `scripts/p6p7_rev54_stats.py` writes `results/p6p7_rev54_stats.json` (exact
  enumeration of both counterexamples; 2,000 simulated journals per world; 600 per human-AI row).
- **Costs.** `scripts/p6_ai_costs_rev54.py` writes `results/p6_ai_costs_rev54.json`; the revision
  5.3 script and JSON are kept unchanged as its record.
- **Pilot.** `tests/test_x1_pilot.py` (14 tests, offline); `scripts/x1_pilot_costs.py` writes
  `results/x1_pilot_costs.json`.

| Case (probe or test) | Revision 5.3 | Revision 5.4 |
|---|---|---|
| 40 stated numbers, 0 absent; hallucination ceiling required | `passes` | `not_shown`, `screening_only` |
| XBRL gold with no fiscal period | `correct` for any answer | `gold_invalid` (refused) |
| Answer for the wrong fiscal year, gold has a period | `correct` (probe) | `wrong_period` |
| Quote that does not contain the value | `correct` | `unsupported` |
| Value in shares where gold is in USD (same scale) | `correct` | `wrong_unit` |
| Constant "no" on going concern, 1 positive in 48 | `passes` (accuracy 97.9%) | `fails` (recall 0 of 1) and `screening_only` |
| Repeat pair where one answer was cut off | 10 pairs counted, agreement 0.0 | 0 eligible pairs, agreement `None` |
| Same wrong answer twice | counted as agreement | `same_answer_error`, kept apart from `same_answer_correct` |
| Two processes reserve $6 each under a $10 cap | both succeed, $12 held | second refused, $6 held |
| $8 hold from last month settles at $2 this month | this month −$6 spent, $16 room | settle counted in the hold's month; room never above the cap |
| X1 Sonnet upper bound | $4.14 (one resend) | $5.12 (both permitted resends) |
| X6 quiz upper bound | $1.20 | $1.68 (one regeneration per quiz at twice the cap) |
| X2 flags beyond the deterministic rule, incremental critical recall | not computed by the code | computed; the decision rule reads them (`x2/decide.py`) |
| Same item id, document changed, recorded answer | old answer replayed | `StaleRecord` raised |
| X6 material build | summary and quiz in one call | separate `--stage` runs |
| X6 seal | protocol only | quiz, summaries, assignment, prompts also sealed, checked before sessions, grading and scoring |
| E6-1 skewed null, 36 cards (sign-flip) | false pass 28.2% | sign-flip descriptive; bounded tests 0 |
| E6-2 linked calls, 7 drivers | false pass 22.7% (McNemar) | driver-level bounded tests 0.8% |
| Interim point | doc: 24 cards at every size; code: two thirds | one function, two thirds, in code and docs |

## P0.1 X1 scoring

- **Unit dimension.** Each unit has a dimension (`scoring.UNIT_DIM`: currency, shares, ratio,
  count). An answer in another dimension scores `wrong_unit` before any scale conversion, so a value
  in shares can no longer match a value in dollars at the same scale.
- **Fiscal period.** `make_gold.py` records the period of every XBRL-derived field
  (`xbrl_period`). XBRL gold without a period is `gold_invalid` and is left out of every rate and
  listed, never scored `correct`. With a period, an answer for another period is `wrong_period`.
- **Quotes.** `quote_supports` checks that the supporting quotation appears in the document and
  carries what it is offered for: the number as given, the period's label or fiscal year, or
  going-concern wording; otherwise `unsupported`. For guidance revisions the check is weak (a
  guidance word) and is reported as such.
- **Missing populations.** Every required part of a verdict (accuracy floor, hallucination ceiling,
  recall where it applies) must be measured. A part with no data makes the kind `not_shown`,
  never `passes`, and the summary names what is missing.
- **Rare labels.** Binary labels (going-concern language) get confusion counts, positive-class
  recall, the false-positive rate and exact one-sided bounds. Recall on the positives must meet the
  accuracy floor; a classifier that never says "yes" fails on recall. With fewer positives than
  the floor needs, the kind is `screening_only`.
- **Repeatability.** Pairs where either answer was cut off or the gold is invalid are excluded and
  counted. Agreement is split into the same correct answer, the same wrong answer and the same
  outcome with different answers, so a consistent error is not read as reliability.

## P0.2 Spending controls

- **Atomic reservation.** The monthly ledger is append-only and every reserve, dispatch marker and
  settle happens under an exclusive file lock (`fcntl`). The room is recomputed under the lock, so
  concurrent processes cannot both reserve the same dollars (tested with real processes).
- **Pending holds.** A reserve stays counted at its worst case until it is settled. A crash after
  reserving, or after dispatch, leaves the worst case counted; a restart sees it. A partial batch
  keeps the unrecorded requests pending, and a resume sends only those.
- **Month boundaries and refunds.** Every settle carries the month of its hold. A hold made in
  December and settled in January changes December's spend, never January's room. A refund or
  stray credit cannot raise the room above the approved cap: the room is the month cap (and the run
  cap) minus what is spent and held, and never more than either cap.
- **Worst cases.** Upper bounds now include both permitted resends of a cut-off answer (X1 4,000 →
  8,000 → 16,000; X2 1,000 → 2,000 → 4,000), one X6 quiz regeneration at twice the cap, and each
  month's peak reservation (largest batch plus the resend reserve). Each month's upper bound, peak
  reservation and cash are within $10.

| | Typical | Upper | Cash |
|---|---|---|---|
| Five-month plan, revision 5.3 | $18.39 | $32.49 | $39.57 |
| Five-month plan, revision 5.4 | $18.39 | $38.07 | $45.64 |
| Month upper bounds, revision 5.4 | | M1 $5.38, M2 $8.35, M3 $7.23, M4 $7.72, M5 $9.39 | |

Typical costs are unchanged; only the worst cases grew.

## P0.3 Statistical guarantees

Full text: doc 14 §12. Summary:

- Both counterexamples reproduced exactly (table above).
- New tests in `src/pts/research/e6_bounded.py`: Hoeffding and a betting e-value, on per-card bounds
  fixed at sealing by the triangle inequality. **Guaranteed** level 5% under independence across
  drivers, for any skew, tails or within-driver dependence. **Assumed**: driver independence.
  **Empirical**: everything about power and about common shocks.
- They hold level in every simulated null (0 false passes) but are weak: about 6% to 10% power at
  96 cards for an edge that the sign-flip test detects 92% of the time, and useful power only near
  192 to 300 cards.
- No valid test can do much better at 36 cards: in the reviewer's world, data from the common path
  are identical to those of a forecaster whose absolute loss is 1 pp lower than BA's on every card
  (revision 5.5 correction: this note first said 9 pp, the gap between the forecasts, not between
  their losses), so any level-5% test has power at most 0.05 / 0.282 = 17.7% against that small,
  steady edge. The bound is 63% at 72 cards and vanishes at 96.
- The interim is one function, `interim_cards` (two thirds), used by code and documents; it is
  futility only and cannot raise the false-pass rate.
- Human-AI: power now simulated under the actual stratified, block-randomised design with a
  re-randomisation test (valid by construction). It stays descriptive at the planned sizes.
- 36 cards stay a descriptive learning journal. No threshold was changed to recover power.

## P1 Execution integrity

- **X2.** `scoring.summarise_x2` reports flags beyond the deterministic rule, incremental critical
  recall (critical events the model catches that the rule misses) and false positives on hard
  negatives. `experiments/ai/x2/decide.py` applies the protocol's rule: add the cheapest model that
  catches at least 3 critical events beyond the rule and at least 25% of the rule's misses with at
  most 5 extra flags per 100 items; abandon if the best model catches fewer than 2 or needs more
  than 10 extra flags per 100.
- **X6.** `make_summaries_and_quiz.py --stage summaries|quiz` runs each stage alone; the quiz stage
  needs no summary model. `freeze.py --stage materials` seals the quizzes, summaries, assignment and
  prompts; session, grading and scoring refuse unsealed or changed materials.
- **Response binding.** Every record carries a binding: hashes of the document text and the prompt,
  the model, the effort and the cap. `RecordedAdapter` and `runner.call_record` refuse a record
  whose binding differs (`StaleRecord`), so a changed document, prompt or model cannot replay an old
  answer.
- **Documents.** The three experiment protocols, the experiment README, the cost comparison, the
  roadmap and the memo are updated in the repository and on Drive.

## What this does not change

The accuracy floors, hallucination ceilings, alpha, the benchmark set, the X1 lock procedure and
the Track A restrictions. Revision 5.3 records and results are kept.

## Addendum: second review of the pilot scripts (2026-12-30)

A review of commit c8b9b42 found five faults in the pilot scripts. Each is fixed, with a test in
`tests/test_x1_pilot.py` that fails on c8b9b42:

1. **Rows every model got wrong.** `compare.py` required every model to have answered a row,
   counting the flagship, which answers only the 8 hard documents, so a row that the three other
   models all missed on any other document was never listed. A row is now listed when every model
   that scored it got it wrong and at least two models scored it (truncated and invalid-gold rows
   are not answers; the rule baseline is not a model).
2. **Unverified gold.** `compare.py` scored XBRL fields that the owner's spot audit disputes
   (`verified: false`). They are now left out of every share, error count, the going-concern
   figures and the small-model screen, as in the confirmatory scorer, and counted
   (`unverified_gold_rows`) and listed (`unverified_gold`) instead.
3. **Intervals.** The "exact 95% interval" treated every field as an independent trial. The report
   now uses the confirmatory scorer's `cluster_bootstrap` over companies (90%, the more conservative
   of the cluster bootstrap and the exact bound with n = companies), labelled as such.
4. **Stop at the cap.** `run.py` now turns `BudgetExceeded` into one line, `stopped at the cap: ...`,
   with exit code 1, so the step 9 smoke runs end with a message, not a traceback. The answers
   recorded before the stop are kept.
5. **Module order.** `select_sample.py` imported `build_dataset` by name and could pick up
   `x2/build_dataset.py` when a test or session had loaded it first. It now loads
   `x1/build_dataset.py` by its path.

No threshold, cost figure, sample rule or confirmatory script changed.
