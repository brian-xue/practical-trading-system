# 02 Independent methodology audit of E7-1 and E7-2

2027-01-01. Scope: the designs in doc 12 (revision 5) and the data rules in doc 07 §7. Numbers come
from `results/e71_audit_sims.json`, produced by `scripts/p7_e71_audit.py` [C]. Every simulation uses
assumed inputs [A], stated beside each result. **Nothing in docs 07 or 12 has been changed.** The
fixes below are proposals.

Base case unless stated: ordinary daily move 2%, earnings jump SD 6% (3% for a quiet name), prices
at 252 trading days a year. "Weekly" means two weekly expiries around the report. "Monthly only"
means the name has only monthly expiries.

## Ranking

| # | Flaw | Severity | Measured size | Affects |
|---|---|---|---|---|
| 1 | A record can include quotes from after the report, and no filter notices | **Critical** | Implied move understated by 26% to 62%, still marked usable | Both |
| 2 | The E7-2 skill test passes a forecaster who only reads the same quotes better | **Critical** | 11% to 33% false passes, against a stated 0% | E7-2 |
| 3 | Names with only monthly expiries give unreliable event moves | **High** | 20% of events wrong by more than 20%, against 0.6% for weekly names | Both |
| 4 | The put-call parity check tests a quote against itself | **High** | Rejects 0% of chains, even with one leg 40% out | Both |
| 5a | E7-1's two-week data gate is close to a coin toss at its own pass mark | **High** | Passes 32% when the true usable rate is exactly 90% | E7-1 |
| 5b | E7-1's 12-month test can't answer its question | **High** | 10-12% power; "never changed a decision" is nearly impossible to fail | E7-1 |
| 6 | Our forecast and the market's are not taken at the same moment | **High** | A one-day head start is worth a 4% to 11% false pass | E7-2 |
| 7 | Mixing calendar-day and trading-day clocks | **Medium** | Event move overstated by 20% to 32% | Both |
| 8 | Fat tails make the extracted SD too low | **Medium** | 5% to 9% low | E7-2 |
| 9 | A second event inside the window | **Medium**, high for monthly-only names | 2% for a macro day, 61% for a court ruling, or no answer | Both |
| 10 | Excluding failed chains drops quiet events | **Medium** | Median jump 3.1% among excluded, 5.6% among kept | E7-2 |
| 11 | "Realized below implied" is misread as overpricing | **Medium** | A perfectly fair straddle looks too dear 63% of the time | Both |
| 12 | American exercise, dividends and borrow cost | **Low** for ATM, **high** for skew | 0 to 2% of ATM volatility; 4 to 20 volatility points of false call-put gap | Skew use |

**What held up.** The two-expiry formula in doc 12 is right under its own assumptions, and it keeps
the extra ordinary day correctly when days are counted from the snapshot. With weekly expiries, all
error sources together give a log error of 4.5% SD around a steady 7% understatement. Choosing E1 as
the first expiry after the window is sound. Ordinary quote noise is a minor problem for weekly names.

## 1. Quotes from after the report (critical)

**Problem.** ThetaData's daily record holds the last quote known at about 17:15 New York time. Most
reports come just after 16:00. Since 19 October 2026 Cboe has also run a 16:00-16:15 options session
in 24 heavily traded stocks, so for those names a "last quote of the day" can be a reaction to the
news. For other names the exchange may send zero quotes at the close, which looks like missing data.

**Counterexample.** True event SD 6.3%. Once the news is out, the option keeps only part of its
event value:

| Event variance left in the quote | Event move as extracted, against the truth | Rejected by the doc 12 filters? |
|---|---|---|
| 50% | 0.74 | No |
| 20% | 0.53 | No |
| 5% | 0.38 | No |
| 0% | no answer | Yes |

The worst records are rejected and the half-spoiled ones pass. In E7-2 this would make the market
look badly wrong on exactly the days that matter.

**Doc 12 partly knows this.** Revision 5 uses the day D-1 record until an account test. That is safe
for leakage, but creates item 6.

**Fix.** Accept a record for a same-day event only if its own time is before the announcement, or
the provider documents a 16:00 stamp and the data check confirms it. The prototype refuses a
report-time stamp on an event day (`ambiguous_time`), and treats an exact tie as unusable.

## 2. Calibration mistaken for company-specific skill (critical)

**Claim in doc 12:** 0.0% false passes "for every forecaster without company- or event-specific
information".

**Counterexample.** Suppose the archive's event move has some extraction error and our forecaster
reads the same quotes more carefully: by fitting several strikes, say, or dropping a stale leg. It
knows nothing about any company. We ran the project's own gate code unmodified, with 27 names, 16
scored seasons and 4,000 runs per cell:

| Forecaster with no company knowledge | Extraction error (log SD) | Passes the skill gate |
|---|---|---|
| Fixed 0.8 haircut | 0.15 | 0.0% |
| Cleaner reading of the same quotes | 0.05 | 4.4% |
| Same | 0.10 | 11.1% |
| Same | 0.15 | 19.0% |
| Same | 0.25 | 32.7% |
| Corrects a bias in monthly-only names (+0.20) | 0.10 | 4.1% |
| Same, bias +0.30 | 0.10 | 7.9% |
| Shrinks every implied move toward the average, true slope 0.7 | 0.15 | 8.6% |
| For comparison: real event knowledge (tau 0.3, q 0.5) | 0.15 | 36.2% |

From item 3, an extraction error of 0.05 is normal for weekly names, 0.10 for a mixed list and 0.17
for monthly-only names. The simulation gives the price-history benchmarks each
season's true level, as the project's own table does, which helps them and works against false passes.

The cause is general. The in-season rescaling removes a common factor. Anything that reorders events
within a season using option data alone still counts as skill.

**Fix (tested).** Add benchmarks that any option reader could compute: a multi-strike reading, four
shrinkage slopes and four shifts for monthly-only names. Let both sides start from the better
reading. False passes fall to 0-1.7% for errors up to 0.10, 3.4% at 0.15 and 5.5% at 0.25. Power
against real knowledge is 55% in that setting. Also limit E7-2 to names with weekly expiries.

## 3. Names with only monthly expiries (high)

All sources switched on at once [A]: spreads of 3-12% (weekly) and 6-25% (monthly only), fat-tailed
jumps, today's volatility away from its normal level, macro days and occasional company events.

| | Steady error | Spread of errors (log SD) | Wrong by more than 20% | Excluded |
|---|---|---|---|---|
| Weekly expiries | -7.3% | 0.045 | 0.6% | 0.2% |
| Monthly only | -5.0% | 0.175 | 20.0% | 4.3% |

Single causes for monthly-only names: changing ordinary volatility 0.135, quote noise 0.096, second
events 0.067, fat tails 0.027.

**Why.** The formula takes the ordinary variance between the two expiries and multiplies it by
k = (days before E1, less one) / (days between E1 and E2). For a report with expiries 17 and 37 days
away, k is 0.8, so most of any error in the ordinary variance lands on the event. For expiries 1 and
6 days away, k is 0 and no subtraction is needed.

**Counterexample.** Ordinary volatility is currently double its normal level and fading with a
ten-day half-life (variance ratio 4). With expiries 17 and 37 days out, the extracted event move is
1.59 times the truth. With expiries 3 and 8 days out it is 1.04 times.

**Fix.** Record k and an error range with every number. Show a monthly-only event move as a range,
and keep it out of any scored test.

## 4. Circular put-call parity (high)

**Problem.** Doc 12 takes the forward from put-call parity at one strike. Doc 07 then rejects a
chain if parity fails at that strike. But F = K + (C - P)/D makes C - P - D(F - K) zero for *any* C
and P. The check can't fail. The call and put volatilities at that strike are also equal by
construction, so averaging them confirms nothing.

| Call quote too low by | Doc 07 filter rejects | Forward error | ATM volatility error | Multi-strike check rejects |
|---|---|---|---|---|
| 5% | 0% | -17 bp | -2.4% | 8% |
| 10% | 0% | -34 bp | -4.9% | 100% |
| 20% | 0% | -67 bp | -10.1% | 100% |
| 40% | 0% | -135 bp | -21.1% | 100% |

**Limit of any parity check.** If the call and put are both stale by the same share, parity still
holds and volatility is 10% or 20% wrong. Only a quote time or a second source shows that.

**An outside forward is not a free fix.** With the true forward, a correct American chain can show a
2.3% to 2.9% residual around a dividend or a borrow fee. Doc 07's 2% limit would then reject good
data.

**Fix.** Take the median forward across at least three near strikes, leaving each strike out of its
own check, and measure the gap in half-spreads. Report the gap to spot-plus-carry as a separate
warning. The prototype does this, and marks a single-strike forward "unverified".

## 5. E7-1's own gates (high)

**5a. Data gate.** "At least 20 of 25 names usable on at least 90% of ten days" means nine of ten
days per name. The chance of passing:

| True usable rate | No shared failures | 5% chance that a day fails for all names |
|---|---|---|
| 85% | 0.7% | 0.4% |
| 90% | 31.7% | 19.1% |
| 95% | 98.3% | 60.4% |
| 98% | 100.0% | 84.2% |

*(Rechecked 2027-01-01 from the exact binomial formula: 0.7%, 32.0%, 98.3% and 100.0% without shared
failures, and 0.4%, 19.1%, 60.6% and 84.3% with them. The simulated figures stand.)*

Two days on which the source itself fails sink every name at once, and the gate can't tell this from
bad chains. It also says nothing about *which* names fail.

**Proposed gate.** Judge the source (at most one failed session in ten) and each of three liquidity
tiers of eight names separately (85% of name-sessions usable, at most one weak name). A tier with a
true 95% rate passes 99.6% of the time with no source failures, 90% passes 92.1%, 80% passes 17.8%
and 70% passes 0.2%.

**5b. Twelve-month test.** With 36 cards, telling whether "cards where we disagreed with options"
did better needs a true return difference of 25 to 29 percentage points for 80% power. At 5 points,
power is 10-12%. The abandon rule, "option fields never changed a card decision", is satisfied by
chance: if 2% of cards change for no good reason, 52% of such years show at least one change.

**Proposed rule.** Judge the field by use: did it change a share count by 20% or more, and was the
change in the direction the rule prescribes? Leave forecasting quality to published evidence.

## 6. Two forecasts taken at different times (high)

Doc 12 takes the market's number from day D-1 and asks for ours "before each earnings date". If ours
can be written on day D, we may have seen a day of news, or day D's option prices, that the
benchmark has not. Copying day D's implied move is then a "cleaner reading" in the sense of item 2.
If implied moves shift by 5% to 10% in a day [A], false passes are 4% to 11%.

**Fix.** Set one cut-off for both, such as the D-1 close, and record when our number was written. If
the D-1 record arrives only the next morning, our forecast must still be written the evening before.

## 7. Day counts (medium)

- **A provider's volatility on its own clock.** Providers usually count calendar days over 365. The
  doc 12 formula counts trading days over 252. Mixing them overstates the event SD by 25% on a
  Wednesday for that Friday's expiry, 32% on a Monday and 2% on a Friday for the next Friday.
- **The D-1 snapshot.** The formula is unbiased when days are counted from the snapshot. Counting
  from the start of the event window overstates the SD by 4.9% for a 6% jump and 14.4% for a 3%
  jump. Doc 07's remark that the D-1 snapshot costs "one day of time decay", to be absorbed by the
  null tests, is wrong: the correct count leaves nothing to absorb. The real cost is a day of missed
  news.

**Fix.** Compute volatility from quotes on one clock. The checker works out which clock the
provider's number uses and says "unclear" when it can't tell.

## 8. Fat tails (medium)

Doc 12 converts an at-the-money price to an SD with a formula that assumes a normal distribution,
then scores it with a Student-t with 4 degrees of freedom. A t(4) distribution has more small moves
for the same SD, so the at-the-money option is cheaper, and the formula returns too small an SD.

| True jump shape | Extracted / true, weekly | Monthly only (17 and 37 days) |
|---|---|---|
| Normal | 1.00 | 1.00 |
| t(8) | 0.97 | 0.98 |
| t(5) | 0.94 | 0.96 |
| t(4) | 0.91 | 0.95 |

Stating 0.90 of the true SD costs 0.0065 in log score per event, which is small. But the size depends
on the days to expiry, so it isn't a common factor, and the rescaling does not remove it fully.

**Fix.** Report the implied *absolute* move (straddle price over forward), which needs no shape
assumption. Use an SD only for scoring, with the conversion done under the same t(4) shape.

## 9. Second events (medium)

| Second event | Before the first expiry | Between the two (3 and 8 days) | Between the two (17 and 37 days) |
|---|---|---|---|
| Macro day, 1.3% | +2% | -1% | -2% |
| Peer report or product day, 2.5% | +8% | -3% | -6% |
| Court ruling, 8% | +61% | -40% | no answer |

For a quiet name (3% jump) the same rows before expiry are +6%, +22% and +143%.

**Fix.** List known dates when the snapshot is taken: central bank, inflation, payrolls, ex-dividend,
investor day, major peers, rulings. Flag them, don't correct for them. The prototype records where
each falls.

## 10. Selection (medium)

In the combined simulation, excluded events have a median jump of 3.1% and kept ones 5.6%. Failure is
most common where the event is small beside ordinary volatility: with 10% spreads and a 1.5% jump on
monthly expiries, 28% are excluded and the survivors are overstated by about 10%. Alikhver (2026)
compared models on 69% of announcements and another study kept 16% (see document 06), so this is a real feature of such
data. Any conclusion covers "liquid names with large reports", not our whole list.

**Fix.** Keep every failed record with its reason and its past-move average, and report results with
failures replaced by that average.

## 11. What the implied move means (medium)

If options are exactly fair and jumps are t(4), the realized move is smaller than the implied
absolute move 63% of the time (57% if normal). So "the stock moved less than implied in six of ten
reports" is what fairness looks like. Seeing a real 10% overpricing takes about 500 reports, and 20%
about 100.

As a benchmark the implied move is still meaningful: it is the cheapest summary of what informed
people pay to insure the event. It is not a neutral forecast, because it contains a premium.

**Fix.** Compare average absolute sizes, never counts. Show the past-move average next to it.

## 12. American exercise, dividends, rates and borrow (low for ATM, high for skew)

Listed stock options can be exercised early. We priced them with a tree and read them as if European:

| Case | ATM volatility error with the parity forward | False call-put gap if the dividend or fee is ignored |
|---|---|---|
| 5 days, no dividend | 0.0% | -0.1 points |
| 5 days, $0.50 dividend on $100 | +0.5% | -8.4 |
| 21 days, volatility 25%, $1 dividend | +2.2% | -8.1 |
| 126 days, volatility 25%, $1 dividend | +1.5% | -4.2 |
| 21 days, 10% a year borrow fee | +0.2% | -6.9 |
| 21 days, 30% a year borrow fee | +1.5% | -19.8 |

Averaging call and put removes nearly all of the error at the money. The same omission makes puts
look dear, which reads as "bearish skew" and is only a dividend or a borrowing fee. This matches the
published finding that borrow fees explain most of skew's apparent predictive power.

**Fix.** Use the parity forward and record the gap to spot-plus-carry. Do not use skew as a signal.

## Proposed changes to E7-2, if it is ever run

1. Only names with weekly expiries, and only records stamped before the cut-off.
2. One cut-off time for both forecasts.
3. A multi-strike forward, one clock, and a t(4)-consistent conversion.
4. The extra option-reader benchmarks from item 2.
5. Every failure kept and counted, with a fallback value.
6. A new simulated false-pass table with extraction error included, before anything is frozen.

Even then it needs about 16 scored seasons. **Recommendation: defer.** The card use in document 04
does not depend on it.

## Limits of this audit

- The simulations are synthetic. The spreads, second-event rates and extraction errors are
  assumptions. The data check would replace some of them with measured values.
- Early exercise used an 800-step tree with fixed cash dividends and a constant interest rate.
- We did not test real chains, so we don't know how often each fault occurs in practice.
