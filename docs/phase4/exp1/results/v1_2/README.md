# Experiment 1 results v1.2 (final simulator corrections, 2026-12-25)

These files are reruns with the v1.2 simulator corrections (code `32599ba`). The scripts, seeds,
path counts and the frozen confirmation protocol (`exp1-confirmation-v1`) are unchanged; only
the simulator code differs. The frozen v1 files (`../`) and the v1.1 reruns (`../v1_1_bugfix/`)
are kept as they were.

| File | Command | Compared with v1.1 |
|---|---|---|
| `reviewer_repro.json` | `scripts/p4e1_reviewer_repro.py --out docs/phase4/exp1/results/v1_2/reviewer_repro.json` | identical |
| `turnover.json` | `scripts/p4e1_turnover.py --paths 300 --out docs/phase4/exp1/results/v1_2/turnover.json` | identical |
| `exploration.json` | `scripts/p4e1_explore.py --paths 300 --out docs/phase4/exp1/results/v1_2/exploration.json` | 30 of 1,601 policy cells move, all in whole-share account-scale cells (b4); largest −0.14 pp |
| `confirmation.json` | `scripts/p4e1_confirm.py --out docs/phase4/exp1/results/v1_2/confirmation.json` | identical; same classifications |
| `attribution.json` | `scripts/p4e1_attribution.py --res-dir docs/phase4/exp1/results/v1_2` | identical |

"Identical" means every number agrees with v1.1 to a relative tolerance of 1e-12 (runtimes and
library versions excluded). The identical files are kept so that this folder is a complete set.
Run each with `uv run --frozen python`; total about 25 minutes on 4 cores.

Detail: `../../bugfix_v12/result_changes.json` (written by `scripts/p4e1_v12_compare.py`) and
`../../CORRECTIONS_V12_2026-12-25.md` §5.
