# B-1 official run, attempt B1-0001: failed (record)

Date: 2026-12-19, run on Brian's Mac at the frozen commit b027dad (revision 3.1, config sha256
`5325cc99…`). Ledger rows: `B1-0001` (started) and `B1-outcome-0001` (failed), pushed in 32047f0.

## What happened

The preflight passed and the attempt row was written. The run then loaded the panel with its
labels and stopped inside `run_b1a`, in the pre-registered sensitivity "fresh filings only":

    ValueError: Cannot mask with non-boolean array containing NA / NaN values

No result file was written, nothing was printed after the snapshot line, and no statistic of
the real data was seen by anyone. The labels were in memory when the error happened, so the
attempt counts as one that may have read outcomes, which is why the ledger keeps it and a
repeat needs `--repeat-after-failed-attempt B1-0001`.

## Cause

`real_inputs` left-merges the universe panel onto the signal panel. A firm in the point-in-time
S&P 500 with no usable filing at a formation date gets no row in the signal panel, so its
`fresh` flag is missing after the merge. The sensitivity masked the panel with that flag
directly. The synthetic worlds always built the panel from the signal frame, so the flag was
never missing there; the inputs-only check does not run the analysis. The production shape was
not exercised end to end before the run.

## Fix (code only, no change to any frozen choice)

`src/pts/text/b1_pipeline.py`: a missing flag counts as not fresh. Such rows have no signal and
were already outside every IC, so the sensitivity's population is exactly the one the
pre-registration describes (firm-months whose primary filing is used for the first time).
The pre-registrations, the config and its sha256, the snapshots and the bindings are unchanged.

New tests in `tests/test_b1.py` build the panel and the events the way `real_inputs` does
(every signal column from the outer merge, left-merged onto a universe that has firms without
filings, production column names) and run every step of the real body after the inputs:
B-1a with all sensitivities, B-1b, the B-1b return secondary, the decision and the JSON write.
Both failed on the old code and pass on the new.

## Repeat

Under the existing retry rule (C-1 safeguards, `run_guard.check_prior_attempts`) the repeat is
recorded against B1-0001:

    uv run python scripts/b1_run.py real \
      --prereg-sha256-b1a 520a30a3618d982e83ebf67e66791726cf543a58eb90f7d4e3feb92b3b06a448 \
      --prereg-sha256-b1b 1aa96467aca54a3715224b814d7b20c7b9f2911420d006d4cbaeee822c845ac2 \
      --repeat-after-failed-attempt B1-0001
