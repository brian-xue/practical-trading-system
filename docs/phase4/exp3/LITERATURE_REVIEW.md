# Experiment 3: literature and practitioner review

Status: Phase 4 Experiment 3, 2026-12-28. Extends `../VOLATILITY_HARVESTING_AND_GRIDS.md`,
`../MATH_FOUNDATIONS.md`, `../ENTRY_AND_REBALANCING.md` and `../STOPS_AND_REENTRY.md` (earlier
Phase 4 notes) and Experiments 1 and 2.

**Evidence labels.** **T** theory (a theorem under stated assumptions); **E** empirical evidence from
an independent or peer-reviewed study; **P** practitioner research or experience (firm research,
blogs, documented trading); **U** unsupported claim (marketing, illustrative numbers, no data).
"Checked" means the page or abstract was read for this note on the date given; "found" means the
link was located but its content is described from the abstract or a secondary source.

## 1. What the earlier Phase 4 notes already established

* Volatility harvesting under GBM is a log-growth (median) effect with a lower arithmetic mean;
  the "rebalancing premium" is not a source of expected excess wealth (`../MATH_FOUNDATIONS.md`).
* Grids are short convexity; the profit of the grid comes from oscillation and is lost on trends
  (`../VOLATILITY_HARVESTING_AND_GRIDS.md`).
* Experiment 1: rebalancing frequency and bands are a cost-control problem; no band or asymmetry
  rule added return. Experiment 2: exits and stops add value only with persistent (momentum-like)
  structure; re-entry matters as much as exit; active-drawdown fallback was the one robust
  breakdown response.

Experiment 3 asks the converse of Experiment 2: whether **buying weakness** (the opposite of a stop)
has a defensible source of value.

## 2. Academic results and their assumptions

| Topic | Source | Result | Assumptions that matter | Label |
|---|---|---|---|---|
| Volatility pumping, Shannon's demon | Luenberger, *Investment Science* (1998), ch. 15; Bouchey, Nemtchinov, Paulsen, Stein (2012), [CFA Institute blog](https://rpc.cfainstitute.org/blogs/enterprising-investor/2012/volatility-harvesting-from-theory-to-practice), checked 2026-12-28 | Rebalancing to fixed weights raises growth by `½ Σw_i σ_i² − ½ w'Σw` over the weighted average of growth rates | IID returns, no costs, growth (median) objective. The blog's coin example has no costs and no backtest; commenters point out that buy-and-hold has the higher mean `1.25^N` | T, P |
| Constant mix vs buy-and-hold vs insurance | Perold and Sharpe (1988), "Dynamic Strategies for Asset Allocation", [FAJ](https://rpc.cfainstitute.org/research/financial-analysts-journal/1988/dynamic-strategies-for-asset-allocation), checked (excerpt) | Constant mix buys as prices fall; it beats buy-and-hold in trendless volatile markets and loses in trending ones; portfolio insurance does the opposite; only buy-and-hold can be held by everyone | Path dependence; no claim of expected excess return | T |
| Rebalancing is an active bet | Huss and Maloney (2017), AQR, ["Portfolio Rebalancing: Common Misconceptions"](https://www.aqr.com/Insights/Research/White-Papers/Portfolio-Rebalancing-Common-Misconceptions), checked (abstract) | Rebalancing is a contrarian, active strategy; the "rebalancing premium" misattributes a diversification and risk effect | — | P |
| What rebalancing achieves | Hayley, Cuthbertson, Nitzsche, Thomas (2016), ["What does rebalancing really achieve?"](https://openaccess.city.ac.uk/id/eprint/13733/1/What%20Does%20Rebalancing%20Really%20Achieve%204-Feb-2016.pdf), checked earlier | Under IID returns rebalancing does not raise expected wealth; any gain over buy-and-hold in expected terms needs mean reversion; the "diversification return" is partly an artefact of comparing geometric means | Separates the median effect from the mean | T, E |
| Rebalancing behaves like a short straddle | Man Group, ["Strategic Rebalancing"](https://www.man.com/maninstitute/strategic-rebalancing), checked earlier | Monthly rebalancing of a 60/40 is equivalent to selling a straddle; it worsened the GFC drawdown by about 5 pp; trend-aware rebalancing improves drawdowns by 2–3 pp | Historical US data; the straddle analogy is exact in the small-move limit | P, E |
| Rebalance timing luck | Hoffstein (Newfound), ["Rebalance timing luck"](https://www.thinknewfound.com/rebalance-timing-luck), checked earlier | Dispersion from rebalance date alone often exceeds 100 bp per year for factor indices; tranching divides it by about N | Shows that path-dependent rules carry large unrewarded noise | P |
| Rebalancing premium in diversified portfolios | Butler (ReSolve), ["The Rebalancing Premium in Risk Parity Portfolios"](https://www.advisorperspectives.com/articles/2020/11/16/the-rebalancing-premium-in-risk-parity-portfolios), checked 2026-12-28 | Synthetic: three uncorrelated zero-return markets give about 0.8% per year from rebalancing (a growth, not a mean, effect); 64 futures markets about 2.5%; bond-heavy mixes negative in about half of bootstraps | Simulations without costs; the author's firm runs these strategies; "premium" is measured in compound growth | P |
| Universal portfolios | Cover (1991), ["Universal Portfolios"](https://isl.stanford.edu/~cover/papers/universal_portfolios.pdf), checked earlier | Without any distributional assumption, an online mixture achieves the growth of the best constant-rebalanced portfolio in hindsight up to about `½ ln n` per asset | Costs ignored; the benchmark is the best *constant mix*, which itself may be poor; regret bound is asymptotic | T |
| Online portfolio selection | Li and Hoi (2012), [survey, arXiv 1212.2129](https://arxiv.org/abs/1212.2129), found | "Follow the loser" (mean-reversion) online algorithms report large frictionless backtest gains; the survey itself flags transaction costs and market impact as open issues (not checked here how much survives) | Daily data, frictionless backtests | E (weak) |
| Stochastic portfolio theory | Fernholz and Karatzas, ["Stochastic Portfolio Theory: an Overview"](https://www.math.columbia.edu/~ik/FernKarSPT.pdf), checked earlier | Excess growth rate `γ* = ½(Σπ_i a_ii − π'aπ) ≥ 0`; relative arbitrage over the market portfolio is possible if the market stays diverse and volatility stays bounded below | Many assets, diversity condition, relative (not absolute) arbitrage; no single-asset analogue | T |
| Kelly growth | Thorp (1975/2006), MacLean, Thorp and Ziemba (2010), "Good and bad properties of the Kelly criterion", found | Kelly maximises long-run median growth; with parameter error, over-betting is costly and fractional Kelly is safer | Known or well-estimated edge; growth objective | T |
| Mean-reverting prices | Poterba and Summers (1988), "Mean reversion in stock prices", found | Some negative autocorrelation at multi-year horizons in index returns, statistically weak | Long horizons, few independent observations | E (weak) |
| OU optimal trading | Bertram (2010), "Analytic solutions for optimal statistical arbitrage trading" (Physica A), found; Leung and Li (2015), [arXiv 1411.5062](https://arxiv.org/abs/1411.5062), checked earlier; Lipton and López de Prado (2020), ["A closed-form solution for optimal mean-reverting trading strategies"](https://arxiv.org/pdf/2003.10502), checked earlier | Explicit optimal entry, exit and stop levels for an OU spread with costs (Leung–Li as optimal stopping with discounting; Lipton–López de Prado maximising Sharpe) | Known, constant OU parameters; the spread is observed; Lipton–López de Prado exclude jumps and costs in the main model | T |
| Costs and no-trade regions | Davis and Norman (1990); Gerhold, Muhle-Karbe, Schachermayer, ["Asymptotics and duality for the Davis–Norman problem"](https://arxiv.org/pdf/1010.0627), checked earlier | Optimal policy is a no-trade band around the frictionless weight, width ∝ κ^{1/3}, welfare loss ∝ κ^{2/3} | GBM, CRRA, proportional costs | T |
| Impulse control, optimal stopping | Øksendal and Sulem, *Applied Stochastic Control of Jump Diffusions*; Leung and Li (above) | Fixed or minimum costs turn the problem into impulse control with discrete jumps to a target | Model known | T |
| Pairs trading | Gatev, Goetzmann, Rouwenhorst (2006), ["Pairs Trading: Performance of a Relative-Value Arbitrage Rule"](https://nber.org/papers/w7032), checked 2026-12-28 | Distance-based pairs, 1962–1997, up to 12% annualized excess returns, above a conservative cost estimate | Relative mean reversion between close substitutes, not single-asset reversion | E |
| Pairs trading decays | Do and Faff (2010), ["Does simple pairs trading still work?"](https://econpapers.repec.org/RePEc:taf:ufajxx:v:66:y:2010:i:4:p:83-95), checked 2026-12-28 | Top-20 pairs mean excess return fell from 0.86% a month (1962–88) to 0.37% (1989–2002) and 0.24% (2003–09); up to 70% of the decline attributed to worsening arbitrage risks; strong in the 2000–02 and 2007–09 bear markets | Worked, then mostly stopped working | E |
| Short-term reversal is paid liquidity provision | Nagel (2012), ["Evaporating Liquidity"](https://econpapers.repec.org/RePEc:oup:rfinst:v:25:y:2012:i:7:p:2005-2039), RFS, checked (abstract) | Reversal returns proxy for liquidity-provision returns; they are predictable with VIX and rise sharply in turmoil, when liquidity suppliers withdraw | The return is compensation for bearing inventory risk exactly when it is most dangerous | E |
| August 2007 quant unwind | Khandani and Lo (2007), ["What happened to the quants in August 2007?"](https://web.mit.edu/Alo/www/Papers/august07.html), checked earlier | A short-term contrarian (reversal) strategy lost heavily in a few days as crowded funds deleveraged; reversal profits had fallen for years before | Crowding and forced liquidation | E |
| Market making with inventory | Avellaneda and Stoikov (2008), ["High-frequency trading in a limit order book"](https://math.nyu.edu/%7Eavellane/HighFrequencyTrading.pdf), checked 2026-12-28 | Dealer quotes around a reservation price `s − qγσ²(T−t)` that shifts against inventory; inventory control lowers P&L variance (simulated SD 6.6 vs 12.7) at a small cost in mean | Driftless arithmetic BM, Poisson order flow, earns the spread from other traders' demand | T |
| Adverse selection of resting orders | Albers, Cucuringu, Howison, Shestopaloff (2025), ["The Market Maker's Dilemma"](https://arxiv.org/html/2502.18625v2), checked 2026-12-28 | Fill probability and post-fill return are negatively related: filled maker orders tend to be on the wrong side of the next move | Limit-order-book data; directly relevant to grid limit orders | E |
| Regime switching | Hamilton (1989); Kim and Nelson (1999), *State-Space Models with Regime Switching*, found | Regimes are identified with long delays; filtered probabilities move after the fact | Markov regimes, Gaussian within regime | T |
| Averaging in | Chan, ["Does averaging-in work?"](https://epchan.blogspot.com/2010/01/does-averaging-in-work.html), checked 2026-12-28 | In a one-dip model averaging-in is the mean of "all now" and "all on the dip", so never strictly optimal; useful only as a hedge against not knowing the dip probability | Known final price; illustrative | T (toy), P |

## 3. Practitioner evidence

### 3.1 Successes, with conditions

* **Pairs and relative value worked for decades, then decayed** (Gatev et al.; Do and Faff). The
  mechanism was relative mean reversion between close substitutes, not single-asset reversion, and
  returns depended on arbitrage risk and competition.
* **Short-term reversal pays as liquidity provision** (Nagel): the investor is paid for holding
  inventory that others need to sell, most when markets are stressed. This is the honest version of
  "buy the dip": a risk premium, with crash exposure.
* **Diversified rebalancing** (Butler; Fernholz–Karatzas): growth gains across many imperfectly
  correlated assets, larger than any single-asset effect. Mostly a diversification and growth
  effect; bond-heavy versions were negative in about half of bootstraps.

### 3.2 Failures and temporary successes

* **Slow mean reversion did not survive a correction.** Carver,
  ["Very.... slow... mean reversion ...."](https://qoppac.blogspot.com/2025/03/very-slow-mean-reversion-and-some.html)
  (checked 2026-12-28): the mean-reversion rules in his book used the same day's close for the
  equilibrium (look-ahead); corrected, they show essentially no significant return, and a new
  three-year absolute mean-reversion rule had Sharpe −0.48 (median −0.06 across instruments). He
  proposes paying no more than about a third of the pre-cost Sharpe in costs.
* **Fast mean reversion needs passive fills and suffers adverse selection** (Carver's scalping-bot
  post, same label page, [qoppac mean-reversion posts](https://qoppac.blogspot.com/search/label/mean%20reversion);
  Albers et al.). Zero-cost results looked excellent; costs and realistic stop fills removed them.
* **August 2007** (Khandani and Lo): reversal strategies lost large amounts in days.
* **Retail grid bots.** The 6-month Gate.io BTC grid report
  ([dev.to](https://dev.to/joe_hans_6c082d6c1caf189f/i-ran-a-gateio-btc-grid-bot-for-6-months-real-returns-and-3-fatal-mistakes-2i1p),
  checked earlier) ended roughly flat after fees; its listed mistakes were a range set too tight,
  no drawdown stop, and leverage with funding costs. Figures are illustrative, single account (P/U).

### 3.3 Hidden assumptions in grid-trading reports

1. **"Grid profit" excludes inventory loss.** Bitsgap's own explainer,
   ["When grid trading fails"](https://bitsgap.com/academy/bots/when-grid-trading-fails) (checked
   earlier), shows a bot with **+22.47 USDT grid profit and −16.06% total return**, because about
   215 USDT of inventory lost value. Cryptohopper,
   ["Grid bot P&L: why red doesn't mean losing"](https://www.cryptohopper.com/blog/grid-bot-p-l-why-red-doesn-t-mean-losing-13430)
   (checked earlier), calls the floating loss "paper" while conceding that a range break can sink the
   average. Both are vendor sources (P): they confirm that reported "grid profit" is realized P&L,
   not wealth.
2. **Every touched level fills, in a favourable order within the bar.** Backtests on OHLC bars
   often assume both a buy and a sell fill in one bar. Albers et al. show resting fills are
   adversely selected.
3. **Compounding illusion.** "The Grid Illusion" ([MQL5 blog](https://www.mql5.com/en/blogs/post/775398),
   checked 2026-12-28) warns that backtests compounding lot sizes make small accounts look
   exponential; no data offered (U as evidence, P as a warning).
4. **The range is chosen after the fact** around a period that stayed in range.
5. **Costs, funding and minimum fees** are omitted; leverage is common in crypto and FX grids.
6. **Survivorship of the asset.** Grids and dip ladders on an asset that later delists or is
   permanently repriced (for example LUNA in May 2022) hold maximal inventory at the worst moment.

### 3.4 Retail demonstrations vs institutional practice

Institutional versions of "buying weakness" are (a) rebalancing a diversified policy portfolio,
justified as risk control, increasingly with trend-aware timing (Man); (b) relative-value and
statistical arbitrage across many names with risk limits (Gatev; Do and Faff); (c) market making
with explicit inventory penalties (Avellaneda–Stoikov). None claims that single-asset volatility
alone is a return source. Retail grid and DCA-on-dips material usually reports realized P&L, a
short sample in range, and no matched benchmark.

## 4. What the literature implies for Experiment 3

1. Volatility alone cannot create expected excess wealth (T, robust). Test it as a negative control.
2. Any gain of dip buying or grids over a matched constant mix must come from mean reversion
   (single-asset or relative) or from being paid for liquidity; both carry crash and break risk.
3. Mean reversion in single liquid assets at practical horizons is weak and fragile in the data we
   can cite (Poterba–Summers weak; Carver's correction). The relevant evidence is pairs and
   short-term reversal, which decayed and crashed.
4. Execution matters: limit-order fills are adversely selected; OHLC-bar backtests are biased.
5. Reports must separate realized, unrealized and total wealth, and compare to matched exposure.

## 5. Sources found but not read for this note

Kim, Nelson and Startz (1991) on mean reversion; BIS Bulletin 69 on crypto leverage; Fortune coverage
of the LUNA collapse; Alpha Architect, ["Pairs trading kicks butt"](https://alphaarchitect.com/pairs-trading-kicks-butt/);
Alpha Architect, ["Do you rebalance? You are a market timer"](https://alphaarchitect.com/do-you-rebalance-your-portfolio-you-are-a-market-timer/);
Quantpedia, ["Estimating rebalancing premium in cryptocurrencies"](https://quantpedia.com/estimating-rebalancing-premium-in-cryptocurrencies/);
Robot Wealth, ["Some things just go up if you wait long enough"](https://robotwealth.com/some-things-just-go-up-if-you-wait-long-enough/)
(earlier note: the long-only drift dominates many "mean reversion" backtests); Chen, Chen and Jang
(2025), arXiv 2506.11921 on grid trading. A Cuthbertson et al. volatility-pumping PDF was blocked by
the host's bot protection and was not read.
