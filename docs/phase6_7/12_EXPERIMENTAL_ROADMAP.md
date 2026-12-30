# 12 Prioritised Phase 6 and Phase 7 experimental roadmaps

Phase 6/7 research round, revision 5, 2026-12-29. Nothing here has been started. Every experiment
is forward-only and trades nothing. Each one that collects data or writes a journal entry needs
Brian's explicit yes before it starts, as with earlier collectors.

**Revision 2 (after review).** Revision 1's pass marks were weak against luck: with no skill at
all, E6-1 would have passed 18% of the time, E6-2 14% and E6-3 52-66%. Each gate now states its
false-pass rate (the chance a no-skill process passes) and its power (the chance a real effect of a
given size passes), in line with the project's minimum-detectable-effect standard (80% power,
one-sided 5% test). Where a 12-month sample cannot reach a 5% false-pass rate with useful power,
the measure is labelled descriptive and makes no pass or fail claim. Numbers are from
`scripts/p6p7_calcs.py`, key `experiment_gates` [C]. Timing is corrected in the last section.

**Revision 3 (second review).** Revision 2's E7-2 gate clustered standard errors by company only.
Events in the same earnings season can share a shock (a season of large moves, names in one theme
reporting within weeks), and then that gate passes a no-skill forecaster far more often than 5%.
E7-2 is now judged across seasons, after 12 seasons (about three years), and the option-implied
forecast it is scored against is defined exactly. See CORRECTIONS_2026-12-29_REV3.md and
`experiment_gates.E7_2_rev3` in the results JSON [C].

**Revision 4 (third review).** Four more problems, all reproduced independently before any change
(CORRECTIONS_2026-12-29_REV4.md; numbers from `scripts/p6p7_rev4.py`, written to
`results/p6p7_rev4.json` [C]):
1. E6-1 scored a 12-month forecast against one path from a ten-year reverse DCF. A price fixes the
   ten-year value, not next year's growth, so that comparison could not show skill. E6-1 now scores
   reported operating numbers against horizon-matched benchmarks (doc 13).
2. E7-2's revision 3 gate passed a plain volatility haircut 63% of the time. The new gate separates
   beating the raw implied move, capturing a general volatility premium, and adding company- or
   event-specific information; only the last is called skill.
3. Cards and calls that share an economic driver stay correlated across months. E6-1 and E6-2 now
   cap cards per driver and use pass marks that hold the false-pass rate at 5% or less up to a
   within-driver correlation of 0.3.
4. The E7-1 archive was 12 months while E7-2 needs years of event data; the archives are now
   separate and the data sources are restricted to ones whose terms allow storage (doc 07 §7).
Revision 3's text is kept in `superseded/12_EXPERIMENTAL_ROADMAP_rev3.md`.

**Revision 4.1 (review of revision 4).** Two benchmark sets had gaps, reproduced before any change
(CORRECTIONS_2026-12-29_REV4_1.md; numbers from `scripts/p6p7_rev41.py`, written to
`results/p6p7_rev41.json` [C]):
1. E6-1 compared forecasts with the best single benchmark; a fixed average of two benchmarks
   passed up to about 10% of the time. Pre-declared averages are now benchmarks (doc 13 §3, §4a).
   False pass for mechanical averages falls below 0.1%; power falls, and E6-1 now detects only a
   very large edge.
2. E7-2's skill set used an 8-move price history only; a 40-move blend passed up to about 15% of
   the time with large name effects. Blends with 20-, 40- and 80-move histories are now in the set.
   Power at 16 seasons falls by a few points; the design and timing are unchanged.
Revision 4's text is kept in `superseded/12_EXPERIMENTAL_ROADMAP_rev4.md`.

**Revision 5 (review of revision 4.1).** Reproduced first (CORRECTIONS_2026-12-29_REV5.md; numbers
from `scripts/p6p7_rev5.py`, written to `results/p6p7_rev5.json` [C]):
1. E6-1 chose its benchmark by total error but scored by a win count, and tested a claim against a
   set against one member. A forecast that copies consensus could lose to guidance on total error
   and still win 25 of 36 cards against it. The win count is withdrawn. E6-1 now scores scaled
   absolute error by driver and must beat **every** eligible benchmark (doc 14 §3). No copy, fixed
   average or mechanical blend passed in any simulated world.
2. The price is power: at 36 cards a forecaster that removes half of the error left by the best
   fixed blend passes 26% of the time. E6-1 at 36 cards is a learning record with the score
   reported; 72 cards would make it a test of a large edge (doc 14 §7). Brian chooses.
3. E6-2 was scored against 50%; copying history or guidance passed up to 18% of the time. It now
   compares correct sides with each benchmark's sides (doc 14 §8).
4. E7-2: the event-eve snapshot is the day D-1 end-of-day record until an account test shows when
   ThetaData's quote was taken (doc 07 §7.2). Its gate is unchanged; mechanical forecasters pass at
   most 1.6% after the futility stop under the 16-scored-season protocol. It stays optional.
Revision 4.1's text is kept in `superseded/12_EXPERIMENTAL_ROADMAP_rev4_1.md`.

**Design principles.**
1. Measure before money. Each experiment scores forecasts or decisions; none places orders.
2. Write the stopping rule first. Every experiment states the sample at which it is judged and
   what result ends it.
3. Separate from existing records. New journals and archives are new files; Track A Cases 02 and
   03, D-0, H-E2 and the Phase 5 shadow records are not touched.
4. Free data only, collected from Brian's Mac where cloud access is blocked.
5. Keep cost in view: each experiment lists its expected time per week.
6. **Keep Track A uncontaminated.** Until Brian submits his Track A forecasts (Case 03, 2027
   hyperscaler capex for Microsoft, Alphabet, Amazon and Meta, due 2027-01-25; Case 02, Broadcom AI
   semiconductor revenue and guidance, due 2027-02-28), no agent-written base rate, number or view
   on those companies' AI revenue, guidance or 2027 capex reaches him from any Phase 6/7 experiment.
   Concretely: no E6-1 card on Broadcom, Microsoft, Alphabet, Amazon or Meta before the matching due
   date; a card on another company whose thesis depends on hyperscaler capex uses only Brian's own
   capex figure or a public consensus figure he chooses, never an agent estimate; E7-1 may archive
   those names' option data but shows no agent-derived view on them; and the sealed agent forecasts
   are never revealed. After each submission the restriction lifts for that case only.
7. **Count drivers, not cards (revision 4).** Revision 3 counted cards that share a driver and
   resolve in the same month as one effective forecast. Drivers persist across months, so that is
   not enough: with six drivers of five cards and a within-driver correlation of 0.2, the 20-of-30
   gate passed 11.2% of the time with no skill. Each card names one pre-registered driver (doc 13
   §6); no driver may hold more than 3 scored cards; gates are set for the worst case up to a
   correlation of 0.3.

---

## Phase 6 roadmap

### E6-1 Forward thesis-card journal (priority 1, a pilot; gate replaced in revision 5)

| Field | Detail |
|---|---|
| Question | When our thesis disagrees with the market's short-term numbers, is our forecast of the next reported operating figure better than every simple benchmark and every pre-declared average of them (revision 5)? |
| Design | 36 scored cards over about 12-15 months from at least 12 pre-registered drivers, at most 3 cards per driver. Each card records the price, its forecast of one reported operating quantity (revenue, segment revenue, margin, units or capex) for a named fiscal period ending within 12 months, the unit and the declared scale (revision 5: mean absolute four-quarter change over 12 quarters, with a floor; doc 14 §2), the five ledger A benchmarks (consensus, bias-adjusted consensus, guidance, historical extrapolation, statistical baseline; doc 13 §3) with their sources and capture times, missing ones recorded as missing, the reverse-DCF family (doc 13 §5), the variant sentence, kill criteria, catalysts and a probability. Hashed before any outcome. The agent writes the benchmarks and base rates; Brian writes his own views; the agent never fills in Brian's probabilities |
| Universe | Mid- and small-cap AI infrastructure suppliers first (doc 04 §3), at least a third outside technology as a control; Track A companies excluded until the due dates in principle 6 |
| Primary measure (the only pass/fail gate) | Revision 5 (doc 14 §3-§4): ledger A loss = absolute error divided by the card's declared scale. For each benchmark, the differential is averaged within each driver, then across drivers. Exact one-sided driver sign-flip test at 0.05. The benchmark set is the five rules, 18 pre-declared pairwise averages, the mean of available rules and "guidance, else consensus". A benchmark counts if it is present on at least half of the cards and 8 drivers. **Pass only if the test rejects against every counting benchmark.** Scaled squared loss is a pre-declared secondary score |
| Pass and its rates | No count threshold. Simulated false pass: 0 in 2,000 journals for every copy, average and mechanical blend in each of 10 worlds (heavy tails, strong driver correlation, high missingness, misdeclared scales, 36-96 cards). Power at 36 cards: 26% if the forecaster removes half of the error variance left by the best fixed blend (about 29% smaller typical error), 6.5% if it removes 30%. At 72 cards (24 drivers): 76% and 34% (doc 14 §6) |
| Revision 4/4.1 gate (withdrawn) | "At least 25 of 36 cards closer than the best benchmark chosen after the fact." The benchmark was chosen by total error and the forecast scored by wins, so a copy of consensus could pass (the review's 36-card example; doc 14 §1). Null pass rates in the revision 5 simulation: revision 4 up to 31%, revision 4.1 up to 1.6% (36-card worlds) |
| What a pass or fail means | A pass is evidence that our short-term operating forecasts beat every simple benchmark and every pre-declared average of them. It is not evidence of valuation skill (ledger B) or of investment returns (ledger C). A fail at 36 cards shows almost nothing: a large real edge fails about three times in four. Revision 5 default: run 36 cards as a learning record (score reported, no skill claim); decide before card 13 whether to extend to 72 cards for a real test (doc 14 §7) |
| Descriptive measures (no pass or fail) | Ledger B: where our long-run view sits in the reverse-DCF family and how later evidence moves it; ledger C: card return versus sector ETF; Brier and log score on stated events; win counts against each benchmark; the ex-post convex-combination guard (doc 14 §4); a hierarchical model with driver effects; abstentions; coverage of each benchmark |
| Revision 3 gate (withdrawn) | "At least 20 of 30 effective cards closer than the price-implied number". Against the constant reverse-DCF path, a forecaster that simply copied consensus passed 35.5% of the time in the synthetic test, and consensus plus its usual beat 50.2% (doc 13 §4) |
| Interim look and abandon | At 24 resolved cards (8 drivers of 3), stop if the driver-mean differential against any counting benchmark is zero or below (futility only; no early success claim). It stops 100% of copies and 92-100% of other no-skill forecasters, and a forecaster with the q = 0.5 edge 12% of the time; it costs under half a point of power. Stop at any time if cards average more than 10 hours each, or if fewer than 12 drivers can be filled with 3 cards each within 18 months |
| Cost | About 2-4 hours a week for 36 cards; about 4-8 for 72 in the same span; no money |
| Needs from Brian | His yes; time budget; 36 cards as a learning record or 72 as a test; absolute or squared primary loss (before the first card); agreement that the journal format may reuse Track A's hash chain in a separate file; agreement to the driver list |

### E6-2 Domain-expertise test (inside E6-1)

| Field | Detail |
|---|---|
| Question | Do Brian's technical judgements on adoption and value capture differ from consensus, and when they differ, are they right more often? |
| Design | For each technology card, record three things before writing the view: the consensus statement (from transcripts or coverage), the ledger A benchmark numbers, and Brian's technical call. Score only the calls that differ from consensus. At most 3 scored calls per driver (revision 4) |
| Measure | Revision 5 (doc 14 §8): a call differs when the forecast is more than 0.25 of the card's declared scale from consensus. On differing cards, the forecast's side of consensus is compared with each benchmark's side; exact one-sided sign test on the discordant pairs against each benchmark present on at least half the differing cards. Revision 4 scored against 50%, and copying history passed 11%, a blend 18% |
| Gate | **Descriptive below 20 differing calls from at least 7 drivers.** Then pass only if the sign test rejects against every counting benchmark at 0.05. Simulated null pass 0.4% at most; power 35% at the q = 0.5 edge on 60 cards. The test is not driver-clustered, a known gap; E6-2 stays descriptive unless E6-1 is extended |
| Abandon | Fewer than 5 differing calls in 12 months (the expertise does not produce variant views). This is a feasibility rule, not a skill test |
| Cost | Included in E6-1 |

### E6-3 Spin-off cohort (revision 2: demoted to descriptive, optional)

| Field | Detail |
|---|---|
| Why demoted | A one-year forward cohort cannot test the spin-off effect. With 15-40 US spin-offs and a 12-month relative-return standard deviation of 35-50%, the cohort mean has a standard error of 5.5-12.9%. A 5% false-pass threshold would sit at +9% to +21%, and the effect detectable with 80% power is 14-32%. The card-selected half versus the rest has a standard error of 11-26%. Detecting a 5% effect would need about 437 spin-offs. Revision 1's rule (cohort above +3%, or the picked half ahead by 5%) passed 52-66% of the time with no effect at all |
| What remains | Optional: list every 2027 US spin-off and write short cards for practice, recorded descriptively with no pass or fail claim |
| What a real test needs | A historical study of past spin-offs, which the brief does not authorise. It would need Brian's separate approval |
| Cost | About 1 hour a week if kept; no money |

### E6-4 Accounting-quality screen (tool inside E6-1)

Run free EDGAR accrual and restatement checks on every E6-1 candidate. Record whether the screen
changed a decision. Abandon if it flags more than 20% of candidates or changes no decision after
30 cards.

### E6-5 Agent-assisted maintenance (tool inside E6-1)

The agent updates each card's evidence list monthly with source links. Brian spot-checks 20% of the
items. Abandon if more than 10% of checked items are wrong, or checking takes longer than reading.

---

## Phase 7 roadmap

### E7-1 Options-as-information archive (priority 2)

| Field | Detail |
|---|---|
| Question | Can we collect usable free option data, and does the market's priced-in distribution (ATM implied volatility, implied move to the next event, 25-delta skew, changes over time) improve our stock judgements? |
| Stage 1: data audit (2 weeks) | From the Mac, test the free chain sources in doc 07 §2.1 on 20-30 names daily: coverage, bid/ask presence, staleness, computed IV versus the source's own. Pass if at least 20 names have usable two-expiry chains on at least 90% of days |
| Stage 2: archive (12 months) | Daily end-of-day snapshot for the E6-1 universe, hashed and stored like the Phase 5 ledger but entirely separate from it. Revision 4: only from a source whose terms allow storing the data for personal research (doc 07 §7; Cboe and Yahoo pages excluded). The separate E7-2 event archive runs for the whole of E7-2 (doc 07 §7.2) |
| Use | Each E6-1 card records the implied move and skew at writing; we test whether cards where our view disagreed with the option-implied distribution did better or worse |
| Abandon | Stage 1 fails (doc 07 §6 rules), or after 12 months the option fields never changed a card decision |
| Cost | A small script (a few hours to build, reviewed before it runs); minutes a day after that; no money |
| Needs from Brian | His yes to run a collector on his Mac; confirmation that it must stay off the GCP system |

### E7-2 Earnings move forecasts versus implied moves (gate replaced in revision 4; now optional and long)

| Field | Detail |
|---|---|
| Question | Three separate questions (revision 4): (1) does our forecast of the earnings-move size beat the raw implied move; (2) does it beat calibrated benchmarks that capture the general volatility premium; (3) does it carry company- or event-specific information those benchmarks lack? Only a pass on (3) is called forecasting skill |
| When it can start | Only after the E7-1 stage 1 audit passes, because the market's forecast and the archive come from compliant snapshots (doc 07 §7) |
| Design | 27-50 names (50 if the audit shows them usable; Track A names excluded until their due dates). Before each earnings date, record one number: our forecast standard deviation of the event-window log return. No trade. Event window, market's forecast, exclusions and forecast shape as in revision 3 (kept below) |
| Event window | From the last close before the announcement to the first close after it: close D to close D+1 for a report after the close on day D, close D-1 to close D for a report before the open on day D. Revision 5: the market's forecast comes from the day D-1 end-of-day record in both cases until an account test shows when ThetaData's quote was taken (doc 07 §7.2) |
| Market's forecast | From the snapshot at the window's starting close. E1 = first listed expiry on or after the window's end; E2 = next listed expiry at least 5 trading days after E1 and before the next earnings date. Each expiry's at-the-money implied volatility (sigma1, sigma2) is the average of the call and put implied volatility from mid quotes at the strike nearest the forward, with the forward from put-call parity at that strike; T1 and T2 are trading days to expiry divided by 252. Ordinary variance rate: sx2 = (sigma2^2 T2 - sigma1^2 T1) / (T2 - T1). Market's SD for the window: s_mkt = sqrt(sigma1^2 T1 - sx2 (T1 - 1/252)) |
| Exclusions | Fixed in advance and decided from market data before the outcome is known: a quote fails the audit filters (zero bid, ATM spread above 25% of mid, stale quote), sx2 <= 0, or s_mkt^2 <= sx2/252. Excluded events are counted and reported |
| Forecast shape | The same fixed shape for every forecast and benchmark: Student-t, 4 degrees of freedom, centred at zero, scaled to the stated SD. Normal shape as a secondary check |
| Benchmarks (pre-declared) | Raw implied move; fixed haircut (implied times the average realised-to-implied ratio of all earlier archive seasons); last season's ratio; rolling name-level haircuts shrunk toward the common ratio (k = 1, 4, 16 earlier seasons); blends of the implied move and the root-mean-square of the name's last 8 realised event moves, at implied weights 0, 0.25, 0.5, 0.75 and 1. Revision 4.1: also blends with the last 20, 40 and 80 moves (where a name has that much history; fewer if not) at the same weights |
| Question 1 (descriptive) | Per-season mean log-score difference against the raw implied move. Reported, not a gate: a fixed 0.8 haircut "beats" the raw implied move 66% of the time in the synthetic test when the true ratio is 0.8 |
| Question 2 (descriptive) | Against the best of the level benchmarks (raw, fixed, last season, in-season common ratio), chosen after the fact. Reported as a volatility-premium finding, not skill |
| Question 3: the skill gate | Each season, our forecast and every benchmark are rescaled by their own in-season best common factor (maximum likelihood on that season's events). This removes anything a common haircut, a rolling calibration or a season-wide volatility level could explain, so only the ranking of names and events within a season is compared. Benchmark: the best of the blend and name-haircut set, chosen after the fact over all scored seasons. Per season, d = mean log-score difference. Pass if the mean of d over the scored seasons is positive, one-sided t-test across seasons, p < 0.05 |
| Seasons | 2 burn-in seasons (forecasts recorded, benchmarks calibrated, nothing scored), then **16 scored seasons**; judged once, after season 18 (about 4.5 years). Futility stop after 8 scored seasons if the mean d is zero or below |
| False pass (synthetic, 10,000 runs each) | 0.0% for every forecaster without company- or event-specific information: raw implied, fixed haircuts 0.8/0.85/0.9 against truths 0.8-0.9, rolling and name-rolling haircuts, blends, Student-t(3) and normal moves, and a persistent season error (AR(1), 0.8). The rule is conservative because the benchmark is the best of eight (revision 4.1: twenty) chosen after the fact. Revision 4.1: a blend with a 40-move history passed this revision 4 set up to 15% with large name effects (name SD 0.3); against the extended set long-history blends up to 80 moves pass at most 0.0%, and a 160-move blend 2.0% (residual risk; about 40 years of reports). A forecaster that knew each season's volatility level in advance (oracle season) passes the level comparison 12% of the time but the skill gate 0%: a season level is not skill |
| Power (synthetic; tau = SD of the event-specific log-SD information, q = share of it we capture) | Revision 4.1 set (3,000 runs; revision 4 set in brackets): 27 names, tau 0.3, q 0.5 passes 42% [47%] at 12 seasons, 54% [59%] at 16, 65% [72%] at 20; tau 0.4, q 0.5: 78% [81%] at 16; tau 0.2, q 0.5: 25% [33%] at 16; 50 names, tau 0.3, q 0.5: 82% [86%] at 16; oracle name 30% [55%] at 16. Revision 4 figures (10,000 runs) for reference, 27 names: tau 0.3, q 0.5 passes 47% at 12 seasons, 60% at 16, 71% at 20; tau 0.4, q 0.5 passes 68% / 82% / 90%; tau 0.2, q 0.5 passes 25% / 33% / 40%. 50 names: tau 0.3, q 0.5 passes 74% at 12 seasons and 86% at 16. With Student-t(3) moves, tau 0.3, q 0.5 falls from 47% to 43% at 12 seasons. A forecaster that knew each name's persistent offset (oracle name) passes 42% at 12 seasons and is correctly classed as company-specific |
| What the numbers mean | Only large event-specific information is detectable in under five years. tau 0.3 means the true event SD differs from the calibrated implied one by about 30% in log terms for reasons the option market misses, and capturing half of that is a strong claim. A small edge cannot be confirmed by this experiment at any practical length |
| Revision 3 gate (withdrawn) | Raw comparison plus a premium check. Reproduced: with the true realised-to-implied ratio at 0.8, a fixed 0.8 haircut passed 62.7% of the time (review: 62.74%), a fixed 0.85 haircut 71.6% (70.88%), and with a true ratio of 0.9 a fixed 0.9 haircut 22.7% (22.18%) |
| Why it drops to optional | It now takes about 4.5 years and only detects a large edge (revision 4.1: about 54% power for the reference case at 16 seasons; about 18 seasons would restore 60%; we keep 16). It stays because it costs a few minutes per event once the archive exists, and it is the only test here of option-market information |
| Abandon | The E7-1 audit fails; no compliant data source (doc 07 §7); the 8-season futility stop; or no pass at season 18 |
| Track A | No forecasts on Broadcom, Microsoft, Alphabet, Amazon or Meta before the principle 6 due dates |

### E7-3 Instrument-choice record (inside E6-1)

For every card with a dated catalyst, record the instrument the doc 08 rules would choose and the
three option numbers (breakeven, latest catalyst date, our forecast move). Score hypothetical
instrument outcomes from the archive. Abandon if fewer than 5 cards in 12 months have a dated
catalyst inside a tradable expiry.

### E7-4 Desk study: published put-write indexes (optional)

Using published Cboe index histories (PUT and others) from the Mac, measure drawdowns, recovery
times and the volatility premium by decade, to settle whether a sized short-volatility allocation
is worth Brian's consideration. Desk study only; no parameter search. Do only if Brian says he
might want such an allocation.

### Theory only (no experiment planned)

Dispersion and correlation trading, delta-hedged relative value, volatility surface arbitrage,
calendar trades on single names: they need institutional data and execution. They are kept as
concepts because they explain where option prices come from (doc 06).

---

## Sequence and decision points (revision 5)

Revision 1 said "within about 12-18 months"; revision 2 put E7-2 at 12-15 months; revision 3 at
about three years. Revision 4: E6-1 needs 36 cards from 12 drivers, written over about 12-15
months, each resolving at the next report of the forecast quantity (within 12 months); E7-2 is
judged after 18 seasons. Assuming a start in January 2027:

| When | Step | Decision |
|---|---|---|
| Brian's yes | E7-1 stage 1 audit from the Mac with a compliant source; driver list agreed; first E6-1 cards (no Track A names) | — |
| +2 weeks | E7-1 audit result | Continue the archives and start E7-2 burn-in, or stop the options line |
| +3 months | 9-12 cards | Check time cost; adjust the card format once |
| About +12 to +15 months | All 36 cards written | Check that 12 drivers were filled |
| About +16 to +20 months | E6-1 interim at two thirds of the planned cards (24 of 36; 48 of 72 if extended) | Futility only (revision 5.4: one rule, `interim_cards`, in code and documents) |
| Before card 13 | Extend E6-1 to 72 cards or keep 36 as a learning record | Brian's choice, declared before card 13 is written |
| About +24 to +27 months (early 2029) | E6-1 final at 36 cards (or a progress report of the 72-card journal, whose interim is at 48) | Learning record: report the score, no skill claim. If extended, the final 72-card score comes about a year later, at the same pace of 4-8 hours a week (around 2030 at 2-4 hours a week) |
| About +30 months (mid 2029) | E7-2 futility check after 8 scored seasons | Stop the event-forecast line if the mean d is zero or below |
| About +54 months (mid 2031) | E7-2 gate after 16 scored seasons | Keep or stop the event-forecast line |

No experiment here moves money. If one succeeds, the next step is a written proposal, not a trade.

> Revision 5.4 (2026-12-30): E6-1's sign-flip test assumes the card differences are symmetric about
> their mean; under skewed losses it can pass a no-edge forecaster far above 5%. It is now
> descriptive. A bounded test with a level guaranteed under driver independence needs about 200 or
> more cards for useful power, and at 36 cards no valid test reaches more than about 18% power in the
> reviewer's world. 36 cards stay a learning journal; no threshold changed. See doc 14 §12.

---

## Addendum: AI-assisted research (Part 2, 2026-12-29)

Proposed in `ai/09_ROADMAP_CHANGES.md`; none starts without Brian's yes, and the gates above do not
change.

- **E6-6 Cheap model benchmark (new, offline).** Experiments X1, X2, X4, X5, X6 of
  `ai/07_BENCHMARK_EVALUATION_DESIGN.md` on past filings and news: about $12 of batch API calls and
  about 6 hours of Brian's time, once. Revision 5: X1, X2 and X6 first, as packages in
  `experiments/ai/`. Revision 5.1 (2026-12-30), as implemented: about $14.4 of tokens typical,
  $21.4 at the upper bound (batch for Anthropic only), about $19-24 of cash over four months, each
  under $10 at the upper bound; Brian about 13.5-15.5 hours (`EXECUTION_CHECKLIST_REV5_1.md`,
  superseding revision 5's three-month, $20 schedule). Revision 5.2 (2026-12-30): month 1 is X1 only
  (about $2.04 typical, $2.34 at the upper bound; totals unchanged), after the free build and
  Brian's labels; at about 48 companies X1 is a screening stage that can drop a model tier but not
  adopt one at a 0.98 floor (`EXECUTION_CHECKLIST_REV5_2.md`, `CORRECTIONS_2026-12-30_REV5_2.md`). Revision 5.3 (2026-12-30): output caps sized for the
  models' thinking, cut-off answers shown and resent rather than scored; restated at about $18.4
  typical, $32.5 at the upper bound and $39.6 cash over five months, each under $10 at the upper
  bound; month 1 about $2.46 typical, $4.34 at most, after Brian's build and labelling on his Mac;
  guidance revisions screening only at X1's size; month 1 to 4 results provisional until the month 5
  Opus reference (`EXECUTION_CHECKLIST_REV5_3.md`, `CORRECTIONS_2026-12-30_REV5_3.md`). Revision 5.4 (2026-12-30): a small X1 pilot comes first (14 companies, about $1.23 typical, $3.33 at most, 2-3 days, 2.5-3 hours of Brian's time; exploratory, no pass or fail, kept apart from the confirmatory sample; `experiments/ai/x1_pilot/PILOT.md`); the five-month plan follows only if the pilot says it is worth it, with upper bounds restated at $38.1 ($45.6 cash) for every permitted resend; scoring, ledger and replay fixes in `CORRECTIONS_2026-12-30_REV5_4.md` and `EXECUTION_CHECKLIST_REV5_4.md`. Decides which tasks need expensive models. Needs an API key
  and a monthly cap (suggested $10). Excludes the Track A names until 2027-02-28.
- **E6-1 AI arms (X3).** A1 and A2 forecasts sealed before Brian's H1; H2 after; 30% of cards drawn
  at random for full review; cards tagged familiar, partly familiar or unfamiliar, with up to a third
  from unfamiliar industry groups. Scored separately. Revision 5: E6-1's gate is the doc 14 rule; the AI arms are compared against independently resolved outcomes as in `ai/03_HUMAN_AI_FRAMEWORK.md`, with a time-matched second review without AI.
- **E6-5 rewritten** as design D1 of `ai/04_AGENT_ARCHITECTURE.md`: L0 must-pass rules, L2 triage
  and extraction, L3 escalation, L4 monthly deep dives, canaries for missed critical events, a cost
  log and a monthly cap.
- **Not pursued:** multi-agent debate and daily per-stock agent designs ($150-300 a month, no
  evidence).
- **Forward-only rule:** historical AI accuracy is labelled contaminated and is not evidence.

