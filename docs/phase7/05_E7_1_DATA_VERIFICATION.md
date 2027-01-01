# 05 Proposed E7-1 data check, run by hand on the Mac

2027-01-01. **Not going ahead for now: Brian chose hand readings on 2027-01-01
(document 07). Nothing here has started.** It replaces the two-week audit in doc 12
if Brian agrees. It checks whether the data can be trusted. It doesn't test whether options predict
anything, and it stores no returns.

## What it must settle

1. Does the free record hold the last quotes *before* an after-close report?
2. Do weekly-expiry names give a usable event move at least 85% of the time?
3. Which clock does the provider's own volatility use?
4. Do the licence, the daily credits and Brian's time allow it?

## Limits

- Run by hand. No scheduled job, no cloud machine.
- Sessions from 2027-01-04 onward only. The free plan can also return 2026 data, and those dates stay
  locked.
- Files stay in a private folder on the Mac. The provider's terms bar sharing them, so they do not go
  to GitHub or a shared Drive folder. Only the checker's summary may be published, without prices.
- Leave out the Track A companies.
- Brian creates the account and accepts its terms himself, if he wants to. No paid plan.

## Step 0. Decide (15 minutes, no account)

Read the MarketData.app terms on storage and personal use. If anything there is unacceptable, stop
and use the hand reading in document 03.

## Step 1. Pick 24 names in three groups of eight

| Group | Who | Why |
|---|---|---|
| A. Very large | Names in the new 16:00-16:15 session, without Track A companies | Highest risk of quotes from after the news |
| B. Mid-size with weekly expiries | Liquid, outside that session | The normal case for our cards |
| C. Monthly expiries only, or thin | From our own watchlist | Likely to fail; we need to know how often |

Choose names so the ten sessions include at least six "day of an after-close report" records and at
least four "day before a before-open report" records. Late January to mid-February is the best time.

## Step 2. First look (one evening, three names, one session)

Save one chain per group and run the checker. Look for: bid, ask and sizes filled in; volatility
filled in; the time stamp; credits used. If bid or ask is missing on the free plan, stop.

Limit each request to expiries within about 60 days and strikes within 15% of the price, which keeps
a large chain near one credit. At one credit each, 24 names over ten sessions need about 240 credits,
so about three days of the free allowance.

## Step 3. Hand readings (five minutes, on six report days)

At about 15:55 New York time on six after-close report days, write down from a broker's screen the
bid and ask of the call and put nearest the share price, for the first expiry after the report.
This is the only check that can expose a contaminated record, so don't skip it.

## Step 4. Save ten sessions (about three sittings)

History lets the files be fetched afterwards, so no evening routine is needed. Fetch three names
again two weeks later and compare, to see whether the provider revises old records.

A small download command doesn't exist yet. It would be written after a yes, run by hand, and keep
the key outside the repository.

```
python scripts/p7_check_saved_chain.py FOLDER --rate 0.04 --events events.csv --out report.json
```

The checker reads saved files only. It grades each one A, B or F, gives reasons, and reports the
implied move, its error, and which clock the provider's volatility seems to use. Use the current
Treasury bill rate for `--rate`.

## Pass rules

| Gate | Rule | If it fails |
|---|---|---|
| **Time** | On at least 5 of 6 report days, the saved first-expiry straddle is within 10% of the hand reading, and none is more than 15% lower | Use only the record from the day before the report |
| **Source** | At most 1 of 10 sessions fails for everyone | Stop, use hand readings |
| **Group** (A, B, C judged separately) | At least 85% of name-sessions graded A or B, and at most one of eight names below 70% | That group gets no option line |
| **Revision** | Refetched files match within one price tick | Keep the first copy; note it |
| **Effort** | Under four hours in total for Brian | Hand readings for current holdings only |

**Why these numbers.** A record that kept only half of the event variance would show an event move 26%
too small and, with three days to expiry, a straddle about 23% too low [C], so a 10-15% band separates a clean record from a spoiled one. A group whose true usable
rate is 95% passes 99.6% of the time, 90% passes 92%, 80% passes 18% and 70% passes 0.2% [C]. The time
gate is a small sample: six clean days can't rule out a rare fault.

## Timing that matters in use

| Report time | Last free record that arrives before the decision | Better source |
|---|---|---|
| After the close on day D | Day D-1, which arrives at 9:30 on day D | Hand reading on day D |
| Before the open on day D | Day D-2, which arrives at 9:30 on day D-1 | Hand reading in the afternoon of day D-1 |

So for real decisions on current holdings, **a hand reading beats the free file**. The file is for
checking quality, for history and for comparing many names.

## Cost

| | Brian's time [A] | Money |
|---|---|---|
| Steps 0 and 1 | 45 minutes | $0 |
| Step 2 | 30 minutes | $0 |
| Step 3 | 30 minutes | $0 |
| Step 4 and reading the result | 75 minutes | $0 |

About three hours in all.

## After it

- **Pass for group B:** add the card line (document 04, use 1).
- **Time gate fails:** same line, from hand readings or the earlier record.
- **Source fails:** hand readings only, and close E7-1's archive idea for good.

No result here starts E7-2, a collector or a purchase.
