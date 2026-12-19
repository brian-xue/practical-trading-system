# B-1 revision 3.1: independent validation report

Date: 2026-12-19. Everything here is **simulated** unless a line says otherwise. No real B-1
return or realized-volatility outcome was read, and nothing is frozen.

- Rule under test: draft revision 3.1, locked in commit `df27882` before any validation world was
  generated. Config SHA-256 `9f336285c1b4097399449c5e94b207495a49146e5fc362f528f366b9246ea584`
  (unchanged at summary time).
- Design, seeds and pass marks: `docs/prereg/B1_VALIDATION_DESIGN.md`, written before the run.
  Seeds 10,000,000 + 1,000,000·k + 1000·i, disjoint from every earlier seed (1101-1300, 11, 101,
  calibration 9,000,000-9,539,000).
- Tables generated from `summary.json` by `tables.py`: `VALIDATION_TABLES.md`. Per-world rows:
  `raw/*.jsonl.gz`.
- Compute (measured): 6,200 worlds, 07:37-10:13 UTC on 4 CPUs (about 2 h 36 min), plus 2.5 min of
  effect-size calibration.

## 1. Verdict

All six pre-registered acceptance criteria pass. No criterion was re-run, and the rule was not
changed after any validation world was seen.

| Criterion | Measured on the simulation | Pass mark | Result |
|---|---|---|---|
| A1 baseline family-wise rate (S0, 1,000 worlds) | 3.1% (2.1-4.4) | lower bound ≤ 5%, point ≤ 6.5% | pass |
| A2 baseline per hypothesis | B-1a 1.9% (1.1-2.9), B-1b 1.4% (0.8-2.3) | lower bound ≤ 5% | pass |
| A3 strong control, true-null hypothesis | S1 2.25%, S2 2.25%, S9 2.0% | lower bound ≤ 5% | pass |
| A4 alternative dependence, family-wise | 3.3% to 6.3%, highest S5 industry shocks 6.3% (3.9-9.7) | lower bound ≤ 5%; caution above 8% | pass, no caution |
| A5 false equivalence at or beyond a margin | B-1a 4.0% to 4.8% at a margin, 0% beyond; B-1b 0% | lower bound ≤ 5% | pass |
| A6 1,999 vs 10,000 bootstrap draws | 200 of 200 paired outcomes identical; family 3.0% both | ≥ 98% identical, within 1 point | pass |

The locked rule is conservative in the baseline world (3.1% family-wise against a nominal 5%) and
stays inside the pass marks under every alternative dependence structure that was set in advance.

## 2. What the run says about revision 2 and the earlier 10% result

| Rule | S0 baseline | S4 strong issuer effects | S5 industry shocks |
|---|---|---|---|
| analytic test alone | 8.9% | 13.0% | 12.7% |
| revision 2 (analytic and bootstrap) | 5.4% (4.1-7.0) | 10.7% (7.4-14.7) | 9.7% |
| revision 3 (pooled issuer-clustered leg) | 3.2% | 5.0% | 6.7% |
| revision 3.1, locked | 3.1% | 5.7% | 6.3% |

- On 1,000 fresh baseline worlds revision 2's family-wise rate is 5.4%. The 10% (20 of 200) that
  started revision 3 was mostly Monte Carlo noise in a small run whose replications also shared
  random streams (`REV2_DIAGNOSIS.md`).
- Revision 2 does over-reject when issuer effects are strong (10.7%) or industries move together
  (9.7%). Those are plausible features of real data, so the issuer-aware leg is kept on its merits,
  not because of the 200-world result.
- Why the time-series corrections miss it (measured, S4): across worlds the B-1a mean IC has
  sd 0.0096, while the average Newey-West SE is 0.0077 and the block-bootstrap SE 0.0075, about 20%
  too small. The two-way SE averages 0.0098. A persistent issuer effect that lines up with a
  persistent signal adds the same amount to every month's IC within one world. Month-to-month
  variation cannot reveal a shift that every month shares; clustering by issuer can. In the
  baseline world the three SEs agree (0.0077 against 0.0075, 0.0073, 0.0078).
- For B-1b the Driscoll-Kraay SE is too small even in the baseline world (sd of β 0.083 against
  mean SE 0.066), which is why the analytic test alone over-rejects there (6.0%) and why B-1b needs
  the bootstrap and issuer legs.

## 3. Equivalence audit (brief section 2)

Revision 3.1 runs TOST with the largest of the available standard errors and gives
stop_insufficient whenever any SE is missing.

| Case | Robust TOST stop_equivalent | Time-series-only TOST |
|---|---|---|
| B-1a, IC +0.02 (upper margin) | 4.8% (2.9-7.3) | 5.0% |
| B-1a, IC −0.02 (lower margin) | 4.0% (2.1-6.9) | 5.0% |
| B-1a, IC −0.02, strong issuer effects | 4.3% (2.3-7.3) | **10.0% (6.9-14.0)** |
| B-1a, IC beyond a margin (+0.03, −0.025) | 0.0% | 0.0% to 0.7% |
| B-1b, any margin or beyond | 0.0% | 2.3% to 4.3% |
| B-1a, true IC 0 | 56.7% | 61.8% |
| B-1b, true β 0 | 0.0% | 7.5% |

- With strong issuer effects the time-series-only TOST would claim equivalence for a true IC of
  −0.02 in 10% of worlds, twice its nominal rate. The robust TOST holds 4.3%. So dependence-robust
  equivalence is needed, and revision 3.1 has it.
- **B-1b practically cannot reach stop_equivalent.** The largest SE is about 0.085, so even an
  estimate of exactly 0 cannot clear a ±0.10 margin at the 5% level. A null B-1b result will read
  stop_insufficient or inconclusive: "not enough evidence either way", never "no effect". This is
  the honest outcome at this sample size, not a defect, and it is now stated in the B-1b draft.
- The three ideas stay separate in the outcome labels: stop_equivalent (the effect is shown to be
  inside the margin), stop_insufficient (no support and no equivalence), supported_small
  (statistically supported but below the economic threshold).

## 4. B-1a estimand (brief section 3)

The primary B-1a quantity is the equal-weighted mean of the monthly partial Spearman ICs.

| Test | Point estimate | Weighting | Role |
|---|---|---|---|
| Newey-West, lag 3 | mean monthly IC | each month equal | primary estimand, time-series SE |
| 6-month block bootstrap | mean monthly IC | each month equal | primary estimand, resampling SE |
| two-way clustered (rev 3.1) | the same mean, written as a weighted sum of firm-month rank products | 1/(T·N_t) per firm-month, so each month equal | primary estimand, issuer- and month-clustered SE |
| pooled issuer-clustered regression (rev 3) | pooled slope of residual return on residual signal | each firm-month equal | a related but different estimand; kept only as a diagnostic column |

Each month's IC is the average of standardised rank products, so the mean IC equals
Σ w·zs·zl with w = 1/(T·N_t). The two-way test clusters those terms by issuer and by month
(Cameron, Gelbach and Miller 2011). It reports the same number as the primary statistic and only
changes the standard error, so it tests the registered estimand directly.

Trade-offs: the within-month ranks are treated as fixed (as in the time-series tests); a negative
two-way variance gives no SE, so p is missing and counts as 1 (conservative); degrees of freedom
are min(issuers, months) − 1, about 59. The rev 3 pooled leg weighted large months more and used
residual levels; in the simulation it behaved almost the same (S0 3.2%, S4 5.0%), but it answers a
different question. **Recommendation:** keep the equal-weighted monthly IC as the primary estimand
and the two-way test as its issuer-aware leg.

## 5. Realistic power of the complete rule (brief section 4)

Holm over the family, all three legs, the t ≥ 1 gate, the economic threshold and the eligibility
checks. P1-P6 use 450 firms a month; S1 and S2 use 300. Achieved effects are the averages across
worlds of the estimate the real run would report.

| Target | Achieved | Statistical support | Economic threshold | Eligible prospective | Inconclusive | Any stop | of which stop_equivalent |
|---|---|---|---|---|---|---|---|
| B-1a IC 0.005 | IC 0.0053, net 0.07%/mo | 16% | 12% | 1% | 28% | 57% | 54% |
| B-1a IC 0.010 | IC 0.0100, net 0.13%/mo | 31% | 27% | 4% | 44% | 25% | 25% |
| B-1a IC 0.015 | IC 0.0165, net 0.22%/mo | 70% | 67% | 25% | 26% | 5% | 5% |
| B-1a IC 0.020 (300 firms) | IC 0.0204, net 0.29%/mo | 67% | 65% | 35% | 27% | 6% | 5% |
| B-1a IC 0.030 | IC 0.0311, net 0.45%/mo | 99.5% | 99.5% | 94.5% | 0.5% | 0% | 0% |
| B-1b β 0.05 | β 0.037 | 8% | 8% | 2% | 34% | 58% | 0% |
| B-1b β 0.10 (300 firms) | β 0.094 | 15% | 15% | 2% | 47% | 38% | 0% |
| B-1b β 0.15 | β 0.138 | 43% | 43% | 6% | 48% | 10% | 0% |

Full intervals are in `VALIDATION_TABLES.md`. Reading the table:

- **Incorrect decisions.** For B-1a ICs of 0.005 and 0.010 the effect is inside the ±0.02 margin,
  so stop_equivalent there is the registered correct answer, not an error. The incorrect stops are
  those at or beyond the margin: B-1a 6.2% at IC 0.02 and 0% at 0.03; B-1b 38% at β 0.10 and 9.5%
  at 0.15 (all stop_insufficient, never a false equivalence).
- **B-1a** is reasonably powered for statistical support at IC 0.015 and above (about 70%).
  Prospective eligibility is much harder because it also needs at least 3 of 5 positive years and
  the net threshold: about 25% to 35% at IC 0.015-0.02.
- **B-1b is underpowered at its economic threshold**: about 15% support at β 0.10. The simulated
  dispersion (sd of β 0.083 with about 1,300 events) corresponds to the pessimistic corner of the
  draft's analytic grid. The real run will have about 2,000 events, which would shrink the SE by
  roughly a fifth if the dispersion per event is similar; that is an assumption, not a measurement.
- Thresholds were not changed to improve power.

## 6. Code audit (brief section 5), measured on the code

| Item | Finding | Fixed in |
|---|---|---|
| Missing p in Holm/BH | a missing p dropped the hypothesis and shrank the family | `df27882`: missing counts as 1, family size fixed; test |
| Duplicate share classes | two share classes of one issuer counted twice in the B-1a IC, once in the economics | `06e6ebc`: one row per issuer-month (most liquid class) before any statistic; test |
| Corpus built on other snapshots | not checked | `06e6ebc`: inputs reports a problem if the corpus manifest's facts or aux snapshot differs; test |
| Binding the run to exact inputs | aliases had to be edited by hand | `06e6ebc`: `pin` mode writes exact ids and the four binding hashes; refuses a report with problems; test |
| YAML / code / drafts | consistent after the two fixes; drafts say the same as the config | `06e6ebc` |
| Point-in-time features, issuer identity, financials, missing fundamentals | unchanged; covered by existing tests | none needed |
| B-1b label maturity, overlapping targets | unchanged; covered by existing temporal tests (last origin 2021-10-01) | none needed |
| Synthetic vs production paths | the validation calls the same `run_b1a`, `run_b1b`, `decide` as real mode | none needed |
| Snapshot binding, outcome guard, repeat-run protection | unchanged from the C-1 safeguards; tests pass | none needed |

No change touched Parser v3, corpus extraction, the snapshot schema or the input-generation
interface, so Brian's local corpus build stays valid.

## 7. Limits

- Every number in sections 1-5 depends on the synthetic data-generating process. The worlds were
  built to be harder than the naive case (issuer effects, industry shocks, time-varying volatility,
  missingness, correlated signals), but real data can have dependence the generator lacks.
- Bulk runs used 1,999 bootstrap draws; A6 shows no outcome change at 10,000 on 200 paired worlds.
- Intervals are per scenario; with 19 scenarios a few interval misses would be expected by chance.
  None of the pass marks was missed.
- Industry shocks give the highest family-wise rate (6.3%) and the highest B-1b rate (5.0%): the
  issuer leg does not fully absorb shocks shared by many issuers in one industry. It passes the
  pre-set mark; it is logged in the backlog, not fixed, to keep this audit bounded.

## 8. Decision table

| Issue | Severity | Resolution | Blocks the freeze? |
|---|---|---|---|
| Revision 2 over-rejects with strong issuer effects or industry shocks | high | issuer-aware two-way leg on the primary IC (rev 3.1); validated | no (resolved) |
| The 10% result that started revision 3 | low | mostly Monte Carlo noise and shared random streams; explanation corrected in drafts, NULL_SIZE_CHECK.md and the blog | no |
| Time-series-only TOST can claim false equivalence | high | robust TOST with the largest SE; missing SE means stop_insufficient; validated | no (resolved) |
| Missing p shrank the Holm/BH family | high | missing counts as 1; test | no (fixed) |
| Duplicate share classes double-counted in the B-1a IC | medium | one row per issuer-month; test | no (fixed) |
| Corpus built on other snapshots than the run | medium | inputs check reports it; test | no (fixed) |
| B-1b cannot reach stop_equivalent | medium, inherent | stated in the B-1b draft; a null reads stop_insufficient | no, needs Brian's acceptance |
| B-1b about 15% power at its economic threshold | medium, inherent | reported; threshold unchanged | no, needs Brian's acceptance |
| B-1a eligibility about 25-35% at IC 0.015-0.02 | low, inherent | reported | no |
| Industry shocks give the highest rates (6.3% family, B-1b 5.0%) | low | within pass marks; backlog | no |
| Corpus readiness and inputs/pin on the real snapshots | required step | Brian's Mac run (`docs/stage2/B1_INPUTS_CHECK.md`) | **yes, until done** |
