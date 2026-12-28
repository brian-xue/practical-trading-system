# Phase 4 — Dynamic trading and position management

First research round, 2026-12-24, on branch `research/phase4-dynamic-trading` (from the reviewed
Phase 3 boundary `4f65883`). Research and experimental preparation only: no paper or live
trading, no real-market backtests, no thresholds fitted to real data.

Start with `PHASE4_OVERVIEW.md`, then `DECISION_MEMO_FIRST_EXPERIMENTS.md`.

| File | Contents |
|---|---|
| `PHASE4_OVERVIEW.md` | question, short answer, review of the existing project, deliverable index |
| `LITERATURE_REVIEW.md` | academic and practitioner sources, with negative results |
| `STRATEGY_TAXONOMY.md` | classification by implicit bet and payoff shape; comparison matrix; rejected directions |
| `MATH_FOUNDATIONS.md` | one-cycle identity, martingale limit, constant-mix growth, rebalancing as short volatility, no-trade regions, TWR and MWR, optimal stopping |
| `VOLATILITY_HARVESTING_AND_GRIDS.md` | can fluctuations be monetised; grid variants and hidden risks; retail grids versus market making |
| `STOPS_AND_REENTRY.md` | stop purposes, fifteen exit rules, gaps and order types, re-entry, conflicts and precedence |
| `ENTRY_AND_REBALANCING.md` | lump sum versus gradual entry (four cases); adjustment speed, bands, hysteresis |
| `POSITION_MANAGEMENT_ARCHITECTURE.md` | closed-loop interface, five-state machine, thesis record, control formulation |
| `EXPERIMENTAL_DESIGN.md` | environments, policy families, fair controls, statistics, metrics, staging |
| `EXECUTION_REALISM_AUDIT.md` | what the simulator can represent; ambiguities of daily bars; minimal additions |
| `DEMONSTRATIONS.md` | seven constructed and synthetic demonstrations with results |
| `ROADMAP.md` | prioritised steps, dependencies, rejected directions |
| `DECISION_MEMO_FIRST_EXPERIMENTS.md` | the first three recommended experiments |
| `demos/p4_demos.json` | machine-readable demonstration results |
| `figures/` | demonstration figures |

Reproduce the demonstrations (about 30 seconds) from the repository root:

```
uv run --frozen python scripts/p4_demos.py
uv run --frozen pytest tests/test_p4_demos.py -q
```

## Experiments

| Folder | Experiment | Status |
|---|---|---|
| `exp1/` | Experiment 1: cost-aware position adjustment (start with `exp1/README.md`) | closed 2026-12-25; minimum-fee correction v1.4 on 2026-12-27 |
| `exp2/` | Experiment 2: dynamic exit, re-entry and signal breakdown detection (start with `exp2/README.md`) | closed 2026-12-27; correction round v2 on 2026-12-27 (`exp2/CORRECTIONS_V2_2026-12-27.md`) |
| `exp3/` | Experiment 3: volatility monetization, dip buying, grid trading and dynamic inventory (start with `exp3/README.md`) | closed 2026-12-28 |
| `exp4/` | Experiment 4: capital deployment, dollar-cost averaging and cash-flow-aware portfolio management (start with `exp4/README.md`) | done 2026-12-28 |

Experiment 2 closeout v3 (2026-12-28): `exp2/CLOSEOUT_2026-12-28.md`.
