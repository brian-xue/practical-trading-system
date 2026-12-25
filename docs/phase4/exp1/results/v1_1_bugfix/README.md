# Experiment 1 results v1.1 (corrected simulator, 2026-12-25)

These files are reruns of the frozen v1 result sets in `../` with the simulator corrections of
2026-12-25 (code `dccd98b`). The scripts, seeds, path counts and the frozen confirmation protocol
(`exp1-confirmation-v1`) are unchanged; only the simulator code differs. The v1 files are kept as
they were.

| File | Command |
|---|---|
| `reviewer_repro.json` | `scripts/p4e1_reviewer_repro.py --out docs/phase4/exp1/results/v1_1_bugfix/reviewer_repro.json` |
| `turnover.json` | `scripts/p4e1_turnover.py --paths 300 --out docs/phase4/exp1/results/v1_1_bugfix/turnover.json` |
| `exploration.json` | `scripts/p4e1_explore.py --paths 300 --out docs/phase4/exp1/results/v1_1_bugfix/exploration.json` |
| `confirmation.json` | `scripts/p4e1_confirm.py --out docs/phase4/exp1/results/v1_1_bugfix/confirmation.json` |
| `attribution.json` | `scripts/p4e1_attribution.py --res-dir docs/phase4/exp1/results/v1_1_bugfix` |

Run each with `uv run --frozen python`. Total runtime about 25 minutes on 4 cores.

What changed relative to v1: `../../bugfix/result_changes.json` (written by
`scripts/p4e1_bugfix_compare.py`) and `../../CORRECTIONS_BUGFIX_2026-12-25.md` §4. In short:
the reviewer reproduction is identical, the confirmation classifications are identical, and
material changes are confined to the $1,000 whole-share exploration cells.
