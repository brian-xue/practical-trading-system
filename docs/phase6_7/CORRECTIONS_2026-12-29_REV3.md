# Corrections, revision 3 (second review of revision 2), 2026-12-29

A second review of revision 2 (commit d3a2e5c) confirmed the 1,448 tests, the reproducible
calculation output and the E6-1, E6-2 and E6-3 gate numbers, and raised two points and two smaller
ones. Each was checked here before anything changed. Nothing was started; no experiment is
approved. Numbers are from `scripts/p6p7_calcs.py` revision 3 [C]; the revision 2 output is kept
as `results/p6p7_calcs_rev2.json`. Only the `experiment_gates` key (new `E7_2_rev3`) and a new
`instrument_claim_counts` key differ from revision 2; every other result is identical.

## 1. E7-2's false-pass rate with shared earnings-season shocks

**Finding.** Revision 2 judged E7-2 at 80 events with standard errors clustered by company and
called the false-pass rate "5% by construction". That holds only if events are independent apart
from the company. Names in one theme often report within weeks of each other, and a whole season
can bring moves larger or smaller than implied. Then every event in the season moves the same way,
and company clustering does not see it.

**Checked.** Simulation (`experiment_gates.E7_2_rev3.rev2_company_clustered_81_events_false_pass`,
40,000 repetitions): 27 companies over 3 seasons (81 events), no skill, normal paired differences
with a shared season shock of correlation rho, company-clustered standard errors, one-sided 5% test.

| Shared-season correlation (assumed) | 0 | 0.05 | 0.10 | 0.20 |
|---|---|---|---|---|
| False pass, revision 2 gate | 5.0% | 13.9% | 20.1% | 27.5% |

This matches the reviewer's figures (5.1%, 14%, 20%, 27%). The correlations are assumptions, not
measurements. Revision 2's "detects 0.28 SD at 80 events" also assumed independent events.

**Changed (doc 12 E7-2, memo, doc 11, README).**
- Gate: the average paired difference is taken per season (calendar quarter of the announcement);
  pass if the mean of the season averages is positive, one-sided t-test across seasons, judged once
  at 12 seasons with at least 20 events each (about three years). The false-pass rate stays near 5%
  whatever the shared-season correlation, as long as seasons are independent of each other
  (simulated 4.9-5.2% at 4, 8 and 12 seasons and rho 0 to 0.20).
- Power with 27 events a season, in standard deviations of the per-event difference:

| Seasons | rho 0 | rho 0.05 | rho 0.10 | rho 0.20 |
|---|---|---|---|---|
| 4 | 0.32 | 0.48 | 0.60 | 0.79 |
| 8 | 0.19 | 0.29 | 0.36 | 0.47 |
| 12 (the gate) | 0.15 | 0.22 | 0.28 | 0.37 |
| 16 | 0.13 | 0.19 | 0.24 | 0.31 |

  A true 0.28 SD effect passes at 12 seasons 100% / 93% / 80% / 60% of the time at rho 0 / 0.05 /
  0.10 / 0.20.
- Looks: descriptive summary after 4 seasons (no pass or fail); futility stop after 8 seasons if
  the mean is zero or below (1.5% chance of stopping wrongly when the true effect equals the
  12-season detectable effect; a futility stop cannot raise the false-pass rate); the gate at 12.
- Timing: E7-2 starts with the first earnings season after the E7-1 audit passes; descriptive
  summary about 13-15 months after the start, futility about 25-27 months, gate about 37-39 months
  (early 2030). Revision 2's "12-15 months" is withdrawn.
- Ranking: revision 2 ranked E7-2 third because "it has the most power of the forward tests". That
  is withdrawn: its answer now comes about a year after E6-1's. It stays third because it is the
  cheapest direct test of whether we know anything about move size and reuses E7-1's snapshots.
  The three experiments are unchanged.
- Limits: if seasons are themselves related (a run of high-volatility years), the across-season
  test is optimistic too. The estimand is the average over this fixed set of names, so a name that
  is persistently easier to forecast counts as part of the result.

**Option-implied forecast defined (doc 12 E7-2).** The log score depends on the market's
distribution, which revision 2 did not define. Revision 3 fixes it in advance:
- Event window: last close before the announcement to the first close after it.
- From the E7-1 snapshot at the window's starting close: at-the-money implied volatility (call and
  put average, mid quotes, strike nearest the forward from put-call parity) for E1, the first expiry
  on or after the window's end, and E2, the next expiry at least 5 trading days later and before the
  next earnings date.
- Ordinary variance rate sx2 = (sigma2^2 T2 - sigma1^2 T1) / (T2 - T1); market's standard deviation
  for the window s_mkt = sqrt(sigma1^2 T1 - sx2 (T1 - 1/252)), with T in trading days / 252.
- Both forecasts use the same fixed shape, a Student-t with 4 degrees of freedom centred at zero,
  scaled to each forecast's standard deviation (normal shape as a secondary check), so the score
  compares only the sizes.
- Exclusions decided from market data before the outcome: failed audit filters, sx2 <= 0, or no
  visible event premium. Counted and reported.
- Premium check (new): implied moves carry a variance premium, so a pass counts as skill only if we
  also beat s_mkt scaled by the realised-to-implied ratio from earlier seasons of our own archive.

## 2. The call-versus-stock sentence

**Finding.** The memo (direction 4) and doc 11 said that at fair prices a call beat the stock only
when there was a view.

**Checked** (`instrument_claim_counts`, risk-budget log growth, ratio 1.0): with no view a call
beat the single stock in 3 of 6 cells (catalyst window 3-9 months with a 2-year expiry, ATM and
OTM calls; window 6-24 months with a 1-year expiry, OTM call only; window 6-24 months with a
2-year expiry, ATM and OTM). The sector ETF was best in all 6. With a view, a call was best in 15
of 18 cells; the ETF was best in the other 3, where the catalyst cannot land before a 6-month
expiry. The reason a call can beat the stock with no view is sizing: the risk budget puts a small
amount into the option, which caps the loss. It is not an edge, and the ETF beats both.

**Changed.** Memo direction 4 and doc 11 now say a call was the best instrument only with a view,
and that without one it can still beat the single stock while the ETF beats both. Doc 08's "a call
won only with a view" stays, with a note that "won" means best of all instruments compared.

## 3. Smaller points

- **Put-seller win rate.** The memo gave 74% (the implied volatility 18% case) beside the
  fair-price numbers. It now says about 72% at the fair price (74% at 18%), matching doc 06 §3.5.
- **E7-2 start.** Doc 12 and the memo now say E7-2 cannot begin until the E7-1 audit passes, so
  "start all three" means E6-1 and the E7-1 audit start together and E7-2 follows.
- **Doc 07.** The E7-2 data row now says the snapshot is taken at the last close before the
  announcement, matching the new definition.

## Files changed

`scripts/p6p7_calcs.py` (revision 3: `e7_2_season_gate`, `instrument_claim_counts`),
`tests/test_p6p7_gates.py` (new, 4 tests), `results/p6p7_calcs.json`, `results/p6p7_calcs_rev2.json`
(revision 2 copy), `12_EXPERIMENTAL_ROADMAP.md`, `DECISION_MEMO_2026-12-29.md`,
`11_FAILURE_MODES_ADVERSARIAL_REVIEW.md`, `08_INSTRUMENT_SELECTION_FRAMEWORK.md`,
`07_OPTIONS_DATA_EXECUTION_FEASIBILITY.md`, `README.md`, this note.
