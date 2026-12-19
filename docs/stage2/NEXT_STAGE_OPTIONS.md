# Next-stage options

> **Superseded in part (2026-12-19):** the recommendation below is replaced by
> `docs/strategy/PROFITABILITY_FIRST_STRATEGIC_REVIEW.md` (section 8 says what changes) and
> `docs/strategy/PROPOSED_PROFITABILITY_ROADMAP.md`. The option analysis is kept as written.

Revision 1, 2026-12-19. Compares the six directions in Brian's brief of 2026-12-19, restates what
success should mean for the project, and proposes stopping rules. It starts nothing. Facts come
from `CONSOLIDATED_HYPOTHESIS_EVIDENCE.md`; reasoning about causes and literature from
`RESEARCH_STRATEGY_AUDIT.md`.

No option below carries a numerical expected return, success probability or score, because the
evidence does not support one. Ratings are words with their reasons.

## 1. What success should mean

Brian's brief separates five objectives. They have different evidence standards and different
answers.

| Objective | Standard of evidence | Where we stand [M / I] | Achievable here? [I] |
|---|---|---|---|
| 1. Statistically defensible alpha | A preregistered effect net of costs, confirmed prospectively (level 3) | None. No line passed level 2. | Unlikely with free US data, about 10 years of history and an individual's costs (audit section 2.4) |
| 2. A practically useful portfolio | Sensible risk, low cost, robust to being wrong; does not need alpha | Not built. The research never produced a portfolio to hold. | Yes. Mostly a matter of allocation, rebalancing and cost control |
| 3. Better risk-adjusted performance than an appropriate benchmark | Net ΔSharpe or drawdown improvement over a fair benchmark, large enough to measure | No tested line beat its benchmark net of costs. H-1 improved crisis behaviour in one episode. | Hard to show statistically for any realistic gain (MDE table, audit 2.3) |
| 4. A reliable research and paper-trading platform | Reproducible runs, point-in-time data, honest records | Research side largely done: snapshots, ledger, preregistration guards, cost model, PIT data. Paper trading not started (by rule). | Yes, already mostly achieved |
| 5. Reproducible research and educational content | Documented methods, results and mistakes | Substantial: blog knowledge base, negative results, statistical pitfalls, data-quality incidents, case studies. Needs consolidation. | Yes, close to done |

Objectives 4 and 5 are mostly met. Objective 2 is reachable without research. Objectives 1 and 3
are where all the effort went and where this setup is weakest.

## 2. Is a simple diversified benchmark already the better practical answer?

For objective 2, yes [I].

The evidence:

- Nothing we tested beat equal weight or the index net of costs [M].
- 79% of active US large-cap funds underperformed the S&P 500 in 2025 (SPIVA). The long-horizon
  rates are higher.
- Optimised portfolios rarely beat naive diversification out of sample (DeMiguel, Garlappi and
  Uppal 2009).
- Diversification captures the rare large winners that drive equity returns (Bessembinder 2018).

A low-cost, broadly diversified stock and bond index allocation, rebalanced on a schedule, gets
most of what systematic research could add for an individual, with almost no ongoing work.

Limits of this statement: I do not know Brian's horizon, income needs, taxes or risk tolerance,
and those decide the mix. This is a research conclusion about what the evidence supports, not
personal financial advice.

What a custom system could still add on top of such a benchmark [I]: rule-based rebalancing,
volatility-aware sizing, and possibly a small trend sleeve as a crisis diversifier. Each is a
risk-management choice whose benefit is plausible but not measurable on our data in a reasonable
time.

## 3. The options

Every option is described under the same ten headings.

### A. Continue the remaining Stage 2 equity alpha hypotheses

- **Economic rationale:** underreaction and limits to arbitrage in single stocks. Published and
  decaying (McLean and Pontiff 2016).
- **Independence from failed lines:** low. Same universe, data, target and mechanism as most
  failures (audit 2.1).
- **Data:** what remains untouched: S&P 400 outside A-2's 2017-2021 discovery screen;
  parked SUE/EAR (failed the power gate); H-N3 (needs a text rule).
- **Identifiability and power:** low. The same 5-year windows. Remaining event families failed
  the 1.0% MDE gate.
- **Implementation feasibility:** high; the infrastructure exists.
- **Research cost:** moderate per test, given the governance overhead.
- **Potential economic value:** low on current evidence. Effects measured so far are small or
  eaten by costs.
- **Educational and infrastructure value:** low. Mostly repeats lessons already recorded.
- **Overfitting and window-reuse risk:** high. Most equity blocks are seen or used.
- **Continue if / abandon if:** continue only if a candidate passes a power gate at a realistic,
  decay-adjusted effect size (section 4). Otherwise abandon.

### B. Systematic risk premia and diversified portfolio construction

- **Economic rationale:** strong. Compensated risk (equity, term, credit, commodity, possibly
  carry and trend) plus diversification. Decades of out-of-sample evidence from many markets.
- **Independence from failed lines:** high for the question. It asks how to combine premia, not
  whether a signal predicts.
- **Data:** ETF prices back to about 2004-2007 for the main asset classes, free (Tiingo,
  Alpaca); Ken French and FRED data longer. No futures or carry data at good quality for free.
- **Identifiability and power:** low for claims of outperformance (ΔSharpe MDE about 0.5 at 20
  years). Adequate for describing risk, drawdowns and correlations, which is what portfolio
  construction needs.
- **Implementation feasibility:** high with ETFs and monthly rebalancing.
- **Research cost:** low to moderate, if it does not become a new signal search.
- **Potential economic value:** moderate to high relative to an undiversified or high-cost
  portfolio. Low relative to a simple index allocation, which it largely is.
- **Educational and infrastructure value:** high. It uses the snapshot, cost and simulator code.
  It teaches the part of finance most relevant to an individual.
- **Overfitting and window-reuse risk:** moderate. The main temptation is optimising weights on
  the same history. Mitigated by fixing simple rules (equal risk, fixed weights) up front.
- **Continue if / abandon if:** worthwhile if framed as building and documenting a sensible
  portfolio with fixed rules. Abandon if it turns into searching weight sets for the best
  backtest.

### C. Cross-asset strategies with liquid, accessible instruments

- **Economic rationale:** moderate. Trend and carry across asset classes are documented
  (Moskowitz, Ooi and Pedersen 2012; Koijen et al. 2018). The predictive basis of trend is
  disputed (Huang et al. 2020).
- **Independence from failed lines:** moderate. H-1 already tested trend on 6 ETFs; D-0 tested
  a volatility signal on SPY.
- **Data:** ETFs only. Carry needs futures curves or currency rates that free ETF data covers
  poorly. The 6 H-1 ETFs have every block seen.
- **Identifiability and power:** low. H-1 had 19 years and p 0.54.
- **Implementation feasibility:** moderate. Fine for trend on ETFs; poor for carry.
- **Research cost:** moderate.
- **Potential economic value:** uncertain. Plausible as a diversifier, not provable here.
- **Educational and infrastructure value:** moderate.
- **Overfitting and window-reuse risk:** high for the ETFs already studied, moderate for new
  ones.
- **Continue if / abandon if:** only as a fixed-rule sleeve inside option B, not as a separate
  alpha track.

### D. Risk forecasting, drawdown management and capital allocation

- **Economic rationale:** strong for risk control. Volatility is predictable, returns much less
  so. Volatility management helps risk but not real-time returns (Cederburg et al. 2020).
- **Independence from failed lines:** high. H-3 HAR exists. B-1b showed the HAR baseline
  under-forecasts (backlog).
- **Data:** daily ETF and index prices, VIX. All free and long.
- **Identifiability and power:** good for forecast accuracy (daily data, many observations).
  Low for showing better returns.
- **Implementation feasibility:** high. Forecast evaluation code exists.
- **Research cost:** low to moderate.
- **Potential economic value:** moderate. Mainly fewer and smaller drawdowns, sizing that
  matches a stated risk budget.
- **Educational and infrastructure value:** high.
- **Overfitting and window-reuse risk:** low to moderate. Forecast tests use many observations
  and fixed baselines.
- **Continue if / abandon if:** continue if it serves option B's portfolio (sizing, rebalancing
  bands). Abandon as a standalone volatility-forecasting contest.

### E. Keep the prospective records, pause new historical alpha research

- **Economic rationale:** neutral. It preserves the only independent tests left (D-0 forward,
  H-E2).
- **Independence from failed lines:** n/a.
- **Data:** the forward collectors exist.
- **Identifiability and power:** low. First looks no earlier than Jan 2030; H-E2 MDE 2.3% at 36
  months.
- **Implementation feasibility:** high, with modest monthly and daily operating effort on
  Brian's Mac: `forward_vrp.py` monthly from the Dec 31 close; `forward_8k.py` every trading
  evening from 2027-01-29.
- **Research cost:** low, but not zero. A daily collector is a real chore.
- **Potential economic value:** low in expectation; useful as honest evidence either way.
- **Educational and infrastructure value:** moderate. It demonstrates prospective evaluation.
- **Overfitting and window-reuse risk:** none. Forward data is new by construction.
- **Continue if / abandon if:** keep running while the effort stays small. Consider dropping
  H-E2's daily collection if it becomes a burden, recorded as abandoned, not as a result.

### F. Conclude and consolidate into a reproducible research and educational project

- **Economic rationale:** not economic. It locks in the value already created.
- **Independence from failed lines:** n/a.
- **Data:** none needed.
- **Identifiability and power:** n/a.
- **Implementation feasibility:** high.
- **Research cost:** low to moderate: editing the blog knowledge base, a final summary, a
  repository README that explains the design, tagging a release.
- **Potential economic value:** none directly.
- **Educational and infrastructure value:** high. The record of careful negative results,
  mistakes caught and methods is uncommon and useful to others.
- **Overfitting and window-reuse risk:** none.
- **Continue if / abandon if:** done when the summary, the blog series and a tagged release
  exist.

### Summary

| | A equity alpha | B premia and portfolio | C cross-asset | D risk and allocation | E forward records | F consolidate |
|---|---|---|---|---|---|---|
| Rationale | weak (decayed) | strong | moderate | strong for risk | neutral | n/a |
| Independence | low | high | moderate | high | n/a | n/a |
| Power for its own question | low | adequate for risk, low for returns | low | good for forecasts | low | n/a |
| Cost | moderate | low-moderate | moderate | low-moderate | low | low-moderate |
| Window-reuse risk | high | moderate | high | low-moderate | none | none |
| Educational value | low | high | moderate | high | moderate | high |

## 4. Stopping criteria and budgets

These are proposals for Brian to accept, change or reject. The numbers are choices [A], not
estimates.

**Project-level rules:**

1. **No new historical alpha hypothesis** unless all three hold before any code:
   - It has at least 50% power at a realistic effect size. "Realistic" means the published
     effect reduced by about the post-publication decline McLean and Pontiff report (58%),
     or a stated lower prior.
   - Its window is unseen for that family and universe.
   - Its economic margin is net of costs.
   Tests below 35% power are recorded as "not identifiable" and not run.
2. **Rigour in proportion to stakes.** Audit depth, simulation size and governance scale with
   power and potential value. A test that cannot change a decision gets a light record, not a
   full freeze.
3. **A time budget per direction.** For example, a fixed number of part-time weeks, decided
   before starting. When it runs out, write up and stop, whatever the state. I suggest Brian
   choose the number; I have no basis to estimate one.
4. **No new infrastructure** unless an admitted question needs it. Engineering ideas go to the
   backlog.
5. **Project-level stop for alpha search.** If the next admitted alpha candidate (if any) fails,
   end historical alpha research for this project and record it.
6. **"The next step is another audit" needs a reason.** Each brief or recommendation that
   proposes more checks states what decision the check could change.

**For options B and D, if chosen:**

- Fix simple portfolio rules before looking at any backtest: weights, rebalancing, sizing.
- Judge them on risk (volatility, drawdown, recovery time) and cost, not on beating the benchmark.
- Report return differences with their MDE so nobody reads an underpowered gap as evidence.

## 5. Recommendation

**My recommendation: E and F now, then B with D folded in as a bounded portfolio project, only
if Brian approves a Stage 3 [I].**

1. **Stop A.** End historical equity alpha research. The evidence and power analysis say more
   tests of this kind will mostly return "insufficient" or "small".
2. **Keep E.** Run the D-0 and H-E2 forward records as long as the effort stays small. They are
   the only independent tests left and cost little.
3. **Do F.** Consolidate the research record into a finished, reproducible project: a final
   summary, the blog series, a tagged release.
4. **Then, if Brian wants to keep building, do B+D as one bounded project.** Define a simple
   diversified ETF portfolio with fixed rules and volatility-aware sizing. Optionally add a small
   trend sleeve (C) as a diversifier. Evaluate it on risk and cost, with the simple benchmark
   of section 2 as the reference. This needs a Stage 3 approval and a time budget.

**The strongest argument against it.** Option B+D cannot be validated on our data either. Its
claimed benefits (crisis protection from trend, smoother drawdowns from volatility sizing) come
from other people's long samples. Our own H-1, with 19 years, could not distinguish them from
noise. And a plain index allocation already provides most of the benefit. So B+D would mostly be
a well-built, well-documented implementation of known ideas, valuable for learning and for having
a rule-based portfolio, but not a source of measurable extra return. If Brian's goal is
measurable outperformance, the honest answer is that this project cannot deliver it, and F alone
is the cleaner end.

**The strongest argument against stopping A.** We tested only published ideas in the most
efficient market. Genuinely new data or less efficient markets were never tried, and a small real
edge could exist that our framework could not detect. My answer: the same power limits apply to
any new idea on our data, and new data usually costs money, which is outside the rules.

## 6. Decisions for Brian

1. **Close historical equity alpha research (option A)?** Recommended: yes.
2. **Which direction next:** E and F only, or E and F plus a bounded B+D portfolio project
   (needs Stage 3 approval and a time budget)?
3. **Adopt the stopping rules in section 4**, changed as you see fit?

The older open items (Tiingo free-tier limits, the LM dictionary licence, the stage-1-final tag
and backup) do not depend on these decisions.
