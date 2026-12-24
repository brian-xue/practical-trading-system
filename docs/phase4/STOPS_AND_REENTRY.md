# Phase 4 — Stop-loss, take-profit, forced liquidation and re-entry

Status: research note, 2026-12-24. Evidence labels as in `MATH_FOUNDATIONS.md`.

## Short answer

- A stop-loss is a rule that cuts exposure after a loss. Under i.i.d. returns with a positive
  premium it lowers expected return, and it is a more expensive way to reduce drawdown than
  holding less all the time [T: Kaminski and Lo 2014; S-e: D4].
- Stops add value when returns are **persistent**: momentum, or regimes that last long enough
  for an exit to avoid more than it costs [T, S-e, H].
- A stop price is a trigger, **not an execution price and not a loss limit**. Gaps, halts and
  thin markets fill below it [T: tested; H].
- A stop needs a **re-entry rule**. Most of a stop's cost is paid on the way back in (whipsaw,
  missed recoveries), and most published stop studies under-specify this half [H].
- Stops serve five different purposes. The right design depends on which one is intended, and
  for four of the five, expected growth is the wrong yardstick.

---

## 1. Five purposes, five yardsticks

| Purpose | What it is for | How to judge it | Typical design |
|---|---|---|---|
| Improve expected returns | exploit return persistence | net growth vs an exposure-matched benchmark | trend-reversal exit, trailing stop on a persistent asset |
| Reduce tail risk | cut the worst outcomes | change in expected shortfall per unit of growth given up, vs holding less | volatility-scaled exit, portfolio drawdown rule |
| Preserve capital | keep wealth above a floor | P(wealth < floor), cost to meet it | CPPI-like exposure `m(W − F)`, hard floor |
| Prevent behavioural mistakes | stop "hope" holding a broken idea | discipline in following the plan; regret avoided | pre-written thesis invalidation, time stop |
| Satisfy an external constraint | a mandate, margin, a personal maximum loss | does it meet the constraint at least cost | hard stop, forced liquidation |

Most retail claims mix the first purpose with the others: "stops protect you and make you more
money". Phase 4 separates them. In D4 (σ 20%), a 10% trailing stop gives up 1.1 percentage
points of growth a year against buy-and-hold to cut the median drawdown by 2 points. Holding 83%
all the time, the stop's average exposure, cuts it by 6 points and earns 0.7 points a year more
than the stop. That makes the stop a bad return-improver and a poor tail tool.

## 2. The theory in one page [T]

Kaminski and Lo (2014) define the **stopping premium** of a simple stop-loss policy that moves
from the risky asset into cash:

```
Δμ = p_o · ( r_f − E[ r_t | stopped out ] ),
```

where `p_o` is the probability of being stopped out. Results:

- **Random walk** (i.i.d. returns with risk premium `π`): `E[r | stopped out] = r_f + π`, so
  `Δμ = −p_o π ≤ 0`. The stop always costs the premium for the time spent out.
- **AR(1) momentum** with coefficient `ρ`: past losses predict future losses, and the premium
  can turn positive when `ρ` is large relative to the asset's per-period Sharpe ratio.
- **Mean reversion** (`ρ < 0`): past losses predict gains. The stop sells before the rebound;
  the premium is more negative than under a random walk.
- **Regime switching**: a stop helps if it detects the bad regime early and accurately enough,
  and if the regime lasts long enough.

Their empirical section (S&P 500 and 10-year Treasury futures, 1993–2011) finds negative
premiums for daily and weekly stops and a positive contribution for some monthly rules, which
cut volatility substantially and added return in some specifications. Lo and Remorov (2017)
add costs and serial correlation and find that tight stops are hurt most by transaction costs
and that the benefit depends on the asset's autocorrelation profile.

Synthetic replication (D4, 5,000 paths × 10 years, theoretical same-close fills): 10% trailing
stop, 21-day cooldown, 10 bp per side. The benchmark below now pays the same 10 bp (rebalanced
monthly); the first version compared against a cost-free benchmark, which moved each figure by
at most 0.12 pp (corrected 2026-12-24).

| World | Growth vs exposure-matched, pp/yr | Median drawdown: stop vs matched |
|---|---|---|
| i.i.d., σ 20% | −0.68 | 41.8% vs 37.4% |
| i.i.d., σ 40% | −3.05 | 69.4% vs 54.8% |
| Persistent regimes | **+1.46** | 38.7% vs 42.0% |

## 3. The practitioner evidence and its critiques [H]

- **Momentum crashes.** Han, Zhou and Zhu ("Taming momentum crashes: a simple stop-loss
  strategy", SSRN) report that a 10% stop on individual momentum positions cuts the worst
  monthly momentum loss from −49.8% to −11.4% (equal-weighted) and from −65.0% to −23.3%
  (value-weighted), and more than doubles the Sharpe ratio. Alpha Architect's critique
  (August 2016): about half the universe is micro-caps; restricting to larger caps and to the
  long leg gives lower returns, a lower Sharpe ratio, lower drawdown and a higher Sortino
  ratio; results are before costs, which at 300–600 bp a year could erase the gain; intraday
  fills at the stop price are assumed without a stated mechanism. The stop's value here comes
  from momentum crashes being persistent, short-lived regimes: a special case of §2.
- **Trend rules on indices.** Philosophical Economics ("Growth and trend", 2016) documents
  that a 10-month moving-average rule on US equities, 1928–2015, loses on each whipsaw about
  6.0% on average (a 0.6% spread loss plus about 5.4% "gap" loss from selling low and buying
  back higher), that whipsaws outnumber captured downturns by roughly three or four to one,
  and that the rule only pays because the rare captured downturns are very large. A daily
  200-day rule suffers about 1.8% of spread cost against about 0.5% for the monthly
  10-month rule. Faber ("A quantitative approach to tactical asset allocation", 2007) is the
  well-known positive case; out-of-sample periods since publication have been weaker for
  US equities, where the rule spent time out of the market in V-shaped recoveries (2020).
- **Time-series momentum** across futures (Moskowitz, Ooi and Pedersen 2012; Hurst, Ooi and
  Pedersen 2017) is the strongest evidence for persistence at 1–12 month horizons in
  diversified futures. Its application to single stocks is weaker, and its returns since about
  2010 have been lower than in the earlier century-long sample.
- **Volatility management** (Moreira and Muir 2017) reports gains from scaling exposure
  inversely to recent variance. Cederburg, O'Doherty, Wang and Yan (2020, *JFE* 138(1):95–117)
  find that implementable real-time versions have lower certainty-equivalent returns than
  the unmanaged portfolio in 72 of 103 strategies, despite positive spanning alphas in 77 of
  103, because the combination weights are unstable. This is a direct warning for any
  volatility-scaled stop: in-sample alphas from exposure rules are fragile.

## 4. Fifteen exit rules

| # | Rule | Trigger | Purpose it can serve | Main failure mode | State needed |
|---|---|---|---|---|---|
| 1 | No stop | — | baseline | full exposure to impairment | none |
| 2 | Fixed % stop | price ≤ entry × (1 − s) | constraint, behaviour | entry-price anchoring; ignores volatility | entry price |
| 3 | Fixed monetary stop | loss ≥ $L | constraint | ties exit to position size, not to the asset | entry price, size |
| 4 | Volatility-adjusted stop | price ≤ entry − k·σ̂ | tail, behaviour | σ̂ lags; widens after the crash | entry, σ̂ |
| 5 | ATR stop | price ≤ ref − k·ATR | as 4, uses high/low | needs intraday range data we do not simulate | entry, ATR |
| 6 | Trailing stop | price ≤ peak × (1 − s) | trend capture, tail | whipsaw; repeated stop-outs in ranges | peak since entry |
| 7 | Time stop | held > T without progress | behaviour, capital reuse | exits slow winners | entry date |
| 8 | Trend-reversal exit | e.g. price < moving average | return (if persistent) | whipsaw (6% per round trip historically on US equities) | lookback window |
| 9 | Valuation exit | price ≥ estimated value | return (if valuation works) | value estimate error; momentum in winners | value estimate |
| 10 | Thesis invalidation | a pre-written condition fails | behaviour, information | vague conditions; moving the goalposts | thesis record |
| 11 | Portfolio drawdown stop | portfolio DD ≥ d | constraint, tail | sells everything at the low; re-entry hard | portfolio peak |
| 12 | Economic-driver risk stop | scenario loss of a driver > budget | tail | needs a driver model (Phase 3 has one) | driver exposures |
| 13 | Catastrophic hard stop | price ≤ deep threshold | constraint | gap through the level | entry or peak |
| 14 | Partial liquidation | sell a fraction at each trigger | tail with less whipsaw | complexity; many small trades | lots |
| 15 | Progressive risk reduction | exposure = f(drawdown), continuous | tail, capital preservation | CPPI-like convexity costs in ranges | peak, floor |

### 4.1 Design questions

- **Stop distance versus position size.** A tight stop with a large position and a wide stop
  with a small position can have the same "risk per trade". The wide-stop/small-position
  version trades less and is less exposed to noise. Fixed-risk sizing (size = budget / stop
  distance) links Layer 3 and Layer 4; it should be studied as one rule, not two.
- **Entry-price anchoring.** Rules 2 and 3 depend on the price we happened to pay, which says
  nothing about the asset's future. Two investors holding the same stock at different entry
  prices would exit at different times. Peak-based and thesis-based exits do not have this
  defect. The disposition effect (Shefrin and Statman 1985; Odean 1998) is the behavioural
  mirror image: investors hold losers too long relative to entry price.
- **Trailing high-water marks.** A trailing stop resets its reference after re-entry. Without
  a reset it can exit immediately after re-entry; with one, it can be whipsawed repeatedly in
  a range.
- **Intraday versus closing triggers.** An intraday trigger reacts faster and is more often
  hit by noise; a closing trigger waits for the close and accepts an overnight and intraday
  move. Our simulator has only open and close, so intraday triggers cannot be simulated
  faithfully without synthetic intraday paths (`EXECUTION_REALISM_AUDIT.md`).
- **Volatility expansion after a decline.** Volatility rises after falls (the leverage effect,
  present in the Phase 3 GJR volatility model). A volatility-adjusted stop widens just after a
  crash and re-entry thresholds based on volatility delay re-entry. Both are design choices to
  test, not defaults.
- **Overnight gaps, halts and liquidity.** A stop order becomes a market order when triggered.
  After an overnight gap it fills at the open, below the stop; in a halt it does not fill at
  all; in a thin market it fills with slippage. `tests/test_p4_demos.py` checks that the
  demonstration fills a 30% gap at the gap price, not at the 10% stop.
- **Stop-market versus stop-limit.** Stop-market guarantees an exit, not a price. Stop-limit
  guarantees a price, not an exit, and can leave the position open through a crash. Neither
  bounds the loss.
- **Slippage and delayed liquidation.** In stress, spreads widen and depth thins. Phase 4's
  liquidity model (Phase 3 `LiquiditySpec`) should apply to forced exits.
- **Repeated stop-outs, whipsaw and missed recoveries.** These are the main costs and must be
  measured separately (`EXPERIMENTAL_DESIGN.md` §6).

### 4.2 Hard full liquidation versus gradual exit

Full liquidation on a valid trigger is preferable when:

- the trigger is **information**, not noise: a thesis condition has failed, a fraud or a
  delisting risk is disclosed, a covenant is breached;
- the remaining position has **no expected return** left and carries tail risk (impairment);
- an **external constraint** is binding (a personal maximum loss, a margin call).

Gradual reduction is preferable when the trigger is a **noisy price signal**: a fixed fraction
of the position per trigger level lowers whipsaw cost and the regret of selling at the low,
at the price of more trades and a slower response. Progressive reduction (rule 15) is the
continuous version and is a CPPI-like convex rule.

### 4.3 Are stop-loss and take-profit symmetric?

No. Under i.i.d. returns both cost the premium for the time spent out. With momentum, a stop
on losers helps and taking profits on winners hurts (it sells what is still going up); with
mean reversion it is the reverse. A rule that is "symmetric" in price terms (exit at −10% or
+10%) is a bet that returns are *neither* persistent nor reverting in a particular way. Taxes
add a further asymmetry: realising losses is valuable and realising gains is costly in a
taxable account (Constantinides 1983). The default in Phase 4 is: no take-profit rule unless a
valuation or thesis condition justifies one; stops only as constraints or on assets with
evidence of persistence.

## 5. Re-entry

A stop without a re-entry rule is an exit from the asset forever. Options:

| Re-entry rule | Logic | Risk |
|---|---|---|
| Immediate | stop was noise; get back in | re-enters into continuing decline; pays costs twice |
| Fixed cooldown | wait `k` sessions, then re-enter | arbitrary; misses V-shaped recoveries |
| Price-recovery threshold | re-enter after a rise of `u` from the low | buys back higher than sold (the "gap loss") |
| Trend confirmation | re-enter when the trend signal turns positive | same as above, delayed further |
| Signal reset | re-enter when the original forecast is positive again | needs a forecast; best when the forecast is what was wrong |
| New fundamental evidence | re-enter on information | needs a thesis process |
| Revised valuation | re-enter when price < new value estimate | value estimate error |
| Permanent abandonment | never re-enter this thesis | gives up a recovery; avoids repeated losses on a broken idea |

The economic cost of a stop is the sum of three measurable items:

1. **Whipsaw cost**: for each stop followed by re-entry, the re-entry price minus the exit
   price, plus two-way costs.
2. **Missed recovery**: for exits without re-entry within `H` sessions, the asset's return
   over `H` after exit (when positive).
3. **Loss avoided**: the asset's return over `H` after exit (when negative).

A stop is worth having, for return purposes, only if (3) exceeds (1) + (2) on average after
costs; Philosophical Economics' 3–4:1 ratio of whipsaws to captured downturns shows how high
that bar is.

## 6. Conflicting policies and a decision hierarchy

### 6.1 Conflicts

| Conflict | Example | Resolution principle |
|---|---|---|
| Averaging down vs stopping out | grid buys a level that a stop would sell | they are opposite bets on autocorrelation; never run both on one position |
| Buying dips vs structural decline | "cheaper now" vs "thesis broken" | thesis check before any add; adds only from Holding, never from Reducing |
| Grid vs breakout protection | grid fills on a breakdown | a hard floor that disables the grid and exits |
| Taking profits vs compounding winners | sell +30% vs let momentum run | default: no take-profit without a valuation or thesis reason |
| Target weights vs forced exits | the forecast still says "own it" after a stop | forced exits win; cooldown blocks the target until it ends |
| Positive forecast vs portfolio risk | name forecast good, driver budget exceeded | portfolio constraint wins; size down, not out |

### 6.2 Precedence (highest first)

1. **Hard constraints**: delisting, halts, a personal maximum-loss limit, cash and leverage
   limits. Non-negotiable.
2. **Portfolio risk limits**: driver scenario budgets, gross exposure cap, portfolio drawdown
   rule if one is adopted.
3. **Thesis invalidation**: pre-written conditions; exit regardless of price.
4. **Position-level protective rules**: stops, if adopted for that position.
5. **Target allocation**: forecast-driven target from Layer 3.
6. **Execution policy**: bands, partial adjustment, order type and timing.

Every action is computed from the top down; a lower layer can never undo a higher layer's
decision within the same cycle. The state machine in `POSITION_MANAGEMENT_ARCHITECTURE.md` §3
encodes this order.

### 6.3 Hysteresis

Repeated buy–sell cycles come from a single threshold used for both entry and exit. Three
standard fixes, in increasing complexity:

1. **Separate entry and exit thresholds** (enter at forecast ≥ `a`, exit at forecast ≤ `b`,
   with `b < a`). Phase 3's binary eligibility rule uses one threshold; Phase 3 found that
   forecast-error persistence drives turnover, which is exactly what a gap between `a` and `b`
   addresses.
2. **Minimum holding period or cooldown** after any change.
3. **No-trade band** on weights, sized to costs (math note §7).

## 7. What Phase 4 will test first

Kept: stops as constraints, evaluated by their cost against holding less; a trend-persistence
world where stops have a chance; hysteresis on Phase 3's eligibility rule; separation of
whipsaw, missed-recovery and loss-avoided costs.

Not pursued: optimising stop distances on real price history (forbidden by the brief and by
the standing rule against optimising against observed returns); take-profit rules without a
valuation model; intraday stop triggers until the simulator can represent intraday paths.

## References

Verified this round: Kaminski and Lo (2014), *JFM* 18:234–254; Lo and Remorov (2017), *JFM*
34:1–15; Han, Zhou and Zhu, "Taming momentum crashes: a simple stop-loss strategy", SSRN
working paper; Alpha Architect blog critique of that paper (August 10, 2016); Philosophical
Economics, "Growth and trend: a simple, powerful technique for timing the stock market" (2016);
Cederburg, O'Doherty, Wang and Yan (2020), *JFE* 138(1):95–117.

Standard references (as usually cited, not re-opened this round): Constantinides (1983),
*Econometrica* 51(3):611–636; Faber (2007), "A quantitative approach to tactical asset
allocation", *Journal of Wealth Management* 9(4):69–79; Hurst, Ooi and Pedersen (2017), *JPM*
44(1):15–29; Moreira and Muir (2017), *JF* 72(4):1611–1644; Moskowitz, Ooi and Pedersen (2012),
*JFE* 104(2):228–250; Odean (1998), *JF* 53(5):1775–1798; Shefrin and Statman (1985), *JF*
40(3):777–790.
