# 11 Failure modes and adversarial review

Phase 6/7 research round, revision 2, 2026-12-29 (corrections in CORRECTIONS_2026-12-29.md). Tags as in the other documents.

This document argues against the round's own conclusions. Section 1 lists how each direction can
fail; section 2 answers the brief's critical questions directly; section 3 is the strongest case
that the whole programme is a mistake.

---

## 1. Failure modes by direction

| Direction | How it fails | How we would notice | Guard |
|---|---|---|---|
| P6-A expectations-first AI-infra research | Our "variant view" is the consensus view in different words (Case 01: technology calls right but consensus) | Variant sentences match sell-side or price-implied paths when checked at the time of writing | E6-2 records the consensus and the price-implied path *before* our view; scored by difference, not by being right |
| P6-A | Right on the business, wrong on value capture (Case 01: Spectrum-X and Celestica took share) | Card's named supplier loses share while the end market grows | Value-chain map with competitor shares is a required card field (doc 04 §2.1) |
| P6-A | Right on the business and the company, wrong on valuation (Cisco) | Return decomposition: earnings up, multiple down | Reverse DCF and base-rate check are required fields; abstain when implied growth sits in the top few percent of base rates |
| P6-A | Concentration in one theme: every card is a bet on AI capex | Cards share a driver; correlated losses | Shared-driver cap from Phase 3 applies across cards |
| P6-B spin-offs | The effect has decayed or never survived costs; our sample is small | A one-year forward cohort (15-40 spin-offs) cannot tell (doc 12: a 5% effect needs about 437) | Cohort tracked descriptively only (E6-3, demoted); any test needs a separately authorised historical study |
| P6-C accounting screen | Flags too many firms, or never changes a decision | Count of decisions it changed | Abandonment rule in doc 02 |
| P6-D agents | Fluent but wrong facts; Brian and the agent make the same mistake | Spot checks against filings | 10% error threshold; every fact used in a decision carries a source link |
| Thesis lifecycle (doc 05) | Becomes a ritual: cards filled in after the decision, probabilities chosen to justify it | Probabilities cluster at 0.55-0.65; few kill criteria fire | Cards hashed before the decision; calibration score; kill criteria must be observable and dated |
| P7 options as information (E7-1) | Free snapshots are stale, missing or wrong; the signal is already in the stock price | Data audit failures; no change in decisions | Abandonment rules in doc 07 §6 |
| P7 event forecasts (E7-2) | Our forecast moves are no better than implied moves (the most likely outcome) | Paired per-event log-score difference versus the implied distribution | Judged across 12 earnings seasons (about three years; detects 0.15-0.37 SD depending on how much a season's events share a shock); futility stop at 8 seasons. Revision 2's 80-event gate is withdrawn: shared season shocks could make it pass a no-skill forecaster 14-27% of the time |
| P7 instrument choice (doc 08) | Options chosen because they feel like conviction, not because the numbers say so | Card shows option bought without breakeven and catalyst date | Rule: no option without the three numbers on the card |
| P7 short volatility | Many small wins, then a loss that erases years (our model: 1% CVaR −16.6% a month, twice the −8.5% of an index position with the same exposure; skew −3.3; at the model-fair price it trails that index position, doc 06 §3.5) | — (by design, you notice too late) | Not pursued; only as an explicit, sized allocation with a crash budget |

## 2. The critical questions

**What actually makes a stock worth buying?** A price below the probability-weighted value of
future cash flows by more than our uncertainty, *and* a reason to think our distribution is better
than the market's. A good business alone is not enough (Cisco). Without the second part the honest
choice is the index (doc 03 §1).

**How do we distinguish business growth from investment returns?** Return equals earnings growth
plus the change in the multiple plus payouts. Expected return depends on the gap between actual and
*expected* growth, not on growth itself. A business can grow 10% a year for 25 years and still lose
money for its holders (doc 03 §4, Case 4).

**How do we estimate what is already priced in?** (Revision 4: for the long run only. A price
fixes a family of paths, not next year's growth; short-term expectations come from consensus and
guidance, doc 13.) Reverse DCF: solve for the growth the price
requires, then compare it with base rates for companies of that size (doc 03 §2; doc 08 §4). At
40x free cash flow and a 9% discount rate a company needs about 15% annual FCF growth for ten
years; the Base Rate Book shows about 5% of companies of a given size achieve 20% real growth over
five years. Option implied moves and skew add the market's distribution around the central path
(doc 08 §8).

**Can technical domain expertise become economic advantage?** Sometimes, at a narrow point: when
the technical question decides value capture between suppliers and the market is pricing the wrong
supplier. It does not help with the expectation and valuation steps, where Case 01 and the Cisco
case lost (doc 04 §4). E6-2 tests it directly; until then it is a hypothesis, not an edge.

**Can an individual exploit what institutions systematically overlook?** Small size helps in
three places: positions too small for funds (small caps, spin-offs), patience (no quarterly
reporting), and freedom to hold cash. All three are documented in theory and practice but none is
proven for us. Professional competition is strongest in large-cap earnings, index events and
anything fast (doc 02 §5).

**How do we find asymmetric opportunities without extreme forecast precision?** Look for prices
that already assume a bad outcome, where we need only "not that bad" (turnarounds, doc 03 §3), or
where a cheap instrument pays a lot if a dated event happens (doc 08 rules 3-4). Asymmetry still
needs a probability; it just needs a rough one.

**Can we profit from uncertainty about magnitude without predicting direction?** Only if our move
forecast beats the implied move by more than costs. At a 5% half-spread a straddle needs the
realised move to be about 10.5% larger than implied just to break even, and even then loses about
60% of the time (doc 06 §3.4). Possible in principle, rare in practice; tested as forecasts first
(E7-2).

**When do options improve the economics of an investment?** When the thesis has a dated catalyst
inside the expiry, our forecast move exceeds breakeven with margin, implied volatility is not high
relative to our forecast, and spreads are small. In our model, at fair prices a call was the best
instrument only with a view and a catalyst that could land before expiry; with no view the sector
ETF was best, though a call still beat the single stock in 3 of 6 no-view cells (long expiries,
where the small option position limits the loss); at 20% or more above fair no call beat the stock; options priced below fair won even with no view, which is a volatility bet, not a
stock view (doc 08 §3.2; revision 1's wording was too strong and is withdrawn).

**When are options simply expensive leverage?** When there is no dated catalyst, implied
volatility is high, the horizon is long or uncertain, or the position is sized like a stock. A
one-year ATM call at 60% implied volatility costs about 25% of the stock price; a correct +15% move
loses 40% (Case 5c).

**How do we distinguish risk compensation from mispricing?** Ask who is on the other side and why
they accept the price. Put selling earns the VRP because buyers pay for crash insurance: that is
compensation for crash risk, and the crash eventually comes. A mispricing should survive the
question "what would a well-funded arbitrageur do?", and should not come with a matching tail.

**What is the strongest argument against each approach, and what would make us abandon it?** Each
direction's strongest argument and abandonment condition are in doc 02 §3, doc 03 §6, doc 04 §5,
doc 05 §8, doc 06 §5, doc 07 §6 and doc 08 §9, and summarised in section 1 above.

## 3. The case against the whole programme

1. **Base rates.** Most active managers underperform index funds after costs over long periods
   (SPIVA scorecards, not re-checked this round), most stocks underperform T-bills (Bessembinder),
   and retail option traders lose heavily (de Silva et al.; Bryzgalova et al.). A part-time
   individual starts below the professionals in this distribution.
2. **Our own record.** Twenty-eight historical lines found nothing above evidence level 1. The
   failures were mostly low power, which means we cannot detect a small edge in time even if we
   have one. A forward journal of 30 cards cannot prove skill either: at a strict 5% false-pass
   gate it detects a 72% hit rate with 80% power, and a true 60% hit rate passes only 29% of the
   time (doc 12). It can only show a large effect or fail to show one.
3. **The time cost.** At an assumed $50 an hour and 10 hours per thesis, one card costs about $500.
   On a $25k account, a 3% annual edge on a 5% position is about $38 a year. Below roughly $100k,
   selection research must be justified as learning or enjoyment, not by expected dollars
   (doc 02 §4).
4. **Hindsight in this round.** Every worked case was chosen knowing its outcome. The frameworks
   were written to explain those outcomes. They have not predicted anything yet.
5. **Narrative attraction.** Phase 6 and Phase 7 are more interesting than an index fund. That is a
   reason to distrust our enthusiasm, not a reason to proceed.

**What survives the case against.** Forward experiments that cost little money and are designed
to fail quickly: a hashed thesis journal (E6-1/E6-2) and an options-information archive (E7-1).
They do not trade, they measure. If they show nothing after their stated sample, the
well-supported conclusion is that Brian's money belongs in the index and his time in learning,
which the brief explicitly counts as a successful outcome.
