# Phase 4 — Academic and practitioner literature review

Status: research note, 2026-12-24.

**Verification.** Sources marked **(V)** were opened and read this round; their numbers below
come from that reading. Other entries are standard references cited as they are usually cited,
not re-opened this round; their bibliographic details should be checked before any external
use, and no numbers from them are used in Phase 4 decisions.

**How to read an entry.** Each core source gets eight fields: mechanism, assumptions,
information required, evidence, counterarguments, implementation, relevance to an individual
investor, and when it fails. A trailing verdict says what Phase 4 takes from it.

---

## 1. Dynamic portfolio choice and transaction costs

### Merton (1969, *REStat* 51(3):247–257; 1971, *JET* 3(4):373–413)
- **Mechanism:** with constant investment opportunities and CRRA utility, the optimal risky
  share is constant: `w* = (μ − r) / (γσ²)`.
- **Assumptions:** frictionless continuous trading, known constant parameters, no costs.
- **Information:** μ, σ, r, risk aversion γ.
- **Evidence:** a theoretical benchmark; foundation of constant-mix investing.
- **Counterarguments:** μ is not known; estimation error dominates (Barberis 2000); continuous
  rebalancing is impossible and costly.
- **Implementation:** periodic rebalancing to a fixed weight.
- **Individual relevance:** high as a reference; the "right" weight is mostly a risk-tolerance
  choice because μ is uncertain.
- **Fails when:** parameters change, returns are predictable, or costs matter.
- **Verdict:** the baseline that every Phase 4 rule must beat on a fair comparison.

### Magill and Constantinides (1976, *JET* 13(2):245–263); Constantinides (1986, *JPE* 94(4):842–862); Davis and Norman (1990, *Math. OR* 15(4):676–713)
- **Mechanism:** with proportional costs the optimal policy is a **no-trade region** around the
  Merton weight; trade only to its boundary.
- **Assumptions:** one or two assets, constant parameters, proportional costs, infinite horizon.
- **Information:** as Merton plus the cost rate.
- **Evidence:** analytical and numerical. Constantinides (1986) finds costs have a first-order
  effect on trading but only a second-order effect on the liquidity premium investors demand.
- **Counterarguments:** multi-asset regions are hard to compute; parameters uncertain.
- **Implementation:** threshold/band rebalancing; band width ∝ `c^{1/3}` asymptotically
  (Rogers 2004; Janeček and Shreve 2004, *Finance Stoch.* 8(2):181–206).
- **Individual relevance:** high; bands are simple and save costs.
- **Fails when:** the band is set without regard to costs or volatility.
- **Verdict:** supports Experiment 1 (bands and hysteresis).

### Gârleanu and Pedersen (2013, *JF* 68(6):2309–2340)
- **Mechanism:** with predictable returns and quadratic costs, trade partway toward an **aim
  portfolio**, a weighted average of current and future Markowitz portfolios; persistent signals
  get more weight.
- **Assumptions:** linear factor dynamics, mean-variance objective, quadratic costs.
- **Information:** forecasts and their decay rates; cost model; covariance.
- **Evidence:** analytical; empirical application to commodity futures shows higher net Sharpe
  than myopic rules.
- **Counterarguments:** quadratic costs fit impact better than spreads; signal decay must be
  estimated; mean-variance per period.
- **Implementation:** `x_t = x_{t-1} + (a/λ)(aim_t − x_{t-1})`.
- **Individual relevance:** medium; the *idea* (smooth toward a slow-moving target) is cheap
  to use.
- **Fails when:** decay rates are misestimated; costs are mostly fixed or proportional.
- **Verdict:** the theoretical reference for Experiment 1's partial-adjustment arm.

### Barberis (2000, *JF* 55(1):225–264)
- **Mechanism:** parameter uncertainty about predictability reduces optimal timing exposure.
- **Verdict:** estimation risk argues for slow adjustment and shrinkage toward static weights.

## 2. Rebalancing, diversification returns and volatility pumping

### Booth and Fama (1992, *FAJ* 48(3):26–32); Willenbrock (2011, *FAJ* 67(4):42–49)
- **Mechanism:** a rebalanced portfolio's compound return exceeds the weighted average of its
  assets' compound returns because portfolio variance is lower ("diversification return").
- **Verdict:** a property of geometric averaging, not extra expected wealth (math note §5).

### Cuthbertson, Hayley, Motson and Nitzsche (2015, working paper) **(V)**
- **Mechanism:** separates diversification return (lower variance raises compound growth) from
  "rebalancing return" (path effects relative to buy-and-hold).
- **Assumptions:** general; shows the comparison benchmark matters.
- **Information:** none beyond weights.
- **Evidence:** the claimed rebalancing premium largely reflects the choice of benchmark and
  the dispersion of asset growth rates; under a random walk, rebalancing does not raise expected
  terminal wealth relative to buy-and-hold.
- **Counterarguments:** under mean reversion rebalancing helps; under momentum it hurts.
- **Implementation:** none needed; it is an accounting clarification.
- **Individual relevance:** high, as protection against marketing claims.
- **Fails when:** —
- **Verdict:** rebalancing is a risk tool; Phase 4 does not treat it as a return source.

### Dempster, Evstigneev and Schenk-Hoppé (2007, *Quant. Finance* 7(2):151–160) **(V)**
- **Mechanism:** with stationary returns, constant-proportion strategies grow faster than any
  single asset's growth rate ("volatility-induced growth").
- **Assumptions:** **stationary** asset returns (each asset's price relative is i.i.d. or
  stationary), no costs.
- **Evidence:** theorem; holds in the model.
- **Counterarguments:** stationarity of price relatives is strong; with drift dispersion and
  trends the result can reverse relative to a holding that happens to trend up.
- **Individual relevance:** medium; explains why rebalancing among similar, imperfectly
  correlated assets raises median growth.
- **Fails when:** an asset trends away permanently; costs; correlation rises in stress.
- **Verdict:** consistent with D2: higher *median* growth, not higher *mean* wealth.

### Granger, Greenig, Harvey, Rattray and Zou (2014, "Rebalancing risk", SSRN) **(V)**; Man Group, "Strategic rebalancing" **(V)**
- **Mechanism:** rebalancing is short a straddle on relative performance: it sells winners, so
  it loses in persistent trends.
- **Evidence:** Man's analysis (1960–2017, 60/40) reports a deeper drawdown for monthly
  rebalancing than for buy-and-hold in the 2008 crisis (about 5 percentage points); trend-based
  "strategic" rebalancing reduces that.
- **Counterarguments:** results depend on the trend rule; out-of-sample periods are short.
- **Individual relevance:** high for anyone who rebalances a stock/bond mix.
- **Fails when:** trend overlay whipsaws.
- **Verdict:** supports treating rebalancing frequency as a trend-exposure decision.

### Hoffstein, Faber and Braun (2020, "Rebalance timing luck", SSRN) **(V)**
- **Mechanism:** the date on which a calendar rule rebalances changes results materially.
- **Evidence:** large dispersion of outcomes across rebalance offsets for the same strategy.
- **Implementation:** tranching across offsets, or averaging results over offsets.
- **Verdict:** every Phase 4 frequency comparison must average over offsets.

### Cover (1991, *Math. Finance* 1(1):1–29); Fernholz (2002, *Stochastic Portfolio Theory*, Springer)
- **Mechanism:** universal portfolios asymptotically match the best constant-rebalanced
  portfolio in hindsight; SPT shows diversity-weighted portfolios beat cap-weighting when market
  diversity is stable.
- **Assumptions:** Cover: none on the price process, but the guarantee is asymptotic and
  regret grows with the number of assets; SPT: stable market diversity and sufficient volatility.
- **Evidence:** theory; empirical SPT results rely on small-cap tilts.
- **Individual relevance:** low for Phase 4; convergence is too slow and the edge is a size
  tilt.
- **Verdict:** deprioritised.

## 3. Portfolio insurance and convex rules

### Perold and Sharpe (1988, *FAJ* 44(1):16–27)
- **Mechanism:** classifies buy-and-hold (linear), constant mix (concave) and CPPI (convex);
  convex rules win in trends, concave rules in oscillation; neither dominates.
- **Verdict:** the organising principle of the taxonomy.

### Black and Jones (1987, *JPM* 14(1):48–51); Black and Perold (1992, *JEDC* 16(3–4):403–426)
- **Mechanism:** CPPI exposure `m(W − F)` protects a floor in continuous trading.
- **Counterarguments:** gap risk breaks the floor; after a fall the portfolio can be "cash
  locked" and miss the recovery.
- **Verdict:** a capital-preservation tool, studied only as a constraint.

### Dybvig (1988, *RFS* 1(1):67–88) **(V)**
- **Mechanism:** path-dependent strategies are inefficient: the same payoff distribution is
  available more cheaply with a path-independent payoff.
- **Evidence:** worked examples (stop-loss and lock-in strategies "throw away" value).
- **Individual relevance:** high as a test: a dynamic rule that only reshapes the payoff
  distribution costs money relative to the cheapest way of getting that distribution.
- **Verdict:** supports exposure-matched benchmarks in every comparison.

## 4. Stops and trend rules

See `STOPS_AND_REENTRY.md` for detail.

| Source | V | Mechanism | Evidence | Critique | Verdict |
|---|---|---|---|---|---|
| Kaminski and Lo (2014), *JFM* 18:234–254 | V | stopping premium depends on autocorrelation | negative under random walk; positive with momentum/regimes; some monthly rules helpful on S&P futures 1993–2011 | in-sample; rule choice | foundation for Experiment 2 |
| Lo and Remorov (2017), *JFM* 34:1–15 | V | adds costs and serial correlation | tight stops hurt by costs | individual stocks; sample | costs must be in every stop test |
| Han, Zhou and Zhu (SSRN) | V | 10% stops on momentum legs | crash losses cut sharply; Sharpe more than doubles | Alpha Architect: micro-caps, no costs, idealised fills | special case of persistence |
| Faber (2007), *JWM* 9(4):69–79 | | 10-month MA timing | lower drawdowns, similar return pre-2007 | post-publication weaker; whipsaws | published series only |
| Philosophical Economics (2016) | V | trend rule economics | whipsaw ≈ 6% each; 3–4 whipsaws per captured downturn | — | measures cost structure |
| Moskowitz, Ooi and Pedersen (2012), *JFE* 104(2):228–250 | | time-series momentum | positive across futures | weaker since ~2010; crowding | persistence exists in some markets |
| Hurst, Ooi and Pedersen (2017), *JPM* 44(1):15–29 | | century of trend following | positive in most decades | AQR is a trend manager | supportive with conflict of interest |

## 5. Volatility management

| Source | V | Mechanism | Evidence | Critique | Verdict |
|---|---|---|---|---|---|
| Moreira and Muir (2017), *JF* 72(4):1611–1644 | | scale exposure by 1/variance | spanning alphas across factors | in-sample combination weights | fragile |
| Cederburg, O'Doherty, Wang and Yan (2020), *JFE* 138(1):95–117 | V | real-time implementation | 72 of 103 strategies have *lower* CER than unmanaged, despite 77 positive alphas | — | do not expect vol scaling to add return |
| Harvey et al. (2018), *JPM* 45(1):14–33 | V | vol targeting stabilises risk | reduces tail events and vol of vol for risk assets, especially equities and credit; small effect on Sharpe | — | risk-control tool, not return |

## 6. Grid trading, mean reversion and market making

| Source | V | Mechanism | Evidence | Critique | Verdict |
|---|---|---|---|---|---|
| Chen, Chen and Jang, arXiv 2506.11921 | V | dynamic grid resets on breakout | backtests (crypto) | backtest-only; no matched-exposure benchmark | does not change D3 conclusions |
| Gatev, Goetzmann and Rouwenhorst (2006), *RFS* 19(3):797–827 | | pairs trading | positive 1962–2002 | Do and Faff (2010), *FAJ* 66(4):83–95: profits declining | mean reversion decays |
| Avellaneda and Lee (2010), *Quant. Finance* 10(7):761–782 | | residual mean reversion | positive before 2007, weaker after | regime-dependent | not a retail edge |
| Ho and Stoll (1981), *JFE* 9(1):47–73; Avellaneda and Stoikov (2008), *Quant. Finance* 8(3):217–224 | | market maker earns spread, manages inventory | theory | needs queue priority, fast cancels | explains why retail grids are not market making |
| Lehmann (1990), *QJE* 105(1):1–28; Jegadeesh (1990), *JF* 45(3):881–898 | | short-term reversal | positive gross | costs absorb most; Stage 2 frozen reversal | not pursued |
| Poterba and Summers (1988), *JFE* 22(1):27–59 | | long-horizon mean reversion | weak, sample-dependent | small effective sample | insufficient for a grid |

## 7. Entry, DCA and cash flows

| Source | V | Finding |
|---|---|---|
| Constantinides (1979), *JFQA* 14(2):443–450 | | DCA dominated for a rational investor |
| Rozeff (1994), *JPM* 20(2):45–50 | | lump sum beats DCA historically |
| Vanguard, Finlay and Zorn (2023) | V | lump sum beat cost averaging in about 68% of rolling 1-year windows; cost averaging beat cash in about 69% |
| Maggiulli (2019), Of Dollars and Data | V | perfect-foresight dip buying loses to steady DCA of income in more than 70% of 40-year periods |
| Edleson, *Value Averaging* (1991) | | invests more after falls; needs outside cash |
| Dichev (2007), *AER* 97(1):386–401 | | investors' dollar-weighted returns trail buy-and-hold returns because of flow timing |

## 8. Behavioural finance

| Source | Finding | Phase 4 use |
|---|---|---|
| Shefrin and Statman (1985), *JF* 40(3):777–790 | disposition effect | entry-price anchoring is a bias, not a rule |
| Odean (1998), *JF* 53(5):1775–1798 | investors sell winners early; the winners they sell outperform the losers they keep | argues against take-profit habits |
| Barber and Odean (2000), *JF* 55(2):773–806 | active retail traders underperform by trading too much | turnover is the first enemy |

## 9. Regimes and predictability

| Source | Finding | Phase 4 use |
|---|---|---|
| Ang and Bekaert (2002), *RFS* 15(4):1137–1187 | regime switching changes optimal allocation, mostly through correlation in bad regimes | regime DGP for stop tests |
| Lo and MacKinlay (1988), *RFS* 1(1):41–66 | weekly index returns positively autocorrelated in 1962–1985 | autocorrelation is time-varying and small |

## 10. Optimal execution and control

| Source | Use |
|---|---|
| Bertsimas and Lo (1998), *JFM* 1(1):1–50; Almgren and Chriss (2001), *J. Risk* 3(2):5–39 | execution scheduling with impact; separate from position management |
| Korn (1998), *Finance Stoch.* 2(2):85–114 | impulse control with fixed costs: trade back to an inner target |
| Kuhn and Luenberger (2010), *Quant. Finance* 10(2):221–234 | log-optimal portfolios lose little with infrequent rebalancing |

## 11. Practitioner sources consulted

| Source | What it adds | Caution |
|---|---|---|
| AQR (trend, rebalancing, vol targeting) | long samples, careful costs | manager conflicts |
| Newfound Research (timing luck, tranching, trend) | rigorous rebalancing analysis | — |
| Rob Carver (*Systematic Trading*, *Advanced Futures Trading Strategies*, blog) | position buffering; forecasts → positions; cost-aware rules | futures focus |
| Alpha Architect | critiques of backtests (Han, Zhou and Zhu) | — |
| Philosophical Economics | anatomy of trend-rule whipsaws | US equity sample |
| Vanguard | lump sum vs DCA | long-only, index investors |
| Of Dollars and Data | DCA vs timing | US sample |
| Moontower (V) | essays on volatility drag, rebalancing and arithmetic versus geometric returns | conceptual |
| Quantpedia, Allocate Smartly | strategy catalogues and tactical allocation trackers | backtest-heavy; selection bias |
| ReSolve | adaptive allocation, rebalancing | backtest-heavy |

## 12. Negative results collected

1. Rebalancing does not raise expected terminal wealth under random walks (Cuthbertson et al.).
2. Path-dependent strategies are inefficient relative to their payoff distribution (Dybvig).
3. Stop-losses lower expected return under random walks (Kaminski and Lo).
4. Real-time volatility management lowers certainty-equivalent returns in most cases
   (Cederburg et al.).
5. Trend rules lose about 6% on each whipsaw and whipsaw three to four times per captured
   downturn (Philosophical Economics).
6. Pairs and residual mean-reversion profits decay (Do and Faff; Avellaneda and Lee).
7. DCA of a lump sum loses to lump sum about two-thirds of the time (Vanguard).
8. Perfect-foresight dip buying loses to steady DCA of income (Maggiulli).
9. Retail investors' timing lowers dollar-weighted returns (Dichev; Barber and Odean).
10. Calendar rebalancing results depend on the rebalance date (Hoffstein, Faber and Braun).
