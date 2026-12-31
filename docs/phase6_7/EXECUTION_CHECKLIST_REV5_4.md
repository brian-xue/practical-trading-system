# Execution checklist, revision 5.4 (X1 pilot first, then X1, X2, X6 and the E6/E7 decisions)

2026-12-30. Supersedes `EXECUTION_CHECKLIST_REV5_3.md`, which is kept in this folder. Nothing on this
list has been started and no paid API call has been made. Every item marked **Approval** waits for
Brian's explicit yes; a yes to one item covers that item only. The $5 and $10 figures are proposals,
not spending approval.

**Correction, revision 5.6 (2026-12-31).** This list said Google bills the Gemini API after use. That
was wrong: Google's Gemini API is prepaid for new billing accounts since March 2026, with a $5
minimum purchase (official billing page read 2026-12-30). The pilot needs $10.00 of prepaid cash
(Anthropic $5, Google $5), and the five-month plan $50.00 at the upper bound. The pilot's current
step-by-step checklist is section 9 of `experiments/ai/x1_pilot/PILOT.md` (revision 5.6).

## 1. What changed since revision 5.3

The independent review of revision 5.3 (a8f18c9) was reproduced and every finding was confirmed; none
was challenged. Details, before-and-after evidence and the probe output on both revisions:
`CORRECTIONS_2026-12-30_REV5_4.md`. New tests fail on a8f18c9 and pass now
(`tests/test_ai_eval_rev54.py`, `tests/test_e6_bounded_rev54.py`).

1. **X1 scoring.** Unit dimension is checked before scale; XBRL gold carries its fiscal period and a
   different period is `wrong_period`; a quote must print the value (or name the period, or carry
   the going-concern wording); XBRL gold without a period is `gold_invalid`, never `correct`. A
   required part with no data (no absent fields, no going-concern positives) gives `not_shown`, never
   `passes`. Going concern gets recall, a false-positive rate and exact bounds, so always answering
   `no` fails. Run-to-run agreement leaves out cut-off pairs and splits same-correct from
   same-wrong.
2. **Spending.** Reserve, dispatch marker and settle are written under an exclusive file lock, so two
   processes cannot both use the same room. Holds stay counted across crashes; a settle or refund
   counts in its hold's month; the room never exceeds the month cap or the run cap. The upper bounds
   now count both permitted resends.
3. **Statistics (E6).** The sign-flip test assumes symmetry, so it is descriptive only. Two bounded
   tests with a guaranteed level under driver independence are added; they need about 200 or more
   cards for useful power, and no valid test can do much better at 36 cards (doc 14 §12). The interim
   is futility only, at two thirds of the planned cards, in code and documents alike. Human-AI power
   is simulated under the real stratified block design. 36 cards stay a learning journal.
4. **Execution integrity.** X2 decision rules are applied in code (`x2/decide.py`); X6 quiz and
   summaries run as separate stages; a second X6 seal covers the quiz, summaries, assignment,
   documents and prompt, and is checked before sessions, grading and scoring; recorded answers are
   bound to document, prompt, model, effort and cap (`StaleRecord`).
5. **A small X1 pilot** (`experiments/ai/x1_pilot/PILOT.md`) now comes before the five-month plan.

## 2. Step 1: the X1 pilot (a few days, about $1-3.50)

Full procedure in `experiments/ai/x1_pilot/PILOT.md` section 9. Summary:

| Step | Who | Time | Notes |
|---|---|---|---|
| `git switch research/phase6-7-selection-options && git pull`, `SEC_USER_AGENT` in his own shell | Brian | | Never committed |
| `select_sample.py`, `build_dataset.py` (14 companies, seed 20270115) | Brian's Mac | 15 min | SEC pages are not reachable from the cloud |
| Labels (about 50 rows) and 10 XBRL spot checks, `make_gold.py` until clean | Brian | about 1.25 h | |
| `tag_cases.py`, `make_subset.py`, `freeze.py` on both folders, regex and mock dry runs | Brian | 15 min | Free |
| **Approval:** the pilot runs, a cap of $5, Anthropic $5 and Google $5 prepayments | Brian | | Keys only in his shell |
| Smoke run per provider, then Haiku, Sonnet, Opus (8 hard documents) batches and Flash-Lite | Brian | minutes to a day | `--live --month-cap-usd 5` |
| `compare.py`, read `pilot_report.md`, check the rows every model got wrong | Brian | about 1.25 h | |

Cost (`scripts/x1_pilot_costs.py`): $1.23 typical, $3.33 upper; with the optional gemini-3.8-flash
arm $5.06 upper. The pilot requires $10.00 in prepaid cash ($5.00 each for Anthropic and Google).
Brian's time is about 2.5-3 hours over 2-3 days.

The pilot is exploratory. It cannot pass or fail any field kind and says nothing about production
readiness. Its companies, seed and folders are kept apart from the confirmatory X1 sample.

## 3. Step 2: the five-month plan, only if the pilot says it is worth it

Per-run costs from `scripts/p6_ai_costs_rev54.py` (output
`docs/phase6_7/results/p6_ai_costs_rev54.json`). "Upper" is every call at its whole cap, both
permitted resends of each cut-off answer, and each X6 quiz regenerated once.

| Model | X1 typical (upper) | X2 typical (upper) | X6 |
|---|---|---|---|
| claude-haiku-5-5 (batch) | $0.12 ($0.26) | $0.13 ($0.27) | |
| gpt-6-luna | $0.23 ($0.43) | $0.27 ($0.51) | |
| gemini-3.5-flash-lite | $0.88 ($1.85) | $1.08 ($2.29) | |
| gemini-3.8-flash | $3.51 ($6.51) | optional, unscheduled | |
| claude-sonnet-5-6 (batch) | $2.34 ($5.12) | $2.66 ($5.43) | summaries $0.23 ($0.36) |
| gpt-6.1-terra | $2.34 ($4.34) | | quiz $0.72 ($1.68) |
| claude-opus-5-6 (batch, reference, once) | $3.88 ($9.04) | | |

Batch reservations (unchanged caps): Sonnet X1 $4.99, Sonnet X2 $6.02, Opus X1 $8.27; a $10 month cap
covers each.

| Month | Work | Typical | Upper | Cash at upper |
|---|---|---|---|---|
| M1 | Anthropic: X1 Haiku and Sonnet | $2.46 | $5.38 | $10.00 |
| M2 | Google: X1 Flash-Lite and Flash | $4.39 | $8.35 | $10.00 |
| M3 | OpenAI: X1 and X2 gpt-6-luna, X1 gpt-6.1-terra, X6 quiz; X2 Haiku | $3.69 | $7.23 | $10.00 |
| M4 | X2 Sonnet and Flash-Lite | $3.74 | $7.72 | $10.00 |
| M5 | X1 Opus reference, X6 summaries | $4.11 | $9.39 | $10.00 |
| Total | | $18.39 | $38.07 | $50.00 |

Revision 5.3 had $18.39 / $32.49 / $39.57. Typical cost is unchanged; the upper bound rises because
it now counts the second resend and the quiz regeneration. Every month stays within $10 at the upper
bound, cash and largest reservation included.

Revision 5.7 uses the prepaid schedule in `scripts/x1_pilot_costs.py`. Starting with zero credit,
M1 and M5 each buy $10.00 from Anthropic, M2 buys $10.00 from Google, and M3 buys $10.00 from
OpenAI. M4 buys $5.00 each from Anthropic and Google after applying their remaining balances.
If the pilot runs first, apply its remaining Anthropic credit in M1 and Google credit in M2.

Prerequisites, labelling and steps are as in `EXECUTION_CHECKLIST_REV5_3.md` section 2, with these
revision 5.4 changes:

- X6: `freeze.py --exp x6` before generation; `make_summaries_and_quiz.py --stage quiz` in month 3
  and `--stage summaries` in month 5; then `freeze.py --exp x6 --stage materials` before the first
  session.
- X2: after scoring, `x2/decide.py runs/ai/out/x2_*.summary.json` applies the decision rules.
- A changed document, prompt or model after an answer is recorded stops the run with `StaleRecord`;
  rebuild and reseal instead of editing.

## 4. Brian's time

| Work | Hours |
|---|---|
| X1 pilot | 2.5-3, over 2-3 days |
| X1 confirmatory | 3-4 (if run) |
| X2 news triage | 3-4 |
| X6 reading study | about 7.5 (lite 5.5) |

## 5. What each result would decide (fixed before any run; full text in each `PROTOCOL.md`)

- **One rule for every floor and ceiling:** `fails` when the point estimate is on the wrong side,
  `meets` when the conservative bound clears it, `not_shown` otherwise, `no_data` with nothing to
  score. A field kind with a required part at `no_data` is `not_shown`. Only `meets` passes. A group
  with a cut-off answer is `incomplete`.
- **X1:** floors unchanged (0.98 numbers and periods, 0.90 guidance and qualitative, 2%
  hallucination ceiling, within 2 points of the flagship, agreement on correct answers at least
  0.95). Going concern adds recall at the 0.90 floor. At about 48 companies every field kind is
  screening only: a tier can be dropped, not adopted.
- **X2:** unchanged rules, now in code: add the cheapest model with at least 3 extra critical
  catches (25% of the rule's misses) at no more than 5 extra flags per 100 items; escalate for 2 more
  events; abandon below 2 events or above 10 extra flags per 100.
- **X6:** unchanged.
- **E6-1 / E6-2:** the planned sizes are descriptive. Doc 14 §12 sets out the two options.

## 6. Decisions that need Brian

1. **Approval: run the X1 pilot,** with a $5 cap, his own Anthropic key and $5 prepayment, and
   Google's $5 prepayment (revision 5.6 correction; it said post-paid). About $1.23 typical, $3.33 upper.
2. Whether to add the optional gemini-3.8-flash arm (upper bound $5.06, just over the $5 target).
3. Whether the pilot comes before the five-month M1 (default) or replaces it until its result is read.
4. Before the confirmatory X1 lock: keep the floors and treat X1 as screening (default), or set
   floors that 48 companies can show. Never after results.
5. E6-1, if ever started: (a) the sign-flip test with a stated symmetry assumption and a skew check,
   or (b) a bounded test with a guaranteed level that needs about 200 or more cards. 36 cards remain
   a learning journal either way.
6. Unchanged from revision 5.3: provider accounts and whether a Claude plan's API credit pays the
   Anthropic months; the optional X2 Gemini Flash month; E6-1 loss; whether to start E6/E7 at all;
   weekly hours.

## 7. Known limits

- Builders tested on fixture filings, not live SEC pages; the first real build may need fixes.
- Provider request shapes, batch handling and stop values are tested against stubs only.
- The file lock works between processes on one machine; it does not coordinate two computers
  writing one ledger.
- The quote check confirms that the value or period is printed in the quote, not that the quote
  means it; the guidance check is weaker.
- Prices and model names change; rerun the cost scripts with checked prices before the first paid
  call.
