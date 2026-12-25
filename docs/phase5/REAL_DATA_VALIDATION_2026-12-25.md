# Real-data validation, 2026-12-25 (read-only; retrospective reconstruction)

Run by Brian on his Mac with `scripts/ops_validate_real_data.py` at commit 02cf7a1, Tiingo free
tier, 2026-12-25 21:27 UTC (a market holiday; the last completed session was the 2026-12-24
early close). The summary below is the script's own output, which contains no prices. Raw data
and the reconstruction ledger stay in Brian's private directory. These records are a
reconstruction, not forward observations.

- Window 2026-10-10 to 2026-12-24; 11 requests; overall **PASS**.

| Symbol | Bars | Missing sessions | Latest bar | Sessions behind | Dividends | Splits | Problems |
|---|---|---|---|---|---|---|---|
| SPY | 53 | 0 | 2026-12-24 | 0 | 2026-12-18 | none | none |
| EFA | 53 | 0 | 2026-12-24 | 0 | 2026-12-15 | none | none |
| IEF | 53 | 0 | 2026-12-24 | 0 | 2026-11-02, 2026-12-01, 2026-12-18 | none | none |
| GLD | 53 | 0 | 2026-12-24 | 0 | none | none | none |

Error paths: unknown ticker → HTTP 404 raised; future window → 0 rows; bad token → HTTP 403
raised.

Replay through P0, P1, P2 (25 sessions, 2026-11-19 to 2026-12-24): all runs exited 0;
204 records; 0 corporate-action corrections; 0 audit problems; data complete for all 25
sessions; no alerts. Decisions: P0 24 HOLD / 1 TRADE (initial purchase); P1 23 HOLD / 2 TRADE
(initial purchase and the 2026-12-01 monthly rebalance); P2 23 HOLD / 2 TRADE (the first two
monthly tranches). These counts match each strategy's schedule.

## What this run verifies

- Free-tier access for all four ETFs; raw OHLCV, adjusted fields, dividend cash and split
  factor present; bars aligned with the NYSE calendar (no missing or extra sessions, the
  2026-12-24 early close included).
- Dividends arrive as `divCash` on the ex-date and the adjusted series moves only on those
  dates, so the shadow books receive them (five dividends across SPY, EFA and IEF in the window).
- Provider errors surface as exceptions the runner treats as missing data.
- The full shadow pipeline runs on real bars and its audit recomputes every book and decision.

## What it does not verify

- **Same-evening publication time.** The data was fetched the day after the last session, so
  this run does not show how soon after the close Tiingo publishes. The runner's first attempt
  is close + 120 min with retries to next open − 60 min. Correction (2026-12-25, later the same
  day): an earlier version said the first week of VM runs before 2027-01-04 would show this.
  It would not have, because before `start_session` the runner logs `nothing_to_do` and
  fetches nothing. A read-only publication probe now fills that gap: on those pre-start runs
  it notes when each ETF's bar first appears and writes only `state/probe/publication.jsonl`,
  never the ledger (`src/pts/ops/probe.py`, `ops_run.py probe-report`,
  DEPLOY_RUNBOOK_MAC step 13). Until the probe has a few sessions, this stays unverified.
- A real split (none in the window); covered by synthetic tests only.

## Addendum (rev 3 acceptance criteria)

The second review found that the script's overall PASS could also be reached with no data
(one symbol or all four empty, every portfolio SKIP). The script now fails in those cases and
writes a "Why it failed" section ([CORRECTIONS_2026-12-25b.md](CORRECTIONS_2026-12-25b.md) §2).
The Dec 25 run above meets every new criterion: 53 bars and 0 sessions behind for each symbol,
25 complete sessions (minimum 20), and each of P0, P1 and P2 evaluated with at least one trade
and no SKIP or MISSED. Its PASS stands. This was checked against the pasted summary, not rerun.
