# Stage 2 admission register

One row per candidate estimand. Append only: a changed decision gets a new row with its date and
basis; earlier rows stay. Gate: at least 300 events and written-rule MDE at most 1.0% (z 2.8,
sigma 8%, allowance 1.5). No row was decided from returns.

| Date | Candidate (estimand) | Sample | Events | MDE | Decision | Basis |
|---|---|---|---|---|---|---|
| 2026-12-16 | SUE decile spread | pooled 2009-2021 | 19,926 valid | 0.53% (one-sample, wrong formula) | admitted | C-0 first run |
| 2026-12-17 | SUE decile spread | pooled 2009-2021 | 2,048 / 2,015 | 1.05% | insufficient power | Amendment 3 (two-sample) |
| 2026-12-17 | SUE decile spread | eligible 2017-2021 | 1,010 / 930 | 1.53% | parked | Amendment 4 |
| 2026-12-17 | EAR spread | pooled 2009-2021 | 2,561 / 2,512 | 0.94% | passed | Amendment 3 |
| 2026-12-17 | EAR spread | eligible 2017-2021 | 1,044 / 1,025 | 1.48% | parked | Amendment 4 |
| 2026-12-17 | SUE-with-reaction spread (simulated signs) | pooled 2009-2021 | 5,779 / 3,557 | 0.72% | passed | Amendment 3 |
| 2026-12-17 | SUE-with-reaction spread (simulated signs) | eligible 2017-2021 | 2,737 / 1,619 | 1.05% | future candidate, no exception | Amendment 4 |
| 2026-12-17 | Top-officer departures, mean | pooled 2009-2021 | 1,614 | 0.84% | pending 5.02 blind read | Amendment 3 |
| 2026-12-17 | Top-officer departures, mean | eligible 2017-2021 | 707 | 1.26% | blind read continues; fails gate as it stands | Amendment 4 |
| 2026-12-17 | Restructuring and impairment, mean | pooled 2009-2021 | 704 | 1.27% | failed; exploratory (Brian) | Amendment 3 |
| 2026-12-17 | Restructuring and impairment, mean | eligible 2017-2021 | 219 | 2.27% | exploratory, low priority | Amendment 4 |
| 2026-12-17 | Material agreements, mean (family, before filters) | eligible 2017-2021 | 3,705 | 0.55% | pre-registration drafted; final sample pending | Amendment 4 |
| 2026-12-17 | Material agreements, reaction spread 50/50 | eligible 2017-2021 | 3,705 | 1.10% (analytic) | fails | Amendment 4 |
| 2026-12-17 | New obligations, mean (family, before filters) | eligible 2017-2021 | 2,320 | 0.70% | design drafted; final sample pending | Amendment 4 |
| 2026-12-17 | Insider opportunistic / clusters, mean | eligible 2017-2021 | 248 / 230 | 2.13% / 2.22% | insufficient power | Amendment 4 |

| 2026-12-17 | Material agreements, mean (all, final filters) | eligible 2017-2021 | 3,413 | 0.58% | passes; superseded by the executable rerun | final sample, symmetric earnings rule (look-ahead) |
| 2026-12-17 | Material agreements, reaction spread 50/50 (all) | eligible 2017-2021 | 3,406 | 1.15% | fails as a historical gate; Brian: frozen for forward confirmation only | final sample, symmetric rule |
| 2026-12-17 | Material agreements, core subset, mean | eligible 2017-2021 | 1,406 | 0.90% | passes; superseded by the rerun | final sample, symmetric rule |
| 2026-12-17 | New obligations, mean (all) | eligible 2017-2021 | 2,186 | 0.72% | passes; superseded by the rerun | final sample, symmetric rule |
| 2026-12-17 | New obligations, triggering event 2.04, mean | eligible 2017-2021 | 44 | 5.07% | fails (under 300 events) | final sample, symmetric rule |
| 2026-12-17 | New obligations, direct obligation 2.03, mean | eligible 2017-2021 | 2,142 | 0.73% | passes; superseded by the rerun | final sample, symmetric rule |
| 2026-12-17 | Top-officer departures, mean | eligible 2017-2021 | 598 | 1.37% | insufficient power | final sample, symmetric rule |

The rows marked "symmetric rule" used an earnings exclusion that looked one day past entry (C-0
Amendment 5). They stay as the record. Rows from the executable rerun are appended below once
Brian runs `scripts/c0_eligible_power.py` again; those rows decide admission.

Material agreements, decided by Brian 2026-12-17 (23:54Z), options A and C together: the mean
21-session abnormal return is the primary historical estimand if it still passes 1.0% after all
executable filters; the reaction spread is a separate hypothesis whose specification is frozen
before any historical return is read and which is confirmed only on the forward record. Any
historical spread analysis is exploratory and may not tune the frozen forward specification.
Failure of one does not reject the other.

Executable-rule rerun (Brian, 2026-12-18 03:26Z, commit d17fab5). These rows replace the symmetric
ones. They do not yet drop events the panel cannot price (C-0 Amendment 6); the rerun with that
filter gives the binding counts, expected about 1.5% lower.

| Date | Candidate (estimand) | Sample | Events | MDE (k = 2 bound) | Decision | Basis |
|---|---|---|---|---|---|---|
| 2026-12-18 | Material agreements, core subset, mean (H-E1) | eligible 2017-2021 | 1,431 | 0.89% (0.98%) | passes at z = 2.8; admission confirmed by the price-filtered rerun | Amendment 5 |
| 2026-12-18 | Material agreements, mean (all), secondary row | eligible 2017-2021 | 3,454 | 0.57% (0.63%) | passes; descriptive row, proposed outside the confirmatory family | Amendment 5 |
| 2026-12-18 | Material agreements, reaction spread 50/50, core (H-E2) | eligible 2017-2021 | 1,401 | 1.80% | fails as a historical gate; forward confirmation only (Brian) | Amendment 5 |
| 2026-12-18 | New obligations, mean (all) | eligible 2017-2021 | 2,201 | 0.72% (0.79%) | passes | Amendment 5 |
| 2026-12-18 | New obligations, direct obligation 2.03, mean (H-N2) | eligible 2017-2021 | 2,157 | 0.72% (0.79%) | passes; waits for Brian's H-N2 or H-N3 choice | Amendment 5 |
| 2026-12-18 | New obligations, triggering event 2.04, mean (H-N1) | eligible 2017-2021 | 44 | 5.07% | fails (under 300 events) | Amendment 5 |
| 2026-12-18 | Top-officer departures, mean | eligible 2017-2021 | 609 | 1.36% | insufficient power; blind read continues for data-quality value only | Amendment 5 |
| 2026-12-18 | Restructuring and impairment, executable set E, mean | eligible 2017-2021 | 158 | 2.67% | exploratory, low priority | Amendment 5 (power audit) |

Family size. Admission stays at z = 2.8 and the pre-registration states k. With H-E1 and H-N2 as
the only confirmatory C-1 hypotheses (k = 2), both stay under 1.0% on the Bonferroni bound (0.98%
and 0.79%). A third confirmatory hypothesis, such as splitting new obligations into the H-N3
categories or adding the all-events row to the family, would push H-E1 to 1.03%.

Binding rerun with the price-bar filter (C-0 Amendment 6; Brian, 2026-12-18 03:57Z, commit 8fc8d30).
These rows replace the Amendment 5 rows above for admission:

| Date | Candidate (estimand) | Sample | Events | MDE (k = 2 bound) | Decision | Basis |
|---|---|---|---|---|---|---|
| 2026-12-18 | Material agreements, core subset, mean (H-E1) | eligible 2017-2021 | 1,389 | 0.90% (0.99%) | passes at k = 2, thin margin; waits for prereg review and the 2017-2021 caveat decision | Amendment 6 |
| 2026-12-18 | Material agreements, mean (all), secondary row | eligible 2017-2021 | 3,362 | 0.58% (0.64%) | passes; descriptive row, proposed outside the family | Amendment 6 |
| 2026-12-18 | Material agreements, reaction spread 50/50, core (H-E2) | eligible 2017-2021 | 1,359 | 1.82% | fails as a historical gate; forward confirmation only | Amendment 6 |
| 2026-12-18 | New obligations, mean (all) | eligible 2017-2021 | 2,161 | 0.72% (0.79%) | passes | Amendment 6 |
| 2026-12-18 | New obligations, direct obligation 2.03, mean (H-N2) | eligible 2017-2021 | 2,118 | 0.73% (0.80%) | passes; waits for the H-N2 or H-N3 choice | Amendment 6 |
| 2026-12-18 | New obligations, triggering event 2.04, mean (H-N1) | eligible 2017-2021 | 43 | 5.12% | fails | Amendment 6 |
| 2026-12-18 | Top-officer departures, mean | eligible 2017-2021 | 595 | 1.38% | insufficient power | Amendment 6 |

With k = 2 both confirmatory candidates stay under 1.0% (0.99% and 0.80%). H-E1's margin is 0.01
points, so k = 3 is not available.

C-0 Amendment 7 (2026-12-18). The Amendment 6 price filter required a bar on the exit session,
which is look-ahead (Brian's 04:02Z brief; confirmed). The Amendment 6 rows above stay as the
record but no longer decide admission. Entry eligibility now needs only the entry bar; a missing
exit keeps the event and is valued by the exit rules in `docs/prereg/C1_PRIMARY_FAMILY.md`. The
Amendment 7 rerun appends the binding rows below.

Family decision (Brian, 2026-12-18 04:02Z), subject to final pre-registration:

| Date | Candidate (estimand) | Decision | Basis |
|---|---|---|---|
| 2026-12-18 | H-E1, material agreements core, two-sided mean 21-session AR | primary C-1 hypothesis (k = 2); not comfortably powered | Brian; Amendment 7: 1,395 / 0.90% (0.99% at k = 2) |
| 2026-12-18 | H-N2, 2.03 without 2.04, two-sided mean 21-session AR | primary C-1 hypothesis (k = 2) | Brian; Amendment 7: 2,120 / 0.73% (0.80% at k = 2) |
| 2026-12-18 | H-E2, material agreements reaction spread | forward confirmation only; specification frozen before historical returns are read | Brian |
| 2026-12-18 | H-N1, 2.04 triggering events | parked, insufficient power; no one-sided test | Brian |
| 2026-12-18 | H-N3, financing purpose from text | future exploratory, outside the family | Brian |
| 2026-12-18 | 63-session horizon | exploratory only, not a formal hypothesis | Brian |
| 2026-12-18 | Material agreements, all events, mean | descriptive only, no formal claim | Brian |

Binding rows, C-0 Amendment 7 rerun (2026-12-18, main 4c9d4d7; eligible 2017-2021, entry bar only):

| Date | Candidate (estimand) | Period | n | MDE (k = 2 bound) | Gate | Basis |
|---|---|---|---|---|---|---|
| 2026-12-18 | H-E1 material agreements core, mean | eligible 2017-2021 | 1,395 | 0.90% (0.99%) | pass, margin 29 events over the 1,366 needed | Amendment 7 |
| 2026-12-18 | H-N2 2.03 without 2.04, mean | eligible 2017-2021 | 2,120 | 0.73% (0.80%) | pass | Amendment 7 |
| 2026-12-18 | Material agreements, all subtypes, mean (descriptive only) | eligible 2017-2021 | 3,372 | 0.58% | outside the family | Amendment 7 |
| 2026-12-18 | H-N1 2.04 triggering events, mean | eligible 2017-2021 | 43 | 5.12% | fail (parked) | Amendment 7 |
| 2026-12-18 | Top-officer departures, mean | eligible 2017-2021 | 595 | 1.38% | fail | Amendment 7 |
| 2026-12-18 | Reaction spreads (all families) | eligible 2017-2021 | - | 1.17% and above | fail (H-E2 forward only) | Amendment 7 |

A targeted patch of members with missing bars (`scripts/patch_missing_bars.py`) can only add
events; if Brian approves it, its rerun replaces these rows and both sets stay on record.

Patch 1 rerun (Brian approved the patch 2026-12-18 05:31Z; snapshot `20261218-79b47991a12e`,
commit 139bada). These rows replace the Amendment 7 rows for admission until the patch 2 rerun:

| Date | Candidate (estimand) | Period | n | MDE (k = 2 bound) | Gate | Basis |
|---|---|---|---|---|---|---|
| 2026-12-18 | H-E1 material agreements core, mean | eligible 2017-2021 | 1,424 | 0.89% (0.98%) | pass, margin 58 events over 1,366 | Amendment 7, patch 1 |
| 2026-12-18 | H-N2 2.03 without 2.04, mean | eligible 2017-2021 | 2,144 | 0.73% (0.80%) | pass | Amendment 7, patch 1 |
| 2026-12-18 | Material agreements, all subtypes, mean (descriptive only) | eligible 2017-2021 | 3,428 | 0.57% | outside the family | Amendment 7, patch 1 |
| 2026-12-18 | H-N1 2.04 triggering events, mean | eligible 2017-2021 | 44 | 5.07% | fail (parked) | Amendment 7, patch 1 |
| 2026-12-18 | Top-officer departures, mean | eligible 2017-2021 | 606 | 1.36% | fail | Amendment 7, patch 1 |
| 2026-12-18 | Reaction spreads (all families) | eligible 2017-2021 | - | 1.16% and above | fail (H-E2 forward only) | Amendment 7, patch 1 |

Patch 2 rerun (snapshot `20261218-9f8669cb0850`, commit daac2c7; Brian ran it 2026-12-18). Patch 2
replaced no row, so the counts equal patch 1's. These rows are binding for C-1:

| Date | Candidate (estimand) | Period | n | MDE (k = 2 bound) | Gate | Basis |
|---|---|---|---|---|---|---|
| 2026-12-18 | H-E1 material agreements core, mean | eligible 2017-2021 | 1,424 | 0.89% (0.98%) | pass, margin 58 events over 1,366 | Amendment 7, patch 2 (binding) |
| 2026-12-18 | H-N2 2.03 without 2.04, mean | eligible 2017-2021 | 2,144 | 0.73% (0.80%) | pass | Amendment 7, patch 2 (binding) |
| 2026-12-18 | Material agreements, all subtypes, mean (descriptive only) | eligible 2017-2021 | 3,428 | 0.57% | outside the family | Amendment 7, patch 2 |
| 2026-12-18 | H-N1 2.04 triggering events, mean | eligible 2017-2021 | 44 | 5.07% | fail (parked) | Amendment 7, patch 2 |
| 2026-12-18 | Top-officer departures, mean | eligible 2017-2021 | 606 | 1.36% | fail | Amendment 7, patch 2 |
| 2026-12-18 | Reaction spreads (all families) | eligible 2017-2021 | - | 1.16% and above | fail (H-E2 forward only) | Amendment 7, patch 2 |

The C-1 pre-registration carries these rows. Power at true effects of 0.25-1.00% and the chance of passing equivalence at a
true zero are in `docs/prereg/C1_PRIMARY_FAMILY.md` section 4; passing the 1.0% gate does not give
power to show an effect exceeds the 0.5% economic margin.

## C-1 result (2026-12-18)

Run once under the frozen pre-registration (commit f3a4877, ledger `C1-0001` / `C1-outcome-0001`).
H-E1: mean -0.19%, adjusted p 0.61 (A) and 0.67 (B), TOST fails: inconclusive. H-N2: mean +0.12%,
adjusted p 0.92 and 0.94, TOST fails: inconclusive. Details in `docs/results/C1_PRIMARY_RESULT.md`.
No admission row changes; nothing is rerun.

## Track B text families (2026-12-19)

B-0 closed under Amendments 5 and 7 (Brian, 2026-12-19). The text families are not admitted by
the event-study MDE gate; their admission evidence is the power analysis in their
pre-registrations, computed before any outcome.

| Date | Candidate (estimand) | Period | n (planning) | MDE at 80%, one-sided α 0.025 | Status |
|---|---|---|---|---|---|
| 2026-12-19 | B-1a similarity, mean monthly partial rank IC | discovery 2017-2021 | 59 months | 0.029-0.035 IC (realistic effect 0.01-0.02) | draft revision 2, not frozen; underpowered, accepted |
| 2026-12-19 | B-1b new risk-factor share, β on log 63-session variance | discovery 2017-2021 | about 2,000 10-Ks (assumed) | 0.065-0.217 (grid; middle 0.123) | draft revision 2, not frozen |

The counts become measured after the Mac corpus build and the `inputs` run. Confirmation for either
family is prospective only.

**Frozen 2026-12-19 (revision 3.1, ledger `B1-freeze-0001`; approved by Brian 16:03Z).** Measured
inputs at freezing (text corpus `20261219-9937b0a1a223`, inputs report
`reports/b1/inputs__20261219-9937b0a1a223.json`): B-1a 59 formation months, a median of 541 firms a
month; B-1b 2,284 eligible 10-K events (461, 466, 469, 462 and 426 in 2017-2021). Validated power
(simulated, `reports/b1/validation/`): B-1a statistical support 31% at IC 0.01 and 70% at 0.015;
B-1b about 15% at the threshold β 0.10, and B-1b cannot reach an equivalence conclusion. The 64
combined filings were all assigned by S&P membership at the filing date
(`reports/b1/combined_filings_check__20261219-9937b0a1a223.json`). One historical look is allowed.

## B-1 result (2026-12-19)

Run by Brian (ledger `B1-0002`, a recorded repeat of the failed attempt `B1-0001`; outcome
`B1-outcome-0002` completed; report SHA-256 `9790994c…`). Full reading in
`docs/results/B1_PRIMARY_RESULT.md`.

| Candidate | Frozen outcome | Key numbers | Next |
|---|---|---|---|
| B-1a similarity | stop_equivalent (level 0) | IC +0.0027, t 0.34; robust TOST 90% interval −0.011 to +0.017 inside ±0.02; net 0.056% a month vs 0.10% bar | closed; IC below 0.02 shown, 0.01 neither shown nor ruled out |
| B-1b new risk-factor share | stop_insufficient (level 0) | β −0.031 (opposite sign), t −0.85; robust TOST fails; forecasts slightly worse than HAR (OOS R² −0.07%) | closed for the registered direction; not evidence of absence |

No secondary passed (BH q 0.33, 0.99, 0.98). Neither is eligible for a forward specification. The
2017-2021 window is used for these estimands; no rerun under changed settings.

**B-1 closed 2026-12-19 (Brian accepted the reading at 17:20Z).** Track B has no open hypothesis.
The frozen specifications, both attempt records (`B1-0001` failed, `B1-0002` completed) and the
result stay as they are. The HAR calibration finding and the recorded sensitivities are in
`BACKLOG.md`; neither becomes a hypothesis on 2017-2021.
