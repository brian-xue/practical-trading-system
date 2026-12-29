# Corrections, revision 4.1 (review of revision 4)

2026-12-29. Reviews commit 3f68a27 (revision 4 and Part 2). Two gaps in the revision 4 gates and
several wording errors were found in review; each gap was reproduced with our own simulator
before anything changed. New numbers come from `scripts/p6p7_rev41.py`, output
`results/p6p7_rev41.json` [C]; they are synthetic stress tests on stated assumptions, not market
estimates. `scripts/p6p7_rev4.py` and `results/p6p7_rev4.json` are unchanged and still reproduce
exactly: `pts.research.e72_gate.simulate` takes a new `hist_set` argument whose default `(8,)` is
revision 4's benchmark set with the same random stream (checked on three scenarios and in
`tests/test_p6p7_rev41.py`).

Nothing here starts an experiment, changes a forward record, touches Track A or the sealed
forecasts, or moves money. No gate was loosened. Both fixes make the gates stricter against
mechanical forecasts, both cost power, and the E6-1 conclusion is weakened as a result.

## 1. E7-2: longer price histories were missing from the skill benchmark set

**Finding.** The pre-declared skill benchmarks blended the implied move with the RMS of a name's
last 8 earnings moves only. A forecast that blends the implied move with a longer public price
history estimates a persistent name effect better, and the gate called it skill.

**Reproduction** (true ratio 0.85, season SD 0.2, Student-t(4) moves, 27 names, 2 burn-in plus 16
scored seasons, 3,000 runs per row; "after futility" applies the 8-season stop):

| Blend (half implied) | Name SD 0 | Name SD 0.15 | Name SD 0.3 |
|---|---|---|---|
| 20 moves, revision 4 set / 4.1 set | 0.0% / 0.0% | 0.7% / 0.0% | 6.7% / 0.0% |
| 40 moves | 0.2% / 0.0% | 2.5% / 0.0% | 14.5% / 0.0% |
| 80 moves | 0.2% / 0.0% | 4.8% / 0.0% | 23.1% / 0.0% |
| 160 moves (about 40 years) | | | 28.4% / 2.0% |
| Weight 0.4 or 0.6 on implied, 40 moves | | | 15.2% or 10.0% / 0.0% |

The direction and size match the review (about 33% at name SD 0.3 and 4.5% at 0.15 with 40 moves
in its setup; our historical baseline carries extra measurement noise, so our figures are lower).

**Change.** The skill set now holds blends with the RMS of the last 8, 20, 40 and 80 moves, each at
implied weights 0, 0.25, 0.5 and 0.75, plus the raw implied move and the name-rolling haircuts.
We first tried 8, 20 and 40; an 80-move blend still passed 4.0% at name SD 0.3, so 80 was
added. Eighty earnings moves is about 20 years of reports, more than most names have; a blend with
160 moves (about 40 years) passes 2.0% against the new set and is listed as a residual risk.
Off-grid weights (0.4 and 0.6 on implied with 40 moves) pass 0.0% against the new set.

**Cost in power** (27 names unless stated, 3,000 runs):

| Scenario | Seasons | Revision 4 set | Revision 4.1 set |
|---|---|---|---|
| tau 0.3, q 0.5 | 12 / 16 / 20 | 47% / 59% / 72% | 42% / 54% / 65% |
| tau 0.2, q 0.5 | 16 | 33% | 25% |
| tau 0.4, q 0.5 | 16 | 81% | 78% |
| tau 0.3, q 0.5, 50 names | 16 | 86% | 82% |
| tau 0.3, q 0.5, t3 tails | 16 | 55% | 50% |
| Oracle name effect | 16 | 55% | 30% |
| Every mechanical haircut row | 16 | 0.0% | 0.0% |

At the 16-season design, large event-specific information (tau 0.3, q 0.5) is now detected about
54% of the time instead of 59%. Reaching the old 60% needs about 18 scored seasons. We
keep the design at 16 scored seasons (judged in mid 2031) rather than lengthen it, and report the
lower power; E7-2 stays optional. A forecaster that knows each name's persistent offset passes
30% instead of 55%: part of a persistent name effect is now explained by public price
history, so less of it counts as company-specific skill, which is the intended effect.

## 2. E6-1: averages of benchmarks were missing from the benchmark set

**Finding.** Revision 4 compared each forecast with the best single benchmark, chosen after the
fact. A fixed weighted average of two benchmarks whose errors are not perfectly correlated beats
each of them, and it can pass the 25-of-36 gate with no research at all.

**Reproduction** (two unbiased benchmarks, error SDs 6 and 6 or 8 points; 36 cards, pass at 25;
40,000 journals per cell): see doc 13 §4a. A 75/25 average passed 10.3% at error correlation
0.3, 4.6% at 0.5 and 1.4% at 0.7 (both SDs 6), matching the review (up to about 10%, 3-5%,
under 1.5%).

**Change.** Row BC in doc 13 §3: every pair of benchmarks at weights 0.25, 0.5 and 0.75, and the
equal-weight mean of all available benchmarks, fixed before the first card. With four benchmarks
(consensus, guidance, history, statistical baseline) the set has 23 members.

**Effect** (four correlated benchmarks, doc 13 §4a; cards three to a driver, driver correlation 0):

| Forecaster | Best single benchmark | Singles and averages | Win rate |
|---|---|---|---|
| Variance-optimal four-way average (true weights) | 7.4% | 0.04% | 57% / 47% |
| 0.6 consensus + 0.4 history (off the grid) | 3.0% | 0.01% | 54% / 44% |
| Informed, knows a quarter of the residual | 20.6% | 5.0% | 62% / 55% |
| Informed, half | 44.8% | 21.0% | 67% / 62% |
| Informed, three quarters | 82.8% | 61.1% | 75% / 70% |

Every mechanical average tried, including off-grid weights, a three-way mean outside the set and
the variance-optimal four-way average with its true weights, passes less than 0.1% of the time.
The relation between a true win rate and the pass rate is unchanged (80% power at a true 75% win
rate), but beating the best average of benchmarks is harder than beating the best single one: a
forecaster that knows half of the error left after the best fixed average now passes about
21% of the time (was 45%), and one that knows three quarters 61% (was 83%).
**E6-1 can now detect only a very large forecasting edge.** It stays first because it is cheap and
it is the only test of Brian's business forecasts, but a fail says even less than before.

## 3. Wording errors in the revision 4 report (not in the documents)

| Statement in the 2026-12-29 report | Correct statement | Source |
|---|---|---|
| Below about $50k the option rule "often" says to hold off | Cash never won a cell. Below about $50k the account holds the stock or the sector ETF instead of an option | doc 08 §3.5, `p6p7_rev4.json` |
| "The option archive now runs three years" | A 12-month daily E7-1 archive, plus a separate E7-2 event archive kept for the whole of E7-2 (18 seasons) plus two years | doc 07 §7.2, doc 12 E7-1 |
| The first two AI tests take "6-9 hours" | 6-9 hours is for all six tests; X1 and X2 together take about 3-4 hours and about $4.65 of API calls | ai doc 07 §5 |

## 4. Inconsistencies in the documents

- **Value of Brian's time.** The main memo used $50 an hour and the AI documents $25, without
  saying why. Neither is Brian's figure. Both now use $25 as our assumption and show $50 as a
  sensitivity: a 10-hour thesis costs about $250 at $25 and $500 at $50.
- **Decision list.** The main memo's decisions were numbered 1, 2, 3, 4, 6, 5; now 1-6.

## 5. Before and after

| Conclusion | Revision 4 | Revision 4.1 | Why |
|---|---|---|---|
| E7-2 skill benchmarks | Blends with 8-move history | Blends with 8, 20, 40 and 80-move history | §1 |
| E7-2 false pass, long-history blends | Up to 23% (80 moves) or 28% (160 moves) | At most 0.0% up to 80 moves; 2.0% for 160 moves | §1 |
| E7-2 power, tau 0.3 q 0.5, 27 names, 16 seasons | 59% | 54% | §1 |
| E7-2 power, 50 names, 16 seasons | 86% | 82% | §1 |
| E7-2 timing and priority | Mid 2031, optional | Unchanged | §1 |
| E6-1 benchmark set | Best of five single benchmarks | Best of the singles and 19 pre-declared averages | §2 |
| E6-1 false pass, mechanical averages | Up to 10.3% | Below 0.1% in every case tried | §2 |
| E6-1 power, half the residual known | 45% | 21% | §2 |
| E6-1 conclusion | Detects a large edge | Detects only a very large edge | §2 |
| Time value | $50/h in the memo, $25/h in the AI documents | $25/h assumed in both, $50/h as sensitivity | §4 |
