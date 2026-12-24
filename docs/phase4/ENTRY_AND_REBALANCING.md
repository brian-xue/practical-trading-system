# Phase 4 — Entry, capital deployment and adjustment speed

Status: research note, 2026-12-24. Covers Parts 4 and 5 of the Phase 4 brief. Evidence
labels as in `MATH_FOUNDATIONS.md`.

## 1. Four different "gradual entry" decisions

The brief's distinction is the most important point in this area. The four cases share a
shape (money goes in over time) and have different economics.

| Case | What is being decided | Economic content | Fair benchmark |
|---|---|---|---|
| A. Investing an existing lump sum gradually | the exposure path over the deployment window | lower average exposure for a while; a bet that prices fall soon, or a regret-reduction device | lump sum invested at once, and a lump sum at the *same average exposure* |
| B. Investing new income as it arrives | nothing: the money did not exist earlier | the cash-flow schedule; DCA is the default and correct | any rule receiving the same flows; compare by terminal wealth and MWR |
| C. Holding cash for future opportunities | the value of an option to buy later | worth something only if future opportunities are better than current ones *and* identifiable | fully invested, with the same opportunity set |
| D. Building a position as confidence changes | exposure as a function of evidence | Bayesian updating; a size that tracks posterior expected return | full size at the final posterior (oracle), and full size at the initial prior |

### Case A, lump sum versus DCA [T, H, S-e]

- Constantinides (1979) shows DCA is dominated for a rational investor: any desired risk
  level can be reached more cheaply by choosing the right static allocation at once.
- Vanguard (Finlay and Zorn 2023, "Cost averaging: invest now or temporarily hold your
  cash?"): lump sum beat three-month cost averaging in about 68% of rolling one-year windows
  for a 100% equity portfolio (MSCI World, 1976–2022), and 61.6–68.1% across the markets
  studied. Median one-year wealth on $100,000: $111,940 lump sum against $109,580 cost
  averaging. Cost averaging still beat holding cash about 69% of the time, and lump sum lost
  most often in the worst 5% of outcomes, which is where regret is greatest.
- Our D6 (σ 16%, 6% premium): lump sum ahead on 59.6% of paths; under a martingale, 46.9%,
  with equal means.
- Maggiulli (Of Dollars and Data, "Even God couldn't beat dollar-cost averaging", 2019):
  buying only at market bottoms with perfect foresight loses to steady DCA of income in more
  than 70% of rolling 40-year US periods from 1920, and in 97% if the buyer misses each bottom
  by two months. This is case B against case C: waiting for dips wastes time in the market.

Conclusion: DCA of an existing sum is a risk and regret choice, not a return choice. A clean
version is "invest at once at the exposure you can live with", and Phase 4 treats DCA-A as an
exposure schedule to be compared with that.

### Case B, new income [T]

DCA of income is the cash-flow schedule. Experiments with contributions must hold the
schedule fixed across strategies and report terminal wealth, TWR and MWR
(math note §8). "Value averaging" (Edleson) changes the schedule by investing more after
falls; it raises MWR in reversal-heavy samples and requires unlimited outside cash, so it
mixes a cash-flow choice with an averaging-down bet.

### Case C, cash reserves for opportunities [T, U]

Holding cash for later has value only when two things hold: expected future opportunities
are better than present ones by more than the premium given up while waiting, and they can be
recognised when they come. Phase 3's selection research showed that recognising good
opportunities requires a forecast with real skill; without one, cash reserves are simply lower
exposure (Maggiulli above). Phase 4 treats cash as a legitimate allocation (Phase 3 decision)
but does not credit it with option value unless the selection layer earns it.

### Case D, evidence-based scaling [T, U]

With a Bayesian posterior `m_t` for an asset's expected excess return and posterior variance
`v_t`, a mean-variance target is `m_t / (γ (σ² + v_t))`. As evidence arrives, `m_t` moves and
`v_t` shrinks; the target rises if the evidence is good. Scaling in is therefore *what a target
does* when confidence grows; it does not need a separate "scaling rule". Two practical cases:

- **Initial partial position followed by more research.** Worth it if the research is likely
  to change the decision and is costly; the starter position earns the premium while waiting.
  This is a value-of-information calculation, close to the Phase 3 selection research.
- **Adding after confirmation (pyramiding).** If confirmation is *price*, it is a momentum
  bet. If confirmation is *fundamental evidence* (a thesis catalyst occurring), it is case D.

### Entry rules by asset type

| Asset | Considerations |
|---|---|
| Broad-market ETF | premium dominates; lump sum is the default for case A; pullback rules are timing bets with weak evidence |
| Sector ETF | higher volatility and trend persistence than the broad market; momentum-confirmed entry has some evidence (sector momentum) |
| Individual stock | idiosyncratic volatility dominates; impairment risk; thesis-driven entry and partial positions make more sense |
| Event-driven position | the event date fixes the horizon; entry timing is set by the information schedule, not by price |

## 2. Adjustment speed: from current holdings to target holdings

The brief's starting rule is partial adjustment:

```
w_post(t) = w_pre(t) + α · (w_target(t) − w_pre(t)),   α ∈ [0, 1].
```

### 2.1 What theory says [T]

- **Constant target, proportional costs.** Optimal: a no-trade band around the target; trade
  to the edge of the band when outside it (Davis and Norman 1990). Band half-width scales like
  `c^{1/3}`; utility loss like `c^{2/3}` (math note §7).
- **Moving target from predictable returns, quadratic costs.** Optimal: partial adjustment
  toward an aim portfolio (Gârleanu and Pedersen 2013). `α = a/λ` rises with risk aversion and
  falls with the cost parameter; the aim portfolio overweights persistent signals.
- **Proportional costs and moving target.** A combination: a band around a moving aim. No
  simple closed form; numerical studies (and practitioner rules such as Carver's position
  buffering) use a band around a smoothed target.

### 2.2 What adjustment speed should depend on

| Factor | Direction | Why |
|---|---|---|
| Forecast strength | faster when the forecast moves a lot of expected return | more to gain per unit traded |
| Forecast uncertainty | slower | noisy targets should be smoothed |
| Signal half-life | slower for fast signals when costs are material; slow signals tolerate slow trading | fast targets reverse before the trade pays (D5) |
| Forecast-error persistence | slower when errors are transient; faster when they persist | Phase 3: transient errors drive turnover |
| Transaction costs | slower, and wider bands | GP and Davis–Norman |
| Volatility | slower in high volatility for the same cost | noise in the target grows; risk of trading into gaps |
| Liquidity | slower when thin | impact costs rise with trade size |
| Current position size | faster to *reduce* oversized positions than to build | asymmetric risk |
| Distance from target | trade only beyond a band; then possibly to the band edge, not the centre | band economics |
| Regime | faster de-risking in stress if a risk limit applies | constraints dominate |
| Expected information arrival | wait before trading if decisive information is due soon (earnings) | value of waiting |

### 2.3 Variants to compare

| Rule | Description | Notes |
|---|---|---|
| Immediate (α = 1) | trade to target every rebalance | the Phase 3 default |
| Constant partial (α < 1) | move a fixed fraction | exponential smoothing of the target |
| Asymmetric | α_buy ≠ α_sell | faster exits for risk, slower entries for confirmation |
| State-dependent | α = f(signal strength, uncertainty, cost) | a tuning surface; risk of over-fitting |
| Event-triggered | trade only after defined events (earnings, filings, thesis catalysts) | matches the information schedule |
| No-trade band | trade only if \|w − target\| > b | b sized to costs (∝ c^{1/3}) |
| Band to edge | when outside the band, trade to its edge | theoretically optimal with proportional costs |
| Calendar | rebalance every k sessions | must average over rebalance-day offsets (timing luck) |
| Threshold | rebalance when any weight drifts beyond b | similar to band |
| Cash-flow-only | rebalance only with new contributions or withdrawals | zero extra turnover; slow |

### 2.4 Does a simple feedback rule capture most of the benefit? [S-e, U]

D5 suggests yes for the cases tried: with a fast signal and 20 bp costs, α = 0.2 earns a net
mean excess return of 3.3% a year against 0.8% at α = 1, and the result changes little between
α = 0.1 and 0.5 (2.6% to 3.3%). The fixed 10-point band lowered net return in 21 of the 24 D5
cells (corrected 2026-12-24: the first version said "every cell"; it raised net return at full
adjustment with 20 bp costs, 0.84% → 0.91% for the fast signal, and by rounding amounts in two
other cells), so band width has to be set from costs and signal speed. The question for the
experiment programme is how close a single tuned α (or a single band) gets to a
Gârleanu–Pedersen aim portfolio across signal half-lives and cost levels, and how sensitive the
tuned value is to misestimating costs. This is Phase 4's first recommended experiment
(`DECISION_MEMO_FIRST_EXPERIMENTS.md`).

### 2.5 Connection to Phase 3 findings

- Phase 3 found turnover tracks forecast-error persistence. Partial adjustment and hysteresis
  are the natural treatments, and they can be measured on the existing M3.2 environments by
  wrapping existing target policies.
- Phase 3's Kelly-versus-linear comparison was "better by margin" at 5 bp and "equivalent" at
  20 bp. Kelly's targets change more from one rebalance to the next; with partial adjustment,
  the cost penalty on the more volatile target may shrink. This is a direct test of whether a
  Phase 3 ranking depends on immediate adjustment.
- Phase 3 rebalanced every 5 sessions at a fixed offset. A rebalancing-frequency experiment
  must vary the offset to remove timing luck before drawing conclusions about frequency.

## References

Verified this round: Finlay and Zorn (2023), Vanguard; Maggiulli (2019), Of Dollars and Data;
Hoffstein, Faber and Braun (2020), SSRN.

Standard references (as usually cited, not re-opened this round): Constantinides (1979),
"A note on the suboptimality of dollar-cost averaging as an investment policy", *JFQA* 14(2):
443–450; Davis and Norman (1990); Gârleanu and Pedersen (2013); Edleson, *Value Averaging*
(1991; 2006 edition, Wiley); Carver, *Systematic Trading* (2015) and *Advanced Futures Trading
Strategies* (2023) on position buffering; Rozeff (1994), "Lump-sum investing versus dollar-
averaging", *JPM* 20(2):45–50.
