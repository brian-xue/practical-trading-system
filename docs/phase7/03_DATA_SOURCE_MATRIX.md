# 03 Option data sources: what each offers and allows

Read 2027-01-01. Prices and terms change, so check them again before signing up.

**Status words.** *Documented*: stated on the provider's own site. *Tested*: nothing in this file,
because the services can't be reached from this research environment. *Open*: depends on an account
or an answer from the provider. "●" read by the author of this report, "○" read by a research helper.

## Result

| Use | Best free candidate | Fallback | Avoid |
|---|---|---|---|
| E7-1, a card snapshot per report | **MarketData.app Free** | A broker API Brian already has access to (Schwab or Public.com), terms permitting | Yahoo, Nasdaq and Cboe web pages |
| E7-2, event archive | MarketData.app Free, weekly names only | ThetaData Value ($40 a month, quote times from 2020) or a one-off purchase | ThetaData Free daily record for after-close reports |

Nothing paid is recommended. The fallbacks are listed so the options are known.

## Free or already-available sources

| | MarketData.app Free ● | ThetaData Free ● | Alpaca Basic ● | Massive Basic ○ | Schwab API ○ | Public.com API ● |
|---|---|---|---|---|---|---|
| Bid and ask | Yes, with sizes | Yes, with sizes and conditions | Modified "indicative" quotes, not the market's best bid and ask | No | Yes | Yes, with sizes |
| Quotes or trades | Quotes, last, volume | Quotes and trades | Quotes and trades, altered or delayed | Trade-based daily bars | Quotes and trades | Quotes, last |
| Volatility, open interest | Both | Neither in this record | Volatility yes, open interest no ○ | No | Both | Both |
| History | 1 year | From 2023-06-01 on one page, "1 year" on another | Altered data from February 2024; past option quotes not confirmed | 2 years | None | None |
| Time stamp | One per chain, **documented as 16:00 on the day** | Record made about 17:15, **no quote time** | Per quote | Bar time | Per quote, in documents we couldn't open | Separate bid and ask times |
| Delay | 24 hours; yesterday's record from 9:30 next trading day | 1 day | Indicative in real time | End of day | Real time if entitled | "Real time" |
| Limits | 100 credits a day; a past chain costs 1 per 1,000 contracts | 20 or 30 requests a minute; pages differ | 200 a minute | 5 a minute | 120 a minute, second-hand | Not found |
| Needs | Free account | Free account and a local program | Account | Account | Brokerage account, app approval, sign-in every 7 days (from a third-party package's notes) | Brokerage account |
| Personal research | Allowed, non-professional | Allowed | Allowed | Allowed | Open | Personal, non-commercial |
| Keeping the data | May store, use and back up while the account is open; not shareable | Delete within 30 days of ending | Open | Delete within 30 days of ending ● | **Open** | **Open** |
| E7-1 | **Good on paper** | Second source for cross-checks | No | No | Possible | Possible |
| E7-2 | Good on paper | No for after-close reports | No | No | Only by recording forward | Only by recording forward |

**Two consequences for us.** A MarketData.app file can't go in the public repository or a shared
Drive folder. And "24 hours delayed" means the record for an after-close report on day D arrives the
next morning, after the stock has reacted. For a decision *before* an after-close report, use
the D-1 record, or read the chain by hand on a broker's screen. Before a morning report on day D, the
last record that has arrived is from D-2, so a hand reading is better still.

## Paid sources, for reference only

| Source | What it adds | Cost seen | Keeping the data |
|---|---|---|---|
| ThetaData Value ● | Quotes at a chosen minute with times, from 2020 | $40 a month | Delete within 30 days of ending |
| MarketData.app Starter ● | 15-minute delay, 5 years | $30 a month, or $12 a month paid yearly | Delete when the plan ends |
| Massive Advanced ○ | Real quotes | $199 a month | Delete within 30 days of ending |
| Alpaca Plus ● | Real OPRA quotes | $99 a month | Open |
| Databento ○ | OPRA from 2013, one-minute best quotes | Pay per use, $125 starting credit | Open |
| ORATS ○ | Near-close history, 14 minutes before the close | $99 a month, or about $599 once | Open |
| EODHD ○ | Daily chains with bid and ask dates | $29.99 a month | Open |
| IBKR ○ | Live quotes, no quote time, no expired contracts | $1.50 a month exchange fee, with an account | Open |
| FirstRate, Cboe DataShop ○ | Purchased files | Not shown, or high | Open |

## Ruled out

| Source | Reason |
|---|---|
| Yahoo, Nasdaq and Cboe delayed pages, by program | Terms prohibit it, or manual viewing only |
| Tradier, tastytrade | Terms don't fit research or data collection ○ |
| DoltHub option dataset | Licence and origin unclear |
| OptionsDX free files | Too old for our use ○ |
| WRDS / OptionMetrics | University access only |
| Webull, Robinhood | No usable official documentation found |
| Options Clearing Corporation volume | Volume and open interest only, with conflicting terms |

## Market facts that affect any source ●

- **New 16:00-16:15 session.** From 2026-10-19 Cboe trades options on 24 stocks and five funds until
  16:15. The stocks include Apple, NVIDIA, Tesla, AMD and Netflix. Ask any provider whether its
  "close" includes those minutes.
- **Zero quotes at the close.** For other names the exchange may send a 0 x 0 quote when regular
  trading ends. A record taken after 16:00 can hold these in place of the last real quote.
- **Monday and Wednesday expiries** now exist for a few very large companies. Under that rule the
  exchange would not list one for a day with an after-close report. Most other names have Friday
  weeklies or only monthly expiries.

## If no reliable chain is available

1. **Read it by hand.** Before a report, open the broker's chain and note four prices: the call and
   put nearest the share price for the first two expiries after the report. Three minutes per
   holding, and it is enough for the card. This is also the best plan if the data check fails.
2. **Use past moves alone**, shrunk toward the average. In our model this gives up only part of the
   benefit (document 01, section 9).
3. **Use public volatility indexes** for the market as a whole. They say nothing about one report.

## Open questions, for whoever holds the account

| Question | Source | How to settle it |
|---|---|---|
| Is the 16:00 record unaffected by the 16:15 session? | MarketData.app | Data check, step 4 |
| Are sizes and volatility filled in on the free plan? | MarketData.app | Data check, step 2 |
| Do 24 names fit within 100 credits a day? | MarketData.app | Data check, step 2 |
| When was the quote in the daily record taken? | ThetaData | Ask support |
| May daily option quotes be stored for private research? | Schwab, Public.com | Read the agreement in the account |
| Which fields come back, and are they delayed? | Schwab | One request with Brian's own login |
