# Independent review brief (Track G)

One review before every confirmation run; none for exploratory work. The reviewer is a
separate agent session with fresh context. Keep it light: a short list of findings, each
answered before the run, with the answers recorded alongside the ledger entry.

## What the reviewer gets
1. The paper-to-code specification or pre-registration (`docs/templates/PAPER_TO_CODE_SPEC.md`).
2. The code diff since the last reviewed commit.
3. The **discovery** results only (period ending 2021-12-31) and the ledger rows for the idea.

## What the reviewer never gets
- Any locked-validation (2022-2026) output. Locked runs write to `runs/locked/`, which is
  not shared; `pts.locked` refuses to produce locked results outside a committed
  confirmation run, and `scripts/locked_reuse_report.py` lists looks without results.
- The forward record's private files.

## Checklist
Answer each with "fine", or a finding with file and line.

1. **Look-ahead:** every input has a public-from rule (`pts.data.availability`) and is used
   only after it; fund holdings by SEC filing date; factor files with their lag.
2. **Survivorship and delistings:** point-in-time membership; delisting returns from
   verified proceeds or SEC classification first, heuristics flagged; share of imputed
   returns reported; the 20 largest moves checked.
3. **Costs:** spread estimates, turnover, borrow and financing for any short; costs in
   every reported return.
4. **Trial count:** all configurations tried are in the ledger; the count matches the spec;
   no silent re-runs.
5. **Holdout discipline:** discovery ends 2021-12-31; the confirmation run is pre-written and
   committed; the locked-look count for the signal.
6. **Evidence:** IC with Newey-West t, deciles and spread, factor alpha, permutations, build
   vs buy and the two mandatory benchmarks, read against the pre-registered economic
   objective.
7. **Deviations:** every deviation from the paper is listed in the spec.

## Output
A list of findings (severity: blocks the run / fix before run / note), and nothing else.
The author records a response to each before the confirmation run.
