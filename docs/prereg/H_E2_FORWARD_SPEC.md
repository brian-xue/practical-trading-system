# H-E2: material agreements reaction-continuation spread — forward specification (proposal)

Status: **proposal for Brian's review. Not frozen.** Written 2026-12-18, before any historical
return of material agreements is read. Once frozen with `scripts/forward_registry.py freeze`, this
file's hash is recorded and it may not change; a change is a new version with its own record.
Historical spread analysis on 2017-2021, if run, is exploratory and may not change this file.

## 1. Universe and membership

S&P 500 members on the filing date, from the membership source in force at activation (fja05680
history updated from index announcements, cross-checked with the current constituents list). A
company joins or leaves the universe on the announced effective date.

## 2. Signal and availability

- Event: original 8-K with item 1.01, core subset (no co-filed 2.03, 2.01, 5.02 or 2.02), one event
  per issuer per session; no earnings 8-K of the issuer accepted from one calendar day before the
  filing up to the reaction window's close.
- Timing: acceptance time from EDGAR (UTC, as validated in C-0); first tradable session = first
  09:30 open at least 30 minutes after acceptance, XNYS calendar.
- Reaction: return from the close before the first tradable session to the close one session after
  it, minus SPY's total return over the same closes. Zero reactions are skipped.
- Signal: long if the reaction is positive, short if negative.
- Record: written after the reaction window closes and before the next open (FORWARD_EVALUATION
  section 5).

## 3. Data and restatements

EDGAR daily filing index and submissions (free), Alpaca daily bars (split- and dividend-adjusted),
fetched on Brian's Mac. A later vendor correction is logged and the original record kept
(FORWARD_EVALUATION section 10); an event missed by the collector is added late with its original
timestamps and flagged.

## 4. Fitting

None. The rule has no fitted parameters.

## 5. Decisions and execution

Entry at the open two sessions after the first tradable session; hold 21 sessions; exit at the
close of the 21st session. Each event has the same notional. A position whose stock stops trading
is valued as in `C1_PRIMARY_FAMILY.md` section 3.

## 6. Benchmark and costs

ETF-hedged long-short, benchmark zero: the long leg and the short leg are each hedged with SPY of
equal notional. Costs: 3 bps half spread per side plus square-root impact (coefficient 0.1), 1 bp
per side on SPY, short borrow 0.3% a year. Each look also reports twice the cost and the
break-even cost.

## 7. Primary metric and test

Primary: mean per-event spread return (long events' hedged return minus short events' hedged
return), aggregated by event month, net of costs; Newey-West t with lag 3, against zero.
Economic margin ±0.5% per event for the equivalence test. Secondary: hit rate, monthly
calendar-time return, drawdown, cost drag.

## 8. Observations, horizon and power

About 270 core events with a reaction a year (1,359 in 2017-2021). Written-rule MDE for a balanced
spread is about 0.671 / √n:

| Forward months | Events (about) | MDE |
|---|---|---|
| 24 | 540 | 2.9% |
| 36 | 810 | 2.4% |
| 60 | 1,350 | 1.8% |
| 120 | 2,700 | 1.3% |

So the forward record can confirm only a large continuation within ten years. The likely outcome at
early looks is inconclusive, and it will be reported that way.

## 9. Scheduled looks

Every January from the first January with at least 36 months of events, up to 10 years, with the
O'Brien-Fleming alpha spending of FORWARD_EVALUATION section 9. Outcomes: confirmed, equivalent to
no edge, harmful, or inconclusive (section 9.3). Between looks only operational checks run.

## Activation

Proposed 2027-02-01, so that the forward event collector (`scripts/forward_8k.py`, to be written,
tested and committed before then) can run first. Freeze command, once approved:

```
uv run python scripts/forward_registry.py freeze --strategy HE2 --version v1 \
    --signal he2_ma_reaction_spread_v1 --spec docs/prereg/H_E2_FORWARD_SPEC.md --activate 2027-02-01
```
