# Phase 4 — Dynamic trading and position management: research overview

Status: first research round, 2026-12-24. Branch `research/phase4-dynamic-trading`, created from
the reviewed Phase 3 boundary `4f65883` (= `integrate/phase3-m3`). `main` is unchanged. No paper
or live trading, no new real-market backtests, no thresholds fitted to real data.

## 1. The question

Phase 3 studied *what* to hold: selection, relative allocation, sizing, risk budgets. Phase 4
studies *how holdings move over time*: entering, maintaining, adjusting and exiting positions.
The motivating idea is that a price can fluctuate a lot even when its next move is hard to
predict, so perhaps a trading policy can profit from the fluctuations themselves.

## 2. Answer from this round, in brief

1. **Fluctuations alone cannot be monetised.** Under a discounted martingale every self-financing
   strategy has the same expected discounted wealth as cash. Rebalancing, grids, stops and DCA
   only reshape the distribution of outcomes (math note §3; demonstration D0, 20,000 paths: all
   means within Monte Carlo error of 1.000).
2. **"Volatility harvesting" is a variance effect.** A rebalanced portfolio has higher compound
   (median) growth than its average asset, because its variance is lower; it does not have higher
   expected wealth. In D2 (an asset with zero expected log growth, 10 years), a 50% constant mix
   has median terminal wealth 1.22 against 1.00 for a 50/50 buy-and-hold, but lower mean wealth
   (1.50 against 1.63) and a worse 5th percentile (0.42 against 0.56).
3. **Grid trading's realised profits are misleading.** A grid can book gains on 85–93% of paths
   while total marked-to-market wealth falls on a large share of them; its worst 1% of total
   outcomes is several times its average realised profit (D3). Grid profits are a mean-reversion
   bet plus short convexity; they pay only if the price level is stable.
4. **Stops cost growth unless returns are persistent.** Under i.i.d. returns a 10% trailing stop
   loses 0.65–3.05 pp a year against an exposure-matched benchmark and does not even cut the median
   drawdown relative to simply holding less; with persistent regimes it gains about 1.5 pp (D4).
5. **The one mechanism with robust support is cost-aware tracking.** Slower adjustment, bands and
   hysteresis save costs when signals are fast or noisy; with a fast signal and 20 bp costs,
   moving 20% of the way to the target each day earned a net mean excess return of 3.3% a year
   against 0.8% for immediate adjustment (D5). This links directly to Phase 3's finding that forecast-error persistence
   drives turnover.
6. **Lump sum beats gradual entry of an existing sum when there is a premium**, about 60% of the
   time in our demonstration and about 68% in Vanguard's historical study. DCA of *income* is not
   a choice; it is the cash-flow schedule (D6).

Taken together: dynamic rules mostly **redistribute risk**. They add expected value only through
(a) lower costs, (b) a real forecast of persistence or reversion, or (c) information about the
asset (thesis management). Phase 4's experiments are chosen to measure those three channels.

## 3. Review of the existing project (Part 1)

### 3.1 Reusable components

| Component | Location | Reuse in Phase 4 |
|---|---|---|
| Synthetic generator: one-factor market, t tails, jumps, Markov regimes, GJR volatility with leverage effect, stress correlation, signals with persistence and decay, events, liquidity stress | `src/pts/portfolio/harness/dgp.py` | most environments (E0–E3, E5–E8, E10, E11); needs price-level OU, return autocorrelation and cash flows |
| Experiment runner, paired statistics, exposure-matched and implementable benchmarks, ruin, ES | `harness/runner.py` | all evaluation; needs a closed-loop variant |
| Target policies: EW, inverse vol, threshold and top-k, capped linear, Kelly variants | `harness/policies.py`, `gq.py`, `sizing.py` | Layer 3 targets that Layer 4 managers track |
| Stable portfolio engine: accounting, costs, impact, participation, whole shares, bands, stale prices, delistings, constraints, driver budgets | `src/pts/portfolio/engine.py` and siblings (on `main`) | reference execution; band rule already exists |
| Frozen-protocol practice and confirmation tooling | `docs/phase3/m32/` | Phase 4 confirmation runs |

### 3.2 Assumptions that already determine trading behaviour

| Assumption | Effect |
|---|---|
| Targets are weights, re-applied in full every 5 sessions | between rebalances, holdings drift; at each rebalance they snap back: an implicit **constant-mix** (concave, short-convexity) rule |
| Full adjustment to target at the next open | Phase 3 rankings assume **immediate adjustment**; partial adjustment could change cost-sensitive rankings (Kelly versus linear at 5 bp) |
| Single eligibility threshold | an implicit **exit** when a forecast dips below the threshold and an implicit **immediate re-entry** when it rises back, with no hysteresis or cooldown |
| Kelly and linear sizing | **implicit scaling in and out** as forecasts move |
| Fixed rebalance offset | results carry **timing luck** |
| Open-loop harness | no rule can depend on its own holdings, entry prices or P&L |

### 3.3 Phase 3 questions left open

- The total exposure rule (needs a premium assumption and Brian's drawdown tolerance).
- Whether Phase 3's relative-allocation rankings survive cost-aware adjustment rules.
- Whether the synthetic mechanisms resemble real markets.
- Real execution frictions for the names a strategy would trade.

### 3.4 Additional state Phase 4 must represent

Holdings by lot (shares, entry session, entry price), peak prices since entry, portfolio peak,
position age, realised and unrealised P&L, a state label per asset, cooldown expiry, thesis id,
and later pending orders and reserved cash (`POSITION_MANAGEMENT_ARCHITECTURE.md` §2).

### 3.5 Layer separation kept

1. Forecasting → 2. Opportunity selection → 3. Target portfolio construction →
**4. Dynamic position management** → 5. Order execution → 6. Portfolio accounting.
Phase 4 adds Layer 4 as an explicit component between targets and orders.

## 4. Deliverables of this round

| # | Deliverable | File |
|---|---|---|
| 1 | Research overview | this file |
| 2 | Literature review | `LITERATURE_REVIEW.md` |
| 3 | Strategy taxonomy and comparison matrix | `STRATEGY_TAXONOMY.md` |
| 4 | Mathematical foundations and limits | `MATH_FOUNDATIONS.md` |
| 5 | Volatility harvesting and grid trading | `VOLATILITY_HARVESTING_AND_GRIDS.md` |
| 6 | Stop-loss, take-profit and re-entry | `STOPS_AND_REENTRY.md` |
| — | Entry, deployment and adjustment speed (Parts 4–5) | `ENTRY_AND_REBALANCING.md` |
| 7 | Position-management architecture, thesis record, control formulation | `POSITION_MANAGEMENT_ARCHITECTURE.md` |
| 8 | Synthetic experimental design and metrics | `EXPERIMENTAL_DESIGN.md` |
| 9 | Execution realism and data audit | `EXECUTION_REALISM_AUDIT.md` |
| 10 | Demonstrations (7, constructed and synthetic) | `DEMONSTRATIONS.md`, `scripts/p4_demos.py`, `tests/test_p4_demos.py`, `demos/p4_demos.json`, `figures/` |
| 11 | Prioritised roadmap | `ROADMAP.md` |
| 12 | Decision memo: first three experiments | `DECISION_MEMO_FIRST_EXPERIMENTS.md` |

Evidence labels used throughout: **[T]** theorem or derivation, **[S-e]** synthetic exploratory
(this round's demonstrations), **[S-c]** synthetic confirmed under a frozen protocol (none yet in
Phase 4), **[H]** historical or published empirical evidence, **[U]** untested hypothesis.
