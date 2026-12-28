# Experiment 3: practical decision rules

These rules follow from synthetic evidence (confirmation and mechanism runs). They are rules for what to
research and what not to build. None is validated on a real asset, and none authorises paper or live
trading. Each rule names the evidence it rests on.

Correction v2 (2026-12-28): rule 4 is rewritten from the corrected boundary study (BOUNDARIES_V2.md), and
rule 13 adds the passive-hold benchmark. CORRECTIONS_V2_2026-12-28.md lists every change.

Correction v3 (2026-12-28): rule 4 adds the measured power of the usual test, and rule 13 names the
exposure-matched monthly mix as the primary benchmark, with the passive hold secondary.
CORRECTIONS_V3_2026-12-28.md lists every change.

## A. Whether to trade around fluctuations at all

1. **Do not trade around fluctuations without evidence of price-level predictability.** With IID returns,
   martingales, fat tails, volatility clustering or regime-switching volatility, no policy here beat its
   exposure-matched constant mix by the 0.25 pp margin (confirmation F1, 33 of 33 cells; exploration
   group A); the few small positive differences, at most +0.06 pp in confirmation, were within noise. Volatility
   alone is not a source of return.
2. **Judge any dynamic rule against a constant mix at the same average exposure, not against buy-and-hold
   or cash.** Most of the difference to buy-and-hold is exposure (ATTRIBUTION.md). A rule that holds less
   of a rising asset looks bad against buy-and-hold and a rule that holds less of a falling asset looks
   good, for reasons unrelated to timing.
3. **Report wealth, not realized profit.** Realized profits were positive on 83 to 99% of paths in markets
   where the same policies lost wealth against their benchmarks (CONFIRMATION_RESULTS.md section 4).
   Every report shows realized, unrealized, marked-to-market and liquidation wealth side by side.

## B. If reversion is believed to exist

4. **State the reversion that the rule needs and test whether the asset has it.** What pays is a
   combination of reversion speed and deviation size, and it differs by policy (BOUNDARIES_V2.md, which
   replaces the v1 thresholds). Measured as the stationary SD of the deviation: dip buying and the fixed
   grid pay above the 0.25 pp margin from about 2.5 to 5% at a half-life of 10 to 40 sessions, from 10%
   at 80, 10 to 15% at 160, and at 320 only the grid (20%); the deviation rule pays from somewhat smaller
   deviations; CORE70_dip needs about 10% at 40 to 80 and 15% at 160. The fair value must also be stable:
   dip buying and the grid stop paying at a fair-value volatility of about 25 to 35% a year at h = 40 and
   about 8% at h = 160. (v1 said "deviations of about 20% or more"; that figure was an innovation
   volatility and is withdrawn.) A ten-year monthly lag-1 autocorrelation test at 5% reaches 80% power
   only at monthly autocorrelation of about −0.29 or stronger (half-life 10 sessions); most paying cells
   cannot be confirmed by it, so "not detected" is not "absent" (V3_TABLES.md section 2).
5. **Expect to keep a fraction of the theoretical gain.** With an estimated fair value the deviation rule
   kept about 20 to 60% of its oracle version; an estimated Kelly rule lost money where reversion was weak
   (MECHANISM_RESULTS.md 6.6). Do not size from estimated reversion parameters.
6. **Trade weekly, monthly or on a threshold, not daily.** Weekly and threshold rules kept 93% or more
   of the daily net gain (monthly: 99% in B2, 65% in the fast-reverting B4) and raised B2's break-even cost
   from 37 bp (daily) to 85 bp (weekly), 152 bp (15% threshold) and 177 bp (monthly) (6.3).
7. **Prefer wider spacing.** At 40 bp one way, 10% grid or band spacing still paid where reversion existed;
   1% spacing did not (question 4).

## C. Inventory and invalidation

8. **Bound inventory by the loss you can take at a structural break, not by the average.** Expected net per
   year ≈ harvest − break rate × inventory at the break × loss size. A dip ladder holds the most inventory
   right after the largest decline. With a 2% harvest, a 30% inventory and a 10% yearly chance of a 70%
   permanent loss, the expected gain is gone (MATH_FOUNDATIONS.md section 3, 6.5).
9. **If an invalidation rule is used, make it deep.** A rule that sells the tactical inventory about 45%
   under the peak cost 0.08 pp a year without a break and contained large breaks; a 25% rule fired on 91 to
   100% of paths and cost 0.5 to 1.3 pp where prices recovered (section 7).
10. **Do not expect any observable signal to tell a dip from a break early.** No rule tested separated the
    two in time to keep the gain in one and avoid the loss in the other (F4, section 7). Treat the conflict
    between averaging down and stopping losses as a sizing decision made in advance.
11. **Grid invalidation by price level is not a substitute for a fundamental view.** It helped where
    reversion existed and hurt in the impairment and decline markets it was meant for.

## D. Core and tactical structure

12. **Keep any tactical sleeve small and around a held core.** A full grid held 13 to 31% of wealth and
    trailed buy-and-hold by 3.4 to 7.8 pp a year where the asset had a premium; a 90% core with a grid
    trailed by 0.1 to 0.2 pp (question 8). CORE70_dip, the only policy to pass the frozen candidate rule,
    still trailed buy-and-hold in A2 (−0.57) and E2 (−0.34) because of its cash reserve.
13. **Say whether a core is held or rebalanced, and benchmark it the same way.** A held core beats a
    rebalanced mix under momentum and loses to it under reversion; that effect can be mistaken for dip
    timing (CONFIRMATION_RESULTS.md section 5). The primary benchmark is the monthly mix at the same
    average exposure (v3). A passive hold at that exposure is a useful second comparison, but under
    reversion it also credits the policy with the rebalancing gain, so it overstates timing. For CORE70_dip
    the passive-hold timing term was −0.07 to +0.01 pp without reversion, and its results against
    buy-and-hold came mostly from the cash it holds (CORE70_DIP_ROBUSTNESS.md, post hoc).

## E. Execution and account size

14. **Model limit fills conservatively.** One fill a session, a penetration requirement and gaps filled at
    the open. In these runs the choice moved results by at most 0.3 pp because the grids traded rarely; a
    tight intraday grid would need intraday data before any claim (section 8).
15. **Check whole-share sizing below about $10,000.** At $1,000 a grid unit becomes one share and the grid
    holds several times its intended inventory (6.4). At $1,000 a $1 minimum fee cost the deviation rule 1
    to 2.4 pp a year in declining markets.

## F. Multiple assets

16. **Rebalancing between assets is not a return source without relative reversion.** Fully invested,
    rebalancing was within ±0.03 pp of buy-and-hold at every correlation; the diversification benefit
    belongs to holding the assets (section 11). A relative-value rule paid only where relative reversion was
    built into the market.

## G. When to do nothing

17. **The default is a constant mix (or buy-and-hold) at the chosen exposure.** Replace it only with a rule
    whose source of value is stated, measurable before trading and larger than its break, cost and
    estimation losses. In this experiment, no rule met that bar for an asset without demonstrated price-level
    reversion.
