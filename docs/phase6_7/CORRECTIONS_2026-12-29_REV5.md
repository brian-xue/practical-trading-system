# Corrections, revision 5 (review of revision 4.1 and Part 2)

2026-12-29. Reviews commit 2c49c98 (revision 4.1). The review script was run as supplied and
every finding was then rebuilt with our own code before anything changed. New numbers come from
`scripts/p6p7_rev5.py` (output `results/p6p7_rev5.json`, 2,000 simulated journals per cell, about
30 minutes) and `scripts/p6_ai_costs_rev5.py` (output `results/p6_ai_costs_rev5.json`, no API
calls) [C]. They are synthetic stress tests on stated assumptions, not market estimates. The
revision 4 and 4.1 scripts and outputs are unchanged.

Nothing here starts an experiment, changes a forward record, touches Track A or the sealed
forecasts, calls a paid API or moves money. No gate was loosened. The E6-1 gate is stricter and its
conclusion weaker; the AI cost conclusion is unchanged in direction and corrected in size.

## 0. The review, reproduced and checked

| Finding | Reproduced? | Our check |
|---|---|---|
| E6-1: a copy of consensus passes 25/36 while losing on total error | Yes, exactly (totals BA 116, BB 116, BG 86, BH 152, BS 188; 25 wins against BG) | The example is against revision 4 (single benchmarks). Under revision 4.1 the best benchmark becomes an average and that journal fails, but a different journal passes 4.1 (doc 14 §1). The finding holds for both |
| F1 rewards copying a wrong AI forecast | Yes (H1 11, A2 = H2 16, outcome 10: F1 holds, error is 5 points worse) | Holds |
| X4 used the latent copula correlation as the observed error correlation | Yes (latent 0.6 gives observed 0.394; observed 0.6 needs latent 0.821) | Holds |
| Doc 08 per-year loss mixed horizons | Yes ($5k: 0.359% a year once each cell is divided by its expiry) | Holds |
| Cost tiers compared on unequal workloads | Yes (OpenAI mixed stack 2.66 above small-only 2.23 in revision 4's tables) | Holds. **Partial challenge:** the review's own cost tables reuse revision 1's Gemini price ($1.50/$9.00 for a model that lists at $0.75/$3.75 until 2027-01-01) and its caching saving ignores write costs and minimum prompt lengths, so its dollar figures should not be quoted either |
| Experiment schedule breaks the $10 month | Yes (X1 + X2 in one month: $4.63 tokens, but cash with two $5 prepay minimums above $10) | Holds |

One error of our own was found while checking: the revision 4.1 E7-2 summary counted the
"company oracle" (a forecaster told each name's true effect, a power row) as mechanical, which put
the worst mechanical pass at 28.5%. Excluding it, the worst is 1.6% (§5). The script is fixed, the
summary fields were recomputed from the stored rows, and a regression test checks the filter.

## 1. P0.1 E6-1 and E6-2 evaluation

**Before.** Choose the benchmark with the lowest total error after the fact (revision 4.1:
including pre-declared averages), count cards where the forecast is closer, pass at 25 of 36.
**After** (doc 14). Loss is absolute error divided by a scale declared and hashed on the card,
averaged by driver; an exact one-sided driver sign-flip test against **each** benchmark that is
present on at least half the cards and 8 drivers; pass only if all reject at 0.05; futility stop
at 24 cards if any differential is zero or below; no count threshold.

| Base world, 36 cards | Worst no-skill pass | q = 0.2 | q = 0.3 | q = 0.5 |
|---|---|---|---|---|
| Revision 4 | 29.1% | 41.8% | 50.2% | 71.3% |
| Revision 4.1 | 0.7% | 8.6% | 14.2% | 32.4% |
| Revision 5 | 0 | 1.8% | 6.5% | 26.2% |
| Revision 5 at 72 cards | 0 | 14.1% | 33.5% | 76.0% |

q is the share of the error variance left by the best fixed blend that the forecaster removes.
Revision 4's power is not skill: its no-skill pass rate was as high. Across ten worlds (heavy
tails, driver correlation 0.5, independent cards, misdeclared scales, high missingness, no
consensus bias, 48-96 cards) no null forecaster passed revision 5 more than 0.2% of the time.
Alternatives compared: win counts against every benchmark (safe, almost no power), bounded
relative loss (safe, weak), squared loss (safe, about ten points more power in light tails, none
under t2.5 tails or misdeclared scales), an ex-post convex-combination guard (little change).
**Choice:** scaled absolute loss primary, squared secondary; Brian may switch before the first card.
**Consequence:** 36 cards are a learning record; a real test of a large edge needs about 72.

E6-2 **before:** differing calls scored against 50%, pass at 16 of 20; copying history passed 11%,
the mean of available rules 18%. **After:** each benchmark's side of consensus is a competing call;
exact sign test on discordant pairs against every benchmark present on half the differing cards;
worst no-skill pass 0.4%, power 35% at q = 0.5 on 60 cards. Not driver-clustered (limitation).

Regression tests (`tests/test_p6p7_rev5.py`): the review's journal; a journal that defeats
revision 4.1; copies of every set member; strict improvement passes; unit and scale invariance; one
huge card; low coverage; no eligible benchmark; exact sign flip; E6-2 copies and minimum calls.

## 2. P0.2 Human-AI evaluation (ai/03)

**Before.** F1: "H2 moves toward A2 and is closer to the outcome than H1" could hold when H2 copies
a wrong A2 (the review's example). **After.** Four contrasts scored against resolved outcomes with
the E6-1 loss: Q1 H1 vs A2 (two-sided), Q2 H2 vs H1, Q3 AI beyond extra time, Q4 H2 vs A2. After
H1 is sealed a coin decides whether the second pass is H2 (AI shown) or H1' (same time, no AI), so
Q3 separates AI from thinking time. Familiarity strata are recorded and reported, never decisive.
Power at 36 cards (2,000 studies per row): Q1 5-17%, Q2 19-43%, Q3 6-20%, Q4 13-43%; at 144 cards
Q2 49-92% and Q4 33-94%, Q3 at most 55%. Every contrast is exploratory below 144 cards; X6 is
where time and comprehension can be shown sooner.

## 3. P1.1 Agent-vote correlation (ai/04 §4, X4)

**Before.** The copula's latent correlation was read as the observed correlation of binary errors.
**After.** The latent value is solved for the observed target (`pts.research.agent_votes`).

| Accuracy 0.7, observed error correlation | 0.2 | 0.4 | 0.6 |
|---|---|---|---|
| Latent correlation needed | 0.33 | 0.61 | 0.82 |
| Majority of 9, revision 5 / revision 4 reading | 78.5% / 81.8% | 73.9% / 77.1% | 71.5% / 74.0% |

A 2-point gain from three agents needs observed correlation at or below about 0.44. X4 rule:
drop voting if the lower 90% bound of the observed correlation is above 0.44; keep testing only if
the upper bound is below 0.30 and the vote beats the best single agent by at least 2 points.

## 4. P1.2 AI costs (ai/05, ai/06)

**Before.** Tiers costed on different workloads and stages; caching without write cost or minimum
length; Gemini at an old price. **After.** One workload (60 names, same tokens, stages and coverage)
for every tier and provider; prices from official pages on 2026-12-29, including Gemini Flash
rising from $0.75/$3.75 to $1.50/$7.50 per million tokens on 2027-01-01 and Gemini 4 cache writes
billed from 2027-01-12; Anthropic cache writes at 1.25x and reads at 0.1x; batch 50% off.

| Monthly, identical workload, batch and cache | Small | Mid | Flagship |
|---|---|---|---|
| Anthropic | $0.31 | $6.18 | $12.36 |
| OpenAI | $0.31 | $3.08 | $24.65 |
| Google | $1.16 | $4.68 | $12.51 |

Savings, applied in order to an all-flagship baseline (Anthropic $110): model selection $103.55,
deterministic filter $2.06, local inference -$0.18 (the local model costs more in electricity than
the calls it saves), batch $0.83, caching $0.09, reduced coverage $0.01. Routed stack per month:
Anthropic $4.50 without batch or cache, $3.43 with; OpenAI $6.44 / $5.73; Google $5.55 / $3.84
($3.62 at December prices). Recurring costs are not approved and are separate from the one-time
experiments: X1 $6.58, X2 $3.20, X6 $0.29 at batch prices; $16.21 with a 1.5x margin and repeat
runs; $19.70 cash over three months (M1 $7.46, M2 $7.24, M3 $5.00) because each provider requires
a $5 prepayment, so no month passes $10. The $10 cap remains a proposal.

## 5. P1.3 Options (docs 07, 08, 12)

- **Annualisation (doc 08 §3.5).** Before: mean gap over each cell's whole horizon called annual
  (0.35% at $5k, 0.21% at $100k). After: each cell's gap divided by its expiry (0.5, 1 or 2 years)
  before averaging: 0.36%, 0.31%, 0.27%, 0.19% a year at $5k, $25k, $50k, $100k, about 74%, 64%,
  57% and 39% of the paper advantage. Conclusion unchanged.
- **Alpaca (doc 07).** Before: read as "no data in the latest 15 minutes", i.e. history usable.
  After: the Basic plan withholds the most recent 15 minutes, history starts February 2024, the
  options feed is indicative rather than OPRA, and a forum report of 404 errors on historical option
  quotes means historical quotes need an account test.
- **ThetaData Free (doc 07 §7).** Verified on the API docs: EOD report generated at 17:15 ET, quote
  is the last OPRA NBBO at that time, records carry `created` and `last_trade` times but no quote
  time. Whether the Free tier returns bid and ask (the pricing page lists quotes as paid) and the
  archive licence need an account test. Leakage rule: E7-2 uses the day D-1 record for
  announcements on day D until the test shows when the quote was set.
- **E7-2 under the final protocol** (2 burn-in, 16 scored seasons, 8-season futility stop): the 21
  mechanical forecasters pass at most 1.6% after futility (a 160-move blend at name SD 0.3); a
  fresh-seed check gives 0% for fixed haircuts with t3 tails or persistent season errors and for a
  40-move blend; the informative reference case passes 50%. E7-2 stays optional.

## 6. Part 2: X1, X2 and X6 prepared, not run

`experiments/ai/` holds the three packages: dataset builders (EDGAR only, Track A names excluded),
gold-label and freeze scripts that hash ground truth before any model output exists, prompts,
JSON schemas, model adapters with mock responses, scoring scripts, and decision rules for cheaper,
stronger or no model. `src/pts/ai_eval/` holds the shared harness: a budget object that refuses a
call that would pass the cap, a cost log per task, and a live switch that needs both a flag and an
environment variable. `tests/test_ai_eval.py` runs every package offline on mock responses. Brian's
effort and the approvals are in `EXECUTION_CHECKLIST_REV5.md`.

## 7. Limitations that remain

- Every E6-1 number is from a simulated world with Gaussian or Student-t errors and an edge spread
  evenly over cards; real edges are likely concentrated and real errors have breaks.
- E6-2's sign test is not driver-clustered.
- The human-AI contrasts cannot reach a verdict at the journal's size; they are exploratory.
- Free-tier quote fields at ThetaData and historical quotes at Alpaca are untested.
- Prices and model availability change; the cost script must be rerun with checked prices before
  any spend.
