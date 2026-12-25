# Experiment 1 — Economic attribution

Evidence type: synthetic. Confirmation numbers come from the frozen run
(`results/confirmation.json`, 4,000 paired paths per cell); break-even tables marked
"exploration" come from 300-path exploratory cells and are less precise. Script
`scripts/p4e1_attribution.py`, output `results/attribution.json` (strict JSON).

## 1. The accounting identity used

Geometric growth is not additive, so the split is done on the annualised **arithmetic** mean
daily return, where it is exact:

    net return difference = gross return difference + costs saved

with "gross" the return before costs and "costs saved" the baseline's annual cost drag minus
the candidate's. Log-growth differences are reported beside it, not decomposed. Cost drag is
total cost divided by average wealth, so the identity closes to within 1e-4 whenever wealth
does not swing much. In the small-account cell C9 the residual reaches 0.4 pp, because
fixed per-order fees are a large and uneven share of a falling wealth; those rows are
flagged.

"Gross capture retained" is the candidate's predictable-return capture divided by that of a
reference policy (daily immediate or weekly immediate). Capture uses the latent signal and is
a diagnostic only; no policy sees it. Ratios whose denominator is below 0.5 pp a year are
set to null and flagged (only the zero-information cell C5 triggers this).

## 2. Where each candidate's result comes from (baseline weekly immediate, pp a year)

| Cell | Candidate | Net log growth | Net arithmetic | = Gross change | + Costs saved | Capture kept vs daily | Turnover vs weekly |
|---|---|---:|---:|---:|---:|---:|---:|
| C1 5 bp | Daily, full | −5.90 | −5.90 | +1.78 | −7.68 | 1.00 | 4.69× |
| C1 | Monthly, full | −2.54 | −2.55 | −4.09 | +1.54 | 0.43 | 0.26× |
| C1 | Partial 0.2 | −0.60 | −0.73 | −1.06 | +0.33 | 0.72 | 0.84× |
| C1 | Band 5 pp to boundary | −3.58 | −3.84 | +0.34 | −4.18 | 0.92 | 3.01× |
| C1 | Weekly at band's gross (0.58) | −1.17 | −1.42 | −1.71 | +0.29 | 0.71 | 0.86× |
| C1 | Forecast EWMA 10 [F] | +3.38 | +3.38 | +2.72 | +0.66 | 1.08 | 0.68× |
| C1 | Forecast EWMA 5 + partial 0.5 [F] | +4.07 | +4.05 | +3.32 | +0.74 | 1.15 | 0.64× |
| C1 | Forecast Kalman + partial 0.5 [F] | +3.45 | +3.42 | +3.31 | +0.11 | 1.15 | 0.95× |
| C2 20 bp | Daily, full | −28.98 | −28.97 | +1.77 | −30.74 | 1.00 | 4.69× |
| C2 | Monthly, full | +2.09 | +2.08 | −4.09 | +6.17 | 0.43 | 0.26× |
| C2 | Partial 0.2 | +0.38 | +0.24 | −1.06 | +1.31 | 0.72 | 0.84× |
| C2 | Partial, cost-scaled | +1.96 | +1.80 | −2.94 | +4.74 | 0.53 | 0.43× |
| C2 | Band 5 pp to boundary | −16.14 | −16.41 | +0.33 | −16.74 | 0.92 | 3.01× |
| C2 | Forecast EWMA 10 [F] | +5.35 | +5.35 | +2.71 | +2.64 | 1.08 | 0.68× |
| C2 | Forecast EWMA 5 + partial 0.5 [F] | +6.28 | +6.26 | +3.31 | +2.96 | 1.15 | 0.64× |
| C2 | Forecast Kalman + partial 0.5 [F] | +3.77 | +3.73 | +3.31 | +0.43 | 1.15 | 0.95× |
| C8 hl60, 20 bp | Monthly, full | +4.91 | +4.90 | −0.93 | +5.83 | 0.89 | 0.25× |
| C8 | Partial, cost-scaled | +3.91 | +3.77 | −0.69 | +4.46 | 0.91 | 0.42× |
| C8 | Forecast EWMA 10 [F] | +10.17 | +10.17 | +6.24 | +3.94 | 1.59 | 0.49× |
| C9 small account | Partial 0.2 (flag: residual −0.4) | −19.32 | −19.38 | −1.48 | −17.49 | 0.65 | 0.81× |
| C9 | Monthly, full | −1.53 | −1.54 | −4.08 | +2.52 | 0.43 | 0.26× |

### Reading the table

1. **Slower pure position rules are a trade of gross capture for costs.** Every slower rule
   gives up gross return (monthly: −4.1 pp, partial 0.2: −1.1 pp) and saves costs in
   proportion to cost level. They win only when the costs saved exceed the gross lost:
   monthly loses at 5 bp (+1.5 saved, −4.1 lost) and wins at 20 bp (+6.2 saved). No pure
   position rule raises gross capture above weekly, except daily (by +1.8 pp, at 4.7 times
   the trading).
2. **The band does not save costs.** It is the only "slow" rule that trades more than weekly
   (3×), because the zero-exit rule forces full exits every time a name leaves the target,
   and those happen daily rather than weekly. Its slight gross gain (+0.3 pp) comes at 17%
   less exposure; at matched exposure weekly is cheaper and better.
3. **Forecast smoothing is the only family that raises gross capture and lowers costs at
   the same time.** At 5 bp, 80% of the EWMA 5 + partial 0.5 gain is gross capture (+3.3 pp)
   and 20% is costs saved (+0.7 pp); at 20 bp it is about half and half. It achieves this by
   removing forecast noise before the target is built (capture retained 1.15 times daily
   following). This is a forecasting-layer gain.
4. **Kalman smoothing captures as much as EWMA but trades almost as much as weekly**
   (0.95×), so it saves little cost. Its estimated gain tracks the noise more closely.

## 3. How much value came from lower costs, and how much information was lost

Brief §20 questions 5 and 6, for the pure position-management rules (forecasting-layer
rules reported separately):

| Candidate | Cost | Costs saved (pp/yr) | Gross capture given up (pp/yr) | Net | Capture kept vs weekly |
|---|---:|---:|---:|---:|---:|
| Monthly | 5 bp | 1.54 | 4.09 | −2.55 | 0.52 |
| Monthly | 20 bp | 6.17 | 4.09 | +2.08 | 0.52 |
| Partial 0.2 | 5 bp | 0.33 | 1.06 | −0.73 | 0.87 |
| Partial 0.2 | 20 bp | 1.31 | 1.06 | +0.24 | 0.87 |
| Cost-scaled partial | 20 bp | 4.74 | 2.94 | +1.80 | 0.65 |
| Monthly, hl60 | 20 bp | 5.83 | 0.93 | +4.90 | 0.91 |

With the base 6.6-session signal, monthly rebalancing keeps only about half of weekly's
predictable capture. With a 60-session signal it keeps 91%. That is the whole story of
adjustment speed in this experiment: **the information lost by waiting is proportional to how
much the signal decays during the wait, and the cost saved is proportional to cost level
times turnover avoided.**

## 4. Break-even transaction costs

From the confirmation (three cost points 0, 5, 20 bp, linear interpolation between them, so
approximate):

| Candidate against weekly | Break-even cost |
|---|---|
| Daily, full | worse than weekly above about 1.2 bp |
| Band 5 pp to boundary | worse above about 0.7 bp |
| Monthly, full | better above about 13 bp |
| Partial 0.2 | better above about 14 bp |
| Cost-scaled partial | better below 3.7 bp (where α approaches 1, close to daily full adjustment) and above 8.5 bp; worse in between |

From exploration (six cost points, 300 paths), monthly against weekly by signal half-life:

| Signal half-life (sessions) | 1 | 5 | 20 | 60 | 120 |
|---|---:|---:|---:|---:|---:|
| Monthly beats weekly above | 8.3 bp | 12.8 bp | 5.7 bp | 1.8 bp | 0.5 bp |

The half-life 1 case breaks the pattern: with a one-day signal neither weekly nor monthly
captures much, so the comparison is almost entirely about costs.

Weekly against daily at half-life 5: weekly is better above about 1.6 bp.

**Break-even forecast strength** (exploration, base half-life): with a weak signal (half the
base information) weekly and monthly are within 0.2 pp at 5 bp (4.44% vs 4.21%) and monthly
wins at 20 bp; with a strong signal weekly beats partial 0.2 and monthly at 5 bp by 1.7 and
6.0 pp. A stronger forecast pushes the optimal speed faster, as theory predicts, because the
cost of delay grows with the value of the signal.

**Break-even persistence** is the half-life table above: at 20 bp monthly beats weekly for
every tested half-life; at 5 bp only from half-life 20–60 upwards.

## 5. Limits

- The identity is on arithmetic returns. Log-growth differences are slightly smaller for
  rules that change volatility, and no geometric decomposition is claimed.
- Capture is measured against the simulator's latent signal. In real data no such quantity
  exists; the decomposition is a way to understand the mechanism, not a measurement method
  for live trading.
- Break-evens from three cost points are rough; the exploration table has six points but 300
  paths.
