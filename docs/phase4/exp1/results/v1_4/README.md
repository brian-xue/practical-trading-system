# Experiment 1 results v1.4 (minimum-fee correction, 2026-12-27)

These files are reruns with the v1.4 simulator correction (repeated small sales under a minimum
fee; see `../../CORRECTIONS_V14_2026-12-27.md`). The scripts, seeds, path counts and the frozen
confirmation protocol (`exp1-confirmation-v1`) are unchanged; only the simulator code differs.
The earlier result sets (`../`, `../v1_1_bugfix/`, `../v1_2/`) are kept as they were. v1.3
changed no result, so v1.2 is the set compared here.

| File | Command | Compared with v1.2 |
|---|---|---|
| `reviewer_repro.json` | `scripts/p4e1_reviewer_repro.py --out docs/phase4/exp1/results/v1_4/reviewer_repro.json` | identical |
| `turnover.json` | `scripts/p4e1_turnover.py --paths 300 --out docs/phase4/exp1/results/v1_4/turnover.json` | identical |
| `exploration.json` | `scripts/p4e1_explore.py --paths 300 --out docs/phase4/exp1/results/v1_4/exploration.json` | 6 of 1,601 policy cells move, all in the whole-share account-scale stage (b4); largest −0.032 pp (standard error 0.91 pp) |
| `confirmation.json` | `scripts/p4e1_confirm.py --out docs/phase4/exp1/results/v1_4/confirmation.json` | identical; same classifications |
| `attribution.json` | `scripts/p4e1_attribution.py --res-dir docs/phase4/exp1/results/v1_4` | identical |

"Identical" means every number agrees with v1.2 to a relative tolerance of 1e-12 (runtimes and
library versions excluded). Run each with `uv run --frozen python`; total about 25 minutes on 4
cores.

Detail: `../../bugfix_v14/result_changes.json` (written by `scripts/p4e1_v14_compare.py`).
