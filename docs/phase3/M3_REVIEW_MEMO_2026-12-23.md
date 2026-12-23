# Review memo: M3.0 and M3.1, and the M3 method amendment

Date: 2026-12-23. Branch `feat/phase3-portfolio-core`, continuing from 222250f. Not merged,
no pull request. Synthetic work only: no market backtest, no paper or live trading, no
data purchase, no change to frozen research, the forward journal, scoring rules or sealed
forecasts.

Labels: **[V]** verified by a run or test; **[D]** derivation; **[A]** assumption;
**[O]** open.

## 1. What was delivered

| # | Deliverable | Where |
|---|---|---|
| 1 | M3 design amendment v1.1 (Part 3) | `docs/phase3/M3_DESIGN_AMENDMENT_2026-12-23.md` |
| 2 | M3.0 synthetic experiment harness | `src/pts/portfolio/harness/`, `docs/phase3/M3_HARNESS.md` |
| 3 | M3.1 scenario risk reporting | `src/pts/portfolio/scenario.py`, `INTERFACES.md` §8 |
| 4 | Calibration and validation report | `docs/phase3/M3_CALIBRATION_REPORT_2026-12-23.md` |
| 5 | Runtime and scaling estimates | same report, §4–5 |
| 6 | Literature and practitioner review | `docs/phase3/M3_LITERATURE_REVIEW_2026-12-23.md` |
| 7 | Validation report update | `docs/phase3/VALIDATION.md` |
| 8 | This memo | `docs/phase3/M3_REVIEW_MEMO_2026-12-23.md` |

Small result files: `docs/phase3/m3/` (smoke summary, selection grid, scaling). Per-path
outputs stay in the gitignored `runs/`.

## 2. Environments validated [V]

- **Generator:** 32 of 32 calibration checks pass at three seeds (max |z| 2.24–2.41).
  Drift, variance, correlation, fat tails, jumps, predictive IC (before and after a
  change), forecast-error correlation, regimes, events, liquidity stress and duplicates
  all match their configuration.
- **14 smoke environments at 500 paths:** zero and positive premium with zero alpha,
  positive and negative premium with alpha, time-varying premium, alpha that stops or
  reverses, negative IC, duplicates, fat tails with jumps, high costs with heavy noise,
  calibrated and overconfident events, and a liquidity shock in engine mode.
- **Selection grid, 96 cells at 200 paths:** true edge × number of candidates × noise ×
  correlation of estimation errors, for a threshold rule and a rank (top-1) rule.

Headline numbers:

1. **IC = 0 can beat cash** (positive premium, zero alpha: the no-information rule +3.25%
   vs cash +2.00%) and still lose 2.20% ± 0.38% a year to equal weight. The v1.0 failure
   condition for E2 was wrong and is corrected (amendment §1.1).
2. **Noise trading costs about its turnover times the cost rate:** 2.4–2.6% a year at
   about 51 round trips and 5 bp. With pure-noise forecasts both rules lose to equal
   weight in all 48 cells.
3. **Multiple comparisons hit rank rules:** the top-1 rule's winner's curse grows from 47
   to 87 bp a day as candidates go from 5 to 50 (noise ratio 4); the threshold rule's does
   not move. At noise ratio 4 a selected forecast overstates the true edge about 16 times.
4. **Inverse volatility adds nothing over equal weight here** (−0.02% to −0.14% a year,
   worse with fat tails and noisy volatility estimates).
5. **Events:** with correct timing a calibrated event rule earns +16.2% ± 1.9% a year
   (cash 2.0%) while invested 6% of the time, with a mean maximum drawdown of −49%.
   Symmetric overconfidence does not change it (+15.8% ± 2.0%): miscalibration matters
   only through sizing.

## 3. New correctness issues found this round

| Issue | Severity | Status |
|---|---|---|
| Event rule targeted the session it trades into; its gap happens before the fill, so it could never capture an event | High for event experiments (would have made every event result meaningless); no effect on M1–M2 | Fixed, regression test (f8be5c9) |
| Event environments ran on a 5-session rebalance, so the rule saw only events right after a rebalance date | Configuration | Fixed: event environments decide daily |
| Selection statistics use the session's continuous return only, so they say nothing about event rules | Documentation | Docstring and harness doc state it |
| Total-loss paths make `evaluate_path` raise | Limitation, known | Must be handled before M3.2 experiments with high floors or leverage |
| Scaling run timed under memory tracing (about 4× slower) | Measurement | Fixed: timing and memory measured in separate runs |
| `test_portfolio_constrained.py` (Part 1) imported `tests.test_portfolio_execution`, which works under `python -m pytest` but fails collection under plain `pytest` | Test harness only; no code effect | Fixed: imports the sibling module directly; passes under both |

No new M1–M2 issue was found. The harness's engine mode exercised the corrected engine on
100 liquidity-shock paths with participation limits and whole shares without an invariant
failure.

## 4. Theory that remains uncertain

- **[D, V] The feasible Kelly shrinkage in v1.0 is weak.** Replacing μ² by
  max(0, μ̂² − s²) loses to a fixed half Kelly whenever the true edge is at most twice its
  standard error, and to plug-in above that. No estimate-driven rule dominates; when the
  edge is no larger than its standard error, every such rule loses growth on average.
- **[D] Posterior variance barely changes a one-period Gaussian Kelly size;** the shrinkage
  comes from the posterior mean. Uncertainty does reduce size with non-log objectives,
  shared parameters across bets, unknown payoff sizes and any chance of total loss (a 1%
  ruin probability cuts the optimal weight from 1.00 to 0.34 in the worked example).
- **[O]** How large the selection adjustment must be in practice, since it depends on the
  number of candidates actually screened, which is hard to count for discretionary ideas.
- **[O]** Why correlated estimation errors helped the threshold rule in the grid.
- **[O]** Standard errors in the calibration checks may be a few percent too small (mean
  z² 1.15 against 1.0 ± 0.15).

## 5. What the literature review changed

1. Sizing cannot rescue weak forecasts; E2 and E3 now say what would invalidate a sizing
   method, and a method that loses to equal weight is a valid negative result.
2. Volatility targeting needs a DGP with a leverage effect to be tested fairly; added as
   E11, not yet built.
3. Forecast accuracy is reported but never counts as tradable value on its own.
4. Winner's curse and false discoveries are measured directly (selection grid).
5. Standalone scenario shocks with other assets at zero understate correlated losses;
   joint scenarios must state every shock (M3.1 already enforces this for joint
   scenarios).
6. Lower institutional cost estimates do not license lowering ours.

## 6. Is M1–M2 ready to merge?

**Yes, from the engineering side.** The final M1–M2 round's fixes are unchanged; the full
suite and lint pass (VALIDATION.md, this round's section); M3.0 and M3.1 only add modules
and do not change M1–M2 behaviour. Two choices remain yours before a merge: whether to
merge M1–M2 alone or together with M3.0–M3.1 (they are separate commits, so either works),
and whether the legacy simulator's missing-price behaviour should be versioned first
(audit §5; unchanged, by decision 3).

## 7. Evidence needed before M3.2

1. Ruin and total-loss paths handled and reported (probability of ruin, not an error).
2. A slower test signal, so cost drag does not dominate every comparison.
3. A leverage-effect switch in the DGP (for E11) and a crash-state correlation arm (E5).
4. Fixed confirmation seeds and minimum effects of interest per metric (amendment §3.3).
5. A decision on which sizing rules M3.2 compares first. Proposed: fixed fractional, a
   fixed fraction of Kelly with a cap, scenario-loss budgeting, and cash with a hurdle,
   all against equal weight and the exposure-matched benchmark. No estimate-driven
   shrinkage rule should be promoted on the strength of v1.0's formula.

## 8. Decisions that need your judgement

1. Merge M1–M2 now (alone or with M3.0–M3.1), or after the legacy-simulator versioning.
2. The minimum effect of interest for confirmation runs (proposed: 0.25% a year of growth,
   1 point of expected shortfall, 2 points of drawdown probability).
3. Which sizing rules M3.2 starts with (§7.5), and whether M3.2 may begin once items 7.1–7.4
   are done.
4. Whether to add volatility contribution as a reporting comparison now or keep it for
   later (decision 6 keeps it for later; no change proposed).
