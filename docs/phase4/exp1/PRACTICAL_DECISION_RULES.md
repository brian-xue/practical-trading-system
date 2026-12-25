# Experiment 1 — Practical decision rules

These rules summarise what the synthetic experiments support. They describe a simulated
ten-asset market with a short-lived, noisy forecast and linear costs. They are research
conclusions to be tested on historical and forward data, not validated trading rules and not
personal financial advice.

Evidence strength: **strong** = frozen confirmation, large and consistent effect;
**moderate** = confirmation in some cells or exploration with large effects; **weak** =
exploration only, small effects, or theory without a direct test here.

## Summary table

| Question | Short answer | Evidence |
|---|---|---|
| 1. Target rises from 10% to 15%. Trade now? | Yes at the next scheduled rebalance, the full 5 pp, unless costs are high | Strong |
| 2. Position drifted slightly above target. Sell? | No, wait for the scheduled rebalance | Moderate |
| 3. Target changes every day. How closely to follow? | Not daily. Smooth the forecast over about a week and rebalance weekly | Strong (base market) |
| 4. Signal weakened but still positive. Reduce? | Follow the smoothed forecast's target; don't add a separate rule | Moderate |
| 5. Asset temporarily ineligible. Liquidate? | At the next scheduled rebalance, fully | Moderate |
| 6. New opportunity requires selling another position | Do the rotation at the scheduled rebalance; only if the forecast gap survives smoothing | Weak to moderate |
| 7. Costs rise | Rebalance less often (roughly monthly above ~13 bp), not partially every day | Strong |
| 8. Forecast unreliable | Reduce gross or move to the slow benchmark; don't just stop adjusting | Weak |

## 1. "My target weight has increased from 10% to 15%. Should I trade now?"

- **Information needed:** the new target, current weight after price drift, the cost
  estimate, the date of the next scheduled rebalance.
- **Rule:** trade the full gap (to 15%) at the next scheduled rebalance. With costs under
  about 10 bp per side the schedule is weekly; above about 13 bp, monthly.
- **Trade size:** the whole gap, 5 pp of wealth, adjusted for drift since the last
  rebalance.
- **Rationale:** weekly full rebalancing beat every partial or banded daily rule at 5 bp.
  Partial steps keep chasing an old target; full steps at a lower frequency do better at
  equal turnover.
- **Applies when:** the change comes from a forecast that lasts at least a few sessions.
- **Fails when:** the account is small and pays a minimum fee per order (keep the frequency
  low); or the change is a one-day spike in a noisy forecast (smooth first, rule 3).
- **Evidence:** strong (C1, C2: daily −5.9 / −29 pp, partial 0.2 −0.6 / +0.4 pp against
  weekly).

## 2. "My position has drifted slightly above its desired weight. Should I sell?"

- **Information needed:** current weight, target, scheduled rebalance date.
- **Rule:** no separate trade; the scheduled rebalance takes care of drift.
- **Trade size:** none until the next rebalance.
- **Rationale:** price drift was under 2% of turnover. A rule that trades on drift alone
  spends costs on almost nothing. No-trade bands, which are designed for this case, lost
  money here because the target itself moves much more than drift does.
- **Applies when:** rebalancing happens at least monthly.
- **Fails when:** the drift is large enough to breach a risk limit (per-asset cap, driver
  limit). Risk limits are mandatory and are not subject to bands or schedules.
- **Evidence:** moderate (turnover decomposition; band results).

## 3. "My target allocation changes every day. How much should I follow it?"

- **Information needed:** the raw forecast history.
- **Rule:** average the forecast over roughly the last week (an exponential average with a
  5-session half-life), build the target from the averaged forecast, and rebalance weekly or
  move half the gap each session.
- **Trade size:** from the smoothed target, not the raw one.
- **Rationale:** removing forecast noise cut turnover by about 30% in the ablation (41.6× to
  29.2×). Averaging removes much of it before it becomes trades: +3.4 to +6.3 pp a year in the base market with less turnover. This is a
  change to the forecast, not to position management.
- **Applies when:** forecast errors are short-lived compared with the signal.
- **Fails when:** forecast errors persist for weeks (C4: no gain or a small loss), or when
  orders carry a minimum fee in a small account (C9).
- **Evidence:** strong for the base market; the persistence of real forecast errors is
  unknown and decides whether this holds.

## 4. "A signal has weakened but remains positive. Should I reduce exposure?"

- **Information needed:** the smoothed forecast.
- **Rule:** let the target follow the smoothed forecast (a weaker forecast gives a smaller
  weight under capped linear sizing) at the normal schedule. Don't add hysteresis or a
  separate "weak signal" rule.
- **Trade size:** whatever the target change implies at the next rebalance.
- **Rationale:** hysteresis (holding weak positions longer) cut turnover by at most 11% and
  still lost 2.5–4 pp to weekly rebalancing.
- **Fails when:** the weakening is the start of a signal breakdown (rule 8).
- **Evidence:** moderate (exploration, family G).

## 5. "A previously eligible asset becomes temporarily ineligible. Should I liquidate immediately?"

- **Information needed:** whether the ineligibility is a forecast change or a risk or
  tradability event.
- **Rule:** for a forecast change, exit fully at the next scheduled rebalance. For a risk
  limit breach or a mandatory exit, act at the next session regardless of schedule.
- **Trade size:** the full position.
- **Rationale:** bands that left residual positions in names with zero target let gross
  drift to 0.85 and held names for years. Forcing a full exit restored exposure control.
- **Fails when:** the asset cannot be traded (no price, halted). The runner then leaves the
  position alone, neither trading it nor marking it to zero, until a price returns; how long
  to tolerate that is the Phase 3 stale-price rule (five sessions, then terminate).
- **Evidence:** moderate.

## 6. "A new attractive opportunity appears, but buying it requires selling an existing position."

- **Information needed:** smoothed forecasts of both names, costs on both legs.
- **Rule:** rotate at the next scheduled rebalance if the smoothed forecasts still justify
  it; sale proceeds fund the buy in the same session.
- **Trade size:** to the new target weights.
- **Rationale:** a rotation pays costs twice. Weekly rebalancing on smoothed forecasts already
  filters short-lived differences between names.
- **Fails when:** the sale fails or fills partially; the buy is then scaled down to the cash
  actually received (the runner never spends unavailable proceeds).
- **Evidence:** weak to moderate (no experiment isolated rotations).

## 7. "Trading costs suddenly increase. How should the policy respond?"

- **Information needed:** the current cost estimate.
- **Rule:** lower the frequency. As a guide from this market: weekly up to about 10 bp,
  monthly above about 13 bp. A partial rule whose speed falls with the square root of cost
  is an acceptable alternative above about 8.5 bp.
- **Trade size:** full moves to target at the lower frequency.
- **Rationale:** at 20 bp monthly beat weekly by 2.1 pp and the cost-scaled partial rule by
  2.0 pp; daily lost 29 pp.
- **Fails when:** the signal is very fast (half-life about one session), where nothing
  captures it net of costs.
- **Evidence:** strong (C2, C8; break-evens in `ECONOMIC_ATTRIBUTION.md`).

## 8. "The forecast has become unreliable. Should the portfolio stop adjusting, reduce exposure, or return to a simple baseline?"

- **Information needed:** a running measure of realised forecast skill.
- **Rule (hypothesis):** reduce gross or return to the slow benchmark (monthly rebalancing
  of the last trusted target, or the equal-weight benchmark) once realised skill has been
  near zero for a set period. Stopping adjustment altogether freezes whatever the last
  forecast happened to say.
- **Rationale:** when the signal vanished (C6), every rule that kept trading lost money after
  the break; monthly lost least. No rule here detects the breakdown.
- **Evidence:** weak. This is the main question passed to Experiment 2.
