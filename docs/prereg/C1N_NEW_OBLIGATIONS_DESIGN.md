# C-1n: New financial obligations (8-K items 2.03 and 2.04) — DRAFT research design

Status: **superseded on 2026-12-18 by `C1_PRIMARY_FAMILY.md`. Brian (04:02Z): H-N2 is a primary
hypothesis; H-N1 is parked for insufficient power, with no one-sided test to compensate; H-N3 is a
future exploratory direction once Track B's text tools mature; the 63-session horizon is not a
formal hypothesis. No return has been read.**
Approved as a candidate direction by Brian, 2026-12-17 15:44Z. Unseen in 2017-2021 and 2022-2026.

## 1. What the items are

- **2.03, creation of a direct financial obligation:** a new bond, term loan, drawn credit line or
  off-balance-sheet arrangement that is material to the registrant.
- **2.04, triggering events:** an event that accelerates or increases an existing obligation, such
  as a covenant default or a change-of-control put.

## 2. Mechanisms to investigate

| Mechanism | Subtype | Expected sign | Horizon on record | Source |
|---|---|---|---|---|
| Issuers time debt after good performance or before bad; issuers underperform afterwards | 2.03 | negative | years | Spiess and Affleck-Graves (1999) |
| A bank loan certifies the borrower's quality | 2.03 bank facility | positive | announcement days | James (1987) |
| Distress and refinancing risk become visible | 2.04 | negative | days to months | our hypothesis |
| Liquidity pressure: drawing a revolver signals cash need | 2.03 drawdown | negative | days to months | our hypothesis |
| Capital-structure change raises leverage risk | 2.03 large size | negative | months | our hypothesis |

References (checked): Spiess, D. K. and Affleck-Graves, J., "The long-run performance of stock
returns following debt offerings", *Journal of Financial Economics* 54(1), 1999, 45-73. James, C.,
"Some evidence on the uniqueness of bank loans", *Journal of Financial Economics* 19(2), 1987,
217-235. Lerman and Livnat (2010) for 8-K informativeness generally.

**Mismatches to state up front.** The issuance anomaly is a multi-year effect, and the gate's
horizon is 21 sessions. The certification effect predicts the opposite sign to the issuance
effect for bank loans. Without the exhibit or filing text we cannot tell a bond from a bank loan
from a drawdown, so the two 2.03 mechanisms cancel inside one sample. This is why the design below
keeps 2.04 separate and treats a 2.03 split as a prerequisite feature, not a test.

## 3. Proposed hypotheses

- **H-N1 (primary candidate):** triggering events (any 2.04) have a negative mean 21-session
  abnormal return after the first executable open. One-sided by mechanism; tested two-sided at the
  gate. Power depends on how many 2.04 events there are; if fewer than 1,129 after filters, it
  fails the written gate and becomes exploratory.
- **H-N2 (exploratory until text features exist):** direct obligations (2.03 without 2.04),
  two-sided mean. Expected to be near zero because the mechanisms conflict.
- **H-N3 (later amendment):** 2.03 split into bank facility, bond, drawdown by a text rule on the
  primary document, validated on a blind hand-labelled sample (as for 5.02) before any return.

## 4. Sample and timing

Same as C-1e section 4: S&P 500 members, 2017-2021 executable sessions, windows ending in 2021,
UTC acceptance reading, 30-minute processing delay, one event per issuer per session, no 2.02 in
the filing and no earnings 8-K known by entry (executable rule, C-0 Amendment 5; the first run used
a +/- one-day window that looked past entry). 1.01 filings co-filed with 2.03 belong here.

## 5. What the eligible-power run must show before this becomes a pre-registration

- Counts of 2.04 and 2.03-only events after all filters, and the mean MDE for each.
- The co-filing mix (how many 2.03 come with 1.01, 2.01, 5.02) and the earnings-confound share.
- The MDE under k = 1 to 4 for the C-1 family.
- Concentration: how many issuers account for half of the 2.04 events (a few distressed issuers
  repeating would cut the effective sample).

## 5a. First eligible-power run (2026-12-17, symmetric earnings rule, superseded)

Snapshot 20261216-5cad21be81a9. Filters: 2,323 family filings, 2,320 after issuer-session dedup,
2,229 after the (look-ahead) earnings exclusion, 2,186 with windows ending in 2021.

| Subtype | mean events | mean MDE | gate |
|---|---|---|---|
| All | 2,186 | 0.72% | pass |
| Triggering event 2.04 (H-N1) | 44 | 5.07% | fail (under 300 events) |
| Direct obligation 2.03 (H-N2) | 2,142 | 0.73% | pass |
| Spread 50/50, all | 2,181 | 1.44% | fail |

**What this means for the design.** H-N1, the subtype with the clearest mechanism, has 44
events in five years of S&P 500 filings and cannot pass the gate; it becomes exploratory under
the existing rule, whatever the rerun shows (the executable rule changes counts by a few events,
not by an order of magnitude). Nearly all the power sits in 2.03, where section 2 expects the
mechanisms to cancel. Before this becomes a pre-registration Brian chooses whether H-N2 (two-sided
2.03 mean) is worth a confirmatory slot on its own, or whether the family waits for the H-N3 text
split. The rerun under the executable rule replaces these numbers.

## 5b. Rerun under the executable earnings rule (2026-12-18, commit d17fab5)

2,323 family filings, 2,320 after dedup, 2,245 after the executable earnings exclusion, 2,201
with windows ending in 2021. Means: all 2,201 at 0.72%; 2.03 direct obligations 2,157 at 0.72%
(0.79% at k = 2); 2.04 triggering events 44 at 5.07% (fail). Spread 50/50, 2.03: 1.46% (fail).
These counts do not yet drop events the panel cannot price (C-0 Amendment 6).

**Family size bears on the choice in question 2.** With H-E1 and H-N2 as the only confirmatory C-1
hypotheses, the material agreements core mean stays at 0.98% on the k = 2 bound. H-N3 would add at
least two categories (k = 4: H-E1 at 1.06%, over the gate), and each category would be a fraction
of the 2,157 events. So H-N2 alone keeps both hypotheses admissible; H-N3 is better treated as an
exploratory split reported beside H-N2.

Binding rerun with the price-bar filter (C-0 Amendment 6, commit 8fc8d30): all 2,161 at 0.72%;
2.03 direct obligations 2,118 at 0.73% (0.80% at k = 2); 2.04 triggering events 43 at 5.12%
(fail); spread 50/50, 2.03 1.48% (fail). H-E1 is now at 0.99% on the k = 2 bound, so the case for
H-N2 alone is firmer.

## 6. Open design questions for Brian

1. Is a one-sided test for H-N1 acceptable given the mechanism, with the 2.8 z kept for the gate?
2. H-N1 fails the gate on counts (44 events). Should H-N3 (text split) be built now, or should
   H-N2 alone take the confirmatory slot?
3. The issuance mechanism is long-horizon; is a 63-session secondary horizon worth pre-specifying
   (it costs one more hypothesis in the family)?
