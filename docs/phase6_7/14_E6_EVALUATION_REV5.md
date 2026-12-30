# 14 E6-1 and E6-2 evaluation (revision 5, amended in revision 5.4)

> **Revision 5.4 (2026-12-30).** The review of revision 5.3 found that the sign-flip test behind
> §3 assumes something the protocol never stated, and that E6-2's McNemar test ignores drivers.
> Both findings are correct. §12 gives the evidence and the replacement tests. Until Brian
> chooses between the options in §12.5, the sign-flip p-value is descriptive only, and 36 cards
> remain a learning journal.

Phase 6/7, revision 5, 2026-12-29. This document replaces the scoring rule of doc 13 §3 (the
'wins against the best benchmark, 25 of 36' gate) and the E6-2 gate of doc 12. Doc 13's three
ledgers, benchmark definitions and data rules stay in force; its revision 4.1 copy is in
`superseded/13_FORECAST_BENCHMARKS_rev4_1.md`. Code: `src/pts/research/e61_eval.py`. Simulation:
`scripts/p6p7_rev5.py` (2,000 simulated journals per forecaster and world) writes
`results/p6p7_rev5.json`. Tests: `tests/test_p6p7_rev5.py`. Everything here is synthetic: it tests
decision rules, not anyone's skill, and no journal data is read.

**Bottom line.** The revision 4.1 rule could be passed by copying a benchmark; the revision 5 rule
cannot, in any of the simulated worlds or adversarial cases. The price is power: with 36 cards a
forecaster that removes half of the error left by the best fixed combination of the benchmarks passes
26% of the time. 36 cards are a learning record, not a test; a test of a
large edge needs about 72 cards (§7).

## 1. The review's finding, reproduced

The review built a 36-card journal (12 drivers of 3 cards, all quantities margins in percentage
points, every benchmark present) in which the forecast equals consensus (BA) on every card. We
rebuilt it independently (`counterexample()` in the script) and got the same totals:

| Benchmark | BA | BB | BG | BH | BS |
|---|---|---|---|---|---|
| Total absolute error, pp | 116 | 116 | 86 | 152 | 188 |

Revision 4 picks BG after the fact (lowest total, 86) and counts the cards where the forecast is
closer than BG: 25 of 36, a pass. Yet the forecast's total error (116) is
larger than BG's, and the forecast is BA. The finding is correct. Two things caused it:

1. **Selection and scoring used different metrics.** The benchmark was chosen by total error and
   the forecast was scored by a win count. A rule that loses big on a few cards and wins small on
   many can beat the chosen benchmark on counts while losing on totals.
2. **A claim against a set was tested against one member.** 'Better than every benchmark' must
   fail for an exact copy of any member. Testing only against the ex-post best lets a copy of a
   different member through.

Revision 5 on the same journal: p = 1 against BA (a copy ties on every card),
so it fails; the interim look (two thirds of the cards, 24 of 36) already stops it for futility (yes).
This case is a regression test (`test_review_counterexample_old_rule_passes_new_rule_fails`).

**Does revision 4.1 escape it?** The review's journal is against revision 4 (single rules only).
Under revision 4.1 the best benchmark becomes the average 0.5 BG + 0.5 BH (total 44) and the copy
wins no card, so that journal fails. The flaw remains: when consensus is slightly closer on 25 cards
and far off on 11, guidance has the lowest total of the whole set and a copy of consensus still
wins 25 of 36 against it. Revision 4.1 passes it and revision 5 does not
(`test_rev41_averages_do_not_fix_the_copy_problem`). We extend the finding to revision 4.1.

## 2. What a card records

Unchanged from doc 13 §3 unless stated. Hashed before any outcome is public:

- **Quantity and unit.** One reported operating figure for a named fiscal period: a positive
  quantity (revenue, segment revenue, units, capex) scored in log points, or a rate (margin,
  growth) scored in percentage points. The unit is fixed on the card.
- **Declared scale (new).** The mean absolute four-quarter change of the same quantity over the
  previous 12 reported quarters, in the card's unit, from EDGAR, with a floor (1 log point or
  0.25 pp) so a very stable quantity cannot get a near-zero scale. The scale is computed and
  hashed before the outcome and never revised. It is the same for every forecast on the card, so
  it changes how much each card weighs, never which forecast is closer on that card.
- **Benchmarks.** BA, BB, BG, BH, BS with value, source and capture time; a missing benchmark is
  recorded as missing, never imputed.
- **Driver.** The pre-registered economic driver (at most 3 cards per driver).
- **Resolution source.** Which filing will give the outcome (first reported figure).

Hashing reuses the Track A journal format in a separate file (Brian's decision, still open).

## 3. Loss and test

For forecast f and benchmark b on card i with declared scale s_i:

- **Loss.** |e_i| / s_i, where e_i is forecast minus outcome in the card's unit. Each card
  counts in units of its own typical change, so a revenue card in log points and a margin card
  in pp can be pooled, and one volatile card cannot dominate (`test_scale_invariance_across_units`,
  `test_one_huge_card_cannot_dominate_native_totals`).
- **Differential.** d_bi = (|e_bi| − |e_fi|) / s_i on the cards where b exists. Positive means the
  forecast was closer.
- **Statistic.** The mean over drivers of each driver's mean differential: each economic driver
  counts once, so three correlated cards on one theme are one piece of evidence.
- **Test.** One-sided driver sign-flip randomisation: if the forecast is no better than b, each
  driver's mean is symmetric about zero, so flipping signs gives the null distribution. With 16
  drivers or fewer every one of the 2^G flips is enumerated, so p is exact
  (`test_driver_cluster_sign_flip_is_exact`). A copy of b gives d = 0 everywhere and p = 1.
- **Pass (intersection-union).** p ≤ 0.05 against **every** eligible benchmark. A benchmark is
  eligible if it is present on at least half of the cards and on at least 8 drivers. If none is
  eligible the journal cannot pass (`test_no_eligible_benchmark_cannot_pass`). Because each
  component test has size 0.05 and all must reject, the false-pass rate is at most 0.05 against
  whichever benchmark is truly best, without a multiplicity correction.
- **Interim.** After two thirds of the planned cards (24 of 36, 48 of 72, 64 of 96): stop for
  futility if any eligible benchmark's statistic is zero or below. No early pass, so the interim cannot raise the false-pass rate.
- **Missing outcomes.** A void card (company acquired, quantity no longer reported) is dropped
  from every comparison and reported; it is never a win or a loss.

Selection and scoring now use the same loss, and no benchmark is chosen after the fact: the
forecast must beat all of them.

## 4. The benchmark set

Each single rule (BA, BB, BG, BH, BS); every pair of BA, BG, BH and BS at weights 0.25, 0.5 and
0.75 (18 averages); the mean of whichever rules exist on the card; and 'guidance, else consensus,
else history'. The last two are in the set because mixing rules card by card is itself a
mechanical forecast (`test_averages_are_in_the_set`, `test_copy_of_any_set_member_never_passes`).
Missing values: an average is built from the members present on the card; a single rule is
tested only on its own cards and must meet the eligibility rule. Coverage is reported for each
benchmark.

An ex-post convex combination of the benchmarks (weights fitted on the journal) is not in the
set: fitted after the outcomes, it is not a forecast anyone could have made. The simulation
checks it as a guard (§5) and shows it changes nothing material, so it stays a reported
diagnostic.

## 5. Scoring methods compared

All columns use the same simulated journals (base world, §6). 'Worst null' is the highest pass
rate over the 13 forecasters that use no information beyond the benchmarks (copies, fixed and
off-grid averages, the population-optimal combination, consensus plus its average beat, consensus
plus noise, a random rule per card). Power is for informed forecasters (§6).

| Rule | Worst null | Power q=0.2 | q=0.3 | q=0.5 |
|---|---|---|---|---|
| Revision 4: wins vs ex-post best single, 25/36 | 29.1% | 41.8% | 50.2% | 71.3% |
| Revision 4.1: same, best includes averages | 0.7% | 8.6% | 14.2% | 32.4% |
| Wins vs every benchmark (pro rata 25/36) | 0 | 0 | <0.1% | 0.9% |
| **Revision 5: scaled absolute loss, IUT, interim futility** | 0 | 1.8% | 6.5% | 26.2% |
| Scaled absolute loss, IUT, no interim | 0 | 1.8% | 6.6% | 26.4% |
| Scaled squared loss, IUT, no interim | 0 | 3.5% | 11.2% | 37.0% |
| Bounded relative loss |e_f|/(|e_f|+|e_b|), IUT | 0 | 0.1% | 0.4% | 3.1% |
| Revision 5 plus ex-post convex-combination guard | 0 | 1.2% | 5.6% | 24.2% |

Reading:

- The revision 4 rule passes a null forecaster up to 29% of the time (the worst case is
  'mean of available rules').
  Revision 4.1's averages cut that to under 1% here, but a constructed copy still passes it (§1).
- Win counts against every benchmark are safe but almost powerless: a count throws away how much
  closer the forecast was.
- The bounded relative loss is safe and weak for the same reason.
- Squared loss has more power than absolute loss in the light-tailed base world. The gap narrows
  under t4 tails and disappears under t2.5 tails or a misdeclared scale (§6).
- The interim futility look costs under half a point of power and stops most null journals at
  24 cards (copies 100%, other nulls 92%-99.5%).

**Choice: scaled absolute loss.** It is at least as safe as the others, keeps most of the power,
and is the loss least driven by one card. Real business outcomes include breaks the simulation
does not model well (an acquisition closing early, an accounting change, a withdrawn guide); under
squared loss one such card can decide a driver's mean and with it the result. Squared loss is
reported as a pre-declared secondary score. Switching the primary to squared loss before the first
card is a reasonable alternative that buys about ten points of power in the base world; it is
Brian's call and must be made before any card is written.

## 6. End-to-end simulation of the actual protocol

Each simulated journal follows the protocol: 12 drivers of 3 cards interleaved in time, a third of
cards margins (scale median 1.5 pp) and the rest positive quantities (scale median
5.0 log points), declared scales dispersed across cards (SD 0.5 in logs).
Benchmark errors are correlated with each other (BA-BG 0.7, history-statistical 0.5, others 0.3)
and within a driver (correlation 0.3). Guidance is missing on 35% of cards,
consensus on 10% (and with it BB), and BB falls back to BA on 20%.
Consensus is biased low by 0.3 SD (companies beat) and guidance by 0.5 SD.
Every rule of §3-§4 is applied, including eligibility, the interim look and the full benchmark set.

An **informed forecaster with strength q** has errors whose variance is (1 − q) times that of the
population-optimal combination of the benchmarks (the best fixed blend, which nobody knows in
advance and which is itself a null in the table above). q = 0.2 removes a fifth of the error
variance left by the best blend (about 11% smaller typical error); q = 0.5 removes half (about 29%
smaller). These are large edges: consensus errors are what professional analysts leave over.

### 6.1 False passes and power by world (revision 5 rule, 36 cards unless stated)

| World | Worst null | q=0.1 | q=0.2 | q=0.3 | q=0.5 | Squared loss q=0.5 |
|---|---|---|---|---|---|---|
| base | 0 | 0.3% | 1.8% | 6.5% | 26.2% | 37.0% |
| independent cards | 0 | 0.6% | 3.5% | 8.1% | 33.7% | 44.1% |
| driver correlation 0.5 | 0 | 0.3% | 1.6% | 5.1% | 21.9% | 29.6% |
| t4 tails | 0 | 0.4% | 1.3% | 4.5% | 24.3% | 29.2% |
| scale misdeclared (SD 0.5) | 0 | 0.4% | 1.4% | 4.3% | 19.8% | 20.1% |
| high missingness | 0 | 0.4% | 3.1% | 7.8% | 31.9% | 40.8% |
| no consensus bias | 0 | 0.4% | 2.4% | 7.1% | 29.2% | 39.3% |
| 16 drivers (48 cards) | 0 | 1.4% | 5.0% | 14.1% | 47.9% | 61.0% |
| 24 drivers (72 cards) | 0 | 2.6% | 14.1% | 33.5% | 76.0% | 86.2% |
| 32 drivers (96 cards) | 0 | 6.3% | 27.3% | 51.7% | 92.1% | 95.7% |
| t2.5 tails (600 journals, no interim) | 0.2% | — | — | 4.2% | 21.5% | 22.0% |
| t3.0 tails (600 journals, no interim) | 0 | — | — | 2.8% | 23.2% | 25.0% |

No null forecaster passes more than 0.2% of the time in any world (one journal in 600 under t2.5
tails; zero in every other world), including heavy tails, strong
driver correlation, high missingness, a misdeclared scale and larger journals. The revision 4 rule,
by contrast, passes a null 23%-31% of the time at 36 cards
(at 48-96 cards the old fixed 25 wins becomes trivial, so those rows are not comparable).

### 6.2 Cards needed

Power of the revision 5 rule by journal size and significance level (base world otherwise):

| Cards (drivers × 3) | α | q=0.1 | q=0.2 | q=0.3 | q=0.5 | Interim stop at q=0.5 |
|---|---|---|---|---|---|---|
| 36 (12) | 0.05 | 0.3% | 1.8% | 6.5% | 26.2% | 12.2% |
| 36 (12) | 0.1 | 1.9% | 7.4% | 17.1% | 47.0% | 12.2% |
| 48 (16) | 0.05 | 1.4% | 5.0% | 14.1% | 47.9% | 5.4% |
| 48 (16) | 0.1 | 4.0% | 14.4% | 29.6% | 68.7% | 5.4% |
| 72 (24) | 0.05 | 2.6% | 14.1% | 33.5% | 76.0% | 1.5% |
| 72 (24) | 0.1 | 9.3% | 29.0% | 51.4% | 89.0% | 1.5% |
| 96 (32) | 0.05 | 6.3% | 27.3% | 51.7% | 92.1% | 0.4% |
| 96 (32) | 0.1 | 17.4% | 45.2% | 70.5% | 96.3% | 0.4% |

The interim look is at two thirds of the planned cards (48 of 72, 64 of 96). Revision 5.4: an
earlier version of this sentence said 24 cards for every size; the simulation code always used two
thirds, so no number in this document changes. With more than 16 drivers the sign-flip
test uses 4,096 random flips instead of full enumeration.

## 7. What this means for E6-1

- **36 cards cannot show skill of a realistic size.** Even the large q = 0.5 edge passes 26%
  of the time; q = 0.2 almost never. A fail at 36 cards would say nothing. Run at 36 cards, E6-1 is
  a learning record (how often our numbers differ from consensus, where they go wrong, how long a
  card takes) with the score reported but no pass or fail claim.
- **About 72 cards (24 drivers) give a real test of a large edge:** 76% power at
  q = 0.5 and 34% at q = 0.3, with false passes still at zero in the
  simulation. That is twice the cards in the same 12-15 months of writing (about 4-8 hours a week
  instead of 2-4), or the same pace for about twice as long (final score around 2030 instead of
  early 2029).
- **Relaxing α to 0.10** raises power at 36 cards to 47% for q = 0.5 and doubles the false-pass
  ceiling. It does not rescue the 36-card design.
- **The threshold '25 of 36' is withdrawn**, not re-tuned: no count of wins against an ex-post
  benchmark is safe against copies (§1, §5).

Recommendation: pre-register E6-1 as a 36-card learning record with the revision 5 score, and
decide after the first 12 cards whether the time per card allows extending to 72 for a real test.
The extension has to be declared before card 13 is written, so it cannot depend on early results.
Brian chooses; the default if he does not is the 36-card learning record.

## 8. E6-2 under the same checks

Revision 4 scored a differing call against 50% (16 of 20 correct). A call 'differs' from
consensus, so a forecaster that copies another benchmark (history, guidance) makes many
differing calls and is right whenever that benchmark is; with consensus biased, the side
'outcome above consensus' is right more than half the time. Revision 5:

- A numeric call differs when |forecast − BA| exceeds 0.25 of the card's declared scale, fixed
  when the card is sealed.
- On differing cards the call is the side of BA the forecast lies on. Every other benchmark has a
  side too (its own value against BA). The forecast must have more correct sides than **each**
  benchmark present on at least half of the differing cards, by an exact one-sided sign test on
  the discordant pairs at 0.05.
- Still descriptive below 20 differing calls from at least 7 drivers.

Simulated on 60 cards from 15 drivers (otherwise the base world), so that
the 20-call minimum is reachable; a 36-card journal often stays below it and E6-2 is then descriptive:

| Forecaster | Revision 4 pass | Revision 5 pass | Mean differing calls |
|---|---|---|---|
| copy BH | 11.2% | 0 | 47 |
| copy BS | 11.8% | 0 | 47 |
| copy BB (BH where no BB) | 7.5% | 0 | 27 |
| mean of available rules | 18.0% | 0 | 37 |
| population-optimal combination | 18.1% | 0 | 35 |
| BA plus beat (+0.30, not BB) | 8.8% | 0.4% | 54 |
| informed q=0.2 | 32.5% | 3.6% | 38 |
| informed q=0.3 | 39.6% | 8.8% | 40 |
| informed q=0.5 | 59.8% | 34.9% | 41 |

Worst null: revision 4 18.1%, revision 5 0.4%. Power is low
(35% at q = 0.5): direction calls carry less information than
magnitudes. The sign test treats differing calls as independent; calls on one driver are
correlated, so the true false-pass rate can be somewhat above the simulated one when a few
drivers supply most calls. The 7-driver minimum limits this; a driver-clustered version is a
known gap. E6-2 stays inside E6-1 and descriptive unless the journal is extended.

## 9. Three ledgers, unchanged

The score above is ledger A only: forecast accuracy for one reported figure. A pass would not
show valuation skill (ledger B, the reverse-DCF family) or investment returns (ledger C, card
return against the sector ETF after costs). Both stay descriptive (doc 13 §2, §5, §6). The
long-term question, whether research improves returns after costs, needs ledger C over years; E6-1
can only show whether the cheapest precondition (better numbers than the market's) holds.

## 10. Limitations

- The simulated benchmark errors are Gaussian or Student-t with fixed correlations. Real errors
  have breaks, regime changes and benchmark errors that move with the forecast's own.
- The informed forecaster's edge is the same on every card. Real edges are likely concentrated in
  a few drivers, which the driver-level test handles but which lowers power further.
- Declared scales come from 12 quarters of history; a company that changes its business can have
  a scale far from its new volatility (the 'scale misdeclared' world covers an SD of 0.5 in logs).
- The convex-combination guard and the bounded relative loss were checked only in the base world.
- E6-2's sign test is not driver-clustered (§8).

## 11. Regression tests

`tests/test_p6p7_rev5.py`: the review's counterexample (old rule passes, new rule fails); a copy
of any single benchmark or set member never passes; a strict improvement passes; scale invariance
across units; one huge card cannot dominate; low-coverage benchmarks are not eligible; no eligible
benchmark means no pass; the averages are in the set; the sign flip is exact; the win-count IUT
fails a copy; the convex guard fails an in-sample combination; an E6-2 copy of history cannot pass;
E6-2 needs enough differing calls.

## 12. Revision 5.4: what the tests guarantee, assume and only measure

Code: `src/pts/research/e6_bounded.py`. Simulation: `scripts/p6p7_rev54_stats.py` (2,000 journals
per world and size; 600 for the human-AI design) writes `results/p6p7_rev54_stats.json`. Tests:
`tests/test_e6_bounded_rev54.py`. Every figure below is read from that JSON file; the Monte Carlo
standard error of a rate near 5% is about 0.5 points.

### 12.1 The two counterexamples, reproduced exactly

**E6-1, asymmetric loss.** Forecast 10, BA 19, the other rules 20 to 23 (pp). Each driver's outcome
is 14 with probability 0.9 and 19 otherwise, the same on its three cards. Then E|10 − Y| = 4.5 =
E|19 − Y|: the forecast is no better than BA. Exact enumeration over the number of rare drivers:

| Cards | P(no rare outcome) | Sign-flip false pass | Hoeffding | Betting |
|---|---|---|---|---|
| 36 | 0.282 | 0.282 | 0 | 0 |
| 72 | 0.080 | 0.080 | 0 | 0 |
| 96 | 0.034 | 0.156 | 0 | 0 |

The sign-flip test passes whenever no rare outcome occurs, because it assumes each driver's mean
differential is symmetric about zero under the null. Equal expected loss does not imply symmetry.
The finding is correct.

**E6-2, linked calls.** 7 drivers of 3 perfectly linked calls, the outcome side a fair coin per
driver, forecast and rules equally good in expectation. Exact over all 128 patterns: the revision 5
McNemar test passes 22.7% at a nominal 5%; the driver-level Hoeffding and betting tests pass 0.8%.
The finding is correct.

### 12.2 Three kinds of claim

| Kind | Claim | Rests on |
|---|---|---|
| **Guaranteed (proof)** | Hoeffding and betting tests have false-pass rate at most 5% against every eligible benchmark | Drivers independent; each card's bound c_i = abs(x_f − x_b)/s_i fixed at sealing (triangle inequality), so no shape, skew or tail assumption |
| **Guaranteed (proof)** | The futility-only interim at two thirds of the cards never raises the false-pass rate | It can only remove passes |
| **Guaranteed (proof)** | Intersection-union over benchmarks needs no multiplicity correction | Every component must reject |
| **Assumption** | The sign-flip test is valid | Each driver's mean differential symmetric about 0 under the null. Not implied by the protocol; fails in 12.1 |
| **Assumption** | Drivers are independent | Distinct economic drivers chosen at sealing. A common shock breaks it |
| **Empirical** | How much a common shock matters; power in every world below | Simulation of stated worlds only |

### 12.3 False-pass rates and power (simulated)

Skewed worlds (the 12.1 structure with noise; drivers independent unless stated):

| World | Cards | Sign-flip | Hoeffding | Betting |
|---|---|---|---|---|
| Skewed null | 36 | 28.9% | 0 | 0 |
| Skewed null | 96 | 14.2% | 0 | 0 |
| Skewed null, common factor 0.5 | 36 | 58.1% | 0 | 0 |
| Skewed null, common factor 0.5 | 96 | 56.2% | 0 | 0 |
| Forecast 2 pp better | 36 | 66.3% | 0 | 3.2% |
| Forecast 2 pp better | 72 | 84.9% | 0 | 32.2% |
| Forecast 2 pp better | 96 | 92.5% | 1.7% | 57.9% |

Symmetric worlds (revision 5 family; worst null over the copies and mixtures; power for an
informed forecaster removing half the error left by the best benchmark, q = 0.5):

| World | Cards | Sign-flip worst null | Sign-flip power | Hoeffding power | Betting power |
|---|---|---|---|---|---|
| Base | 36 | 0 | 30.4% | 0 | 0 |
| t4 tails | 36 | 0 | 24.5% | 0 | 0 |
| Within-driver correlation 0.8 | 36 | 0.05% | 16.0% | 0 | 0 |
| Base | 72 | 0.05% | 76.4% | 0.9% | 0.6% |
| Base | 96 | 0.05% | 91.7% | 6.5% | 10.2% |
| t4 tails | 96 | 0 | 82.7% | 5.0% | 2.9% |
| Within-driver correlation 0.8 | 96 | 0 | 74.1% | 6.0% | 3.9% |
| Base | 192 | 0.4% | 100% | 72.2% | 92.4% |
| Base | 300 | 1.1% | 100% | 99.1% | 100% |

E6-2 (driver-level, within-driver correlation 0.6): the revision 5 McNemar test stays near 1% on
these nulls (it fails only when links are near perfect, 12.1), while the bounded tests reach 7.8%
power at 96 cards at most.

### 12.4 What follows

- **At 36 cards no test can tell this null from a small, steady edge.** On the no-rare path of
  12.1 every outcome is 14, so the forecast's absolute loss is 4 and BA's is 5 on every card. The
  data are identical to those of a forecaster whose loss is 1 pp lower than BA's on every card,
  with no noise. (Corrected in revision 5.5: revision 5.4 said 9 pp, which is the gap between the
  two forecasts, 19 − 10, not between their losses.) A test whose false-pass rate in this null
  world is at most 5% must pass that path with probability at most 0.05 / 0.282, so its power
  against that alternative is at most 17.7%. This is a proof about the design, not a property of
  the chosen statistic, and it holds for any test that decides from the forecasts, benchmarks and
  outcomes alone.
- **Scope of that bound.** It limits power only against alternatives that produce the no-rare path:
  here a deterministic 1-pp loss advantage over BA, about a fifth of BA's loss of 5. It says nothing
  about larger or noisier edges. It weakens fast with size: 0.05 / 0.080 = 63% at 72 cards, and no
  bound at all at 96 cards (0.05 / 0.034 > 1). It is therefore a reason not to read much into 36
  cards, not evidence that a clearly better forecaster would go undetected.
- **36 cards stay a descriptive learning journal**, as in revision 5. Nothing in revision 5.4 makes
  a confirmatory claim possible at that size.
- **The bounded tests are valid without symmetry but need far larger journals**: they reach useful
  power only around 192 to 300 cards (years at the planned pace).
- **Thresholds are unchanged** (5%, every eligible benchmark, the same eligibility). None was
  loosened to recover power.

### 12.5 Decision for Brian (not taken here)

(a) Keep the sign-flip test as the reported statistic, state symmetry as an explicit assumption,
and add a pre-registered skew check (report the share of drivers whose differential distribution is
visibly one-sided). Usable power at 72 to 96 cards, but no guarantee under skew.

(b) Make the bounded betting test the confirmatory rule. Guaranteed under driver independence,
but a confirmatory result needs about 200 or more cards.

Either way E6-1 at 36 cards is reported descriptively, with both statistics shown.

### 12.6 Human-AI design (doc ai/03)

The revision 5 power calculation flipped an independent coin per item. The actual design assigns
1:1 in permuted blocks of 4 within each familiarity stratum. Revision 5.4 tests "the AI review
improves more than the time-matched review" by re-randomisation under that design
(`rerandomization_p`), which is valid at any level whatever the dependence between items, because
the only randomness it uses is the assignment's own. Power for the AI effect beyond the time
benefit (time benefit 0.1, adoption 0.5): 10.8% at 36 items, 16.7% at 72, 24.8% at 144 (the old
calculation gave 7.8%, 13.8%, 21.3%). False pass with no AI effect: 0 to 6.7% across the nine rows (Monte Carlo SE
about 0.9 points at 600 runs; a design-based test is exact by construction). The human-AI comparison stays descriptive at the planned size.
