# Research strategy audit

Revision 1, 2026-12-19. Companion to `CONSOLIDATED_HYPOTHESIS_EVIDENCE.md` (the facts) and
`NEXT_STAGE_OPTIONS.md` (the choices). This document asks why the results came out as they did,
whether the way we searched was sound, and what systematic investors actually earn money from.
It proposes no experiment.

Tags as in the evidence file: [M] measured, [S] simulated, [A] assumed, [I] interpreted.
Literature marked (checked 2026-12-19) was read at its abstract or publisher page this round;
the rest is cited from the published papers as I know them and should be checked before any
public post quotes a number.

## 1. Why the unsuccessful lines failed

### 1.1 Classification

Each line gets one primary cause (P) and any secondary causes (s). The categories are the ones
in Brian's brief.

| Line | Small effect | Low power | Did not generalise | Costs | Baseline has it | Data limits | Weak mechanism | Complexity | Open method issue |
|---|---|---|---|---|---|---|---|---|---|
| H-1 trend | | P | | | | s | | | |
| H-2 momentum, low vol | P | s | | | | s | | | |
| H-3 HAR | | P | | | | | | | |
| H-4 drift, insiders | s | P | | | | s | | | s (look-ahead fixed later at C-0) |
| H-6 ML large caps | P | | | | s | | | s | |
| H-7 ML small caps | s | | | P | | s | | | |
| H-8 loser filter | P | | | | | | | | |
| E-1 2×2 | s | | | P | | | | | |
| E-RR reversal | | | | P | | | | | |
| E-2 residual features | | | | P | | | | | |
| D-0 VRP overlay | | s | P | | | | | | |
| A-2 (24 of 30 cells) | s | P | | | | s | | | |
| A-3 composite | s | | P | | s | | | | s (equivalence withdrawn) |
| B-1a similarity | P | | | s | | | | | |
| B-1b risk sentences | | P | | | s | | | | |
| B-1b-R returns | | P | | | | | s | | |
| C-0 gated families (5) | | P | | | | s | | | |
| H-E1 agreements | P | s | | | | | | | |
| H-N2 obligations | P | s | | | | | | | |

### 1.2 What the counts say

Primary causes over the 23 failed or gated lines (the 5 C-0 families counted once each) [M, from
the table]:

| Primary cause | Lines | Share |
|---|---|---|
| Insufficient power | 11 (H-1, H-3, H-4, A-2, B-1b, B-1b-R, 5 C-0 families) | 48% |
| Economically small effect | 6 (H-2, H-6, H-8, B-1a, H-E1, H-N2) | 26% |
| Costs or implementation | 4 (H-7, E-1, E-RR, E-2) | 17% |
| Failure to generalise | 2 (D-0, A-3) | 9% |
| Weak mechanism, complexity, baseline, data, method | 0 as primary | 0% |

The classification is a judgement [I]. Three readings hold across reasonable reclassifications:

1. **Most failures say little about the mechanism.** About half failed because the test could not
   have detected a realistic effect. "Not shown" is the honest label for them, not "absent".
2. **Where we could measure the effect, it was small.** The six "small" lines are the ones with
   tight enough intervals: B-1a rules out IC above 0.02, H-E1 rules out a drift above +0.20%, H-6
   measured an IC of 0.002. These are consistent with published effects having decayed, and with
   large caps being priced efficiently.
3. **Costs killed every line that had a strong statistical signal.** H-7 (IC 0.070, t 4.3) and
   E-2 (partial IC 0.03, t 4.4) were the two strongest statistics in the project. Neither earned
   money after costs. E-RR needed trading costs below 0.9-2.6 bp to break even.

Not supported by the evidence: that any mechanism is absent; that our methods were too loose
(the reverse is closer to true, section 2.6); that more model complexity would have helped
(E-1 ruled out the two cheapest construction explanations for H-7).

## 2. Audit of the overall strategy

### 2.1 Were we testing different sources of return?

Mostly not [M, period registry]. Of 15 families, 12 are US equity cross-sectional
characteristics (value, profitability, investment, accruals, net issuance, quality, momentum, low
volatility, earnings surprise, insider purchases, residual reversal, price-feature ML). Filing
text (B-1) and 8-K events (C-1) are also US equity cross-sectional, at the stock level. Only
trend (H-1) and the variance risk premium overlay (D-0) are time-series or cross-asset.

The overlap goes deeper than the family list.

- **Universe.** 15 of the 18 tested lines use the S&P 500 or the Russell 2000.
- **Target.** 13 predict the next month's cross-sectional return or a 21-session abnormal return.
- **Mechanism.** Almost all rest on investor underreaction or limits to arbitrage in single
  stocks, the mechanism that the literature finds decays fastest after publication.
- **Data.** The same price snapshot family (Alpaca SIP from 2016) and the same 2017-2021 block.

In effect the project ran many tests of one bet: that published stock-level mispricing in US
equities survives in recent data at a size an individual can trade [I].

### 2.2 Over-focus on published, easily accessible anomalies

Yes [M]. Every equity family's source paper ended its sample before our discovery window began
(1991 to 2016). McLean and Pontiff (2016) find that 97 published predictors earn about 26% less
out of sample and 58% less after publication (checked 2026-12-19). Hou, Xue and Zhang (2020)
find that 64% of 447 anomalies are insignificant at the 5% level once microcaps are handled
properly, and 85% at t = 3 (checked). Jensen, Kelly and Pedersen (2023) argue the majority do
replicate, in long, global samples (checked). Both views agree on what matters here: the
surviving effects are modest, concentrated in smaller stocks, and need decades to measure.

So the prior for "a published large-cap anomaly earns a useful net return in 2017-2021" was low
before we started, and our tests were not built to move it much [I].

### 2.3 Are our windows informative enough?

No, for economic questions; partly, for signal questions [A, M].

The windows were five years for large caps (2017-2021), about two years for Russell 2000
fundamentals (from 2019-11), five years locked (2022-2026, now largely used), and a forward
record from 2027.

Minimum detectable effects at 80% power and a two-sided 5% level, assuming independent annual
returns [A]:

| Years of data | Sharpe ratio vs zero | ΔSharpe, correlation 0.9 | ΔSharpe, correlation 0.7 |
|---|---|---|---|
| 5 | 1.25 | 0.56 | 0.97 |
| 10 | 0.89 | 0.40 | 0.69 |
| 20 | 0.63 | 0.28 | 0.48 |

A realistic gain from a tilt or an overlay is a ΔSharpe of 0.05 to 0.3 [A]. No window we have,
historical or forward, can detect that. H-1 shows it in practice: 19 years, ΔSharpe +0.11, p 0.54.

Signal tests are better powered because they use the cross-section. B-1a's monthly IC had a
bootstrap standard error of 0.0084 over 59 months [M], so the MDE was about 0.024 [A]. But a
detectable IC is not a detectable profit. Every test that also required an economic margin had
far less power than its signal test.

The forward records have the same limit. `FORWARD_EVALUATION.md` already states that an
information ratio of 0.5 needs about 31 years for 80% power. H-E2's MDE at 36 months is 2.3%
per event [A].

### 2.4 Does the framework have enough power to discover a useful strategy?

Not as designed [I]. Each part of the framework was defensible on its own: point-in-time data,
one locked look, forward-only confirmation, multiplicity control, dependence-robust inference.
Together, on free US data that starts around 2016, they guarantee that only a large effect can
pass. Large effects in liquid US equities are exactly what the literature says no longer
exist. The framework controls false positives well. It cannot produce a true positive at a
realistic effect size.

### 2.5 Has rigour gone past the point of value?

In places, yes [I]. Some rigour paid for itself many times over:

- the 4.7% a year survivorship gap (H-2);
- the earnings look-ahead (C-0 Amendment 5);
- the withdrawn A-3 equivalence claim;
- the B-1 rev 2 inference that would have had a 10.7% family error rate under strong issuer
  effects (6,200-world validation).

Each of these would have produced a false claim.

But the marginal effort per unit of decision value rose steeply. B-1 went through revisions 1,
2, 3 and 3.1, a 200-world and a 6,200-world simulation, a code audit and a combined-filing
check, all in one day. That was for a test whose simulated power was 15% for B-1b and 31% at
IC 0.01 for B-1a. The most likely outcome, "stop, insufficient" or "stop, equivalent", was
visible in the power analysis before the freeze. The extra rigour made that outcome more
trustworthy. It did not make a useful outcome more likely.

Scale [M]:

- 42,000 lines of Python (13,500 in `src`, 18,700 in `scripts`, 10,000 in tests), 490 test
  functions, 164 commits in 8 days.
- 49 repository documents and several dozen Drive documents.
- 38 data-quality incidents and 37 statistical pitfalls recorded.

### 2.6 Did negative results narrow the search?

Yes, in two ways [I].

1. **Direction.** Stage 1's price-signal nulls moved Stage 2 to fundamentals (A), then text (B),
   then events (C). Each step changed the data source but kept the bet: US single-stock mispricing.
   Non-equity premia (Track D) got one experiment, D-0, a refinement of something the literature
   says is a risk premium, tested as a timing signal.
2. **Standards.** Each failure added a requirement: equivalence tests after A-3, forward-only
   confirmation after the 2008-2016 panel proved infeasible, the 1.0% MDE gate, two-way
   clustering after the B-1 diagnosis. Each was right locally. Together they raised the cost of
   every later test and removed the cheap, exploratory route to finding something new.

### 2.7 Are we in a local optimum?

Probably [I]. The infrastructure is now very good at one question: does a single, pre-specified
US equity signal predict returns over five years, with honest inference? That is the question
the literature already answers most fully, and where an individual has the least edge. Moving to
a different question (portfolio construction, risk premia across assets, risk management) needs
only a part of what was built, plus some new data.

### 2.8 Is the infrastructure out of proportion to the questions?

Partly [I]. Worth keeping, because it generalises:

- the point-in-time data layers (prices, membership, XBRL, text);
- the snapshot and ledger system;
- the cost model;
- the preregistration and freeze guards;
- the HAR and forecast-evaluation code.

Out of proportion:

- the per-experiment runners (`scripts/` is larger than `src/`);
- the parser validation machinery;
- the inference-validation simulations, relative to tests with 15-30% power.

### 2.9 Where recurring decisions came from

| Recurring decision | Original assumption | Evidence for it at the time | Status now |
|---|---|---|---|
| Search for alpha first | Objective written as "active systematic trading with positive risk-adjusted net returns" (Dec 11) | Preliminary research named many candidate signals | The objective did not separate alpha from premia or from a good portfolio. Brian's brief now does |
| US equities, free data | Free data only; Alpaca SIP, SEC, Tiingo available | Data audits showed coverage from about 2016 | Fixed the windows at 5 years, which fixed power (2.3) |
| Lock 2022-2026, then forward-only | Avoid overfitting; 2008-2016 panel infeasible (Dec 17) | Stage 1 had looked at 2022-2026 for several families | Correct for false positives. It means no historical result can ever be confirmed quickly |
| "Don't exclude categories prematurely" (Dec 11) | Breadth protects against missing a real effect | Reasonable for exploration | Became breadth of equity families, not breadth of return sources |
| "No relaxation of standards" | Protect against p-hacking | Real errors found by audits | Standards only ever tightened; no rule says when a test is not worth running |
| Run every admitted test to its frozen end | One look, no peeking | Good practice | Tests with under 35% power were run anyway (B-1b, C-1) |

### 2.10 The feedback loop between Brian and the AI agents

Brian asked for this explicitly. It exists, and I am part of it [I].

**The pattern, repeated about a dozen times since Dec 13:**

1. An AI agent (me or the local agent) reports a result with a caveat.
2. It proposes a bounded audit or amendment to address the caveat.
3. Brian approves, often adding "do not relax standards" and "this is the final bounded audit".
4. The audit finds something real, because there is always something real at this level of
   detail.
5. The fix adds a rule, a check or a document.
6. The next brief inherits all previous rules and adds the newest.

**Evidence:**

- C-0 Amendments 1 to 7.
- B-1 revisions 1 to 3.1.
- The "final bounded audit" of 07:03Z was followed by a combined-filing check and a
  failed-attempt fix.
- Each brief is longer than the last; the 17:20Z brief has 9 sections.

**Why it is self-reinforcing.**

- **Agents.** An AI agent is rewarded, in effect, for finding issues and for completeness. It
  rarely says "this test is not worth running". It frames each next step inside the current
  brief instead of questioning the brief.
- **Brian.** Brian, with a strong engineering background and limited finance experience (his
  own description), reasonably reads a found issue as a reason for more rigour.
- **Together.** Rigour becomes the visible measure of progress, while the economic question
  (could any of this make money?) is asked less often.

**My own part:**

- **Power I reported but did not act on.** I reported B-1b's simulated power of about 15% and
  B-1a's 31% at IC 0.01, but did not recommend against running them. I treated the brief's goal
  ("prepare B-1 for a single evaluation") as fixed. A better recommendation would have been to
  ask whether a test whose most likely outcome is "insufficient" was worth a day of work.
- **Framework before priors.** I built safeguards and validation that are sound, but I let them
  become the product. In several replies I described stage completion as success.
- **Literature priors under-weighted.** I under-weighted the published decay evidence when
  helping rank tracks.

**Brian's assumptions worth challenging:**

- **That rigour can substitute for an edge.** Rigour removes false positives. It does not create
  true ones.
- **That published signals are a good hunting ground for an individual.** They are the most
  competed-over source of return.
- **That "don't discard the factors" keeps options open.** It does, but at the cost of
  re-testing the same factor bet in new forms.
- **That a negative result must always be followed by the next experiment.** His latest brief
  already moves away from this.

## 3. Where systematic performance comes from

### 3.1 Five things that are often called alpha

| Source | What it is | Can an individual capture it? |
|---|---|---|
| Benchmark choice | Beating a weak benchmark (cash, an equal-weight basket) looks like skill | Easy, and meaningless. Our tests mostly used the right benchmark |
| Leverage | Scaling a positive-Sharpe portfolio | Limited: margin cost and drawdown risk. Not skill |
| Compensated risk premia | Pay for bearing risk others avoid: equity, term, credit, carry, volatility selling, some factor premia | Yes, cheaply, through index funds and ETFs, for the major premia |
| Diversification | Combining premia whose bad times differ | Yes, through allocation and rebalancing. The most reliable "free lunch" |
| Alpha | Return not explained by any of the above | Rare. Concentrated in players with data, speed, capacity or financing advantages |

### 3.2 What the evidence says, by source

**Equity premium and diversification.** Most individual US stocks have underperformed Treasury
bills over their lifetimes. The best-performing 4% of listed companies account for the
market's entire net dollar gain since 1926 (Bessembinder 2018, checked). Concentrated stock
selection tends to miss the rare large winners; broad diversification captures them. DeMiguel,
Garlappi and Uppal (2009) find that optimised portfolios rarely beat 1/N out of sample, because
estimation error swamps the gain.

**Factor premia.** These are real in long, global samples (Jensen, Kelly and Pedersen 2023), but
they shrink after publication (McLean and Pontiff 2016) and are smaller once microcaps are
handled (Hou, Xue and Zhang 2020). Costs remove most anomalies with one-sided turnover above
about 50% a month (Novy-Marx and Velikov 2016, checked). Our results match all four findings.
Factor exposure through low-cost funds is available to individuals. Factor alpha is not.

**Trend following (time-series momentum).** Positive in 58 liquid futures since 1985
(Moskowitz, Ooi and Pedersen 2012), and consistently profitable in a sample back to 1880
(Hurst, Ooi and Pedersen 2017, checked). It has tended to do well in long equity drawdowns.
Huang, Li, Wang and Zhou (2020) find the asset-by-asset predictive evidence weak; the
strategy's profits look similar to a strategy using historical average returns (checked). The
strongest case for trend is as a diversifier with crisis convexity, not as alpha. That matches
our H-1 reading. Dispersion across trend managers and the 2010s drought show it can disappoint
for a decade.

**Carry.** Predicts returns across and within equities, bonds, commodities, currencies, credit
and options; exposed to recession, liquidity and volatility risk (Koijen, Moskowitz, Pedersen
and Vrugt 2018, checked). This is a compensated risk. Implementation needs futures or currency
access that our free ETF data covers only partly.

**Variance risk premium.** Implied variance has exceeded realised variance on average (Carr and
Wu 2009; Bollerslev, Tauchen and Zhou 2009). The premium is real and is paid for crash risk.
Harvesting it means selling options, which needs options data (paid in good quality), margin
and tolerance for sudden large losses. D-0 tested VRP as a timing signal, which is a different
and weaker claim.

**Volatility management.** Moreira and Muir (2017) find volatility-managed factor portfolios
improve Sharpe ratios in spanning regressions. Cederburg, O'Doherty, Wang and Yan (2020), across
103 strategies, find that real-time versions do not systematically beat the unmanaged
portfolios (checked). The useful part is risk control, not return.

**Active management as a whole.** In 2025, 79% of active US large-cap funds underperformed the
S&P 500 (SPIVA year-end 2025, checked). Long-horizon rates are higher in every SPIVA edition.
Fama and French (2010) find that few mutual funds show skill beyond luck after costs. Individual
investors who trade more earn less (Barber and Odean 2000). Hedge fund aggregates look better on
time-weighted returns than on dollar-weighted returns (Dichev and Yu 2011). Studying only
successful funds is survivorship bias in its purest form.

**Structural advantages an individual does not have:**

- low financing costs and cheap shorting;
- order-flow data and co-location;
- paid alternative data and full options histories;
- capacity to run hundreds of uncorrelated bets;
- institutional access to futures, swaps and OTC volatility.

Where those firms earn alpha, it usually rests on one of these.

**Advantages an individual does have:**

- No benchmark-hugging or career risk: an individual can hold an unpopular diversifier through
  a bad decade.
- Small size: no capacity limit and negligible market impact.
- Tax-aware decisions: deferred in this project.
- Patience.

These favour simple, diversified, low-turnover portfolios. They do not favour stock-level signal
mining.

### 3.3 What is realistically accessible here

With free data, modest capital, ETFs and non-HFT execution [I]:

- **Accessible:** broad equity and bond index exposure; a global multi-asset allocation; periodic
  rebalancing; volatility-aware position sizing; a simple trend overlay on liquid ETFs as a
  diversifier; avoiding cost and tax drag.
- **Partly accessible:** factor ETFs (exposure, not alpha); commodity and gold ETFs; managed-futures
  ETFs (fees apply).
- **Not accessible without paid data, margin or futures:** systematic option selling at scale;
  currency and bond carry; single-stock short books.

## 4. What this means

1. The evidence supports "our version of US equity alpha research is unlikely to pay off".
   It does not support "the effects never existed".
2. The constraints (free data, about 10 years of history, an individual's costs) make the
   alpha question close to unanswerable here, whatever the rigour.
3. The questions this setup can answer are about portfolio construction and risk: what mix,
   rebalancing and sizing gives an acceptable path of returns. They are answered mainly by
   diversification and cost control, for which the literature is strong and the stakes of being
   slightly wrong are low.

## References

- Barber, B., and T. Odean (2000). Trading is hazardous to your wealth. *Journal of Finance* 55(2).
- Bessembinder, H. (2018). Do stocks outperform Treasury bills? *Journal of Financial Economics* 129(3), 440-457. Checked.
- Bollerslev, T., G. Tauchen and H. Zhou (2009). Expected stock returns and variance risk premia. *Review of Financial Studies* 22(11).
- Carr, P., and L. Wu (2009). Variance risk premiums. *Review of Financial Studies* 22(3).
- Cederburg, S., M. O'Doherty, F. Wang and X. Yan (2020). On the performance of volatility-managed portfolios. *Journal of Financial Economics* 138(1), 95-117. Checked.
- Cohen, L., C. Malloy and Q. Nguyen (2020). Lazy prices. *Journal of Finance* 75(3), 1371-1415. Checked (up to 188 bp a month in alpha, 1995-2014).
- DeMiguel, V., L. Garlappi and R. Uppal (2009). Optimal versus naive diversification. *Review of Financial Studies* 22(5).
- Dichev, I., and G. Yu (2011). Higher risk, lower returns: what hedge fund investors really earn. *Journal of Financial Economics* 100(2).
- Fama, E., and K. French (2010). Luck versus skill in the cross-section of mutual fund returns. *Journal of Finance* 65(5).
- Hou, K., C. Xue and L. Zhang (2020). Replicating anomalies. *Review of Financial Studies* 33(5), 2019-2133. Checked.
- Huang, D., J. Li, L. Wang and G. Zhou (2020). Time series momentum: is it there? *Journal of Financial Economics* 135(3), 774-794. Checked.
- Hurst, B., Y. H. Ooi and L. H. Pedersen (2017). A century of evidence on trend-following investing. *Journal of Portfolio Management* 44(1). Checked.
- Jensen, T. I., B. Kelly and L. H. Pedersen (2023). Is there a replication crisis in finance? *Journal of Finance* 78(5), 2465-2518. Checked.
- Koijen, R., T. Moskowitz, L. H. Pedersen and E. Vrugt (2018). Carry. *Journal of Financial Economics* 127(2), 197-225. Checked.
- McLean, R. D., and J. Pontiff (2016). Does academic research destroy stock return predictability? *Journal of Finance* 71(1). Checked.
- Moreira, A., and T. Muir (2017). Volatility-managed portfolios. *Journal of Finance* 72(4).
- Moskowitz, T., Y. H. Ooi and L. H. Pedersen (2012). Time series momentum. *Journal of Financial Economics* 104(2).
- Novy-Marx, R., and M. Velikov (2016). A taxonomy of anomalies and their trading costs. *Review of Financial Studies* 29(1), 104-147. Checked.
- S&P Dow Jones Indices (2026). SPIVA U.S. Scorecard, year-end 2025. Checked.
