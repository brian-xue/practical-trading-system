# P6 Part 2, doc 08: Failure modes and adversarial review of the AI research plan

Phase 6, AI-assisted research direction. Written 2026-12-29.

## 1. The strongest case against this whole direction

1. **There is no evidence it makes money.** The one live test (AI-Trader) found most LLM agents did
   poorly; the strong backtests are contaminated. Our own historical research (Stages 1 and 2) found
   no edge. AI changes how fast we can read, not whether the market already knows what we read.
2. **AI pushes everyone toward consensus.** The same models read the same filings for millions of
   users and institutions. Knowledge that is cheap to acquire is priced quickly.
3. **The binding cost is Brian's time, not tokens.** At $25 an hour, three hours a week needs a 39%
   annual excess return on a $10k account. No AI pipeline changes that unless it cuts his time.
4. **A pipeline creates the illusion of rigour.** Dashboards, citations and confident summaries can
   make thin evidence look solid and encourage trading.
5. **Sample sizes are tiny.** A year of cards cannot separate a modest edge from luck (doc 07 §6).

These arguments are strong. The plan below survives them only because it is cheap, measures before
acting, and has a stated stop rule.

## 2. Failure modes

| # | Failure | Where | Consequence | Control | Residual risk |
|---|---|---|---|---|---|
| 1 | Lookahead contamination | Any historical evaluation | Overstated accuracy | Forward-only scoring; cutoff check; timestamp filter tested with planted documents | Low for forward cards; high for anything historical |
| 2 | Silent suppression by cheap models | L1/L2 triage | Critical event missed | L0 must-pass rules; canaries; labelled recall; random audits | Moderate: rare events are hard to measure |
| 3 | Hallucinated numbers or citations | Extraction, analysis | Wrong figures in a card | XBRL cross-check; verbatim citation check; abstain rule | Low after checks, if checks run |
| 4 | Sycophancy | Any step where Brian's view is in the prompt | AI confirms his thesis | Seal AI forecasts first; keep his thesis out of prompts; leading-prompt tests | Moderate |
| 5 | Correlated agents | Multi-agent designs | Fake consensus, wasted cost | Different providers; measure error correlation | Low if we stay single-agent |
| 6 | Systematic tilts (home bias, trend chasing, overtrading) | Hypothesis generation | Biased universe, turnover | Track distance from consensus and turnover; discovery limited to stated universe | Moderate |
| 7 | Prompt injection in documents | Filings, web pages, news | Manipulated output or actions | Pipeline has no write or trade capability; injection tests; outputs are data | Low (no actions available) |
| 8 | Provider data use | Free tiers, unreviewed providers | Private theses used in training | Paid tiers only for private text; DeepSeek excluded until terms reviewed | Low if followed |
| 9 | Cost creep | Growth in watch list, reasoning effort, retries | Budget overrun | Monthly cap per key; cost logged per item; alert at 80% of budget | Low |
| 10 | Model churn | Provider retires or changes a model | Silent quality change | Version recorded; rerun X1/X2 subsets on version change | Moderate |
| 11 | Over-reliance by Brian | H2 | Skills atrophy, anchoring | H1 written before H2; random review group | Moderate |
| 12 | Automation of decisions | Later phases | Trades without judgement | Out of scope: no order path exists or is proposed | None now |
| 13 | Overfitting the evaluation | Prompt tuning on test sets | Overstated benchmark scores | Separate tuning and test sets; test set frozen and hashed | Low |
| 14 | Track A contamination | AI views on Case 02/03 names | Spoils Brian's independent forecasts | No agent views on those names' AI revenue or capex before his submissions | Low if followed |
| 15 | Maintenance burden | Format changes, broken scrapers, expired keys | Time cost, gaps in records | Keep the pipeline small; log gaps; prefer official APIs | Moderate |

## 3. Results that contradict the proposed architecture

Reported honestly, as the brief asked:

- **Cost-aware routing saves little in absolute dollars.** A3 costs $2.24 a month; even naive
  single mid-tier use (A2) costs $1.76-3.52. At our scale the elaborate cascade saves about a
  dollar a month over the simple design. The cascade's real value is control over what is
  escalated, not cost. If Brian prefers simplicity, A2 plus L0 must-pass rules is a reasonable
  choice.
- **Local inference is not worth it for cost.** A4 saves about 40 cents a month over A3.
- **The flagship model is cheap where it matters.** A deep dive is under $1. Economising there is a
  false saving.
- **Multi-agent orchestration is dominated** on both cost and evidence.
- **The largest lever is not AI at all**: it is how many hours Brian spends and whether he counts
  them as cost.

## 4. Stop rules

Stop or shrink the AI research direction if any of these happens:

1. After X1 and X2, no model beats L0 rules plus XBRL on the tasks that matter (unlikely, but then
   the pipeline is pure overhead).
2. After 24 resolved forward cards, H2 is not better than H1 and A2 is not better than consensus,
   with Brian's time per card not lower.
3. API spend exceeds the agreed monthly budget twice.
4. Brian finds the review load rising rather than falling after three months.
