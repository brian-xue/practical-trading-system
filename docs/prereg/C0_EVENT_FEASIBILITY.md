# C-0: event information feasibility (pre-registration)

Status: fixed 2026-12-17, before the first run. Pipeline measurements only. No price or return
is read, so C-0 is not a trial and adds no ledger row.

## Question
How many events of each kind exist for S&P 500 companies, how precisely are they dated, and can
the surprise and insider measures be built point in time? The answer sets the statistical power
of any C-1 pilot before returns are looked at.

## Sample and window
S&P 500 member companies from the XBRL CIK map. Events 2009-01-01 to 2021-12-31; insider history
from 2006 for the routine / opportunistic classification. Nothing from 2022-2026 is read.

## What is measured
1. 8-K item families (new item numbering, from 2004-08-23): material agreement (1.01),
   termination (1.02), bankruptcy (1.03), acquisition or disposal (2.01), new obligation
   (2.03/2.04), restructuring or impairment (2.05/2.06), listing or auditor (3.01/4.01),
   non-reliance (4.02), management change (5.02). Counts in total and by year, share filed
   together with an earnings item 2.02, share accepted after the close.
2. Item 5.02 text: a fixed-seed sample of 200 filings, classified by simple rules into top
   officer departure, other departure, appointment only, or unclear. Measures how often the
   item code alone hides the event that matters.
3. Insider trades from the SEC Form 3/4/5 data sets: open-market purchases and sales, the
   Cohen-Malloy-Pomorski (2012) routine / opportunistic split using only earlier years, and
   purchase clusters (at least 3 insiders within 30 days). The 10b5-1 flag exists only from
   April 2023, so it is not used.
4. Standardised unexpected earnings (seasonal random walk, 8-quarter window, at least 4) from
   first-reported XBRL diluted EPS, with derived fourth quarters. Reports coverage, derived-Q4
   share, and the gap from the earnings 8-K to the 10-Q or 10-K that carries the XBRL value
   (the XBRL value is known only from that later date).
5. A minimum detectable effect for each event family: 2.8 x 8% monthly-equivalent abnormal
   return volatility x 1.5 (clustering allowance) / sqrt(n). This is an assumption to size the
   pilot, not a result.

## Pass criteria for a family to enter C-1
- At least 300 events in 2009-2021, and a minimum detectable 21-day abnormal return of at most
  1.0%.
- Event date known from the acceptance timestamp for at least 99% of events.
- For SUE: coverage at least 70% of member-quarters, with the XBRL filing date used, never the
  earnings 8-K date.
- For item 5.02: the rule classifier agrees with a hand read of 30 filings at least 25 times.

## Differences from Stage 1 H-4
H-4 tested broad 8-K and Form 4 signals over short horizons and found nothing. C-1 is admitted
only for a materially different hypothesis: opportunistic insiders (not all insiders), clustered
purchases, SUE from first-reported XBRL, and 5.02 departures of top officers read from the text.

## Amendment 1 (2026-12-17, before the first run): dependence among events

Added at Brian's request, still with no price or return read. For each 8-K family, earnings 8-Ks,
opportunistic insider purchases, insider purchase clusters and the SUE quarters, the report adds
(`pts.features.event_dependence`):

- events per issuer, and the share of events whose 21-session forward window overlaps another event
  of the same issuer;
- events per first-tradable session (mean, 90th percentile, maximum, weighted cluster size), the
  share on sessions with 5 or more events and the share on the 10 busiest sessions;
- calendar months with events and the share of months with fewer than 10 (a calendar-time portfolio
  needs names every month);
- design effects: date clustering 1 + (m_w - 1) rho for an assumed same-day correlation of abnormal
  returns rho in {0.02, 0.05, 0.10}; same-issuer overlap 1 + 2P/n from the summed window overlap;
  combined additively; the effective sample and the minimum detectable mean 21-session abnormal
  return (z 2.8, sigma 8%) under each;
- sector concentration by current SIC division (descriptive only; current SIC, not as-of) and size
  concentration by quintile of the last total assets filed before the event;
- for each 8-K family, the share filed with or within a day of an earnings 8-K from the same issuer;
- timestamp quality: missing acceptance time, date-only times, after-16:00 and after-17:30 shares,
  filings dated on non-session days; insider events are dated to the day only and are used from the
  next session;
- missing events: member-years with no 8-K, and with fewer than three earnings 8-Ks.

The correlations are planning assumptions. C-1 would estimate them, and would use calendar-time
portfolios and issuer- and date-clustered (two-way) errors with a block bootstrap as a check.

## Amendment 2 (2026-12-17, after the first run, before any hand read; no prices or returns read)
The first run's item 5.02 sample gave 102 top departures, 97 other departures and 1 appointment out
of 200. Reading the code showed why: revision 1 searched the first 20,000 characters of the whole
filing, and the item's own heading ("Departure of Directors or Certain Officers ...") matched every
5.02 filing as a departure, so the labels only said whether "CEO" or "CFO" appeared anywhere.
Revision 2 (`classify_502`, tests in `tests/test_c0_item502.py`):
- reads only the Item 5.02 body, up to the next item heading or the signatures, with the heading
  removed;
- judges each sentence on its own: a departure sentence beats an appointment sentence, and the
  label is "top" only when that sentence names the CEO or CFO role;
- ignores "retirement plan" style phrases and "named executive officers";
- adds `compensation_or_other` and `no_item_body`.
The rerun (`--only-502`) writes revision 1 and revision 2 labels for the same fixed-seed sample of
200, and a spot-check sheet of 30 of them (public SEC text) in `reports/c0/`. The pre-registered
admission test is unchanged: revision 2 must agree with the hand read on at least 25 of 30. If it
does not, item 5.02 stays out of C-1; the classifier is not refitted against the same 30.
The first run's report is kept as written.
