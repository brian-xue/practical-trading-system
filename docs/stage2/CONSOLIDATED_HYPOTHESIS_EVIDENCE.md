# Consolidated hypothesis evidence, Stage 1 and Stage 2

Revision 1, 2026-12-19. Written after B-1 closed and before any new experiment. It covers every
hypothesis, screen and candidate the project has registered, run, parked or deferred. It
introduces no new result: every number comes from the ledger (`ledger/trials.jsonl`, 198 rows),
the period registry (`reports/s2_review/period_registry.json`) or a committed report, named
in each row.

## How to read this

Every number carries a tag.

- **[M] measured:** computed on real market or filing data and recorded in a report or the ledger.
- **[S] simulated:** from synthetic data with a known answer.
- **[A] assumed:** an input we chose, such as a cost rate or an effect size for power planning.
- **[I] interpreted:** a judgement about what a number means.

Evidence levels (from `FORWARD_EVALUATION.md` and the C-1/B-1 preregistrations):

- **0:** no support, or a stop.
- **1:** a discovery result on a window that was not seen before.
- **2a / 2b:** a preregistered historical test that passed, without or with an economic margin.
- **3:** independent prospective confirmation. No historical result can reach level 3.

"Window seen before" means the period registry shows earlier inspected runs of the same family
on the same universe and block.

## Table 1. Design

| ID | Economic mechanism (motivation) | Universe, horizon | Data, window | Design | Evidence level reached |
|---|---|---|---|---|---|
| H-1 | Trend and volatility targeting: time-series momentum (Moskowitz, Ooi and Pedersen 2012) | 6 ETFs (SPY, EFA, IEF, TLT, GLD, DBC), monthly | Tiingo EOD, 2007-03 to 2026-12, every block seen | Stage 1 backtest vs equal weight, 17 runs | 0 (kept as a crisis-diversifier candidate) |
| H-2 | Cross-sectional momentum and low volatility | S&P 500 point in time, monthly | Alpaca SIP, 2017-01 to 2026-08 | Stage 1 backtest vs equal weight, 5 runs | 0 (variants frozen; factors not discarded) |
| H-3 | HAR volatility forecast (Corsi 2009) for sizing | The H-1 ETFs, monthly | 2007 to 2026 | Forecast comparison, QLIKE | 0 (kept as a tool for volatility work) |
| H-4 | Post-earnings drift (SUE) and insider purchases | S&P 500, event windows | 2017-02 to 2026-08 | Stage 1 backtest | 0 |
| H-5 | Short-term reversal | S&P 500 | not run in Stage 1 | became E-RR | n/a |
| H-6 | Machine learning on price features | S&P 500, monthly | 2019-01 to 2026-08 | Walk-forward IC and top-quintile returns | 0 |
| H-7 | Machine learning on price features where arbitrage is costlier | Russell 2000 point in time, monthly | 2019-10 to 2026-12 (Stage 1 saw 2022-2026) | Walk-forward IC and portfolios; audit correction with 60-day availability lag | 0 for money; IC real |
| H-8 | Drop predicted losers from small caps | Russell 2000 | as H-7 | Filter vs equal weight | 0 |
| E-1 | Why H-7's ranking did not become returns: target or construction | Russell 2000 | 2022-2026, reused (window seen in Stage 1) | Exploratory 2×2 (rank vs raw target, top fifth vs tilt), 32 runs | exploratory only |
| E-RR | Daily residual reversal, net of realistic costs | S&P 500, daily | 2017-01 to 2021-12 | Cost pilot, 3 runs | 0 |
| E-2 | Residual features as an ablation in the monthly model | Russell 2000 | 2022-2026, reused | Paired with and without features, 28 runs | exploratory only |
| D-0 | Variance risk premium as an equity timing overlay (Bollerslev, Tauchen and Zhou 2009) | SPY, 1 and 3 months | Cboe VIX/VIX3M, 2008 to 2021 discovery; one locked look 2022-2026 | Discovery, then one preregistered locked look | 0 historically; forward record registered |
| A-1 | Infrastructure: point-in-time XBRL fundamentals and sector check | S&P 500, 400, Russell 2000 | SEC XBRL 2012 onward | Validation only | n/a |
| A-2 | Published fundamental anomalies (value, profitability, investment, accruals, net issuance, quality, F-score) | S&P 500, S&P 400, Russell 2000 | 2017-2021 (Russell 2000 from 2019-11) | Screen of 30 signal-universe cells, BH | 1 for 6 of 30 cells |
| A-3 | S&P 500 fundamentals composite from A-2 survivors | S&P 500, monthly | discovery 2017-2021; one locked look 2022-2026 | Preregistered locked look | 0; equivalence claim withdrawn on audit |
| B-0 | Infrastructure: point-in-time filing text, parser v1 to v3 | S&P 500 filings | SEC EDGAR 2008 onward | Feasibility and validation | n/a (closed) |
| B-1a | Disclosure inertia, "Lazy Prices" (Cohen, Malloy and Nguyen 2020) | S&P 500, monthly | 2017-2021, 59 formation months | Frozen preregistration rev 3.1, one look | 0, stop_equivalent |
| B-1b | New risk-factor sentences signal higher risk | S&P 500 10-K events, 63 sessions | 2017-2021, 2,284 events | Frozen preregistration rev 3.1, one look | 0, stop_insufficient |
| B-1b-R | Secondary: the same feature predicts returns | as B-1b | as B-1b | Secondary in the B-1 family | 0 |
| C-0 | 8-K and earnings event families, power gate | S&P 500 events | 2017-2021 counts only | Power gate at 1.0% MDE, no returns read | gate only |
| SUE, EAR | Earnings surprise and announcement return | S&P 500 | 2017-2021 counts | C-0 gate: MDE 1.53% and 1.48% | parked (failed gate) |
| Insider, departures, restructuring | Form 4 purchases; executive departures (8-K 5.02); restructuring (8-K 2.05) | S&P 500 | 2017-2021 counts | C-0 gate: MDE 2.1-2.2%, 1.36%, 2.67% | not admitted (failed gate) |
| H-E1 | Material definitive agreements (8-K 1.01) drift | S&P 500 events, 21 sessions | 2017-2021, 1,424 events | Frozen C-1 family, one look | 0, inconclusive |
| H-N2 | New direct financial obligations (8-K 2.03 without 2.04) | S&P 500 events, 21 sessions | 2017-2021, 2,144 events | Frozen C-1 family, one look | 0, inconclusive |
| H-N1 | Triggering events on obligations (8-K 2.04) | S&P 500 | 2017-2021 counts | Too few events | parked |
| H-N3 | 2.03 split by obligation type (needs a text rule) | S&P 500 | not built | future exploratory | deferred |
| H-E2 | Reaction-continuation spread after 8-K 1.01 | S&P 500, forward | forward from 2027-02-01 | Frozen forward spec, first look no earlier than Jan 2030 | prospective, open |
| D-0 forward | `vrp_har` overlay, v1 | SPY | forward from 2027-01-04 | Frozen forward spec, first look no earlier than Jan 2030 | prospective, open |

## Table 2. Results

Effects are as recorded. "Gross / net" are monthly unless marked. Costs are the modelled
one-way rates in each preregistration [A].

| ID | Main effect and uncertainty | Gross and net performance; costs and turnover | Power or MDE | Decision | Independent confirmation left? |
|---|---|---|---|---|---|
| H-1 | Sharpe 0.62-0.63 vs 0.52 for equal weight; ΔSharpe +0.11, p 0.54 [M]. 2008: +14.9% vs −16.8% [M] | Net Sharpe as above; monthly rebalance, low turnover [M] | ΔSharpe MDE about 0.5-0.9 over 19 years, depending on correlation [A] | Kept as a crisis-diversifier candidate, not as alpha [I] | No clean history (every block seen). Forward only, not registered |
| H-2 | ΔSharpe +0.07 (p 0.66) momentum, −0.07 low volatility [M]. Survivorship bias of current-member lists 4.7% a year (t 7.5) [M] | Net of 10 bp a side [A] | as H-1 [A] | Variants frozen; factors kept as possible components [I] | 2017-2026 seen; none |
| H-3 | QLIKE ratio 0.73 vs naive, p 0.11 [M] | not a trading test | not computed | Kept for volatility work | ETF history seen |
| H-4 | Null for both families [M] | not significant | not computed in Stage 1 | Closed; SUE later parked at C-0 | 2017-2026 seen |
| H-6 | Rank IC +0.002 [M] | no edge | not computed | Closed | seen |
| H-7 | Rank IC 0.070, t 4.3 [M]; top quintile +0.15% a month vs equal weight, t 0.58 [M] | Turnover about 4.3× a year one-way in the E-1 rerun [M] | not computed | Ranking real, money absent [I] | 2022-2026 small caps seen 68 times (period registry) [M]; S&P 400 untouched |
| H-8 | Null [M] | no gain | not computed | Closed | seen |
| E-1 | No cell beat equal weight beyond the 0.25% a month margin [M] | 25 bp cost sensitivity included [A] | exploratory | Exploratory null | none on this window |
| E-RR | Gross Sharpe 0.56; net −0.08 / −0.25 / −0.40 at the three cost levels [M] | Turnover about 101× a year; break-even cost 0.9-2.6 bp [M] | adequate for the cost question [I] | Failed; frozen, no tuning | 2017-2021 used |
| E-2 | Partial IC +0.03, t 4.4 [M] | Net −0.02% a month [M] | exploratory | Exploratory null for money | none |
| D-0 | Discovery OOS R² +9.0% [M]; locked look OOS R² −9.4%, Clark-West t −1.02 [M] | overlay; not a stock-selection cost | about 19 independent quarters at the locked look [A] | Historical failure; forward v1 frozen as a low-cost record [I] | Forward record only (first look no earlier than Jan 2030) |
| A-2 | 6 of 30 cells passed BH [M] | Gross only at screen stage | 2 to 5 years per cell [M] | 6 cells moved to A-3 | 2022-2026 used for S&P 500 by A-3 |
| A-3 | Locked IC −0.002; active −0.02% a month [M]. Equivalence p 0.0499, 0.0557 on complete months, so not claimed [M]. Factor premia −0.111, alpha −0.094 in the split [M] | as above | MDE 0.13% a month [M] | No edge; window used up | none (S&P 500 2022-2026 consumed) |
| B-1a | IC +0.0027, NW t 0.34; robust TOST 90% interval −0.011 to +0.017 inside ±0.02 [M] | Gross 0.067%, net 0.056% a month vs 0.10% bar; turnover 36% a month; break-even half-spread 0.19% [M] | Support 31% at IC 0.01, 70% at 0.015 [S] | stop_equivalent: IC above 0.02 ruled out, 0.01 not | No; 2017-2021 used for this estimand |
| B-1b | β −0.031 (opposite sign), t −0.85; robust TOST fails [M]. Augmented forecasts worse than HAR on MSE, MAE and QLIKE (t −2.2 to −2.7), OOS R² −0.07% [M] | not a trading test | About 15% power at the β 0.10 threshold; equivalence practically unreachable [S] | stop_insufficient: not evidence of absence | No; not kept as a Stage 3 input |
| B-1b-R | IC 0.0086, t 1.25; BH q 0.33 [M] | not tested for money | low [S] | Not supported | No |
| C-0 | Gate results only [M] | none read | MDE per family above [M] | 2 families admitted | n/a |
| H-E1 | Mean −0.19%; adjusted p 0.61/0.67; 90% interval −0.57% to +0.20%; TOST fails [M] | event returns, 21 sessions | MDE about 0.89-0.98% [M] | Inconclusive; no rerun | H-E2 is a different estimand, forward only |
| H-N2 | Mean +0.12%; adjusted p 0.92/0.94; TOST fails [M] | as H-E1 | MDE about 0.73-0.80% [M] | Inconclusive; no rerun | none registered |
| H-E2 | not yet observed | n/a | MDE 2.3% at 36 months, 1.8% at 60 [A] | Forward record frozen | Yes: the only open independent test besides D-0 forward |
| D-0 forward | not yet observed | n/a | IR 1.0 needs about 8 years for 80% power [A] | Forward record frozen | Yes |

## Notes per line

These notes cover robustness, sensitivity and remaining uncertainty where Table 2 has no room.

**H-1.** The 2008 result is one event. A crisis-hedge claim rests on a handful of episodes, so
it is a description, not a test [I]. Trend's long-run evidence comes from other people's samples
(Hurst, Ooi and Pedersen 2017), and Huang, Li, Wang and Zhou (2020) dispute its predictive basis.
Remaining uncertainty is large in both directions.

**H-2.** The 4.7% a year survivorship gap is the most robust measurement in Stage 1 [M]. It
explains why the project insisted on point-in-time membership. The factor result itself is
underpowered: about nine years cannot separate a ΔSharpe of ±0.1 from zero [A].

**H-7 / E-1 / E-2.** The project's only strong statistical signal (IC 0.07, t 4.3; E-2 partial
IC 0.03, t 4.4) never became money. E-1 rules out the two cheapest explanations on this window
(training target, top-fifth construction). What remains is that the ranking is mostly in names
or periods where the spread is small relative to costs, or in the middle of the distribution
[I]. This is not tested.

**D-0.** A discovery OOS R² of +9% turned into −9.4% on the next five years. Either the effect
was a 2008-2021 artefact, or 2022-2026 was an unusual regime (very low VIX in 2017 and very
high in 2020 sit in discovery). The forward record will not separate these before 2030 [I].

**A-3.** The first reading called the result statistically equivalent to no edge. The audit
found that the result depended on including incomplete months; on complete months the TOST p
was 0.0557, so equivalence was withdrawn. Recorded as a method overstatement (INTERIM_REVIEW
rev 6, section 3).

**B-1a.** The 2021 IC was +0.039 and the non-financial complete-case IC was 0.0151 (t 1.45).
Both are recorded sensitivities. Neither is a hypothesis, and neither may be tested again on
2017-2021 [I]. The published Lazy Prices effect (up to 188 bp a month in alpha, 1995-2014) is
far above what we measured. Plausible reasons: decay after publication (2020), a large-cap
universe, and our measure of change being close to but not the paper's.

**B-1b.** The interval (about −0.11 to +0.05) excludes the economic threshold of +0.10, but the
robust equivalence test fails because the issuer-clustered standard error is wide. The forecast
comparison is the more practical reading: adding the feature made forecasts slightly worse in
every year [M]. HAR itself under-forecasts in this sample (bias +0.46 in logs, Mincer-Zarnowitz
slope 0.58); that is a backlog item, not part of the B-1b decision.

**C-1.** Both event families have 90% intervals of about ±0.4%, inside the C-0 1.0% gate but too
wide to say "no effect". Their MDE planning was correct; the realised effects were simply small
or absent [I].

## Counts

- 28 lines above: 18 tested against returns or volatility, 3 power gates with no returns read,
  2 infrastructure, 1 never run (H-5), 2 open forward records, 2 parked or deferred [M].
- 190 research runs in the ledger plus 8 governance rows (freezes, attempts, outcomes) [M].
- 12 equity characteristic families on up to 3 universes in the period registry, plus the
  filing-text and 8-K event families; 2 non-equity families (trend and variance risk premium on
  ETFs or SPY) [M, period registry].
- Every equity family's source paper ends its sample before 2017, the start of our discovery
  window (literature sample ends 1991 to 2016) [M, period registry].
- No line reached evidence level 2a, 2b or 3 [M].
