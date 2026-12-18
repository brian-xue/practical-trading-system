# Alpaca research panel coverage, 2017-2021: result and implications

Status: first run recorded; denominator check and per-spell list pending the rerun.
No price, return or strategy result was read for this note.

## 1. Result as run (Brian, 2026-12-17; snapshot 20261212-8e232d919190)

Thresholds are the fixed ones from HISTORICAL_DATA_FEASIBILITY section 5 and history_probe.py.

| Test | Measured | Threshold | Result |
|---|---|---|---|
| Member-days covered, whole block | 98.52% | at least 95% | pass |
| Member-days covered, worst year (2017) | 97.76% | at least 90% (section 5) / 95% (probe) | pass |
| Removed spells covered | 95.08% (116 of 122) | at least 85% / 80% | pass |
| Removal-selection gap | 27.3 points | at most 20 points | **fail** |

Covered spells: 18.9% were removed before the end of 2021 (116 of 614). Uncovered spells: 46.2%
(6 of 13). Section 5 as written therefore **fails**; the probe's two tests pass. Per Brian's
rule written before the run: a fail means a survivor caveat, he decides, and no threshold changes.

**How much the gap rests on.** The uncovered side has 13 spells. A Wilson 95% interval for 6 of
13 is 23% to 71%, against 16% to 22% for the covered side, so the gap could be anywhere from about
1 to 55 points. This is context for the decision, not a reason to treat the test as passed.

## 2. Denominator (Brian's check)

The first run took expected sessions from SPY's own bars. A market-wide missing day would then
drop out of both numerator and denominator. `scripts/panel_coverage.py` now uses the XNYS
exchange calendar (exchange_calendars) and reports calendar sessions with no bars or thin bars,
and panel sessions not on the calendar. Overall, annual and removed-member coverage, the removal
gap and the missing member-days for removed and non-removed spells are reported separately. The
rerun replaces section 1 if anything moves.

## 3. What earlier work read this panel in 2017-2021

From the period registry (ledger, 2026-12-17): all are discovery accesses; none confirmed an edge.

| Family | accesses | outcome on record |
|---|---|---|
| profitability | 15 | null (H-2 family, frozen) |
| net issuance | 13 | null |
| price-feature ML | 5 | no money (S&P 500) |
| price momentum | 3 | null |
| value | 3 | null |
| residual reversal | 3 | failed (E-RR) |
| earnings surprise (H-4) | 2 | null |
| insider purchases (H-4) | 2 | null |
| low volatility | 2 | null |
| accruals, investment, quality composite | 1 each | null |

Panels **not** affected: Russell 2000 and S&P 400 results (fund-holdings panels), the six-ETF
trend and VRP work, and D-0.

## 4. How large the effect can be (derived bound, not a measurement)

What can bias a result is the removed names that are missing: 6 spells. The rerun lists their
dates and the member-days missing. Until then, an upper bound: for an equal-weight portfolio of
about 100 names (a quintile), each missing name is 1% of the portfolio. If every one of the 6 was
held while missing and went to zero, the omitted loss is at most 6% over five years, about 1.2%
a year. For an index-weighted or 500-name book it is about one fifth of that. The realistic figure
is far smaller, because removals from the S&P 500 are mostly mergers and index migrations, not
wipe-outs (interpretation; the rerun's list lets this be checked by hand).

**Direction (interpretation).** Missing removed names are more often weak performers, so their
absence flatters long portfolios that would have held them. Every result in section 3 was null or
failed, and removing a flattering bias does not turn a null into an edge; for long-short designs
the sign depends on which leg would have held the names. For C-1 events, the missing names'
8-Ks simply drop out of the event sample, a small survivor tilt.

## 5. Next

1. Brian reruns `scripts/panel_coverage.py` (calendar denominator, per-spell list).
2. The 6 removed and 7 other uncovered spells are checked by hand against the S&P change list.
3. Then a proposed decision goes to Brian: keep 2017-2021 eligible with a stated survivor caveat,
   or restrict which designs may use it. Nothing earlier is discarded or rerun automatically.
