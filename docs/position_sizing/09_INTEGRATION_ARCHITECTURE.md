# 09 How a sizing module could connect to the existing system

**Design proposal only. No existing file was changed.** The sizing module would be a pure function that sits between research and the constraint
layer that Phase 3 already built. It proposes weights. It can't loosen a limit, place an order or see the future.

## Where it fits

```
Phase 6 cards (ranges, drivers, dates)     prices up to the decision close     Phase 7 card (event move, optional)
            \                                       |                                     /
             +--------------->  SIZING MODULE (new, pure, no I/O)  <---------------------+
                                            |
                         total exposure g  x  relative weights q      + reasons for every cut
                                            |
                          Phase 3: PortfolioTargets(date, weights, budgets)
                                            |
                          Phase 3: apply_constraints (single name, driver, gross, liquidity)
                                            |
                   +------------------------+------------------------+
                   |                                                 |
         Phase 3 run_portfolio (research)          Phase 5 decision -> pre-trade checks -> ledger
                                                         (a NEW shadow portfolio, never P0, P1 or P2)
```

## The module's contract

| | |
|---|---|
| Inputs | Eligible names and sleeves; driver tags; past daily returns to the decision close; current holdings at the close; dated events; optional tilt in the range 0.5 to 1.5 with the id of its evidence; a settings file |
| Settings with **no default** | Total exposure `g`, single-name cap, driver cap, event loss budget. The module refuses to run until each is given |
| Output | Weights, `g` and `q` apart, one line of reason per cut, the hash of inputs and settings |
| Never does | Estimate expected returns; read confidence; borrow; short; fetch data; write files |
| On missing data | Falls back to equal weight inside the same caps and says so |

Keeping `g` and `q` apart follows Phase 3. It lets every result be compared with equal weight *at the same exposure*, the comparison that exposes most false gains.

## Mapping to existing types

| Need | Existing piece | Gap |
|---|---|---|
| Who may be held | `Opportunity(asset, sleeve, eligible, drivers, …)` | None. `expected_return` stays unused |
| Bear-case loss | `Opportunity.scenario_loss` | Filled by Phase 6; a scenario, never a bound |
| Strategic and active holdings | `Budget` per sleeve | None. An absent sleeve is left unchanged, so a strategic core isn't touched |
| Name and theme caps | `ConstraintSet.max_single_name`, `driver_limits` | None |
| Total exposure | `ConstraintSet.max_gross` | The level is undecided (open since Phase 3) |
| Event limit | Phase 7 `sizing_rule` | Needs an adapter: shares to a weight cap. Same-day reports need one *shared* budget |
| Whole shares | `round_shares=True` | None |
| Trading less | Phase 4: monthly, or partial above about 13 basis points | None |
| Live checks | Phase 5 pre-trade checks: universe, long only, name cap on purchases, cash, turnover | None; they stay the last word |

**Strategic core and active sleeve together.** Limits on one driver must add up across both. A 40% US index core already holds a large share of the
biggest technology companies, so an "active" 5% position in one of them starts from what the core holds. The adapter should
add look-through weights where they are known and say when they aren't.

## Rules for connecting it

1. The module only returns targets. Constraints run after it and can only reduce.
2. A tilt without an evidence id is treated as 1.0.
3. Replaying the same inputs gives the same hash.
4. A "what would change" report shows the difference from equal weight at the same exposure and from doing nothing.
5. Two switches: `tilts off` and `event caps off`. Turning both off must leave equal weight inside caps, tested to the share.
6. Failures leave holdings as they are. They never trigger selling.

## Order of work, if Brian wants it

| Step | Work | Needs |
|---|---|---|
| 1 | Brian sets `g`, caps and the event budget | His decision |
| 2 | Pure module and contract tests on a research branch | His yes |
| 3 | Offline replay beside the existing synthetic suites | Phase 3 code, not merged yet |
| 4 | New shadow portfolio with its own ledger and settings | Phase 5 stable for a few months; his yes |
| 5 | Comparison after 12 months: costs, turnover, limit breaches, tracking against equal weight. **Not** return: a year can't show that | |
| 6 | Paper orders | A separate authorisation |

Shadow portfolios P0, P1 and P2 start on 4 January 2027 on four funds. They test operations, hold no single stocks and should stay as they are.

## Risks

- **Two sizing systems.** Phase 3 already contains fixed-fraction, capped linear and Kelly sizers. This module should call those and not add copies.
- **Silent defaults.** The easiest way to adopt a policy by accident is a default value. Hence none.
- **Look-ahead through holdings.** Weights must use the decision close and fill at the next open, as in Phase 3.
