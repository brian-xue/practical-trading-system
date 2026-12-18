# C-0: event information feasibility (pre-registration)

Status: fixed 2026-12-17, before the first run. Pipeline measurements only. No price or return
is read, so C-0 is not a trial and adds no ledger row.

## Question
How many events of each kind exist for S&P 500 companies, how precisely are they dated, and can
the surprise and insider measures be built point in time? The answer sets the statistical power
of any C-1 pilot before returns are looked at.

## Sample and window
S&P 500 member companies from the XBRL CIK map. Events 2009-01-01 to 2021-12-31; insider history
from 2006 for the routine / opportunistic classification. Nothing from 2022-2026 is read.

## What is measured
1. 8-K item families (new item numbering, from 2004-08-23): material agreement (1.01),
   termination (1.02), bankruptcy (1.03), acquisition or disposal (2.01), new obligation
   (2.03/2.04), restructuring or impairment (2.05/2.06), listing or auditor (3.01/4.01),
   non-reliance (4.02), management change (5.02). Counts in total and by year, share filed
   together with an earnings item 2.02, share accepted after the close.
2. Item 5.02 text: a fixed-seed sample of 200 filings, classified by simple rules into top
   officer departure, other departure, appointment only, or unclear. Measures how often the
   item code alone hides the event that matters.
3. Insider trades from the SEC Form 3/4/5 data sets: open-market purchases and sales, the
   Cohen-Malloy-Pomorski (2012) routine / opportunistic split using only earlier years, and
   purchase clusters (at least 3 insiders within 30 days). The 10b5-1 flag exists only from
   April 2023, so it is not used.
4. Standardised unexpected earnings (seasonal random walk, 8-quarter window, at least 4) from
   first-reported XBRL diluted EPS, with derived fourth quarters. Reports coverage, derived-Q4
   share, and the gap from the earnings 8-K to the 10-Q or 10-K that carries the XBRL value
   (the XBRL value is known only from that later date).
5. A minimum detectable effect for each event family: 2.8 x 8% monthly-equivalent abnormal
   return volatility x 1.5 (clustering allowance) / sqrt(n). This is an assumption to size the
   pilot, not a result.

## Pass criteria for a family to enter C-1
- At least 300 events in 2009-2021, and a minimum detectable 21-day abnormal return of at most
  1.0%.
- Event date known from the acceptance timestamp for at least 99% of events.
- For SUE: coverage at least 70% of member-quarters, with the XBRL filing date used, never the
  earnings 8-K date.
- For item 5.02: the rule classifier agrees with a hand read of 30 filings at least 25 times.

## Differences from Stage 1 H-4
H-4 tested broad 8-K and Form 4 signals over short horizons and found nothing. C-1 is admitted
only for a materially different hypothesis: opportunistic insiders (not all insiders), clustered
purchases, SUE from first-reported XBRL, and 5.02 departures of top officers read from the text.

## Amendment 1 (2026-12-17, before the first run): dependence among events

Added at Brian's request, still with no price or return read. For each 8-K family, earnings 8-Ks,
opportunistic insider purchases, insider purchase clusters and the SUE quarters, the report adds
(`pts.features.event_dependence`):

- events per issuer, and the share of events whose 21-session forward window overlaps another event
  of the same issuer;
- events per first-tradable session (mean, 90th percentile, maximum, weighted cluster size), the
  share on sessions with 5 or more events and the share on the 10 busiest sessions;
- calendar months with events and the share of months with fewer than 10 (a calendar-time portfolio
  needs names every month);
- design effects: date clustering 1 + (m_w - 1) rho for an assumed same-day correlation of abnormal
  returns rho in {0.02, 0.05, 0.10}; same-issuer overlap 1 + 2P/n from the summed window overlap;
  combined additively; the effective sample and the minimum detectable mean 21-session abnormal
  return (z 2.8, sigma 8%) under each;
- sector concentration by current SIC division (descriptive only; current SIC, not as-of) and size
  concentration by quintile of the last total assets filed before the event;
- for each 8-K family, the share filed with or within a day of an earnings 8-K from the same issuer;
- timestamp quality: missing acceptance time, date-only times, after-16:00 and after-17:30 shares,
  filings dated on non-session days; insider events are dated to the day only and are used from the
  next session;
- missing events: member-years with no 8-K, and with fewer than three earnings 8-Ks.

The correlations are planning assumptions. C-1 would estimate them, and would use calendar-time
portfolios and issuer- and date-clustered (two-way) errors with a block bootstrap as a check.

## Amendment 2 (2026-12-17, after the first run, before any hand read; no prices or returns read)
The first run's item 5.02 sample gave 102 top departures, 97 other departures and 1 appointment out
of 200. Reading the code showed why: revision 1 searched the first 20,000 characters of the whole
filing, and the item's own heading ("Departure of Directors or Certain Officers ...") matched every
5.02 filing as a departure, so the labels only said whether "CEO" or "CFO" appeared anywhere.
Revision 2 (`classify_502`, tests in `tests/test_c0_item502.py`):
- reads only the Item 5.02 body, up to the next item heading or the signatures, with the heading
  removed;
- judges each sentence on its own: a departure sentence beats an appointment sentence, and the
  label is "top" only when that sentence names the CEO or CFO role;
- ignores "retirement plan" style phrases and "named executive officers";
- adds `compensation_or_other` and `no_item_body`.
The rerun (`--only-502`) writes revision 1 and revision 2 labels for the same fixed-seed sample of
200, and a spot-check sheet of 30 of them (public SEC text) in `reports/c0/`. The pre-registered
admission test is unchanged: revision 2 must agree with the hand read on at least 25 of 30. If it
does not, item 5.02 stays out of C-1; the classifier is not refitted against the same 30.
The first run's report is kept as written.

## Amendment 3 (2026-12-17, audit before any C-1; no prices or returns read)
This amendment corrects calculations. It does not change any admission threshold.

**SUE power used the wrong estimand.** Criterion 5 above is a one-sample formula, the minimum
detectable *mean* abnormal return of one event family: 2.8 x sigma x 1.5 / sqrt(n). That is the
right estimand for the 8-K families and for insider purchases, and those numbers stand. C-1b,
however, tests a spread: the mean 21-day abnormal return of the top SUE decile minus that of the
bottom decile. The first run applied the one-sample formula to n = N/5, treating the two tails as
one sample. For two group means,

    Var(m_top - m_bot) = sigma^2/n_top + sigma^2/n_bot - 2 Cov(m_top, m_bot)

so with independent tails MDE = 2.8 x sigma x 1.5 x sqrt(1/n_top + 1/n_bot). With n_top = n_bot =
N/10 this is exactly twice the first run's figure. With N = 19,926 usable quarters, sigma = 8% and
the 1.5 allowance, the MDE is 1.06%, not 0.53%. **SUE fails the written 1.0% rule on the pooled
2009-2021 sample.** The 1.0% gate is not relaxed.

`scripts/c0_event_feasibility.py` now reports the two-sample figure under the key
`min_detectable_21d_spread_top_vs_bottom_decile`; the one-sample formulas are kept for the
families and insiders, where they match the estimand (`pts.features.power`, tests in
`tests/test_power.py`).

**Dependence, without returns.** `scripts/c0_power_audit.py` builds the actual point-in-time tail
membership for each period and computes the spread's design effect under a one-factor model in
which two events' abnormal returns correlate by (window overlap / 21) x (rho + (1 - rho) x
same issuer). rho is an *assumption*, reported at 0, 0.02, 0.05 and 0.10. Tail sizes, issuer
repeats, shared sessions and window overlaps are *measured*. Two bounds are reported: the full
factor-model variance (common date shocks partly cancel between the tails) and the bound that
drops the cross-tail covariance (never smaller). Power at a 1.0% effect is reported for the pooled
sample, 2012-2016 (project-uninspected; post-publication for earnings drift) and 2017-2021
(inspected by Stage 1 H-4, so discovery here is exploratory reuse).

**Compound signals.** For SUE with an earnings-announcement reaction, each SUE is matched to an
earnings 8-K within 75 days; the reaction runs from the close two sessions before the first
tradable session to the close one session after it; the signal is executable at the later of the
reaction's end and the XBRL value's first session. Matching losses are reported as a sample
restriction.

**Timestamps.** The submissions `acceptanceDateTime` values match EDGAR filing dates when read as
UTC (Stage 1 H-4: 98.7% against 58.9% for Eastern). The first run read them as Eastern, which made
events 4-5 hours late (conservative, no look-ahead) and overstated after-close shares. Both scripts
now choose the reading that matches filing dates and warn when neither reaches 95%. First tradable
sessions use each session's own close (13:00 on early-close days); trades are executable at the first
09:30 open at least 30 minutes after acceptance; date-only inputs (XBRL filed date, Form 4) are
used from the first session after that date. Boundary tests are in `tests/test_timing.py`.

**Restructuring and impairment.** The family failed the written rule (705 events, MDE 1.27%). At
Brian's instruction it is kept as a limited-evidence exploratory candidate only, separate from
confirmatory work. The audit reports co-filed earnings and other-family contamination and power
after each exclusion. A null from it is reported as inconclusive unless an equivalence test against
the economic margin supports more.

**Item 5.02.** The hand read uses a blind sheet (no rule labels shown); labels go in
`reports/c0/item502_hand_labels__<snapshot>.csv` and are scored by `scripts/c0_score_502.py`
against the unchanged 25-of-30 threshold. If the hand read leads to classifier changes, the revised
classifier is judged on the fixed reserve sample (`reserve_502`, seed 20261217 + 5021), never on
the same 30. Top-officer departure counts and power come from the full-sample rule labels
(`--all-502`), not from the count of all 5.02 filings.

## Amendment 4 (2026-12-17): eligible 2017-2021 data is the binding admission gate

**Decided by:** Brian, 2026-12-17 15:44Z, after the 15:12Z decision that stock-level 2008-2016 is
infeasible under free data (HISTORICAL_DATA_FEASIBILITY rev 5) and that the forward record from
January 2027 is the confirmation mechanism.

**Reason.** The written gate measured power on 2009-2021 pooled. No predictive return experiment
may now run on 2009-2016 (`pts.period_registry.require_eligible`), and 2022-2026 is the locked
window. The only block where a C-1 return experiment can run is 2017-2021, so power has to be
measured on that sample. A gate measured on a sample the experiment cannot use overstates power.

**What did not change.** The thresholds: at least 300 events and a written-rule minimum detectable
21-session abnormal return of at most 1.0% (z = 2.8, sigma = 8%, allowance 1.5). The 5.02
agreement threshold (25 of 30), the SUE coverage threshold and the timestamp threshold.

**Original record, kept.** The pooled 2009-2021 numbers and decisions in Amendment 3 and in
`reports/c0/power_audit__20261216-5cad21be81a9.json` stay as they were.

| Estimand | Pooled 2009-2021 (written rule) | Eligible 2017-2021 (written rule) |
|---|---|---|
| SUE decile spread | MDE 1.05%, power 75.7%, fails | MDE 1.53%, power 45%, fails |
| Earnings-announcement return spread (EAR) | MDE 0.94%, passes | MDE 1.48%, fails |
| SUE-with-reaction spread (simulated signs) | MDE 0.72%, passes | MDE 1.05%, fails |
| Top-officer departures (rule labels) | 1,614 events, MDE 0.84% | 707 events, MDE 1.26%, fails |
| Material agreements (all 1.01) | 8,520 events, MDE 0.36% | 3,705 events, MDE 0.55%, passes |
| New obligations (all 2.03/2.04) | 4,849 events, MDE 0.48% | 2,320 events, MDE 0.70%, passes |
| Restructuring and impairment | 704 events, MDE 1.27%, fails | 219 events, MDE 2.27%, fails |

These eligible figures are the 2017-2021 rows of the same audit, before the final filters below.

**No outcomes inspected.** No price, return or abnormal return was read to make this decision or
to produce any number above. The power audit reads counts, dates, a trading calendar and assumed
variances only.

**Decisions under the eligible gate.**
1. SUE and EAR: parked for insufficient power.
2. SUE-with-reaction: kept as a candidate for future research, with no exception to the gate. Its
   power uses reaction signs drawn at random, independent of SUE (an assumption, not a
   measurement).
3. Top-officer departures: the blind 5.02 read is completed for its data-quality value. Admission
   needs both a passed read and a passed eligible-sample gate; on the current rule labels it fails
   the gate (1.26%).
4. Restructuring and impairment: exploratory, low priority, never confirmatory.
5. Material agreements: a pre-registration is prepared (`docs/prereg/C1E_MATERIAL_AGREEMENTS.md`).
6. New obligations: admitted as a candidate direction; a research design is prepared before any
   return is read (`docs/prereg/C1N_NEW_OBLIGATIONS_DESIGN.md`).

**Final-sample power rule.** Admission is decided per estimand on the eligible sample after every
filter the experiment applies, measured by `scripts/c0_eligible_power.py`:
original 8-Ks of S&P 500 members; one event per issuer per executable session; no item 2.02 in the
filing and no earnings 8-K within one calendar day; the subtype taxonomy below; and a 21-session
holding window that ends on or before the last 2021 session, so no outcome comes from 2022-2026.
A family's admission does not extend to a subtype or to a different estimand. Each subtype is
reported both as a one-sample mean and as a reaction-continuation spread (signs simulated at 50/50,
the best split, and 70/30). A balanced spread has about twice the MDE of a mean on the same events.

**Subtype taxonomy (fixed before any return is read; first match wins).**
- Material agreements (1.01): co-filed 2.03 goes to new obligations; co-filed 2.01 is a completed
  acquisition; co-filed 5.02 is routine compensation; the rest is the core subset.
- New obligations: any 2.04 is a triggering event; otherwise 2.03 is a direct obligation.

**Multiple testing.** The C-1 confirmatory family is the set of admitted hypotheses at the 21-day
horizon, tested with block-bootstrap max-t at the end (TRACK_C section 3). With the new obligations
direction the family can hold up to four hypotheses. `c0_eligible_power.py` reports the MDE under a
Bonferroni-adjusted z for k = 1 to 4 as a bound on that cost. The admission threshold stays at
z = 2.8; the pre-registration states k and its power under it.

## Amendment 5 (2026-12-18): executable earnings exclusion (look-ahead fix; no prices or returns read)

**What was wrong.** Amendment 4's filter removed an event when the issuer filed an earnings 8-K
"within one calendar day" of the event's filing date, in either direction. For the first-executable-
open estimand that uses information the strategy does not have yet. Example: a material agreement
accepted Monday 16:30 is entered at Tuesday's open; an earnings 8-K accepted Tuesday 16:30 is not
public at that open, but the symmetric rule still removed the Monday event. A later announcement
therefore decided, after the fact, whether an earlier trade existed. Brian raised the issue on
2026-12-17 (23:54Z) and it was confirmed in `scripts/c0_eligible_power.py` (`earnings_within`).
It affected only event counts and MDEs in the admission sample; no return had been read.

**Executable rule (binding for every C-1 estimand).** An event is earnings-confounded when its own
filing carries item 2.02, or when the same issuer has an earnings 8-K that is
1. accepted no earlier than one day before the event's acceptance time (acceptance timestamps, read
   as UTC and converted to New York time, not filing dates), and
2. tradable by the estimand's entry decision: that 8-K's own executable session (acceptance plus
   the same 30-minute processing delay, first open at or after it) is on or before the entry
   session.

The rule is applied per estimand, because entry differs: the mean enters at the first executable
open; the reaction spread enters two sessions after the first tradable session, so more
announcements are known by then. Code: `pts.data.eightk.earnings_known_at_entry`.

**Kept as a diagnostic only.** The symmetric +/- one-day rule stays in the report as
`expost_diagnostic_symmetric_exclusion_would_leave`, an ex-post attribution count. It never
selects which events are traded. The restructuring audit's +/- 1-day and 5-day sets are relabelled
ex-post, and an executable set (E) is added. `event_dependence.simultaneity` is descriptive only.

**Regression tests** (`tests/test_c0_eligible_power.py`): Monday-after-close agreement, Tuesday
entry, Tuesday-after-close earnings: appending the earnings filing does not change the event's
entry or its mean-estimand decision (it does confound the later reaction entry, as it should); an
earnings 8-K accepted Monday evening is public by Tuesday's open and still excludes; appending any
later filing never flips an earlier flag.

**Families affected.** Material agreements, new obligations and top-officer departures (all
through `c0_eligible_power.py`), and the restructuring audit. Thresholds, the 1.0% MDE gate, the
taxonomy and the 2017-2021 window are unchanged. The first eligible-power run (snapshot
20261216-5cad21be81a9, symmetric rule) is kept as the record of the error:

| Family | after symmetric exclusion | mean n | mean MDE |
|---|---|---|---|
| Material agreements, all | 3,473 | 3,413 | 0.58% |
| New obligations, all | 2,229 | 2,186 | 0.72% |
| Top-officer departures | 604 | 598 | 1.37% |

The corrected counts and MDEs come from the rerun and are recorded in the admission register.

**Rerun under the executable rule** (Brian, 2026-12-18 03:26Z, commit d17fab5; snapshot
20261216-5cad21be81a9). Recorded in the admission register:

| Family / subtype | mean n | mean MDE | MDE at k = 2 | gate |
|---|---|---|---|---|
| Material agreements, all | 3,454 | 0.57% | 0.63% | pass |
| Material agreements, core subset | 1,431 | 0.89% | 0.98% | pass |
| New obligations, all | 2,201 | 0.72% | 0.79% | pass |
| New obligations, 2.03 direct | 2,157 | 0.72% | 0.79% | pass |
| New obligations, 2.04 triggering | 44 | 5.07% | | fail |
| Top-officer departures | 609 | 1.36% | | fail |

The executable rule keeps slightly more events than the symmetric one (it no longer removes events
for announcements made after entry). No balanced spread passes (core 1.80%, 2.03 1.46%).

## Amendment 6 (2026-12-18): price-bar availability and one wrong-company segment (no returns read)

**Why.** Brian's 15:44Z brief asks for power on the sample left "after all required filters,
exclusions, deduplication, feature availability, and timing restrictions." The counts above did
not check that the research panel can price each event. About 1.5% of member-days in 2017-2021
have no bars, almost all because of ticker changes (docs/stage2/PANEL_COVERAGE_2017_2021.md), so
events of those companies could not be traded in the experiment and should not count toward power.

**Rule.** An event counts only if its member symbol (the spell covering the filing date; any
share class) has a bar with a positive close on every session its return needs: for the mean, the
entry session and the session 20 later; for the reaction spread, the close before the first
tradable session, the close one session after it, the entry session and the session 20 after
entry. The same reused-ticker guard as the research panel applies. The panel is read for bar
presence only; no price level or return enters the report.

**Wrong-company segment.** The panel's IR bars from 2017-05-12 to 2020-02-28 are Gardner Denver's,
not the member Ingersoll-Rand plc's (Gardner Denver took the IR ticker on 2020-03-02). Those bars
are treated as absent (`IDENTITY_SWAPS` in `scripts/c0_eligible_power.py`).

**Tests.** Entry and exit bars both required; the spread needs its own sessions; two share classes
do not duplicate an event; bad closes are dropped; IR bars before 2020-03-02 are absent.

**Multiple testing (no rule change).** Admission still uses z = 2.8. The pre-registration states k:
with two confirmatory hypotheses in the C-1 family (the material agreements core mean and the new
obligations 2.03 mean), the Bonferroni bound on the core mean's MDE is 0.98%; with three it would
be 1.03%, over the gate. The rerun with the price filter gives the binding numbers.

**Binding rerun** (Brian, 2026-12-18 03:57Z, commit 8fc8d30):

| Family / subtype | mean n | mean MDE | MDE at k = 2 | gate |
|---|---|---|---|---|
| Material agreements, all | 3,362 | 0.58% | 0.64% | pass |
| Material agreements, core subset | 1,389 | 0.90% | 0.99% | pass |
| New obligations, all | 2,161 | 0.72% | 0.79% | pass |
| New obligations, 2.03 direct | 2,118 | 0.73% | 0.80% | pass |
| New obligations, 2.04 triggering | 43 | 5.12% | | fail |
| Top-officer departures | 595 | 1.38% | | fail |

The filter removed 2.7% of material agreement events, 1.8% of new obligation events and 2.3% of
departures, somewhat more than the 1.5% expected from member-day coverage, because an event needs
two or four sessions priced. No balanced spread passes (core 1.82%, 2.03 1.48%).

## Amendment 7 (2026-12-18): entry eligibility is ex ante; a missing exit never removes an event (no returns read)

**Why.** Brian's 04:02Z brief: Amendment 6 required a bar on the exit session (and, for the
spread, 20 sessions after entry). At the entry open the strategy cannot know whether the stock will
still trade 21 sessions later, so that filter is look-ahead. It also removes exactly the events
whose stock disappears during the window, which for material agreements is often the merger the
agreement announced. Confirmed: the Amendment 6 rule used the exit session in the eligibility test.

**Four separate questions.**

| Question | Rule from now on |
|---|---|
| Ex-ante trading eligibility (may the event be entered?) | Only information available at the entry open: the event's timing rules (Amendment 5) and a real bar on the entry session (mean) or on the sessions the reaction needs plus the entry session (spread). No bar at the entry open means no fill, which is known at that moment; a data gap there is independent of the future. |
| Ex-post outcome observability (can the outcome be valued?) | Every entered event is kept. Its exit is classified: `exit_bar` (bar on the exit session); `ticker_change_followed` (another symbol of the same CIK has the exit bar); `late_exit_gap` (first bar within 10 sessions after the exit session); `stopped_trading` (no bar by then). |
| Power estimation | Counts every entered event, whatever its exit class, because each one contributes an outcome under the valuation rules below. |
| Portfolio accounting | `stopped_trading` positions are valued at the last close plus the delisting return of `src/pts/data/delisting.py` (primary scenario; severe, uniform -30% and none as sensitivities); proceeds then earn the benchmark (abnormal return 0) to the scheduled exit. Never silently dropped. |

**Identity.** The IR segment before 2020-03-02 (Gardner Denver bars) stays absent (Amendment 6), so
IR events in that segment are not entered. That is an identity rule known at any time, not a
look-ahead filter. The reused-ticker guard is unchanged.

**What the report adds.** Per family and subtype: events without an entry bar, and exit classes
(including how many `stopped_trading` events had their index spell end inside the window). This is
the per-category missingness Brian asked for. It also reports the overlap between H-E1 (material
agreements core) and H-N2 (2.03 without 2.04): shared filings, shared issuer-sessions, issuers in
both, H-E1 events with an H-N2 event of the same issuer within 21 sessions, and the correlation of
monthly event counts.

**Tests.** A regression test removes the bars after the entry session one at a time (exit session,
days in between, sessions after the exit) and checks the entry decision never changes. Others check
that a missing exit bar keeps the event and classifies it, that a ticker change is followed through
the CIK, and that the overlap counts are right.

**Expected effect on counts.** Between the Amendment 6 counts (exit required) and the Amendment 5
counts (no price check): H-E1 between 1,389 and 1,431 events. The rerun gives the binding numbers.
Amendment 6 rows stay in the register as the record.
