# Sources of systematic returns

Revision 1, 2026-12-19. Part of the profitability-first review. It answers one question for
each source: where the money comes from, who pays it, and whether an individual with modest
capital, ordinary brokerage access and good programming skills can actually collect it after
costs and taxes.

This is general research, not personal financial or tax advice.

## Tags and sources

- **[E] empirical:** a published measurement. "Checked" means the abstract or the publisher's
  page was read in this review or the previous one. "Not re-checked" means it is cited from
  memory of the paper and should be read before any decision rests on it.
- **[C] calculation:** from `scripts/profitability_calcs.py` (output in
  `ILLUSTRATIVE_CALCULATIONS.md`), using stated assumptions.
- **[A] assumption.** **[I] interpretation.** **[S] speculative.**

Biases to keep in mind for every line below [I]:

- Published results are the ones that worked in-sample (publication bias).
- Fund evidence comes from funds that survived (survivorship).
- Long-run studies mostly come from managers who sell the strategy (selection).
- Most effects shrink after they are published. McLean and Pontiff (2016) find returns 26% lower
  out of sample and 58% lower after publication across 97 predictors [E, checked].
- Many published effects do not survive replication at stricter thresholds. Hou, Xue and Zhang
  (2020) find 64% of 447 anomalies insignificant at 5%, 85% at t = 3 [E, checked]. Jensen,
  Kelly and Pedersen (2023) are more favourable: most factors replicate in direction across
  93 countries, but at smaller sizes [E, checked].

## The baseline: what any investor gets for free

**Arithmetic of active management.** Before costs, the average actively managed dollar earns the
market return; after costs it must earn less (Sharpe 1991, [link](https://web.stanford.edu/~wfsharpe/art/art.htm)
[E, not re-checked]). French (2008) estimates US investors spent about 0.67% of market value a
year on fees and trading in pursuit of beating the market over 1980-2006, and that the typical
investor would have gained about 67 bp a year by switching to a passive market portfolio
([link](https://ideas.repec.org/a/bla/jfinan/v63y2008i4p1537-1573.html)) [E, checked]. SPIVA
year-end 2025: 79% of US large-cap funds trailed the S&P 500 in 2025 [E, checked].

**Individual investors specifically.**
- Households who traded most at a discount broker earned about 10.0% a year net against 17.1%
  for the market, 1991-1996, with average turnover above 80% a year (Barber and Odean,
  [authors' page](https://faculty.haas.berkeley.edu/odean/papers/returns/returns.html)) [E, checked].
- Fewer than 1% of Taiwanese day traders earned predictable positive returns net of fees,
  1992-2006 (Barber, Lee, Liu and Odean 2014,
  [link](https://ideas.repec.org/a/eee/finmar/v18y2014icp1-24.html)) [E, checked].
- The average dollar in US funds and ETFs earned 1.2 points a year less than the funds
  themselves over 2016-2025 because of the timing of buying and selling. The gap was 0.4 points
  for the least volatile fifth of funds and above 2 points for the most volatile (Morningstar
  Mind the Gap 2026, [report](https://www.morningstar.com/content/cs-assets/v3/assets/blt9415ea4cc4157833/blt852a4301adc2f5db/6a7373d51f7b5ae2da78e1e8/US_Mind_the_Gap_2026.pdf))
  [E, checked]. Over 30 years, a 1.2-point gap on a 7% return costs about 29% of final wealth [C].

[I] The first sources of return for an individual are therefore not signals. They are
avoiding costs, avoiding behaviour mistakes and avoiding unnecessary taxes. These are close to
certain, and every active idea below must beat them after its own costs.

## Source by source

Each entry answers: mechanism; who is on the other side; why the investor is paid; why it
persists; risks accepted; evidence after publication and costs; when it fails; whether an
individual can capture it; whether small capital helps; what is needed.

### 1. Equity risk premium

- **Mechanism:** shareholders bear business and economic risk that falls hardest in bad times.
- **Other side:** savers who prefer safer assets; companies issuing equity.
- **Why paid:** compensation for losses that come in recessions and crises [I].
- **Persistence:** it is a risk premium, not a mispricing, so competition does not remove it [I].
- **Risks accepted:** deep drawdowns and long flat periods. Global equities returned 5.2% a year
  real over 1900-2024 against 1.7% for bonds and 0.5% for bills (Dimson, Marsh and Staunton,
  [summary](https://www.jbs.cam.ac.uk/2025/report-stocks-have-far-outperformed-over-the-past-125-years/),
  [UBS yearbook](https://www.ubs.com/global/en/investment-bank/insights-and-data/2025/global-investment-returns-yearbook-2025.html))
  [E, checked]. Single stocks are worse: most US stocks underperformed Treasury bills over their
  lifetime, and the best 4% of stocks account for the net wealth creation (Bessembinder 2018)
  [E, checked].
- **Evidence after costs:** available through index funds at a few basis points a year [I].
- **Fails:** long bear markets, country-specific collapse (the reason for global diversification).
- **Individual access:** full. **Small capital advantage:** none needed; no disadvantage.
- **Needs:** a brokerage account and discipline.

### 2. Diversified systematic risk premia (multi-asset)

- **Mechanism:** holding several premia (equity, term, credit, commodity, carry, trend) whose bad
  times differ, so the portfolio compounds with less drag from volatility.
- **Other side:** as for each component.
- **Why paid:** each component is paid for its own risk; diversification is the only free lunch [I].
- **Persistence:** the premia are risk-based; the diversification benefit depends on correlations
  that change, and correlations rose in crises such as 2022 for stocks and bonds [I].
- **Risks:** correlation breakdown; components with long losing spells; the temptation to lever
  (see section 13).
- **Evidence:** the case is mostly theoretical and simulated; live multi-premia funds had mixed
  results in the 2010s [I, not quantified here].
- **Individual access:** good through ETFs; costs vary by product [I].
- **Small capital:** no advantage. **Needs:** an allocation policy, rebalancing, low-cost products.

### 3. Cross-sectional momentum (stocks and other assets)

- **Mechanism:** under-reaction and herding: recent winners keep winning for months.
- **Other side:** investors who anchor or sell winners early (disposition effect) [I].
- **Why paid:** a behavioural premium plus crash risk: momentum suffers sharp reversals after
  market rebounds [I].
- **Evidence:** documented across asset classes (Asness, Moskowitz and Pedersen 2013,
  [link](https://www.aqr.com/Insights/Research/Journal-Article/Value-and-Momentum-Everywhere))
  [E, not re-checked]. It needs high turnover; Novy-Marx and Velikov (2016) find that strategies
  above about 50% monthly turnover rarely survive costs [E, checked].
- **Fails:** sharp rebounds after crashes.
- **Individual access:** possible through ETFs that tilt to momentum; self-built single-stock
  momentum is turnover-heavy and tax-heavy in a taxable account [I]. Our H-2 found ΔSharpe +0.07
  (p 0.66) on S&P 500 2017-2026 [E, project].
- **Small capital:** small; low market impact, but spreads still bite.

### 4. Time-series momentum, trend following, managed futures

- **Mechanism:** markets trend because information diffuses slowly and investors hedge late [I].
- **Other side:** hedgers, central banks and investors who rebalance against trends.
- **Why paid:** partly behavioural; partly payment for providing liquidity to hedgers; its record
  of gaining in long bear markets makes it valuable as insurance [I].
- **Evidence:** consistently positive in a simulation back to 1880 (Hurst, Ooi and Pedersen 2017,
  [link](https://www.aqr.com/insights/research/journal-article/a-century-of-evidence-on-trend-following-investing))
  [E, checked]. Moskowitz, Ooi and Pedersen (2012,
  [link](https://papers.ssrn.com/abstract=2089463)) document it across futures markets
  [E, not re-checked]. Huang, Li, Wang and Zhou (2020) dispute that it predicts returns asset by
  asset [E, checked]. It underperformed in the 2010s; AQR attributes that to smaller market moves,
  not to decay ([link](https://www.aqr.com/Insights/Research/Journal-Article/You-Cant-Always-Trend-When-You-Want))
  [E, checked; note the source sells the strategy]. Our H-1 on 6 ETFs: ΔSharpe +0.11 (p 0.54),
  +14.9% in 2008 against −16.8% for equal weight [E, project].
- **Risks:** long flat spells, whipsaws in range-bound markets, high fees in funds.
- **Fails:** choppy markets without sustained moves; sudden reversals.
- **Individual access:** two routes. Managed-futures ETFs (simple, fees typically far above index
  funds [I, product fees not checked]); or a self-run trend rule on a handful of liquid ETFs
  (cheap, but in a taxable account it realises gains often).
- **Small capital:** none, except avoiding fund fees. **Needs:** a daily price feed, a few rules,
  discipline through losing years.

### 5. Carry across asset classes

- **Mechanism:** assets with higher yield (currency rates, bond term, commodity roll, dividend
  yield) earn more on average.
- **Other side:** hedgers and investors who pay for safety or liquidity.
- **Why paid:** carry loses in crises and sudden de-risking; it is crash risk [I].
- **Evidence:** positive across asset classes (Koijen, Moskowitz, Pedersen and Vrugt 2018,
  [link](https://www.nber.org/papers/w19325)) [E, checked].
- **Fails:** liquidity crises (carry unwinds).
- **Individual access:** limited without futures or currency accounts; partly available through
  bond term and some ETFs [I].
- **Small capital:** none. **Needs:** futures access and margin management for a real version.

### 6. Value, quality, profitability, defensive

- **Mechanism:** cheap, profitable, stable or low-beta stocks earn more than their risk suggests.
- **Other side:** investors chasing growth stories or lottery-like stocks; investors who cannot
  lever and so buy high-beta stocks instead (Frazzini and Pedersen 2014,
  [link](https://www.nber.org/papers/W16601)) [E, not re-checked].
- **Why paid:** a mix of risk and behaviour; disputed [I].
- **Persistence:** weakened. Value had a long losing run in the 2010s [I]. Post-publication decay
  applies (McLean and Pontiff) [E, checked]. Our A-2 and A-3 found nothing on S&P 500 2017-2026
  [E, project].
- **Fails:** growth-led markets for a decade or more.
- **Individual access:** factor ETFs at moderate fees; tracking error versus the market is large
  and the premium uncertain [I].
- **Small capital:** none. **Needs:** nothing beyond an ETF; self-built versions need
  point-in-time fundamentals, which we have but which have not produced a result.

### 7. Volatility and insurance risk premia

- **Mechanism:** option buyers overpay for protection; sellers earn the difference between
  implied and realised volatility (Carr and Wu 2009) [E, not re-checked].
- **Other side:** hedgers buying insurance.
- **Why paid:** underwriting crash risk. Losses arrive all at once [I].
- **Evidence:** in covered calls the short-volatility part earned a Sharpe ratio near 1.0 while
  carrying about 10% of risk; most return came from the equity exposure (Israelov and Nielsen
  2015, [link](https://rpc.cfainstitute.org/research/financial-analysts-journal/2015/covered-calls-uncovered))
  [E, checked]. Our D-0 timing overlay failed its locked look (OOS R² −9.4%) [E, project].
- **Risks:** hidden tail risk. Short-volatility products have lost most of their value in a day
  [I, February 2018 episode, not re-checked].
- **Individual access:** possible through options, but sizing errors can ruin an account [I].
- **Small capital:** none. **Needs:** options approval, margin, strict size limits.

### 8. Statistical arbitrage and relative value

- **Mechanism:** related prices drift apart and converge (pairs, residual reversal).
- **Other side:** liquidity demanders; investors trading on noise.
- **Why paid:** partly liquidity provision (see 10).
- **Persistence:** competed away for simple versions. Pairs trading earned up to 12% a year excess
  over 1962-1997 (Gatev, Goetzmann and Rouwenhorst, [link](https://nber.org/papers/w7032)) [E,
  checked]; the top 20 pairs' monthly excess return fell from 0.86% (1962-1988) to 0.37%
  (1989-2002) and 0.24% (2003-2009) (Do and Faff 2010,
  [link](https://ideas.repec.org/a/taf/ufajxx/v66y2010i4p83-95.html)) [E, checked]. Our E-RR daily
  residual reversal: gross Sharpe 0.56, net −0.08 to −0.40 [E, project].
- **Fails:** crowded unwinds (August 2007 quant crisis [I, not re-checked]).
- **Individual access:** poor; it needs low costs, fast execution and short selling.
- **Small capital:** low impact, but retail costs and borrow fees dominate [I].

### 9. Event-driven and structural opportunities

- **Merger arbitrage:** about 4% a year excess after costs over 1963-1998, with returns that
  behave like selling index puts (Mitchell and Pulvino 2001,
  [link](https://ideas.repec.org/a/bla/jfinan/v56y2001i6p2135-2175.html)) [E, checked]. It is
  insurance on deal completion.
- **Index changes, spin-offs, forced selling:** the mechanism is non-economic sellers. Evidence
  that the index-inclusion effect has shrunk exists but was not re-checked here [I].
- **Our evidence:** C-1 (8-K agreements and debt) inconclusive with 90% intervals about ±0.4%
  [E, project].
- **Individual access:** possible in small size; deal-by-deal risk; taxes on short holding periods.
- **Small capital:** a real advantage in small deals funds cannot size into [S], but deal research
  is labour-intensive and spreads are wider there.

### 10. Market microstructure and liquidity provision

- **Mechanism:** market makers and reversal traders earn the spread for absorbing order flow.
- **Evidence:** reversal returns behave like the price of liquidity and rise sharply when the VIX
  is high (Nagel 2012, [link](https://www.nber.org/papers/w17653)) [E, checked].
- **Individual access:** structurally unattractive. Professionals have speed, rebates and lower
  costs; retail orders are on the other side of this trade [I].

### 11. Tactical and cross-asset allocation

- **Mechanism:** shift weights by valuation, momentum or macro signals.
- **Evidence:** weak and period-dependent; timing signals mostly fail out of sample [I; our D-0 is
  one example, E, project].
- **Individual access:** easy to implement, hard to profit from; adds turnover and taxes.

### 12. Rebalancing and diversification

- **Mechanism:** keeping fixed risk weights sells what rose and buys what fell; holding several
  imperfectly correlated assets raises long-run compound growth for the same expected return
  (less volatility drag) [I, standard result].
- **Evidence:** the size of any "rebalancing bonus" depends on assets mean-reverting; the reliable
  part is risk control [I].
- **Individual access:** full; can be automated; tolerance bands cut trading and taxes.

### 13. Capital efficiency and leverage

- **Mechanism:** investors who cannot or will not borrow overpay for risky assets; levering a
  diversified low-risk portfolio may give better risk-adjusted returns (Asness, Frazzini and
  Pedersen 2012, [link](https://rpc.cfainstitute.org/research/financial-analysts-journal/2012/leverage-aversion-and-risk-parity))
  [E, not re-checked].
- **Risk:** leverage turns a parameter error into permanent loss. With 17% volatility and a 2%
  true premium, 2x leverage grows slower than cash; even at a 4% premium 2x grows slower than 1x [C].
- **Individual access:** margin loans cost more than institutional financing; futures and some
  ETFs embed cheaper leverage [I].

### 14. Behavioural biases and institutional constraints

- **Mechanism:** benchmark-hugging, career risk, redemption pressure and mandates force
  institutions to sell at bad times or avoid certain holdings [I].
- **Individual access:** an individual has no benchmark, no client redemptions and no career risk,
  so they can hold through drawdowns and hold unpopular assets. This is a real advantage only if
  they actually do it; the measured 1.2-point behaviour gap suggests most do not [E, checked; I].

### 15. Advantages of small capital and flexibility

- **Tax management** (taxable accounts): tax-loss harvesting added about 1.08% a year before
  costs, 0.82% with the wash-sale rule, over 1926-2018 on large US stocks at assumed 15%/35% rates
  (Chaudhuri, Burnham and Lo 2020, [link](https://dspace.mit.edu/handle/1721.1/135992))
  [E, checked]. The benefit is largest in early years and when new cash arrives [I]. Deferring
  gains matters too: under placeholder rates, realising all gains yearly at a 35% short-term rate
  turns 7% pre-tax into 4.55% after tax, against 6.50% for buy and hold [C].
- **No capacity limit** in small, illiquid assets: real, but retail spreads in those assets are wide [I].
- **Patience and no benchmark:** see 14.
- **Speed:** none; an individual is slower than professionals [I].

## Summary table

Words, not scores; reasons are in the entries above.

| Source | What it really is | Evidence after publication and costs | Individual can capture? | Small-capital edge? |
|---|---|---|---|---|
| Equity premium | Risk premium | Strong over a century, with long losing spells | Yes, cheaply | No |
| Multi-asset diversification | Diversification | Sound in theory; correlations unstable | Yes | No |
| Cross-sectional momentum | Behavioural plus crash risk | Real but turnover-heavy | Partly, via ETFs | No |
| Trend / managed futures | Behavioural plus insurance-like | Long record; weak 2010s; disputed asset by asset | Yes, via ETF or simple rules | No (fee saving only) |
| Carry | Crash-risk premium | Broad support | Limited without futures | No |
| Value, quality, defensive | Disputed risk or behaviour | Weakened after publication | Via ETFs | No |
| Volatility selling | Insurance underwriting | Premium exists; tail risk severe | Possible, dangerous | No |
| Stat arb, pairs | Liquidity provision | Decayed for simple rules | Poorly | No |
| Merger and event | Insurance on deals; forced sellers | Modest, put-like | In small size | Possibly, small deals [S] |
| Microstructure | Liquidity provision | Professional domain | No | No |
| Tactical allocation | Timing | Weak | Easy to try, hard to profit | No |
| Rebalancing | Risk control | Reliable as control, small as return | Yes | No |
| Leverage | Amplifier | Helps only with a correct premium | Yes, at higher cost | No |
| Institutional constraints | Patience | Real if the investor holds on | Yes | Yes |
| Tax management | Tax deferral | About 1% a year early, taxable accounts only | Yes | Yes |
