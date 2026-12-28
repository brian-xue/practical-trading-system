# Phase 4 Experiment 3: volatility monetization, dip buying, grid trading and dynamic inventory

Final report, 2026-12-28. Branch `research/phase4-dynamic-trading`. Synthetic markets only: no market
data was used, no parameter was fitted to historical returns, no paper or live trading. The Phase 5
shadow system and `configs/ops/shadow_v1.yaml` are untouched.

> **Corrections v2, 2026-12-28.** Three execution-engine defects were fixed and every affected run
> repeated; the confirmation verdicts are identical. The v1 boundaries described the mean-reversion
> parameter `x_vol` (an innovation volatility) as a stationary deviation size; the claim that "about 20%
> deviations" are needed is withdrawn and replaced by per-policy maps (BOUNDARIES_V2.md). CORE70_dip was
> reassessed against passive benchmarks (CORE70_DIP_ROBUSTNESS.md, post hoc). Questions 4, 7 and 10, the
> summary and the situations table are corrected below; CORRECTIONS_V2_2026-12-28.md lists every change.

> **Corrections v3, 2026-12-28.** A floating-point affordability error (exactly funded whole-share orders
> filled one share short) and an integer-capital crash were fixed; every affected run was repeated and the
> confirmation verdicts are again identical. The monthly constant mix at matched exposure is now the
> primary benchmark for every policy, at screening and at the final historical test; CORE70_dip's lead
> over a matched passive hold also counts the rebalancing gain, so it overstates timing. A Monte Carlo
> power analysis replaces the two-standard-error argument: a ten-year monthly test has 80% power only at
> monthly autocorrelation of about −0.29 or stronger. HISTORICAL_VALIDATION_PROPOSAL.md is at revision 3.
> CORRECTIONS_V3_2026-12-28.md lists every change; V3_TABLES.md has the numbers.

## Summary

Price fluctuations can be monetized only where they contain price-level predictability, usually mean
reversion around a value that is stable enough to estimate. Volatility alone adds nothing: in the
confirmation's three no-predictability markets (IID returns with a premium, a price martingale and GARCH
volatility clustering) none of the 11 dip-buying, grid, deviation or Kelly policies beat a constant mix at
the same average exposure by the 0.25 pp margin. These are 33 policy-market comparisons in three markets,
not 33 independent markets; the largest positive difference was +0.06 pp. Fat tails and regime volatility
gave the same result in exploration only. Where reversion exists the gain is real and grows with
volatility, but it carries short-convexity tail risk, is lost in trends and to structural breaks, and
mostly disappears once the fair value and reversion speed must be estimated. One policy passed the frozen
candidate rule: a 70% held core with dip-buying tranches (CORE70_dip). Its gains over its matched mix are
small (−0.15 to +0.31 pp a year in the hidden-regime markets), and it trails buy-and-hold where the asset
has a premium and no reversion. A post hoc reassessment found that its dip timing adds nothing without
reversion, and that its results against buy-and-hold come mostly from the cash it keeps, which a passive
hold at the same exposure also gets. No implementable opportunity worth building was found for an asset
without independently established reversion.

## Evidence levels used in this report

| level | meaning here |
|---|---|
| Theory | MATH_FOUNDATIONS.md: theorems and hand-checkable examples under stated assumptions |
| Simulation, confirmation | the frozen protocol (PROTOCOL.md, sha256 `ea8822d2…`), seed 31003, 2,000 paired paths per market |
| Simulation, exploratory | exploration (seeds 31001/31002) and mechanism studies (32001/32002) |
| Empirical | published studies and practitioner evidence in LITERATURE_REVIEW.md; no new empirical work here |
| Practical readiness | none: nothing in this experiment is ready for paper or live trading |

## Which measure each claim is about (added in v2)

- **Geometric growth** (mean log growth, pp a year) is the primary measure: every "beat", "pays" and
  "margin" in this report is a difference in it, unless stated.
- **Expected terminal wealth** (log of mean wealth) can rank policies differently, because a policy with
  less exposure gives up the right tail. It is reported as `mean W` and `d_lnEW`.
- **Realized trading profit** is not performance. It was positive on 83 to 99% of paths in markets where
  the same policies lost against both benchmarks.
- **Risk-adjusted** results (drawdown, expected shortfall, time underwater) are reported beside the growth
  figures and were not used to pass any test.
- **Two benchmarks.** The exposure-matched mix asks whether the trading adds anything; buy-and-hold asks
  whether the whole policy beats holding the asset. They often disagree:

| market | policy | vs matched mix | vs buy-and-hold | realized profit > 0 |
|---|---|---|---|---|
| A2, premium, no reversion | GRID_geo_fixed | −0.32 | −3.74 | 99% of paths |
| A2 | CORE70_dip | −0.03 | −0.57 | 98% |
| B2, reversion | DEV_linear | +2.18 | +0.11 | 100% |
| B2 | GRID_geo_fixed | +0.70 | −3.66 | 100% |
| B2 | CORE70_dip | +0.43 | −0.21 | 100% |
| E2, reversion on and off | CORE70_dip | +0.26 | −0.34 | 99% |

Confirmation, pp a year of mean log growth (CONFIRMATION_TABLES.md section 3).

## Documents

| document | contents |
|---|---|
| LITERATURE_REVIEW.md | academic and practitioner sources with links and evidence labels |
| MATH_FOUNDATIONS.md | self-financing wealth, the three "no drift" processes, ten questions, hand examples |
| TAXONOMY.md | 39 policies and 31 markets |
| PROTOCOL.md, protocol.json | frozen confirmation protocol |
| EXPLORATION_RESULTS.md, EXPLORATION_TABLES.md | exploration |
| CONFIRMATION_RESULTS.md, CONFIRMATION_TABLES.md | confirmation and every secondary metric |
| ATTRIBUTION.md | exposure, rebalancing, timing, mean reversion and cost decomposition |
| MECHANISM_RESULTS.md, MECHANISM_TABLES.md | experiments 6.1 to 6.6, invalidation, execution bounds, multiple assets |
| SENSITIVITY_BOUNDARIES.md | the ten decision-boundary questions |
| FAILURE_MODES.md | failure modes, tail risk, hidden risks, trajectories |
| ACCOUNTING_AND_EXECUTION_TESTS.md | the 59 tests and hand examples |
| DECISION_RULES.md | practical rules |
| HISTORICAL_VALIDATION_PROPOSAL.md | a separate future proposal; nothing run |
| RECOMMENDATION_MEMO.md | one page |

## The five situations in the brief

| situation | what the evidence says | evidence level |
|---|---|---|
| 1. Long-term direction unpredictable, short-term structure predictable | Profitable only if the structure is price-level reversion large and fast enough (SENSITIVITY_BOUNDARIES.md question 1); short-term momentum makes the same policies lose | theory, confirmation (F2, F3) |
| 2. Returns unpredictable given all information | No policy beats its matched constant mix; extra trading costs and adds tail risk | theory (Q1), confirmation (F1) |
| 3. Prices fluctuate around a stable value | The favourable case: dip buying, grids and deviation rules all gain (B1, B4) | exploration, confirmation (F2) |
| 4. The value itself moves | Gains shrink as the value's volatility rises. For dip buying and grids the limit depends on the half-life: about 25 to 35% a year at h = 40, about 8% at h = 160 (v2; v1's "about 25%" was one cell). Permanent breaks remove years of gains | mechanism (questions 2, 6; 6.5) |
| 5. Persistent volatility, no level reversion | Same as 2: volatility clustering and regime volatility gave nothing to harvest | confirmation (F1 A6), exploration (A5, A7) |

**Necessary:** price-level predictability (reversion of the price or of a spread), and an information
set that lets the investor estimate it. **Sufficient in these models:** reversion of the size in question 1,
around a value stable enough to estimate, with costs well under the break-even and inventory bounded so
that a break cannot remove more than the harvest. **Observable by a real investor:** realized volatility,
costs, account size and inventory are observable. The reversion itself is harder. Slow reversion
near the boundary (half-life 160 to 320 sessions) implies monthly return autocorrelation of about −0.01 to
−0.04, which a ten-year autocorrelation test on one asset cannot separate from zero. Fast reversion that
also pays (half-life 10 to 20) implies −0.09 to −0.36; a ten-year two-sided test at 5% has 80% power
only at about −0.29 or stronger, 72 to 79% at −0.23 to −0.25, about 45% at −0.18 and 15% at −0.09 (v3
power analysis, V3_TABLES.md section 2; v2 said "about −0.18 or more, two standard errors"). Other tests and independent anchors have more power than one autocorrelation estimate.

## Predictions from the theory, checked

| prediction (MATH_FOUNDATIONS.md section 4) | result |
|---|---|
| No predictability: no policy beats its matched mix by more than costs | Held (F1: 11 policies in 3 markets, none above the margin) |
| Reversion: timing gains scale with deviation size and speed and fall with estimation error; continuous rules capture more than grids at the same turnover | Partly held. Gains scale as predicted and fall with estimation error. DEV_linear captured more in total, but at about five times the grid's turnover; per unit of turnover the fixed grid captured more |
| Trends and breaks: inventory strategies lose; losses scale with inventory at the break | Held (F3; 6.5) |
| Hidden regimes: gains depend on time in reversion and on how fast buying stops | Held; the trend regime is decisive (F4 E1 against E2, E3) |

## The twelve questions

**1. Can an investor systematically monetize price fluctuations without predicting long-term direction?**
Yes, but only by predicting something else: where the price will be relative to a level over the next
weeks to months. Every policy that gained in these runs gained from price-level reversion (the
mean-reversion term in ATTRIBUTION.md accounts for the timing gain in B2, B4 and B5). Not knowing the
long-run direction is compatible with profit; not knowing anything is not.

**2. Without any return predictability?** No. This is a theorem for expected excess wealth (MATH_FOUNDATIONS.md
Q1) and held in simulation for mean log growth against a matched mix in every no-predictability market. What
volatility pumping changes without predictability is the shape of the distribution (median against mean),
not the expected excess.

**3. Which dynamic strategies have a defensible source of positive expected value?** Those whose source is
a stated, separately evidenced reversion: a deviation rule around an estimated value, a wide grid or dip
ladder around a stable value, and relative-value trading between assets with a reverting spread. In
these models the continuous deviation rule had the largest gain where reversion existed and the largest
losses where it did not. Being paid for providing liquidity is a separate, legitimate source (LITERATURE_REVIEW.md
section 2) that this experiment did not model and a daily-bar retail account cannot capture.

**4. Under what assumptions do grids and averaging down become profitable?** (Corrected in v2.) Price
deviations that revert fast enough for their size, around a value stable enough for the half-life. There
is no single size threshold: measured as the stationary SD of the deviation, dip buying and the fixed grid
paid above the margin from 2.5 to 5% at half-lives of 10 to 40 sessions, from 10% at 80 and 10 to 15% at
160; at 320 only the grid did (20%), and dip buying was inconclusive. The fair value had to move less than
about 25% a year at h = 40 and about 8% at h = 160. Each policy has its own map (BOUNDARIES_V2.md); they
should not be transferred. The other conditions are unchanged: spacing wide enough for costs, inventory bounded against breaks and a structural-break probability
below the thresholds in SENSITIVITY_BOUNDARIES.md question 6 (for DIP_peak_dollar about 0.5 to 0.7 over ten
years for a 60 to 80% break; for averaging down only about 0.05 to 0.07).

**5. How much survives uncertainty about fair value and regime?** With an estimated fair value the deviation
rule kept about 20 to 60% of its oracle version; estimated Kelly kept 10 to 45% where reversion was moderate
to strong and lost money where it was weak. Under hidden regimes the sign depends on the other regime: the
deviation rules kept +1.1 to +1.7 pp where it was a random walk or a rare impairment and lost 0.4 to 1.2 pp
where it was a trend. Exploration's oracle Kelly gain of up to +26.8 pp shrank to +11.2 when estimated.

**6. Principal failure modes.** Trends (deviation rules and grids lean against them), permanent breaks
(dip ladders hold maximal inventory at the break), price leaving the grid (the grid stops trading with
either no inventory or full inventory), cash exhaustion in slow declines, estimation error levered into
position size, false invalidations, and whole-share sizing in small accounts. FAILURE_MODES.md has the
numbers.

**7. The smallest predictive information that makes them useful.** (Corrected in v2.) In these models,
enough reversion to sit inside the boundaries of question 4. For slow reversion this is monthly return
autocorrelation of about −0.017 and yearly of about −0.10 to −0.15 (v1 said −0.03 and −0.16 for the
deviation rule, an error of units). One ten-year autocorrelation test on one asset cannot detect that
(standard errors 0.09 monthly and 0.32 yearly). Fast reversion that also pays implies monthly
autocorrelation of −0.09 to −0.36, which it detects with 80% power only at about −0.29 or stronger
(half-life 10 sessions; v3 power analysis). So the claim that the reversion cannot be measured holds
only for slow reversion and only for that test. The most useful information is still structural: a valuation anchor, a contractual or economic link in
a spread, or a known liquidity pattern, established independently of the returns to be traded.

**8. Risks hidden by conventional grid-trading reports.** Realized profit reported as performance (positive
on 99% of A2 paths while trailing buy-and-hold by 3.7 pp), no exposure-matched benchmark, a range chosen
after the fact, favourable intrabar fills, high win rates that short convexity produces by construction,
sizing that does not survive small accounts, and survivorship of the asset (FAILURE_MODES.md section 3).

**9. Which simple strategy captures most of the attainable value?** Where there is no established reversion,
a constant mix or buy-and-hold at the chosen exposure, rebalanced monthly or less, captures all of it. Where
reversion is established, a monthly or threshold-triggered deviation rule with wide bands captured 93 to
109% of a daily rule's net gain in the moderate-reversion markets at a fraction of the turnover.

**10. Which policies deserve historical validation or forward-only observation?** CORE70_dip is the only
candidate under the frozen rule, and its case is weak (small gains, loses to buy-and-hold without
reversion, its best result clears the margin by 0.06 pp). It is worth historical validation only as a
falsification test on assets with an independently argued reason to revert, and only after the
reversion is measured in the way HISTORICAL_VALIDATION_PROPOSAL.md describes. A deviation rule around a
spread with an economic link (relative value) is the second line worth a separate proposal. No policy is
recommended for forward observation now.

Post hoc, against benchmarks calibrated on independent paths (CORE70_DIP_ROBUSTNESS.md): without reversion
CORE70_dip's dip timing was −0.07 to +0.01 pp, so its gap to buy-and-hold there (−0.60 to +0.56) is the
cash it holds. Under reversion its timing was +0.35 to +1.60 pp against a passive hold at the same
exposure, but it still trailed buy-and-hold in B2 and B5. In slow declines and E1 a passive hold at the
same exposure did better. Its terminal wealth was below buy-and-hold's in 13 of 16 markets. A historical
~~test therefore has to compare it with that passive hold, not only with the monthly mix.~~ [v3: the
passive hold credits it with the rebalancing gain under reversion, so it overstates timing. The historical
test uses the exposure-matched monthly mix as the primary benchmark, as in screening, with the passive
holds reported alongside; against the mix it clears the margin in 13 of 31 reverting cells.]

**11. Which approaches should be abandoned?** Re-centring and moving-centre grids (they turn trends into
realized losses), averaging down with growing tranches (expected gain gone at a 5 to 7% break probability),
full grids without a core on assets with a premium, estimated Kelly sizing of reversion trades, tight
price-level invalidation rules, daily-rebalanced deviation rules in high-cost settings, and any claim of a
"volatility harvest" on an asset without predictability.

**12. What evidence would change the conclusions?** An asset or spread with reversion measured
independently of the returns to be traded, inside the boundaries of question 4 and stable across
subperiods; a demonstration that observable information (valuation, flows, market structure) predicts
deviations from a level out of sample; execution that earns the spread rather than paying it (that is, a
liquidity-providing setup with queue position); or a hidden-regime catalog in which trends are rare enough,
supported by data, that the deviation rules' F4 losses disappear. Any of these would move the question
from "no" to "test it historically", not to "trade it".

## What this experiment did not do

No historical returns, no intraday data, no taxes, no borrowing or shorting, no options. The confirmation
uses $100,000 and fractional shares; account-size effects come from the mechanism study only. The
hidden-regime catalog (E1 to E3, B5) is one reasonable set; the candidate result depends on it.

## Reproduce

From the repository root (the confirmation reads its seeds and path count from `protocol.json` and refuses
to start if PROTOCOL.md does not match the stored hash):

The v1 and v2 blocks write into `results/` and `results_v2/`, which are kept as the audit record, and they
now run on the corrected engine. To regenerate those records as they were, run them in a separate clone at
f004235 (v1) or c365adb (v2). `p4e3_analyze.py` takes only `--out` and has no `--help`: run without `--out`,
it rewrites `results/confirm_verdicts.json`.

```
uv run --frozen pytest tests/test_p4e3_inventory.py -q
uv run --frozen python scripts/p4e3_math_checks.py
uv run --frozen python scripts/p4e3_run.py explore --paths 400
uv run --frozen python scripts/p4e3_run.py confirm
uv run --frozen python scripts/p4e3_analyze.py
uv run --frozen python scripts/p4e3_mech.py
uv run --frozen python scripts/p4e3_tables.py
uv run --frozen python scripts/p4e3_confirm_tables.py
uv run --frozen python scripts/p4e3_explore_tables.py
uv run --frozen python scripts/p4e3_figures.py
```

Corrections v2 (writes to `results_v2/`, leaves `results/` untouched):

```
uv run --frozen pytest tests/test_p4e3_execution_v2.py -q
uv run --frozen python scripts/p4e3_run.py confirm --out docs/phase4/exp3/results_v2
uv run --frozen python scripts/p4e3_analyze.py --out docs/phase4/exp3/results_v2
uv run --frozen python scripts/p4e3_mech.py capital --out docs/phase4/exp3/results_v2
uv run --frozen python scripts/p4e3_run.py explore --paths 400 --envs D6_suspension_illiquidity --out docs/phase4/exp3/results_v2
uv run --frozen python scripts/p4e3_v2_compare.py confirm.json mech_capital.json explore.json:D6_suspension_illiquidity
uv run --frozen python scripts/p4e3_v2_study.py param bounds core70
uv run --frozen python scripts/p4e3_v2_tables.py
```

Corrections v3 (writes to `results_v3/`, leaves `results/` and `results_v2/` untouched):

```
uv run --frozen pytest tests/test_p4e3_execution_v3.py -q
uv run --frozen python scripts/p4e3_run.py confirm --out docs/phase4/exp3/results_v3
uv run --frozen python scripts/p4e3_analyze.py --out docs/phase4/exp3/results_v3
uv run --frozen python scripts/p4e3_mech.py capital --out docs/phase4/exp3/results_v3
uv run --frozen python scripts/p4e3_run.py explore --paths 400 --envs D6_suspension_illiquidity --out docs/phase4/exp3/results_v3
uv run --frozen python scripts/p4e3_v2_compare.py --base docs/phase4/exp3/results_v2 --new docs/phase4/exp3/results_v3 --out docs/phase4/exp3/results_v3/v3_compare.json confirm.json mech_capital.json explore.json:D6_suspension_illiquidity
uv run --frozen python scripts/p4e3_v3_study.py bench power
uv run --frozen python scripts/p4e3_v3_tables.py
```

The full test suite is `uv run --frozen pytest -q`.
