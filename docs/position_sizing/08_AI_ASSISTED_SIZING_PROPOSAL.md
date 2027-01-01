# 08 AI-assisted position sizing: a research proposal

**Until forecasts have a track record, AI research should be allowed to make a position smaller and not
larger.** In simulation, a capped tilt loses little when the forecasts are worthless and keeps part of the gain when they are
good. Letting confidence or agreement set the size loses much more in the bad cases and gains nothing extra in the good ones.

This is conceptual and synthetic. No Phase 6 output was read, and nothing here changes X1, X2, X6 or E6-1.

## 1. What could be useful

| Possible input | Use for sizing | Evidence today | Status |
|---|---|---|---|
| Width of the bull-to-bear range | Risk: wider range, smaller maximum | Analysts' range predicts the size of their error (published) | **Most promising.** Test first |
| Bear-case loss | A cap: weight × bear loss under a limit | Mathematical; the bear case is a guess and not a bound | Usable now as a limit, if the limit is set by Brian |
| Shared drivers named by the research | Group caps | Shared themes dominate risk in simulation ([06](06_FAILURE_MODES_AND_SENSITIVITY.md)) | **Useful now.** Needs facts more than forecasts |
| Event dates and types | Event caps | Phase 7 | Usable now |
| Unresolved facts, poor evidence, stale sources | Block an increase | Untested | Cheap safeguard |
| Base-case return | Tilt | Analysts' base cases were about 6% too optimistic | Only after calibration |
| Stated probability or confidence | None | People and models are overconfident | **Don't use** until calibrated on resolved forecasts |
| Agreement among agents | None beyond one source | Models share errors | **Don't count as evidence** |
| Market-implied expectations | The reference a forecast must beat | Phase 7: options inform size of moves, not direction | Use as the benchmark |
| Brian's industry knowledge | The same gate as AI | Investors in general gain nothing from own-industry stocks (published) | Score separately; could differ for him |

## 2. What the simulation shows

Ten stocks, true alpha differing by 6% a year, five sources each with an error of 12% a year, no name above 25%.
20,000 markets per row. Gain in growth over equal weight, points a year. Standard errors are about 0.01.

| World | One source | Average of five, believed | Capped tilt (0.5x to 1.5x) | Calibrated on 200 forecasts | Used only after passing a test on 200 |
|---|---|---|---|---|---|
| Honest and independent | 1.84 | 3.37 | 1.24 | 3.13 | 2.26 |
| Errors correlated 0.8 | 1.83 | 1.94 | 0.88 | 1.60 | 0.76 |
| Correlated and overconfident | 1.80 | 1.92 | 0.95 | 1.61 | 0.77 |
| No skill | -0.48 | -0.58 | -0.03 | -0.12 | -0.02 |
| No skill, all agree | -0.47 | -0.60 | -0.06 | -0.10 | -0.02 |
| Misleading | -1.75 | -2.06 | -0.58 | -0.20 | -0.01 |

- **Five agreeing sources are worth little more than one** when they share errors: 1.94 against 1.83. With independent errors the same five give 3.37.
  Agreement looks the same in both cases.
- **The cost of worthless forecasts is mostly in the tail.** With no skill and full agreement, the unlucky one in
  twenty loses 4.3 points a year. With a capped tilt that is 1.2.
- **The name cap does most of the work of containing overconfidence** (*post hoc*). With no skill and full agreement the
  loss is 0.2 points at a 15% cap, 0.6 at 25%, 1.4 at 50% and 2.5 with no cap. A cap needs no forecast to set.
- **Weighting by confidence gained nothing**, even when confidence was informative: 2.14 against 2.12 for ignoring it. It was worse
  when confidence meant nothing and sources were independent (3.09 against 3.38).
- **A skill test is a strict filter.** On 200 resolved forecasts, a source with no skill passes 5% of the time, a misleading one 1% and a
  *genuinely useful* one only 37%. At 1,000 forecasts the useful one passes 91%.

These forecasts are generous. True alpha differences of 6% a year are larger than the literature suggests, so
the gains are an upper case. The losses don't depend on that.

## 3. How much agreement is worth

Value of `m` sources as a share of the variance of truth explained, each alone worth 0.20, error correlation 0.8:

| Sources | Really worth | Believed if treated as independent | Position too large by |
|---|---|---|---|
| 1 | 0.20 | 0.20 | 1.0x |
| 5 | 0.23 | 0.56 | 2.4x |
| 20 | 0.24 | 0.83 | 3.5x |
| 50 | 0.24 | 0.93 | 3.9x |

Two prompts to one model, two models trained on the same text, and an AI summary read by Brian before he forecasts are all
correlated sources. Correlation has to be measured on resolved *errors*, never assumed from the answers.

## 4. What Phase 6 must deliver first

Conviction-based sizing becomes defensible only when all of these hold:

1. **Forecasts of return against a stated benchmark**, sealed before the outcome, with a horizon and a number. A correct technical or revenue
   forecast is not enough: what the price already holds must be part of the question.
2. **A calibration slope above half the multiple used**, shown on out-of-sample forecasts. In growth terms the slope *is* the right Kelly multiple
   ([03](03_MATHEMATICS.md) §12).
3. **Enough independent outcomes.** About 470 to show that a half-right source (slope 0.5) beats nothing, and about 120 for a fully honest one.
   Forecasts sharing a driver count as far fewer.
4. **Measured error correlation** among AI sources, and between AI and Brian.
5. **Gain after costs** over an equal-weight portfolio with the same exposure.
6. **Stability**: the slope holds in the second half of the record.

**This is the hard part.** E6-1 plans 36 cards over about two years. At that rate return forecasts can't reach 470 in a useful time. Two
routes are realistic: learn about *error size* (each forecast gives information whatever its direction), or keep the tilt capped so small that no proof of
skill is needed to make it safe.

## 5. Proposed stages

| Stage | What happens | Passes when | Fails when | Position effect |
|---|---|---|---|---|
| A. Record | Each card also stores the range, bear case, drivers, event dates, and the size the rule would give | 30 cards, complete | Fields can't be filled consistently | None |
| B. Width test | Does a wider range predict a larger absolute error, beyond past volatility and the option-implied move? | Rank correlation above zero after both controls, pre-declared | No added information | May *shrink* the maximum |
| C. Dependence | Measure error correlation by source pair | Interval width below 0.3 | Too few outcomes | Sets the number of effective sources |
| D. Capped tilt, paper only | Equal weight times 0.5 to 1.5, caps on | Gain after costs, two halves agree | Loss of more than a pre-set amount | Small |
| E. More than a capped tilt | Only with §4 complete | All six | Any one | Needs Brian's decision |

Stage A costs nothing beyond fields on a card. It should be added only when Phase 6 is ready for it: changing the card is a Phase 6 decision.

## 6. Safeguards against false confidence

1. Research may lower a maximum at any time. Raising one needs a dated reason and never exceeds the cap.
2. Confidence words and percentages are stored and scored, and are not read by the sizing step.
3. Sources sharing a model, a prompt or a document count as one.
4. A forecast that only repeats consensus gets a tilt of zero.
5. After a large loss, the old forecast is scored before a new one is written for the same name.
6. The loss limit uses a 100% loss for any name with a binary event or financing risk, whatever the bear case says.
7. If calibration falls below its threshold, tilts go to zero at the next review. Nothing waits for a debate.

## 7. Strongest argument against all of this

The simplest policy has no place for forecasts. With realistic skill and sample sizes the gain from tilts is about a point a year at best, can't be confirmed for
years, and disappears at trading costs of 20 basis points unless forecasts change slowly. The research may be worth more for deciding *whether to own a name at all*
than for how much. Phase 3 found the same: 82% of Kelly's advantage came from which names were held.
