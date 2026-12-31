# Corrections, revision 5.6 (2026-12-31)

A focused bugfix pass on revision 5.5 (c1defd1), answering the review probe
`review_phase6_7_rev55.py`. The probe was run unchanged before and after the fixes
(`results/p6p7_rev55_review_probe_before_after.txt`). Before: exit 1, five groups of counterexamples
reproduced, no probe errors. After: exit 0, no group reproduced, no probe errors. All five findings
were confirmed; none was challenged. No threshold changed, no paid call was made, no real SEC data
was downloaded and nothing was labelled.

Code: f0c28e6. Tests: `tests/test_ai_eval_rev56.py` (27 cases; 17 fail on c1defd1, the 10 that
pass there are the positive controls), plus one updated assertion in `tests/test_x1_pilot_dryrun.py`.

| # | Finding | Before (c1defd1) | After (revision 5.6) |
|---|---|---|---|
| 1 | A wrong value hid a unit, scale or period error | A prior-year answer and a thousands-for-millions slip each scored only `wrong_value`; the small-model screen counted 0 veto errors and let the model pass | `score_field` records `violations` apart (value, unit, scale, period). A scale slip against base-dollar gold is `wrong_unit`. The screen's veto counts any unit, scale or period violation; both cases now count 1 and fail. An ordinary wrong value still counts as one error, so the one-extra-error rule is unchanged |
| 2 | A 10-Q's year-to-date cash flow took the longest duration | With only the quarter tagged, the Q2 three-month figure became the year-to-date value | The fiscal-year start is read from the filing's own contexts (earliest non-annual start, span fitting the quarter number) and, where the prior annual report is tagged, must be the day after it ends. Only a fact from that start is kept; otherwise the field is unresolved with the reason, in `xbrl_unresolved.json` |
| 3 | A missing model record crashed the report | `KeyError` on the first document with no saved answer | `replay` returns the documents with no saved answer; the report names them per method, and their fields count as missing answers (errors) in the screen, as before |
| 4 | The built sample's size and quotas weren't rechecked after substitutions | 13 or 14 companies with familiarity 4/3/4, 4/4/3, 5/3/4 or 5/4/3 were accepted | `--check-built` refuses any total other than 14, a routine company outside the picks and reserves, and familiarity other than exactly 4, 4 and 4 |
| 5 | Evidence accepted wrong quantities and scales | "120 million shares", "$120 thousand" and "$100 thousand to $140 million" each supported USD 120 million | A printed scale word must give the answer's size; a quantity word after it must match the field's dimension; a currency sign can't support a share count; a range with different scales or kinds on its ends is not a range. Controls such as "$120 million", "$0.12 billion", "$110 to $130 million" and "120 million shares" for a share count still support |

## Documents

- `experiments/ai/x1_pilot/PILOT.md` (revision 5.6): the screen, ground-truth, check-built, compare
  and evidence sections describe the changes above; the offline-test list names the new file.
- `EXECUTION_CHECKLIST_REV5_4.md` and `ai/DECISION_MEMO_AI_2026-12-29.md`: the stale "Google billed
  after use" lines now say Google is prepaid with a $5 minimum (official billing page read
  2026-12-30; not re-read in this round). Pilot cash stays $10, the five-month upper bound $50.00.
- `experiments/ai/README.md` and `README.md`: revision 5.6, and the references to revisions 5.5 and
  5.6 and to the pilot's own checklist.

## Remaining limits

- The scorer still can't tell that a printed number is the quantity the field names when no unit
  word is printed ("revenue was 120" and "R&D was 120"), a GAAP figure from an adjusted one, or this
  period's figure from a comparative in the same quote; the period field, the XBRL context and
  Brian's audit are the only checks there (PILOT.md section 10).
- The fiscal-year start is inferred from the filing's own contexts. A 10-Q that tags no
  year-to-date context at all, or a company whose prior annual report isn't in the facts, relies on
  the span check alone; one that can't be settled is left out, never guessed.
- All of this is tested on synthetic filings only. The first real build on Brian's Mac is the first
  test on real XBRL.
