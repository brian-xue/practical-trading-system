# Phase 4 — Strategy taxonomy and comparison matrix

Status: research note, 2026-12-24.

## 1. Two questions classify every dynamic rule

1. **What does it bet on?** A rule that changes exposure as a function of the past path is
   implicitly betting on the sign of return autocorrelation, on regime persistence, or on
   nothing (pure redistribution). The bet determines when it can earn money in expectation.
2. **What is its payoff shape relative to buy-and-hold?** Rules that sell after rises are
   concave (short convexity): many small gains, rare large losses. Rules that buy after rises
   are convex (long convexity): many small losses, rare large gains. Shape determines what its
   track record looks like over short windows, and how it can mislead.

| Implicit bet | Concave rules (sell rises, buy falls) | Convex rules (buy rises, sell falls) |
|---|---|---|
| Returns mean-revert | **paid**: constant mix, grids, averaging down, value averaging, contrarian | hurt |
| Returns trend / regimes persist | hurt | **paid**: stops, trailing stops, trend exits, pyramiding, CPPI, TSMOM |
| Neither (martingale) | zero in expectation; good median, bad tail | zero in expectation; bad median, good tail |

A third group changes **how fast** the portfolio follows a target without betting on the path:
partial adjustment, bands, cash-flow rebalancing. Their value is cost saving, and they are the
only group with robust theoretical support for adding value without a forecast.

A fourth group responds to **information** rather than prices: thesis invalidation, valuation
exits, event-driven adjustment. Their value is the value of the information.

## 2. Comparison matrix

Legend for "Theory": ✓ positive expected value under stated conditions with a clear mechanism;
0 zero in expectation without a forecast; − negative in the default (premium, no
autocorrelation) world.

| Family | Mechanism | Bet / shape | Info required | Theory (default world) | Evidence quality | Costs / turnover | Main failure | Individual-investor relevance | Phase 4 status |
|---|---|---|---|---|---|---|---|---|---|
| Lump sum | full exposure at once | premium | none | ✓ (captures premium) | strong [H] | lowest | regret, sequence risk | high | benchmark |
| DCA of a lump sum | gradual exposure | redistribution | none | − (less premium) | strong [H] | low | slower premium capture | high (behavioural) | benchmark / control |
| DCA of income | cash-flow schedule | none | none | not a choice | — | low | — | high | default when flows exist |
| Value averaging | invest more after falls | concave | outside cash | 0 to − | weak | moderate | needs unlimited cash | low | deprioritise |
| Constant mix / calendar rebalancing | hold weights fixed | concave | none | 0 relative (variance effect) | strong [T,H] | moderate | trends; stress correlation | high | risk tool, not return |
| Threshold rebalancing / bands | trade only when off target | concave, less turnover | none | cost saving ✓ | strong [T] | low | band too wide or narrow | high | **experiment 1** |
| Partial adjustment / aim portfolio | move fraction toward target | cost-aware tracking | a forecast | cost saving ✓ | strong [T]; GP | low | mis-set α | high | **experiment 1** |
| CPPI / floor | exposure `m(W−F)` | convex | floor choice | 0 relative; insurance | strong [T] | moderate | gap risk; cash-lock | medium | later (constraint tool) |
| Volatility targeting | exposure ∝ 1/σ̂ | regime bet on vol persistence | σ̂ | ✓ for risk stability; return mixed | mixed [H] (Cederburg et al.) | moderate | lagging σ̂; unstable alphas | medium | later |
| Grid trading | buy levels below, sell one up | concave, capped inventory | none | 0; − with premium | weak; mostly marketing [H] | high | trends, breakdowns, full inventory and cash shortfall | low (harmful) | **rejected as return source** |
| Mean reversion / stat arb | trade deviations from a level or spread | concave | a level estimate | ✓ if reversion is real | moderate, decaying [H] | high | moving level, crowding | low–medium | only with forward evidence |
| Averaging down | add after losses | concave | none | 0; ruin if uncapped | weak | moderate | impairment | medium (common habit) | control only |
| Pyramiding | add after gains | convex | none | 0 without momentum | weak–moderate | moderate | reversals | medium | with trend world |
| Fixed % stop | exit after loss from entry | convex | entry price | − (iid) [T] | mixed [H] | moderate | anchoring; whipsaw; gaps | high (common) | **experiment 2** |
| Trailing stop | exit after fall from peak | convex | peak | − (iid), ✓ (persistence) [T] | mixed [H] | moderate | whipsaw | high | **experiment 2** |
| Time stop | exit after T without progress | neutral | entry date | 0 | weak | low | exits slow winners | medium | with thesis process |
| Trend exit / TSMOM | exit when trend negative | convex | lookback | ✓ with persistence | strong for futures, weaker for single stocks [H] | moderate | V-shaped recoveries; whipsaw | medium | later, from published series only |
| Take-profit | exit after gain | concave | entry price | − with premium or momentum | weak | moderate | sells winners | high (common) | deprioritise |
| Thesis invalidation | exit on pre-written condition | information | thesis record | value of information | case-based [U] | low | vague conditions | high | **design now** (architecture) |
| Valuation exit | exit when price ≥ value | information | value model | depends on model skill | mixed [H] | low | value error | medium | later, with industry research |
| Portfolio drawdown stop | de-risk after portfolio loss | convex | portfolio peak | − (iid) | weak | low–moderate | sells at the low; re-entry | medium | constraint option |
| Driver scenario stop | cut exposure to a driver over budget | risk constraint | Phase 3 driver model | constraint | — | low | model error | medium | reuse Phase 3 |
| Tax-aware rebalancing | defer gains, harvest losses | tax | tax lots | ✓ after tax [T,H] | strong | low | wash-sale rules | high (taxable accounts) | deferred (tax engine deferred) |
| Hysteresis (separate entry/exit thresholds) | avoid flip-flopping | cost saving | forecast | ✓ cost saving [T] | strong in principle | low | slower response | high | **experiment 1** |

## 3. Directions rejected or deprioritised

| Direction | Decision | Reason |
|---|---|---|
| Grid trading as a return source | rejected | zero expected value under martingales; negative with a premium; misleading realised P&L; already demonstrated (D3) |
| Volatility harvesting as a return source | rejected | a variance effect, not extra expected wealth (D2; Hayley et al.) |
| Optimising stop distances on historical prices | rejected | brief forbids; standing rule against optimising on observed returns; low signal-to-noise |
| Take-profit rules without a valuation model | deprioritised | negative with premium or momentum |
| Value averaging | deprioritised | mixes cash-flow and averaging-down; needs unlimited cash |
| Intraday stop triggers | deferred | simulator has no intraday path; needs synthetic intraday data first |
| Reinforcement learning or neural policies | deferred | brief: simple baselines first; little data relative to parameters |
| Full POMDP or dynamic-programming solvers | deferred | useful for one-asset insight only; see architecture §5 |
| Tax-aware rebalancing | deferred | tax engine deferred by project decision; revisit with account details |

## 4. What remains worth testing

The matrix leaves three groups:

1. **Cost-efficient tracking** of a target (bands, partial adjustment, hysteresis): theory says
   it helps; the question is how much, and whether Phase 3 rankings change.
2. **Path-dependent risk rules** (stops, drawdown rules, CPPI): theory says they cost growth
   unless returns are persistent; the question is how much protection costs relative to holding
   less, and how well they work under realistic persistence, gaps and re-entry.
3. **Information-driven management** (thesis records, invalidation, review dates): theory says
   its value equals the information's value; the question is design and discipline, and it
   links to the Forward Research work without touching sealed forecasts.
