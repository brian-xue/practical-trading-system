# 13 Forecast benchmarks, scoring and dependence (revision 4.1, scoring superseded by doc 14)

> **Revision 5 (2026-12-29).** The scoring rule in this document, a count of cards closer than the
> ex-post best benchmark with a pass at 25 of 36 (§3, §4, §4a, §6), is **withdrawn**: a copy of a
> benchmark can pass it. The current E6-1 and E6-2 rules, their simulation and the regression
> tests are in [doc 14](14_E6_EVALUATION_REV5.md). This document stays in force for the three
> ledgers (§2), the benchmark definitions and data rules (§3 table) and ledger B (§5). The
> revision 4.1 text is kept unchanged below and in `superseded/13_FORECAST_BENCHMARKS_rev4_1.md`.

Phase 6/7 research round, revision 4, 2026-12-29. New in revision 4. It replaces the E6-1
"closer than the price-implied number" comparison (docs 03, 05, 08 §4, 11 and 12, revisions 1-3)
and sets the scoring rules for E6-1, E6-2 and E7-2. Tags: [C] calculation, [A] assumption,
[I] interpretation. Numbers come from `scripts/p6p7_rev4.py`, written to
`docs/phase6_7/results/p6p7_rev4.json` [C]; every one of them is a synthetic stress test on stated
assumptions, not an estimate from market data.

**Revision 4.1 (2026-12-29, review).** Revision 4 compared each forecast with the best *single*
benchmark. A mechanical weighted average of two benchmarks whose errors are not perfectly
correlated beats each of them, and it passed the 25-of-36 gate up to about 10% of the time
(reproduced in §4a before any change). The benchmark set now includes pre-declared averages
(row BC in §3). False pass for every mechanical average tried falls below 0.1%; the cost is power:
a forecaster that knows half of the error left after the best fixed average now passes about 20%
of the time instead of about 45%. Numbers in §4a come from `scripts/p6p7_rev41.py`, written to
`docs/phase6_7/results/p6p7_rev41.json` [C]. Revision 4 of this document is kept in
`superseded/13_FORECAST_BENCHMARKS_rev4.md`.

## 1. Why the revision 3 E6-1 comparison was underidentified

A price fixes one number: the present value of all future cash flows. It does not fix next year's
growth. At 40 times free cash flow, a 9% discount rate and 2.5% terminal growth, three paths give
the same value to the cent [C, `reproduction.valuation`]:

| Year 1 growth | Years 2-10 growth | Value / FCF |
|---|---|---|
| 14.82% | 14.82% | 40.0 |
| 0% | 16.91% | 40.0 |
| 30% | 12.96% | 40.0 |

With the later path fixed, one point of year-1 growth moves the value by about 0.9%; one point on
each of years 2-10 moves it by about 6.9% [C, `p0_1_benchmark.reverse_dcf_family`]. A price says
almost nothing about year 1. Revision 3 still compared a 12-month forecast with "the reverse-DCF
implied growth", which is the single constant path. Any forecast that is a sensible 12-month
number (consensus itself, for instance) is closer to the realised year-1 growth than a ten-year
average often enough to pass the gate with no skill at all (section 4).

That comparison is withdrawn. Beating one arbitrary reverse-DCF path is not evidence of skill,
and no document in this folder claims it is from revision 4 on.

## 2. Three ledgers, kept apart

| Ledger | Question | Benchmarks | Horizon | Role in the gate |
|---|---|---|---|---|
| **A. Business forecast accuracy** | Is our number for a reported operating quantity (revenue, segment revenue, gross margin, units, capex) closer to the reported figure than the horizon-matched benchmarks? | Section 3 | The quantity's own reporting date, usually 4-12 months | **The only pass/fail gate in E6-1** |
| **B. Valuation accuracy** | Do the long-run paths we wrote down look more plausible than the family of paths compatible with the price, as later evidence arrives? | The reverse-DCF family (section 5) | Years | Descriptive only. It cannot be scored in a 2-year pilot |
| **C. Investment performance** | Did the card's stock beat its sector ETF, after costs? | Sector ETF, equal-weight universe | 12 months | Descriptive only (section 6 shows why 30 cards cannot test it) |

A card can be right in ledger A and still lose money in ledger C, because the market may already
expect the better number, or move on something else. Only ledger C is money; ledger A is the
cheapest evidence that our information is better than the market's information.

## 3. Ledger A benchmarks and data rules

**Benchmarks, recorded on the card when it is written (before any outcome):**

| Code | Benchmark | Source | If missing |
|---|---|---|---|
| BA | Analyst consensus for the same quantity and fiscal period | Free sources only: company-reported consensus in press releases, free aggregator pages read by Brian (screenshot kept), earnings-call references | Card records "no consensus"; BA is dropped for that card, not imputed |
| BB | Bias-adjusted consensus: BA plus the company's average surprise over its previous 8 reported quarters (actual / consensus - 1) | Same, plus the reported figures from EDGAR | Fewer than 4 past quarters: BB = BA |
| BG | Management guidance midpoint for the period, if given | Press release or 8-K | Dropped for that card |
| BH | Historical extrapolation: last fiscal year's growth applied to the last reported base (seasonal naive for quarterly quantities) | EDGAR | Always available for a listed company with two years of filings |
| BS | Simple statistical baseline: the median growth of the company's own last 12 quarters, shrunk halfway to the sector median | EDGAR, Brian's chosen sector list | Always available |
| BC | Revision 4.1: pre-declared averages of the benchmarks above: every pair at weights 0.25, 0.5 and 0.75, and the equal-weight mean of all available ones (with BA, BG, BH and BS that is 19 averages, 23 benchmarks in all) | Computed from the values above | Built from the benchmarks available on the card |

**Information timestamp.** Every benchmark value is the last one public before the card's hash
time, with its source and capture time on the card. A value published after the hash is never
used, even if it would have been available "the same day".

**Scoring.** For each card, error = |log(forecast / reported)| for positive quantities and
|forecast - reported| in percentage points for margins and growth rates. The card "wins" when our
error is smaller than the error of the **best benchmark on that card's set, chosen after the fact
over all cards** (the benchmark with the lowest total error across the journal). Choosing the
benchmark after the fact makes the test conservative: we must beat whichever simple rule happened
to work best. A tie counts as a loss. Revision 4.1: "every benchmark" includes the BC averages,
because a fixed average of public benchmarks is a mechanical forecast, not research.

**Restatements.** The first reported figure is the outcome; later restatements are recorded but
do not change the score.

**Missing outcome** (company acquired or stops reporting the quantity): the card is void, counted
and reported, never scored as a win or a loss.

## 4. Simulated pass rates: revision 3 comparison against revision 4 gate

Synthetic companies: next-year actual growth = consensus + an average beat of 2 points + noise
(SD 6 points); guidance sits 1 point below consensus; the reverse-DCF constant path sits on
average 3 points above consensus with SD 6 points [A]. 30 independent cards, pass at 20 [C,
`p0_1_benchmark.gate_simulation`]:

| Forecaster | Revision 3: beats the constant reverse-DCF path | Revision 4: beats the best benchmark |
|---|---|---|
| Copies consensus (no skill) | 35.5% | 0.0% |
| Consensus plus its usual beat (mechanical) | 50.2% | 3.9% |
| Knows a quarter of the noise | 66.2% | 21.0% |
| Knows half of the noise | 83.4% | 44.9% |

20,000 simulated journals per row.

A forecaster that just copies consensus passes the revision 3 test far more often than 5%. Against
the revision 4 benchmark set it does not pass, and the mechanical "consensus plus the usual beat"
forecaster passes about as often as chance allows. A forecaster that knows something about the
noise passes more often under both tests; under revision 4 only that knowledge counts.

## 4a. Revision 4.1: averages of benchmarks

**The gap, reproduced.** Two unbiased benchmarks with error SDs of 6 points (consensus-like) and 6
or 8 points (history-like), at error correlation 0.3, 0.5 or 0.7; 36 cards, pass at 25. A
forecaster that only averages the two, with fixed weights, passes against the best single
benchmark [C, `e6_1_combinations`, 40,000 journals per row]:

| Mechanical average | Correlation 0.3 | 0.5 | 0.7 | Against the revision 4.1 set (any correlation) |
|---|---|---|---|---|
| 75/25, both SDs 6 | 10.3% | 4.6% | 1.4% | 0.0% |
| 75/25, SDs 6 and 8 | 9.7% | 3.4% | 0.5% | 0.0% |
| Off-grid 60/40, both SDs 6 | 5.4% | 2.1% | 0.6% | at most <0.1% |
| Variance-optimal weights, SDs 6 and 8 | 7.1% | 3.8% | 1.5% | at most <0.1% |

This confirms the review's figures (up to about 10% at correlation 0.3, 3-5% at 0.5, under 1.5%
at 0.7). The revision 4 claim that only knowledge of the noise passes was too strong.

**With four benchmarks.** A closer model of the card: consensus (error SD 6), guidance (7,
correlated 0.7 with consensus), historical extrapolation (8) and the statistical baseline (8,
correlated 0.5 with each other, 0.3 with the first two) [A]. Cards are grouped three to a driver.
Pass rates [C, `e6_1_four_benchmarks`; driver correlation 0 / 0.3, 40,000 journals]:

| Forecaster | Revision 4: best single benchmark | Revision 4.1: singles and averages | Win rate, revision 4 / 4.1 |
|---|---|---|---|
| 0.6 BA + 0.4 BH (off the grid) | 3.0% / 2.9% | <0.1% / <0.1% | 54% / 44% |
| mean of BA, BH and BS (not in the set) | 1.7% / 1.8% | <0.1% / <0.1% | 52% / 43% |
| 0.5 BG + 0.5 BS (in the set) | 0.6% / 0.7% | 0.0% / 0.0% | 49% / 39% |
| variance-optimal four-way average (true weights) | 7.4% / 7.1% | <0.1% / <0.1% | 57% / 47% |
| informed q=0.25 | 20.6% / 19.9% | 5.0% / 5.1% | 62% / 55% |
| informed q=0.5 | 44.8% / 44.2% | 21.0% / 20.2% | 67% / 62% |
| informed q=0.75 | 82.8% / 81.4% | 61.1% / 60.4% | 75% / 70% |

**What this changes.** Mechanical averages, including ones off the pre-declared grid and the
variance-optimal one, pass less than 0.1% of the time against the revision 4.1 set. The price is
power: the target is now the best average of public benchmarks, which is harder to beat than the
best single one. The relation between win rate and pass rate in §6 is unchanged (80% power at a
true 75% win rate), but a given amount of private information now buys a lower win rate. In this
model a forecaster needs to know about three quarters of the error left after the best fixed
average to reach about a 70% win rate and a 60% pass rate. Revision 4 said the journal detects a
large edge; revision 4.1 makes that "a very large edge" [I]. The averages are fixed before the
first card and are never re-weighted from the journal's own results.

## 5. Ledger B: reverse DCF as a family, not a number

For each card the reverse DCF records the set of paths compatible with the price under stated
assumptions, never one "implied growth":

- discount rate 8%, 9% and 10%; terminal growth 2%, 2.5% and 3% [A];
- three shapes: constant 10-year growth; linear fade from a starting rate to terminal growth by
  year 10; a year-1 rate (from ledger A's best benchmark) followed by the constant years 2-10 rate
  that restores the price.

The card states which part of this family our long-run view sits in ("our years 2-10 growth is
above the 10% discount, 3% terminal path") and what evidence would move it. At 40x free cash
flow the constant 10-year rate ranges over 11.4% to 17.7% across the nine discount and terminal
assumptions, and the fade start over 19.0% to 31.6% [C]: the assumptions alone move the
"implied" number by several points, which is a further reason not to score against one of them.

## 6. Dependence between forecasts (P1.2)

Revision 3 counted cards that share a driver and resolve in the same month as one effective
forecast. Drivers persist across months (one AI capex cycle drives many cards for a year), so
cards in different months are still correlated. With a true hit rate of 50% and the 20-of-30 gate,
the false-pass rate rises from 4.9% to [C, `reproduction.dependence`, exact beta-binomial with a
Monte Carlo check]:

| Structure (30 cards) | Correlation 0.1 | Correlation 0.2 |
|---|---|---|
| 10 drivers x 3 cards | 6.6% | 8.3% |
| 6 drivers x 5 cards | 8.3% | 11.2% |
| 3 drivers x 10 cards | 11.9% | 16.9% |

These match the independent review to the stated precision (8.28%, 11.22%, 16.93%).

Options considered:

| Method | Verdict with about 30 cards |
|---|---|
| Effective sample size n / (1 + (m - 1) rho) | Useful for planning; needs rho, which 30 cards cannot estimate |
| Cluster-robust standard errors by driver | Unreliable with fewer than about 30-40 clusters; we would have 6-12 |
| Hierarchical (random-effects) logistic model | Estimable in principle; with 6-12 drivers the driver variance is poorly identified and the answer leans on the prior. Kept as a descriptive check |
| Driver-level sign test (a driver wins if most of its cards win) | Valid whatever the within-driver correlation, but discards most of the information |
| **Driver cap plus a worst-case threshold (adopted)** | Cap each driver at 3 cards over the whole journal, require at least 12 drivers, and set the pass mark so the false-pass rate stays at or below 5% for any within-driver correlation up to 0.3 |

**Revised E6-1 gate:** at most 3 cards per pre-registered driver, at least 12 drivers, 36 cards;
pass at **25 of 36** wins. False pass is 3.3% or less for within-driver correlation up to 0.2 and 4.3% at 0.3 [C]. Power is 93% at a true win rate of 80%, 80% at 75% and 60% at 70% (correlation 0.2). The smallest true
win rate detected with 80% power at correlation 0.2 is about 75%.

**Driver taxonomy** (fixed before the first card, extended only by adding new drivers, never by
re-labelling old cards): AI accelerator capex; hyperscaler networking; memory pricing; power and
cooling; enterprise software spend; consumer demand; rates and credit; commodity input costs;
regulation and trade; company-specific execution (one driver per company). A card names its main
driver; the agent's tagging is checked by Brian at hash time.

**E6-2** (differing technical calls, gate 15 of 20): with 4 drivers of 5 calls and correlation
0.2 the false-pass rate is 6.8% (5.6% with 5 drivers of 4) instead of 2.1%. Revision 4 applies the same cap (3 calls per
driver) and keeps E6-2 descriptive until at least 20 calls from at least 7 drivers exist.

**What 30-odd forecasts can and cannot show.** They can show a large edge (a true win rate around
75% against the best simple benchmark or pre-declared average of benchmarks, revision 4.1) or the
absence of one. They cannot show a small edge, they
cannot estimate the correlation between forecasts, and they cannot show investment performance.
Any conclusion beyond "large edge or not" needs more cards, which means more years.
