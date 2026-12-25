# Experiment 1 corrections, 2026-12-25

## Turnover split wording

Earlier versions of `TURNOVER_DECOMPOSITION.md` (section 4), `FINAL_REPORT.md` (question 2),
`EXPLORATORY_RESULTS.md`, `PRACTICAL_DECISION_RULES.md`, `POLICY_COMPARISON.md` (family G)
and the blog notes described Phase 3's 41.6× turnover as "about 70% eligibility crossings and
about 30% forecast noise", as if these were parts of one split. They are two different splits:

- **Accounting split (where the trades land):** 29.3× from names entering or leaving the
  eligible set, 12.2× from weight changes among names held at both dates.
- **Ablation (what noise causes):** removing forecast noise lowers turnover from 41.6× to
  29.2×.

The similar shares are a coincidence, and some crossings are themselves caused by noise, so
crossings cannot be read as signal turnover. `TURNOVER_DECOMPOSITION.md` section 4 point 2
also equated the 70% share of crossings with the signal changing sign; it now cites the
ablation instead.

No numbers, results files or frozen documents changed. `CONFIRMATION_PROTOCOL.md` (frozen at
452e5a4) states only the accounting share of crossings, which is correct, and is unchanged.
