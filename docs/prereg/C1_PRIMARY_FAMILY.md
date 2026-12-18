# C-1 primary historical family: H-E1 and H-N2 — pre-registration, revision 3

Status: **final draft for Brian's approval. NOT FROZEN. No predictive return of either family has
been read.** Revision 3 (2026-12-18, after Brian's 07:23Z brief) changes only the run safeguards in
sections 10 and 11 and the freezing procedure below: exact snapshot ids, a binding C-0 report with
its SHA-256, an event-set hash, mandatory preflight checks in real mode, no parameter overrides on
the command line, and ledger attempt and outcome rows. Hypotheses, estimands, inference, thresholds
and costs are unchanged from revision 2. Revision 2 (2026-12-18) answered Brian's 05:31Z brief: direction selection (section 6),
market-response versus executable timing (section 3), missing-exit valuation (section 3), the
inference procedure and its calibration (section 5), the power table (section 4) and the run
script (section 10). Revision 1 (same day, main cf63d78) is kept in git history and on Drive as
`C1_PRIMARY_FAMILY_v1_superseded.md`. The earlier drafts `C1E_MATERIAL_AGREEMENTS.md` and
`C1N_NEW_OBLIGATIONS_DESIGN.md` stay as the record of how the design was reached.

Freezing (section 11 has the exact steps): on Brian's approval, `binding.event_set_sha256` in the
config is filled in from his latest `inputs` report, the status line becomes `Status: FROZEN <date>`,
the config hash below is filled in, and the file's SHA-256 is recorded in the ledger (a `C1-freeze`
row). `scripts/c1_primary.py real` refuses to run unless the status, the file SHA-256 given on the
command line and the config hash all agree.

config sha256: (filled in at freezing; `uv run python -c "import sys; sys.path.insert(0,'scripts'); import c1_primary as c; print(c.config_sha256(c.load_config()))"`)

The family has exactly two confirmatory hypotheses (k = 2):

- **H-E1.** Material definitive agreements (8-K item 1.01), core subset: the mean 21-session
  abnormal return after the first executable open differs from zero (two-sided).
- **H-N2.** New direct financial obligations (item 2.03 without 2.04): the same estimand.

Outside the family, and making no formal claim: H-E2 (material agreements reaction spread; forward
confirmation only, `H_E2_FORWARD_SPEC.md`), the all-events material agreements mean (descriptive),
the 63-session horizon (exploratory), H-N1 (2.04 triggering events; parked, 44 events, no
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
  the factor regression of the calendar-time portfolio (section 6) address this.

The mechanism does not predict the sign of the average agreement, so the economic basis for H-E1 is
weaker than its power. Its admission margin is narrow (section 4).

**H-N2.** A 2.03 filing reports a new bond, loan, drawn facility or off-balance-sheet arrangement.
The mechanisms on record point both ways: bank loans certify the borrower (James 1987, positive,
announcement days); debt issuers underperform afterwards (Spiess and Affleck-Graves 1999,
negative, years); liquidity pressure and leverage risk (negative). Without the filing text we
cannot separate expansion, acquisition financing, refinancing and distress (H-N3 keeps that
distinction for later), so the expected mean is near zero and the test is two-sided. A TOST pass
("no effect larger than 0.5% over 21 sessions") would be an informative result.

References: Lerman, A. and Livnat, J., *Review of Accounting Studies* 15(4), 2010. Hirshleifer, D.
and Teoh, S. H., *Journal of Accounting and Economics* 36, 2003. DellaVigna, S. and Pollet, J. M.,
*Journal of Finance* 64(2), 2009. James, C., *Journal of Financial Economics* 19(2), 1987. Spiess,
D. K. and Affleck-Graves, J., *Journal of Financial Economics* 54(1), 1999. Loughran, T. and Vijh,
A. M., *Journal of Finance* 52(5), 1997. Cameron, A. C., Gelbach, J. B. and Miller, D. L.,
*Journal of Business and Economic Statistics* 29(2), 2011.

## 2. Events, exclusions, membership and identity

- **Source.** Original 8-K filings (no 8-K/A) of S&P 500 members from EDGAR submissions, item codes
  as filed. Snapshots: filings `20261216-5cad21be81a9`; bars `sp500_daily_v1_patch2`, snapshot
  `20261218-9f8669cb0850` (benchmarks `20261217-ff24f0bcbaf4`). The patch snapshots add rows only where the original snapshot had no
  usable close; no existing observation is changed (`scripts/patch_missing_bars.py`, provenance of
  every added row in the snapshot's `bar_patch_provenance` dataset,
  `reports/s2_review/verify_bar_patch__<id>.json`).
- **H-E1 core.** Item 1.01, with no co-filed 2.03 (financing, belongs to H-N2), 2.01 (completed
  acquisition), 5.02 (compensation) or 2.02 (earnings).
- **H-N2.** Item 2.03 without 2.04 and without 2.02. A 1.01 co-filed with 2.03 is an H-N2 event.
- **Earnings exclusion (executable, C-0 Amendment 5).** An event is not entered if an earnings 8-K
  (2.02) of the same issuer was accepted no earlier than one day before the event's acceptance and
  is itself tradable by the entry session (its own first executable open, with the same 30-minute
  delay, is on or before the entry open; `eightk.earnings_known_at_entry`). A later earnings
  release never changes an earlier entry; the symmetric window is an ex-post attribution
  diagnostic only.
- **Deduplication.** One event per issuer per entry session.
- **Membership and identity.** Point-in-time S&P 500 spells (fja05680, cross-checked); the event's
  symbol is the member symbol whose spell covers the filing date and has a bar on the entry
  session. The CIK links filings to symbols; the reused-ticker guard drops bar segments that do
  not overlap the spell; IR bars before 2020-03-02 belong to Gardner Denver, not the member
  Ingersoll-Rand plc, and are treated as absent. Price availability is not identity: a symbol with
  bars can still be the wrong company (IR), so identity is checked by spell, CIK and successor, not
  by the presence of prices.
- **Window.** Entry in 2017-2021 and scheduled exit on or before the last 2021 session. The run
  script cuts every price after 2021-12-31 before any return is computed and refuses a panel that
  reaches past it.

## 3. Timing, entry, holding and exit

One timeline (`src/pts/data/edgar.py::event_timeline`) is used by the C-0 counts, this run and the
H-E2 forward collector. For each filing:

| Field | Definition (New York time, XNYS calendar, early closes included) |
|---|---|
| `announcement_timestamp` | EDGAR acceptance time, read as UTC (matches filing dates for 99.6%) |
| `first_market_response_session` | the session whose close is the first close strictly after acceptance |
| `first_executable_open` | the first 09:30 open at least 30 minutes after acceptance |
| `signal_available_timestamp` | acceptance + 30 minutes (mean estimand) |
| `portfolio_entry_session` | the session of `first_executable_open` |
| `portfolio_exit_session` | entry session + 20 (21 sessions held, open to close) |

The reaction-window fields (`reaction_window_start/end`) are used only by H-E2 and are defined in
`H_E2_FORWARD_SPEC.md`. For this family the decision uses nothing after
`signal_available_timestamp`. Regression tests (`tests/test_event_timeline.py`) cover pre-market,
just before the open, intraday, just before the close, after hours, Friday and weekend, exchange
holidays, early closes and both daylight-saving transitions, and
`tests/test_c0_eligible_power.py` shows the shared timeline gives the same sessions as the earlier
count code for those cases (so the counts in section 4 do not change).

- **Entry eligibility (ex ante, C-0 Amendment 7).** The event is entered if a real bar exists on the
  entry session. Nothing after the entry open is used. A regression test shows that deleting a
  future exit bar cannot change an entry decision.
- **Holding.** Each event is a long position in the stock hedged by an equal notional short in SPY,
  from the entry open to the exit close. The direction of the calendar-time portfolio is set in
  section 6.
- **Exit, by class.** No entered position is ever removed because its exit price is missing.

| Situation | Class | Valuation |
|---|---|---|
| Normal | `exit_bar` | close on the exit session |
| Ticker or security identity change (same CIK) | `ticker_change_followed` | last close of the entry symbol times the successor's return from the change to the exit session |
| Trading suspension or data gap | `late_exit_gap` | first close within 10 sessions after the exit session (SPY at the same session) |
| Cash acquisition | `stopped_trading`, acquisition-like | last close, delisting return 0, proceeds earn SPY (abnormal 0) to the exit session |
| Stock-for-stock merger | `stopped_trading`, acquisition-like | as cash acquisition (valuation approximation, below) |
| Delisting for distress, or unclassified | `stopped_trading` | last close times (1 + delisting return): distress -55%, unclassified -30% (`src/pts/data/delisting.py`, primary scenario) |

- **Stock-for-stock valuation is an approximation.** Revision 1 said the error had mean zero under
  the null. That is not justified: given that a merger happened, the target holder's remaining
  return is the acquirer's abnormal return over the rest of the window, and acquirers in
  stock-financed deals have on average underperformed after the deal (Loughran and Vijh 1997), so
  the error need not have mean zero conditional on the merger. The rule is kept because the panel
  has no link from target to acquirer shares and the events are few. Its effect is bounded and
  reported: with k events valued this way among n, an error of x per event moves the mean by at
  most k·x/n. Sensitivity (section 7(f, g)):
  without stopped events, with delisting returns of none, severe and -30% for all classes, and with
  the cash price from the S2-0 SEC resolution where one is known and describes the same ending
  (its last session within 5 calendar days of the panel's; a later deal of a renamed or reused
  ticker is not used). Patch 2 counts, for the whole families that contain the two hypotheses (so
  upper bounds for each): material agreements 8 stopped (all in a spell that ended inside the
  window) and 2 ticker changes among 3,428 entered events; new obligations 1 stopped and 1 ticker
  change among 2,188. Even if all 10 fell in H-E1, a 30% valuation error each would move its mean
  by at most 0.21% (10 × 30% / 1,424); for H-N2 at most 0.03%. The run reports the exact counts
  per hypothesis.
- **Price corrections** (`configs/data/price_corrections.yaml`, verified entries only): WOLF and
  FULC as before, and WYND before 2018-06-01, where the patched pre-spin-off WYN history meets the
  original WYND rows (Wyndham Hotels spin-off): the seam is set to a zero holder return. The run
  records the corrections applied.
- **Overlapping events** of the same issuer are kept as separate events (each entry decision is
  made without knowing the next); robustness 7(e) keeps only the first event in any 21-session span.

## 4. Sample, overlap and power

Planning rule (unchanged): written-rule MDE = 0.336 / √n (z 2.8, sigma 8%, allowance 1.5); gate
1.0%; with k = 2 the Bonferroni planning bound multiplies the MDE by 1.100, so 1.0% needs n ≥ 1,366.

| Hypothesis | Amendment 5 | Amendment 6 (superseded, look-ahead) | Amendment 7 | Patch 1 | Patch 2 (binding) |
|---|---|---|---|---|---|
| H-E1 core mean | 1,431 / 0.89% (0.98%) | 1,389 / 0.90% (0.99%) | 1,395 / 0.90% (0.99%) | 1,424 / 0.89% (0.98%) | 1,424 / 0.89% (0.98%) |
| H-N2 2.03 mean | 2,157 / 0.72% (0.79%) | 2,118 / 0.73% (0.80%) | 2,120 / 0.73% (0.80%) | 2,144 / 0.73% (0.80%) | 2,144 / 0.73% (0.80%) |

Patch 2 replaced no row (see section 9 on IP), so its counts equal patch 1's and are binding:
both hypotheses are admitted; H-E1's margin over 1,366 is 58 events. The `inputs` check on the
Mac (commit daac2c7, clean tree) built the same 1,424 and 2,144 events, every one with an entry
open, 427 and 447 issuers, entries 2017-01-03 to 2021-12-02. It is still not comfortably powered (table below).

**Overlap (patch 1 = patch 2, before any return is read).** Shared filings 0 (core H-E1 excludes co-filed
2.03 by definition); shared issuer-sessions 2 (different filings, kept in both); 353 issuers in
both; 360 of 1,424 H-E1 events (25%) have a same-issuer H-N2 event whose window overlaps; all 60
months contain both; correlation of monthly event counts 0.48. The two statistics are positively
dependent through shared issuers and shared months; section 5 keeps both.

**Analytical power (planning; normal approximation, Bonferroni over two as a conservative
stand-in for max-t, binding patch 2 counts; `scripts/c1_primary.py plan` recomputes it on the binding
counts).** Power to reject zero at family level 5% for each true mean, and in brackets the chance
that the simultaneous interval lies wholly beyond ±0.5% (statistical evidence that the effect
exceeds the economic margin):

| True effect | H-E1, planning sigma (8% × 1.5) | H-E1, sigma 8% | H-N2, planning sigma | H-N2, sigma 8% |
|---|---|---|---|---|
| 0.25% | 7% (0%) | 14% (0%) | 10% (0%) | 21% (0%) |
| 0.50% | 25% (1%) | 55% (1%) | 38% (1%) | 74% (1%) |
| 0.75% | 55% (7%) | 90% (14%) | 74% (10%) | 98% (21%) |
| 1.00% | 82% (25%) | 99% (55%) | 95% (38%) | 100% (74%) |
| TOST pass if the true effect is 0 | 0% | 52% | 22% | 79% |

Reading of the table. The 1.0% admission MDE and the 0.5% economic margin do different jobs: the
first says the test can detect a 1% effect most of the time; it does not give power to show that
an effect exceeds 0.5% (about 25% at a true 1.0% for H-E1 under planning sigma). A null H-E1 is
more likely to end "inconclusive" than "reject": under planning sigma TOST almost never passes.
These are planning numbers; the realized standard errors are reported after the run and change
nothing.

## 5. Abnormal return, inference and multiple testing

- **Abnormal return (primary).** Stock return from entry open to exit-class valuation minus the SPY
  return over the same interval (split- and dividend-adjusted bars), per section 3.
- **Event statistic.** Equal-weighted mean abnormal return per hypothesis.
- **Procedure A, joint studentized block bootstrap (primary).** Calendar months 2017-2021 are
  resampled in circular blocks of 3 months, 10,000 draws, seed 20261218; each draw takes every
  event of both hypotheses in the drawn months, so shared months and same-issuer events in the same
  month move together and the cross-correlation is kept. Each draw is studentized with the
  month-clustered standard error of that draw and centred at the sample mean,
  t* = (m* − m) / se*, which imposes the joint null on the resampling distribution. The max-t
  critical value is the 95th percentile of max(|t*_E1|, |t*_N2|); max-t adjusted p-values,
  marginal p-values and Holm (secondary check) are reported, with 95% simultaneous intervals
  (m ± c·se) and marginal 95% studentized intervals.
- **Procedure B, two-way clustered max-t (co-requirement).** The 2 × 2 covariance of the two means
  with issuer and month two-way clustering (Cameron, Gelbach and Miller 2011:
  V_issuer + V_month − V_issuer×month, scores of both hypotheses stacked, so shared issuers and
  shared months enter the covariance); the critical value comes from the bivariate normal with
  that correlation.
- **Why both, and why this departs from a pure bootstrap.** Brian asked whether calendar blocks
  preserve persistent issuer effects. They do not: blocks resample months, so an issuer's events
  in distant months are drawn independently. Simulation on the real sample sizes (300 runs each,
  `tests/test_c1_event.py` reproduces the pattern) gave these family-wise error rates at a true
  zero: with month shocks only, procedure A 4.7–5.3% (correct); with a persistent issuer effect of
  sd 2% across 350 issuers, A 9.7% versus B 6.7%; with sd 3% across 150 issuers, A 29.3% versus B
  5.7%. Studentizing the draws with two-way errors instead was tried and rejected: duplicated
  months merge issuer clusters, se* is inflated and the error rate was 20–25%. The registered rule
  therefore requires both: **an effect is established only if procedures A and B both give an
  adjusted p < 0.05 with the same sign.** Under the three scenarios above the rule's error rate was
  4.5%, 5.0% and 6.0% (200 runs each), and with a true H-E1 effect of 1.0% its power was 97%
  against 97.5% for A alone (sigma 8%, no allowance).
- **When the two disagree.** If only one rejects, the result is recorded as "not established,
  procedures disagree", reported with both sets of numbers and the issuer-to-month standard-error
  ratio, and is not rerun with other settings. If both reject with opposite signs (not expected),
  the same.
- **Confidence intervals.** Simultaneous 95% intervals from both procedures and marginal 95%
  intervals from A are reported; the decision uses the rule above.
- **Equivalence (TOST).** Margin ±0.5% over 21 sessions at 5% per side. Equivalence holds only if
  both the studentized 90% interval of A and the two-way 90% interval of B lie inside ±0.5%.
- **Implementation.** `src/pts/methods/c1_event.py` (`joint_maxt`, `two_way_maxt`, `decide`).
  `src/pts/methods/selection_mc.py`, named in revision 1, is only the Monte Carlo calibration
  module and is not the inference on real data.

## 6. Evidence levels and the trading direction

**Direction selection.** Revision 1 set the portfolio direction to the sign of the estimated
mean. Brian's concern is correct: with direction = sign(m), the selected gross return is
sign(m)·m = |m|, which is positive even when the true mean is zero, so a portfolio built that way
on the same sample is not evidence of profitability. Resolution:

- The primary tests stay two-sided on the mean; no direction is chosen to test them. A two-sided
  rejection does license a conclusion about the sign of the mean (the chance of a rejection with
  the wrong sign is at most α/2), so "the mean is positive (negative)" is a level 1 statement.
- Two predetermined portfolio conventions are both reported, with costs: `long_event` (long the
  stock, short SPY) and `short_event` (short the stock, long SPY). Neither is presented as better
  because it did better.
- The direction matching the estimated sign is reported once more, labelled "in-sample economic
  feasibility diagnostic (direction chosen on the same data)", with
  `independent_evidence_of_profitability: false` in the output.
- If a hypothesis continues to a forward specification, its direction is frozen in that
  specification before activation and is not changed afterwards.
- Claims of independently demonstrated executable profitability come only from the forward record
  or another genuinely out-of-sample evaluation.
- Optional exploratory diagnostic, described and not implemented unless Brian asks: a causal
  walk-forward rule that, for positions entered in month t, takes the sign of the mean abnormal
  return of events whose exits were observed before month t (expanding window, zero position until
  12 months of exits exist). It would show whether a direction learned only from the past would
  have held up inside 2017-2021. It adds no formal claim.

**Three levels.**

| Level | What must hold | What it means |
|---|---|---|
| 1. Statistical event effect | the section 5 rule (A and B, adjusted p < 0.05, same sign) | the mean abnormal return is not zero, and its sign |
| 2. Economic magnitude and historical feasibility | level 1 and the point estimate is at least 0.5% in absolute value; reported in two grades: (2a) point estimate only, (2b) the simultaneous intervals of A and B lie wholly beyond ±0.5% | 2a: large enough to matter on the estimate; 2b: statistical evidence that the true effect exceeds the margin. Historical feasibility: the predetermined portfolios net of costs (below) |
| 3. Independently demonstrated executable profitability | a pre-registered prospective (forward) or other out-of-sample record | never awarded by this run |

A point estimate above 0.5% is not evidence that the true effect exceeds 0.5% (that is 2b, and
section 4 shows its power is low). A significant two-sided event effect does not establish level 3.

**Calendar-time portfolio (historical feasibility).** Each event gets the same notional at entry,
hedged with SPY of equal notional (ETF-hedged research only, Stage 2 rule); daily returns are
averaged over open positions; a stopped position books its delisting return on its last close
and earns zero after it. Costs: 3 bps half spread per side on the stock plus square-root impact
(0.1 × daily volatility × √(25,000 / average daily dollar volume, 20 sessions before entry)), 1 bp
per side on SPY, borrow 0.3% a year on the short stock leg (short_event only). Reported for both
conventions: gross and net monthly means with Newey-West t (lag 3), whether the net t is at least
2, the break-even stock cost per side, one-way annual turnover, maximum drawdown, and stresses at a
flat 10 and 25 bps per side; factor sensitivity of the long convention's daily gross return to
the Fama-French five factors plus momentum, and its SPY beta.

## 7. Robustness (pre-specified; reported, never used to change the primary result)

(a) Excluding March and April 2020. (b) Abnormal returns winsorized at the 1st and 99th
percentiles. (c) Market-model abnormal return with beta from 252 sessions ending 30 sessions before
entry. (d) Median abnormal return and sign test. (e) Only the first event per issuer in any
21-session span. (f) Only events with `exit_bar`, and separately without `stopped_trading` events
(as sensitivity only; no entered position is dropped from the primary result). (g) Delisting
scenarios none, severe, uniform -30% and SEC cash price where known. (h) Year by year. (i)
Late-exit rule off (late-exit events valued at the last close before the gap). Dependence
diagnostics: issuers in both hypotheses, correlation of the two means under procedure B,
issuer-to-month standard-error ratios, bootstrap t* spread.

Exploratory, labelled so: the 63-session horizon; the all-events material agreements mean
(descriptive); the symmetric earnings exclusion (attribution diagnostic).

## 8. Outcomes and what each leads to

Per hypothesis (`decide` in `c1_event.py` writes the outcome and level into the output):

- **Continue:** level 2 (2a or 2b). Draft a forward specification, with its direction frozen,
  before activation, for prospective confirmation.
- **Reject (no meaningful effect):** TOST passes under both procedures. Record as a negative result.
- **Effect detected, below the economic margin:** level 1 with |estimate| < 0.5%. Recorded; no
  forward specification.
- **Inconclusive:** none of the above, including "procedures disagree". Recorded as inconclusive;
  no rerun with changed settings.

## 9. Data-quality caveat (Brian, 2026-12-18)

2017-2021 failed the removal-selection gap test on the original snapshot (27.3 points against a
20-point limit). That result stays on record and the threshold is unchanged. After the targeted
patch the same test measured 5.6 points (patch 1, a new measurement, not a rewrite of the
original); member-day coverage 99.73%, worst year 99.45%, removed spells covered 99.18%, missing
share 0.23% for removed and 0.28% for other spells; patch 2 measured the same. Four spells stay
partly uncovered: IP (none of its 2017-2021 bars has a usable close: International Paper spun off
DS Smith on 2026-12-07 and the vendor's dividend-adjusted history before that date is not
positive; Alpaca now returns only the 5 bars after it, so neither patch could add IP; it is left
out, one issuer that was not removed, recorded as a limitation); BHGE before July 2017 (Baker
Hughes Inc, correct); APTV and IR partly (identity, by design). The patch verification
(`verify_bar_patch__20261218-9f8669cb0850.json`) passed: every usable parent row present and
unchanged, every new row with provenance, one adjustment convention, five control symbols
identical, no jump above 25% inside a spell; two seams flagged, STI in 2022 (outside the block and
after its spell) and WYND on 2018-06-01 (spin-off, corrected as in section 3). Mergers and acquisitions may relate directly to material agreements and
to financing, so remaining selection bias is not shown to be negligible; forward-only confirmation
stays the route to any executable claim.

## 10. Run script and commands

`scripts/c1_primary.py` with `configs/experiments/c1_primary.yaml` (seed 20261218, 10,000 draws,
3-month blocks). Modes:

- `plan`: counts, overlap and the power table from the binding C-0 report. No prices.
- `synthetic`: the full pipeline on a generated panel with planted effects. No market data.
  `--draws`, `--seed`, `--config` and `--out` are allowed here only.
- `inputs`: builds the real events and price panel and runs the same preflight as real mode (list
  below), then stops. Computes no abnormal return, mean or test. Exits non-zero on any problem. Its
  report carries the event-set hash that is bound into the config at freezing.
- `real --prereg-sha256 <sha>`: the pre-registered run.

Binding inputs (all in the config, so all inside the config hash):

- snapshots by exact id: filings 20261216-5cad21be81a9, prices 20261218-9f8669cb0850 (patch 2),
  benchmarks 20261217-ff24f0bcbaf4. A `latest` alias is refused in real mode. Each loaded manifest
  must carry the configured id, and the id must match the manifest's content hashes (a snapshot id
  ends in the hash of its datasets' content hashes; `load_snapshot` checks each dataset against its
  hash, so the id pins the data);
- the C-0 report `reports/c0/eligible_power__20261216-5cad21be81a9.json`, SHA-256 f09aac92…7954,
  named in the config (never the newest file on disk); its embedded facts snapshot, price panel and
  counts (H-E1 1,424, H-N2 2,144) must agree with the config;
- `configs/data/price_corrections.yaml` (SHA-256 6f7fc6ce…fc77), with WYND the one verified
  correction that must be applied; the S2-0 SEC resolution used by one sensitivity scenario (SHA-256
  b4a9d155…fd10);
- the event-set hash: SHA-256 over the sorted (hypothesis, accession, CIK, entry symbol, successor
  symbols, entry date) rows, so two event sets with the same counts cannot pass as one. The 8-K
  filings come from the cached SEC submissions rather than a snapshot; this hash is what pins them.

Real mode refuses, before any return is computed, unless all of these hold:

1. no `--draws`, `--seed`, `--config` or `--out` on the command line (even a value equal to the
   config's); draws, seed, blocks, alpha, margins, costs and the output path come from the frozen
   config only, and the report records the effective parameters;
2. the git tree is a clean commit (ledger and reports excepted, as in `pts.ledger`);
3. this file says FROZEN, its SHA-256 equals `--prereg-sha256`, and the config hash above matches;
4. every snapshot is an exact id and every binding hash is filled in;
5. the binding C-0 report is present, unmodified and consistent;
6. the ledger holds no completed C-1 attempt, and no unfinished one unless the command names it with
   `--repeat-after-failed-attempt <trial id>` (the repeat is recorded);
7. no result file exists at the output path (a result is never overwritten);
8. the preflight passes: counts equal the frozen C-0 counts; the event-set hash equals the bound
   one; every event has a finite positive entry open; entries lie in 2017-2021; no price or SPY bar
   after 2021-12-31; SPY open and close exist on every session from the first entry to the end;
   the loaded snapshots match; the corrections file and SEC resolution match their hashes; the
   required corrections were applied. Exit prices are not checked: under Amendment 7 a missing exit
   is valued by the registered outcome rules, never a reason to drop an entered event.

Ledger: when the preflight passes, one attempt row (`hypothesis: C1`, status `started`, with the
pre-registration, config and event-set hashes, snapshots, git commit and the report path) is
appended before the first return is computed. After the run one outcome row (`C1-outcome`) is
appended: `completed` with the report's SHA-256 and the decision, or `failed` with the error. Only
attempt rows count as C-1 trials, so a crash after returns were read still counts as a look.

Output schema (`reports/c1/c1_primary__<prices snapshot>__<prereg sha12>.json`, written once with
exclusive create): attempt trial id, pre-registration and config hashes, git commit, the binding
block, snapshot identities with dataset hashes, artifact hashes, the preflight result, effective
parameters; events per hypothesis; per-hypothesis mean, median, share positive, sign test, two-way
t; inference (procedure A in full, procedure B, issuer / month / two-way clustered t, decision with
outcome and evidence level); portfolio (both conventions, cost stresses, the labelled
direction-selected diagnostic, factor sensitivity, SPY beta); robustness (a)–(i); missing-exit
sensitivity (exit classes, events valued by approximation, bounds); dependence diagnostics.

## 11. Before freezing

1. Done: patch 2 rerun (coverage, verification, counts, overlap), numbers in sections 2, 4, 9.
2. Done: `scripts/c1_primary.py inputs` on the Mac after the WYND correction (main 00687e5): counts
   match C-0, all entries have an open.
3. To do on the Mac (no returns): one `inputs` run with the revision 3 code, to record the
   preflight and the event-set hash, and one `synthetic` run to record the output schema.
4. Brian's approval of this document and `H_E2_FORWARD_SPEC.md`.
5. Freeze (one commit, by Claude, only after 4): copy `event_set_sha256` from
   `reports/c1/inputs__20261218-9f8669cb0850.json` into the config; set this file's status to
   `FROZEN <date>` and fill in the config hash; mark the H-E2 spec frozen; append a `C1-freeze`
   ledger row with both files' SHA-256 and the config hash; push. The real command is then given
   with this file's SHA-256 written out.
