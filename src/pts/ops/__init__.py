"""Phase 5: continuous shadow operation and the offline paper-trading path.

Modules:

- ``calendar``: XNYS sessions, early closes, data readiness and decision deadlines.
- ``ledger``: append-only, hash-chained record store with idempotent keys and a run lock.
- ``data``: market data sources (Tiingo raw end-of-day, replay) and session validation.
- ``book``: portfolio books rebuilt from the ledger (event sourced).
- ``strategies``: P0 buy and hold, P1 fixed-weight monthly rebalance, P2 dollar-cost averaging.
- ``risk``: decision-time checks and the halt switch.
- ``execution``: simulated next-open fills for the shadow books.
- ``runner``: the daily state machine (data -> settle -> mark -> decide -> report).
- ``report``: daily decision and portfolio reports.
- ``broker``: broker interface, mock broker, Alpaca paper adapter (guarded), order manager.

Nothing here places a real order. See docs/phase5/ARCHITECTURE.md.
"""
