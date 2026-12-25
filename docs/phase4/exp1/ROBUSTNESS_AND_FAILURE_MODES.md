# Experiment 1 — Robustness and failure modes

Evidence: synthetic. "Confirmed" means the frozen 4,000-path run; "exploration" means
300-path cells. Each failure mode below names the rule it breaks, the size of the damage and
whether the condition can be seen at decision time.

## 1. Failure modes by rule

| Failure mode | Rules hurt | Size | Visible at decision time? |
|---|---|---|---|
| High costs with fast trading | Daily full, bands with forced exits | −29 pp (daily) and −16 pp (band) a year at 20 bp, confirmed | Yes: cost estimate and turnover |
| Signal disappears | Every rule that keeps trading | After the break, weekly −5.4%/yr, daily −36%, monthly +0.65% (C6, 20 bp) | Only with a delay: needs a running check of realised forecast skill |
| Signal turns wrong for six months | Fast rules and forecast smoothing most | During the inversion: monthly −1.9%, weekly −7.1%, EWMA 5 + partial −9.9% a year (C7) | Same as above |
| Persistent forecast errors | Forecast smoothing | EWMA 10 goes from +3.4 pp to −0.8 pp against weekly (C4) | Partly: the forecast's own autocorrelation, noisily |
| Stale forecast (one session late) | All, roughly equally | −0.4 to −1.1 pp, ordering unchanged (C3) | Yes |
| Small account, whole shares, $1 minimum fee | Partial rules, daily rules, smoothing | Partial 0.2 −19 pp, smoothing −3 to −7 pp vs weekly ($10,000, C9); at $1,000 weekly −21.8% (exploration v1; −21.1% after the 2026-12-25 correction) | Yes: account size, fee schedule, order count |
| Positions left behind by trade-to-boundary bands | Bands without forced exit, cost-aware bands, benefit rule | Gross drifts to 0.85–0.88 against 0.70; names held for years after their target became zero (exploration) | Yes: track positions with zero target |
| Asymmetric speeds | Buy-slow/sell-fast, buy-fast/sell-slow | Average gross 0.26 or 1.00 instead of 0.70; result explained by exposure (exploration) | Yes |
| Cost underestimated by half | Cost-using rules (cost-aware band, benefit rule) | Cost band at 20 bp −11.7% vs −5.5% when overestimated (exploration) | Partly: realised against estimated cost |
| Kalman parameters estimated badly | Kalman smoothing | −0.6 / −2.5 pp vs fixed EWMA (confirmed); at hl1 20 bp alone −19% (exploration) | Partly |
| Overnight share of the move | All | 0.2–0.3 pp at 30–50% overnight (reviewer reproduction) | Yes |

## 2. Signal breakdown is the important unsolved case

Figure 9 and cells C6 and C7 show the same thing: none of the Experiment 1 rules notices that
a signal has stopped working. Slow rules lose less only because they trade less; smoothing
rules lose more during an inversion because they trust the forecast more. Forecast
smoothing recovers fastest once the signal returns.

What would detect it is a monitor of realised forecast skill (rolling information
coefficient, or realised capture against the forecast), with a rule that reduces gross or
falls back to a slow benchmark when skill drops. That is an information-driven exit, which
belongs to Experiment 2 (stops and re-entry), not to adjustment speed. Its cost is the false
alarm rate during ordinary noise: one year of daily data on ten names (about 2,500
observations) gives a rolling IC a standard error near 0.02, the same order as a useful daily
IC, so a detector could react within months, not days.

## 3. Small accounts change the problem

The order count, not turnover, is the binding cost when each order pays a minimum fee.

| Account | Fee | Weekly | Monthly | Partial 0.2 | EWMA 5 + partial 0.5 |
|---|---|---:|---:|---:|---:|
| $100,000 | none | 8.55 | 6.39 | 7.88 | 12.58 |
| $100,000 | $1 min | 8.54 | 6.39 | 7.03 | 12.03 |
| $10,000 | none | 8.55 | 6.39 | 7.61 | 12.26 |
| $10,000 | $1 min | 7.23 | 6.08 | −12.41 | 2.85 |
| $1,000 | none | 8.65 | 6.31 | 2.80 | 4.42 |
| $1,000 | $1 min | −21.77 | 0.06 | 1.87 | 2.35 |

(Exploration, 5 bp, log growth %, v1.) *Correction (results v1.1, 2026-12-25): the $1,000 rows
were affected by whole-share rounding above the 30% cap. Corrected rows:*

| Account (v1.1) | Fee | Weekly | Monthly | Partial 0.2 | EWMA 5 + partial 0.5 |
|---|---|---:|---:|---:|---:|
| $1,000 | none | 8.53 | 6.20 | 2.86 | 9.68 |
| $1,000 | $1 min | −21.13 | −0.25 | 0.97 | −3.37 |

*v1.2 (2026-12-25, `CORRECTIONS_V12_2026-12-25.md`): monthly −0.26 and EWMA 5 + partial 0.5
−3.38 in the $1 min row; the other cells are unchanged to two decimals.*

Without a minimum fee, smoothing with partial 0.5 is no longer hurt at $1,000; the small-account
problem is a minimum-fee problem (`CORRECTIONS_BUGFIX_2026-12-25.md` §4.3). The rest of this
paragraph describes v1. At $1,000 with whole shares a partial step is often less
than one share, so partial rules freeze and look stable for the wrong reason. The confirmed
C9 cell ($10,000, $1 minimum) repeats the pattern: weekly 7.64%, monthly 6.11%, partial 0.2
−11.68%, forecast smoothing 1.0–4.5%.

Remedy, not yet tested as a rule: a minimum trade size in dollars (the "dollar" band kind),
or a lower rebalancing frequency chosen so that expected benefit per order exceeds the fee.

## 4. What did not break the ordering

Low and high volatility, volatility clustering, jumps, near-duplicate assets, the
correlation-stress environment (which rarely triggers, see the audit), a 4× stress cost
multiplier, and a one-session stale signal. In each, forecast smoothing ranked first, weekly
or monthly next depending on cost, bands and asymmetric rules last (exploration b3/b4,
confirmed for C3).

## 5. Martingale and negative-control checks

- **Zero information (C5, confirmed):** capture 0 for every rule; every difference between
  rules equals the difference in costs within noise. No rule created wealth from noise.
- **Constant prices, constant targets, single overnight gap, untradeable asset, failed
  sales, rounding residues, costs above forecast value:** covered by unit tests listed in
  `EXECUTION_AND_ACCOUNTING_AUDIT.md` §4 (brief §12 items 1–12).
- **Frictionless upper reference (C0):** daily full adjustment is the best pure position rule
  at zero cost (+1.78 pp vs weekly), as it must be when trading is free.

## 6. Things this experiment cannot tell us

- How real forecasts behave: whether their errors are short-lived (smoothing helps) or
  persistent (it does not). This is the single most decision-relevant unknown.
- Real cost structures: spreads that widen in stress, market impact, settlement delays.
- Whether regime changes are detectable early enough to matter.
