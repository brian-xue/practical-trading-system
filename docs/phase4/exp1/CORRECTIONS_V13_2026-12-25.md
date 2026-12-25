# Experiment 1 — Correction v1.3: gross-exposure breach and the minimum trade size (2026-12-25)

Review of commit `4d50338`. One remaining risk-control bug, fixed in both the vectorised
simulator (`sim.run`) and the reference executor (`sim.reference_run`). Code and tests: commit
following `4d50338` on `research/phase4-dynamic-trading`. With this correction Experiment 1 is
closed.

## 1. The case

| Input | Value |
|---|---|
| Capital | $1,000 |
| Assets | 2, each at 25% |
| Prices | $100 → $110 for both (open of session 11) |
| Hard cap per name | 30% |
| Gross limit | 50% |
| Minimum trade size | $75 |
| Discretionary target | 25% per name |

After the jump each name is 27.5 / 105 = 26.19% (no cap breach) and gross is **52.38%**.

| Session (close) | Daily before | Weekly before | Daily after | Weekly after |
|---|---:|---:|---:|---:|
| 11 | 52.38% | 52.38% | 52.38% | 52.38% |
| 12 | 52.38% | 50.00% | **50.00%** | 50.00% |
| 13–19 | 52.38% | 50.00% | 50.00% | 50.00% |

Before the fix the daily policy never resolved the breach; the weekly policy did, at its next
non-decision session.

## 2. Root cause

On a decision session the simulator marked a name as mandatory only if (a) the mandatory rules
changed the discretionary request, (b) the name was above its own cap before trading, or (c) it
had a forced exit. Here the discretionary target (25% each, 50% gross) already satisfies the
gross limit, so the mandatory rules changed nothing; neither name was above 30%. Both cuts
(about $12.50 each) were therefore treated as discretionary and dropped by the $75 filter. On a
non-decision session the request starts from the actual pre-trade weights, so the gross rule
did change it and the cuts went: hence the daily/weekly difference.

A second, smaller defect was found while writing the tests: any name whose request a mandatory
rule changed was exempt from the minimum trade size, including a **purchase** that the gross
rule had only scaled down. That exempted a discretionary trade.

## 3. Fix

1. Each session, both executors compute the weights the mandatory rules require starting from
   the **actual pre-trade weights** (`apply_mandatory(w_pre, ...)`: long-only, per-name cap,
   forced exits, gross limit with untradeable names held fixed). Every tradeable name that this
   requires to be cut is a mandatory cut, whatever the discretionary target asks.
2. Only **sales** are exempt from `min_notional`: sales of names with a mandatory cut (from
   step 1, from a changed request, a pre-trade cap breach or a forced exit) and full exits.
   Purchases are always filtered.
3. A new counter `passive_gross_breach` counts sessions whose pre-trade gross exceeds the limit.
4. Blocked names: a name that cannot trade keeps its weight and the gross rule is met by the
   tradeable names. If a sale fails at the open, the breach is recomputed at the next session
   and the cut is sent again. Daily and weekly policies now apply the same mandatory rule at the
   same next executable open.

## 4. Regression tests (`tests/test_position_v13.py`, 10 tests)

| Test | Before (4d50338) | After |
|---|---|---|
| Review case, daily and weekly | daily fails; weekly fails only on the new counter | pass |
| Daily and weekly identical after the breach | fail | pass |
| Unrelated small purchase still filtered (scaled buy of a third name) | fail (buy was exempt) | pass |
| Discretionary trim without a breach still filtered | pass | pass |
| Blocked open: other name cut, blocked name retried next session | fail | pass |
| Untradeable name (carried mark), new breach when it prices again | fail | pass |
| Whole shares and $1 minimum fee, daily | fail | pass |
| Whole shares and $1 minimum fee, weekly | pass | pass |
| No churn after the fix (one cut per name) | fail | pass |

Every test runs both executors and checks they agree. Full suite: **1,198 passed** (1,188 + 10),
ruff clean.

## 5. Effect on published results

None. No published Experiment 1 configuration (frozen confirmation, attribution, turnover,
reviewer reproduction, exploration v1/v1.1/v1.2) sets `min_notional`; it appears only in the
v1.2 reproduction script. The changed code path is reached only when `min_notional > 0`, and
the new counter does not feed any metric. Checked directly: the 4d50338 simulator and the
corrected one give **bit-identical wealth paths** on 16 configurations without a minimum trade
size (4 policies × 4 cost/size settings, 40 paths, 600 sessions). No rerun was needed and the
v1, v1.1 and v1.2 outputs are unchanged.

Diagnostic only (not a published result): with a $75 minimum on a $1,000 account, 40 paths,
the corrected simulator changes paths for every policy, mostly through point 2 above (scaled
purchases are no longer exempt). Mean log-growth differences range from −3.6 pp (partial 0.33,
fractional shares) to +0.1 pp over the 2.4-year window. This matters for any future study of
minimum trade sizes, not for Experiment 1's conclusions.

## 6. Remaining limitations

The v1.2 list stands (pro-rata buy scaling is not integer-optimal, cap trim uses requested-set
fees, only delisting cancels a pending exit, volatility estimates still see suspended prints,
a passive per-name breach is cut the next session). In addition: the gross rule scales all
tradeable names proportionally; it does not choose which name to cut by cost or forecast.
