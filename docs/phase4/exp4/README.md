# Phase 4 Experiment 4 — Capital deployment, dollar-cost averaging and cash-flow-aware portfolio management

Branch `research/phase4-dynamic-trading`, 2026-12-28. Synthetic markets and a literature review
only: no market data, nothing fitted to historical returns, no paper or live trading. The Phase 5
shadow system and `configs/ops/shadow_v1.yaml` are untouched. Experiment 3 results are preserved
as they were.

Start with `RECOMMENDATION_MEMO.md`, then `FINAL_REPORT.md`.

**Result in one line.** Without information that predicts returns, invest capital and
contributions when they arrive and let contributions do the rebalancing; every delay, reserve or
dip rule lowered expected wealth with no advantage over holding the same lower exposure (revision
v2: the difference is zero within its error), and conditional rules paid only with a synthetic
regime signal that was right on 60% of days and 86% of the time after smoothing, in regimes that
last hundreds of sessions.

| File | Contents |
|---|---|
| `RECOMMENDATION_MEMO.md` | the six distinctions the brief asked for, in one page |
| `FINAL_REPORT.md` | answers to the eight research questions and the ten mathematical questions |
| `DECISION_FRAMEWORK.md` | a step-by-step practical procedure |
| `LITERATURE_REVIEW.md` | academic and practitioner sources with links and evidence labels, written before simulation |
| `MATH_FOUNDATIONS.md` | the account with external flows, the central identity, Q1 to Q10, hand-checkable examples |
| `ACCOUNTING_SPEC.md` | wealth, flows, TWR, MWR, unitised drawdown, exposure-matched glide, decomposition |
| `TAXONOMY.md` | policy families 4A to 4E, environments, scenarios A to D |
| `EXPLORATION_RESULTS.md` | exploration (seeds 41xxxx) |
| `PROTOCOL.md`, `protocol.json` | frozen confirmation protocol `exp4-confirm-v1` (commit 82ef882) |
| `CONFIRMATION_RESULTS.md` | the 18 verdicts and secondary measures (seeds 44xxxx) |
| `MECHANISM_SENSITIVITY.md` | supplementary decomposition, distributions, contribution ratio, margins (seeds 45xxxx) |
| `FAILURE_MODES.md` | where the recommendations fail, limitations, defects found |
| `CORRECTIONS_2026-12-28.md` | documentation corrections after review (units, memo bottom line, H6b wording) |
| `figures/` | eight figures drawn from the stored results |
| `results_v2/` | every number in the reports after the v2 corrections, as JSON (v2.2 adds `explore_income_v22.json` and `se_check_h6.json` beside the unchanged files) |
| `results/` | the original v1 results, kept for audit |
| `CORRECTIONS_V2.md` | the v2 correction report with addenda v2.1 and v2.2 (withdrawal sales, turnover, starting holdings, H6 standard errors): findings, fixes, tests, before and after |

## Figures

| File | Shows |
|---|---|
| `lump_vs_dca.png` | lump sum against 3 to 24-month schedules: terminal wealth and the paired gap |
| `dip_waiting.png` | the cost of waiting for 5 to 20% dips, arrival probability and price paid |
| `deployment_duration.png` | schedule length against the mean log gap to investing at once, downside and drawdown |
| `tactical_cash.png` | tactical reserve size against cost and downside, $1,000 a month for 10 years |
| `contribution_ratio.png` | four-asset portfolio: how far contributions alone hold the mix as the contribution-to-wealth ratio falls |
| `information.png` | signal accuracy and valuation noise needed for conditional deployment |
| `trajectories.png` | representative accounts under different policies with identical cash flows |
| `confirmation.png` | the 18 confirmation intervals against the margin |

## Reproduction

From the repository root, with the locked environment (`uv sync --frozen` once):

```
uv run python scripts/p4e4_math_check.py          # analytic checks -> results_v2/math_checks.json
uv run python scripts/p4e4_explore.py all         # exploration -> results_v2/explore_*.json
uv run python scripts/p4e4_confirm.py             # confirmation -> results_v2/confirm.json (checks the protocol hash)
uv run python scripts/p4e4_mechanism.py all       # supplementary -> results_v2/mech_*.json
uv run python scripts/p4e4_mechanism.py margin    # margin sensitivity -> results_v2/mech_margin.json
uv run python scripts/p4e4_corrections_v2.py      # v2 diagnostics -> results_v2/corrections_*.json
uv run python scripts/p4e4_figures.py             # figures from the stored JSON
uv run pytest -q tests/test_p4e4_cashflow.py tests/test_p4e4_analytics.py
```

Single sections can be run by name, for example `scripts/p4e4_explore.py dip` or
`scripts/p4e4_confirm.py H1a H3b`. The full exploration and confirmation runs take hours on four cores;
set `OMP_NUM_THREADS=1` when running sections in parallel. The confirmation script
refuses to run if `PROTOCOL.md` does not match the hash recorded in `protocol.json`.
