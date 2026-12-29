# 09 Worked case studies

Phase 6/7 research round, revision 1, 2026-12-29. Tags: [E] published fact (checked = read at the
source in this round), [C] calculation, [A] assumption, [I] interpretation.

Each case carries a label:

- **PIT** — genuinely point-in-time evidence: information dated on or before the decision date.
- **RETRO** — retrospective example: chosen *because* we know the outcome. Selection bias is
  built in; a case cannot show a method works.
- **HINDSIGHT RISK** — places where knowing the outcome could have shaped how the "available"
  information is described.
- **HYPO** — hypothetical calculation with assumed inputs, not historical prices.

None of these cases touches the sealed Track A forecasts (Cases 02 and 03) or any forward record.
Exact historical prices were not downloaded (market-data hosts are blocked from this cloud
environment); figures come from cited articles or earlier project documents, and are labelled.

---

## Case 1. AI infrastructure: Arista and the Ethernet back-end, February 2024 (RETRO)

**Purpose.** Show the instrument decision (doc 08) on the one domain case we already researched,
without redoing Case 01.

**Decision date.** 2024-02-15 (Case 01 information cutoff).

**Information then (PIT, from Case 01 Phases A/A.2).**
- Price used in Case 01: $266.52 (pre-split, supplied by Brian, not verified here).
- The price implied about 24% annual revenue growth for five years at a 10% discount rate, or about
  12-17% at 8% [C, Case 01 A.2].
- Our model: 2025 Arista AI back-end revenue around $645 million, with scenarios from about $170
  million to $2.3 billion; most of the spread came from one assumption (switch dollars per GPU)
  [C, Case 01 A.2].
- Brian's technical judgements: Ethernet gains share in AI back-ends (correct in Phase B, but
  consensus).

**Competing hypotheses then.**
1. Ethernet wins and Arista captures a large share (bull).
2. Ethernet wins but NVIDIA's own Ethernet (Spectrum-X) and white-box vendors take most of it.
3. InfiniBand keeps the back-end; Arista grows on front-end and cloud networking only.

**Expectations.** The price already assumed strong growth (about 24% a year at 10%). Hypothesis 1
was consensus; the value at stake in our base case ($750 million of AI revenue) was worth only
about $10-25 a share [C, Case 01 A.2].

**Instrument comparison (HYPO for options).** At an assumed 40% implied volatility, an ATM call
would have cost about 12.3% of spot for 6 months, 17.8% for one year, 25.9% for two years
[C, `bs_price`, r = 4.5%; the IV is assumed, not observed]. The thesis had no single dated catalyst:
evidence would arrive over several earnings reports. Doc 08 rule 2 points to stock or the sector
ETF, not options. Our variant view was weak (our numbers were not clearly above the price-implied
path), so the framework's answer would have been **no position or a small stock position**;
Case 01 recorded a joint abstention.

**What happened (RETRO, from Case 01 Phase B; approximate).** Arista revenue grew about 19.5% in
2024 and 28.6% in 2025, ahead of the price-implied path. The stock rose about 97% from the decision
date to the end of 2025, against about 36% for the S&P 500 (start and end prices not verified),
with most of the gain in 2024. Microsoft, not Meta, drove the upside. Ethernet took over two thirds
of 2025 AI back-end spending, but NVIDIA Spectrum-X plus Celestica took about half of it and Arista
was third.

**Lessons [I].**
- The investment worked for a reason the thesis did not name (a different customer), and the
  technology view was right but not differentiated.
- An abstention that misses a +97% outcome is not by itself a mistake: the decision is judged on
  the information and the edge at the time. Case 01 Phase B judged the abstention reasonable.
- HINDSIGHT RISK: we picked this case knowing Ethernet won.

---

## Case 2. Non-technology turnaround: Chipotle, February 2017 (RETRO)

**Decision date.** Early February 2017, after fourth-quarter 2016 results.

**Information then (PIT, Fortune 2017-02-02 and The Motley Fool).** 2016 sales of $3.9 billion,
down 13%, the first annual decline since the IPO, after the 2015 food-safety outbreaks. Fourth
quarter comparable sales −4.8%; by month, October −20%, November −1.4%, December +14.7%. Fourth
quarter EPS $0.55 against $2.17 a year earlier. Guidance for 2017: high single-digit comparable
sales growth. The stock fell about 21% in 2016 [E, checked].

**Competing hypotheses.**
1. Temporary impairment: customers return as trust recovers; margins recover with sales (operating
   leverage).
2. December's +14.7% flatters because December 2015 was the worst month of the outbreak (an easy
   comparison); the brand is permanently damaged.
3. Recovery happens, but the cost of new food-safety procedures permanently lowers margins.

**How the framework handles it (doc 03 §3, doc 05 §5).** Cause identifiable and fixable: yes.
Customer behaviour: monthly data turning, but against easy comparisons (hypothesis 2 is a serious
rival). Balance sheet: no debt (from filings, not re-checked here). Plan: specific food-safety
changes. The card would name the evidence: two-year stacked comparable sales (2017 versus 2015,
which removes the easy comparison), restaurant-level margin, and any new incident as a kill
criterion.

**What happened (RETRO).** 2017 was a bad year: comparable sales rose 17.8% in the first quarter
but only 1% in the third; a norovirus outbreak at a Sterling, Virginia restaurant in July sickened
at least 133 people; full-year comparable sales guidance was cut to 6.5%; founder-CEO Steve Ells
announced in November 2017 that he would step down; by December 2 the stock was down about 19% for
the year [E, checked, The Motley Fool 2017-12-02]. The later recovery under a new CEO (from 2018) is
outside the horizon here and was not verified in this round.

**Lessons [I].**
- A thesis can be right in the long run and still lose money for a year; a card with a 12-month
  horizon would have recorded a loss, and the kill criterion (a new incident) would have fired in
  July 2017. Exiting there was the rule, not necessarily the best outcome in hindsight.
- Easy comparisons are a standard trap: compare against two years ago, not one.
- HINDSIGHT RISK: we know the company eventually recovered; the case was chosen partly for that.

---

## Case 3. Event-driven: Tesla's S&P 500 inclusion, 2020 (RETRO)

**Information then (PIT).** S&P Dow Jones Indices announced on 2020-11-16 that Tesla would join
the S&P 500, and on 2020-11-30 that it would be added in a single step before the open on
2020-12-21. Tesla's market value was about $554 billion; the shares rose 46.3% in November 2020
[E, The Motley Fool 2020-12-02 and S&P press releases, checked earlier in this round]. On the
inclusion day the shares fell about 4.5% in premarket trading after a heavy index-buying session
on the Friday, when more than $150 billion of Tesla shares traded [E, checked, Fortune 2020-12-21].

**Mechanism.** Index funds must buy at the close before inclusion; a classic index effect trade
buys after the announcement and sells into that close.

**Evidence that the mechanism has faded.** Greenwood and Sammon (JF 2025): the average S&P 500
addition abnormal return fell from 7.4% in the 1990s to under 1% over the last decade; deletions
averaged about 0.1% in 2010-2020 [E, checked].

**Lessons [I].**
- The famous case is the exception that keeps a decayed effect alive in memory. One extreme
  episode is not evidence of a tradable effect.
- Tesla's move cannot be separated from the general rally in the stock (up over 700% in 2020); the
  inclusion was one cause among many.
- For us: do not pursue index events (doc 02). HINDSIGHT RISK: the case is famous because it was
  extreme.

---

## Case 4. A good company that was a poor investment: Cisco, 2000-2025 (RETRO)

**Information in March 2000 (PIT, general knowledge).** Cisco was the dominant supplier of internet
networking equipment, growing revenue fast, highly profitable, and for a short time the most
valuable company in the world.

**What happened.** The shares fell to a low of about $10.32 on 2002-10-11 and did not regain the
March 2000 record until around 2025-12-10, more than 25 years later [E, checked, Bloomberg and
Nasdaq 2025]. Meanwhile net income grew from $8.98 billion (2015) to $10.18 billion (fiscal 2025)
[E, checked, Nasdaq 2025-12-17]; the company stayed a market leader throughout.

**Reverse DCF lens [C, illustrative].** At 100x free cash flow and a 9% discount rate, a price
needs about 27% annual FCF growth for ten years; at 150x, about 33% (doc 08 §4). The Base Rate Book
shows ten-year real sales growth above 20% is achieved by roughly 1% of companies of Cisco's 2000
size [E, checked; nearest size bin]. The company was excellent; the expectation was near
impossible.

**Lessons [I].**
- Shareholder return = earnings growth + change in multiple + payouts. Cisco's earnings grew; the
  multiple collapsed.
- Brian's domain is networking. A networking engineer in 2000 could have been right about the
  internet, right about Cisco's leadership, and still lost money for 25 years. The domain view
  answers the first term of the return equation only.
- HINDSIGHT RISK: the multiple at the peak is an extreme; most expensive stocks do not fall this far.

---

## Case 5. An option that lost despite a correct direction (HYPO)

All inputs assumed; Black-Scholes, r = 4% [C].

**5a. Earnings volatility crush.** A stock at $100 reports earnings in a week. The one-week ATM
call trades at 80% implied volatility (the event is priced in) and costs $4.45; the straddle
implies a move of about 8.8%. The forecast "earnings will beat and the stock will rise" is correct:

| Stock move after earnings | ATM 100 call (after IV falls to 35%) | OTM 105 call (cost $2.48) |
|---|---|---|
| +2% | −32% | −70% |
| +4% | +2% | −42% |
| +6% | +41% | −1% |
| +9% | +105% | +85% |
| +12% | +171% | +191% |

The direction was right in every row; the option only paid when the move exceeded about what the
market already priced.

**5b. Right but early.** A 6-month ATM call at 40% IV costs $12.15. The catalyst comes in month 9.
At expiry the stock is +3%: the call loses 75%. Three months later the stock is +30%. A 12-month call
($17.58) would have returned +71%.

**5c. Right, but less than priced.** A one-year ATM call at 60% IV costs $25.13. The stock rises 15%
in a year, a good outcome for the thesis. The call loses 40%: breakeven needed a 25% rise.

**Lessons [I].** Before buying an option, write three numbers on the card: the implied move or
breakeven, the latest date the catalyst can arrive, and our forecast move. Buy only when our
forecast exceeds breakeven with margin and the expiry comes after the catalyst (doc 08 §5).
