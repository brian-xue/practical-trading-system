# Phases 6-7, revision 5.5: corrections, 2026-12-30

Scope: the seven defects that the independent review of revision 5.4 (b790136) reproduced, the E6
counterexample, Google's billing and the X1 pilot checklist. No threshold, floor, ceiling or
margin changed. No provider was called, no labelling started and nothing was merged.

The reviewer's script (`review_phase6_7_rev54.py`, sha256 e50c0f1b...a3fd70) was run unchanged
before and after. Before, on b790136: exit 1, "7 counterexamples reproduced, 0 probe errors".
After: exit 0, "0 counterexamples reproduced, 0 probe errors". None of its checks was suppressed:
the fixes change the code it calls, not what it asks.

## Before and after

| # | Defect (reviewer's case) | Before (b790136) | After (revision 5.5) | Cause |
|---|---|---|---|---|
| 1 | XBRL gold: a prior-year comparative tagged under another concept | Q1FY2026 label on 2025's 100,000,000 | 120,000,000 for 2026-01-01 to 2026-03-31 | The first concept with any fact for the accession won, whatever its dates |
| 2 | Small-model screen on unequal coverage | Cheap model flagged on both fixtures | Not flagged; coverage reported apart | Each model was scored on the rows it happened to answer |
| 3 | A wrong `fiscal_period` answer | `wrong_value`, screen passed | `wrong_period`, screen fails | The period field fell through to the value comparison |
| 4 | Revenue "supported" by a head-count range | `correct` (midpoint of a range) | `unsupported` | Any two numbers in a quote made a midpoint, for any field |
| 5 | Two picks from one issuer (class shares, warrants) | 2 selections from one CIK and accession | Refused; the reserve fills the gap and quotas are rechecked | Deduplication was by ticker |
| 6 | Report on a broken seal and a changed subset | Accepted; flagship 16 of 16 became 15 of 16 | Refused, no report written | The report read the folders without checking their locks or each other |
| 7 | Resumed batch after a request changed | The old answer for "Revenue is 10" recorded for "Revenue is 99" | Not recorded; kept in a side file, the ledger settled once | Resume matched saved results to the current requests by item id alone, so a changed request took the old answer |

### What each fix does

1. **XBRL context** (`experiments/ai/x1/build_dataset.py`, `xbrl_select`). Every listed concept is
   searched. A fact counts only if its end date is the report's period end and its duration fits
   the form (a quarter 80 to 100 days, a year 350 to 380, operating cash flow year to date from the
   fiscal year's start), so a June or September fiscal year gets its own quarter. Two different
   current values, or none, leave the field out with a reason in `xbrl_unresolved.json`; a fact
   whose fiscal labels disagree with the form keeps its value without a period and scores
   `gold_invalid`.
2. **Identical pairs** (`experiments/ai/x1_pilot/compare.py`, `_paired`). The mid-tier model's
   scorable answers define the pairs. On each, the cheap model answered, was cut off or has no row,
   and the last two count as its errors. The report gives pairs compared, answered, cut off,
   missing, pairs the reference couldn't answer and the cheap model's unmatched rows, each apart.
   The rule itself (at most one error more, no unit or period error) is unchanged.
3. **Period veto** (`src/pts/ai_eval/scoring.py`). A wrong period label is `wrong_period` before
   any value comparison, also for the `fiscal_period` field.
4. **Evidence** (`scoring.quote_supports`). A number supports the answer only when the quote prints
   it as the same kind of quantity (not a year, percentage, count or share count for a dollar field)
   with the same sign. A midpoint counts only for guidance fields, from a range whose two ends are
   amounts of that kind (low below high). A first version also asked for a guidance word inside the
   quote; two revision 5.2 tests caught that it refused the labelling rule's own case (the quoted
   range "$515 million to $525 million" from "We now expect..."), so the word is not required. What it cannot establish is written in its docstring and in PILOT.md §10.
5. **Issuer identity** (`experiments/ai/x1_pilot/select_sample.py`). Picks are deduplicated by CIK
   and accession. `--check-built` rechecks quotas, deduplication and separation from the
   confirmatory list after the build has dropped or replaced companies.
6. **Report locks** (`compare.check_inputs`). Before any report, both folders must carry a seal
   that verifies, and every document in the flagship subset must have the same text and gold as in
   the main folder. Otherwise the report stops with a message and writes nothing.
7. **Batch binding** (`src/pts/ai_eval/adapters.py`, `runner.py`). The saved batch state now holds
   each request's binding and effort. On resume a result is mapped back only if call id, binding
   and effort all match; any other result goes to `<state>.superseded.jsonl`. The ledger is
   settled for the whole batch either way, so recovery stays safe and nothing is paid twice.

## Documentation corrections

- **E6 counterexample** (doc 14 §12.4 and the revision 5.4 corrections note). The common-outcome
  absolute-loss advantage is 1 percentage point (losses of 4 against 5), not 9; the 9 was the gap
  between the two forecasts (19 against 10). The bound stated there, 0.05 / 0.282 = 17.7% at 36
  cards, 63% at 72 and none at 96, covers only alternatives without a rare-outcome path; it says
  nothing about power where a rare outcome drives the loss. The 36 cards stay a descriptive
  journal.
- **Google billing** (06_COST §0d, PILOT.md §6, `scripts/x1_pilot_costs.py`). Google's Gemini API is
  prepaid for new billing accounts since March 2026 ($5 to $5,000 a purchase, expires after a year,
  no refunds, HTTP 402 at a zero balance), so revision 5.4's "Google bills after use" was wrong.
  Four amounts are now kept apart:

  | | Pilot | Five-month plan, upper bound |
  |---|---|---|
  | Token spend | $1.23 typical, $3.33 upper | $18.39, $38.07 (unchanged) |
  | Prepaid cash | $10.00 (was "about $5.59") | $50.00 (was $45.64) |
  | Credit left | Anthropic $4.04 ($2.27 at the upper bound), Google $4.73 ($4.41) | Expires a year after purchase |
  | Enforced cap | Local ledger, `--month-cap-usd 5` | Same; every month within $10 |

  Provider-side stops (an empty balance, Google's experimental project caps with about 10 minutes
  of overage, the $250 Tier 1 cap) are later and looser than the ledger. GCP free-trial and welcome
  credits can't pay for the Gemini API. OpenAI's $5 minimum is still an assumption.
- **Pilot checklist** (PILOT.md §9). Every step is now a complete command run from the repository
  root, including the git update, the SEC identity line, the built-sample check, both mock runs,
  each paid run and each resend. `tests/test_x1_pilot_dryrun.py` reads those commands from the file
  and passes each through its script's own argument parser, so a stale flag fails the suite.

## Validation

- `tests/test_ai_eval_rev55.py`: 27 tests, one or more per defect, each with a positive control
  (a correct case that must still pass) beside the adversarial one.
- `tests/test_x1_pilot_dryrun.py`: an offline end-to-end dry run of PILOT.md §9 on made-up SEC data
  with sockets blocked and stubbed provider endpoints: selection with a warrant sharing its
  issuer's filing, the build (comparatives under another concept, a June fiscal year, year-to-date
  cash flow, one ambiguous revenue left out), labels and gold, the built-sample check, tags, the
  subset, both seals, the regex and mock runs, an Anthropic batch interrupted and then collected
  without a second submission, Sonnet, Opus on the subset, Flash-Lite with a scale slip, and the
  report (the slip is found and fails the screen; Haiku passes it; the ledger ends with nothing
  pending and under the cap). A second test checks the checklist's commands.
- Full suite: 1,690 passed (1,661 at b790136, plus 27 in `test_ai_eval_rev55.py` and 2 in
  `test_x1_pilot_dryrun.py`); ruff check and format clean. Commits are listed in the report and in
  the branch log (code and tests first, then documents).
- The first full run caught one fault in the new evidence rule: it also asked for a guidance word
  inside the quote, which refused the labelling rule's own case. Two revision 5.2 tests failed on
  it; the word requirement was dropped and both pass.

## Remaining limitations

- A quote taken from the comparative column of the same table still passes the quote check when
  the value happens to match; the period field and the XBRL context are the guard.
- Deterministic checks can't confirm that a printed number is the quantity a field names, or tell
  GAAP from adjusted figures; only the spot audit and the gold review do.
- XBRL context selection depends on the company's own tagging. Unusual contexts are left out and
  listed, not guessed, so a company can lose fields.
- The Track A exclusion is a text filter on company names; it can miss an indirect mention.
- The pilot is exploratory: about 14 companies, intervals as wide as 14 trials, no floor reachable,
  and no claim of production readiness.
- The dry run uses fake filings and stubbed providers. It tests the pipeline, not the models or real
  SEC pages.
