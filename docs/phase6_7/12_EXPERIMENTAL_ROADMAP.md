# 12 Prioritised Phase 6 and Phase 7 experimental roadmaps

Phase 6/7 research round, revision 1, 2026-12-29. Nothing here has been started. Every experiment
is forward-only and trades nothing. Each one that collects data or writes a journal entry needs
Brian's explicit yes before it starts, as with earlier collectors.

**Design principles.**
1. Measure before money. Each experiment scores forecasts or decisions; none places orders.
2. Write the stopping rule first. Every experiment states the sample at which it is judged and
   what result ends it.
3. Separate from existing records. New journals and archives are new files; Track A Cases 02 and
   03, D-0, H-E2 and the Phase 5 shadow records are not touched.
4. Free data only, collected from Brian's Mac where cloud access is blocked.
5. Keep cost in view: each experiment lists its expected time per week.

---

## Phase 6 roadmap

### E6-1 Forward thesis-card journal (priority 1)

| Field | Detail |
|---|---|
| Question | Do our written theses, using the doc 03 and doc 05 framework, predict 12-month outcomes better than the price-implied path and a sector ETF? |
| Design | Up to 30 cards over 12 months, 2-3 a month. Each card records the price, the reverse-DCF implied growth, consensus estimates where free, our scenario distribution, the variant sentence, kill criteria and catalysts, and a probability. Hashed before any outcome. Agent writes the base rates and price-implied numbers; Brian writes his own views. The agent never fills in Brian's probabilities |
| Universe | Mid- and small-cap AI infrastructure suppliers first (doc 04 §3), at least a third outside technology as a control |
| Scoring | Brier and log score on stated events; variant accuracy (was our number closer to the outcome than the price-implied number?); card return versus sector ETF; abstention record |
| Sample and duration | 30 cards; first look at 12 months after the tenth card; final at 12 months after the thirtieth |
| Success | Variant numbers closer than price-implied on at least 60% of cards with a stated variant, *and* positive mean card return versus sector ETF |
| Abandon | Below 50% closer after 20 resolved cards, or cards take more than 10 hours each on average |
| Cost | About 2-4 hours a week; no money |
| Needs from Brian | His yes; time budget; agreement that the journal format may reuse Track A's hash chain in a separate file |

### E6-2 Domain-expertise test (inside E6-1)

| Field | Detail |
|---|---|
| Question | Do Brian's technical judgements on adoption and value capture differ from consensus, and when they differ, are they right more often? |
| Design | For each technology card, record three things before writing the view: the consensus statement (from transcripts or coverage), the price-implied path, and Brian's technical call. Score only the calls that differ from consensus |
| Success | At least 8 differing calls in 12 months, with at least 65% correct |
| Abandon | Fewer than 5 differing calls in 12 months (the expertise does not produce variant views), or under 50% correct |
| Cost | Included in E6-1 |

### E6-3 Forward spin-off cohort (priority 3)

| Field | Detail |
|---|---|
| Question | Do US spin-offs completed in 2027 outperform their sector ETFs over 12 months, and do our cards pick the better half? |
| Design | Every US spin-off above a size floor in 2027 enters the cohort mechanically. A short card (1-2 hours) within 30 days of the first trade records a buy/abstain judgement |
| Scoring | Cohort mean return versus sector ETF; card-selected half versus the rest |
| Success | Cohort ahead of its ETFs by more than 3% on average, or selected half ahead of the rest by more than 5% |
| Abandon | Both negative after the first cohort; or two cohorts with neither threshold met |
| Cost | About 1 hour a week averaged; no money |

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

### E7-2 Earnings move forecasts versus implied moves (inside E7-1)

| Field | Detail |
|---|---|
| Question | Can we forecast the size of the earnings move better than the option market? |
| Design | Before each earnings date for E6-1 names, record our forecast of the absolute move and the implied move from the archive. No trade |
| Scoring | Log score of our move distribution versus the implied distribution; the share of events where a straddle priced at the implied move with a 5% half-spread would have made money given our call |
| Success | Better log score on at least 40 events, and the hypothetical straddle record positive after costs |
| Abandon | No log-score gain after 40 events (the expected outcome, given doc 06) |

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

## Sequence and decision points

| When | Step | Decision |
|---|---|---|
| Brian's yes | E7-1 stage 1 data audit from the Mac; first five E6-1 cards; E6-3 cohort list starts | — |
| +2 weeks | E7-1 audit result | Continue the archive or stop the options-information line |
| +3 months | 8-10 cards, a few earnings events | Check time cost against the budget; adjust the card format once |
| +12 months after the tenth card | First scored look | Continue, narrow to the best area, or stop |
| End of 2028 | Final E6-1 score, first E6-3 cohort | Decide whether any direction earns a money experiment (which would need new authorisation) |

No experiment here moves money. If one succeeds, the next step is a written proposal, not a trade.
