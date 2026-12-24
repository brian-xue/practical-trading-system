# Phase 4 — Dynamic position-management architecture and control formulation

Status: proposal, 2026-12-24. Nothing here is implemented. It covers Parts 8 (state machine),
9 (thesis-based management) and 10 (control formulation) of the brief, plus the interface
changes Phase 4 experiments need.

## 1. What the current code can and cannot represent

| Finding | Where | Consequence for Phase 4 |
|---|---|---|
| The synthetic harness is **open-loop**: `decide_path` computes every target for a path before `execute_fast` or `execute_engine` runs | `src/pts/portfolio/harness/runner.py` | no policy can depend on what it actually holds, its entry price, its fills or its realised P&L |
| `Observation` exposes prices, volume, cash rate, forecasts and events up to `t`; it has no holdings, lots, entry prices, high-water marks or position ages | `harness/policies.py` | stops, trailing stops, grids, averaging down, time stops, cooldowns and partial adjustment all need state the policy cannot see |
| Policies return **target weights** applied in full at the next open, every `rebalance_every` (5) sessions | `ExecutionSpec` | Phase 3 results assume immediate adjustment and implicit constant-mix rebalancing between decisions |
| Eligibility is a **single threshold**; a name that drops below it is sold at the next decision, and bought back when it crosses again | `ForecastThresholdEW`, `gq.py` | implicit exit and re-entry rules with no hysteresis or cooldown |
| The stable engine (`portfolio/engine.py`) has a per-sleeve no-trade `band`, participation limits, stale-price policy and delistings, but only market orders at next open or next close | `engine.py`, `types.py` | bands can be tested now; limit and stop orders cannot |
| Prices are open and close only; no high, low or intraday path | `harness/dgp.py` | intraday triggers and multiple grid crossings within a session cannot be simulated |

The open-loop design was correct for Phase 3: it guaranteed that no policy could peek at its
own fills, and every Phase 3 policy was a function of observable data only. Phase 4 needs a
closed loop.

## 2. Minimal interface change

Keep Layers 1–3 and 5–6 unchanged. Add a closed-loop runner beside the existing one, in the
experimental `harness` namespace, and never import it into the stable engine.

```python
@dataclass(frozen=True)
class Lot:                    # one purchase
    asset: str
    shares: float
    entry_session: int
    entry_price: float        # fill price including costs

@dataclass(frozen=True)
class PositionState:          # what the manager may see at the close of session t
    shares: Mapping[str, float]
    lots: Mapping[str, tuple[Lot, ...]]
    cash: float
    equity: float
    weights: Mapping[str, float]          # drifted, pre-trade
    peak_price: Mapping[str, float]       # since entry, for trailing rules
    portfolio_peak: float
    label: Mapping[str, str]              # state-machine label per asset
    cooldown_until: Mapping[str, int]
    realized_pnl: float
    pending: tuple                         # open orders, reserved cash (later)

class PositionManager:        # Layer 4
    def reset(self, assets, rng) -> None: ...
    def decide(self, obs: Observation, target: Mapping[str, float] | None,
               state: PositionState) -> Mapping[str, float] | None: ...
```

- **Layer 3 stays the same.** Existing policies (`EqualWeight`, capped linear, Kelly) produce the
  *target*. A `PositionManager` turns the target and the current state into the *order* (new
  weights). `ImmediateAdjustment` (return the target) reproduces Phase 3 exactly; a regression
  test should prove that, path by path.
- **Closed-loop runner.** `execute_fast` already loops session by session; the closed-loop
  version calls the manager at each decision with the state at that close, then executes at the
  next open. Cost: a Python call per decision per path, acceptable at Phase 3 path counts.
- **Daily decisions.** Stops and grids need daily evaluation even when targets change weekly;
  `ExecutionSpec.rebalance_every` stays the *target* cadence, and a new `manage_every` (default
  1) sets the manager cadence.
- **Order types later.** Stop and limit orders need a fill model inside the session
  (`EXECUTION_REALISM_AUDIT.md`). The first experiments use close-triggered market orders at the
  next open, which the current execution already models.

Implementation estimate: one module (state, manager protocol, three managers: immediate,
partial adjustment, band) and one runner function, about 300–500 lines with tests. This is
deliberately small; it is the precondition for Experiments 1–3.

## 3. A minimal state machine

The brief lists nine states. Several are not states but the *sign of an action*: "building",
"adding" and "reducing" are what happens when the target differs from the holding. Treating them
as states would add transitions without adding information. The proposal keeps five states per
asset:

| State | Meaning | Allowed actions | Leaves when |
|---|---|---|---|
| **Flat** | not held; may or may not be eligible | buy toward target if eligible and Layer 3 target > 0 | target > 0 and entry threshold met → Active |
| **Active** | held; covers building, holding, adding, reducing | trade toward target subject to adjustment rule (α, band) | target 0 or exit threshold → Flat; protective trigger → Exiting; thesis fails → Invalidated |
| **Exiting** | forced exit in progress (stop, constraint) | sell only; no buys | position zero → Cooldown |
| **Cooldown** | recently exited by a protective rule | none | cooldown ends *and* re-entry condition met → Flat |
| **Invalidated** | thesis abandoned | none for this thesis | a new thesis record with new evidence → Flat |

"Watching" versus "Eligible" is the Layer 2 eligibility flag on a Flat asset, not a separate
Layer 4 state. "Building", "Adding" and "Reducing" are labels for reporting only.

Hysteresis enters in two places: separate entry and exit thresholds between Flat and Active,
and the Cooldown state after protective exits. Precedence (highest first): hard constraints,
portfolio risk limits, thesis invalidation, protective rules, target allocation, execution
policy (`STOPS_AND_REENTRY.md` §6.2). A higher layer's decision cannot be undone by a lower layer
within the same cycle.

## 4. Thesis-based management

### 4.1 What changes, and what each change should do to the position

A thesis-driven position responds to five different quantities, and each calls for a different
response. Confusing them is the most common error in discretionary position management.

| Quantity | What it is | Typical correct response |
|---|---|---|
| Fundamental value `V` | the investor's estimate of what the business is worth | revise the target if `V` changes materially |
| Market price `P` | what the market charges today | changes expected remaining return `(V − P)/P`, not the thesis |
| Forecast uncertainty `s` | spread of the value estimate | larger `s` → smaller position for the same edge |
| Expected remaining return | `E[V]/P − 1` minus required return | the target size should depend on this, not on entry price |
| Portfolio risk | contribution of the position to drivers and drawdown | constraints may cut size even when the thesis is intact |

### 4.2 A hypothetical example (not a forecast)

A hypothetical thesis: "Ethernet takes most new AI back-end networking; supplier X gains
share." This is an illustration constructed for the architecture, using the subject of Case 01
only for familiarity. It does not touch Cases 02 and 03, the journal or any sealed forecast, and
it is not a view on any security.

| Event | Value | Price | Uncertainty | Remaining return | Suggested response |
|---|---|---|---|---|---|
| Technical evidence improves (interop tests pass) | small ↑ | — | ↓ | ↑ | add modestly, within risk limits |
| Commercial deployment confirmed by a customer | ↑ | often ↑ at once | ↓ | depends on price move | re-estimate; add only if price lags |
| Adoption behind schedule | ↓ | ↓ | ↑ | ambiguous | cut toward the smaller target; check invalidation |
| Competitor wins the key account | ↓↓ | ↓ | ↑ | may fall | check invalidation condition 2 |
| Price rises faster than fundamentals | — | ↑↑ | — | ↓ | trim toward target; do not mistake price for evidence |
| Price falls, fundamentals unchanged | — | ↓ | — (or ↑ if the fall carries information) | ↑ | hold or add *only* after asking what the market knows |
| Thesis invalid (condition met) | reset | — | — | — | exit; Invalidated state |
| Catalyst already priced (expectations exceed the base case) | — | — | — | ≈ 0 | no position even if the thesis is "right" |

Case 01's Phase B lesson applies: being right about the technology was not enough; most of the
money was in expectations, competitors and valuation. The last row is the most important.

### 4.3 The thesis record

Write it before entry; append changes, never rewrite.

```yaml
thesis_id: T-0001
created: 2027-01-15T21:00:00Z
asset: XYZ
claim: "Ethernet takes >= 60% of new AI back-end ports in 2027; XYZ holds >= 20% of those."
mechanism: "cost and multi-vendor supply beat proprietary fabric at large scale"
market_expectation: "price implies ~18% revenue growth for 5 years at 9% discount"
our_base_case: {value_per_share: 120, low: 80, high: 170, method: "DCF, see worksheet v1"}
expected_catalysts:
  - {event: "Q2 2027 earnings: AI revenue disclosure", date: 2027-07-30}
invalidation:
  - "XYZ AI revenue below $X in FY2027"
  - "a named top-3 customer standardises on a competitor"
review_dates: [2027-04-30, 2027-07-31, 2027-10-31]
initial_target_weight: 0.03
max_weight: 0.06
exit_rationale_required: true      # every exit records which condition or rule triggered it
links: {research_notes: "...", forecast_journal_entry: null}   # never a sealed forecast
changes: []                        # append-only: date, field, old, new, evidence
```

Rules: invalidation conditions must be observable and dated; a review date with no new
evidence leaves the position unchanged; every exit cites a condition, a rule, or a constraint.
The record feeds the Forward Research process (`docs/phase3/INDUSTRY_RESEARCH_PLAN.md`) but
never authorises an order: research conclusions and trading decisions stay separate.

## 5. Control-theoretic formulation

### 5.1 Ingredients

| Element | Content |
|---|---|
| Observable state `y_t` | prices (open, close), volume, forecasts, events, cash rate, calendar |
| Portfolio state `x_t` | shares, cash, lots, peaks, labels, cooldowns, pending orders |
| Hidden state `z_t` | true drift, regime, volatility, value; forecast-error component |
| Control `u_t` | trades (or new weights); order type and limit levels later |
| Transition | `x_{t+1} = f(x_t, u_t, prices, fills, costs)`; `z_{t+1} ~ p(· \| z_t)`; `y_{t+1} ~ p(· \| z_{t+1})` |
| Objective | expected log terminal wealth (or CRRA), minus penalties; or growth subject to drawdown/ES constraints |
| Constraints | long-only, gross ≤ 1, per-name caps, driver budgets, cash ≥ 0, integer shares |
| Costs | proportional (spread, fees), impact (∝ participation), fixed per trade (later) |

### 5.2 Which formulations help

| Formulation | Insight it offers | Practical use in Phase 4 |
|---|---|---|
| Stochastic optimal control (Merton) | constant target under constant opportunities | baseline weight |
| Singular control with proportional costs (Davis–Norman) | no-trade bands; width ∝ `c^{1/3}` | band design in Experiment 1 |
| Linear-quadratic control (Gârleanu–Pedersen) | partial adjustment toward an aim | partial adjustment in Experiment 1 |
| Impulse control with fixed costs (Korn 1998) | trade back to an inner target from the band edge | later, if fixed costs matter (they do not at our scale) |
| Optimal stopping | exits as stopping rules; value of waiting | conceptual frame for stops and catalyst exits; closed forms only in toy models |
| Bayesian filtering (Kalman, Wonham/HMM filter) | posterior drift or regime probability drives exposure | a simple, explicit belief for regime and trend environments; used as an *oracle-free* benchmark |
| POMDP / dynamic programming | exact optimal policy for small toy problems | one-asset, two-regime illustration only, to calibrate how much a simple rule leaves behind |
| Model predictive control | re-optimise a short horizon each step with constraints | not needed until multi-asset constraints and impact interact; defer |
| Hybrid / switching systems | the state machine as a discrete mode with continuous dynamics | descriptive; the five-state machine is enough |
| Reinforcement learning, neural policies | — | deferred: too little data per parameter; no baseline yet |

### 5.3 Recommendation

Use analytical results as references for what an optimal rule looks like, simple parametric
rules (α, band, entry/exit thresholds, cooldown) as candidates, and a Bayesian filter as the
"best simple use of information" comparison in regime and trend worlds. Solve one small POMDP
exactly only if Experiment 2 shows that simple stop rules leave a large gap to the filter-based
benchmark.
