# Phase 4 Experiment 3 — Volatility monetization, dip buying, grid trading and dynamic inventory

Branch `research/phase4-dynamic-trading`, 2026-12-28. Synthetic markets only: no market data, no
parameters fitted to historical returns, no paper or live trading. The Phase 5 shadow system and
`configs/ops/shadow_v1.yaml` are untouched.

Start with `RECOMMENDATION_MEMO.md`, then `FINAL_REPORT.md`.

**Result in one line.** Fluctuations can be monetized only through price-level predictability; without it
no policy beat a constant mix at the same exposure by the 0.25 pp margin, and with it the gain is fragile to
trends, breaks and estimation. One weak candidate (CORE70_dip); no strategy recommended for building.

**Correction round v2 (2026-12-28).** Three engine defects fixed (confirmation verdicts identical); the
"20% deviations" boundary withdrawn and replaced by per-policy maps; CORE70_dip reassessed against passive
benchmarks. Start with `CORRECTIONS_V2_2026-12-28.md` for what changed.

**Final correction round v3 (2026-12-28).** Floating-point affordability and integer-capital defects
fixed (confirmation verdicts identical); one primary benchmark (the exposure-matched monthly mix) from
screening to final test; a Monte Carlo power analysis of the ten-year monthly autocorrelation test; the
historical validation proposal revised to four separated stages. Start with
`CORRECTIONS_V3_2026-12-28.md`.

Experiment 2 was closed before this experiment started (`../exp2/CLOSEOUT_2026-12-28.md`).

| File | Contents |
|---|---|
| `RECOMMENDATION_MEMO.md` | one-page recommendation and the decisions left to Brian |
| `FINAL_REPORT.md` | the five situations, the theory predictions checked, the twelve questions |
| `LITERATURE_REVIEW.md` | academic and practitioner sources with links and evidence labels |
| `MATH_FOUNDATIONS.md` | wealth algebra, zero log drift against a price martingale, ten questions, hand examples |
| `TAXONOMY.md` | 39 policies and 31 markets |
| `PROTOCOL.md`, `protocol.json` | frozen confirmation protocol `exp3-confirm-v1` |
| `EXPLORATION_RESULTS.md`, `EXPLORATION_TABLES.md` | exploration (seeds 31001/31002) |
| `CONFIRMATION_RESULTS.md`, `CONFIRMATION_TABLES.md` | confirmation (seed 31003) and every secondary metric |
| `ATTRIBUTION.md` | exposure, rebalancing, timing, mean-reversion and cost decomposition |
| `MECHANISM_RESULTS.md`, `MECHANISM_TABLES.md` | experiments 6.1 to 6.6, invalidation, execution bounds, multiple assets |
| `SENSITIVITY_BOUNDARIES.md` | the ten decision-boundary questions and robust or fragile regions |
| `FAILURE_MODES.md` | failure modes, tail risk, hidden risks of grid reports, trajectories |
| `ACCOUNTING_AND_EXECUTION_TESTS.md` | the 59 tests and hand-calculated examples |
| `DECISION_RULES.md` | practical rules |
| `HISTORICAL_VALIDATION_PROPOSAL.md` | future falsification tests, revision 3 (not run; needs approval) |
| `CORRECTIONS_V2_2026-12-28.md` | v2 correction log: what survived, weakened or changed |
| `BOUNDARIES_V2.md` | corrected parameterization and per-policy profitability maps (supplementary) |
| `CORE70_DIP_ROBUSTNESS.md` | CORE70_dip against four benchmarks, impairment analysis (post hoc) |
| `V2_TABLES.md` | generated tables for the two v2 studies |
| `CORRECTIONS_V3_2026-12-28.md` | v3 correction log: engine, benchmark alignment, power, proposal |
| `V3_TABLES.md` | generated tables: CORE70_dip against two benchmarks, power analysis, v3 reruns against v2 |
| `results/` | frozen v1 JSON for exploration, confirmation, verdicts, mechanism studies and math checks |
| `results_v2/` | engine-fix reruns and the v2 studies (see its README) |
| `results_v3/` | v3 engine-fix reruns, benchmark maps and power analysis (see its README) |
| `figures/` | reversion boundary, cost by spacing, trajectories, confirmation, impairment, v2 region maps, v3 benchmark maps |

Code: `src/pts/portfolio/position/inventory.py` (engine), `policies3.py`, `env3.py`, `exp3.py`;
scripts `scripts/p4e3_*.py`; tests `tests/test_p4e3_inventory.py` and
`tests/test_p4e3_execution_v2.py` and `tests/test_p4e3_execution_v3.py`. Reproduction commands are at the end of
`FINAL_REPORT.md`.

## Corrections

- 2026-12-28, wording only. Several documents said that without predictability every policy was "at or
  below" its matched constant mix. A few cells were slightly above it (confirmation: CM60_trend_gated
  +0.06 pp and CORE90_grid +0.05 in A6, CORE70_dip +0.03 and DIP_peak_dollar +0.02 in A3; exploration:
  up to +0.16 pp, within noise). What F1 supports is that no policy beat its matched mix by the 0.25 pp
  margin. FINAL_REPORT, RECOMMENDATION_MEMO, DECISION_RULES, SENSITIVITY_BOUNDARIES, EXPLORATION_RESULTS,
  MECHANISM_RESULTS, this README and the Phase 4 ROADMAP are corrected. PROTOCOL.md is frozen and keeps
  the old sentence in its summary of exploration (line 12); no result and no conclusion changes.
- 2026-12-28, correction round v2. Execution engine, parameterization, boundaries, CORE70_dip and
  interpretation; see `CORRECTIONS_V2_2026-12-28.md`. PROTOCOL.md and `results/` are unchanged.
- 2026-12-28, final correction round v3. Execution engine (exact-budget orders, integer capital),
  benchmark alignment, power analysis, proposal revision 3, documentation; see
  `CORRECTIONS_V3_2026-12-28.md`. PROTOCOL.md, `results/` and `results_v2/` are unchanged.
