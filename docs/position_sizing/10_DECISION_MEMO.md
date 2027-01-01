# 10 Decision memo: position sizing and capital allocation

1 January 2027. Research only. Nothing here is adopted, traded or connected.

**No sophisticated sizing method earned its complexity. What matters is how much is invested in total, how many names there are, and the caps on any one name or theme.**
None of those needs a forecast. The first is a preference that only Brian can state.

The evidence is mostly **synthetic**: 21,000 simulated twenty-year paths in 18 markets, with the comparisons and predictions committed beforehand. Published studies point the same way
([02](02_LITERATURE_AND_PRACTICE.md)). No historical data was touched, so nothing here has been confirmed on real prices.

## The nine questions

**1. Which methods are robust enough to investigate further?**

| Method | Why | Next test |
|---|---|---|
| Equal weight at a fixed total exposure, with caps | In the primary market, nothing that needs estimates beat it by the margin | The reference for all else |
| Capped tilt, 0.5 to 1.5 times equal weight | Gained 0.3 to 0.9 points with good forecasts, lost 0.2 to 0.3 with none | Waits for Phase 6 |
| Volatility target, as a risk control | Smaller falls. Its return ranged from -0.35 to +1.64 points with the market assumed | Only if monthly attention is acceptable |
| Drawdown rule, for a hard loss limit | Grew about 0.3 points faster than a constant exposure with the same bad case. Found after the fact | A fresh declared test, only if Brian has such a limit |

**2. Which methods rely on unrealistic forecast accuracy?**
Full and half Kelly on past returns, Kelly on several names at once, and anything scaled by stated confidence. Full Kelly on a strong asset (Sharpe ratio 0.4) needs over six years of data to match *cash* (mathematical). Half Kelly on past returns was worse than equal weight in the
primary market and in 12 of the other 17.

**3. When does simple allocation beat complex optimisation?**
Whenever differences between names are smaller than the error in measuring them. With ten years of data that is nearly always: a stock's average return is uncertain by about 11 points a year. Equal weight is also the best worst-case split when nothing separates the names (proved in [03](03_MATHEMATICS.md) §5).
Complex methods win when returns really do differ *and* the difference lasts.

**4. Can sizing create practical value without reliable alpha?**
Yes, as protection and not as profit. Going from one name to ten raised typical wealth after twenty years from 0.8 to 2.6 times the start, with the same average. Caps limit the damage from one loss. Splitting by volatility changed growth by -0.02 to +0.09 points, which is nothing in practice.

**5. How much of the improvement comes from holding less?**
Most of it. Equal weight at the same exposure gave 99% of the simple rule's smaller falls, 83% of the drawdown rule's and 81% of the volatility target's. In the corrected Phase 7 study, holding less explained 61% of the calculator's benefit and option prices 15%.

**6. What must Phase 6 provide before conviction can set size?**
Sealed forecasts of *return against a benchmark*; a calibration slope above half the multiple used; about 120 independent outcomes if the source is fully honest and about 470 if it is half right; measured error correlation between sources; a gain after costs; and the same result in both halves. E6-1's 36 cards can't
supply that. Until then research may make a position smaller and never larger. The width of the bull-to-bear range is the most promising first use.

**7. What is the simplest promising policy for future paper trading?**

> 1. Choose one total exposure and keep it.
> 2. Split it equally over at least ten names, or use one broad fund as the base.
> 3. Cap each name and each theme, counting what the fund already holds.
> 4. Reset once a year, or with new money.
> 5. Check earnings only when a position is more than about three times the loss you accept on one report.

In simulation with 75% invested: typical wealth 2.62 against 2.66 for fully invested equal weight, typical largest fall 41% against 53%, chance of ever being halved 7% against 18%, turnover a quarter as much. **75% is a scenario and not a recommendation.**

**8. What should we abandon?**
Kelly sizing on past returns. Scaling by confidence or by the number of agreeing agents. Borrowing. Routine trimming before every report. Stop orders as protection against gaps. Equal risk contribution for a stocks-only portfolio. Any further search for a better relative sizing rule without new information, as Phase 3 already concluded.

**9. Which decisions need Brian?**

| Decision | What it sets | What research can add |
|---|---|---|
| How large a fall is bearable, and is it a hard limit? | Total exposure, and whether the drawdown rule is worth testing | Typical largest fall in twenty years: about 53% fully invested, 41% at 75%, 33% at 60% |
| What premium over cash to believe in | Total exposure. Cash is the right answer if it is near zero | Nothing useful for decades |
| Loss accepted on one report or event | Event limit | The calculator |
| Single-name and theme caps | Concentration | Trade-off in [07](07_SMALL_ACCOUNTS.md) |
| Time, account type, taxes | Whether anything beyond a fund pays | 0.25 points is $62.50 a year on $25,000 |

The first two come first. With dislike of losses from low to high, the best fixed exposure went from about 75% to 25% in the same market. No method choice mattered as much.

## What would change these conclusions

- **Lasting alpha.** Perfect knowledge was worth about 2 points a year in the primary market. The limit is information, not the formula.
- **A premium that moves a lot.** If the market's expected return wanders by 4% a year, estimating beats a fixed exposure by about 2 points.
- **Bear markets that last and show up in volatility.** Volatility targeting would then deserve its complexity.
- **Assets other than stocks.** Not tested here. Risk-based splits matter more when volatilities differ widely.

## Confidence

| Claim | Basis | Confidence |
|---|---|---|
| Don't use full Kelly on estimates | Mathematical, published, synthetic | High |
| Estimated optimal weights don't beat equal weight | Published, synthetic | High for single stocks, medium elsewhere |
| Most risk reduction is lower exposure | Synthetic, in two separate studies | High within the simulations |
| Capped tilt is a safe way to use forecasts | Synthetic; agrees with Phase 3 | Medium |
| Drawdown rule beats lower exposure for a hard limit | Synthetic, found after the fact | Low until retested |
| Volatility targeting helps | Synthetic and published, both mixed | Low |

## Proposed next step

Brian states the first two decisions. Then a paper design can be written around one policy and one benchmark. If he doesn't want to decide, leaving position sizing closed is a sound choice: the remaining gains are smaller than what total exposure decides.

Part 1's corrections are in [01](01_PHASE7_CORRECTION_MEMO.md).
