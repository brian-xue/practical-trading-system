# Phase 5 — Offline end-to-end rehearsal (2026-12-25)

`uv run python scripts/ops_rehearsal.py --out docs/phase5` → **REHEARSAL PASSED**.
Raw results: `REHEARSAL_RESULTS.json`; example reports: `examples/`.

**Synthetic data.** Bars come from a seeded random walk labelled `synthetic-rehearsal`; the
ledgers are `rehearsal` provenance and every report says so. None of the numbers below is a
market observation or a strategy result.

## 1. Scenario

| | |
|---|---|
| Sessions | 37, 2026-11-16 to 2027-01-08 |
| Timer runs simulated | 142 (several per session at realistic times) |
| Holidays skipped | 2026-11-26, 2026-12-25, 2027-01-01 |
| Early closes | 2026-11-27, 2026-12-24 (data-ready and window times follow the early close) |
| Corporate actions | IEF dividend 12-01; SPY and EFA dividends 12-18; GLD 2:1 split 12-10 |

Injected faults:

| Date | Fault | Expected behaviour | Observed |
|---|---|---|---|
| 11-18 | EFA bar late | retry (75), then complete | ✓ |
| 11-19 | HTTP 503 from the provider | retry, nothing written but attempt events | ✓ |
| 11-20 | GLD missing until after the last attempt | data partial, SKIP, GLD mark carried; later bar recorded as a revision, not rewritten | ✓ |
| 11-24 | IEF bar stale | rejected, retried, then complete | ✓ |
| 12-01 | process killed between two decisions (P0 written, P1 not) | next run resumes, no duplicate | ✓ (exit −9 then 0) |
| 12-01 | paper EFA sell rejected by the broker | recorded final, not retried | ✓ |
| 12-02 | torn ledger line (kill mid-write) | line moved to `*.torn.*`, recovery alert, run continues | ✓ |
| 12-03 | duplicate timer run; a concurrent run while the lock is held | no-op; skipped | ✓ |
| 12-08 to 12-10 | host down past two decision deadlines | 12-08 and 12-09 MISSED; books settle; GLD split applied on catch-up | ✓ |
| 12-15 | HALT switch on | all three HALTED | ✓ |
| 12-16 | EFA negative close, corrected later | rejected, retried, then complete | ✓ |
| 12-17 to 12-22 | broker position drift IEF +5 | mismatch, critical alert, paper orders blocked; operator unblock with a reason | ✓ |
| 2027-01-04 | SPY missing at the last attempt | partial, SKIP; P1/P2 January trades made on 01-05 | ✓ |
| 2027-01-05 | paper IEF reply lost; EFA partial fill 50% | found by query, no second order; partial recorded, expected positions use filled quantity | ✓ |

## 2. Integrity checks

| Check | Result |
|---|---|
| Same scenario twice gives byte-identical ledgers | ✓ |
| Faulted run's keyed records = uninterrupted reference run (shadow 304, paper 98; rerun 2026-12-25 rev 2: 2 more records, the halt on/off events now written by `ops_run.py resume`) | ✓ identical |
| `audit()` recomputes every book and decision from the recorded data | 0 problems |
| Rewriting an existing record with a different payload | refused (`ImmutableRecordError`) |
| Silently editing one order in the file | detected: "record 98: payload hash mismatch"; next run exits 1 with a critical alert |
| Changed config under the same version | exit 1, history unchanged |
| Forward ledger fed synthetic data | exit 1, nothing recorded |

## 3. Decisions recorded

| | TRADE | HOLD | SKIP | MISSED | HALTED |
|---|---:|---:|---:|---:|---:|
| P0 buy and hold | 1 | 31 | 2 | 2 | 1 |
| P1 fixed weight, monthly | 3 | 29 | 2 | 2 | 1 |
| P2 DCA, 12 tranches | 3 | 29 | 2 | 2 | 1 |

Exit codes: 130 × 0, 11 × 75 (waiting for data), 1 × −9 (the simulated kill).

## 4. Paper mirror (P1 through the mock broker)

10 orders submitted, 11 final records (one rejected at submission), 1 timeout resolved by query,
37 reconciliations, 3 mismatches during the injected drift, 1 unblock. End positions: broker
EFA 240 / GLD 24 / IEF 307 / SPY 64; shadow P1 EFA 244 / GLD 51 / IEF 307 / SPY 64. The
differences are the rejected EFA sell, the partial EFA buy and the GLD split, which the mock
broker does not apply (PAPER_TRADING_PATH.md §5).

## 5. Tests

`tests/test_ops_core.py` (19), `tests/test_ops_runner.py` (14, including the full scenario),
`tests/test_ops_broker.py` (14): 47 tests.
