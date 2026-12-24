# Review memo: Phase 3 correction round, 2026-12-23

Branch `feat/phase3-portfolio-core`. Not merged. Details in
[CORRECTNESS_AUDIT_2026-12-23.md](CORRECTNESS_AUDIT_2026-12-23.md),
[VALIDATION.md](VALIDATION.md), [INTERFACES.md](INTERFACES.md) and
[M3_EXPERIMENTAL_DESIGN.md](M3_EXPERIMENTAL_DESIGN.md). Forward Research changes are in
Drive (scoring amendment, journal entries J-2026-019 and J-2026-020, verification report).

## Confirmed

- All three P0 findings reproduced exactly: −$99,000 cash on an illiquid rotation; a
  100% false drawdown from one missing close; future-dated targets accepted.
- The same-day-close fallback mixes fill times within one rebalance (not look-ahead).
- The journal's hash chain (18 entries), all cited document hashes and both sealed
  commitments verify. The sealed files were hashed, not opened.

## Corrected

- Execution now funds purchases only from realized proceeds and available cash; unfilled
  quantities carry a reason; residual exposure is recorded. Invariants and tolerances are
  unchanged and stayed strict.
- Missing prices: carried marks with an age limit, explicit delisting events, no fill
  without an execution price, stale diagnostics.
- Timing: targets must be dated on their key; unique, increasing index; aligned inputs.
- Eight further findings (NaN targets, unknown ADV, minimum commission above proceeds,
  realized post-trade breaches, dropped last-session decisions, sizing equity, cost split,
  malformed indexes).
- Forward Research scoring: zero-denominator skill, percentage-point errors, derived
  questions not double counted, information-set fields, benchmark classes, bound and void
  resolution rules, honest sample counts. Original rules stay primary for the sealed
  forecasts.

## Rejected or narrowed

- No finding was rejected.
- "Same-day close fallback is look-ahead": narrowed. The close belongs to the execution
  session, so it is not future information; the problem is mixed fill times. Fixed anyway.
- "Resolve pandas deprecation warnings": none comes from the portfolio layer under pandas
  3.1.2. Two warnings remain in older modules (`pts/data/panel.py:80`,
  `pts/evaluate.py:94`) that frozen research uses; left untouched as outside M1–M2 scope.

## Unresolved

- The legacy simulator still values missing closes at zero and falls back to the same-day
  close. Whether any published result is affected is unknown until
  `missing_price_report` is run on the Mac snapshots (audit §5).
- Partial fills are not carried over; halts cannot be told from missing data.
- The feasibility loop is iterative; with several sleeves it can leave a little cash idle.

## Merge readiness (M1–M2)

Whole suite in the locked environment: 718 passed on this branch, 541 on unchanged `main`
(the difference is exactly the 177 portfolio tests); the same warnings, all from two older
modules. Lint clean. No known correctness failure remains in the portfolio layer. I'd call
it ready for merge review, with the limitations in the audit §7 accepted as known.

## M3 readiness

The design is ready for review, not for implementation. Two choices need a decision
first: the single-name downside floor (50% proposed) and scenario-loss versus volatility
driver budgets.

## Decisions for Brian

1. Merge M1–M2 after review, or hold.
2. Legacy simulator: run the missing-price check on the Mac snapshots, then either leave
   it or add a versioned `price_policy` defaulting to legacy.
3. Default stale-price limit (5 sessions) and whether hitting it should stop a run
   (proposed) or only flag it.
4. Approve the M3 design and its open choices.
5. Your independent forecasts (Case 03 by Jan 25, Case 02 by Feb 28), now with an
   information cutoff and a note of anything used beyond the dossiers.
