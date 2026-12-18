# H-E2: material agreements reaction-continuation spread — forward specification, revision 2

Status: **FROZEN 2026-12-18** (specification text, approved by Brian 2026-12-18 15:09Z; its SHA-256
is in the `C1-freeze` ledger row). The forward-registry entry (`scripts/forward_registry.py freeze`)
and the collector are not started: both still wait for Brian's approval, with activation proposed
for 2027-02-01. Revision 2 (2026-12-18) answers
Brian's 05:31Z brief: one set of timing definitions shared with the historical counts and the
collector (section 2), late-discovered filings kept out of the primary record (section 3), and the
power limits (section 8). Written before any historical return of material agreements is read;
revision 1 (main cf63d78) is kept in git history and on Drive as `H_E2_FORWARD_SPEC_v1_superseded.md`.
Once frozen with `scripts/forward_registry.py freeze`, this file's hash is recorded and it may not
change; a change is a new version with its own record. Historical spread analysis on 2017-2021, if
run, is exploratory and may not change this file.

## 1. Universe and membership

S&P 500 members on the filing date, from the membership source in force at activation (fja05680
history updated from index announcements, cross-checked with the current constituents list). A
company joins or leaves the universe on the announced effective date.

## 2. Signal, timing and availability

- **Event.** Original 8-K with item 1.01, core subset (no co-filed 2.03, 2.01, 5.02 or 2.02), one
  event per issuer per first market response session.
- **Timing.** All times New York, XNYS calendar with early closes. Computed by
  `src/pts/data/edgar.py::event_timeline(estimand="reaction")`, the same function that produced the
  historical feasibility counts (`scripts/c0_eligible_power.py`) and that the collector will call:

| Field | Definition |
|---|---|
| `announcement_timestamp` | EDGAR acceptance time (UTC as validated in C-0, converted to New York) |
| `first_market_response_session` | the acceptance day if accepted before that day's close (13:00 on early-close days), otherwise the next session |
| `first_executable_open` | the first 09:30 open at least 30 minutes after acceptance (reported; not used by this rule) |
| `reaction_window_start` | the session before the first market response session; the window starts at its close |
| `reaction_window_end` | the session after the first market response session; the window ends at its close |
| `signal_available_timestamp` | the close of `reaction_window_end` plus 60 minutes (the completed daily bar must be downloaded) |
| `portfolio_entry_session` | the first open after `signal_available_timestamp` (the session after `reaction_window_end`) |
| `portfolio_exit_session` | entry session + 20; exit at its close (21 sessions held) |

  The reaction window is anchored to the first session in which the market could respond, so a
  filing accepted Monday at 11:00 has a window from Friday's close to Tuesday's close and enters
  Wednesday's open; one accepted Monday at 17:00 has a window from Monday's close to Wednesday's
  close and enters Thursday's open. The trade always waits for the completed window.
- **Why revision 1 changed.** Revision 1 defined the first tradable session as "the first 09:30
  open at least 30 minutes after acceptance". The historical count code anchored the window to the
  first market response session instead (an intraday filing's own afternoon is part of its
  reaction), so the two disagreed for filings accepted between 09:00 and the close. The historical
  definition is kept because it matches Brian's preferred convention; the counts in section 8 do
  not change (`tests/test_c0_eligible_power.py` checks the shared function against the earlier
  session rules), and only this document's wording was wrong. Tests in
  `tests/test_event_timeline.py` cover pre-market, just before the open, intraday, just before the
  close, after hours, Friday and weekend, exchange holidays, early closes and both daylight-saving
  transitions.
- **Earnings exclusion.** No event if an earnings 8-K (2.02) of the issuer was accepted no earlier
  than one day before the filing's acceptance and is itself tradable by the entry session (its own
  first executable open, 30-minute delay, on or before the entry open), as in the historical
  counts (`eightk.earnings_known_at_entry`).
- **Reaction.** Stock close-to-close return over the window minus SPY's return over the same
  closes. Bars are required on `reaction_window_start`, `reaction_window_end` and the entry session
  (all known before entry). Zero reactions are skipped.
- **Signal.** Long if the reaction is positive, short if negative. Fixed; no parameter is fitted.

## 3. Data, restatements and the primary record

- **Sources.** EDGAR daily filing index and submissions (free), Alpaca daily bars (split- and
  dividend-adjusted), fetched on Brian's Mac.
- **Primary executable record.** An event enters the primary record only if the collector wrote it
  (event, reaction, direction) after `signal_available_timestamp` and before the open of
  `portfolio_entry_session`, as shown by the append-only record's own timestamp and hash chain
  (FORWARD_EVALUATION section 5).
- **Late or missed events.** A filing the collector first sees after the entry open (a missed run,
  a late EDGAR index, a membership change learned later) never enters the primary record, even with
  its original timestamps. It goes to a separate diagnostic record, labelled late, with the time it
  was found. The diagnostic record is reported beside the primary one and never pooled with it.
- **Restatements.** A later vendor correction is logged and the original record kept
  (FORWARD_EVALUATION section 10).

## 4. Fitting

None. The rule has no fitted parameters.

## 5. Decisions and execution

Entry at the open of `portfolio_entry_session`; hold 21 sessions; exit at the close of the 21st.
Each event has the same notional. A position whose stock stops trading is valued by the exit
classes of `C1_PRIMARY_FAMILY.md` section 3 (no entered position is removed because its exit price
is missing).

## 6. Benchmark and costs

ETF-hedged long-short, benchmark zero: the long leg and the short leg are each hedged with SPY of
equal notional. Costs: 3 bps half spread per side plus square-root impact (coefficient 0.1), 1 bp
per side on SPY, short borrow 0.3% a year. Each look also reports twice the cost and the
break-even cost.

## 7. Primary metric and test

Primary: mean per-event spread return (long events' hedged return minus short events' hedged
return), aggregated by event month, net of costs; Newey-West t with lag 3, against zero. Economic
margin ±0.5% per event for the equivalence test. Secondary: hit rate, monthly calendar-time
return, drawdown, cost drag. Sequential error control: O'Brien-Fleming alpha spending over the
scheduled looks (FORWARD_EVALUATION section 9).

## 8. Observations, horizon and power

About 280 core events with a reaction a year (1,395 in 2017-2021 on the patch 1 panel; the count
is unchanged by the timing wording, section 2). Written-rule MDE for a balanced spread is about
0.671 / √n:

| Forward months | Events (about) | MDE |
|---|---|---|
| 24 | 560 | 2.8% |
| 36 | 840 | 2.3% |
| 60 | 1,400 | 1.8% |
| 120 | 2,800 | 1.3% |

The forward record can confirm only a large continuation, and only after several years; the likely
outcome at early looks is inconclusive, and it will be reported that way. No other research track
waits for H-E2 to reach significance.

## 9. Scheduled looks

Every January from the first January with at least 36 months of events, up to 10 years, with the
O'Brien-Fleming alpha spending of FORWARD_EVALUATION section 9. Outcomes: confirmed, equivalent to
no edge, harmful, or inconclusive (section 9.3). Between looks only operational checks run
(collector ran, records written on time, counts by day); they read no performance.

## Activation

Proposed 2027-02-01, so that the forward event collector (`scripts/forward_8k.py`, written on the
same `event_timeline`, tested and committed before then) can run first. Nothing is frozen or
activated until Brian approves. Freeze command, once approved:

```
uv run python scripts/forward_registry.py freeze --strategy HE2 --version v1 \
    --signal he2_ma_reaction_spread_v1 --spec docs/prereg/H_E2_FORWARD_SPEC.md --activate 2027-02-01
```
