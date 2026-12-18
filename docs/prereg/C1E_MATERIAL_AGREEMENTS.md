# C-1e: Material definitive agreements (8-K item 1.01) — DRAFT pre-registration

Status: **superseded on 2026-12-18 by `C1_PRIMARY_FAMILY.md` (H-E1) and `H_E2_FORWARD_SPEC.md`
(H-E2). Kept as the record of how the design was reached. No return has been read for this family.**
Written 2026-12-17 under C-0 Amendment 4; updated 2026-12-18 with Brian's estimand decision
and the executable earnings exclusion (C-0 Amendment 5). Stage 1 H-4 used only item 2.02 and Form 4, so
material agreements are unseen in both 2017-2021 and 2022-2026 (period registry).

## 1. Question

Within S&P 500 members, 2017-2021, does the 21-session abnormal return after a material
definitive agreement disclosed on an 8-K differ from zero (mean estimand), or continue in the
direction of the first reaction (spread estimand)?

## 2. Economic mechanism

Item 1.01 requires a 4-business-day 8-K for any material definitive agreement outside the ordinary
course of business: customer and supply contracts, licences, credit agreements, merger agreements,
joint ventures. Two mechanisms are on record, neither specific to 1.01:

- **The disclosures carry information.** Lerman and Livnat (2010) find that the 8-K items added in
  2004 are followed by abnormal trading volume and return volatility, so the market treats them as
  news. (Lerman, A. and Livnat, J., "The new Form 8-K disclosures", *Review of Accounting Studies*
  15(4), 2010, doi 10.1007/s11142-009-9114-7.)
- **Limited attention can slow the price response.** Hirshleifer and Teoh (2003) model how
  investors with limited attention underweight information that is less salient; DellaVigna and
  Pollet (2009) find a smaller immediate response and more drift for earnings announced on
  Fridays. (Hirshleifer, D. and Teoh, S. H., "Limited attention, information disclosure, and
  financial reporting", *Journal of Accounting and Economics* 36(1-3), 2003, 337-386. DellaVigna, S.
  and Pollet, J. M., "Investor inattention and Friday earnings announcements", *Journal of
  Finance* 64(2), 2009, 709-749.)

If 1.01 disclosures are informative but less salient than earnings, the price response may be
incomplete, which predicts **continuation of the first reaction** (spread estimand). The mechanism
does **not** predict the sign of the average agreement, so the mean estimand is two-sided and has
a weaker economic basis. Neither paper tests 1.01 continuation; this is our extrapolation.

## 3. Informative versus routine agreements

Fixed before any return is read (C-0 Amendment 4; first match wins):

| Subtype | Rule | Treatment |
|---|---|---|
| Financing | 1.01 co-filed with 2.03 | moved to C-1n new obligations |
| Completed acquisition | 1.01 co-filed with 2.01 | excluded (its own family, different mechanism) |
| Routine compensation | 1.01 co-filed with 5.02 | excluded (employment and pay agreements) |
| Core | everything else | **primary sample** |

Excluded from all subtypes: 8-K/A, filings with item 2.02, and filings with an earnings 8-K from
the same issuer within one calendar day.

A finer split by exhibit (EX-2.1 merger agreement, EX-10 contracts, EX-4 instruments) needs the
filing index, which our free fetcher does not yet read. It is deferred and, if added, is a new
amendment written before returns are read.

## 4. Sample and timing

- Universe: S&P 500 members on the filing date (point-in-time membership, Stage 1 audit).
- Window: events whose first executable session falls in 2017-2021 and whose 21-session holding
  window ends on or before the last 2021 session.
- Acceptance time read as UTC (matches EDGAR filing dates); first executable session is the first
  09:30 open at least 30 minutes after acceptance.
- Spread estimand: the reaction runs from the close before the first tradable session to the close
  one session after it; entry at the next open.
- One event per issuer per executable session.

## 5. Estimands and admission power

Power uses the written rule (z = 2.8, sigma 8%, allowance 1.5). These are **analytic, before
filters**; the binding numbers come from `scripts/c0_eligible_power.py` on Brian's Mac.

| Estimand | Events needed to pass 1.0% | Family 2017-2021 before filters (3,705) |
|---|---|---|
| One-sample mean (two-sided) | 1,129 | MDE 0.55% |
| Reaction spread, 50/50 signs | 4,516 | MDE 1.10% (fails) |
| Reaction spread, 70/30 signs | larger | fails |

**Consequence:** the estimand the mechanism points to (continuation spread) cannot pass the gate
on eligible data, whatever the subset. Only the mean can. Options for Brian, to choose before any
return is read:

- **A.** Pre-register the core-subset mean (two-sided) as the confirmatory test, and report the
  spread as exploratory with its power stated. Weaker mechanism, adequate power.
- **B.** Treat 1.01 as exploratory only, and run nothing confirmatory on it.
- **C.** Pre-register the spread for the forward record only, where power grows with time.

My recommendation is A with C: the mean on eligible history (confirmatory if the final sample
passes), the spread only as exploratory history plus a frozen forward record.

### 5a. Decision (Brian, 2026-12-17 23:54Z): A and C together

Subject to the final eligible-sample power and the Alpaca panel coverage check:

1. **H-E1 (historical, confirmatory if it passes):** the mean 21-session abnormal return,
   entered at the first executable open. Option A as drafted names the core subset (no co-filed
   2.03, 2.01 or 5.02); the all-events mean is reported beside it as a secondary row. It is
   admitted only if it still passes the 1.0% MDE after every executable filter, including the
   corrected earnings exclusion.
2. **H-E2 (forward only):** the reaction-continuation spread is a separate hypothesis. Its
   specification (section 5b) is frozen in the forward registry before any historical return of
   this family is read, and it is confirmed only on the forward record from its activation date.
   Any historical spread analysis is exploratory, is labelled so, and may not change the frozen
   specification.
3. The two answer different questions (does the disclosure carry a drift on average; does the
   first reaction under-react). A failure of one does not reject the other.
4. Historical admission of H-E1 means eligibility for a pre-registered historical experiment. It
   is not prospective confirmation; the forward-only confirmation policy still applies.

First final-sample run (snapshot 20261216-5cad21be81a9), **superseded** because its earnings
exclusion looked one day past entry (C-0 Amendment 5); kept as the record:

| Estimand | events | MDE | gate |
|---|---|---|---|
| Mean, all | 3,413 | 0.58% | pass |
| Mean, core subset | 1,406 | 0.90% | pass |
| Mean, financing (co-filed 2.03) | 1,863 | 0.78% | pass (belongs to new obligations) |
| Spread 50/50, all | 3,406 | 1.15% | fail |
| Spread 50/50, core | 1,405 | 1.79% | fail |

Rerun under the executable rule (2026-12-18, commit d17fab5):

| Estimand | events | MDE | MDE at k = 2 / 3 | gate |
|---|---|---|---|---|
| Mean, core subset (H-E1) | 1,431 | 0.89% | 0.98% / 1.03% | pass |
| Mean, all (secondary, descriptive) | 3,454 | 0.57% | 0.63% / 0.66% | pass |
| Spread 50/50, core (H-E2) | 1,401 | 1.80% | | fail as a historical gate; forward only |

H-E1 passes at z = 2.8. Two conditions remain before the pre-registration is frozen: the rerun with
the price-bar filter (C-0 Amendment 6), expected about 1.5% fewer events, must still pass; and the
C-1 family must stay at two confirmatory hypotheses (H-E1 and the new obligations mean), because
at k = 3 the bound is 1.03%. The all-events mean is therefore proposed as a descriptive row outside
the confirmatory family.

Binding rerun with the price-bar filter (C-0 Amendment 6; Brian, 2026-12-18 03:57Z, commit 8fc8d30):

| Estimand | events | MDE | MDE at k = 2 | gate |
|---|---|---|---|---|
| Mean, core subset (H-E1) | 1,389 | 0.90% | 0.99% | pass at k = 1 and k = 2 |
| Mean, all (secondary, descriptive) | 3,362 | 0.58% | 0.64% | pass |
| Spread 50/50, core (H-E2) | 1,359 | 1.82% | | fail as a historical gate; forward only |

The filter dropped 42 core events (2.9%). H-E1 passes the 1.0% gate with k = 2 by 0.01 points, so
the margin is thin: any further confirmatory hypothesis in the C-1 family, or any further filter
that removes about 30 more core events, would take it over. The count is now final for the
pre-registration unless the BK, IP or MMC check restores events.

### 5b. H-E2 forward specification (draft, to freeze before any historical return is read)

- Event: original 8-K with item 1.01 from an S&P 500 member on the acceptance date, core subset
  (no co-filed 2.03, 2.01, 5.02, 2.02), one event per issuer per session; no earnings 8-K known by
  entry under the executable rule.
- Reaction: return from the close before the first tradable session to the close one session
  after it, net of the S&P 500 total return over the same sessions.
- Signal: long if the reaction is positive, short if negative; zero reactions skipped.
- Entry: the open two sessions after the first tradable session; hold 21 sessions; equal weight
  within the long and short legs; exit at the close of session 21.
- Costs: the Stage 2 cost model in force on the activation date, applied on entry and exit.
- Outcome: the spread (long leg minus short leg), per event month.
- Activation: the first session after the specification is registered; first scheduled look not
  before 36 months of forward events; no change to the specification after activation (a change
  is a new version with its own record).

## 6. Test and benchmark (for when frozen)

- Abnormal return: return minus the S&P 500 total return over the same sessions.
- Inference: block bootstrap over event months, issuer-clustered; Newey-West as a check.
- Economic margin for equivalence (TOST): plus or minus 0.5% over 21 sessions, so a null can be
  called "no effect larger than 0.5%" only if TOST passes; otherwise inconclusive.
- Multiple testing: one hypothesis in the C-1 confirmatory family; family-wise control by max-t
  across all admitted C-1 hypotheses (k stated when the family is fixed).

## 7. Still needed before freezing

1. ~~Brian's choice of A, B or C.~~ Decided: A and C (section 5a).
2. ~~The eligible-power rerun under the executable earnings rule (C-0 Amendment 5).~~ Done:
   1,431 events, 0.89%. ~~The rerun with the price-bar filter (Amendment 6).~~ Done: 1,389 events,
   0.90% (0.99% at k = 2).
3. The Alpaca panel coverage decision for 2017-2021 (removal-gap test failed at 27.3 points).
4. The C-1 family size k, once new obligations has a design.
5. Brian's review of this pre-registration and of the H-E2 forward specification; then the
   forward registry entry.
