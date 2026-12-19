# Stage 2 engineering and research backlog

Items that do not block any registered experiment. Nothing here is worked on without a decision.

## Track B text (from the B-0 closure, 2026-12-19)
- Extract MD&As incorporated by reference to Exhibit 13 (about 10% of 10-K MD&As).
- Human reads of fresh rows 6, 14, 23 and the Amendment 7 audit rows 1, 6, 9, 13, 14 (optional;
  materials in `reports/b0/fresh_validation/` and `reports/b0/amendment7_check/`).
- Validate full-document extraction if full-document similarity is ever made primary.
- Item 1A heading-level parsing (would allow a heading-change measure).
- A usable-two-sessions delay sensitivity for B-1a (dropped in revision 2; see its section 11).
- `b1_run.py real`: the outcome-reading branch can only be exercised on real data; a crash there
  leaves a failed attempt that is repeated only with `--repeat-after-failed-attempt`.

## Track C prices (from the C-1 readiness report)
- IP after the 2026-12-07 spin-off (no positive adjusted close); see `C1_READINESS_REPORT.md`.
