# Phase 4 — Mathematical foundations and theoretical limits

Status: research note, 2026-12-24. Branch `research/phase4-dynamic-trading`.
Evidence labels follow Phase 3: **[T]** theorem or derivation, **[S-c]** constructed synthetic
example, **[S-e]** synthetic experiment with many paths, **[H]** historical evidence from the
literature, **[U]** untested.

This note is the reference that the other Phase 4 documents lean on. It answers one question
before any strategy is built: what can a rule that only changes *how much* we hold, and *when*,
achieve at all?

---

## 1. Notation

- One risky asset with price `S_t`, cash with rate `r` (continuously compounded).
- Wealth `W_t`. Risky weight `w_t = (shares_t · S_t) / W_t`.
- A **self-financing** strategy changes holdings only by trading cash for shares; no money is
  added or withdrawn (external contributions are handled separately in §8).
- A **predictable** strategy chooses `shares_t` using information available before the move
  from `t` to `t+1`.
- Discounted price `S̃_t = e^{-rt} S_t`, discounted wealth `W̃_t = e^{-rt} W_t`.

Three different "growth" numbers appear throughout Phase 4. They are not interchangeable.

| Quantity | Formula | What it rewards |
|---|---|---|
| Expected terminal wealth | `E[W_T]` | the average path, including rare large wins |
| Expected log growth | `E[log W_T] / T` | the typical (median) path over long horizons |
| Realized trading profit | sum of closed round trips | nothing by itself; ignores open positions |

Only the first two are economic objectives. The third is accounting, and Part 6 shows it can be
positive while wealth falls.

---

## 2. The one-cycle identity [T]

A stock falls by a fraction `x` (`0 < x < 1`) and then returns to its starting price. A
portfolio holds weight `w` in the stock and `1 − w` in cash earning zero, and rebalances to `w`
once, at the bottom.

1. After the fall: `W_1 = (1 − w) + w(1 − x) = 1 − wx`.
2. Rebalance: hold `w·W_1` in stock and `(1 − w)·W_1` in cash.
3. The recovery from `1 − x` to `1` is a return of `x / (1 − x)`.
4. Final wealth:

```
W_2 = W_1 · [ (1 − w) + w · (1 + x/(1−x)) ]
    = (1 − wx) · (1 + wx/(1−x))
    = 1 + wx/(1−x) − wx − w²x²/(1−x)
    = 1 + [wx − wx(1−x) − w²x²] / (1−x)
    = 1 + (wx² − w²x²) / (1−x)
    = 1 + w(1−w) x² / (1−x)
```

Buy-and-hold with the same starting weight ends at exactly 1, because the price is back where
it started. The identity is checked numerically in `tests/test_p4_demos.py` and in
`docs/phase4/demos/p4_demos.json` (`one_cycle`, maximum error 0.0).

**What makes the gain positive.** Three assumptions, all of which matter:

1. **The path returns to its start.** The gain is a property of this particular path, not of
   the strategy. If the move repeats instead of reversing (a further 20% fall at `w = 0.5`),
   the rebalanced portfolio ends at 0.810 against 0.820 for buy-and-hold: it bought more
   before the second fall.
2. **`0 < w < 1`.** At `w = 0` or `w = 1` there is nothing to rebalance between.
3. **No costs, and cash earns zero.** A round trip at cost `c` per side removes about
   `2c · w(1−w)x` per cycle, which exceeds the gain when `x` is small relative to `c`.

The identity also holds for an up-and-back cycle (`x < 0`): selling after the rise and buying
back after the fall earns the same kind of second-order gain. That symmetry is the first clue:
the gain comes from the *reversal*, not from the fall.

---

## 3. The martingale limit [T]

**Claim.** If the discounted price `S̃_t` is a martingale and the strategy is self-financing
and predictable with bounded holdings, then discounted wealth is a martingale too, so

```
E[W̃_T] = W_0.
```

**Proof sketch.** For a self-financing strategy, `W̃_{t+1} − W̃_t = shares_t · (S̃_{t+1} − S̃_t)`.
Because `shares_t` is known at `t` and bounded, `E[shares_t (S̃_{t+1} − S̃_t) | F_t] = 0`, and
summing over `t` gives the result (a discrete stochastic integral against a martingale is a
martingale).

**What this rules out.** No rule that reacts only to past prices can raise expected discounted
wealth when prices are martingales. This covers constant mix, grids at any spacing, stop-losses,
trailing stops, take-profit rules, averaging down, pyramiding, dollar-cost averaging, value
averaging and any combination of them. The demonstration D0 checks it on 20,000 paths: every
rule ends with mean terminal wealth within two standard errors of 1.000
(`p4_demos.json → martingale`).

**What it does not rule out.**

- It says nothing about the *shape* of the distribution. Rules redistribute wealth between
  paths: a grid in D0 has median 1.014 against 0.961 for buy-and-hold, but a fatter left
  tail relative to its average exposure. Choosing a rule is choosing a distribution, not
  creating money.
- **Unbounded strategies.** Doubling down after every loss (a martingale betting system) can
  appear to beat the limit only by allowing unbounded positions or credit. With any finite
  capital the gain disappears and a small probability of ruin appears. Averaging down without
  an inventory cap is a mild version of this; §6 of the grid note shows the cap binding.
- **Non-martingale prices.** Positive risk premiums, mean reversion, momentum and regime
  persistence all break the assumption. Then the question becomes whether the rule is a good
  *forecast* of that structure, which is a Layer 1 question (forecasting), not a Layer 4
  question (position management).

**The log-growth companion.** Under a martingale, Jensen's inequality gives
`E[log W_T] ≤ log E[W_T] = log W_0`, with equality only for the strategy that never holds the
risky asset. Every exposure to a fair game lowers expected log growth. Rebalancing cannot make
a fair game favourable; it can only lower the variance cost relative to another way of holding
the same asset (§4).

---

## 4. Constant mix, volatility drag and the "rebalancing bonus" [T]

Let the risky asset follow geometric Brownian motion with arithmetic drift `μ` and volatility
`σ`: `dS/S = μ dt + σ dB`. Cash earns `r`.

- Buy-and-hold of the asset alone: expected log growth `g_S = μ − σ²/2`.
- Continuously rebalanced constant weight `w`:

```
g(w) = r + w(μ − r) − ½ w² σ².
```

- Weighted average of the two components' log growth: `w g_S + (1−w) r = r + w(μ − r) − ½ w σ²`.
- Difference (the "rebalancing bonus" or diversification return):

```
g(w) − [w g_S + (1−w) r] = ½ w(1 − w) σ².
```

This difference is positive whenever `0 < w < 1`, but it compares constant mix with a
*weighted average of growth rates*, not with a strategy anyone holds. Buy-and-hold of a
`w / (1−w)` split is not a weighted average of growth rates either: its weight drifts toward
whichever leg grows, and its expected terminal wealth is `(1−w) e^{rT} + w e^{μT}`, which is
*higher* than constant mix's `exp((r + w(μ−r)) T)` when `μ ≠ r` (convexity of the exponential).

**Worked case: zero log drift.** Set `μ = σ²/2`, `r = 0`. The stock's median price stays at its
starting value forever. Constant mix at `w = 0.5` grows at `½ · ½ · σ²/2 = σ²/8` per year: with
`σ = 40%`, 2.0% per year with a flat stock. This is "volatility pumping" (Luenberger 1998;
Dempster, Evstigneev and Schenk-Hoppé 2007). Two facts take the shine off it:

1. The stock in this example has positive *arithmetic* drift `σ²/2 = 8%` per year. Constant
   mix is not creating return from volatility; it converts some of the arithmetic drift that
   was always there into a higher median.
2. Buy-and-hold 50/50 has *higher* expected terminal wealth. Demonstration D2 (10 years,
   5,000 paths, monthly rebalancing) gives mean terminal wealth 1.498 for constant mix
   against 1.631 for buy-and-hold, and a worse 5th percentile (0.420 against 0.560), while the
   median is 1.224 against 1.001. Constant mix trades mean and left tail for median.

**Under an arithmetic martingale** (`μ = r = 0`) constant mix has log growth `−½ w² σ² < 0`:
it loses less, in the typical path, than holding the asset at full weight, but not because it
harvests anything.

Hayley and co-authors (Cuthbertson, Hayley, Motson and Nitzsche 2015 working paper) state the
same conclusion for multi-asset portfolios: rebalancing changes expected growth only through
its effect on portfolio variance, volatility pumping is not a source of excess expected return
unless returns mean-revert, and a fair comparison holds volatility fixed and looks at the whole
terminal-wealth distribution.

---

## 5. Several assets and imperfect correlation [T]

For constant weights `w_i` on assets with log growth `g_i`, variances `σ_i²` and portfolio
variance `σ_p² = wᵀΣw`:

```
g_p = Σ w_i g_i + ½ ( Σ w_i σ_i² − σ_p² ).
```

The bracket is the diversification return (Booth and Fama 1992; Willenbrock 2011). It grows
with the assets' individual variances and shrinks with their correlation. It is the
multi-asset generalisation of §4 and carries the same two caveats:

- It is a statement about expected **log** growth relative to a weighted average of
  constituent growth rates. Expected terminal wealth of a constant-mix portfolio is not higher
  than that of a buy-and-hold portfolio with the same starting weights; under martingales both
  equal the initial wealth.
- It assumes constant parameters. With stress-dependent correlation (correlations rising in a
  sell-off, a feature of the Phase 3 `StressCorrSpec`) the bonus shrinks exactly when the
  rebalancer buys the falling assets.

---

## 6. Rebalancing as a short-volatility position [T, H]

Rebalancing to a constant weight sells after a rise and buys after a fall. Relative to
buy-and-hold, its payoff over one period is a concave function of the price move. Perold and
Sharpe (1988) classify dynamic rules this way:

| Rule | Exposure reacts to a rise by | Payoff vs buy-and-hold | Gains in | Loses in |
|---|---|---|---|---|
| Buy-and-hold | nothing (weight drifts up) | linear | — | — |
| Constant mix | selling | concave (short convexity) | reversals, ranges | trends |
| CPPI `m(W − F)` | buying | convex (long convexity) | trends | ranges, gaps |
| Stop-loss / trend exit | buying back late, selling late | convex if exits are trend-driven | trends with persistence | whipsaws |
| Grid (buy lower, sell higher) | selling | concave, with inventory cap | ranges | trends, breakdowns |

Granger, Greenig, Harvey, Rattray and Zou (2014, SSRN "Rebalancing risk") show that
monthly-rebalanced portfolios behave like buy-and-hold plus a short straddle, so they suffer
in prolonged one-way markets. Later Man Group research ("Strategic rebalancing", data
1960–2017) reports a 60/40 global-financial-crisis drawdown about 5 percentage points deeper
with monthly rebalancing than with buy-and-hold, and finds that a small trend-following sleeve
or trend-aware rebalancing timing recovers part of that. The concave/convex split is the cleanest single way to
classify Phase 4's strategy families: most retail "volatility harvesting" rules are short
convexity, and most "protective" rules are long convexity. Neither earns anything for free;
each is paid when its path shape occurs.

---

## 7. Transaction costs, no-trade regions and partial adjustment [T]

With proportional costs the optimal policy for a constant-target investor is a **no-trade
region** around the target: do nothing inside it and trade to its boundary when outside
(Magill and Constantinides 1976; Constantinides 1986; Davis and Norman 1990; Shreve and Soner
1994). Two asymptotic results are the useful ones (Rogers 2004; Janeček and Shreve 2004):

- The half-width of the region scales like `c^{1/3}` for a cost rate `c`. Doubling costs
  widens the band by only about 26%.
- The utility loss from costs scales like `c^{2/3}`, and the loss from being somewhat off
  target is second order. Being inside a band costs little; trading too often costs a lot.

When the target itself moves because forecasts change, Gârleanu and Pedersen (2013) show that
the optimal trade moves a fraction of the way toward an **aim portfolio**:

```
x_t = (1 − a/λ) x_{t−1} + (a/λ) aim_t,
```

where `a/λ` rises with risk aversion and falls with the cost parameter, and the aim portfolio
puts more weight on persistent signals than on fast ones. This is the formal version of the
partial-adjustment rule in the brief (`w_post = w_pre + α (w_target − w_pre)`), with two
additions: the right `α` depends on costs and risk aversion, and the target itself should be
built from the persistent part of the forecast. Demonstration D5 shows the direction of both
effects in a small synthetic case.

---

## 8. External cash flows and three return measures [T]

When money is added (salary contributions) or withdrawn, three measures diverge:

- **Terminal wealth** depends on contribution timing and amount as well as strategy.
- **Time-weighted return** (TWR) chains sub-period returns and removes the effect of flows; it
  measures the strategy, not the investor's experience.
- **Money-weighted return** (MWR, internal rate of return) weights periods by the money
  invested; it measures the investor's experience and rewards having more money in during
  good periods.

Dollar-cost averaging new income (case B in Part 4 of the brief) is not a strategy choice at
all if the money arrives over time; it is the cash-flow schedule. Phase 4 experiments with
flows must report all three numbers, and must compare strategies that receive the *same* flow
schedule.

---

## 9. Optimal stopping and exits [T]

Selling is an optimal-stopping decision. In a frictionless market with i.i.d. returns and no
new information, the holding decision reduces to the static allocation decision: there is no
"right moment" to sell that depends on past prices, because past prices carry no information
about future returns. Exit rules have value only when one of the following is true:

1. **Returns are predictable from the path** (momentum, regime persistence, mean reversion).
   Kaminski and Lo (2014) formalise this for stop-losses: the stopping premium is
   `Δμ = p_o (r_f − E[r | stopped out])`. Under a random walk with a positive risk premium
   `π`, `Δμ = −p_o π ≤ 0`; with AR(1) momentum of coefficient `ρ` the premium can be positive
   once `ρ` is large relative to the asset's per-period Sharpe ratio; mean reversion makes it
   worse; regime switching helps if the stop detects the bad regime well enough.
2. **Information arrives** that changes the expected remaining return (thesis-based exits,
   Part 9).
3. **The objective is not expected growth**: a drawdown limit, a capital-preservation floor
   or a behavioural commitment. Then a stop is a constraint and is judged by what it costs to
   satisfy the constraint, against the cheaper alternative of simply holding less.
4. **Frictions**: taxes make deferring realised gains valuable (Constantinides 1983), which
   argues against frequent profit-taking in taxable accounts.

---

## 10. What position management can and cannot do

Combining §3–§9:

| Mechanism | Can it raise expected wealth under martingale prices? | What it actually trades |
|---|---|---|
| Rebalancing / constant mix | No [T] | mean and left tail for median; short convexity |
| Grid trading | No [T] | concave payoff with inventory cap; frequent realised gains for rare large unrealised losses |
| Stop-loss / trailing stop | No [T] | convex payoff; small frequent losses (whipsaw) for protection in persistent declines |
| DCA of a lump sum | No [T] | lower average exposure during deployment; less regret, less expected return when the premium is positive |
| Averaging down | No [T]; risk of ruin if uncapped | larger position after losses; short convexity |
| Pyramiding | No [T] | larger position after gains; long convexity |
| Partial adjustment / bands | No gain in expectation without a forecast, but cuts cost per unit of forecast captured [T] | tracking error vs target for lower turnover |

So Layer 4 has two legitimate jobs:

1. **Implement a forecast cheaply.** Bands, partial adjustment and aim portfolios reduce the
   cost of following a moving target. This is where theory says the value is robust.
2. **Shape the outcome distribution to the investor's constraints.** Stops, floors and
   exposure schedules choose which paths win and which lose. They are worth having when they
   enforce a constraint the investor actually holds, at the lowest cost.

Everything else that is claimed for dynamic trading, harvesting volatility, profiting from
fluctuations without a forecast, "the stock always comes back", is either a disguised forecast
about return autocorrelation, or a redistribution of outcomes that looks attractive because the
losses are rare, unrealised or in the future.

---

## References (bibliographic details)

Verified this round (publisher page, SSRN, institutional repository or author page):

- Cuthbertson, K., Hayley, S., Motson, N., Nitzsche, D. (2015). Diversification returns,
  rebalancing returns and volatility pumping. Cass Business School working paper (version
  14 January 2015; City, University of London repository eprint 6304).
- Kaminski, K., Lo, A. W. (2014). When do stop-loss rules stop losses? *Journal of Financial
  Markets* 18, 234–254.
- Lo, A. W., Remorov, A. (2017). Stop-loss strategies with serial correlation, regime
  switching, and transaction costs. *Journal of Financial Markets* 34, 1–15.
- Dempster, M. A. H., Evstigneev, I. V., Schenk-Hoppé, K. R. (2007). Volatility-induced
  financial growth. *Quantitative Finance* 7(2), 151–160.
- Granger, N., Greenig, D., Harvey, C. R., Rattray, S., Zou, D. (2014). Rebalancing risk.
  SSRN working paper.

Standard references, details from the literature as usually cited (not re-opened this round):

- Booth, D., Fama, E. (1992). Diversification returns and asset contributions. *Financial
  Analysts Journal* 48(3), 26–32.
- Constantinides, G. (1983). Capital market equilibrium with personal tax. *Econometrica*
  51(3), 611–636.
- Constantinides, G. (1986). Capital market equilibrium with transaction costs. *Journal of
  Political Economy* 94(4), 842–862.
- Davis, M. H. A., Norman, A. R. (1990). Portfolio selection with transaction costs.
  *Mathematics of Operations Research* 15(4), 676–713.
- Gârleanu, N., Pedersen, L. H. (2013). Dynamic trading with predictable returns and
  transaction costs. *Journal of Finance* 68(6), 2309–2340.
- Janeček, K., Shreve, S. (2004). Asymptotic analysis for optimal investment and consumption
  with transaction costs. *Finance and Stochastics* 8, 181–206.
- Luenberger, D. (1998). *Investment Science*. Oxford University Press (volatility pumping).
- Magill, M., Constantinides, G. (1976). Portfolio selection with transaction costs. *Journal
  of Economic Theory* 13, 245–263.
- Merton, R. C. (1969). Lifetime portfolio selection under uncertainty: the continuous-time
  case. *Review of Economics and Statistics* 51(3), 247–257.
- Perold, A., Sharpe, W. (1988). Dynamic strategies for asset allocation. *Financial Analysts
  Journal* 44(1), 16–27.
- Rogers, L. C. G. (2004). Why is the effect of proportional transaction costs O(δ^{2/3})? In
  *Mathematics of Finance*, Contemporary Mathematics 351, American Mathematical Society.
- Shreve, S., Soner, H. M. (1994). Optimal investment and consumption with transaction costs.
  *Annals of Applied Probability* 4(3), 609–692.
- Willenbrock, S. (2011). Diversification return, portfolio rebalancing, and the commodity
  return puzzle. *Financial Analysts Journal* 67(4), 42–49.
