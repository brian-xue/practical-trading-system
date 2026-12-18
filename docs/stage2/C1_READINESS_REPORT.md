# C-1 readiness report, revision 2 (2026-12-18)

Final readiness report for Brian's 05:31Z brief ("final readiness round before C-1"). No predictive
return of H-E1, H-N2 or H-E2 has been read; the synthetic panel is the only return series the C-1
code has seen. Revision 1 (answer to the 04:02Z brief) is in git history at f05045c and on Drive as
`C1_READINESS_REPORT_v1_superseded.md`.

Pre-registrations: `docs/prereg/C1_PRIMARY_FAMILY.md` revision 2 (H-E1, H-N2) and
`docs/prereg/H_E2_FORWARD_SPEC.md` revision 2. Both are final drafts, **not frozen**.

## Recommendation

**GO for the first predictive run, once three things are done:** the patch 2 rerun and its
verification pass on the Mac, the `inputs` check matches the C-0 counts, and Brian approves and
freezes the two pre-registrations. Nothing else is blocking. If the patch 2 verification fails a
check, the run waits for that one fix; no other audit work is planned.

## 1. Patched panel: coverage and identity

| Measure (2017-2021) | Original snapshot | Patch 1 (139bada) | Threshold |
|---|---|---|---|
| Member-day coverage | 98.52% | 99.73% | ≥ 98% |
| Worst year | 97.76% | 99.45% | ≥ 97% |
| Removed spells covered | 95.08% | 99.18% | ≥ 95% |
| Removal-selection gap | **27.3 points, fail** | 5.6 points, pass | ≤ 20 |
| Missing member-days, removed / other spells | 4.02% / 1.17% | 0.23% / 0.28% | - |
| Spells not fully covered | 13 | 4 | - |

The original failure stays on record; the 5.6-point result is a new measurement on a new snapshot
(Brian, 05:31Z). Patch 1 added 12,174 rows for 10 symbols, never changed an existing row, and kept
IR excluded. The four spells still short on patch 1:

- **IP:** the snapshot held unusable rows for 2017-2021 (no close), so patch 1 skipped them as
  "existing". Patch 2 replaces rows that have no usable close (and only those), recorded per row.
- **BHGE before July 2017:** that was Baker Hughes Inc, a different security; correctly absent.
- **APTV before November 2017, IR before May 2017:** identity, not missing data (APTV was Delphi
  Automotive; IR before 2020-03-02 is Gardner Denver and stays excluded).

Identity and adjustment checks (`scripts/verify_bar_patch.py`, written this round, runs on the Mac
against patch 2): every parent row with a usable close is present and unchanged; every new or
changed row has a provenance record and nothing else does; adjustment, feed and source of original
and patched rows; the move at every seam between original and patched rows (flag above 15%); the
three largest daily moves of each patched symbol inside its member spells (flag above 25%, to catch
a wrong company or an unadjusted split); last close against the next symbol's first close across a
rename; and, with `--fetch`, today's Alpaca closes for control symbols against the snapshot (one
constant ratio per symbol). The result goes to `reports/s2_review/`. Identity was checked by hand
for each patched symbol in the zero-bar review (company and ticker history, AABA under YHOO, WYND
under WYN).

## 2. Final counts and admission

| Hypothesis | Amendment 7 | Patch 1 | Needed at k = 2 | Admission |
|---|---|---|---|---|
| H-E1 core material agreements, mean 21-session AR | 1,395 / 0.90% (0.99%) | **1,424 / 0.89% (0.98%)** | 1,366 | admitted, margin 58 events |
| H-N2 2.03 without 2.04, mean 21-session AR | 2,120 / 0.73% (0.80%) | **2,144 / 0.73% (0.80%)** | 1,366 | admitted |

Patch 2 can only add events (IP), so admission cannot change; its counts are written into the
pre-registration at freezing. H-E1 is admitted but **not comfortably powered**: at a true 1.0%
effect its planning power is 82%, at 0.5% it is 25%.

**Overlap (patch 1):** 0 shared filings, 2 shared issuer-sessions, 353 issuers in both, 360 H-E1
events (25%) inside a same-issuer H-N2 window, monthly event-count correlation 0.48. The joint
inference keeps this dependence (section 3, item 4).

**Exit classes (patch 1, family level):** of 3,428 material-agreement entries, 3,418 have a normal
exit bar, 2 follow a ticker change and 8 stop trading inside the window; of 2,188 new-obligation
entries, 2,186, 1 and 1. No entered position is dropped.

## 3. Methodological corrections this round

1. **Direction selection (brief item 3).** The concern is correct: choosing the long or short side
   from the sign of the full-sample mean and then scoring that side gives |mean|, which is positive
   even under a zero effect. Resolution as Brian proposed (A to E): the two-sided event tests stay
   primary; both predetermined conventions (long-event and short-event) are reported with costs;
   the full-sample direction-selected portfolio is printed only as a labelled in-sample feasibility
   diagnostic (`selected_from_full_sample: true`, `independent_evidence: false`); a direction chosen
   from history is frozen before any forward record; independent executable profitability is
   claimed only out of sample. No direction algorithm was added. An optional causal walk-forward
   rule (sign of the expanding mean up to the previous month) is described in the pre-registration
   as exploratory and is not implemented.
2. **Evidence levels.** Level 1: statistical event effect (both procedures, same sign, adjusted
   p < 0.05). Level 2a: point estimate at or beyond the 0.5% economic margin. Level 2b: the
   simultaneous interval lies wholly beyond ±0.5%, i.e. statistical evidence that the true effect
   exceeds the margin. Level 3, independently demonstrated executable profitability, cannot be
   reached by the historical run; the code never writes it.
3. **H-E2 timing (brief item 4).** Brian's reading of the code was right and the spec was wrong.
   `first_tradable_session` assigns a filing accepted before the close to that day, so a Monday
   11:00 filing gets a Monday-anchored reaction window. That is the market-response anchoring
   Brian prefers, and the historical counts already used it. Revision 1 of the spec described a
   "first open at least 30 minutes after acceptance" anchor instead. One shared function,
   `edgar.event_timeline`, now produces all eight timestamps (announcement, first market-response
   session, first executable open, reaction window start and end, signal available, portfolio
   entry, portfolio exit) for the history, the spec and the future collector. Its 21 regression
   tests cover pre-market, just before the open, intraday, just before the close, after hours,
   Fridays and weekends, holidays, early closes and both daylight-saving changes. Counts did not
   change, because the code was already anchored this way.
4. **Inference (brief item 6).** I checked the proposed bootstrap by simulation before writing it
   in. A month-block bootstrap studentized by month-clustered errors holds its level under common
   monthly shocks (4.7-5.3% rejection at a nominal 5%), but not under persistent issuer effects:
   9.7% at an issuer sd of 2% across 350 issuers and 29% at 3% across 150. That confirms Brian's
   caution about distant blocks. Studentizing the bootstrap two ways inside the blocks did not fix
   it (20-25%), so that variant was dropped. The registered rule is therefore an intersection:
   procedure A (joint month-block studentized max-t, 10,000 draws, 3-month blocks, Holm as a
   secondary check) and procedure B (analytic max-t on two-way issuer × month clustered t, with
   the estimated correlation between H-E1 and H-N2). An effect is established only if both reject
   with the same sign. Simulated size of the rule 4.5-6.0%; power loss against A alone under 1
   point. Disagreement is reported as inconclusive, never resolved in favour of the procedure that
   rejects. TOST at ±0.5% requires both procedures' 90% intervals inside the margin. The joint null
   is imposed by centring both statistics on their own estimates before taking the maximum, so the
   dependence between H-E1 and H-N2 is kept within each draw.
5. **Missing-exit valuation (brief item 5).** The revision 1 claim that the stock-for-stock error
   has mean zero under the null was not justified: given that a merger happened, the remaining
   return is the acquirer's, and stock-financed acquirers have on average underperformed after the
   deal. It is now labelled a valuation approximation, kept as the primary rule (the affected
   events are few: 8 and 1 at family level), and bounded in the output: every approximated
   position re-valued at -30% and -100% of the remaining window, plus the four delisting scenarios
   and the SEC cash-per-share resolutions where they exist. Entered positions are never removed.
6. **Late filings (brief item 8).** For H-E2, a filing enters the primary forward record only if it
   is written after its signal timestamp and before its entry open. Anything found later goes to a
   separate diagnostic record and is never backfilled.

## 4. Implementation and synthetic tests

- `src/pts/methods/c1_event.py`: event valuation (entry at the open, exit classes, ticker changes,
  late exits, delisting values), clustered errors, procedure A, procedure B, Holm, the decision
  rule and evidence levels, calendar-time portfolios with costs, the labelled direction diagnostic,
  analytical power.
- `scripts/c1_primary.py` with `configs/experiments/c1_primary.yaml` (seed 20261218). Modes `plan`,
  `synthetic`, `inputs`, `real`. `real` refuses unless the pre-registration says FROZEN, its SHA-256
  matches the one given on the command line, and the config hash recorded in it matches the config.
  Every mode refuses a price panel that reaches past 2021-12-31.
- Tests: 25 new (20 for the method module, 5 for the script), covering zero, positive and negative
  planted effects, correlated families, repeated issuers, overlapping windows, missing entry and
  exit bars, a merger stop, a suspension gap, a ticker change, costs, benchmark alignment, bootstrap
  reproducibility, the direction safeguards, calendar-time accounting and the locked-period guard.
  Full suite: 388 passed, 1 skipped.
- Synthetic runs (seeds 7, 8, 9; planted 1.0% on H-E1 and 0 on H-N2; about 4 seconds each at 500
  draws): H-E1 reaches "continue" (level 2b) each time with estimates near the planted in-window
  truth; H-N2 ends inconclusive twice and passes equivalence once. That is the expected behaviour
  for a true zero at this sample size.

## 5. Commands

**Can run now (no predictive returns):**

```
git pull
uv run python scripts/patch_missing_bars.py
uv run python scripts/verify_bar_patch.py --fetch
uv run python scripts/missing_history_check.py --snapshot latest:sp500_daily_v1_patch2
uv run python scripts/panel_coverage.py --snapshot latest:sp500_daily_v1_patch2
uv run python scripts/c0_eligible_power.py --panel latest:sp500_daily_v1_patch2
uv run python scripts/c1_primary.py plan
uv run python scripts/c1_primary.py synthetic
uv run python scripts/c1_primary.py inputs
git add reports && git commit -m "Patch 2, verification and C-1 inputs check" && git push
```

`inputs` builds the real event list and price panel and compares counts with C-0. It computes no
abnormal return, mean or test statistic.

**Reads predictive returns (only after Brian's approval and the freeze):**

```
uv run python scripts/c1_primary.py real --prereg-sha256 <sha256 of the frozen C1_PRIMARY_FAMILY.md>
```

## 6. Remaining limitations and blockers

Blockers (all small): patch 2 rerun and verification; the `inputs` check; Brian's approval and the
freeze. H-E2 additionally needs `scripts/forward_8k.py` (built on `event_timeline`) before its
proposed 2027-02-01 activation; nothing is frozen in the forward registry and no collector runs
until Brian says so.

Material limitations, all disclosed in the pre-registration:

1. The original removal-gap failure; mergers may relate to both families.
2. Delisting and stock-merger values are approximations with pre-specified bounds.
3. Each family mixes good and bad news; both tests are two-sided means.
4. H-E1's power is thin, and the 0.5% economic margin is hard to establish at these sample sizes,
   so "inconclusive" is a likely and acceptable outcome.
5. Historical admission is eligibility for a historical test; executable profitability needs the
   forward record.

## 7. Track B

Unchanged. The B-0 human extraction read (pass at 27 of 30) is still required before the B-1a and
B-1b pre-registrations. The item 5.02 read is optional and blocks nothing.

## 8. Infrastructure audit

The price audit closes once the patch 2 verification passes. Backlog (not blocking): IR history
under its earlier ticker, the cause of the original silent zero-bar download, current-day CIK map
for history, exhibit-type split (H-N3).
