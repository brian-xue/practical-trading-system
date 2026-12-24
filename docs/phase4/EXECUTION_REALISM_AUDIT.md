# Phase 4 — Execution realism and data requirements audit

Status: audit, 2026-12-24. Covers Part 12 of the brief. It asks which Phase 4 strategy families
the current simulator can represent faithfully, and what is the least infrastructure needed for
the rest. It does not propose an exchange simulator.

## 1. What the simulator models today

| Feature | Synthetic harness (`harness/runner.py`) | Stable engine (`portfolio/engine.py`) |
|---|---|---|
| Decision timing | at a close; full set of targets computed before execution (open-loop) | schedule of targets by decision date |
| Fill price | next open (fast mode) | next open or next close |
| Order types | market only | market only |
| Intraday path | none (open, close only) | none |
| Overnight gaps | yes (`open_t = close_{t-1}(1+gap)`) | uses whatever open/close are given |
| Spread / fees | proportional `cost_bps` | `CostModel(half_spread_bps, impact_coef)` |
| Impact | — (fast) / engine | ∝ participation |
| Participation limit | engine mode | yes |
| Whole shares | engine mode | yes |
| No-trade band | — | per-sleeve `band` |
| Missing / stale prices | synthetic paths have none | `PricePolicy`: carry up to 5 sessions, then error; no trade without a fill price |
| Delisting, total loss | dead assets (zero open) cannot trade | `delistings` (value 0 = worthless) |
| Cash interest | yes | yes |
| Cash reservation for pending orders | not needed (no resting orders) | not needed |
| Corporate actions | synthetic prices are total-return | relies on adjusted input prices |
| Partial fills | — | participation-limited fills, shortfalls recorded |

## 2. Requirements by strategy family

| Family | Needs | Current support | Minimum addition |
|---|---|---|---|
| Partial adjustment, bands, hysteresis | position state; market orders at next open | **no** (open-loop) | closed-loop runner (architecture §2) |
| Close-triggered stops (evaluate at close, sell at next open) | position state; daily evaluation | no (open-loop, 5-day cadence) | closed-loop runner + `manage_every = 1` |
| Intraday stop triggers | intraday path or high/low with a fill rule | no | synthetic intraday paths (§4) |
| Stop-limit orders | intraday path; non-fill possibility | no | same |
| Grids with resting limit orders | intraday path; multiple crossings; cash reservation | no | same, plus pending-order book with reserved cash |
| Close-only grids (decide at close, trade next open) | position state | no (open-loop) | closed-loop runner |
| Averaging down, pyramiding | lots and entry prices | no | closed-loop runner with lots |
| DCA, value averaging, cash flows | external flows into cash | no | flow schedule in the runner; TWR/MWR metrics |
| Vol targeting, CPPI | position state (CPPI) or none (vol targeting with weights) | vol targeting yes; CPPI no | closed-loop runner |
| Thesis-based exits | event stream, thesis record | events exist (`EventSpec`) | thesis conditions as event predicates |

Most of Phase 4's first experiments need **only** the closed-loop runner, because they can be
designed around close-triggered decisions executed at the next open, which the simulator
already models conservatively (the stop "fills" at the next open, after any overnight gap).

## 3. Ambiguities a daily bar cannot resolve

1. **Ordering within the bar.** With open, high, low and close, a bar that touches both a buy
   level and a sell level does not reveal which came first. A grid that books a round trip
   inside one bar may not have been able to.
2. **Multiple crossings.** A price that oscillates through a level several times in a session
   may fill a grid order several times; a bar shows at most one crossing.
3. **Opening gaps.** A stop below the previous close is crossed at the open; a stop-market
   order fills near the open (worse than the stop), a stop-limit may not fill.
4. **Limit-order fills.** A touch of the limit price does not imply a fill: queue position
   matters. A conservative rule needs the price to trade *through* the limit.
5. **Stops in halts and thin markets.** No fill until trading resumes; then at the reopening
   price.

## 4. Conservative assumptions and bounds

For the first round, Phase 4 avoids these ambiguities by design:

- **Decide at the close, trade at the next open** for all rules. Stops therefore have a full
  overnight gap of slippage (pessimistic for stops; realistic for retail investors who check
  prices once a day).
- **Optimistic/pessimistic bounds** where an intraday rule must be approximated: fill at the
  trigger price (optimistic) versus fill at the next open or the session's worst price
  (pessimistic). If a rule's conclusion flips between bounds, the daily simulator cannot decide
  it and the result is reported as unresolved.
- **Synthetic intraday paths when needed.** For intraday triggers and resting grids, simulate
  `n` sub-steps per session (Brownian bridge between open and close, with the same daily
  distribution), so that ordering and multiple crossings are explicit. Trade-through rule for
  limits, gap rule for stops, spread charged on every fill. This is a small addition to the DGP,
  not an exchange simulator: no queue, no order book, no other agents.
- **Cash reservation.** Resting buy orders reserve cash at their limit price; reserved cash
  cannot fund other buys. Needed only once resting orders exist.

## 5. What is not needed yet

- A limit order book, queue priority or other market participants.
- Tick data or real intraday data (none is free at useful quality; standing rule: no paid data).
- Borrow, short-sale or margin models (long-only).
- Corporate-action processing beyond total-return synthetic prices.

## 6. Data requirements

Phase 4's first round is synthetic. Later empirical checks would need, in order of need:

| Data | Use | Free availability | Constraint |
|---|---|---|---|
| Daily adjusted OHLC for ETFs and large caps | descriptive statistics of gaps and autocorrelation; sanity checks of DGP calibration | yes (existing Stage 1 sources on Brian's Mac) | no threshold fitting on real returns |
| Published trend and rebalancing series (AQR data library, Ken French) | compare synthetic whipsaw costs with published ones | yes | descriptive only |
| Intraday data | intraday stop and grid realism | not at useful quality for free | deferred |
| Spreads by asset and regime | cost model calibration | partially (Phase 3 cost assumptions) | reuse |

No new real-market backtest is part of this round.
