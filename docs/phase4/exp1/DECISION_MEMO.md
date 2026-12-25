# Experiment 1 — Decision memo

Date 2026-12-25. Evidence: synthetic, frozen confirmation (protocol commit 452e5a4). No
historical evidence. Nothing here starts paper or live trading.

## Recommendations

| # | Recommendation | Basis | Status |
|---|---|---|---|
| 1 | **Keep weekly full rebalancing to the capped linear target as the default execution rule** at costs up to about 10 bp | Best pure position rule at 5 bp and in the small account; no position rule beat it at low cost | Research default (no change) |
| 2 | **Switch to monthly rebalancing (or a cost-scaled partial rule) when the cost estimate is above about 13 bp** | +2.1 pp at 20 bp, +4.9 pp with a slow signal; the trigger (cost) is observable | Research default, conditional |
| 3 | **Do not use no-trade bands, asymmetric speeds, hysteresis or benefit thresholds on signal-driven targets** | All lost to weekly; bands lost even at matched exposure | Rejected for this use |
| 4 | **Treat forecast smoothing as a forecasting-layer candidate, not a position rule**, and before adopting it measure whether real forecast errors are short-lived | +3.4 to +6.3 pp in the base market; gain disappears with persistent errors | Candidate, needs a historical persistence check |
| 5 | **Add a minimum trade size and an order-count budget for small accounts** | Partial rules lost 19 pp a year at $10,000 with a $1 minimum fee | Design requirement |
| 6 | **Carry signal-breakdown detection into Experiment 2** as a portfolio-level exit | Largest avoidable losses came from dead or inverted signals; no Experiment 1 rule addresses them | Next experiment |
| 7 | **No change to the Phase 3 allocation ranking** | Capped linear beats equal weight under every manager | Confirmed |

## What I'd ask you to decide (none blocks Experiment 2)

1. **Merge.** Phase 4 stays on `research/phase4-dynamic-trading`; nothing merged into main.
   Merging Phase 4.0 and Experiment 1 (or keeping it on the branch until Phase 4 ends) is
   your call.
2. **Historical forecast-error check.** Recommendation 4 needs a measurement of how
   persistent the errors of a real forecast are. It would use existing free data and no
   threshold fitting, but it is the first Phase 4 step that touches historical data, so I'd
   like your yes before starting it.
3. **Phase 3 NaN files.** Seven frozen Phase 3 result files still contain NaN tokens.
   Converting them changes frozen bytes but not content. Leave or convert?

## What this experiment does not justify

- Any specific cost threshold for real trading: the 10–13 bp break-even belongs to this
  simulated signal.
- Any claim that slower trading protects against losses in general: it protects only in
  proportion to how slowly it follows any forecast, right or wrong.
- Starting paper trading. Your instruction stands: paper trading waits until Phase 4 research
  is more mature.
