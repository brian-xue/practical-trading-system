# Phase 4 Experiment 2: recommendation memo

2026-12-27. For Brian. Full evidence in `FINAL_REPORT.md`; all results are on synthetic paths.

Updated after correction round v2 (`CORRECTIONS_V2_2026-12-27.md`): the drawdown cap is a limit
with a breach rate, the 21-session cooldown is withdrawn, and the detection and recovery figures
are restated. The active-drawdown result is unchanged.

Closed after closeout v3 (`CLOSEOUT_2026-12-28.md`): residual cap breaches were mostly intraday
falls, the V-shape falls are intraday, the active-drawdown formula is restated, and its post-hoc
loss exceeds the 0.25 pp margin in three cells (up to 0.34 pp a year), so it is the least fragile
detector tried rather than one inside the margin.

## What we learned

1. **Stops and exits do not add return unless returns persist,** and the persistence that decides
   the sign (a monthly autocorrelation of about 0.01 to 0.08) cannot be measured on one asset's
   history (standard error about 0.09). Without persistence, a smaller constant position gives
   more growth and a smaller drawdown than any exit rule.
2. **Partial cuts, faster re-entry and smarter re-entry do not fix that.** Partial cuts are half
   doses; immediate re-entry wastes the exit where exits pay (not after short V-shaped falls); rules that wait for evidence fail in fast recoveries.
3. **A drawdown cap lowers drawdowns, but does not guarantee a floor,** at 0.4 to 3.6 pp a year
   against buy-and-hold. Computed on executed wealth (v2) it breached 20% on 1 of 24,000 paths,
   by 0.3 pp (v1: 56 paths, worst 21.6%).
4. **A forecast's own breakdown can be detected,** but only a lasting inversion of a forecast with
   real skill is worth detecting, and it takes nine months (IC 0.10) to two years (IC 0.05).
   A failure that passes within a year is mostly missed, or flagged after it has passed, and a
   flagged forecast stays out a median 160 to 555 sessions after skill returns (v2).
5. **The active-drawdown fallback to benchmark weight** is the only breakdown response that never
   cost more than the margin in the frozen cells, and the least fragile when the trader overstated its skill. [Closeout 2026-12-28] In that post-hoc check it lost up to 0.34 pp a year, beyond the 0.25 pp margin in three cells.

## Recommendations

| # | Recommendation | Decision needed |
|---|---|---|
| 1 | Use no stop or exit rule as a source of return. Close the single-position stop question. | none |
| 2 | Offer the 20% portfolio drawdown cap on executed wealth only as an explicit risk limit, with its cost and breach rate stated. | Brian: is there a drawdown limit you will not cross? |
| 3 | Keep the active-drawdown fallback as the forecast monitor design; validate it forward only once a forecast with an honest out-of-sample IC exists. No paper trading. | later, when a forecast exists |
| 4 | Never suspend to cash on an alarm; drop gradual Bayesian or change-point scaling and HMM detection. | none |
| 5 | Do not trade any one-asset forecast whose measured IC is near 0.02 (synthetic, this strategy and cost; not a general floor). | none |
| 6 | Optional: measure the monthly return autocorrelation of the assets actually held, with its uncertainty and without fitting any threshold, to see whether any is near the break-even. | Brian's yes (uses historical data) |
| 7 | Experiment 3 (dip buying and grids) next; reuse the Experiment 2 environments, in particular mean reversion. | Brian's go-ahead |

## Still open from earlier

- Merge of `research/phase4-dynamic-trading` into main: not done, needs your approval.
- The Experiment 1 historical forecast-error persistence check: still waiting on your yes.

## What did not change

- Experiment 1 conclusions after the v1.4 minimum-fee fix (`../exp1/CORRECTIONS_V14_2026-12-27.md`).
- The Phase 5 shadow system, `shadow_v1` and its forward records.
