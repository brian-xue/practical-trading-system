# Paper-to-code specification

Fill this in before writing code for any idea that comes from a paper (plan rev 4, Track G).
It extends the pre-registration; it does not replace it. Code cites this file by path, and
timing tests check the decision and fill times written here. Keep it to about one page.

- **Spec id:** `SPEC-<track>-<nn>` (e.g. SPEC-A-01)
- **Hypothesis / ledger id:** (e.g. A-1)
- **Idea source:** paper | review | agent | own (goes in `idea_source`)
- **Written:** YYYY-MM-DD, commit before any result is seen

## 1. Source
- Paper(s), with year and the table or section the claim comes from:
- What the paper reports (effect size, period, universe, t-statistic):
- Known replications, failures or decay (with sources):

## 2. Universe and dates
- Universe and how membership is known at each date (dataset, availability rule):
- Liquidity floor (default: price >= $3, median dollar volume >= $1M):
- Discovery window (ends 2021-12-31 for Stage 2):
- Locked validation (2022-2026): used only by a committed confirmation run.

## 3. Signal, with exact timing
- Formula, in words and symbols:
- Inputs and the time each becomes public (`pts.data.availability` rule for each):
- Data cut-off for a decision on day t:
- Decision time:
- Fill (default: next session's open) and holding period:

## 4. Portfolio, costs and benchmarks
- Construction (weights, number of names, hedge, rebalancing):
- Cost model (spread estimate, commission, borrow and financing for shorts):
- Benchmarks: the vol + 52-week-high composite and walk-forward ridge (Track E), plus:
- Build vs buy: the funds one could buy instead (e.g. IWM, an ETF for the same factor):
- Economic objective the idea is judged on (alpha, premium or diversification), with the
  margin that would count as "no better" (for the TOST equivalence test):

## 5. Our deviations from the paper
List every difference, even small ones (dates, universe, lag, weights, costs, definitions).

| # | Paper | Ours | Why |
|---|---|---|---|
| 1 |  |  |  |

## 6. Trials this adds
- Number of configurations to be run in discovery, and what varies:
- Permutations (>= 100 exploratory; about 1,000 for a key confirmation):
- What result would freeze the idea, written now:

## 7. Review
- Independent review (before a confirmation run only): findings and responses, linked
  from the ledger entry. See `docs/REVIEW_BRIEF.md`.
