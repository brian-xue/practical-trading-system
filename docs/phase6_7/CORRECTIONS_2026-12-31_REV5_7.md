# Rev 5.7 corrections (2026-12-31)

This follow-up to Rev 5.6 (`f0c28e6`, `3339aad`) covers two issues.

## X1 scoring

With a gold value of $120,000,000 and a quote of “$120 million”, Rev 5.6 let
117 thousand pass the small-model screen. The old scale check required the two
amounts to match after a power-of-1,000 adjustment. Changing the digits hid the
scale error.

Commit `daa6626` also checks the explicit scale of the gold amount in the cited
text. The scorer first accepts equivalent conversions such as 120,000 thousand
or 0.12 billion. A missing quote or an unrelated figure supplies no scale evidence.

| Answer | Violations | Screen with all other answers correct |
|---|---|---|
| 120 million | None | Pass |
| 117 million | Value | Pass |
| 120 thousand | Scale | Veto |
| 117 thousand | Value and scale | Veto |

The last case counts as one wrong answer. The scale violation triggers the existing
veto. The one-extra-error allowance and all decision thresholds are unchanged.

## Prepaid cash

The [execution checklist](EXECUTION_CHECKLIST_REV5_4.md) now agrees with
`scripts/x1_pilot_costs.py`. The pilot requires $10.00 prepaid ($5.00 each for
Anthropic and Google). The five-month plan starts from zero credit and requires
$10.00 per month at the upper bound, or $50.00 in total. M2 buys $10.00 from
Google. M4 buys $5.00 each from Anthropic and Google after using available credit.

Token estimates remain $1.23 typical and $3.33 upper for the pilot ($5.06 upper
with the optional arm), and $18.39 typical and $38.07 upper for the five months.

**Drive copy checked on 2026-12-31.** Use `EXECUTION_CHECKLIST_REV5_7.md` in
the Phase 6–7 folder. Its contents, including sections 2 and 3, match the
repository checklist. The older Drive file named `EXECUTION_CHECKLIST_REV5_4.md`
still has the obsolete amounts because the connection cannot replace it.

## Offline verification

The AI evaluation, X1 pilot and cost suites passed all 220 tests, with eight
Python multiprocessing deprecation warnings. No paid calls or real-data downloads
were made.

```bash
python -m pytest -q -ra tests/test_ai_eval*.py tests/test_x1_pilot*.py tests/test_p6_ai_costs.py
```
