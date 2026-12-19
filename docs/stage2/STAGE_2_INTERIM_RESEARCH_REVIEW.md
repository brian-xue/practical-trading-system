# Stage 2 interim research review

Revision 7, 2026-12-19. Supersedes revision 6, kept on Drive as
`STAGE_2_INTERIM_RESEARCH_REVIEW_v6_superseded.md`. Revision 6's sections are still valid
records: the A-3 audit, the F1-F7 classification, the method overstatements and the reusable
components inventory. This revision adds the B-1 closure and the strategic review Brian asked
for on 2026-12-19 at 17:20Z.

Detailed material:

- `CONSOLIDATED_HYPOTHESIS_EVIDENCE.md`: every hypothesis, its design and result.
- `RESEARCH_STRATEGY_AUDIT.md`: why results failed, the strategy audit, the feedback loop and the
  literature on sources of performance.
- `NEXT_STAGE_OPTIONS.md`: options A to F, success criteria, stopping rules and the
  recommendation.

Tags: [M] measured, [S] simulated, [A] assumed, [I] interpreted.

## 1. B-1 closure

Brian accepted the official reading on 2026-12-19 at 17:20Z. Track B has no open hypothesis.

| | Frozen outcome | What it means |
|---|---|---|
| B-1a disclosure similarity | stop_equivalent | Monthly IC above 0.02 is ruled out [M]. An IC of 0.01 is neither shown nor ruled out. Net 0.056% a month, below the 0.10% bar |
| B-1b new risk-factor sentences | stop_insufficient | Estimate has the opposite sign (β −0.031). The robust equivalence test fails, so this is not evidence of absence. Adding the feature made HAR forecasts slightly worse in every year [M] |
| B-1b secondary (returns) | not supported | IC 0.0086, t 1.25 |

What is preserved:

- the frozen specifications (commit 0582ef9, ledger `B1-freeze-0001`);
- both attempt records (`B1-0001` failed before any result, `B1-0002` completed);
- the result (`docs/results/B1_PRIMARY_RESULT.md`);
- all validation reports.

The HAR calibration finding (log bias +0.46, Mincer-Zarnowitz slope 0.58) is in the backlog. No
sensitivity becomes a hypothesis on 2017-2021.

### What B-1 taught, beyond its result

- **The first simulation misled.** The 200-world simulation that suggested revision 2 had a 10%
  family error rate was mostly Monte Carlo noise plus a reused random stream. It was not the
  issuer effect we first blamed.
- **The independent simulation corrected it.** It used 6,200 worlds and fresh seeds. Revision 2
  was fine on the baseline but reached 10.7% under strong issuer effects and 9.7% under industry
  shocks. Revision 3.1 held at 3.1%.
- **Robust equivalence changed the B-1b conclusion.** A time-only equivalence test would have
  declared B-1b "equivalent to no effect" (p 0.033). The issuer-clustered version did not
  (p 0.077). We report "insufficient", which is the correct claim.
- **A plausible mechanism can add nothing incremental.** HAR already absorbs most of what new
  risk language says about future volatility.
- **Three kinds of significance were all needed and all distinct.** B-1a shows how statistical
  equivalence, economic insignificance and practical uselessness differ yet agree.

## 2. Executive summary of the strategic review

### What we know with reasonable confidence

- **Every tested line failed to beat its benchmark net of costs.** 18 lines were tested against
  returns or volatility; none reached a preregistered pass with an economic margin [M].
- **Where effects were measurable, they were small.** B-1a's IC is below 0.02. H-E1's drift is
  below +0.20% at the 90% level. Large-cap ML IC was 0.002 [M].
- **Costs remove the strong statistical signals.** H-7 (IC 0.070, t 4.3), E-2 (t 4.4) and the
  daily reversal (break-even 0.9-2.6 bp) all earned nothing after costs [M].
- **Point-in-time construction matters a great deal.** Current-member lists overstate returns by
  4.7% a year [M].
- **Our windows cannot detect realistic economic gains.** A ΔSharpe of 0.1-0.3 is undetectable in
  5, 10 or 20 years [A, from the MDE table in the audit]. This includes the forward records.

### What remains genuinely unknown

- Whether any of these mechanisms has a small real effect. About half the failures were for lack
  of power, not evidence of absence [I].
- Whether trend works as a crisis diversifier going forward. H-1 looked good in 2008, but one
  episode is not a test.
- Whether the D-0 VRP overlay's reversal (+9% to −9.4% OOS R²) reflects a dead effect or an
  unusual 2022-2026.
- What H-E2 and D-0 forward will show. First looks are no earlier than Jan 2030.

### What we may have been wrong about

- **That rigour could find an edge.** It controls false positives; it cannot create true
  positives on short data [I].
- **The search space.** 12 of 15 families were US single-stock characteristics from papers whose
  samples ended before 2017. We ran many tests of one decaying bet [M, I].
- **Running tests whose most likely outcome was known.** B-1b had about 15% simulated power. I
  reported it and did not recommend against running it [I].
- **The audit-amendment cycle.** It produced real fixes, but also made rigour the visible measure
  of progress (audit section 2.10) [I].

### Which directions should stop

- Historical US equity alpha research of the kind done in Stages 1 and 2 (option A).
- Further inference-method development for tests with under 35% power.
- Any retesting of recorded sensitivities on 2017-2021.

### Which infrastructure should be preserved

- Point-in-time price, membership, XBRL and text layers.
- The snapshot system and the ledger.
- The cost model and simulator.
- Preregistration, freeze and outcome guards.
- HAR and forecast evaluation.
- The forward collectors.

### Recommended next direction, and the strongest argument against it

**Recommended:** pause and consolidate (options E and F). Then, only with a Stage 3 approval, a
bounded portfolio project (B with D): a simple diversified ETF portfolio with fixed rules and
volatility-aware sizing, judged on risk and cost against a plain index allocation.

**Strongest argument against:** that project cannot be validated on our data either. A plain
index allocation already gives most of its benefit. So it would be a well-built implementation of
known ideas, not a source of measurable extra return. If the goal is measurable outperformance,
the honest end is option F alone.

### Decisions that need Brian's approval

1. Close historical equity alpha research (option A).
2. Choose E and F only, or E and F plus a bounded B+D portfolio project (Stage 3, with a time
   budget).
3. Adopt the stopping rules in `NEXT_STAGE_OPTIONS.md` section 4, as written or changed.

## 3. Status of everything still running

| Item | State | Next |
|---|---|---|
| D-0 forward record | frozen, activation 2027-01-04 | `forward_vrp.py` monthly from the Dec 31 close |
| H-E2 forward record | frozen, activation 2027-02-01 | `forward_8k.py` dry runs only until the evening of 2027-01-29, then every trading evening |
| Stage 1 tag and backup | not confirmed | Brian, from his Mac |
| Tiingo limits, LM licence | unanswered | Brian's call; no experiment depends on them |

Nothing else is open. No experiment is authorised.
