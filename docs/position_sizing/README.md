# Position sizing and capital allocation

**Finding: across 18 simulated markets, no sophisticated sizing method gave a dependable gain over equal weight at the same exposure.** Total exposure, the number of names and simple caps decide most of the
outcome. Start with the [decision memo](10_DECISION_MEMO.md).

| | Document | Answers |
|---|---|---|
| 00 | [Protocol](00_PROTOCOL.md) | What was declared before the evaluation runs |
| 01 | [Phase 7 correction memo](01_PHASE7_CORRECTION_MEMO.md) | What was wrong in the options work, and what changed |
| 02 | [Literature and practice](02_LITERATURE_AND_PRACTICE.md) | What others found, including failures |
| 03 | [Mathematics](03_MATHEMATICS.md) | How much data sizing needs, and why equal weight is hard to beat |
| 04 | [Simulation framework](04_SIMULATION_FRAMEWORK.md) | How the markets and rules work, and how to rerun them |
| 05 | [Comparative results](05_COMPARATIVE_RESULTS.md) | Every rule in every market |
| 06 | [Failure modes and sensitivity](06_FAILURE_MODES_AND_SENSITIVITY.md) | When each rule breaks; events; the four levels of sizing |
| 07 | [Small accounts](07_SMALL_ACCOUNTS.md) | What works from $5,000 to $100,000 |
| 08 | [AI-assisted sizing](08_AI_ASSISTED_SIZING_PROPOSAL.md) | What Phase 6 must show first |
| 09 | [Integration](09_INTEGRATION_ARCHITECTURE.md) | How a module could connect later |
| 10 | [Decision memo](10_DECISION_MEMO.md) | The nine questions, and what Brian decides |

Results are in `results/`: `development.json`, `evaluation.json` (declared), `followup_*.json` (sensitivity studies) and `posthoc_*.json` (run after seeing a surprise).

Everything is synthetic or mathematical unless marked as published. No market data, orders, accounts, Phase 6 files or the locked 2022-2026 period were used. No sizing policy has been adopted.
