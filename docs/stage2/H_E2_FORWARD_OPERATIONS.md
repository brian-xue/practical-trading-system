# H-E2 forward record: operations

Started 2026-12-18 on Brian's approval (15:46Z). The specification is
`docs/prereg/H_E2_FORWARD_SPEC.md`, frozen (SHA-256 `39b3c225…efff49`, the hash recorded in
ledger row `C1-freeze-0001`). Registry entry: `ledger/forward_specs.jsonl`, strategy HE2, version
v1, signal `he2_ma_reaction_spread_v1`, frozen 2026-12-18 15:48Z, activation 2027-02-01.

This note is about running the collector. It changes nothing in the specification.

## Schedule

| When | What |
|---|---|
| Any time before 2027-01-29 | `uv run python scripts/forward_8k.py record --dry-run`: shows the events for the latest finished trading day, writes nothing (dry runs skip the 17:00-09:30 time check; real runs keep it) |
| Every trading evening from Friday 2027-01-29 | `uv run python scripts/forward_8k.py record`, then commit and push `ledger/forward_hashes.jsonl` the same evening |
| Any time | `uv run python scripts/forward_8k.py verify` |

The run window is from the session's close plus 60 minutes (17:00, or 14:00 on an early-close
day) to 09:30 the next session. The first real run, on 2027-01-29, writes the record for
2027-02-01, the activation date. Before then the script refuses to write.

## What a run does

1. Checks that the frozen spec still has its registered hash and that HE2 v1 is in the registry.
2. Reads the current S&P 500 list from Wikipedia, compares it with the latest fja05680 row
   (differences go into the record), and maps tickers to CIKs with SEC's ticker file.
3. Downloads each member's submissions JSON (main file, about 500 requests at 5 a second) and
   keeps 8-Ks filed in the last 21 days. Acceptance times are read as UTC, as validated in C-0.
4. Selects events with `src/pts/forward_8k.py::candidates`, using `edgar.event_timeline` with the
   spec's settings: item 1.01, member, one filing per issuer per first market response session
   (earliest accepted), core subset, no earnings 8-K known by the entry open.
5. Events whose reaction window ends at tonight's close are due. Their reactions come from Alpaca
   daily closes (split- and dividend-adjusted) minus SPY over the same closes. An event without
   both closes, or with a zero reaction, is skipped with its reason in the record.
6. Writes one record for the next session (empty on a night with no event), privately, with its
   hash in the public log. Records are write-once: a second run the same night stops.
7. Events whose window ended earlier and that no record holds go to the private late list
   (`<private dir>/he2_ma_reaction_spread_v1_late.jsonl`) with the time found. They never enter
   the primary record.

## Choices made in the code, within the frozen text

- **Membership on the filing date.** The collector uses tonight's constituents list for filings
  from the last few sessions. A company that joined or left between its filing and tonight is
  misclassified for that one event. Index changes are announced days ahead and happen about 25
  times a year, so this affects very few events; the record keeps the list differences so it can
  be checked.
- **One event per issuer per session.** The spec's rule (first market response session) is
  applied among all 1.01 filings, keeping the earliest accepted, and the core test comes after.
  The historical counts grouped by first executable open; the two differ only when one issuer
  files two 1.01 8-Ks on either side of a close on the same day.
- **Entry bar.** The spec asks for a bar on the entry session. That bar is not known when the
  record is written, so it is checked when the outcome is valued; an event without it is not
  entered.
- **Share classes.** When an issuer has two member tickers, the first in alphabetical order with
  both reaction closes is used.

## Tests

`tests/test_forward_8k.py`: the evening window (weekday, before the bar is ready, just before and
at the open, weekend with a holiday Monday, early close), the selection steps, the due and late
split, reactions and skips, an earnings 8-K known only after entry not removing an event, the
registry hash check, and the refusal to write before activation.

## Not built yet

Outcome valuation and the scheduled looks. The first look is in January of the first year with
36 months of events (no earlier than January 2030), so there is time to write them against the
spec before any outcome is read.
