# Decision memo: Phase 6 and Phase 7, 2026-12-29

Research round on security selection (Phase 6) and options (Phase 7). Desk research, small
calculations and source checks only; nothing traded, no paid data, no historical strategy search.

**Revision 2 (2026-12-29, after review).** Corrects the fair put price, the worst-month figure, the
instrument-choice claims, the experiment gates and the timing; adds a Track A contamination rule
and re-checks the sources. What changed and why is in CORRECTIONS_2026-12-29.md. The five
directions keep their members (two swap places and one is reworded); the third experiment changes
from the spin-off cohort to earnings move forecasts.

**Revision 3 (2026-12-29, second review).** E7-2's pass mark is redesigned: its revision 2 test
passed a no-skill forecaster up to 27% of the time if events in one earnings season share a shock,
so it is now judged across 12 seasons (about three years), and the market forecast it is scored
against is defined exactly. The instrument sentence in direction 4 is corrected, and the put
seller's win rate now matches its fair-price case. The five directions and the three experiments
are unchanged; E7-2 stays third but for a different reason, and its answer comes later. Details:
CORRECTIONS_2026-12-29_REV3.md.

**Revision 4 (2026-12-29, third review).** Four findings, all reproduced before any change:
(1) E6-1 compared a 12-month forecast with one path from a ten-year reverse DCF, which a price
cannot pin down, so it is now scored against consensus, guidance and simple baselines (new doc 13);
(2) E7-2's gate passed a plain volatility haircut 63% of the time, so the new gate only calls
company- or event-specific information skill, and it now needs 16 scored seasons; (3) cards that
share a driver stay correlated across months, so E6-1 caps cards per driver and passes at 25 of
36; (4) with whole option contracts, the call that wins on paper cannot be bought below about
$50k with a 1% tail budget, and the data sources are limited to ones whose terms allow storage.
Direction 4 is weakened and E7-2 drops to optional. Details and a before-and-after table:
CORRECTIONS_2026-12-29_REV4.md. Revision 3's memo is kept in `superseded/`.

**Revision 4.1 (2026-12-29, review of revision 4).** Two gaps in the benchmark sets, both
reproduced before any change: (1) a fixed average of two public benchmarks passed E6-1 up to
about 10% of the time, so pre-declared averages are now benchmarks; mechanical averages now pass
below 0.1%, but a forecaster needs much more private information to pass, and **E6-1 now detects
only a very large edge**; (2) a blend with a 40-move price history passed E7-2's skill gate up to
about 15% of the time with large name effects, so blends with 20-, 40- and 80-move histories are
now benchmarks; power at 16 seasons falls from 59% to 54%. The hourly value of time now
matches the AI documents ($25, with $50 as a sensitivity) and the decision list is renumbered.
Details: CORRECTIONS_2026-12-29_REV4_1.md. Revision 4's memo is kept in `superseded/`.

**Revision 5 (2026-12-29, review of revision 4.1).** All findings reproduced first. (1) **E6-1's
25-of-36 gate is withdrawn**: it picked the benchmark by total error and scored by wins, so a copy
of consensus could pass, under revision 4 and, with a different journal, under 4.1. The new rule
(doc 14) scores scaled absolute error by driver and must beat every eligible benchmark; no
mechanical forecaster passed in any simulated world. (2) The cost is power: **at 36 cards a large
edge passes about one time in four**, so E6-1 at 36 cards is a learning record; 72 cards would test
a large edge (76% power). (3) E6-2 is now scored against the benchmarks' own calls, not against 50%.
(4) Options: the per-year loss from whole contracts is recomputed per expiry (0.19-0.36% a year,
same conclusion); Alpaca and ThetaData limits are restated with what needs an account test; E7-2
uses the day-before snapshot and stays optional. (5) The AI documents are corrected separately
(`ai/DECISION_MEMO_AI_2026-12-29.md`). Details: CORRECTIONS_2026-12-29_REV5.md. Revision 4.1's memo
is kept in `superseded/`.

**Revisions 5.1 and 5.2 (2026-12-30, AI experiment packages only).** Phase 6 and 7 conclusions are
unchanged. Revision 5.1 made X1, X2 and X6 runnable end to end against stubbed providers and
restated their cost as implemented (CORRECTIONS_2026-12-29_REV5_1.md). Revision 5.2 fixes seven
faults that a walk through Brian's own steps found, and four more in X6
(CORRECTIONS_2026-12-30_REV5_2.md). The one that changes a decision: X1 at about 48 companies can
drop a model tier but cannot show a 0.98 floor, so it is a screening stage unless Brian sets floors
it can show before the lock. Month 1 is X1 only, about $2.04 typical. No provider has been called.
Revision 5's memo is kept as `superseded/DECISION_MEMO_2026-12-29_rev5.md` and revision 5.1's as
`superseded/DECISION_MEMO_2026-12-29_rev5_1.md`.

**Revision 5.3 (2026-12-30, AI experiment packages only).** A check before the X1 lock found four
gaps (CORRECTIONS_2026-12-30_REV5_3.md): answers cut off by the output cap, which also covers the
models' thinking, would have scored as model failures; "fails" meant one thing in the protocol and
another in the code; guidance_revision could never pass on X1; and the decision did not say what a
yes commits Brian to. Caps are now sized for thinking, a cut-off answer is shown and never scored,
and only those items can be resent, at a capped count. The protocol's rule (point estimate on the
wrong side fails) now holds everywhere. guidance_revision is screening only at X1's size; its 2%
ceiling is unchanged. Costs restated: five months instead of four, month 1 about $2.46 typical,
$4.34 at the upper bound, $5 cash; totals $18.39 typical, $32.49 upper, $39.57 cash. Month 1 to 4
verdicts are provisional until the month 5 Opus reference. No provider has been called. Revision
5.2's memo is kept as `superseded/DECISION_MEMO_2026-12-29_rev5_2.md`.

**Revision 5.4 (2026-12-30).** An independent review of revision 5.3 was reproduced; every finding
held (`CORRECTIONS_2026-12-30_REV5_4.md`). X1 scoring now checks unit dimension, fiscal period and
quotes, and a missing population or a going-concern field without positives cannot pass. The
spending ledger is locked across processes and upper bounds count every permitted resend (five
months $18.39 typical, $38.07 at most, $45.64 cash). E6-1's sign-flip test assumes symmetric card
differences and can pass a no-edge forecaster far above 5% under skewed losses; it is now
descriptive. Tests with a guaranteed level need about 200+ cards, and at 36 cards no valid test
can reach useful power, so 36 cards stay a learning journal; no threshold changed (doc 14 §12). A
small X1 pilot now comes before the five-month plan: 14 companies, about $1.23 typical and $3.33 at
most, 2-3 days, exploratory only (`../../experiments/ai/x1_pilot/PILOT.md`,
`EXECUTION_CHECKLIST_REV5_4.md`). Revision 5.3's memo is kept as
`superseded/DECISION_MEMO_2026-12-29_rev5_3.md`.

## Bottom line

We found no strategy that earns money today. We found cheap forward experiments that can show
whether Brian's research produces better short-term operating forecasts than the market's simple
benchmarks, if the effect is large. The thesis journal's final score comes about 24-27 months after
the start (early 2029). Revision 4: it is a test of business forecasts against consensus and
guidance, not of valuation or of returns, which 36 cards cannot test. Earnings move forecasts are
now judged after 16 scored seasons, about 4.5 years (mid 2031), and only large event-specific
information is detectable. Revision 5: the journal must beat every simple benchmark and
every pre-declared average of them on scaled error. At 36 cards it passes a forecaster with a large
edge (half of the error variance the best fixed blend leaves) only about 26% of the time, so it is a
learning record with the score reported; 72 cards would make it a test of that edge (76%). If the experiments
show nothing, the supported conclusion is to keep money in index funds and treat selection research
as learning.

Options are most useful to us as **information** (what the market already expects) and, rarely, as
a cheaper way to express a dated view. Options as an **income source** (covered calls, the wheel,
put selling) sell crash insurance at a modest premium and should not be pursued.

## The five most promising directions

1. **Expectations-first single-company research in the AI infrastructure supply chain (P6-A).**
   Start from what the price implies (the reverse-DCF family for the long run, consensus and
   guidance for the next year; revision 4), map the value chain and competitor
   shares, and only then form a view. Brian's networking background matters most at the
   value-capture step, which is where Case 01 went wrong. Evidence: weak (level 1). Doc 02, 03, 04.
2. **Options as information for stock research (P7, E7-1).** Implied moves, implied volatility and
   skew show the market's distribution around a stock. Recording them on each thesis card costs
   nothing but data collection. Evidence: academic level 2 for skew and implied-volatility signals,
   probably weakened since publication. Doc 06, 07, 08.
3. **A thesis lifecycle with falsifiable cards (P4.5 integrated, doc 05).** Hashed cards with
   variant views, kill criteria, catalysts and probabilities, updated by stated likelihood ratios
   and scored by calibration. This is the measuring instrument for directions 1, 2 and 4.
4. **An instrument-choice rule for dated catalysts (doc 08).** In our model, with options at the
   model's own fair price, a call was the best instrument only when there was a view (15 of 18 view
   cells; in the other 3 the catalyst could not land before a 6-month expiry and the ETF was best); with no view the
   sector ETF was best in every cell at fair or rich prices, although a call still beat the single
   stock in 3 of 6 no-view cells, with 1-2 year expiries, because a small option position limits
   the loss; at 20% or more above fair no call beat the stock. Options priced below fair won even with no view, but that is a
   volatility bet we cannot identify in advance. This turns options into a narrow, rule-bound tool
   rather than leverage. (Revision 1 said "with no view the ETF always won"; that was false.)
   **Revision 4:** these are continuous-allocation results. With whole contracts and a 1% tail
   budget, none of the 45 option-winning cells can be executed at $5k-$25k, 4 at $50k and 15 at
   $100k; the account holds the stock or the ETF instead. The rule matters in practice only from
   about $50k-$100k or with a larger per-position risk budget (doc 08 §3.5).
5. **Spin-offs and other non-economic selling (P6-B).** A real historical effect where small size
   helps; recent evidence is weaker. A one-year forward cohort cannot test it (a 5% effect needs
   about 437 spin-offs); a test would need a historical study, which needs separate approval.
   Evidence: level 1-2.

## The three experiments to start first

1. **E6-1 with E6-2: forward thesis-card journal (36 cards from at least 12 drivers, at most 3
   per driver, over about 12-15 months).** Scores whether our forecast of the next reported
   operating figure beats each of consensus, bias-adjusted consensus, guidance, historical
   extrapolation, a statistical baseline and pre-declared averages of them. Revision 5 rule
   (doc 14): absolute error divided by a scale declared on the card, averaged by driver, exact
   sign-flip test, pass only against every benchmark present on at least half the cards. Simulated
   false pass 0 for every copy and mechanical blend; power 26% at 36 cards and 76% at 72 for a
   forecaster that removes half of the error the best fixed blend leaves. Default: 36 cards as a
   learning record, with the choice to extend to 72 made before card 13. Valuation views and card
   returns are recorded but not scored. E6-2 compares the side of consensus we take with each
   benchmark's side and is descriptive below 20 differing calls. About 2-4 hours a week (4-8 for 72
   cards in the same span).
2. **E7-1: options-information archive.** Two-week data audit from the Mac with a source whose
   terms allow storage (not Cboe's or Yahoo's pages), then daily snapshots for the card universe
   for 12 months, plus a separate small event archive kept for the whole of E7-2.
3. **E7-2 (revision 4: optional, long): earnings move forecasts versus implied moves.** Three
   separate questions: beating the raw implied move, beating calibrated haircuts (a volatility
   premium finding), and adding company- or event-specific information (the only skill gate).
   Every mechanical haircut passes the skill gate 0% of the time in the synthetic tests, and
   blends with up to 80 earlier moves at most 0.0% (revision 4.1; a 40-move blend passed
   revision 4's set up to 15%). Judged after 2 burn-in and 16 scored seasons (about 4.5
   years); revision 5 confirms mechanical forecasters pass at most 1.6% after the futility stop,
   and the market's forecast comes from the day-before snapshot (doc 07 §7.2); with 27 names it detects large event-specific information about 54% of the time
   (revision 4: 59%), with 50 names 82% (86%). Kept because it costs
   minutes per event once the archive exists.

E6-3, the 2027 spin-off cohort, is demoted to an optional descriptive record: revision 1's rule
would have passed 52-66% of the time with no effect. Each experiment has a written stopping rule
with its false-pass rate and power (doc 12). None needs money.

**Track A rule.** Until Brian submits his Track A forecasts (Case 03 by 2027-01-25, Case 02 by
2027-02-28), no agent-written base rate, number or view on Broadcom's AI revenue or guidance or the
2027 capex of Microsoft, Alphabet, Amazon or Meta reaches him from these experiments: no E6-1 or
E7-2 entries on those five companies, capex-dependent cards use only his own or a public consensus
figure he picks, and the sealed agent forecasts stay sealed (doc 12 principle 6).

## What we recommend not pursuing

- Option income strategies (covered calls, wheel, cash-secured puts) as a return source. In our
  model a monthly at-the-money put seller at the fair price wins about 72% of months (74% when
  implied volatility is 18%), but its worst 1% of months
  average −17% (the index: −19%; the index held at the same exposure: −8.5%). At the model's own
  fair put price its median growth is 4.3% a year, below the index (5.7%) and below the index held
  at the same exposure (5.2%); it needs implied volatility about 0.7-1 point above fair to catch up
  (doc 06 §3.5). That premium is pay for crash risk. Revision 1 said it "roughly matches the
  index" at fair pricing; that used an overpriced "fair" and was wrong.
- Protective puts and tail hedges: holding less stock gives the same protection more cheaply.
- Buying options before earnings, index-inclusion trades and large-cap earnings surprises:
  heavily competed, documented retail losses, or decayed effects (Greenwood and Sammon 2025).
- Dispersion and volatility arbitrage: theory only.

## Key reasoning and numbers

- **Growth is not return.** At 40 times free cash flow and a 9% discount rate a company needs about
  15% annual growth for ten years just to earn the discount rate; few companies of a given size
  manage 20% real growth for five years (about 5%, Base Rate Book). Cisco grew its earnings and
  took 25 years to regain its 2000 price.
- **Correct direction is not enough for an option.** In our model, with the thesis right and the
  stock up, an at-the-money call still lost money 23-34% of the time, and an out-of-the-money call
  35-62%. Timing and implied volatility decide it.
- **Costs dominate small option trades.** A straddle with a 5% half-spread needs the realised move
  to exceed the implied move by about 10.5% just to break even.
- **Time is the binding cost below about $100k.** At an assumed $25 an hour (our assumption, the
  same rate as the AI documents; Brian has not given one), a 10-hour thesis costs about $250, or
  $500 at $50 an hour; a 3% edge on a 5% position in a $25k account is worth about $38 a year.
  (Revisions 1-4 used $50 here without saying why it differed from the AI documents.)

## Uncertainties

- All model results are synthetic with assumed inputs (doc 08 §3.1); they show mechanisms, not
  expected returns.
- Worked cases are retrospective and chosen with hindsight (doc 09).
- Free option-data quality from the Mac is untested; it decides whether E7-1 is possible.
- We do not know Brian's weekly hours, account size or tax situation; each changes the answer.
- The academic claims are now checked against their abstracts or publisher pages, not the full
  papers; effect sizes in the papers' tables were not re-read (doc 10).
- The experiments are underpowered for modest effects: at 36 cards E6-1 passes a forecaster that
  removes 30% of the error the best fixed blend leaves only about 6% of the time (revision 5); 72
  cards raise that to about 34%. The simulation assumes the edge is spread evenly over cards and
  drivers; a concentrated edge is harder to detect. E7-2 detects only large event-specific information, and its power numbers rest
  on a synthetic model of how forecasts and moves relate.
- E6-1's benchmarks depend on free consensus figures, which may be missing for small companies;
  a card without consensus is scored against the other benchmarks (doc 13 §3).
- Options feasibility depends on account size and on a data source that has not yet been tested
  for field coverage (doc 07 §7).

## Disagreements with earlier conclusions

1. **Single-company research.** The profitability review (2026-12-19) said to stop alpha research.
   We partly reopen it as forward measurement, because the earlier failures tested mechanical
   historical signals, not expectations-first judgement. The reopening is for scoring, not trading.
2. **Domain expertise.** Exploration Round 3 said expertise helps at the technology step and loses
   at expectations and valuation. We agree, and add one place where it may help: value capture
   between suppliers. Case 01 lost there, but the error was one an engineer is unusually well
   placed to check.
3. **Options.** Earlier landscapes treated options mostly as a place where retail loses. That stays
   true for trading; we add that options are valuable as information even if we never trade them.
4. **Publication decay.** Round 3 said about 65% of anomaly returns remain after publication.
   McLean and Pontiff's figures are about 74% out of sample and about 42% after publication; the
   right number depends on the period.
5. **Case studies.** The Case 01 postmortem recommended no further historical case by default. We
   agree for retrospective cases; forward cards are a different thing and are what we propose.

## Decisions for Brian

1. Yes or no to start E6-1 (with E6-2), E7-1 and E7-2, and a weekly time budget; and whether
   to keep the optional descriptive spin-off record (E6-3).
2. Whether E7-1's collector may run on his Mac, separate from the GCP system.
3. Whether E6-1 may reuse Track A's hash-chain format in a separate journal file.
4. Account size and taxable versus retirement accounts (changes feasibility, doc 02 §4, doc 07 §4;
   revision 4: below about $50k, option instruments are not executable at a 1% tail budget).
5. Revision 4: agreement to the E6-1 driver list (doc 13 §6), and which compliant data source the
   E7-1 audit should test first (doc 07 §7.3).
6. Revision 5: E6-1 at 36 cards as a learning record (default) or 72 cards as a test, decided
   before card 13; absolute (recommended) or squared error as the primary loss, decided before the
   first card (doc 14 §5, §7).
7. Revision 5: the AI experiments X1, X2 and X6 and their spending cap
   (revision 5.4: run the X1 pilot first, `EXECUTION_CHECKLIST_REV5_4.md`;
   revision 5.3: `EXECUTION_CHECKLIST_REV5_3.md`, which supersedes the earlier checklists; five
   months, each under $10 at the upper bound; month 1 is X1 on Haiku and Sonnet, about $2.46
   typical and $4.34 at most, after Brian's free build and labelling on his Mac, about 3 hours;
   X1's floors or a screening reading, decided before the lock; month 1 to 4 results provisional
   until the month 5 Opus reference).
8. Optional: whether he might ever want a sized short-volatility allocation (only then is E7-4 worth
   doing).
