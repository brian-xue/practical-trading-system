# Phase 6 Part 2: AI-assisted investment research

Written 2026-12-29 on branch `research/phase6-7-selection-options`, after revision 4 of the Phase
6/7 research. Desk research, offline cost modelling and synthetic calculations only: no paid API
call, no subscription, no GCP change, no forward experiment started, no trade.

Start with `DECISION_MEMO_AI_2026-12-29.md`.

| File | Deliverable |
|---|---|
| `01_LITERATURE_REVIEW.md` | 1. Literature review: agents, forecasting, contamination, debate, routing, bias |
| `02_UNIVERSE_REASSESSMENT.md` | 2. Reassessment of the opportunity universe; knowledge vs forecast vs economic advantage |
| `03_HUMAN_AI_FRAMEWORK.md` | 3. Human-AI comparative advantage: arms B0-H2, sealing order, random review, contamination, trust ledger |
| `04_AGENT_ARCHITECTURE.md` | 4. Architecture and alternatives (D1 rules + one model, D2 specialists, D3 debate); correlated-agent simulation |
| `05_COST_AWARE_ROUTING.md` | 5. Tiers L0-L4 and human, cascade, value of information, suppression controls, Mac and GCP assessment |
| `06_COST_COMPARISON.md` | 6. Verified prices, subscriptions vs API, monthly cost by architecture, required returns at $5k-$100k |
| `07_BENCHMARK_EVALUATION_DESIGN.md` | 7. Metrics, ingredient ladder, adversarial examples, cheap experiments X1-X6, sample sizes |
| `08_FAILURE_MODES.md` | 8. The case against, failure modes, results against the proposed design, stop rules |
| `09_ROADMAP_CHANGES.md` | 9. Proposed roadmap changes (also recorded as an addendum to doc 12) |
| `DECISION_MEMO_AI_2026-12-29.md` | 10. Decision memo |

Numbers: `uv run python scripts/p6_ai_costs.py` writes `../results/p6_ai_costs.json` in about a
second; tests in `tests/test_p6_ai_costs.py`. Prices were read on 2026-12-29 and will change.
