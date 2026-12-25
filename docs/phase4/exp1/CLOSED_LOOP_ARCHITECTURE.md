# Phase 4.0: closed-loop position management framework

Status: implemented on `research/phase4-dynamic-trading` (package `src/pts/portfolio/position/`).
Tests: `tests/test_position_sim.py` (framework) and `tests/test_position_rules.py` (rules, metrics, negative controls).

## 1. Why a new runner was needed

Phase 3's harness (`pts.portfolio.harness.runner.execute_fast`) takes a schedule of requested weights
computed in advance from forecasts, then applies it at each open. That is an **open-loop** design: the
weights a policy asks for cannot depend on what the portfolio actually holds after price moves, unfilled
orders, or earlier trades. Every Phase 4 policy that matters (bands, partial adjustment, hysteresis,
asymmetric speeds, a benefit rule, and later stops and re-entry) needs the actual holdings as an input. So
Phase 4.0 adds a **closed-loop** runner in which each decision is computed from the realized state that the
previous decision produced.

The runner is a research tool, not an exchange simulator. It is vectorized across Monte Carlo paths (all
paths advance one session at a time) so a 300-path, 4-year cell takes about 1–3 seconds.

## 2. The six layers, and where each lives

| Layer | Module | Inputs | Output |
|---|---|---|---|
| 1. Forecasting | `harness.dgp` (synthetic) | latent state, noise | forecast `f_t` published at close t |
| 2. Opportunity selection | inside the target function (eligibility `f > 0`, top-k) | `f_t` | eligible set |
| 3. Target construction | `position/targets.py` (`CappedLinear`, `EqualEligible`, `TopK`, `SignalOverVariance`, `FixedFractional`) | `f_t` (or a smoothed forecast), variance | `w_tgt` |
| 4. Position management | `position/managers.py` (target rules + trade rules) | `w_pre`, `w_tgt`, state | `w_req` |
| 5. Order execution | `position/sim.py` (`apply_mandatory`, order sizing, open fills) | `w_req`, prices, cash | fills, costs, unfilled |
| 6. Accounting | `position/sim.py` (marks, cash, wealth) | fills, prices | holdings, wealth, `w_pre` for t+1 |

Layer 4 is split in two on purpose:

- A **target rule** decides *what* we want to hold: the raw target, a target built from a smoothed
  forecast (`ForecastEWMA`, `ForecastKalman`), a smoothed target (`TargetEWMA`), a moving average of
  targets (`TargetMA`, which is n-way tranching), or a target with entry/exit hysteresis (`Hysteresis`).
- A **trade rule** decides *how far to move* from actual holdings toward that target: `Immediate`,
  `Partial(α)`, `Asymmetric(a_buy, a_sell)`, `Band` (absolute, relative or dollar width; trade to target or
  to the boundary), `CostAwareBand`, `BenefitRule`, `BandPartial`.

A `Policy` is a (target rule, trade rule) pair plus a decision interval and offset. Splitting the two makes
it possible to tell apart a gain from a better target (a forecasting or selection change) and a gain from
better trading (a position-management change). Section 6 of `ECONOMIC_ATTRIBUTION.md` relies on this.

## 3. Decision and execution timeline

The default timeline (`SimConfig.sizing = "close"`) follows the brief's steps 1–10:

1. **Mark at the close of t.** Holdings are valued at close-t prices. Actual weights `w_pre` include all
   price drift since the last trade. Nothing assumes the previous target or the previous post-trade weight
   still holds (brief §5.3). A missing or invalid close is not a loss: the position is marked at its last
   valid close, under the Phase 3 stale limit of five sessions (corrected 2026-12-25; see the price table
   in §5).
2. **Update estimates** from data up to t only: rolling variance of close-to-close returns (63 sessions),
   pooled lag-1 and lag-2 autocorrelation of each asset's forecast history (252 sessions), forecast scale,
   and an EWMA of squared target changes.
3. **Target rule** builds `w_tgt` from the forecast published at close t. A `signal_lag` option uses the
   forecast from close t−k instead, to test staleness. Since 2026-12-25 every forecast-dependent estimate
   in step 2 (persistence, forecast scale, the Kalman filter's inputs) uses the same lagged forecast.
4. **Trade rule** returns requested weights `w_req`.
5. **Mandatory checks** (`apply_mandatory`), applied after the trade rule so that no discretionary rule can
   override them, and on **every** session, including sessions on which the policy makes no discretionary
   decision (corrected 2026-12-25; v1 ran them only on decision sessions): long-only; gross exposure at most `max_gross`; any name above the hard cap (30%), whether
   because of a request or because of price drift, is cut back to 25%; forced exits; names without a price
   are left as they are.
6. **Order sizing.** Orders are share quantities computed from close-t prices and close-t wealth. They are
   fixed before the next open and are **never re-sized with the next open price**, so there is no
   look-ahead. With whole shares the count is rounded half up unless that would break the hard cap or the
   gross limit, in which case it is rounded down (corrected 2026-12-25).
7. **Execution at the open of t+1.** Sells fill first at the open price, net of costs. Buys are funded by
   cash on hand plus the proceeds of those sells. This is a declared sequencing assumption: it treats
   same-open sale proceeds as available for same-open purchases, which matches a cash account with
   immediate buying power, not T+1 settlement on a cash-only account. Buys are then checked against what
   actually happened (added 2026-12-25, the Phase 3 execution-time rules): gross may not exceed
   `max(max_gross, gross after the realised sales)`, so a failed sale cannot be replaced by a buy funded
   with spare cash; no buy may take a name above the hard cap at the open price; buys and costs must fit in
   the cash held. If a limit binds, all buys are scaled down pro rata and the shortfall is recorded as
   unfilled. A name with no open price, a suspended name or a delisted name is not filled; a delisting turns
   the position into cash at its final value at that session's open.
   With `integer_shares`, target shares are rounded and scaled buys are floored.
8. **Costs** are `k_real` per unit of traded notional, optionally multiplied by
   (1 + `stress_cost_mult` × stress level), with an optional minimum fee per order. The policy sees
   `k_est`, which may differ from `k_real`.
9. **Cash** earns the session's cash rate; the book is marked at the close of t+1.
10. **Feedback.** Step 1 repeats with the holdings that actually resulted.

`sizing = "open"` reproduces the Phase 3 convention (requested weights applied with open equity and an exact
cost solve). It exists only to check Phase 3 results path by path and to measure what the formal sizing
changes.

### Decision-time quantities versus execution-time outcomes

| Quantity | Known when | Used for |
|---|---|---|
| `w_pre`, wealth, cash, shares | close t | all decisions |
| forecast `f_t`, estimates | close t | target and trade rules |
| order shares | close t | fixed, sent before the open |
| open price, fills, costs, unfilled | open t+1 | accounting only |
| realized weights | close t+1 | next decision |

A policy cannot spend sale proceeds it does not yet have, except through the declared same-open
sequencing in step 7. It cannot see the next open price when sizing.

## 4. State available to a position manager

`DecisionState` carries, per path and asset: actual weights, wealth, cash, shares, close prices, a
tradable flag, the forecast, the target, the unsmoothed target, rolling variance, target-change variance,
pooled forecast persistence, the estimated cost, sessions since the last trade, and the unfilled quantity of
the previous order. Oracle fields (true persistence) exist only for diagnostics and are used only by rules
named `oracle_*`.

Interfaces kept open for later experiments, but **not implemented in this round**: cost basis and entry
price, holding duration per lot, running price peaks, stop and cooldown state, external contributions. They
would be added to `DecisionState` as extra arrays without changing any existing rule.

## 5. Mandatory versus discretionary decisions

| Situation | Who acts | Rule |
|---|---|---|
| Price drift pushes a name above the 30% hard cap | mandatory | cut to 25% at the next open, whatever the band or speed |
| Requested gross above 100% | mandatory | scale tradable names down pro rata |
| Forced exit (external constraint) | mandatory | requested weight set to 0; if the sale does not fill, the exit stays pending and is retried every session until the position is gone (no buys meanwhile; only a delisting cancels it) |
| Breach or forced exit whose order is below `min_notional` | mandatory | sent anyway: mandatory orders are exempt from the minimum trade size |
| Name has no price, is suspended or is stale | mandatory | hold as is at the last valid close; nothing can be traded; during a suspension prints are ignored and each session counts as stale; beyond five stale sessions the run stops (or flags, in diagnostic mode) |
| Delisting event | mandatory | position becomes cash at the final value; a final value of 0 is the only zero valuation |
| A sale fails at the open | mandatory (execution time) | buys limited so gross stays within `max(limit, gross after realised sales)` |
| A buy's fee would push a name that is within the cap above it | mandatory (execution time) | buys scaled until every name within the cap at the open stays within it on post-fee equity (actual fees, including minimum fees); passive breaches and sales are not limited |
| Any of the above on a non-decision session | mandatory | checked every session; orders only for the names a mandatory rule changed |
| Name's target falls to 0 (forecast turns negative) | discretionary | trade rule decides; bands without `zero_exit` may keep a residual |
| Ordinary drift within a band | discretionary | trade rule decides |

(Rows on pending exits, minimum trade size, suspension prints and post-fee caps added with the
v1.2 corrections, `CORRECTIONS_V12_2026-12-25.md`.)

The order is fixed: target rule, then trade rule, then mandatory checks. A band or a partial-adjustment rule
therefore can never hold a position through a required reduction. The tests
`test_passive_breach_is_cut_back_even_when_the_rule_holds` and `test_forced_exit_overrides_a_band` check this.

## 6. Reference and accelerated implementations

- `run()` is the vectorized implementation used for all experiments.
- `reference_run()` is a deliberately plain per-path loop with explicit order objects, written separately.
- Tests check that both give the same wealth path to 1e-10 relative error for nine policies under two
  configurations (fractional shares at 5 bp; whole shares, $10,000, 20 bp, a $1 minimum fee and a $50
  minimum order), and for the rules added later in this round (Kalman forecast filter, zero-target exits).
- `run(..., sizing="open")` reproduces Phase 3's `execute_fast` path by path (the 41.67× turnover and the
  Phase 3 growth numbers are matched exactly; see `EXECUTION_AND_ACCOUNTING_AUDIT.md`).

## 7. Invariants preserved from Phase 3

No leverage; long-only; cash feasibility; per-name hard cap, including at the open and after whole-share
rounding; integer-share support; missing-price handling (a name with no price is marked at its last valid
close, not at zero, and is not traded; stale limit, suspensions and delistings follow the Phase 3 price
policy); execution-time risk-budget headroom after failed sales; no phantom wealth (the martingale test
checks that a zero-information policy has zero expected excess wealth within Monte Carlo error);
deterministic replay (each cell is a pure function of its seed). Driver or group constraints from Phase 3 are **not** re-implemented in the closed-loop runner
(the risk-budget headroom check was added on 2026-12-25), because
Experiment 1 uses a single-factor market with no driver groups; they remain in the Phase 3 engine.

## 8. Why policy J (a control-theoretic benchmark) is deferred

In our setting the Gârleanu–Pedersen controller collapses to something we already test. With one decay rate
shared by all signals, and a target rescaled each session to a fixed gross exposure, the "aim" portfolio is
proportional to today's target, so the optimal rule is constant partial adjustment with a speed set by
persistence, risk aversion and cost. Under proportional costs (our case) the GP closed form does not apply
at all, and the optimal policy is a band. So a GP implementation would duplicate arm B, and a proper
proportional-cost dynamic program with long-only caps and ten assets is large infrastructure that the brief
asks us not to build yet. Carver's 2021 results (`TARGETED_LITERATURE_REVIEW.md` §2.1–2.2) are a further
reason not to expect an optimizer to beat simple rules here.

What we implement instead is the analytic core of the two theories: the GP speed logic in `Partial` and
`ForecastKalman`, and the proportional-cost band width in `CostAwareBand` (b ∝ c^{1/3}) and `BenefitRule`.

## 9. Forecast filtering rules

`ForecastEWMA(hl)` smooths the forecast with a fixed half-life in sessions. `ForecastKalman` estimates,
from the forecast's own history only, the persistence φ and the signal share c of an AR(1)-plus-noise model
(φ = ρ₂/ρ₁, c = ρ₁²/ρ₂), solves the steady-state Riccati equation, and applies the resulting gain K:

    s_t = a·s_{t−1} + (1 − a)·f_t,   a = ((1 − K)·φ)^{dt}

This is a forecasting-layer change, not a position-management change: it improves the forecast by
removing independent noise. It is included because the turnover decomposition shows that noise in the
target is the second-largest source of turnover, and the brief asks whether smoothing the forecast removes
more unnecessary trading than a sophisticated execution rule. Its gain depends on the noise being roughly
independent over time; with persistent errors the estimated gain is closer to 1 and it smooths less.

## 10. Computational cost

Measured on the 4-CPU research container:

| Workload | Time |
|---|---|
| 300 paths × 4 years, one policy, daily decisions | 1–3 s |
| Full Stage B exploration (103 cells, ~4,000 policy runs) | about 9 minutes on 4 workers |
| 2,000-path D5 reviewer reproduction | 10 s |
| Turnover decomposition (300 paths, 20 ablations) | 38 s |

Market paths are cached as `.npz` outside the repository (`PTS_P4_CACHE`, default `~/.cache/pts_p4`), so
repeated policy runs on the same paths do not regenerate them.
