# 12 Prioritised Phase 6 and Phase 7 experimental roadmaps

Phase 6/7 research round, revision 3, 2026-12-29. Nothing here has been started. Every experiment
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
7. **Count effective forecasts, not cards.** Cards that share a driver and resolve in the same
   month count as one effective forecast, as in the Track A protocol (one effective forecast per
   cluster per resolution month). Gates below are stated in effective cards.

---

## Phase 6 roadmap

### E6-1 Forward thesis-card journal (priority 1, a pilot)

| Field | Detail |
|---|---|
| Question | Do our written theses, using the doc 03 and doc 05 framework, predict 12-month outcomes better than the price-implied path? |
| Design | Up to 30 effective cards over about 12 months, 2-3 a month. Each card records the price, the reverse-DCF implied growth, consensus estimates where free, our scenario distribution, the variant sentence, kill criteria and catalysts, and a probability. Hashed before any outcome. Agent writes the base rates and price-implied numbers; Brian writes his own views. The agent never fills in Brian's probabilities |
| Universe | Mid- and small-cap AI infrastructure suppliers first (doc 04 §3), at least a third outside technology as a control; Track A companies excluded until the due dates in principle 6 |
| Primary measure (the only pass/fail gate) | Variant accuracy: on each effective card with a stated variant, was our number closer to the outcome than the price-implied number? |
| Pass | At least 20 of 30 effective cards closer (exact one-sided binomial p < 0.05). False pass with no skill (true rate 50%): 4.9%. Power: 29% if the true rate is 60%, 51% at 65%, 73% at 70%, 89% at 75%, 97% at 80%. The smallest true rate detected with 80% power is about 72% |
| What a pass or fail means | A pass is evidence of a large skill. A fail does *not* show there is no skill: a real 60% hit rate fails 71% of the time. This is a pilot that can find a big effect or the absence of one, not prove a small one |
| Descriptive measures (no pass or fail) | Brier and log score on stated events; card return versus sector ETF (at 30 cards the detectable effect is about 0.45 standard deviations of card-level relative return); abstention record |
| Revision 1 gate (withdrawn) | "At least 60% closer and positive mean return versus the ETF": 18 of 30 passes 18% of the time with no skill |
| Interim look and abandon | At 20 resolved effective cards, stop if 9 or fewer were closer (wrongly stops a real 60% hit rate 12.8% of the time, a real 70% rate 1.7%); or stop at any time if cards average more than 10 hours each. No early success claim at the interim |
| Cost | About 2-4 hours a week; no money |
| Needs from Brian | His yes; time budget; agreement that the journal format may reuse Track A's hash chain in a separate file |

### E6-2 Domain-expertise test (inside E6-1)

| Field | Detail |
|---|---|
| Question | Do Brian's technical judgements on adoption and value capture differ from consensus, and when they differ, are they right more often? |
| Design | For each technology card, record three things before writing the view: the consensus statement (from transcripts or coverage), the price-implied path, and Brian's technical call. Score only the calls that differ from consensus |
| Measure | Share of differing calls that are correct, scored against 50% |
| Gate | **Descriptive below 20 differing calls.** With 8 calls, revision 1's 65% mark (6 of 8) passes 14% of the time by luck; a 5% gate would need 7 of 8 (false pass 3.5%) and has little power. If 20 differing calls accumulate, pass at 15 or more correct (false pass 2.1%; power 42% at a true 70%, 80% at 80%) |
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
| Stage 2: archive (12 months) | Daily end-of-day snapshot for the E6-1 universe, hashed and stored like the Phase 5 ledger but entirely separate from it |
| Use | Each E6-1 card records the implied move and skew at writing; we test whether cards where our view disagreed with the option-implied distribution did better or worse |
| Abandon | Stage 1 fails (doc 07 §6 rules), or after 12 months the option fields never changed a card decision |
| Cost | A small script (a few hours to build, reviewed before it runs); minutes a day after that; no money |
| Needs from Brian | His yes to run a collector on his Mac; confirmation that it must stay off the GCP system |

### E7-2 Earnings move forecasts versus implied moves (third priority; gate redesigned in revision 3)

| Field | Detail |
|---|---|
| Question | Can we forecast the size of the earnings move better than the option market? |
| When it can start | Only after the E7-1 stage 1 data audit passes, because the market's forecast is built from E7-1 snapshots. A yes to "start all three" starts E6-1 and the E7-1 audit at once; E7-2 begins with the first earnings season after the audit passes |
| Design | About 25-30 E6-1 and E7-1 names (Track A names excluded until their due dates). Before each earnings date, record one number: our forecast standard deviation of the event-window log return. No trade |
| Event window | From the last close before the announcement to the first close after it: close D to close D+1 for a report after the close on day D, close D-1 to close D for a report before the open on day D |
| Market's forecast | From the E7-1 snapshot at the window's starting close. E1 = first listed expiry on or after the window's end; E2 = next listed expiry at least 5 trading days after E1 and before the next earnings date. Each expiry's at-the-money implied volatility (sigma1, sigma2) is the average of the call and put implied volatility from mid quotes at the strike nearest the forward, with the forward from put-call parity at that strike; T1 and T2 are trading days to expiry divided by 252. Ordinary (no-event) variance rate: sx2 = (sigma2^2 T2 - sigma1^2 T1) / (T2 - T1). Market's standard deviation for the window: s_mkt = sqrt(sigma1^2 T1 - sx2 (T1 - 1/252)) |
| Exclusions | Fixed in advance and decided from market data before the outcome is known, whatever our forecast: a quote fails the E7-1 audit filters (zero bid, ATM spread above 25% of mid, stale quote), sx2 <= 0, or s_mkt^2 <= sx2/252 (no event premium visible). Excluded events are counted and reported |
| Forecast shape | The same fixed shape for both forecasts: a Student-t with 4 degrees of freedom, centred at zero (direction is not forecast) and scaled to the stated standard deviation. Because the shape is shared, the score compares only the two sizes. A normal shape is reported as a secondary check |
| Primary measure | Per event, d = log density of our forecast at the realised window return minus that of the market's. Per season (calendar quarter of the announcement), the average of d |
| Gate (revision 3) | Judged once, at 12 seasons with at least 20 events each (about three years): pass if the mean of the 12 season averages is positive, one-sided t-test across seasons (11 degrees of freedom), p < 0.05. The false-pass rate stays at about 5% whatever the shared-season correlation, provided seasons are independent of each other (simulated 4.9-5.2% at correlations 0 to 0.20). The estimand is the average over this fixed set of names, so a name that is persistently easier to forecast counts as part of the result, not as noise |
| Power | Detectable effect with 80% power, in standard deviations of the per-event difference, with 27 events a season: 0.15 / 0.22 / 0.28 / 0.37 at a shared-season correlation of 0 / 0.05 / 0.10 / 0.20. A true 0.28 SD effect passes 100% / 93% / 80% / 60% of the time. The correlations are assumptions, not measurements; the season-to-season spread in our own data estimates it |
| Premium check | Implied moves carry a variance premium, so shrinking the implied move can score better without any knowledge. A pass counts as skill only if our mean season difference is also positive against a premium-adjusted market forecast: s_mkt times the root-mean-square ratio of realised to implied moves over all earlier seasons in our archive (from season 3; seasons 1-2 use s_mkt unchanged). Otherwise it is recorded as a premium finding, not as forecasting skill |
| Why revision 2's gate was wrong | It clustered by company over 80 events (about three seasons). With a shared-season shock and no skill it passed 5.0% / 13.9% / 20.1% / 27.5% of the time at correlations 0 / 0.05 / 0.10 / 0.20 (27 companies, 3 seasons). Its "0.28 SD at 80 events" assumed independent events and was optimistic |
| Looks | After 4 seasons: descriptive summary only, no pass or fail. After 8 seasons: futility stop if the mean of season averages is zero or below (a 1.5% chance of stopping wrongly when the true effect equals the 12-season detectable effect; a futility stop cannot raise the false-pass rate). After 12 seasons: the gate |
| Why it still ranks third | It is the cheapest direct test of whether we know anything about move size, and it reuses E7-1's snapshots at a few minutes per event. Revision 2 said it ranked third because "it has the most statistical power of the forward tests"; that is withdrawn. Its answer now comes about a year after E6-1's |
| Descriptive | The share of events where a straddle priced at the implied move with a 5% half-spread would have made money given our call |
| Abandon | The E7-1 audit fails; the 8-season futility stop; or no pass at 12 seasons. No gain is the expected outcome, given doc 06 |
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

## Sequence and decision points (timing corrected in revisions 2 and 3)

Revision 1's memo and reply said the experiments would show a result "within about 12-18 months".
That was wrong for E6-1: cards are written over about 12 months and each resolves 12 months after
it is written, so the last card resolves about 24 months after the start. Revision 2 put E7-2's
answer at 12-15 months; revision 3 moves it to about three years (12 earnings seasons). "Start all
three" starts E6-1 and the E7-1 audit together; E7-2 waits for the audit to pass. Assuming a start
in January 2027:

| When | Step | Decision |
|---|---|---|
| Brian's yes | E7-1 stage 1 data audit from the Mac; first five E6-1 cards (no Track A names) | — |
| +2 weeks | E7-1 audit result | Continue the archive and start E7-2 with the next earnings season, or stop the options-information line |
| +3 months | 8-10 cards, a few earnings events | Check time cost against the budget; adjust the card format once |
| About +13 to +15 months | E7-2 descriptive summary after 4 seasons | None (no pass or fail) |
| About +15 months (spring 2028) | E6-1 first scored look, 12 months after the tenth card | Continue, narrow to the best area, or stop |
| About +16 to +20 months | E6-1 interim at 20 resolved effective cards | Futility check only |
| About +24 to +26 months (end of 2028) | E6-1 final score at 30 effective cards | Decide whether any direction earns a money experiment (which would need new authorisation) |
| About +25 to +27 months | E7-2 futility check at 8 seasons | Stop the event-forecast line if the mean is zero or below |
| About +37 to +39 months (early 2030) | E7-2 gate at 12 seasons | Keep or stop the event-forecast line |

No experiment here moves money. If one succeeds, the next step is a written proposal, not a trade.
