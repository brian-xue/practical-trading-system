# Phase 4 — Experiment 1: cost-aware dynamic position management

Branch `research/phase4-dynamic-trading`. Brief received 2026-12-24. All evidence is
synthetic. Start with `FINAL_REPORT.md` and `DECISION_MEMO.md`. The simulator was corrected on
2026-12-25 after an independent review (`CORRECTIONS_BUGFIX_2026-12-25.md`); the frozen results
are kept, the corrected reruns are in `results/v1_1_bugfix/`. No confirmed conclusion changed;
one exploratory statement about $1,000 accounts was narrowed to a minimum-fee effect. A second
review led to five more simulator corrections (v1.2, `CORRECTIONS_V12_2026-12-25.md`; reruns in
`results/v1_2/`): the confirmation, attribution and turnover results are identical to v1.1, and
30 small-account exploration cells move by at most 0.14 pp. A last correction (v1.3,
`CORRECTIONS_V13_2026-12-25.md`) makes a passive gross-limit breach a mandatory cut that the
minimum trade size cannot drop; no published result uses a minimum trade size, so no result
changed. **Experiment 1 is closed (2026-12-25).** On 2026-12-27 the deferred minimum-fee issue
(repeated small sales at unchanged prices and targets) was fixed (v1.4,
`CORRECTIONS_V14_2026-12-27.md`; reruns in `results/v1_4/`): confirmation, attribution and
turnover are identical, 6 whole-share exploration cells move by at most 0.032 pp, and no
conclusion changes.

## Documents

| File | Content |
|---|---|
| `FINAL_REPORT.md` | Answers to the brief's twelve questions, reviewer reproduction, surprises |
| `DECISION_MEMO.md` | Seven recommendations and three owner decisions |
| `PRACTICAL_DECISION_RULES.md` | Decision table for eight investor questions (§16) |
| `TARGETED_LITERATURE_REVIEW.md` | Academic results by cost type; 12 practitioner entries; evidence against |
| `CLOSED_LOOP_ARCHITECTURE.md` | Phase 4.0 runner: layers, timeline, state, mandatory vs discretionary trades |
| `EXECUTION_AND_ACCOUNTING_AUDIT.md` | Corrections to first-round demos, Phase 3 compatibility, invariants, known simplifications |
| `TURNOVER_DECOMPOSITION.md` | Where Phase 3's 41.6× turnover comes from |
| `CORRECTIONS_2026-12-25.md` | Wording correction to the turnover split (no numbers changed) |
| `CORRECTIONS_BUGFIX_2026-12-25.md` | Five simulator issues from the independent review: root causes, fixes, tests, effect on results (v1.1) |
| `CORRECTIONS_V12_2026-12-25.md` | Five further simulator issues from the second review: persistent exits, mandatory cuts below the minimum trade size, exact minimum fees, post-fee cap check, suspension marks (v1.2) |
| `CORRECTIONS_V13_2026-12-25.md` | Gross-limit breach left unresolved by the minimum trade size; only cuts exempt; no result changed (v1.3, closes Experiment 1) |
| `CORRECTIONS_V14_2026-12-27.md` | Repeated small sales under a minimum fee: fee-aware gross cut, fee floor on discretionary orders, relative gross tolerance; no conclusion changed (v1.4) |
| `EXPERIMENTAL_DESIGN.md` | Market, environments, policy families, fairness rules, stages, runtime |
| `EXPLORATORY_RESULTS.md` | Stage B results (300 paths per cell) |
| `POLICY_COMPARISON.md` | Family-by-family verdicts (A–J) and candidate reduction |
| `CONFIRMATION_PROTOCOL.md` | Frozen protocol, committed in 452e5a4 before the run |
| `CONFIRMATION_RESULTS.md` | Frozen confirmation, 4,000 paired paths per cell |
| `ECONOMIC_ATTRIBUTION.md` | Gross vs cost decomposition, capture retained, break-evens |
| `ROBUSTNESS_AND_FAILURE_MODES.md` | Failure modes and what is visible at decision time |

## Code and outputs

| Path | Content |
|---|---|
| `src/pts/portfolio/position/` | Closed-loop runner (`sim.py`), policies (`managers.py`), targets, metrics |
| `src/pts/strict_json.py`, `scripts/check_strict_json.py` | Strict JSON writer and checker |
| `scripts/p4e1_reviewer_repro.py` | §13 reproduction → `results/reviewer_repro.json` |
| `scripts/p4e1_turnover.py` | Turnover decomposition → `results/turnover.json` |
| `scripts/p4e1_explore.py` | Stage B → `results/exploration.json` (537 s) |
| `scripts/p4e1_confirm.py` | Frozen confirmation → `results/confirmation.json` (626 s) |
| `scripts/p4e1_attribution.py` | Attribution → `results/attribution.json` |
| `scripts/p4e1_bugfix_repro.py` | The five review cases → `bugfix/repro_before.json`, `bugfix/repro_after.json` |
| `scripts/p4e1_bugfix_compare.py` | v1 vs v1.1 results → `bugfix/result_changes.json` |
| `results/v1_1_bugfix/` | All five result sets rerun with the corrected simulator (v1 files unchanged) |
| `scripts/p4e1_v12_repro.py` | The five second-review cases and the 300-path fee diagnostic → `bugfix_v12/repro_before.json`, `bugfix_v12/repro_after.json` |
| `scripts/p4e1_v12_compare.py` | v1.1 vs v1.2 results → `bugfix_v12/result_changes.json` |
| `results/v1_2/` | All five result sets rerun with the v1.2 simulator (v1 and v1.1 files unchanged) |
| `scripts/p4e1_v14_repro.py` | The minimum-fee cases (sales at flat prices, gross cut, random-walk control) |
| `scripts/p4e1_v14_compare.py` | v1.2 vs v1.4 results → `bugfix_v14/result_changes.json` |
| `results/v1_4/` | All five result sets rerun with the v1.4 simulator (earlier sets unchanged) |
| `scripts/p4e1_figures.py` | Figures 1–10 → `figures/` |
| `scripts/p4e1_report_tables.py` | Markdown tables for `CONFIRMATION_RESULTS.md` |
| `configs/confirmation_v1.json` | Frozen configuration |
| `tests/test_position_rules.py`, `tests/test_position_sim.py`, `tests/test_position_bugfix.py`, `tests/test_position_v12.py`, `tests/test_position_v13.py`, `tests/test_position_v14.py`, `tests/test_p4_demos.py` | Tests |

## Seeds

| Use | Seed | Paths |
|---|---|---|
| Demonstrations (first round) | 20261224 | per demo |
| Turnover decomposition | 20261225 | 300 |
| Exploration | 20261227 | 300 per cell |
| Confirmation | 20261228 | 4,000 per cell |
| Ranking cells | 20261229 | 2,000 per cell |
| Reviewer reproduction | the D5 seed | 2,000 |

## Runtime

Four CPU cores. Exploration 537 s; confirmation 626 s; turnover, reviewer reproduction and
attribution under two minutes each; figures about a minute. A 6,000-path confirmation would
take about 16 minutes.

## Figures

1 net growth vs speed; 2 cost vs speed; 3 turnover vs signal half-life; 4 capture vs
turnover; 5 cost–speed surface; 6 risk–return–turnover; 7 no-trade region (constructed);
8 response to a sudden target change (constructed); 9 signal breakdown; 10a representative
wealth paths; 10b exposure leak of trade-to-boundary bands.

## Reproduce

```
uv run --frozen python scripts/p4e1_confirm.py
uv run --frozen python scripts/p4e1_attribution.py
uv run --frozen python scripts/p4e1_figures.py
uv run --frozen python scripts/check_strict_json.py docs/phase4
```
