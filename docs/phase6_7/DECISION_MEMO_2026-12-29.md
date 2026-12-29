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

## Bottom line

We found no strategy that earns money today. We found three cheap forward experiments that can
show whether Brian's research produces views the market has not priced, if the effect is large.
The thesis journal's first look comes about 15 months after the start and its final score about
24-26 months after (end of 2028), because each card resolves 12 months after it is written.
Earnings move forecasts are slower: they are judged after 12 earnings seasons, about three years
(early 2030), because events in one season share shocks and only seasons count as independent. The journal is a pilot: it can detect a
large edge (about a 72% hit rate) but would miss a modest one most of the time. If the experiments
show nothing, the supported conclusion is to keep money in index funds and treat selection research
as learning.

Options are most useful to us as **information** (what the market already expects) and, rarely, as
a cheaper way to express a dated view. Options as an **income source** (covered calls, the wheel,
put selling) sell crash insurance at a modest premium and should not be pursued.

## The five most promising directions

1. **Expectations-first single-company research in the AI infrastructure supply chain (P6-A).**
   Start from what the price implies (reverse DCF, base rates), map the value chain and competitor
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
5. **Spin-offs and other non-economic selling (P6-B).** A real historical effect where small size
   helps; recent evidence is weaker. A one-year forward cohort cannot test it (a 5% effect needs
   about 437 spin-offs); a test would need a historical study, which needs separate approval.
   Evidence: level 1-2.

## The three experiments to start first

1. **E6-1 with E6-2: forward thesis-card journal (30 effective cards over about 12 months).**
   Scores whether our numbers beat the price-implied path. Pass only at 20 or more of 30 effective
   cards closer (4.9% chance of passing with no skill; 73% power at a true 70% hit rate, 29% at
   60%). Card returns and Brian's differing technical calls (E6-2) are recorded descriptively
   until 20 differing calls exist. About 2-4 hours a week.
2. **E7-1: options-information archive.** Two-week data audit from the Mac, then daily free
   snapshots for the card universe.
3. **E7-2: earnings move forecasts versus implied moves (inside E7-1).** Our forecast size of each
   earnings move, scored against the size implied by the options (built from E7-1 snapshots, doc 12),
   averaged per earnings season and judged once after 12 seasons, about three years: 5% false pass
   whatever the shared-season correlation, and it detects 0.15-0.37 standard deviations depending on
   that correlation. It starts only after the E7-1 audit passes. It ranks third because it is the
   cheapest direct test of move-size knowledge, not for power (revision 2's "most power" is
   withdrawn).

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
- **Time is the binding cost below about $100k.** At an assumed $50 an hour, a 10-hour thesis costs
  about $500; a 3% edge on a 5% position in a $25k account is worth about $38 a year.

## Uncertainties

- All model results are synthetic with assumed inputs (doc 08 §3.1); they show mechanisms, not
  expected returns.
- Worked cases are retrospective and chosen with hindsight (doc 09).
- Free option-data quality from the Mac is untested; it decides whether E7-1 is possible.
- We do not know Brian's weekly hours, account size or tax situation; each changes the answer.
- The academic claims are now checked against their abstracts or publisher pages, not the full
  papers; effect sizes in the papers' tables were not re-read (doc 10).
- The experiments are underpowered for modest effects: a true 60% hit rate passes E6-1 only 29%
  of the time. E7-2's power depends on how strongly moves in one earnings season are related,
  which we will only learn from its own data.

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
4. Account size and taxable versus retirement accounts (changes feasibility, doc 02 §4, doc 07 §4).
5. Optional: whether he might ever want a sized short-volatility allocation (only then is E7-4 worth
   doing).
