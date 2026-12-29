# 03 Fundamental analysis and valuation framework

Phase 6/7 research round, revision 1, 2026-12-29. Tags: [E] published measurement (checked = read
at the source in this round), [C] calculation (`scripts/p6p7_calcs.py`), [A] assumption,
[I] interpretation, [S] speculative.

## 1. What makes a stock worth buying

A stock is worth buying when **the value implied by our distribution of the company's future cash
flows exceeds the price by more than our uncertainty about that distribution**, and when we have a
reason to believe our distribution is better than the one in the price. Three things follow.

1. **A good business is not a good investment by itself.** The return to a shareholder is the
   return on the *price paid*. Cisco grew net income from about $9.0 billion (2015) to about
   $10.2 billion (fiscal 2025), yet its share price took over 25 years, until about December 2025,
   to regain its March 2000 peak (doc 09, case 4) [E].
2. **Most stocks lose to Treasury bills.** Bessembinder (JFE 2018): about 4% of listed US stocks
   account for all net wealth creation since 1926 [E]. His global follow-up finds 55.2% of US stocks
   underperformed one-month bills over their lives (1991-2020), and the top 2.4% of firms created all
   net wealth [E]. Picking stocks is picking from a distribution with a long right tail and a median
   below cash. Concentration raises the chance of missing the tail.
3. **The question is never "is this a great company?" but "what does the price assume, and why do
   we believe something different?"** Mauboussin and Rappaport, *Expectations Investing* (revised
   edition, Columbia Business School Publishing, 2021) build the whole method on this [E, book
   details checked; content from earlier reading].

## 2. The framework, in order

The order matters. Case 01 (Arista) showed that starting from a demand model and ending at
valuation made the valuation step an afterthought. Here the price comes first.

### Step 1. Read the price (expectations)

- **Reverse DCF.** Solve for the growth, margins and duration that justify the current price
  (`options_econ.reverse_dcf_growth`). At 40x free cash flow and a 9% discount rate, the price
  assumes about 15% compound free-cash-flow growth for ten years, then 2.5% [C, doc 08 §4].
- **Translate to operating terms.** Revenue in year 5 and 10, operating margin, reinvestment rate.
  A price-implied revenue path shows what the price needs over the long run. Revision 4: it is a
  family of paths, not one benchmark, and it cannot score a 12-month forecast, because many
  different next-year numbers fit the same price (doc 13 §1). Short-term forecasts are scored
  against consensus, guidance and simple statistical baselines (doc 13 §3).
- **Check against base rates.** Mauboussin, Callahan and Majd, *The Base Rate Book* (Credit Suisse,
  2016-09-26), give inflation-adjusted sales growth base rates from 1950 to 2015. For companies with
  $4.5-7 billion of sales, 4.7% achieved a five-year real CAGR above 20% and 1.5% a ten-year real CAGR
  above 20%. Ten-year real sales growth across the whole universe averaged 5.8% with a standard
  deviation of 8.0% [E, checked at the PDF; percentages summed from the book's 5-point bins].
  A price that requires a top-2% outcome needs a reason, not a narrative.
- **Read the other price: options.** Implied volatility and the next event's implied move tell us
  how much uncertainty the market prices (doc 08 §7).

### Step 2. Understand the business (where value is created)

| Question | What to measure | Why |
|---|---|---|
| Does the company earn more than its cost of capital? | ROIC (after-tax operating profit / invested capital), its spread over a cost of capital of 8-10% [A] | Growth creates value only when ROIC exceeds the cost of capital |
| Can it reinvest at that return? | Reinvestment rate × incremental ROIC = growth in operating profit | A high ROIC with no room to reinvest is a cash cow, valued on payouts |
| Why does ROIC persist? | Competitive advantage: scale, network effects, switching costs, intangibles, cost advantage | Excess returns fade toward the cost of capital unless protected |
| Unit economics | Contribution margin per unit, customer acquisition cost and lifetime value, payback | Distinguishes growth that pays from growth that is bought |
| Operating leverage | Fixed cost share; incremental margin | Determines how a revenue surprise moves earnings (Mauboussin, Callahan and Majd, "Operating Leverage", Credit Suisse 2016-06-14) [E, checked title and date] |
| Earnings quality | Accruals vs cash flow, capitalised costs, stock compensation, one-offs, revenue recognition changes | High accruals predict lower returns (Sloan, TAR 1996) [E, not re-checked]; stock compensation is a real expense |
| Balance sheet | Net debt / EBITDA, maturities, covenants, off-balance-sheet obligations | Distress turns a temporary problem into a permanent one |
| Management and capital allocation | Buybacks at what prices, M&A record, incentive design, insider buying and selling | Capital allocation decides what happens to the cash the business makes |

Published factor evidence supports parts of this (gross profitability, Novy-Marx JFE 2013; quality
minus junk, Asness, Frazzini and Pedersen RAPS 2019) [E, not re-checked]. But our Stage 1/2 work
found these, as large-cap signals, already priced or decayed. The use here is as a *checklist for
one company*, not as a factor portfolio.

### Step 3. Build the distribution, not a point

- **Scenarios.** Three to five scenarios, each a coherent story with numbers: revenue path, margin
  path, reinvestment, terminal multiple. Assign probabilities that sum to one. Damodaran's
  "narrative and numbers" approach makes each story produce numbers and each number trace to a
  story [E: Damodaran, *Narrative and Numbers*, Columbia Business School Publishing, 2017, not
  re-checked].
- **Value each scenario** with the same discount rate the reverse DCF used. The spread of values
  matters as much as the probability-weighted mean.
- **Terminal assumptions get their own scenarios.** In most DCFs, more than half the value is in the
  terminal period. A view on next year's revenue moves value far less than a view on whether
  margins hold in year ten.
- **Relative and historical valuation** are sanity checks: if the scenario values imply a multiple
  far outside the sector's or the company's own history, write down why.
- **Sum of the parts** when segments have different economics (a cloud business inside a hardware
  company, an exchange with a data business).

### Step 4. Find the difference (the variant view)

Write one sentence: "The market expects X; we expect Y, because Z; we will know by date D from
evidence E." Without all five parts there is no thesis. The variant view must be about a number
that moves value (Step 3), not about something the market already agrees on.

### Step 5. Decide, including not deciding

| Situation | Action |
|---|---|
| Probability-weighted value above price by more than the scenario spread, variant view written, evidence named | Candidate position (doc 05 for sizing and lifecycle; doc 08 for instrument) |
| Value above price but our view equals the market's | No edge. Index or no position |
| Great business, price assumes a top-decile outcome | Watchlist with a price at which the expectation becomes reasonable |
| Cannot write the variant view | Abstain. Record the abstention and the reason |

Abstention is the default. Phase 3 showed that selection (which names to hold at all) carried
about 82% of the gain in the Kelly experiments: deciding *not* to hold most things is most of the
work.

## 3. Turnarounds and temporarily impaired businesses

A falling price is an opportunity only when the impairment is temporary. Questions that
separate the two:

| Temporary (opportunity) | Permanent (impairment) |
|---|---|
| The cause is identifiable and fixable (a food-safety failure, a product recall, a cyclical trough) | The cause is structural (substitution, lost cost position, a regulatory change that removes the profit pool) |
| Customers return when the cause is fixed: early monthly data turn | Customers have left for a substitute and the substitute is improving |
| The balance sheet can carry the company through the trough | Debt maturities fall inside the trough |
| Management has a credible, specific plan with dated milestones | The plan is a list of aspirations |
| Unit economics before the problem were sound | The problem revealed that unit economics were never sound |

Chipotle in 2016 (doc 09, case 2) is the worked example: sales fell 13% for the year, but monthly
comparable sales moved from −20% in October to +14.7% in December [E].

## 4. Distinguishing business growth from investment return

Shareholder return over a period ≈ growth in earnings (or cash flow) per share + change in the
valuation multiple + dividends and buybacks yield. A forecast about the business answers only the
first term. Most failures of good forecasts come from the second (doc 09, cases 4 and 1).

## 5. Earnings revisions and guidance

- Analyst estimate revisions and guidance changes move prices; earnings momentum (Chan, Jegadeesh
  and Lakonishok, JF 1996) is a published effect [E, not re-checked]. Post-earnings-announcement
  drift has largely disappeared in large caps (Martineau, 2022) [E, recorded in earlier rounds].
- For a judgement process, revisions are a *test of the thesis*, not a signal: if our variant view
  is right, consensus estimates should move toward our numbers over time. If they move away for
  two quarters, the thesis is in trouble (doc 05).

## 6. Strongest arguments against

- **Everyone does this.** Fundamental analysis is the most crowded activity in finance. Our edge
  can only come from where we look (doc 04: domain knowledge, neglected names, small size) and from
  discipline (journaling, base rates, abstention), not from the method.
- **DCF is assumption-driven.** It converts our biases into numbers. The defence is the reverse
  DCF (compare, don't predict) and base rates, not precision.
- **Our track record is one case.** Case 01 produced correct technical judgements and no evidence of
  a valuation edge. Nothing here has been tested on a forward record.

**Abandon** single-company research if, after about 30 journaled theses with dated resolution
(doc 12, E6-1), our operating forecasts do not beat the best simple benchmark (revision 4: doc 13 §3; this
replaces the price-implied comparison) or show no better calibration than a naive base-rate
forecast, or if our selected names do not beat their sector ETF by more than the
research time is worth at Brian's chosen hourly value.
