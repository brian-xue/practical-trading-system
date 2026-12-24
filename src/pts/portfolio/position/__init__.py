"""Phase 4.0: closed-loop position management (Experiment 1).

Layers kept separate, as in docs/phase4/POSITION_MANAGEMENT_ARCHITECTURE.md:

- ``arrays``: market paths from the Phase 3 generator, stacked over paths (path-batched).
- ``targets``: target portfolio construction (capped linear by default), a function of
  decision-time information only.
- ``managers``: position managers, which map (actual pre-trade holdings, target, state) to
  requested weights. This is the layer Experiment 1 studies.
- ``sim``: the closed-loop simulator. Decide at the close of t with close-t prices, send share
  orders, fill at the open of t+1 (sells first, buys limited to the cash actually available),
  mark to market at the close of t+1, feed realised holdings back. A per-path reference
  executor with explicit orders checks the vectorised one.
- ``metrics``: wealth, risk, trading and attribution metrics.
"""
