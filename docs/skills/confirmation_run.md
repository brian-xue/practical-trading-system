# Skill: confirmation run on the locked 2022-2026 period

1. The discovery work is finished and frozen; the review (`docs/REVIEW_BRIEF.md`) is done
   and answered.
2. Write `docs/prereg/<signal>.md`: the exact config, the statistics to be read and what
   counts as a pass, then commit it.
3. Config: `purpose: locked_validation`, `stage: 2`,
   `locked: {signal_id: <id>, prereg_file: docs/prereg/<signal>.md}`,
   `data.first_decision` on or after 2022-01-01, `data.end` by 2026-12-31.
4. Run once. A second look needs `locked.reuse_reason` and is counted; run
   `scripts/locked_reuse_report.py` and report the count with the result.
5. Results stay in `runs/locked/` and are not shown to the reviewer.
