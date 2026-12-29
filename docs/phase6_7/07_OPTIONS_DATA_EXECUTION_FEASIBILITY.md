# 07 Options data and execution feasibility audit

Phase 6/7 research round, revision 5, 2026-12-29 (revision 5 corrects the Alpaca and ThetaData rows
and adds the leakage rule in 7.2, see CORRECTIONS_2026-12-29_REV5.md; sections 1-6 are revision 1; section 7 is new
and replaces the source table and the E7-1/E7-2 archive plan where they disagree). Tags: [E] published fact (checked = provider or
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
| Yahoo Finance option chains | Current chains with IV per contract | Unofficial, no licence for redistribution, can break without notice; blocked here | **Revision 4: excluded.** Yahoo's terms forbid collecting data "using any automated means" without prior permission (section 7.1). Revision 1's "fine for personal research snapshots" is withdrawn |
| Cboe delayed quotes pages | Delayed chain for listed names and indexes | Manual or scraped; terms of use apply | **Revision 4: excluded for any collector.** Cboe's site terms allow viewing and one personal copy and forbid storing the materials "in an electronic retrieval system" without written consent (section 7.1). Manual viewing only |
| DoltHub `post-no-preference/options` repository | Community-maintained daily option data, published since April 2021 per the maintainer's blog post of 2024-09-27 [E, checked blog] | Schema, coverage, licence and survivorship not stated in the post; blocked here | **Mac check first.** If usable, it is the only free history found |
| Earnings calendars (Nasdaq, company IR pages) | Event dates | Free | Usable |
| Our own snapshot archive | Whatever we save daily from the sources above | Starts on the day we start; forward only | Recommended (E7-1) |

### 2.2 Paid (history)

| Provider | Offering and published price | Notes |
|---|---|---|
| ThetaData | Options plans on the pricing page 2026-12-29: Value $40/month (6 years of history), Standard $80 (10 years, tick, full OPRA NBBO), Pro $160 (14 years). Revision 1 said "no free tier listed"; that was wrong: the subscriptions page lists a Free tier with end-of-day options data (section 7.1) [E, checked] | Cheapest credible full history found |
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


## 7. Revision 4: terms of use, data acquisition plan and retention

Rechecked on 2026-12-29 from the providers' own pages (read through a fetch service; nothing was
downloaded from the data hosts, which still refuse this environment). **Verified** below means the
statement was read on the provider's own page today. **Untested** means nobody has tried it: it
needs a check from Brian's Mac before any experiment relies on it.

### 7.1 What each source's terms and documents say

| Source | What the provider's page says | Use in E7-1/E7-2 |
|---|---|---|
| Cboe delayed quote tables (cboe.com) | Site terms (last updated 2022-11-16): you may "view, print and download one copy of the Materials for your personal non-commercial use" and may not "store either in hard copy or in an electronic retrieval system" without prior written consent; materials are "not intended for trading purposes". The Use of Cboe Content page requires a signed licence for any use of Cboe data [E, verified] | **Excluded** from any collector or archive. Manual viewing only. Revision 1 listed it as a source "manual or scraped"; scraping is withdrawn |
| Yahoo Finance | Terms of Service section 2(d): no access or collection of data "using any automated means, devices, programs... robots, spiders, scrapers, data mining tools... for any purpose without our express, prior permission" [E, verified] | **Excluded** |
| Alpaca, Basic (free) plan | Options feed is the "Indicative Pricing Feed": "a free derivative of the original OPRA feed"; "the quotes are not actual OPRA quotes, they're just indicative derivatives"; indicative trades are delayed 15 minutes. Historical options data only "since February 2024" [E, verified]. On Basic the restriction on the "latest 15 minutes" means the most recent 15 minutes are withheld, not that history is limited to 15 minutes (revision 4 read it the wrong way round; corrected in revision 5) [E, verified]; 200 historical calls a minute. A public forum report says historical option quote requests returned HTTP 404 on a free account [E, unverified forum post]: whether Basic returns historical option bid/ask at all needs an account test. Since 2026-11-10 the API defaults to OPRA only for accounts with a real-time subscription and a signed OPRA agreement, otherwise to indicative [E, verified] | Allowed through the API on Brian's own account (the API is the provider's intended interface). **But indicative quotes are not exchange quotes**, so an implied move computed from them is a model of the market's forecast, not the market's forecast. Usable for E7-1 (descriptive) only after the audit in 7.3; **not** accepted as the primary benchmark for E7-2 unless the audit shows indicative mids sit inside a closing OPRA-sourced bid/ask on almost every event (7.3) |
| Alpaca, Algo Trader Plus | $99 a month; OPRA real-time feed, no history restriction [E, verified] | Paid. Not proposed; listed as the fallback if free data fail and Brian decides to pay |
| ThetaData, Free tier | End-of-day options data, 1-day delay, history from 2023-06-01 (the page also says "1 year of free historical EOD"), about 20-30 requests a minute; quotes, open interest and Greeks only on paid tiers; requires the Theta Terminal running locally [E, verified]. The EOD endpoint's documented schema has bid, ask, sizes and exchanges, a `created` time and a `last_trade` time; "Theta Data generates a national EOD report at 17:15 ET each day" and "the quote in the response represents the last NBBO reported by OPRA at the time of report generation" [E, verified on the API docs]. There is no timestamp on the quote itself. Whether the Free tier returns the quote fields (the pricing page lists quotes as paid), and the licence for a private archive, need an account test [untested] | **Candidate primary source for E7-2 event-eve snapshots, untested.** Needs: field list, closing bid/ask present, terms that allow a private archive, behaviour at 20 requests a minute for about 27 names |
| Massive (formerly Polygon), Options Basic | $0 a month, end of day, 2 years of history, 5 API calls a minute, individual use; no quotes listed (aggregates only); quotes start at Options Advanced, $199 a month [E, verified] | Cross-check only (closing trade prices, not bid/ask). Not enough for an implied-move benchmark |
| Tradier | Real-time options data only for Tradier brokerage account holders; sandbox delayed 15 minutes, no Greeks; data use "must be in connection with your trading activity at Tradier"; research and backtesting described as outside the intended use [E, verified] | **Excluded** for a research archive |
| Schwab Trader API | Needs a Schwab brokerage account and developer approval; the developer terms sit behind a sign-in and could not be read here | **Untested.** Usable only if Brian has an account and the terms, read by him, allow a private research archive |
| DoltHub options repository | Community data, licence and survivorship unknown (section 2.1) | Untested; cross-check only even if usable |

### 7.2 Archive horizon: the revision 3 inconsistency, resolved

Revision 3's E7-1 kept a 12-month daily archive while E7-2 needs at least 12 scored earnings
seasons (about three years) of event-eve snapshots. Revision 4 judges E7-2 after two burn-in
seasons and 16 scored seasons, 18 seasons in all, about 4.5 years (doc 12). The two needs are now
separate:

| Archive | What is kept | How long | Size |
|---|---|---|---|
| E7-1 daily archive | One end-of-day chain snapshot a day for the E6-1 universe | 12 months, then reviewed; continued only if option fields changed card decisions | Small (tens of MB a year) |
| E7-2 event archive | For each event: the chain at the window's starting close (two expiries, all strikes within 0.7-1.3 of spot), the underlying's close before and after, the announcement time and source, the exclusion flags | For the whole of E7-2, 18 seasons (about 4.5 years), and kept for 2 years after the final gate so the result can be audited | About 27-50 names x 4 events x 2 snapshots a year: very small |

The E7-2 archive runs on its own, needs no daily collector, and does not end when E7-1 ends.

**Post-announcement leakage (revision 5).** ThetaData's EOD quote is the last NBBO at 17:15 ET,
after the 16:00 close and after most after-close earnings releases (typically 16:00-16:30 ET).
Equity options stop trading at 16:00, but quotes can still be updated or withdrawn after the
close, and the record carries no quote timestamp to show when the NBBO was set. So for an
announcement after the close on day D, the day-D EOD record may already reflect the news.
Until an account test shows the quote time on known announcement days, E7-2 uses the day D-1
EOD record for after-close announcements and day D-1 for before-open announcements on day D, and
treats the D record as contaminated. This costs one day of time decay in the implied move, which
the E7-2 null tests absorb (doc 12).

### 7.3 Acquisition plan and quality checks (none of this has run)

1. **Mac check (Brian, about 30 minutes, needs his yes):** for 5 names, pull one end-of-day
   options record from ThetaData Free and the Alpaca indicative snapshot at the same close. Record:
   fields present, bid/ask present, timestamp, rate limits met. Read each provider's licence for a
   private archive. Revision 5 adds: one Alpaca historical option quote request for a date at least
   a week back (does Basic return it or 404?), and for 3 past after-close earnings days, the
   ThetaData EOD record on day D versus D-1 (does the day-D NBBO already show the post-announcement
   move?).
2. **Primary source for E7-2's market forecast:** the first source that passes step 1 with closing
   bid and ask, in this order: ThetaData Free; Schwab Trader API if Brian has an account and its
   terms allow it; Alpaca indicative only if the step 4 agreement test passes.
3. **Per-snapshot filters** (doc 12): zero bid, ATM spread above 25% of mid, quote older than the
   underlying's close by more than 15 minutes, crossed quotes, put-call parity residual at the ATM
   strike above 2% of the option price, non-monotone call prices across strikes. Failures are
   excluded before outcomes are known and counted.
4. **Indicative-feed agreement test (only if Alpaca indicative is to be used for E7-2):** over the
   first 40 events, the implied move from indicative mids must be within 5% (relative) of the move
   from the primary source's closing bid/ask mids on at least 90% of events. Otherwise indicative
   data are descriptive only.
5. **Retention and storage:** raw snapshots private (Brian's Mac plus a private Drive copy); only
   hashes and derived statistics in the public repository; no raw provider data published. Nothing
   on the GCP system.
6. **Fallbacks, in order:** (a) a narrower E7-2 using only names whose free end-of-day data pass;
   (b) E7-1 descriptive only, E7-2 not started; (c) paid data (Alpaca Algo Trader Plus $99 a month,
   ThetaData Value $40 a month), which needs Brian's separate decision and is not proposed.

### 7.4 What is verified and what is not

| Statement | Status |
|---|---|
| Cboe site terms forbid storing materials in an electronic retrieval system without consent | Verified 2026-12-29 |
| Yahoo terms forbid automated collection without permission | Verified 2026-12-29 |
| Alpaca free options data are indicative, not OPRA; history since Feb 2024; OPRA needs the $99 plan and the OPRA agreement | Verified 2026-12-29 |
| ThetaData has a free end-of-day options tier | Verified 2026-12-29 (fields and licence untested) |
| ThetaData EOD quote = last OPRA NBBO at 17:15 ET, no quote timestamp | Verified on the API docs 2026-12-29 |
| ThetaData Free returns bid/ask in the EOD record | **Needs account test** |
| Alpaca Basic returns historical option quotes (one forum report of HTTP 404) | **Needs account test** |
| Alpaca "latest 15 minutes" restriction = most recent 15 minutes withheld | Verified 2026-12-29 (revision 4 misread it) |
| Any free source supplies usable closing bid/ask for 27 names on event eves | **Untested** |
| Indicative mids are close enough to exchange mids for an implied-move benchmark | **Untested** (step 4) |
| Schwab Trader API terms allow a private research archive | **Untested** |
