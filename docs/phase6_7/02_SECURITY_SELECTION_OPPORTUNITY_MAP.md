# 02 Security selection opportunity map

Phase 6/7 research round, revision 2, 2026-12-29 (corrections in CORRECTIONS_2026-12-29.md). Tags: [E] published measurement (checked = read
at the source in this round or in a recorded earlier round), [C] calculation, [A] assumption,
[I] interpretation, [S] speculative. Evidence strength uses the Stage 2 scale: 0 = idea only,
1 = published single study or our own exploratory result, 2 = replicated out of sample,
3 = replicated after costs at retail scale. Nothing in this map has level 3 for us.

## 1. The starting point

- **Active selection has a low base rate of success.** Most stocks underperform Treasury bills
  over their lives; wealth creation is concentrated in a few percent of stocks (Bessembinder, JFE
  2018, and the global follow-up) [E]. Our own Stage 1/2 quantitative signals found nothing net of
  costs (doc 01).
- **There is one encouraging retail result.** Ivković, Sialm and Weisbenner (JFQA 2008), using
  discount-broker data for 1991-1996, found that stock purchases by households with concentrated
  portfolios outperformed those of diversified households, especially in local and non-S&P 500
  stocks, consistent with an information advantage; concentrated portfolios had higher risk and
  lower Sharpe ratios [E, checked abstract]. It is old, from a different market, and the risk
  comes with it.
- **A small investor's structural advantages are real but narrow [I]:** no benchmark or career
  risk; can hold cash for years; can buy positions too small for funds (micro- and small-caps,
  odd-lot tenders, small spin-offs); no redemptions, so can hold through drawdowns; no need to
  trade during forced-selling windows; time horizon chosen freely. The disadvantages are equally
  real: less information, less time, worse execution, no access to management, higher behavioural
  risk.

## 2. Family-by-family map

Each row: mechanism, evidence, what is required, fit for Brian. Detailed fields for the promising
directions are in §3.

### A. Fundamental and bottom-up

| Approach | Mechanism | Evidence | Fit |
|---|---|---|---|
| Business quality and moats | Persistent excess ROIC is underpriced when the market expects fade | Quality and profitability factors (Novy-Marx 2013; Asness, Frazzini and Pedersen 2019): level 2 historically, decayed in our tests | Framework input, not a strategy |
| Unit economics, operating leverage | Revenue surprises move earnings more than consensus models | Practitioner (Mauboussin, Credit Suisse 2016) | Useful in doc 03 step 2 |
| ROIC and reinvestment runway | Value is created by reinvesting above the cost of capital | Corporate finance theory; strong | Core of the valuation framework |
| Management and capital allocation | Buybacks at good prices, disciplined M&A | Mixed; buyback announcement effects decayed | Qualitative check only |
| Earnings quality and accounting risk | High accruals and aggressive accounting precede disappointments | Sloan 1996 (level 2, decayed); Beneish M-score (fraud screening) | **Good as a negative screen** (avoid), cheap with free EDGAR data |
| Growth durability and disruption | Market over-extrapolates growth (base rates) | Base Rate Book (Mauboussin et al. 2016): high growth rarely persists [E, checked] | Core of reverse DCF checks |
| Turnarounds | Market over-reacts to temporary impairment | Case evidence; no clean systematic study found | Judgement-heavy; doc 09 case 2 |

### B. Valuation and expectations

| Approach | Mechanism | Evidence | Fit |
|---|---|---|---|
| DCF and reverse DCF | Price implies a path; compare with our distribution | Method, not an effect; Mauboussin and Rappaport 2021 | **Core.** Cheap, uses free data |
| Relative and historical valuation | Mean reversion of multiples | Value factor: long history, deep 2017-2020 drawdown | Sanity check only |
| Scenario and sum-of-the-parts | Mispricing of conglomerates and hidden segments | Conglomerate discount literature; spin-off evidence below | Situational |
| Revisions and guidance | Slow incorporation of revised expectations | Earnings momentum (Chan, Jegadeesh and Lakonishok 1996); PEAD gone in large caps (Martineau 2022) | As a thesis test, not a signal |
| Good company vs good investment | Expectations, not quality, set returns | Cisco 2000-2025 (doc 09) | Core lesson |

### C. Industry and supply chain

See doc 04. Promising: value-chain mapping, capital cycle, second-order beneficiaries in AI
infrastructure, substitution analysis where Brian has technical depth.

### D. Event-driven and special situations

| Event | Mechanism | Evidence | Fit |
|---|---|---|---|
| Earnings and guidance surprises | Under-reaction | PEAD largely gone in large caps; possibly alive in small caps [E, earlier rounds] | Use options implied move instead (E7-2) |
| Spin-offs | Forced selling by index funds and holders who do not want the child; management incentives | Cusatis, Miles and Woolridge (JFE 1993) classic; a 2023 master's thesis (Lynge and Haargaard, Copenhagen Business School, 609 spin-offs 2000-2022) finds +12.9% / +19.7% / +28.5% cumulative abnormal returns at 12/24/36 months, with high dispersion (SD 0.30) [E, checked; thesis, not peer-reviewed] | **Promising for judgement-based selection**: dozens per year, small capacity, institutional selling is the mechanism |
| Index additions | Index fund demand | Greenwood and Sammon (JF 2025): S&P 500 addition abnormal return fell from 7.4% in the 1990s to under 1% in the last decade; deletions averaged about 0.1% in 2010-2020 [E, checked] | **Gone.** Do not pursue |
| Forced selling (deletions, fallen angels, tax-loss season, fund liquidations) | Price pressure from non-economic sellers | Effects mostly documented in bonds and pre-2010 equities | Opportunistic only |
| Regulatory changes | Slow pricing of complex rule changes | Case-based | Requires deep reading; low frequency |
| M&A (merger arbitrage) | Paid for deal-break risk | Mitchell and Pulvino (JF 2001): returns resemble selling index puts [E, recorded earlier] | A risk premium with put-like tails, not alpha. Low fit |
| Post-event diffusion (10-K changes, supplier links) | Slow reading of long documents and links | Lazy Prices (Cohen, Malloy and Nguyen, JF 2020); Cohen and Frazzini 2008. Our B-1 test of 10-K text change was null | Reading by agent, judged by a person; not a mechanical signal |
| Temporary liquidity dislocations | Provide liquidity when others must sell | Strong in theory, needs speed and capital | Poor fit |

### E. Quantitative and hybrid

| Approach | Status |
|---|---|
| Cross-sectional ranking, factor combinations | Tested in Stage 1/2: nothing net of cost. **Do not reopen** as alpha |
| Industry-relative selection | Untested; reduces sector bets. Useful as the comparison frame for judgement theses (beat the sector ETF) |
| Low-cost alternative data | Job postings, app rankings, web traffic, government contract data. Free sources are thin and noisy; paid ones are institutional. Useful as thesis evidence for one company, not as signals |
| Qualitative research plus systematic screen | **Promising** as process: the screen reduces the universe (accounting red flags, valuation range, liquidity), judgement does the rest |
| Human judgement plus model | Phase 3 fusion work: errors are correlated between human and agent; combine only with calibration evidence |
| Agent-assisted research | **Promising for productivity, unproven for returns.** The best-known claim, Kim, Muhn and Nikolaev ("Financial Statement Analysis with Large Language Models", arXiv 2407.17866), reported GPT-4 beating analysts at predicting earnings direction; version 3 (2025-02-20) is now withdrawn after a co-author found data and analysis inconsistencies [E, checked]. Treat agent output as a research assistant whose claims we check, never as a signal |
| Abstention | **Core.** Most names, most of the time, deserve no position. Score it (doc 05 §6) |

### F. Thesis management

See doc 05 (P4.5 design).

## 3. Promising directions in detail

| Field | P6-A Expectations-first single-company research in the AI infrastructure supply chain | P6-B Spin-offs and other non-economic selling, with judgement | P6-C Accounting-quality negative screen | P6-D Agent-assisted thesis maintenance |
|---|---|---|---|---|
| Mechanism | Brian's technical judgement on adoption and value capture, compared with price-implied paths, in mid- and small-caps with thinner coverage | Index and holder-mandate selling of spun-off companies | Avoiding firms with high accruals, aggressive recognition, frequent restatement | Cheap, consistent monitoring of evidence lists for many cards |
| Required information | Filings, transcripts, standards documents, industry share estimates, price data | Form 10 filings, spin-off calendars, prices | EDGAR financial statements (free) | Filings, news, transcripts; the cards |
| Evidence strength | 1 (Case 01 retrospective; Ivković et al.) | 1-2 (old classic, recent thesis) | 2 historically | 0-1 |
| Expected benefit | Unknown; plausibly a few percent a year on a few positions, or nothing | Historical abnormal returns of 10-20% over 1-2 years, before decay and costs; likely smaller now | Avoiding a few large losses | Time saved; more disciplined updates |
| Principal risks | Consensus already priced; concentration; overconfidence; time | Decay; dispersion; selection on hindsight lists | Misses good companies; false alarms | Wrong facts presented fluently; correlated errors with Brian |
| Data availability | Free, except share estimates (often paywalled) | Free | Free (EDGAR; blocked from this cloud, works from the Mac) | Free |
| Implementation difficulty | High (time) | Medium | Low | Medium |
| Suitability for an individual | Good if time is available; best fit for Brian | Good: small capacity is an advantage | Good | Good |
| Falsification | Forward cards: operating forecasts no better than the best simple benchmark (revision 4: doc 13; was "price-implied paths"); calls already consensus | A one-year forward cohort cannot falsify it (revision 2: 15-40 spin-offs give a standard error of 5-13%, doc 12); a test needs a separately authorised historical study | Flagged firms do not underperform peers over 12 months in a forward cohort | Agent-flagged evidence items are wrong more than 10% of the time on checking |
| Smallest useful experiment | E6-1/E6-2 (doc 12) | E6-3 (revision 2: descriptive, optional): track every US spin-off in 2027 and write short cards for practice; not a test | Run as part of E6-1 screening | Part of E6-1 |
| Abandon when | See doc 03 §6 and doc 04 §5 | Cards take more than 2 hours each (a cohort result is descriptive only, revision 2) | Screen flags more than 20% of the universe or never changes a decision | Checking agent output takes longer than doing the reading |

## 4. Practical feasibility by account size [I, C]

| Account | Single-company research | Options as expression | Notes |
|---|---|---|---|
| $5k | 3-5 positions at most; research time per dollar is very high | Not feasible (one contract is 15-47% of the account, doc 07) | Research as learning; positions token-sized |
| $10k | 5-8 positions | Only cheap stocks, one contract at a time | Same |
| $25k | 8-12 positions | Marginal; one contract on a $50 stock fits a 5% premium budget | First size where a judgement sleeve is meaningful |
| $50k | Sleeve of 10-15 names plus ETF core | Feasible for dated-catalyst theses on stocks under $150 | |
| $100k | Full sleeve | Feasible, still constrained above $400 stocks | |

Commission-free stock trading makes positions of any size cheap; the binding cost is research
time. At an assumed $50 an hour of Brian's time and 10 hours per thesis [A], a thesis costs $500
of time; for a $2,500 position it must earn 20% just to pay for the work. Below roughly $50k the
research is better framed as skill-building than as an income source.

## 5. Where professional competition makes participation unattractive [I]

Large-cap earnings trading, index events, merger arbitrage, high-frequency or intraday trading,
short-dated options around news, anything that relies on speed, and any factor published more
than a few years ago. Our own tests and the literature agree on these.
