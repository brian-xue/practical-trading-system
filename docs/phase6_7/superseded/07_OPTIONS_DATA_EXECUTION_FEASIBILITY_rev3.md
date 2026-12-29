# 07 Options data and execution feasibility audit

Phase 6/7 research round, revision 1, 2026-12-29. Tags: [E] published fact (checked = provider or
publisher page read in this round), [C] calculation, [A] assumption, [I] interpretation.

**Limitation.** Every market-data host tried from this cloud environment returned HTTP 403 from
the proxy, so nothing below was downloaded or sampled. Availability and prices come from providers'
own pages, read on 2026-12-29 unless marked otherwise. Items marked **Mac check** need a short look
from Brian's machine before any experiment depends on them. Prices change; recheck before buying
anything (no purchase is proposed in this round).

## 1. What each research question needs

| Question | Data needed | Free enough? |
|---|---|---|
| Options as information for stock research, forward (E7-1) | Daily snapshot of the chain for a few names: mid prices, IV at the money, implied move for the next expiry, 25-delta skew | **Yes**, if a free current chain source works from the Mac and we save our own snapshots daily |
| Earnings implied move vs our forecast, forward (E7-2) | Same snapshot at the last close before each announcement (doc 12, E7-2), plus the realised move | **Yes**, same as above |
| Historical VRP or strategy backtests on single stocks | End-of-day history of full chains for years | **No.** Paid (section 2.2). Out of scope for this round |
| Index VRP history | Published index series (Cboe PUT, BXM, VIX) | **Partly.** Cboe publishes index levels; the files sit on a host blocked here (Mac check) |
| Live execution | Broker with options approval and multi-leg orders | Alpaca paper/live; not started (paper trading not authorised) |

## 2. Data sources

### 2.1 Free or nearly free (current data)

| Source | What it gives | Limits | Status |
|---|---|---|---|
| Alpaca options market data (with a brokerage account) | Option chain snapshots and quotes through the API; an indicative feed on free plans | Free feed is not the full consolidated OPRA quote; historical depth is limited. Greeks/IV fields availability to be confirmed | Mac check (needs his account keys; not created by us) |
| Yahoo Finance option chains | Current chains with IV per contract | Unofficial, no licence for redistribution, can break without notice; blocked here | Mac check. Fine for personal research snapshots, not for anything published |
| Cboe delayed quotes pages | Delayed chain for listed names and indexes | Manual or scraped; terms of use apply | Mac check |
| DoltHub `post-no-preference/options` repository | Community-maintained daily option data, published since April 2021 per the maintainer's blog post of 2024-09-27 [E, checked blog] | Schema, coverage, licence and survivorship not stated in the post; blocked here | **Mac check first.** If usable, it is the only free history found |
| Earnings calendars (Nasdaq, company IR pages) | Event dates | Free | Usable |
| Our own snapshot archive | Whatever we save daily from the sources above | Starts on the day we start; forward only | Recommended (E7-1) |

### 2.2 Paid (history)

| Provider | Offering and published price | Notes |
|---|---|---|
| ThetaData | Options plans on the pricing page 2026-12-29: Value $40/month (6 years of history), Standard $80 (10 years, tick, full OPRA NBBO), Pro $160 (14 years). No free tier listed [E, checked] | Cheapest credible full history found |
| Databento (OPRA) | About $199/month in the earlier options landscape document [E, not re-checked] | Institutional quality |
| ORATS | Historical IV surfaces and smoothed values; subscription | Strong for volatility research; price not re-checked |
| iVolatility | Historical IV and surfaces | Price not re-checked |
| OptionMetrics IvyDB (via WRDS) | The academic standard | Institutional or university licence only |
| Cboe DataShop | Official historical data by product | Per-dataset pricing |
| FirstRate Data, Barchart | Historical option bars | Coverage and price not re-checked |

**Conclusion [I].** Anything that needs years of single-stock option history needs paid data. The
research questions we prioritise (doc 12) are designed to need only a forward archive of our own
snapshots, which free current sources should support. That design choice is also a defence against
overfitting: a forward archive cannot be mined.

## 3. Data quality issues to expect

- **Stale or crossed quotes** on illiquid strikes: use mid only when the spread is under a set
  fraction of mid, and record the spread.
- **IV from different models**: vendors compute IV with different rates, dividends and American
  exercise handling. Compute our own IV from mid prices with one function (`options_econ.bs_price`
  inversion, European approximation flagged) so snapshots are comparable.
- **Snapshot timing**: an end-of-day snapshot taken after the close mixes stale option quotes with
  the closing stock price. Record the time of both.
- **Survivorship**: free archives may drop delisted names. Record the universe we intended to
  sample, not just what came back.
- **Corporate actions**: adjusted contracts (non-standard deliverables) after splits and special
  dividends. Exclude or flag them.

## 4. Execution feasibility

### 4.1 Contract size against account size [C]

One contract controls 100 shares.

| Account | Cash-secured put on a $50 stock (collateral as % of account) | One 1-year ATM call on a $150 stock at 35% IV (% of account) | Contracts for a 5% premium budget, $50 / $150 / $400 stock |
|---|---|---|---|
| $5k | 100% | 47% | 0 / 0 / 0 |
| $10k | 50% | 24% | 0 / 0 / 0 |
| $25k | 20% | 9.4% | 1 / 0 / 0 |
| $50k | 10% | 4.7% | 3 / 1 / 0 |
| $100k | 5% | 2.4% | 6 / 2 / 0 |

One XSP contract (one tenth of SPX) is about $60,000 of notional at an SPX level of 6,000. For a
$5k-$25k account, options are either a large concentrated bet or impossible to size. Below about
$50k, a single-name option position cannot be sized like a normal position.

### 4.2 Costs [C]

At $0.65 per contract, round-trip cost as a share of premium:

| Premium per share | Half spread $0.025 | $0.05 | $0.10 |
|---|---|---|---|
| $0.50 | 12.6% | 22.6% | 42.6% |
| $1.00 | 6.3% | 11.3% | 21.3% |
| $2.00 | 3.2% | 5.7% | 10.7% |
| $5.00 | 1.3% | 2.3% | 4.3% |
| $10.00 | 0.6% | 1.1% | 2.1% |

Cheap out-of-the-money options are expensive to trade. This is part of why retail option buying
loses on average (Bryzgalova, Pavlova and Sikorskaya, JF 2023, weekly options spread 12.6%) [E].

### 4.3 Broker and account rules

| Item | Fact or assumption | Status |
|---|---|---|
| Alpaca options levels | Level 3 allows multi-leg orders only if every leg is covered within the same order; legs with equity are not supported; rolls can hit the uncovered-leg rule [E, checked Alpaca docs] | Limits calendars, diagonals and covered-call rolls as single orders |
| Index options (SPX, XSP, VIX) | Supported at Alpaca per the earlier options landscape, with per-contract index fees [E, not re-checked] | Mac check before any use |
| Cash account | Long options, covered calls and cash-secured puts need no margin. Spreads need margin approval | Standard US broker practice [A] |
| Pattern day trader rule | Applies to margin accounts under $25k. FINRA has been revising this rule; check the rule in force before relying on it | Check at the time |
| Assignment and early exercise | US single-stock options are American: a short call can be assigned early before an ex-dividend date; a short put deep in the money can be assigned any time | Plan for it in any short position |
| Index option settlement | SPX and XSP are European and cash-settled: no early assignment, no share delivery | Simpler for put-writing research |
| Overnight gaps | Stops do not protect options; an earnings gap moves the whole premium | Size to the premium, not to a stop |

### 4.4 Taxes (US, general facts, not advice)

- Short-term gains on options held under a year are taxed as ordinary income in a taxable account.
- Broad-based index options (SPX, XSP) are Section 1256 contracts: 60% long-term, 40% short-term
  treatment and year-end marking to market, regardless of holding period.
- Covered calls can affect the holding period of the stock (qualified covered call rules), and wash
  sale rules apply to options on the same stock.
- In an IRA, most of this disappears, but brokers allow only limited option strategies there.
Brian's account types are still unknown (open question since 2026-12-20).

## 5. What is feasible now

| Activity | Feasible now? | Needs |
|---|---|---|
| Forward daily snapshots of IV and implied moves for 10-30 names | Yes, from the Mac | A free chain source that works (Mac check), a small script and a hash-chained archive like Phase 5 |
| Forward scoring of our forecast moves against implied moves | Yes | The same archive plus a journal |
| Historical single-stock option backtests | No | Paid data; not authorised |
| Index put-writing analysis from published Cboe indexes | Partly | Cboe index files from the Mac |
| Any order | No | Paper trading not authorised |

## 6. Abandonment conditions for options research

- No free source gives a usable daily chain snapshot (IV and bid/ask for at least the nearest two
  expiries) for at least 20 large US stocks from the Mac → stop the options-information line unless
  Brian chooses to pay for data.
- Quoted spreads for the names we research are routinely above 10% of the at-the-money premium →
  options are not a practical expression tool for those names.
