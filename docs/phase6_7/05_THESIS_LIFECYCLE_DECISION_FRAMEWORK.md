# 05 Investment thesis lifecycle and decision framework

Phase 6/7 research round, revision 1, 2026-12-29. This document is the design for the unfinished
P4.5 (thesis management). Tags: [E], [C], [A], [I], [S] as in doc 01.

## 1. Purpose

A thesis is a claim about the future that justifies holding a security. Managing it means: writing
it so it can be wrong, watching the evidence, changing the position when the evidence changes, and
scoring ourselves afterwards. Phase 4 showed that position rules (stops, dip buying, rebalancing)
create no return by themselves; they only convert information into position changes. So thesis
management is where Phase 4's rules get their information.

## 2. The thesis card

Every thesis is one card, written before any position, stored in the hash-chained journal used by
the Forward Research protocol (append-only; amendments are new entries). Fields:

| Field | Content | Example (illustrative only) |
|---|---|---|
| Security and alternatives | The instrument and the alternatives considered (sector ETF, a competitor, cash) | Company X; alternatives: sector ETF, Company Y, no position |
| Why it deserves attention | One sentence | X is the second supplier of a component that becomes standard in 2028 |
| What the price expects | Reverse DCF output in operating terms; implied move and IV if relevant | Price implies 12% revenue CAGR for 5 years and 18% margin |
| Our view | The variant: the number we expect and why | We expect 20% CAGR because of design wins A and B |
| Probability | Our probability that the variant is right, after a base-rate check | 0.55 (base rate for 20% CAGR at this size: about 5%; uplift justified by named evidence) |
| Value distribution | Scenario values and probabilities | Bear 30, base 55, bull 95; weighted 60 vs price 45 |
| Evidence for | Observable, dated items that should appear if right | Customer Q3 call mentions second source; X's backlog grows over 20% |
| Evidence against (kill criteria) | Observable, dated items that should appear if wrong | Customer qualifies only the incumbent by mid-2027; gross margin below 35% two quarters running |
| Catalysts and horizon | Dated events that reveal the truth; the latest date by which we expect to know | Earnings dates; standards decision in June 2027; horizon 24 months |
| Position plan | Instrument, initial size, maximum size, risk budget, what would change size | Stock, 2% of account, max 5%; add on evidence, cut on kill criteria |
| Shared drivers | Which other holdings share this thesis's main risk | AI capex: shared with holdings Z and W |
| Pre-mortem | Most likely reason this fails | It is right, but the incumbent cuts price |

The card fixes in advance what would change our mind. That is what makes it falsifiable.

## 3. Updating

Each new piece of evidence is read against the card, not against the price.

1. **Classify** the item: on the card's evidence-for list, on the kill list, or unanticipated.
2. **Assign a likelihood ratio**: how much more likely is this item if the thesis is right than if
   wrong? Most news has a ratio near 1 and should change nothing. Write the ratio down before
   looking at how the price reacted.
3. **Update the probability** with Bayes in odds form: new odds = old odds × likelihood ratio.
   Two independent items with ratio 2 move 0.5 to 0.8. Treat related items as one.
4. **Re-value** only if the item changes a scenario's numbers.
5. **Record** the update in the journal with the time stamp.

Tetlock and colleagues' forecasting research found that frequent, small, explicit updates are a
characteristic of better forecasters [E: Mellers et al., *Psychological Science* 2014; Tetlock and
Gardner, *Superforecasting*, 2015; not re-checked].

## 4. Position decisions

| Trigger | Action | Why |
|---|---|---|
| Probability up and value gap still above the scenario spread | Add, up to the card's maximum | Evidence, not price, increases size |
| Price rises to the probability-weighted value | Trim toward the core weight or exit | The edge is gone even if the thesis is right |
| Kill criterion observed | Exit, whatever the price did | The card said so in advance |
| Horizon passed with no resolution | Reduce to half; re-underwrite as a new card or exit | Time is evidence: delayed catalysts reduce value |
| Price falls, thesis evidence unchanged | Re-underwrite (section 5); add only if the card is still intact and the shared-driver cap allows | A lower price with the same distribution is a better investment |
| Price falls with kill evidence | Exit | Permanent impairment |
| A shared driver's total loss limit reached | Cut across all holdings sharing it | Phase 3: the shared-driver loss cap is the key control |
| Portfolio drawdown fallback (Phase 4 Exp 2) | Apply the active-drawdown fallback as a risk limit | Not a return rule; a survival rule |

Size follows Phase 3's adopted defaults [I]: capped, roughly linear in the edge (probability-weighted
value gap), with a per-name loss cap and a shared-driver loss cap. Full Kelly is not used:
probabilities are uncertain and Phase 3 showed miscalibration flips the ranking of full and half
Kelly. Cash is a legitimate allocation.

## 5. Opportunity or impairment after a price decline

When the price falls by more than the stock's normal one-month move:

1. **Find the cause** before reading the chart: company news, sector news, market, or nothing.
2. **Check the card's kill list.** If any item fired, it is impairment until proven otherwise.
3. **Ask the four questions** in doc 03 §3 (identifiable cause, customer behaviour, balance sheet,
   specific plan).
4. **Read the new expectation**: rerun the reverse DCF at the new price. If the new price implies
   something we think is too pessimistic *for reasons on the card*, it may be an opportunity.
5. **Check whether our information is stale.** A fall often means someone knows something. Name
   what they might know. If we cannot rule it out, wait for the next data point.
6. **Decide in writing**, with the probability update and the likelihood ratio.

Phase 4 Experiment 3 found mechanical dip buying adds nothing without price-level mean reversion.
Buying a dip is justified only by thesis evidence, never by the dip itself [I].

## 6. Scoring

Each card resolves on its horizon date or earlier. Score:

- **Calibration.** Brier and log scores of the stated probabilities against outcomes; reliability
  diagrams once there are 30+ resolutions.
- **Variant accuracy (revision 4).** Was our forecast of the next reported operating figure closer
  than the best of consensus, bias-adjusted consensus, guidance, historical extrapolation and a
  statistical baseline (doc 13 §3)? Revision 1-3 compared it with the price-implied number, which
  a price cannot pin down for a 12-month horizon (doc 13 §1).
- **Valuation view.** Where the card's long-run path sits in the reverse-DCF family (doc 13 §5);
  descriptive only.
- **Investment outcome.** Return of the instrument versus the sector ETF and versus cash, from the
  card's entry date and price.
- **Process.** Were kill criteria followed? Were updates written before the price moved?
- **Abstentions.** Score them too: for each abstention, record what the price did. A process that
  abstains well should show abstained names performing no better than the ETF.

The Forward Research protocol estimated about 100 forecasts to detect a Brier improvement of 0.03
over a naive forecaster [C, from the protocol]. A thesis-level record will be much smaller, so it
will measure process and calibration long before it can measure returns.

## 7. How this connects to the rest of the system

- **Phase 3 portfolio construction** consumes the cards' probability and value gap as its forecast.
- **Phase 4 position management** uses card triggers instead of price rules.
- **Doc 08 instrument choice** reads the card's catalysts and horizon.
- **Phase 5 operations** can store the journal and snapshots with the same hash-chained ledger.
Nothing in this design trades. A card can be written, updated and scored with no position at all,
which is how it should start (doc 12, E6-1).

## 8. Strongest argument against

The card makes the process feel rigorous while the probability on it is still a guess. Writing a
likelihood ratio does not make it accurate. The scoring in section 6 is the only defence, and it
needs years.

**Abandon** the card format if, after the first 15 cards, the time per card exceeds Brian's
weekly budget, or if updates are routinely written after the price moved (process failure).
