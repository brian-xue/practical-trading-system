# Phase 4 Experiment 2 — Dynamic exit, re-entry and signal breakdown detection

Branch `research/phase4-dynamic-trading`, 2026-12-27. Synthetic paths only: no market data, no
thresholds fitted to real returns, no paper or live trading. The Phase 5 shadow system and
`configs/ops/shadow_v1.yaml` are untouched.

Start with `RECOMMENDATION_MEMO.md`, then `FINAL_REPORT.md`.

| File | Contents |
|---|---|
| `RECOMMENDATION_MEMO.md` | one-page recommendation for the next stage |
| `FINAL_REPORT.md` | the ten questions answered, with representative trajectories |
| `LITERATURE_REVIEW.md` | academic and practitioner sources, contradictions, methods chosen |
| `PROTOCOL.md` | frozen confirmation protocol (`exp2-confirmation-v1`), claims, tests, predictions |
| `CONFIRMATION_RESULTS.md` | run record, test results, claim and prediction check, post-hoc skill check |
| `ATTRIBUTION_AND_SENSITIVITY.md` | exposure, cost and timing attribution; cost, account size and skill sensitivity; persistence break-even |
| `FAILURE_MODES.md` | where each method fails and why |
| `DECISION_RULES.md` | practical rules that follow from the results |
| `results/` | exploration and confirmation JSON, `confirm_tables.md`, `confirm_tests.json`, `posthoc_misspec.json` |
| `figures/` | figures 1 to 7 (figures 6 and 7 are illustrations, not evidence) |

The simulator correction made before this experiment (minimum fee, v1.4) is documented in
`../exp1/CORRECTIONS_V14_2026-12-27.md`.

Reproduce from the repository root (about two hours on 4 CPUs for the confirmation):

```
uv run --frozen pytest tests/test_p4e2.py -q
for s in grid sweep signal; do uv run --frozen python scripts/p4e2_explore.py $s; done
for s in match ab decomp signal tests; do uv run --frozen python scripts/p4e2_confirm.py $s; done
uv run --frozen python scripts/p4e2_report.py all
uv run --frozen python scripts/p4e2_misspec_check.py   # post-hoc check, outside the frozen protocol
```
