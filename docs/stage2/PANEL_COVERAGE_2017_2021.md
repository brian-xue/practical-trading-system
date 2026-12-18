# Alpaca research panel coverage, 2017-2021: result and implications

Status: rerun on the exchange calendar recorded (2026-12-18); causes of the 13 uncovered spells
checked; decision proposed to Brian (section 8). No return or strategy result was read for this
note: only which (symbol, session) pairs have a bar.

## 1. Result as run (Brian, 2026-12-17; snapshot 20261212-8e232d919190)

Thresholds are the fixed ones from HISTORICAL_DATA_FEASIBILITY section 5 and history_probe.py.

| Test | Measured | Threshold | Result |
|---|---|---|---|
| Member-days covered, whole block | 98.52% | at least 95% | pass |
| Member-days covered, worst year (2017) | 97.76% | at least 90% (section 5) / 95% (probe) | pass |
| Removed spells covered | 95.08% (116 of 122) | at least 85% / 80% | pass |
| Removal-selection gap | 27.3 points | at most 20 points | **fail** |

Covered spells: 18.9% were removed before the end of 2021 (116 of 614). Uncovered spells: 46.2%
(6 of 13). Section 5 as written therefore **fails**; the probe's two tests pass. Per Brian's
rule written before the run: a fail means a survivor caveat, he decides, and no threshold changes.

**How much the gap rests on.** The uncovered side has 13 spells. A Wilson 95% interval for 6 of
13 is 23% to 71%, against 16% to 22% for the covered side, so the gap could be anywhere from about
1 to 55 points. This is context for the decision, not a reason to treat the test as passed.

## 2. Denominator (Brian's check)

The first run took expected sessions from SPY's own bars. A market-wide missing day would then
drop out of both numerator and denominator. `scripts/panel_coverage.py` now uses the XNYS
exchange calendar (exchange_calendars) and reports calendar sessions with no bars or thin bars,
and panel sessions not on the calendar. Overall, annual and removed-member coverage, the removal
gap and the missing member-days for removed and non-removed spells are reported separately. The
rerun replaces section 1 if anything moves.

## 3. What earlier work read this panel in 2017-2021

From the period registry (ledger, 2026-12-17): all are discovery accesses; none confirmed an edge.

| Family | accesses | outcome on record |
|---|---|---|
| profitability | 15 | null (H-2 family, frozen) |
| net issuance | 13 | null |
| price-feature ML | 5 | no money (S&P 500) |
| price momentum | 3 | null |
| value | 3 | null |
| residual reversal | 3 | failed (E-RR) |
| earnings surprise (H-4) | 2 | null |
| insider purchases (H-4) | 2 | null |
| low volatility | 2 | null |
| accruals, investment, quality composite | 1 each | null |

Panels **not** affected: Russell 2000 and S&P 400 results (fund-holdings panels), the six-ETF
trend and VRP work, and D-0.

## 4. How large the effect can be (derived bound, not a measurement)

What can bias a result is the removed names that are missing: 6 spells. The rerun lists their
dates and the member-days missing. Until then, an upper bound: for an equal-weight portfolio of
about 100 names (a quintile), each missing name is 1% of the portfolio. If every one of the 6 was
held while missing and went to zero, the omitted loss is at most 6% over five years, about 1.2%
a year. For an index-weighted or 500-name book it is about one fifth of that. The realistic figure
is far smaller, because removals from the S&P 500 are mostly mergers and index migrations, not
wipe-outs (interpretation; the rerun's list lets this be checked by hand).

**Direction (interpretation).** Missing removed names are more often weak performers, so their
absence flatters long portfolios that would have held them. Every result in section 3 was null or
failed, and removing a flattering bias does not turn a null into an edge; for long-short designs
the sign depends on which leg would have held the names. For C-1 events, the missing names'
8-Ks simply drop out of the event sample, a small survivor tilt.

## 5. Rerun on the exchange calendar (Brian, 2026-12-18 03:26Z; commit d17fab5)

- The XNYS calendar agrees with the panel: no calendar session without bars, none thin, none extra.
  The SPY-based denominator happened not to hide anything; the flaw is fixed regardless.
- Every number in section 1 is unchanged: 98.52% whole block, 97.76% worst year, 95.08% of removed
  spells covered, removal gap 27.3 points (**fail**, as written).
- Missing member-days: 4.02% for spells that were removed before 2022 (2,830 of 70,318) against
  1.17% for the rest (6,609 of 565,881).

## 6. Why each uncovered spell is missing

Bars are keyed by today's ticker, while the membership file names the ticker in force at the time.
Facts marked (verified) were checked against the company's or the SEC's own pages on 2026-12-18;
the rest are public record that was not re-checked here.

| Spell | Removed | Bars | Cause | Distress exit? |
|---|---|---|---|---|
| BHGE 2017-01 to 2019-10-18 | yes* | none | renamed Baker Hughes, ticker BKR from 2019-10-18 (verified) | no |
| JEC 2017-01 to 2019-12-10 | yes* | none | Jacobs changed ticker to J in December 2019 (verified) | no |
| AABA 2017-01 to 2017-06-19 | yes | none | Yahoo, traded as YHOO until it became Altaba and left the index | no |
| STI 2017-01 to 2019-12-09 | yes | none | SunTrust merged with BB&T to form Truist (TFC) | no |
| WYND 2017-01 to 2018-05-31 | yes | none | Wyndham Worldwide; spin-off and rename in June 2018; later WYND bars dropped by the reuse guard | no |
| ANDV 2017-01 to 2018-10-01 | yes | 67%, from 2017-08-01 | Tesoro until its rename to Andeavor; acquired by Marathon Petroleum in 2018 | no |
| WLTW 2017-01 to 2022 | no | none | ticker changed to WTW in January 2022 (verified) | n/a |
| BLL 2017-01 to 2022 | no | none | ticker changed to BALL (verified) | n/a |
| APTV 2017-01 to 2022 | no | 82%, from 2017-11-17 | Delphi Automotive before its rename to Aptiv | n/a |
| IR 2017-01 to 2022 | no | 93%, from 2017-05-12 | **wrong company**, see section 7 | n/a |
| BK, IP, MMC 2017-01 to 2022 | no | none | not found; the tickers should have bars. Needs a check of the download on the Mac | n/a |

*The membership file ends a spell when the ticker changes, so a rename reads as a removal.

**What this means for the failed test.** None of the 13 is a bankruptcy or a distress delisting.
Two of the six "removed" uncovered spells are renames, not exits. The remaining four left through a
rename, a merger, a spin-off and an acquisition, all at market prices. The test failed as written,
and that stands. Reclassifying renames would change the measured gap, but it would also need the
covered side reclassified the same way, and it is a change of definition after the result, so it
is not applied.

## 7. A wrong-company segment the coverage test cannot see (IR)

The panel's IR bars start on 2017-05-12, Gardner Denver's first day of trading on the NYSE (ticker
GDI) (verified). Gardner Denver merged with Ingersoll-Rand's industrial business and took the name
and ticker IR on 2020-03-02, when the S&P 500 member Ingersoll-Rand plc became Trane Technologies,
ticker TT (verified). So from 2017-05-12 to 2020-02-28 the panel prices a company that was not in
the index under a member's ticker, and the coverage test counts those days as covered.

The same ticker problem was visible earlier: the H-4 coverage report (2026-12-13) listed IR among
13 spells whose Form 3/4/5 filings name more than one company (CIK share 0.55). The other twelve
are holding-company reorganizations and mergers that kept the business and the price history
(for example Disney, Cigna, Broadcom, Fox, WestRock, Xerox, L3). IR is the one where the ticker
moved to a different business.

**Size.** One name of about 505, roughly 0.2% of an equal-weight portfolio, for 2.8 years. Every
result that used these years was null or failed (section 3), so it cannot change a conclusion.

**Fix for C-1 (before any return is read).** C-0 Amendment 6 treats IR bars before 2020-03-02 as
absent, so no event in that segment is priced. Forward work uses current tickers and is not
affected.

## 8. Implications and proposed decision

**Implications for earlier results.** The worst-case bound in section 4 assumed the six missing
removed names went to zero while held. The measured causes are renames, a merger, a spin-off and an
acquisition, so their missing returns are those of ordinary large companies and the expected bias
is close to zero rather than 1.2% a year. No earlier conclusion changes; nothing is rerun.

**Proposal for Brian.**
1. Record the removal-gap test as failed, with the threshold unchanged.
2. Keep 2017-2021 eligible for exploratory work and for the pre-registered C-1 historical
   experiments, with this caveat: about 1.5% of member-days are missing, almost all through ticker
   changes, and none through distress exits.
3. Exclude rather than fill: an event or position without bars is dropped (C-0 Amendment 6 does
   this for C-1), and the IR segment before 2020-03-02 is treated as absent.
4. Check BK, IP and MMC on the Mac before the C-1 run, since their tickers should have bars.

The alternative is to restrict 2017-2021 to exploratory use only, which would leave the material
agreements mean (H-E1) with no historical test and only the forward record.

## 9. Decision (Brian, 2026-12-18 04:02Z)

1. 2017-2021 is retained for exploratory research and for the pre-registered C-1 historical
   experiments, with an explicit data-quality caveat. The removal-selection gap test is recorded as
   **failed** (27.3 points against 20), and the threshold is not changed. The original coverage
   statistics in sections 1 and 5 stay as measured.
2. Rationale: the uncovered spells are renames, mergers, a spin-off and an acquisition, not distress
   exits, so the distress-related survivorship concern is reduced. Limitation: this does not show
   the remaining selection bias is negligible. Mergers, acquisitions and restructurings may relate
   directly to the Track C families (material agreements include merger agreements; financing often
   accompanies acquisitions).
3. The IR identity correction stays.
4. BK, IP and MMC are investigated (below). Missing observations are reported per Track C category
   by the Amendment 7 rerun (events without an entry bar, and exit classes).
5. Forward-only confirmation stays. Earlier experiments are not rerun automatically; a targeted
   rerun is recommended only if the investigation finds an issue that could change a conclusion.

**BK, IP and MMC (first reading, from the snapshot's own download report).** The download report
(`reports/h2/coverage__20261212-8e232d919190.json`) lists BK, MMC, BLL, WLTW, JEC, BHGE, FI and CCE
as returning no bars at all, with no fetch failure. The membership source ends BK's spell on
2026-05-20 and MMC's on 2026-01-13, while both companies kept trading. The download asks Alpaca for
each historical ticker with the default `asof` (today), and Alpaca resolves a ticker to the company
using it on the `asof` date. So the likely cause is the same as for BLL (now BALL), WLTW (WTW) and
JEC (J): a 2026 ticker change, after which the old ticker resolves to nothing today. This is a
hypothesis until checked. IP is different: the download report shows IP fully covered, yet the
panel coverage run counts no IP bar in 2017-2021, so the reused-ticker guard or a segment split may
have removed them. `scripts/missing_history_check.py` reports, for each zero-bar member, the raw
bars, the segments the guard drops (in the experiments' window and in the coverage run's window),
and, with `--fetch`, what Alpaca returns now with `asof` set to the spell's last day.

**Consequence if confirmed.** BK and MMC are large S&P 500 members for all of 2017-2021, so their
8-K events are currently not entered (no entry bar). The fix would be to download such members with
`asof` inside their spell, a data correction rather than a design change. It would raise H-E1 and
H-N2 counts slightly and needs one more power rerun before freezing. Earlier Stage 1 and Stage 2
results used the same panel; they were all null or failed, and the missing names are ordinary
large companies, so no conclusion changes (section 8).

**Check result (2026-12-18, `reports/s2_review/missing_history__20261212-8e232d919190.json`).**
The ticker-change hypothesis above is wrong for BK and MMC: Alpaca now returns all 1,259 sessions of
2017-2021 for both, with `asof` on the last member day *and* with the default `asof`. Why the
12 December download received nothing for them, with no error, is not established; the data
exists at the source and the gap is in the snapshot. Per member:

| Member | In snapshot, 2017-2021 | Alpaca now (asof = last member day / default) | Reading |
|---|---|---|---|
| BK, MMC, BLL, WLTW | 0 | 1,259 / 1,259 | missing from the download; data available |
| IP | 0 (5 bars, all Dec 2026) | 1,259 / 1,259 | truncated download; data available |
| JEC, BHGE | 0 | 739, 577 / same | missing from the download; data available |
| STI | 0 (bars from 2022 are a different company) | 738 / 0 | reused ticker: only `asof` finds SunTrust |
| AABA | 0 in spell (577 bars after it, dropped by the guard) | 0 / 0 | membership lists Altaba's later ticker; Yahoo traded as YHOO |
| WYND | 0 in spell (682 bars after it, dropped by the guard) | 0 / 0 | membership lists the later ticker; Wyndham Worldwide traded as WYN |

The reused-ticker guard behaved correctly for AABA and WYND (the bars it dropped are after the
spell, from the renamed company). Ten of the thirteen uncovered spells are therefore recoverable
from the free source, eight directly and two by asking for the old ticker. Missingness by Track C
category is small: events dropped for having no entry bar are 2.5% of H-E1 core, 1.7% of H-N2,
13% of completed acquisitions (2.01; 7 of 52) and 2.3% of departures. The 2.01 rate is the one
category where the gap is concentrated, consistent with acquisitions and renames being linked;
2.01 is not a C-1 hypothesis.

**Recommendation (classified as sample selection, material for C-1 counts only).** One targeted
patch before freezing: `scripts/patch_missing_bars.py` fetches the twelve members (the ten above
plus ANDV and APTV, which miss the months before a rename) with `asof` on the last member day,
asks for AABA as YHOO and WYND as WYN, adds only missing (symbol, session) pairs, changes no
existing row, and writes a new snapshot named `sp500_daily_v1_patch1` that records its parent.
The old snapshot and every result built on it stay as they are. Then one panel-coverage run and one
power rerun on the patched snapshot. The removal-gap failure measured on the original snapshot
stays on record whatever the patched run shows. Earlier Stage 1 and Stage 2 experiments are not
rerun: the missing names are ordinary large companies, about 1% of member-days, and those results
were null or failed by wide margins (section 8). IR stays excluded before 2020-03-02 (identity
correction); its Trane history is a backlog item.

## 10. Patched panel (Brian approved the patch, 2026-12-18 05:31Z)

**Patch 1** (`sp500_daily_v1_patch1`, snapshot `20261218-79b47991a12e`, Brian's run, commit 139bada;
`reports/s2_review/bar_patch__20261218-79b47991a12e.json`). 12,174 rows added (1,782,422 → 1,794,596),
no existing row changed. Rows returned and added per member: BK 2,610 / 2,610, MMC 2,522 / 2,522,
BLL 1,599 / 1,599, WLTW 1,515 / 1,515, JEC 991 / 991, STI 990 / 990 (asked with `asof` inside the
SunTrust spell), BHGE 577 / 577, AABA (asked as YHOO) 367 / 367, WYND (asked as WYN) 606 / 606,
ANDV 691 / 397, IP 2,752 / 0, APTV 2,278 / 0.

These are new measurements on the patched snapshot; sections 1 and 5 (original snapshot) and the
original failed removal-gap test stay as recorded.

| Measure | Original snapshot | Patch 1 | Limit |
|---|---|---|---|
| Member-days covered, whole block | 98.52% | 99.73% | ≥ 98% |
| Worst year | 97.76% (2017) | 99.45% (2017) | ≥ 97% |
| Removed spells covered | 95.08% | 99.18% | ≥ 95% |
| Removal-selection gap | 27.3 points, **fail** | 5.6 points, pass | ≤ 20 |
| Missing share of member-days, removed / other spells | 4.02% / 1.17% | 0.23% / 0.28% | |
| Uncovered spells | 13 | 4 | |

Remaining uncovered spells on patch 1: IP (no usable close in 2017-2021: the patch added nothing
because rows for those sessions already existed with an unusable close), BHGE 82% (the months
before July 2017 belong to Baker Hughes Inc, a different security, correctly absent), APTV 82% and
IR 93% (identity: before its rename APTV's ticker history is Delphi's, and IR before 2020-03-02 is
Gardner Denver).

**Patch 2** (`sp500_daily_v1_patch2`, written from the original snapshot, not on top of patch 1):
the same fetch, but a row whose close is missing, non-finite or not positive also counts as missing
and is replaced; the replaced original row is kept in the provenance dataset with
`replaced_unusable_row = true`, so the change is auditable and the original snapshot is untouched.
This recovers IP. `scripts/verify_bar_patch.py` checks, per patched member: that every original
usable row is unchanged; the provenance of every added row; the adjustment convention (the patched
rows' splits and dividends against five reference symbols fetched both ways); the price ratio at
each boundary between original and patched rows (flag above 15%); jumps above 25% inside the patched
rows; and successor-ticker continuity.

**Patch 2 result** (snapshot `20261218-9f8669cb0850`, commit daac2c7). Rows added 12,174, rows
replaced 0, so the bars equal patch 1's plus the provenance dataset; coverage is unchanged (member
days 99.73%, worst year 99.45%, removed spells covered 99.18%, removal gap 5.6 points, section 5
pass, 4 spells partly uncovered). Patch 2 did not recover IP, and the diagnosis in the patch 2 note
was wrong in its cause: IP's 2,747 rows from 2016-01-04 to 2026-12-04 all have a close that is
present but not positive. International Paper spun off DS Smith on 2026-12-07; under the
split-and-dividend adjustment that every bar in the panel uses, the vendor's history before that
date is no longer positive, and Alpaca now returns only the 5 bars from 2026-12-07 (patch 1 had
received the 2,752 unusable rows). IP is left out of the 2017-2021 panel: one issuer, never removed
from the index. Fetching it under another adjustment would mix conventions, which the patch rules
forbid. The same hazard applies to any later snapshot after a large distribution; it goes to the
backlog for the forward collector (check for non-positive adjusted closes after a spin-off).

Verification (`reports/s2_review/verify_bar_patch__20261218-9f8669cb0850.json`) passed:
1,779,675 parent rows with a usable close, none missing or changed; 12,174 new rows, each with a
provenance row and none without; one convention (all / sip / alpaca); five control symbols (AAPL,
JPM, KO, XOM, PG) identical over 1,259 sessions; no jump above 25% inside a member spell (largest
-15.7%, BK on 2020-03-16). Two seams flagged: STI on 2022-05-02 (-195% log move, a different
security reusing the ticker, outside the block and after STI's spell ended in 2019; never reached)
and WYND on 2018-06-01 (-60% log move: Wyndham Worldwide spun off Wyndham Hotels; the patched WYN
history is not adjusted for it while the original WYND rows start that day). WYND is corrected in
`configs/data/price_corrections.yaml` (zero holder return on 2018-06-01, same method as FULC); it
can only matter for windows that start in May 2018, WYND's last member weeks. The successor list
in the report pairs each removal with the index's next addition and is informational only (for
example AABA "followed" by ALGN); renames were checked by hand: BHGE to BKR, BLL to BALL, JEC to J,
BK to BNY, MMC to MRSH, all with close ratios between 0.986 and 1.015 across the change.

**Effect on C-1 counts.** Patch 1 raised H-E1 from 1,395 to 1,424 and H-N2 from 2,120 to 2,144;
events without an entry bar fell from 82 to 26 across all material agreements and from 38 to 13
across all new obligations. The patch can only add events. Earlier Stage 1 and Stage 2 experiments are not
rerun (section 9, item 5): the recovered names are ordinary large companies, about 1.2% of
member-days, and those results were null or failed by wide margins, so no conclusion can change.

The price infrastructure audit is closed (2026-12-18, after the patch 2 verification). Remaining
limitations go to the backlog: IP left out (spin-off adjustment, above); IR's Trane history before
2020-03-02 is not recovered; the 12 December download's silent zero-bar responses are not
explained; forward snapshots should flag non-positive adjusted closes after any distribution.
