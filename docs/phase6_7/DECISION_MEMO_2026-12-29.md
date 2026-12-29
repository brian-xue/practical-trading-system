# Decision memo: Phase 6 and Phase 7, 2026-12-29

Research round on security selection (Phase 6) and options (Phase 7). Desk research, small
calculations and source checks only; nothing traded, no paid data, no historical strategy search.

## Bottom line

We found no strategy that earns money today. We found three cheap forward experiments that can
show, within about 12-18 months, whether Brian's research produces views the market has not priced.
If they show nothing, the supported conclusion is to keep money in index funds and treat selection
research as learning.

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
4. **Spin-offs and other non-economic selling (P6-B).** A real historical effect where small size
   helps; recent evidence is weaker. Testable with a mechanical forward cohort. Evidence: level 1-2.
5. **An instrument-choice rule for dated catalysts (doc 08).** In our model a call beat the stock
   only when the catalyst fell inside the expiry and implied volatility was at or below fair; with
   no view, the sector ETF always won. This turns options into a narrow, rule-bound tool rather
   than leverage.

## The three experiments to start first

1. **E6-1 with E6-2: forward thesis-card journal (30 cards over 12 months).** Scores whether our
   numbers beat the price-implied path and whether Brian's technical calls differ from consensus
   and are right when they do. About 2-4 hours a week.
2. **E7-1: options-information archive.** Two-week data audit from the Mac, then daily free
   snapshots for the card universe. Earnings move forecasts (E7-2) are scored inside it.
3. **E6-3: forward 2027 spin-off cohort.** Every US spin-off enters mechanically; short cards pick
   a half; both are scored against sector ETFs.

Each has a written stopping rule (doc 12). None needs money.

## What we recommend not pursuing

- Option income strategies (covered calls, wheel, cash-secured puts) as a return source. In our
  model a monthly at-the-money put seller won 74% of months but lost 36% in the worst month; with
  implied volatility priced fairly, its median growth fell to 5.8% a year against 5.7% for simply
  holding the index (doc 06 §3.5).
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
  stock up, an at-the-money call still lost money 22-34% of the time, and an out-of-the-money call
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
- Several academic claims are cited from earlier rounds and were not re-read this round (doc 10).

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

1. Yes or no to start E6-1 (with E6-2), E7-1 and E6-3, and a weekly time budget.
2. Whether E7-1's collector may run on his Mac, separate from the GCP system.
3. Whether E6-1 may reuse Track A's hash-chain format in a separate journal file.
4. Account size and taxable versus retirement accounts (changes feasibility, doc 02 §4, doc 07 §4).
5. Optional: whether he might ever want a sized short-volatility allocation (only then is E7-4 worth
   doing).
