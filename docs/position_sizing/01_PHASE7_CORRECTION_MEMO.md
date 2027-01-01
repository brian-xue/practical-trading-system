# 08 Correction memo: review of the Phase 7 options work

2027-01-01. Brian's review named six areas. Each issue was reproduced on the old code (commit `ab98fdf`)
before anything changed: [results/review_reproduction_before.json](../phase7/results/review_reproduction_before.json).
**All five findings that could be tested hold.** I disagree with none of them. Two need a nuance, given
below. The first round's results are kept in `docs/phase7/results/e71_audit_sims.json`; the rerun is in
`docs/phase7/results/sizing_recheck.json`.

## What changes for the decision

The calculator still gives a sensible share limit. The case for it is weaker than we said. **Most of its
benefit comes from holding less. A flat cap on position size gets about three quarters of it with no option
reading.** Option prices add about 15% of the benefit when they are very informative, and take some away
when they are not.

## Corrections

| # | Severity | What was wrong | Cause | Evidence | Correction | Still open |
|---|---|---|---|---|---|---|
| 1 | **High** | The sizing table didn't describe the calculator | It used weights fitted to each simulated world (0.07/0.83 to 0.26/0.42) and rescaled levels with hindsight; the calculator uses 0.5/0.5 and no rescaling | Reproduced | Rerun with the calculator's own steps on quotes rounded to the cent. A test checks 300 random cards for the same share count | The worlds are invented. How informative real options are is not tested |
| 2 | **High** | "Options cut breaches" didn't separate information from holding less | No comparison at equal exposure | Calculator against past reports with misleading options: looks better by 0.13 points, is worse by 0.13 at equal exposure | Matched comparisons, a shuffled control, and feasible rules set on separate development data | - |
| 3 | **High** | Two old or low option prices at one strike passed every check | One strike always implies some share price, so a call and put that are both low still agree | Prices 30% too low gave 104 shares instead of 87, with no note | Quote time separate from reading time; advanced mode; second reading; a plain statement of what wasn't checked | When every strike is equally old and no time is shown, nothing can detect it |
| 4 | **High** | The budget was called "the most you accept losing" | A quantile was described as a maximum | If the SD is right, 4.0% of reports cost more; in 1 of 1,000 the loss is 3 times the budget | Renamed to loss budget. The card shows the planned bad case, the average worse loss, 1 in 1,000, and the whole position | The odds depend on the SD estimate |
| 5 | **Medium** | "Worth it above roughly 5% of the account" | A rule of thumb that ignored the budget | With a 0.25% budget the limit at an 8% SD is 1.9%; with a 2% budget it is 15% | Skip below about three times the budget. That holds for any account size | Uses a simulated mix of stocks |
| 6 | **Medium** | "D-0 gained 9.0% and lost 9.4%" | Forecast R² read as money | Stage 2 documents: out-of-sample R² +9.0% and -9.4%, Clark-West t -1.02 | Corrected in documents 01 and 04 and the memo | - |
| 7 | **Medium** | "153 to 616 reports" had no stated test | The outcome was a forecast score, not losses | All four figures rebuilt exactly | Outcome, test and clustering stated. Losses need 1,250 to 8,270 reports | - |
| 8 | **Medium** | "Implied moves ran about 28% high" (Lazarus and co-authors) | Square roots of two rounded average variances | Range 1.28 to 1.36, and that is a root-mean-square ratio | Reworded, with variances first and the gap between their method and ours | We read the draft, not their data |
| 9 | **Low** | Crash odds didn't say when the fall is measured (Martin and Shi) | Omitted definition | Their event is a gross return at or below 0.8 at the *end* of the period | Definition added; touching -20% on the way is more likely | - |
| 10 | None | E7-1 data gate odds | - | Exact 32.0% against 31.7% simulated; all others within 0.6 points | None needed | - |

**Nuance on finding 2.** In the old table the blend held slightly *more* than past reports alone (11.0%
against 9.7% of the account on average), so its gain was not from holding less. It came from hindsight
rescaling, which the calculator can't do. Without it, the calculator holds less.

**Nuance on finding 3.** More strikes catch one bad strike. They don't catch a whole screen of old prices.

## Before and after

Losses over the budget, as a share of reports, with option prices that are very informative:

| | First round | Rerun |
|---|---|---|
| Past reports only | 4.93% | 2.94% |
| Blend | 4.15% (fitted weights, hindsight level) | **2.20%** (the calculator) |
| Past reports at the same exposure as the blend | not shown | 2.65% |
| Flat cap at the same exposure | not shown | 2.95% |
| No change before reports | not shown | 5.00% |

The levels differ because the first round always held the full limit. The rerun starts from ten
holdings of 5% to 20% and only ever reduces them. Compare rows within a column.

**Every world tested** (loss beyond the budget per report, in hundredths of a percent of the account):

| World | No change | Calculator | Past reports, same exposure | Flat cap, same exposure | Option prices' part of the reduction |
|---|---|---|---|---|---|
| Very informative | 4.28 | 1.12 | 1.59 | 1.86 | 15% |
| Weakly informative | 4.30 | 1.40 | 1.63 | 1.90 | 8% |
| Only repeat past reports | 4.39 | 1.67 | 1.65 | 1.92 | -1% |
| Priced 50% too high | 4.28 | 0.87 | 1.33 | 1.58 | 14% |
| Priced 35% too low | 4.24 | 1.77 | 2.06 | 2.35 | 12% |
| Turn misleading at times | 4.35 | 1.43 | 1.62 | 1.91 | 7% |
| Repeat past reports' errors | 4.29 | 1.46 | 1.62 | 1.90 | 6% |
| Unrelated to the stock | 4.36 | 1.79 | 1.61 | 1.91 | -7% |
| Misleading | 4.34 | 1.78 | 1.62 | 1.90 | -6% |

Standard errors of the paired differences are 0.003 to 0.02. Priced 35% too low, the calculator drops the
option prices in 38% of cases because no clear event shows in them.

**What it costs.** The calculator cuts average exposure on report days from 9.9% to 7.6% per holding.
That gives up gains of about 2.6% of the account a year and avoids losses of about 2.5%. Trading costs
about 0.1% a year at 5 basis points each way. The net return from report days falls from 0.78% to 0.54% a
year, because we assumed a small positive average return on those days. All rules at the same exposure
give up the same return, within error.

### The first round's table, superseded

Fitted weights and hindsight levels: what an investor with perfect knowledge of the simulated world could
get. Share of losses over the budget, always holding the full limit.

| Assumed error of the implied move (log SD) | Past reports | Implied | Both, fitted weights | Over twice the budget: past to both | The calculator in the same world |
|---|---|---|---|---|---|
| 0.20, event sizes vary a lot | 4.93% | 4.11% | 4.15% | 0.94% to 0.55% | 3.58% |
| 0.35, event sizes vary a lot | 4.93% | 4.39% | 4.39% | 0.94% to 0.65% | 3.74% |
| 0.20, event sizes vary little | 4.48% | 4.18% | 4.16% | 0.68% to 0.55% | 3.55% |
| 0.35, event sizes vary little | 4.48% | 4.50% | 4.30% | 0.68% to 0.60% | 3.71% |

The last column looks better only because the calculator holds less: 9.7% to 9.9% of the account on
average, against 10.4% to 11.0% for the fitted blend.

## What the budget means for different shapes of move

Chance that a loss passes the budget, and the average loss when it does, in budgets [C]:

| Shape | SD known | Average move known | Average move with a 45% error | 1 in 1,000, average move known |
|---|---|---|---|---|
| Normal | 5.0%, 1.25 | 3.1%, 1.21 | 5.5%, 1.47 | 1.7 |
| t with 4 degrees of freedom (assumed by the card) | 4.0%, 1.47 | 4.0%, 1.47 | 5.6%, 1.66 | 3.1 |
| t with 3 degrees of freedom | 3.2%, 1.60 | 4.1%, 1.62 | 5.5%, 1.79 | 4.0 |
| Larger falls than rises | 5.0%, 1.57 | 5.0%, 1.57 | 6.2%, 1.78 | 3.7 |
| Rare jumps down | 4.5%, 1.88 | 4.5%, 1.88 | 5.8%, 1.98 | 3.2 |
| Calm or wild reports | 4.1%, 1.68 | 4.7%, 1.76 | 5.6%, 1.94 | 3.5 |

So the chance is stable at 3% to 6% across shapes. The size of the worst losses is not.

**Conversions hold.** Reading a known event back through the calculator recovers its average move within
1.2%. The SD is right within 2% for t(4) moves. For normal moves it is 13% too high, which is on the
cautious side.

## Checks run

- 72 calculator tests, 13 simulation tests, 86 tests from the first round and 14 older options tests pass.
- New adversarial cases: both prices old in simple and in advanced mode, one strike wrong, a typed-in old
  quote time, a second reading that hasn't moved, a dividend, several events, monthly expiries.
- No locked data, broker account, paid service or deployed system was touched.
