# Corrections, revision 4 (third review of the Phase 6/7 research)

2026-12-29. Reviews commit b8a0d95 (revision 3) and revisions 1-2, using the independent review
script supplied with the brief and our own code. Every finding below was reproduced independently
before anything was changed. Numbers come from `scripts/p6p7_rev4.py`, output
`results/p6p7_rev4.json` [C]; they are synthetic stress tests on stated assumptions. Earlier
outputs (`results/p6p7_calcs.json` for revision 3, `_rev1`, `_rev2`) and `scripts/p6p7_calcs.py`
are unchanged. Revision 3 copies of the documents changed most are in `superseded/`.

Nothing here starts an experiment, changes a forward record, touches Track A or the sealed
forecasts, or moves money. No acceptance criterion was loosened: every gate below is at least as
strict as before against luck, and two recommendations were weakened as a result.

**Revision 4.1 note (2026-12-29, later review).** Two statements below were too strong and are
qualified in `CORRECTIONS_2026-12-29_REV4_1.md`; the text here is left as written. (1) E7-2's
"0% for every mechanical forecaster" held for blends with an 8-move history; a blend with a 40-move
history passed the skill gate up to about 15% of the time when name effects are large, and the
benchmark set now includes 20-, 40- and 80-move blends. (2) E6-1's best-single-benchmark test let a
fixed average of two benchmarks pass up to about 10% of the time; the set now includes
pre-declared averages. Both fixes cost power.

## 1. Reproduction

| Finding (review) | Review's number | Ours | Method |
|---|---|---|---|
| Three paths, same value at 40x FCF, 9%, 2.5% terminal | 14.82/14.82, 0/16.91, 30/12.96 | Identical; each gives exactly 40.0x | Closed-form DCF, `reproduction.valuation` |
| E7-2 revision 3 full gate, truth 0.80, fixed 0.80 haircut | 62.74% | 62.71% | 40,000 runs, 12 seasons, 27 events, our own simulator (`e72_gate.py`) |
| Same, truth 0.80, fixed 0.85 | 70.88% | 71.59% | Same |
| Same, truth 0.90, fixed 0.90 | 22.18% | 22.71% | Same |
| Same, truth 0.85, fixed 0.80 (extra case) | 23.69% | 23.64% | Same |
| E6-1 20/30 gate, 6 drivers x 5, correlation 0.1 | 8.28% | 8.28% exact (8.25% simulated) | Beta-binomial convolution over drivers, plus 200,000-run Monte Carlo |
| Same, correlation 0.2 | 11.22% | 11.22% (11.24%) | Same |
| Same, 3 drivers x 10, correlation 0.2 | 16.93% | 16.93% (16.93%) | Same |
| OTM-call winning cells executable, 1% budget | 0/0/0/0/3 of 15 at $5k-$100k | 0/0/0/0/3 of 15; minimum accounts $73k-$212k | Revision 3 sweep rows, whole contracts |
| Cboe delayed quotes prohibit automated extraction | — | Confirmed on Cboe's own terms page (no storage "in an electronic retrieval system" without consent) | Read 2026-12-29 |
| Alpaca free feed is indicative, not OPRA | — | Confirmed on Alpaca's docs ("not actual OPRA quotes, they're just indicative derivatives") | Read 2026-12-29 |
| E7-1 archive 12 months versus E7-2 about 3 years | — | Confirmed in revision 3 doc 12 | Text check |

The review script ran unchanged against the revision 3 output and agrees with all of the above.
No number from the review is hard-coded in our code or tests; the tests check structural
properties (identical valuations, monotone inflation, gate sizes).

## 2. P0.1: the E6-1 benchmark

**Problem.** A price fixes the present value of all future cash flow, not next year's growth. With
the later path fixed, one point of year-1 growth moves the value 0.87%; one point on years 2-10
moves it 6.86%. Revision 3 scored a 12-month forecast against the constant ten-year path. In a
synthetic test (doc 13 §4), a forecaster that copied consensus passed that gate 35.5% of the time
and "consensus plus its usual beat" 50.2%, against a nominal 5%.

**Change.** Doc 13 (new) separates three ledgers: A, business forecast accuracy (the only gate);
B, valuation (descriptive, reverse DCF as a family of paths over discount 8-10%, terminal 2-3% and
three shapes); C, investment performance (descriptive). Ledger A uses five benchmarks with
timestamps and missing-data rules, and the card must beat the best of them chosen after the fact.
The same mechanical forecasters pass the new gate 0.0% and 3.9% of the time; informed forecasters
21-45%.

**Withdrawn.** Any statement that beating the price-implied path shows skill (docs 02, 03, 04, 05,
11, 12 and the memo, revisions 1-3).

## 3. P0.2: E7-2 skill identification

**Problem.** A haircut on implied volatility captures the variance risk premium, which is not
knowledge about a company. Revision 3's premium check used a rolling haircut that a fixed haircut
close to the truth beats.

**Change.** Three questions, scored separately: (1) beat the raw implied move (descriptive);
(2) beat the best calibrated level benchmark (descriptive, a premium finding); (3) the skill gate:
each season, our forecast and every benchmark are rescaled by their own in-season best common
factor, which removes any common haircut, rolling calibration or season volatility level; the
benchmark is the best of eight pre-declared historical-move blends and name-level rolling haircuts,
chosen after the fact. Two burn-in seasons, 16 scored seasons, futility at 8.

**Tested under** fixed haircuts 0.8-0.9 against truths 0.8-0.9, rolling and name-level haircuts,
blends with historical moves, Student-t(3) and normal moves, a persistent season error (AR(1) 0.8),
large name effects, a season-level oracle, a name-level oracle and informative forecasters
(10,000 runs per scenario).

| Forecaster (truth 0.85 unless stated) | Revision 3 full gate | Revision 4 skill gate |
|---|---|---|
| Fixed 0.80 / 0.85 / 0.90 haircut | 18.5% / 31.7% / 40.2% | 0.0% / 0.0% / 0.0% |
| Fixed 0.80 with Student-t(3) moves | 78.8% | 0.0% |
| Fixed 0.80 with persistent season error | 24.8% | 0.0% |
| Rolling common haircut | 9.9% | 0.0% |
| Oracle season level (knows each season's level) | 46.2% | 0.0% (level comparison 11.7%) |
| Oracle name effect (company-specific) | 80.6% | 42.4% |
| Informative, tau 0.3, q 0.5, 12 / 16 / 20 seasons | 42% / 53% / 63% | 47% / 60% / 71% |
| Same, 50 names, 12 / 16 seasons | 67% / 78% | 74% / 86% |
| Informative, tau 0.2, q 0.5, 12 / 16 / 20 seasons | 27% / 36% / 43% | 25% / 33% / 40% |

The skill gate is conservative (0% for every mechanical forecaster tried) because the benchmark is
chosen after the fact; the cost is power. Only large event-specific information is detectable, and
only after about 4.5 years. **E7-2 drops from third priority to optional.**

## 4. P1.1: whole option contracts

**Change.** `options_econ.evaluate_instruments` gained an optional `paths` output (default results
unchanged, tested); `p6p7_rev4.py` sizes every instrument in whole units inside the same CVaR
budget, allows cash, and reruns the 96 cells for $5k-$100k, budgets 1% and 2.5%, and stock prices
$25-$200 (40,000 paths per cell). Of the 45 option-winning cells at $100 and 1%, 0 are executable
at $5k-$25k, 4 at $50k and 15 at $100k (2.5% budget: 0/0/8/20/39 of 42). Executing the best
available instrument instead gives up 0.35% (at $5k) to 0.21% (at $100k) of annual log growth on
average in the OTM-call cells, 70% to 40% of the paper advantage. Cash never won, because the model
assumes an 8% stock drift against 4% cash; that is a model assumption, noted in doc 08 §3.5. The
continuous results stay in doc 08 §3.2 for comparison.

## 5. P1.2: correlated thesis forecasts

**Options compared** (doc 13 §6): effective sample size, cluster-robust errors, a hierarchical
model, a driver-level sign test, and a driver cap with a worst-case threshold. With 6-12 drivers,
cluster-robust errors are unreliable and the hierarchical driver variance is poorly identified, so
they stay descriptive.

**Adopted.** At most 3 cards per pre-registered driver, at least 12 drivers, 36 cards, pass at 25.
False pass at most 3.3% up to correlation 0.2 and 4.3% at 0.3; power 80% at a 75% win rate
(correlation 0.2). The worst-case thresholds for other structures are in the results JSON
(`p1_2_dependence`). **E6-2** (15 of 20) rose to 5.6-6.8% with 4-5 drivers at correlation 0.2;
it now needs 20 calls from at least 7 drivers and passes at 16.

**What 30-odd forecasts can support:** a large edge or its absence, not a small edge, not the size
of the correlation, and not investment performance.

## 6. P1.3: options data

Rechecked on providers' own pages on 2026-12-29 (doc 07 §7):

| Item | Verified | Still untested |
|---|---|---|
| Cboe delayed quotes | Terms forbid storing in a retrieval system and trading use; Use of Content needs a licence. Excluded | — |
| Yahoo Finance | Terms forbid automated collection without permission. Excluded | — |
| Alpaca Basic (free) | Indicative feed, not OPRA; trades 15 minutes delayed; history from February 2024; OPRA needs the $99/month plan and a signed OPRA agreement | How far the indicative quotes differ from OPRA; the E7-1 audit tests agreement within 5% on at least 90% of the first 40 events |
| ThetaData Free | End-of-day options with a 1-day delay, from 2023-06-01, 20 requests a minute, no quotes on the free plan | Fields, licence terms for storage |
| Massive (formerly Polygon) Options Basic | $0, end of day, 2 years of history, 5 calls a minute, aggregates only | Whether aggregates support the E7-2 at-the-money volatility |
| Tradier | Real-time data only for brokerage clients and tied to trading at Tradier. Excluded | — |
| Schwab developer API | — | Terms behind sign-in |

The E7-1 daily archive stays 12 months; the E7-2 event archive is separate and kept for the whole
of E7-2 (18 seasons) plus two years. Raw data stay private on the Mac; only hashes go in the repo.

## 7. Before and after

| Conclusion | Revision 3 | Revision 4 | Why |
|---|---|---|---|
| E6-1 primary measure | Closer than the price-implied number | Better than the best of five horizon-matched benchmarks on a reported operating figure | P0.1 |
| E6-1 sample and gate | 20 of 30 effective cards | 25 of 36 cards, at most 3 per driver, at least 12 drivers | P0.1, P1.2 |
| E6-1 false pass | 4.9% (independent cards) | At most 4.3% up to correlation 0.3 | P1.2 |
| E6-1 power | 73% at a 70% hit rate against the price path | 60% at 70%, 80% at 75%, against the best benchmark | P1.2 |
| E6-1 final score | End of 2028 | Early 2029 | More cards |
| E6-1 interim | 20 cards, stop at 9 or fewer | 24 cards, stop at 12 or fewer | Recomputed |
| E6-2 gate | 15 of 20 | 16 of 20, from at least 7 drivers | P1.2 |
| E7-2 gate | Raw comparison plus rolling premium check, 12 seasons | Three questions; skill gate on in-season rescaled forecasts, 2 burn-in plus 16 scored seasons | P0.2 |
| E7-2 false pass for a mechanical haircut | Up to 72% | 0% in every scenario tried | P0.2 |
| E7-2 timing | Early 2030 | Mid 2031 | P0.2 |
| E7-2 priority | Third | Optional | Weak power at practical lengths |
| "A call won only with a view" (doc 08, memo direction 4) | Stated as a practical rule | True of the continuous model only; not executable below about $50k at a 1% tail budget | P1.1 |
| Option data sources | Cboe "manual or scraped"; Yahoo listed | Both excluded; Alpaca indicative feed allowed only after an agreement check | P1.3 |
| E7-1 archive | 12 months | 12-month daily archive plus a separate E7-2 event archive kept for 18 seasons plus 2 years | P1.3 |
| Reverse DCF | "The benchmark every forecast is compared with" | A family of long-run paths, descriptive only | P0.1 |
| Five directions | Unchanged since revision 2 | Members unchanged; direction 4 limited to larger accounts | P1.1 |
| Bottom line | No strategy earns money today | Unchanged | — |

## 8. Code and tests

- `src/pts/research/e72_gate.py`: the E7-2 simulator and gates (new).
- `src/pts/research/options_econ.py`: optional `paths` output for whole-unit sizing; default
  outputs unchanged.
- `scripts/p6p7_rev4.py`: reproduction, P0.1, P0.2, P1.1, P1.2; about 35 minutes for the full run,
  `--quick` for a check.
- `tests/test_p6p7_rev4.py`: 12 tests (identical reverse-DCF values, sensitivities, consensus
  passing the old gate and not the new one, beta-binomial exactness, inflation with correlation,
  the cap design's size, in-season rescaling, mechanical forecasters failing and informative ones
  passing the skill gate, unchanged default instrument outputs and unit costs, small-account
  infeasibility).
