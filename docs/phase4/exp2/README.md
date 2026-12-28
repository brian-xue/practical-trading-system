# Phase 4 Experiment 2 — Dynamic exit, re-entry and signal breakdown detection

Branch `research/phase4-dynamic-trading`, 2026-12-27. Synthetic paths only: no market data, no
thresholds fitted to real returns, no paper or live trading. The Phase 5 shadow system and
`configs/ops/shadow_v1.yaml` are untouched.

Start with `RECOMMENDATION_MEMO.md`, then `FINAL_REPORT.md`.

**Correction round v2 (2026-12-27).** An independent review of commit 407b957 found four
problems: look-ahead in the active-drawdown detector's start, drawdown-cap breaches, detection
statistics that counted late alarms, and a cooldown recommendation drawn from one episode shape.
`CORRECTIONS_V2_2026-12-27.md` records the fixes, the rerun under `PROTOCOL_V2_AMENDMENT.md`
and every changed conclusion. The frozen v1 protocol and results are kept as they were; the
reports carry marked corrections.

**Closeout v3 (2026-12-28), Experiment 2 closed.** `CLOSEOUT_2026-12-28.md` corrects the
attribution of the residual cap breaches (mostly intraday falls, not overnight gaps), the V-shape
wording (env2 episodes are intraday), the ActiveDrawdown formula in `DECISION_RULES.md`, three
over-broad recommendations, and the post-hoc misspecification claim (three cells beyond the
0.25 pp margin). No rerun, no threshold change; `results/v3/breach_attribution.json` holds the
breach split.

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
| `results/` | exploration and confirmation JSON, `confirm_tables.md`, `confirm_tests.json`, `posthoc_misspec.json` (frozen v1) |
| `PROTOCOL_V2_AMENDMENT.md` | correction protocol `exp2-correction-v2`, written before the v2 runs |
| `CORRECTIONS_V2_2026-12-27.md` | the four findings, fixes, before/after results, changed conclusions |
| `CLOSEOUT_2026-12-28.md` | closeout v3: wording and attribution corrections; Experiment 2 closed |
| `results/v3/` | `breach_attribution.json` (`scripts/p4e2_closeout.py`) |
| `results/v2/` | v2 JSON (`signal_v2`, `posthoc_misspec_v2`, `cap_v2`, `vshape_v2`, `tests_v2`) and `tables_v2.md` |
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

Correction round v2 (about 45 minutes on 4 CPUs):

```
uv run --frozen pytest tests/test_p4e2_v2.py -q
for s in cap vshape misspec signal tests; do uv run --frozen python scripts/p4e2_v2.py $s --workers 4; done
uv run --frozen python scripts/p4e2_v2_report.py
```
