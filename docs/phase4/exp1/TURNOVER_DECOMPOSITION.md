# Where the Phase 3 turnover comes from

Evidence type: synthetic, exploratory (300 paths, seed 20261225, the Phase 3 base market).
Script `scripts/p4e1_turnover.py`, output `results/turnover.json`. Turnover is (buys + sells)
divided by mean wealth, per year, the Phase 3 convention.

## 1. Reproducing the number

Phase 3 reported about 41.67× a year for capped linear weighting with weekly rebalancing at
5 bp. The closed-loop runner gives **41.51× (SE 0.06)** with the same settings, and 41.53× with
the formal next-open timeline. Annual cost drag is 2.08 pp on a 9.2% log growth. Whole shares
change nothing at $100k or $10k and add 0.08× at $1k.

## 2. Accounting split (exact, per rebalance)

Every trade is the move from the drifted pre-trade weights to the new target:
trade = (target_t − target_{t−5}) − (drift since the last rebalance). Summed in absolute
value over a year:

| Component | × wealth a year |
|---|---:|
| Target moves, ‖w*_t − w*_{t−5}‖₁ | 41.55 |
| Undoing price drift | 0.71 |
| Overlap (drift partly cancels a target move) | −0.67 |
| Actual trades | 41.59 |

Price drift is **under 2%** of turnover. This is why no-trade bands, which exist to stop
trading on drift, have almost nothing to work on here.

Within the target moves (accounting split of the turnover itself):

| Source of target change | × a year | Share |
|---|---:|---:|
| Names entering or leaving the eligible set (forecast crossing zero) | 29.3 | 70% |
| Weight changes among names held at both dates | 12.2 | 30% |
| Names at the 25% cap on both dates | 0.0 | 0% |
| Change in total gross | 1.3 | (included above) |

On average 5.0 of 10 names are eligible and 4.4 names enter or leave at every weekly
rebalance. The eligibility rule f > 0 sits exactly where the forecast is least informative,
and the forecast crosses zero often because its observed value is the latent signal plus
noise 1.5 times larger.

This accounting split says *where* the trades land, not *why* the target moved. A crossing
can be caused by a genuine change in the latent signal or by forecast noise alone, so the
29.3× of crossings is not "signal turnover" and the 12.2× of held-name changes is not "noise
turnover". The causal question is answered separately by the ablations in section 3.

## 3. Controlled ablations (frictionless, same paths unless noted)

One change at a time. Effects interact, so the reductions do not add.

| Change | Target L1 / yr | Predictable return captured | Reading |
|---|---:|---:|---|
| Base: capped linear, weekly | 41.6 | 8.12% | |
| Remove the 25% cap | 45.4 | 9.02% | caps reduce turnover a little |
| Equal weight on eligible names | 36.3 | 6.22% | membership alone gives 87% of the turnover |
| Top-3 equal weight | 43.8 | 8.52% | ranking is as noisy as magnitude |
| **Oracle: target from the noise-free signal** | 29.2 | 14.71% | **true signal changes still cause 70% of the turnover** |
| No forecast noise (noise ratio 0) | 29.2 | 14.71% | same as the oracle, by construction |
| Forecast EWMA half-life 5 | 26.8 | 8.91% | less turnover *and* more capture |
| Forecast EWMA half-life 20 | 13.9 | 6.81% | too slow for a 6.6-day signal |
| Rebalance daily | 195.0 | 9.91% | 4.7× the trading for 1.8 pp more capture |
| Rebalance monthly | 10.8 | 4.23% | a quarter of the trading, half the capture |
| Forecast errors persistent (AR 0.9) * | 29.2 | 8.13% | persistent noise trades less but is not removable by smoothing |
| Forecast errors correlated across names (0.5) * | 36.7 | 8.82% | gross falls to 0.61 when the noise moves names together |
| Signal half-life 1 day * | 46.0 | 3.84% | |
| Signal half-life 20 * | 39.5 | 9.22% | |
| Signal half-life 120 * | 38.3 | 9.75% | turnover barely falls: the iid noise still dominates |

\* different market, not paired with the base paths.

## 4. What this means

1. **Removing forecast noise lowers turnover by about 30%.** In the ablation, a noise-free
   forecast lowers turnover from 41.6× to 29.2× and almost doubles the predictable return
   captured. A five-session EWMA of
   the forecast removes most of that noise turnover (26.8×) and raises capture from 8.1% to
   8.9% with no trading rule at all.
2. **Even a noise-free forecast keeps about 70% of the turnover (29.2× of 41.6×).** A
   perfect forecast of a 6.6-day signal still turns the eligible set over every week. This
   70% comes from the ablation and is a different quantity from the 70% share of crossings in
   section 2: the two splits are not parts of one decomposition, their similar shares are a
   coincidence, and some crossings in the base case are themselves caused by noise. That turnover is the cost of following a
   short-lived signal; only slower trading or a slower signal can reduce it, and slower
   trading gives up capture (monthly: 4.2% vs 8.1%).
3. **Drift (under 2%), caps, integer rounding and gross changes are minor.** Execution-side
   controls that act on these (bands, minimum trade sizes, drift rebalancing) cannot reduce
   turnover much in this setup.
4. **Answer to the brief's question:** smoothing the forecast removes more unnecessary
   turnover than any controller applied after the target is built, because the unnecessary
   part enters before the target exists. Changing the eligibility threshold alone does not
   help (hysteresis results in `EXPLORATORY_RESULTS.md`), because the crossing is mostly
   real signal movement plus noise, and a wider threshold delays genuine entries and exits.
5. A persistent forecast is not the same as an informative one. With AR(0.9) forecast
   errors, turnover falls to 29× but capture stays at 8.1%, and smoothing has little left to
   remove (cell C4 of the confirmation).

## 5. Limits

The split in §2 is an accounting identity for this policy, not a unique causal
decomposition: the "entries and exits" share depends on the eligibility rule and on the
weekly sampling. The ablations are single-factor changes on one market design with
independent idiosyncratic signals; correlated signals across names or a slower latent signal
would move the shares.
