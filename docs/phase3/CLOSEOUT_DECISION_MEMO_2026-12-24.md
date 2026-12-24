# Phase 3 closeout: decisions that need the owner

Date: 2026-12-24. Branch `feat/phase3-portfolio-core`. Short by design; the reasoning is in
`PHASE3_FINAL_REPORT.md`, `PAPER_TRADING_READINESS.md`, `M3_INTEGRATION_PLAN.md` and
`m32/SELECTION_VS_SIZING.md`.

## What was settled in this round (no approval needed)

- **Selection versus sizing.** In the frozen 6,000-path confirmation, 82% of half Kelly's 2.07 pp
  lead over equal weight at the same exposure is already there when Kelly's held names are equally
  weighted (66% at 20 bp, 69% with unequal volatilities; ordered, descriptive split). The reviewer's
  200-path follow-up reproduced exactly. Kelly's extra selection is close to a forecast cut-off in
  the one-factor markets we simulated, which is why top-k agrees with it on 95.6% of decisions.
- **Research defaults adopted** (as instructed): equal weight as the benchmark; capped linear
  positive-signal weighting as the default relative allocation; fixed fractional as a reference;
  capped fractional Kelly as a comparison; scenario-loss reporting and driver limits as risk
  tools; cash and abstention as legitimate decisions. None is a deployment rule.
- **Archived:** unconstrained Kelly variants, covariance-based and negative-weight fusion, exact
  optimization infrastructure, further relative-sizing research without new evidence (reasons in
  the final report, section 11).
- **Engineering:** 1,029 tests pass in the locked environment; ruff clean on new code; stable
  modules import no research code; trial merge into `main` has no conflicts.
- **Closeout blockers:** none found.

## Decisions for the owner

| # | Decision | Recommendation | Why it is yours |
|---|---|---|---|
| 1 | Merge M3 into `main` | Option A: one `--no-ff` merge of `integrate/phase3-m3` (pushed; points at the feature branch's closeout head); rollback `git revert -m 1 <merge>` | changes `main`; you asked to approve merges |
| 2 | Keep the stage-level JSON outputs (about 4.7 MB) in GitHub or move them to Drive before the merge | keep for now; they make every report number reproducible without a rerun | repository policy on generated data |
| 3 | Gross-exposure rule and market-premium assumption | leave open; synthetic work cannot set them | financial assumption |
| 4 | Personal drawdown tolerance | needed before any exposure rule | personal risk preference |
| 5 | Start paper-trading Stage 0 (offline dry runs, no account) | yes, when you want to begin; it needs nothing outside the repository | you said paper trading waits for your explicit approval |
| 6 | Create the Alpaca paper account and keys yourself, and choose the paper balance | when Stage 1 starts; keys stay on your machine, never in the repository or in a chat | accounts and credentials are yours |
| 7 | Where the pilot runs | your Mac for Stages 0–2; revisit a small cloud deployment after Stage 2 | a cloud scheduler past the free trial needs a billing upgrade |
| 8 | Whether H-E2 could ever run as a shadow sleeve in paper trading | not before its frozen forward record has data; long-only conflicts with its short leg | changes how a frozen forward protocol is used |
| 9 | Publish forward-record hashes in the public repository | your earlier open question; no change proposed | publication |
| 10 | Blog: review drafts 10, 11, 13, 14 and 12 v2.1; decide whether to split 12 | split 12 into 12a and 12b with an appendix | editorial and publication |
| 11 | Adopt screening protocol v2 for future forward cases | adopt for new cases only | research methodology |

## What does not need you

Further documentation upkeep, test maintenance, and Stage 0 design work inside the repository
once you approve item 5. Industry research continues under `INDUSTRY_RESEARCH_PLAN.md` without
touching trading. Your Case 03 forecast is due by 2027-01-25 and your Case 02 forecast by
2027-02-28, as before.
