# C-1 primary historical family: H-E1 and H-N2 — FINAL DRAFT pre-registration

Status: **final draft for Brian's review. Not frozen. No predictive return of either family has
been read.** Written 2026-12-18 under Brian's 04:02Z brief. It replaces the drafts in
`C1E_MATERIAL_AGREEMENTS.md` and `C1N_NEW_OBLIGATIONS_DESIGN.md`, which stay as the record of how the
design was reached. The sample counts in section 4 are filled in from the Amendment 7 rerun
(`scripts/c0_eligible_power.py`) before freezing; that run reads bar presence only.

The family has exactly two confirmatory hypotheses (k = 2):

- **H-E1.** Material definitive agreements (8-K item 1.01), core subset: the mean 21-session
  abnormal return after the first executable open differs from zero (two-sided).
- **H-N2.** New direct financial obligations (item 2.03 without 2.04): the same estimand.

Outside the family, and making no formal claim: H-E2 (material agreements reaction spread; forward
confirmation only, `H_E2_FORWARD_SPEC.md`), the all-events material agreements mean (descriptive),
the 63-session horizon (exploratory), H-N1 (2.04 triggering events; parked, 43 events, no
one-sided workaround), H-N3 (financing purpose from filing text; future exploratory, after Track B
matures). Exploratory results may not redefine either primary hypothesis.

## 1. Economic motivation and competing explanations

**H-E1.** Item 1.01 requires a four-business-day 8-K for a material agreement outside the
ordinary course: customer and supply contracts, licences, joint ventures, merger agreements. The
items added in 2004 move volume and volatility, so the market treats them as news (Lerman and
Livnat 2010). Under limited attention (Hirshleifer and Teoh 2003; DellaVigna and Pollet 2009) the
response to less salient disclosures can be incomplete, which predicts a drift in the direction of
the news. Competing explanations, which the design cannot fully separate:

- *No drift.* Large-cap prices absorb 8-K news within a day; the mean is zero. A TOST pass would
  support this.
- *Composition.* The average mixes good and bad agreements, so a true continuation can average to
  zero. This is why the mean is two-sided and why H-E2 (the signed spread) is a separate test.
- *Merger arbitrage.* Core events include merger agreements. A cash-deal target's price is pinned
  near the deal price and then earns the arbitrage spread; an acquirer can drift either way. A
  significant mean may reflect deal mechanics rather than inattention; robustness 7(f) reports the
  mean without events whose stock stops trading in the window.
- *Risk.* Events may cluster in high-beta names or months; the beta-adjusted benchmark (7(c)) and
  the calendar-time portfolio (section 6) address this.

The mechanism does not predict the sign of the average agreement, so the economic basis for H-E1 is
weaker than its power. Its admission margin is narrow (section 4).

**H-N2.** A 2.03 filing reports a new bond, loan, drawn facility or off-balance-sheet arrangement.
The mechanisms on record point both ways: bank loans certify the borrower (James 1987, positive,
announcement days); debt issuers underperform afterwards (Spiess and Affleck-Graves 1999,
negative, years); liquidity pressure and leverage risk (our hypotheses, negative). Without the
filing text we cannot separate expansion, acquisition financing, refinancing and distress (H-N3
keeps that distinction for later), so the expected mean is near zero and the test is two-sided. A
TOST pass ("no effect larger than 0.5% over 21 sessions") would be an informative result.

References: Lerman, A. and Livnat, J., *Review of Accounting Studies* 15(4), 2010. Hirshleifer, D.
and Teoh, S. H., *Journal of Accounting and Economics* 36, 2003. DellaVigna, S. and Pollet, J. M.,
*Journal of Finance* 64(2), 2009. James, C., *Journal of Financial Economics* 19(2), 1987. Spiess,
D. K. and Affleck-Graves, J., *Journal of Financial Economics* 54(1), 1999.

## 2. Events, exclusions, membership and identity

- **Source.** Original 8-K filings (no 8-K/A) of S&P 500 members from EDGAR submissions, item codes
  as filed. Snapshot `20261216-5cad21be81a9` (filings), `20261212-8e232d919190` (bars).
- **H-E1 core.** Item 1.01, with no co-filed 2.03 (financing, belongs to H-N2), 2.01 (completed
  acquisition), 5.02 (compensation) or 2.02 (earnings).
- **H-N2.** Item 2.03 without 2.04 and without 2.02. A 1.01 co-filed with 2.03 is an H-N2 event.
- **Earnings exclusion (executable, C-0 Amendment 5).** An event is not entered if an earnings 8-K
  (2.02) of the same issuer was accepted from one calendar day before the event's filing up to the
  entry decision time (the open of the first executable session minus the processing delay). A
  later earnings release never changes an earlier entry; the symmetric window is reported only as
  an ex-post attribution diagnostic.
- **Deduplication.** One event per issuer per executable session.
- **Membership.** Point-in-time S&P 500 spells (fja05680, cross-checked); the event's symbol is the
  member symbol whose spell covers the filing date. The CIK links filings to symbols; the
  reused-ticker guard drops bar segments that do not overlap the spell; IR bars before 2020-03-02
  are treated as absent (wrong company).
- **Window.** First executable session in 2017-2021 and scheduled exit on or before the last 2021
  session. Nothing from 2022-2026 is read.

## 3. Timing, entry, holding and exit

- **Availability.** Acceptance time read as UTC (matches EDGAR filing dates for 99.6% of filings).
  The first executable session is the first 09:30 New York open at least 30 minutes after
  acceptance, on the XNYS calendar (early closes included).
- **Entry eligibility (ex ante, C-0 Amendment 7).** The event is entered if a real bar exists on the
  entry session. Nothing after the entry open is used.
- **Holding.** Buy (or sell, for the sign chosen in section 6) at the open of the first executable
  session; hold 21 sessions; exit at the close of the 21st session.
- **Exit valuation, by class.** `exit_bar`: the exit close. `ticker_change_followed`: the exit
  close of the successor symbol of the same CIK. `late_exit_gap` (suspension or data gap): the first
  close within 10 sessions after the exit session. `stopped_trading`: the last close times one plus
  the delisting return of `src/pts/data/delisting.py` (primary scenario: distress-like -55%,
  unclassified -30%, acquisition-like 0%), after which the proceeds earn the benchmark (abnormal 0)
  until the scheduled exit.
- **Cash acquisitions** fall in `stopped_trading` with the acquisition-like class: last close, no
  delisting loss. **Stock-for-stock mergers** are treated the same way, because the panel has no
  link from target to acquirer shares; the error is the acquirer's abnormal return over the rest of
  the window, mean zero under the null, and robustness 7(f) drops these events.
- **Overlapping events** of the same issuer are kept as separate events (each entry decision is
  made without knowing the next); robustness 7(e) keeps only the first event in any 21-session span.

## 4. Sample and power

Planning rule (unchanged): written-rule MDE = 0.336 / √n (z 2.8, sigma 8%, allowance 1.5); gate
1.0%; with k = 2 the Bonferroni planning bound multiplies the MDE by 1.100.

| Hypothesis | Amendment 5 (no price check) | Amendment 6 (exit bar required, superseded) | Amendment 7 (binding) |
|---|---|---|---|
| H-E1 core mean | 1,431 / 0.89% (0.98%) | 1,389 / 0.90% (0.99%) | **1,395 / 0.90% (0.99%)** |
| H-N2 2.03 mean | 2,157 / 0.72% (0.79%) | 2,118 / 0.73% (0.80%) | **2,120 / 0.73% (0.80%)** |

Amendment 7 rerun (main 4c9d4d7, report `reports/c0/eligible_power__20261216-5cad21be81a9.json`).
Events dropped for having no entry bar: H-E1 36 of 1,431 (2.5%), H-N2 37 of 2,157 (1.7%). Exit
classes of the entered events: H-E1 1,389 normal exit, 6 stopped trading (all at the end of a
membership spell, i.e. the stock left the index during the window, mostly by merger); H-N2 2,118
normal exit, 1 ticker change followed, 1 stopped trading. The six H-E1 events are exactly the ones
the Amendment 6 filter had removed. Smaller subtypes, for the record: completed acquisitions (2.01)
7 of 52 without an entry bar, routine compensation (5.02) 5 of 94.

H-E1 needs at least 1,366 events to stay at or under 1.0% on the k = 2 bound, so at 1,395 its
margin is 29 events. It is not comfortably powered: a true effect of 1.0% has about 80%
power only under the planning sigma; if the realized cross-sectional sigma is higher (crisis months,
small events), power is lower. The planning bound is not the test: inference uses the max-t
procedure of section 5, whose realized critical value and standard errors are reported after the
run, with the realized MDE, and are not used to change anything.

**Overlap (reported before any return is read).** H-E1 excludes co-filed 2.03 by definition, so
shared filings are zero. Dependence comes from shared issuers, overlapping windows and common
months. The Amendment 7 rerun reports: shared filings and issuer-sessions, issuers in both, H-E1
events with an H-N2 event of the same issuer within 21 sessions, and the correlation of monthly
event counts. Result (Amendment 7 rerun): shared filings 0; shared issuer-sessions 2 (an H-E1 and an
H-N2 filing by the same company on the same session, kept in both families because they are
different filings); 348 issuers appear in both; 357 of 1,395 H-E1 events (26%) have an H-N2 event
of the same issuer whose 21-session window overlaps; all 60 months contain events of both; the
correlation of monthly event counts is 0.47. The two test statistics are therefore positively
dependent. The joint 3-month block bootstrap of section 5 resamples both families' events together
by calendar block, so the max-t critical value reflects this dependence; Bonferroni (the planning
bound) stays valid under any dependence and is conservative here.

## 5. Abnormal return, inference and multiple testing

- **Abnormal return (primary).** Event return from entry open to exit close minus the SPY total
  return (split- and dividend-adjusted bars) over the same open-to-close interval.
- **Event statistic.** Equal-weighted mean abnormal return across events.
- **Dependence.** Events cluster by issuer and calendar month. Standard errors come from a
  studentized block bootstrap that resamples calendar months (blocks of 3 months, 10,000 draws),
  with both hypotheses resampled jointly so their correlation (shared months, shared issuers) is
  kept.
- **Primary procedure: max-t** (studentized, `src/pts/methods/selection_mc.py`) over the two
  hypotheses, family-wise error 5%, two-sided. Holm on the bootstrap p-values is reported as a check.
  Two-way clustered (issuer and month) t statistics are reported beside.
- **Confidence intervals.** 95% simultaneous intervals from the max-t critical value, and marginal
  95% intervals.
- **Equivalence.** TOST with margin ±0.5% over 21 sessions at 5% per side (the 90% interval inside
  ±0.5%), per hypothesis, using the same bootstrap standard error.

## 6. Three levels of evidence

| Level | What must hold | What it means |
|---|---|---|
| Statistical event effect | max-t adjusted p < 0.05 | the mean abnormal return is not zero |
| Economically meaningful effect | the above, and the point estimate is at least 0.5% in absolute value | large enough to matter before costs |
| Executable strategy after costs | the above, and a calendar-time portfolio is profitable after costs (below) | a candidate for a forward specification, not yet confirmed |

**Calendar-time portfolio (executable level).** Each event gets the same notional at entry,
direction given by the sign of the H-E1 or H-N2 estimate, hedged with SPY of equal notional
(ETF-hedged research only, Stage 2 rule). Daily portfolio returns are averaged over open positions.
Costs: 3 bps half spread per side on the stock plus square-root impact (coefficient 0.1), 1 bp per
side on SPY, short borrow 0.3% a year on the short leg. Passes if the mean monthly net return has
Newey-West t of at least 2 (lag 3) and stays positive at 10 bps per side; 25 bps is reported as a
stress. Reported with the break-even cost. A significant event mean alone is never called a
tradable alpha, and any executable result is historical and goes to a forward record for
confirmation (forward-only policy).

## 7. Robustness (pre-specified; reported, never used to change the primary result)

(a) Excluding March and April 2020. (b) Abnormal returns winsorized at the 1st and 99th
percentiles. (c) Market-model abnormal return with beta from 252 sessions ending 30 sessions before
the event. (d) Median abnormal return and sign test. (e) Only the first event per issuer in any
21-session span. (f) Only events with `exit_bar` (outcome observed directly), and separately without
`stopped_trading` events. (g) Delisting scenarios severe, uniform -30% and none. (h) Year by year.
(i) Late-exit rule off (late-exit events valued at the last close before the gap).

Exploratory, labelled so: the 63-session horizon; the all-events material agreements mean
(descriptive); the symmetric earnings exclusion (attribution diagnostic).

## 8. Outcomes and what each leads to

Per hypothesis:

- **Continue:** economically meaningful (section 6, level 2). Draft a forward specification,
  frozen before activation, for prospective confirmation. If level 3 also holds, the forward
  specification is the portfolio; otherwise the event mean.
- **Reject (no meaningful effect):** TOST passes. Record as a negative result.
- **Inconclusive:** neither. Record as inconclusive; no rerun with changed settings.

A statistically significant estimate below 0.5% is recorded as "effect detected, below the
economic margin" and does not lead to a forward specification.

## 9. Data-quality caveat (Brian, 2026-12-18)

2017-2021 failed the removal-selection gap test (27.3 points against a 20-point limit; threshold
unchanged). About 1.5% of member-days lack bars, almost all through ticker changes, none through
distress exits; BK, IP and MMC are being checked. Mergers and acquisitions may relate directly to
material agreements and to financing, so the remaining selection bias is not shown to be
negligible. The exit rules in section 3 keep entered events whose stock disappears, which removes
the look-ahead part of this bias; events of members with no bars at all cannot be entered and are
reported by category.

## 10. Before freezing

1. ~~Amendment 7 rerun on the Mac: counts, exit classes, missingness by category, overlap (section 4).~~
   Done 2026-12-18 (4c9d4d7).
2. BK, IP and MMC check: done. Alpaca returns the missing history now; one targeted patch
   (`scripts/patch_missing_bars.py`, new snapshot `sp500_daily_v1_patch1`, no existing row changed)
   and one coverage and power rerun on it, if Brian approves. The patch can only add events.
3. Brian's review of this document and of `H_E2_FORWARD_SPEC.md`.
4. The run script (`scripts/c1_primary.py`) written and tested on synthetic data before any return
   is read; its hash recorded with this document's.
