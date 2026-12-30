# Phase 6 Part 2: AI-assisted investment research

Written 2026-12-29 on branch `research/phase6-7-selection-options`, after revision 4 of the Phase
6/7 research. Desk research, offline cost modelling and synthetic calculations only: no paid API
call, no subscription, no GCP change, no forward experiment started, no trade.

**Revision 5** (second review, same day) corrects the multi-agent correlation (doc 04 §4), the
cost comparison and the $10 schedule (docs 05, 06), and the human-AI framework (doc 03), and adds
execution-ready packages for experiments X1, X2 and X6 in `experiments/ai/` (see
`experiments/ai/README.md`). What changed and why: `../CORRECTIONS_2026-12-29_REV5.md`. What Brian
would need to approve: `../EXECUTION_CHECKLIST_REV5.md`. Earlier versions of the changed documents
are in `../superseded/` (suffix `_v1`, and `_v1_1` for the memo).

**Revisions 5.1 and 5.2** (2026-12-30) make the X1, X2 and X6 packages runnable end to end and fix
the faults found by walking them through Brian's own steps; doc 06 §0a and the memo are updated.
The current checklist is `../EXECUTION_CHECKLIST_REV5_2.md`, the corrections
`../CORRECTIONS_2026-12-29_REV5_1.md` and `../CORRECTIONS_2026-12-30_REV5_2.md`. Revision 5.1 copies
are in `../superseded/` (suffix `_rev5_1`).

Start with `DECISION_MEMO_AI_2026-12-29.md`.

| File | Deliverable |
|---|---|
| `01_LITERATURE_REVIEW.md` | 1. Literature review: agents, forecasting, contamination, debate, routing, bias |
| `02_UNIVERSE_REASSESSMENT.md` | 2. Reassessment of the opportunity universe; knowledge vs forecast vs economic advantage |
| `03_HUMAN_AI_FRAMEWORK.md` | 3. Human-AI framework (revision 5): outcome-scored contrasts H1 vs A2, H2 vs H1, AI beyond a time-matched review, H2 vs A2; power; contamination; trust ledger |
| `04_AGENT_ARCHITECTURE.md` | 4. Architecture and alternatives (D1 rules + one model, D2 specialists, D3 debate); correlated-agent simulation (§4 revision 5: calibrated to observed error correlation) |
| `05_COST_AWARE_ROUTING.md` | 5. Tiers L0-L4 and human, cascade, value of information, suppression controls, Mac and GCP assessment |
| `06_COST_COMPARISON.md` | 6. Revision 5: verified prices, tiers on one workload, savings by lever, monthly costs with and without batch and cache, one-time experiment costs, $10 schedule (required returns stay in the v1 copy, §4) |
| `07_BENCHMARK_EVALUATION_DESIGN.md` | 7. Metrics, ingredient ladder, adversarial examples, cheap experiments X1-X6, sample sizes |
| `08_FAILURE_MODES.md` | 8. The case against, failure modes, results against the proposed design, stop rules |
| `09_ROADMAP_CHANGES.md` | 9. Proposed roadmap changes (also recorded as an addendum to doc 12) |
| `DECISION_MEMO_AI_2026-12-29.md` | 10. Decision memo |

Numbers: `uv run python scripts/p6_ai_costs_rev5.py` writes `../results/p6_ai_costs_rev5.json` in
about a second (tests in `tests/test_ai_eval.py`); the revision 1 script `scripts/p6_ai_costs.py`
and its JSON are kept unchanged. Correlated-agent figures: `scripts/p6p7_rev5.py` and
`src/pts/research/agent_votes.py`. Prices were read on 2026-12-29 and will change; the Gemini Flash
price doubles on 2027-01-01.
