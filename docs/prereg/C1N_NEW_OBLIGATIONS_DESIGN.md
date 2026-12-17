# C-1n: New financial obligations (8-K items 2.03 and 2.04) — DRAFT research design

Status: **proposed design for Brian's review. Not a pre-registration. No return has been read.**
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
the filing and no earnings 8-K within one day. 1.01 filings co-filed with 2.03 belong here.

## 5. What the eligible-power run must show before this becomes a pre-registration

- Counts of 2.04 and 2.03-only events after all filters, and the mean MDE for each.
- The co-filing mix (how many 2.03 come with 1.01, 2.01, 5.02) and the earnings-confound share.
- The MDE under k = 1 to 4 for the C-1 family.
- Concentration: how many issuers account for half of the 2.04 events (a few distressed issuers
  repeating would cut the effective sample).

## 6. Open design questions for Brian

1. Is a one-sided test for H-N1 acceptable given the mechanism, with the 2.8 z kept for the gate?
2. Should H-N3 (text split) be built now, or only if H-N1 fails the gate?
3. The issuance mechanism is long-horizon; is a 63-session secondary horizon worth pre-specifying
   (it costs one more hypothesis in the family)?
