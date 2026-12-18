# C-1 readiness report, revision 4 (2026-12-18)

Final readiness report before C-1. No predictive return of H-E1, H-N2 or H-E2 has been read; the
synthetic panel is the only return series the C-1 code has seen. Earlier revisions: 1 at f05045c
(`C1_READINESS_REPORT_v1_superseded.md`), 2 at 86114bb (`_v2_superseded`), 3 at fe32cb5
(`_v3_superseded`). Revision 4 answers Brian's 07:23Z brief: run safeguards in `real` mode, a
binding artifact manifest, and the freeze package. Methodology, hypotheses and thresholds are
unchanged.

Pre-registrations: `docs/prereg/C1_PRIMARY_FAMILY.md` revision 3 (run safeguards only; the
methodology is revision 2's) and `docs/prereg/H_E2_FORWARD_SPEC.md` revision 2. Both are final
drafts, **not frozen**.

## Freeze record (2026-12-18)

Brian approved the freeze at 15:09Z, after his `inputs` run (commit 2f9c380) passed the preflight
with no problems and gave event-set hash `7308332b…41acbf9b9`. Freeze commit 3927746:
`C1_PRIMARY_FAMILY.md` revision 3 is FROZEN (SHA-256 `6edb89ca13ebde33c3d57ce9ecc58af05028a9421a59f1a52ba99176d30801b9`,
config hash `11cc55e3…4d810709`), and the `H_E2_FORWARD_SPEC.md` text is frozen. The ledger row
`C1-freeze-0001` records both file hashes, the config hash and the binding. No predictive return had
been read. The H-E2 forward-registry entry and collector are not started.

## Recommendation

**GO, after one `inputs` run on the Mac with the revision 3 code and Brian's approval to freeze.**
That run fills in the event-set hash that `real` mode checks; it computes no return. Everything
else is done: patch 2 verified, counts 1,424 and 2,144, the price audit closed, the safeguards
below in place and tested (413 passed, 1 skipped).

## 0. Run safeguards (07:23Z brief)

All five problems Brian named were real in the code at fe32cb5. Each is fixed in
`scripts/c1_primary.py` and covered by `tests/test_c1_real_guards.py` (22 tests).

| # | Problem confirmed | Fix |
|---|---|---|
| 1 | `real` accepted `--draws` and passed it to the pipeline; `--config`, `--seed` and `--out` could also change the run without changing the recorded hash | `real` refuses all four, even with a matching value. Draws, seed, blocks, alpha, margin, costs come from the config only; the report records them as `effective_parameters` and the run checks they equal the config. `--draws` is synthetic-only. |
| 2 | `plan` picked the newest `eligible_power__*.json` by modification time | The config names the C-0 report and its SHA-256. The script checks the hash, that the report's facts and price snapshots are the configured ones, and that its counts are 1,424 / 2,144. Missing, changed or mismatched reports are refused. A test plants a decoy with the newest mtime and the result does not change. |
| 3 | The config used `latest*` aliases | The config holds exact ids. `real` refuses any `latest` alias, a loaded snapshot whose id differs from the config, or a snapshot whose id does not match its own dataset hashes. The SHA-256 of `price_corrections.yaml` and of the SEC delisting-resolution file are pinned, and WYND must be among the corrections actually applied. |
| 4 | `real` went straight from loading inputs to the pipeline; `inputs` checked counts only | One `preflight` runs inside `real` before any return is computed and is also what `inputs` prints: counts, unknown hypotheses, duplicate ids, the event-set hash, entries inside 2017-2021, the locked-period guard, a finite positive entry open for every event, SPY open and close on every session needed, snapshot identity, pinned file hashes, corrections applied. `inputs` exits 1 on any problem. Exit bars are not checked: a missing exit follows the registered outcome rules (Amendment 7), and a test shows such an event stays in. |
| 5 | A failure could leave no trace; a second run could overwrite the result or add an unrecorded look | The ledger gets an attempt row (`hypothesis: C1`) before the pipeline and an outcome row (`C1-outcome`, `completed` or `failed`) after. A failed preflight writes nothing. `real` refuses after any completed attempt, and after an unfinished or failed one unless `--repeat-after-failed-attempt <id>` names it (recorded). The report is written with exclusive create, never over an existing file. A dirty working tree is refused. The report records its own SHA-256 in the outcome row, plus config hash, prereg hash, git commit, snapshot identities and effective parameters. |

The event-set hash is needed because the 8-K events are rebuilt from the cached SEC submissions,
which are not a content-hashed snapshot; the hash is over sorted (hypothesis, event id, issuer,
symbol, successors, entry date) rows, so two different sets with equal counts cannot pass. The C-0
report path is rewritten by every C-0 rerun, so its SHA-256, not its name, identifies it. The
benchmark snapshot does not appear in the C-0 report; it is checked through its own manifest.

**Binding manifest** (`configs/experiments/c1_primary.yaml`):

| Input | Value |
|---|---|
| Filings (facts) snapshot | 20261216-5cad21be81a9 |
| Price snapshot (patch 2) | 20261218-9f8669cb0850 |
| Benchmark snapshot | 20261217-ff24f0bcbaf4 |
| C-0 report | reports/c0/eligible_power__20261216-5cad21be81a9.json, sha256 f09aac92…3827954 |
| Expected events | H-E1 1,424; H-N2 2,144 |
| price_corrections.yaml | sha256 6f7fc6ce…a443fe3fc77; required: WYND |
| SEC delisting resolution | sha256 b4a9d155…3ee4efd10 |
| Event-set hash | filled in at freezing from the next `inputs` report |
| Seed, draws, blocks | 20261218, 10,000, 3 months |

## 1. Patched panel: coverage and identity

| Measure (2017-2021) | Original snapshot | Patch 1 (139bada) | Patch 2 (daac2c7, binding) | Threshold |
|---|---|---|---|---|
| Member-day coverage | 98.52% | 99.73% | 99.73% | ≥ 98% |
| Worst year | 97.76% | 99.45% | 99.45% | ≥ 97% |
| Removed spells covered | 95.08% | 99.18% | 99.18% | ≥ 95% |
| Removal-selection gap | **27.3 points, fail** | 5.6 points, pass | 5.6 points, pass | ≤ 20 |
| Missing member-days, removed / other spells | 4.02% / 1.17% | 0.23% / 0.28% | 0.23% / 0.28% | - |
| Spells not fully covered | 13 | 4 | 4 | - |

The original failure stays on record; the 5.6-point result is a new measurement on a new snapshot
(Brian, 05:31Z). Patch 1 added 12,174 rows for 10 symbols, never changed an existing row, and kept
IR excluded. The four spells still short on patch 1:

- **IP (not recovered, left out):** its 2,747 rows from 2016 to 2026-12-04 all have a close that
  is present but not positive. International Paper spun off DS Smith on 2026-12-07, and under the
  split-and-dividend adjustment used for every bar, the vendor's history before that date is no
  longer positive. Alpaca now returns only the 5 bars after it, so patch 2 had nothing usable to
  put in (rows replaced: 0). My patch 2 note had the right symptom and the wrong cause. Fetching IP
  under another adjustment would mix conventions, so IP stays out: one issuer, never removed from
  the index. Limitation and backlog item, not a blocker.
- **BHGE before July 2017:** that was Baker Hughes Inc, a different security; correctly absent.
- **APTV before November 2017, IR before May 2017:** identity, not missing data (APTV was Delphi
  Automotive; IR before 2020-03-02 is Gardner Denver and stays excluded).

Identity and adjustment checks (`scripts/verify_bar_patch.py`, run on the Mac against patch 2,
`reports/s2_review/verify_bar_patch__20261218-9f8669cb0850.json`; **passed**): every parent row with a usable close is present and unchanged; every new or
changed row has a provenance record and nothing else does; adjustment, feed and source of original
and patched rows; the move at every seam between original and patched rows (flag above 15%); the
three largest daily moves of each patched symbol inside its member spells (flag above 25%, to catch
a wrong company or an unadjusted split); last close against the next symbol's first close across a
rename; and, with `--fetch`, today's Alpaca closes for control symbols against the snapshot (one
constant ratio per symbol). The result goes to `reports/s2_review/`. Identity was checked by hand
for each patched symbol in the zero-bar review (company and ticker history, AABA under YHOO, WYND
under WYN).

Results: 1,779,675 usable parent rows, none missing or changed; 12,174 new rows, each with
provenance; one convention; the five control symbols identical over 1,259 sessions; no jump above
25% inside a spell. Two seams flagged: STI on 2022-05-02 (another security reusing the ticker,
outside the block and after STI's 2019 spell end; never reached) and WYND on 2018-06-01 (-60% log
move at the Wyndham Hotels spin-off: the patched WYN rows are not adjusted for it, the original
WYND rows start that day). WYND is now corrected (section 3, item 7). Renames checked across the
change: BHGE to BKR, BLL to BALL, JEC to J, BK to BNY, MMC to MRSH, close ratios 0.986 to 1.015.

## 2. Final counts and admission

| Hypothesis | Amendment 7 | Patch 1 | Patch 2 (binding) | Needed at k = 2 | Admission |
|---|---|---|---|---|---|
| H-E1 core material agreements, mean 21-session AR | 1,395 / 0.90% (0.99%) | 1,424 / 0.89% (0.98%) | **1,424 / 0.89% (0.98%)** | 1,366 | admitted, margin 58 events |
| H-N2 2.03 without 2.04, mean 21-session AR | 2,120 / 0.73% (0.80%) | 2,144 / 0.73% (0.80%) | **2,144 / 0.73% (0.80%)** | 1,366 | admitted |

Patch 2 replaced no row, so its counts equal patch 1's; they are now written in the
pre-registration (sections 2, 4 and 9). The `inputs` check: 427 H-E1 and 447 H-N2 issuers, entries
2017-01-03 to 2021-12-02, 170 events with a successor symbol, no price after 2021-12-31. H-E1 is admitted but **not comfortably powered**: at a true 1.0%
effect its planning power is 82%, at 0.5% it is 25%.

**Overlap (patch 1 = patch 2):** 0 shared filings, 2 shared issuer-sessions, 353 issuers in both, 360 H-E1
events (25%) inside a same-issuer H-N2 window, monthly event-count correlation 0.48. The joint
inference keeps this dependence (section 3, item 4).

**Exit classes (patch 2, family level):** of 3,428 material-agreement entries, 3,418 have a normal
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
7. **WYND spin-off seam (found in the patch 2 verification).** The patched WYN rows end on
   2018-05-31 unadjusted for the Wyndham Hotels spin-off; the original WYND rows start on 06-01.
   An event whose 21-session window starts in May 2018 would have booked a -45% simple return that
   no holder lost. Corrected in `configs/data/price_corrections.yaml` (factor 0.548537 on WYND
   closes and opens before 2018-06-01, zero holder return that day, source the Wyndham Destinations
   8-K, accession 0001104659-18-037818), the same method used for FULC. Earlier experiments read
   the original snapshot, which has no WYND rows before 2018-06-01, so nothing earlier changes.
8. **SEC cash-price sensitivity (found in the `inputs` output).** The scenario
   `sec_cash_where_known` matched the S2-0 SEC resolutions by ticker only. Those resolutions come
   from the full 2016-2026 panel, so ARNC carried Arconic Corp's 2023 buy-out price into
   Arconic Inc's 2020 rename, and TECH, CTLT, CDAY, JWN, PDCO, SRCL and TGNA carried 2024-2026
   deals (values from -50% to +32%). A resolution is now used only when its last session is within
   5 calendar days of the panel's (`sec_cash_returns`, with a test); LM (2020) is the kind of case
   that stays. Sensitivity scenario only; the primary valuation and every count are unchanged.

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
  Revision 3 added 2 tests (WYND correction, SEC-resolution date match); revision 4 adds 22 run-
  safeguard tests. Full suite: 413 passed, 1 skipped.
- Synthetic rerun with the revision 4 code (2,000 draws): estimates, max-t p-values and decisions
  identical to the committed synthetic report (H-E1 continue, p 0.0015; H-N2 inconclusive, p 0.147).
- Synthetic runs (seeds 7, 8, 9; planted 1.0% on H-E1 and 0 on H-N2; about 4 seconds each at 500
  draws): H-E1 reaches "continue" (level 2b) each time with estimates near the planted in-window
  truth; H-N2 ends inconclusive twice and passes equivalence once. That is the expected behaviour
  for a true zero at this sample size.

## 5. Commands

**Can run now (no predictive returns), one sequence on the Mac:**

```
git pull
uv run python scripts/c1_primary.py inputs
uv run python scripts/c1_primary.py synthetic
git add reports && git commit -m "C-1 inputs and synthetic with run safeguards" && git push
```

`inputs` builds the real event list and price panel and runs the preflight. It computes no
abnormal return, mean or test statistic. It should print `preflight ok: true`, one pending item
(the event-set hash, not yet in the config) and the hash itself, and exit 0. Any other problem
exits 1. `synthetic` should match the committed synthetic report.

**Freeze (one commit by Claude, only after Brian approves):**

1. Copy `event_set_sha256` from `reports/c1/inputs__20261218-9f8669cb0850.json` into the config.
2. Set `Status: FROZEN <date>` in `C1_PRIMARY_FAMILY.md` and fill in the config hash.
3. Mark `H_E2_FORWARD_SPEC.md` frozen (registry entry and collector still wait for activation).
4. Append a `C1-freeze` ledger row with both files' SHA-256 and the config hash, and push.
5. Give Brian the real command with the SHA-256 written out in full.

**Reads predictive returns (only after the freeze commit):**

`uv run python scripts/c1_primary.py real --prereg-sha256` followed by the 64-character SHA-256
from the freeze message, then `git add ledger reports && git commit && git push`. No other flag is
accepted. Before then the script refuses because the pre-registration says NOT FROZEN.

## 6. Remaining limitations and blockers

Blocker: one `inputs` run with the revision 3 code (for the event-set hash), then Brian's approval
and the freeze. H-E2 additionally needs `scripts/forward_8k.py` (built on `event_timeline`) before its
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
6. IP is left out of 2017-2021 (its adjusted history is not usable after the 2026 spin-off).

## 7. Track B

Unchanged. The B-0 human extraction read (pass at 27 of 30) is still required before the B-1a and
B-1b pre-registrations. The item 5.02 read is optional and blocks nothing.

## 8. Infrastructure audit

The price audit is closed (patch 2 verification passed, 2026-12-18). Backlog (not blocking): IP
under a usable adjustment, a non-positive adjusted-close check for forward snapshots after any
distribution, IR history under its earlier ticker, the cause of the original silent zero-bar download, current-day CIK map
for history, exhibit-type split (H-N3).
