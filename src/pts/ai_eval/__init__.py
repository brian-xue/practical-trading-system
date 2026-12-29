"""Small, offline-first harness for the X1, X2 and X6 AI experiments (Phase 6/7 revision 5).

Pieces: ``prices`` (official list prices, 2026-12-29), ``budget`` (hard spending cap and per-call
cost log), ``adapters`` (a deterministic mock and provider adapters that refuse to run unless a
live run is explicitly enabled), ``schemas`` (JSON output schemas and validation) and ``scoring``
(per-field, per-filing and per-event scores with filing-clustered intervals). There is no agent
framework here on purpose: each experiment is one prompt per item and a scorer.
"""
