# Decision memo: AI-assisted investment research, 2026-12-29

Phase 6, Part 2 of the 2026-12-29 round. Desk research, offline cost modelling and synthetic
calculations only. No paid API call, no subscription, no GCP change, no forward experiment started.

**Revision 5 (2026-12-29, second review).** Four corrections, set out in
`../CORRECTIONS_2026-12-29_REV5.md`: (1) the multi-agent figures used the copula's latent
correlation as if it were the observed error correlation; (2) tiers were costed on different
workloads and caching savings omitted write costs and minimum prompt lengths; (3) the human-AI
hypothesis F1 rewarded copying the AI; (4) the experiment schedule broke the $10 monthly budget.
Revision 1.1 is in `../superseded/DECISION_MEMO_AI_2026-12-29_v1_1.md`, revision 1 in
`../superseded/DECISION_MEMO_AI_2026-12-29_v1.md`.

## Bottom line

**Tokens are cheap; evidence and Brian's time are not.** A routed AI research pipeline for a
60-name watch list would cost about $3.40-5.70 a month in API calls with batching (about $4.50-6.40
without), on any one provider (doc 06 §6, revision 5). Nothing in the
literature shows that LLM agents earn excess returns after costs, LLMs still forecast worse than
skilled people, and historical tests of LLMs are contaminated by default. The cheapest acceptable
architecture is **rules plus one cheap model, escalating a few items to a mid-tier model and a
handful of deep dives a month to a flagship** (A3/A4). Choosing the model per stage is almost all
of the saving; batching, caching, local filtering and reduced coverage together save about a
dollar a month. The highest-value next step is **three prepared experiments, X1 extraction, X2
triage and X6 reading time**, about $16 of tokens ($20 cash with prepaid minimums) spread over three
months so no month passes $7.50 (packages in `experiments/ai/`). AI arms inside the E6-1 journal
remain the only measurement that speaks to forecasting value, and they cannot reach a verdict below
about 144 cards.

## What we found

1. **Evidence of investment value: none credible.** The one live, uncontaminated benchmark
   (AI-Trader) found most agents did poorly. TradingAgents' Sharpe of 5.6-8.2 comes from 3 stocks
   over 3 months inside the model's training period; its authors call it implausible.
2. **Forecasting: AI is about as good as the public, worse than experts.** Best LLM Brier 0.122 vs
   superforecasters 0.096 (ForecastBench); o3 about six times worse than professional forecasters on
   one tournament. AI plus a crowd helps a little.
3. **More agents add little.** Debate often loses to simpler methods at equal compute. With the
   correlation calibrated to observed agent errors (revision 5), nine agents of 70% accuracy reach
   71.5% at an observed error correlation of 0.6 and 73.9% at 0.4. Three agents gain 2 points only
   if the observed error correlation is below about 0.44 (doc 04 §4). Revision 1's "74% at 0.6"
   treated the latent copula parameter as the observed correlation.
4. **Costs (monthly, identical workload, batch and cache on, revision 5):** routed small/mid/flagship
   $3.43 (Anthropic), $5.73 (OpenAI), $3.84 (Google from 2027-01-01, when Gemini Flash doubles to
   $1.50/$7.50); every stage on the small tier $0.31-1.16; on the mid tier $3.08-6.18; on the
   flagship $12.36-24.65. Revision 1's lower cascade figures ($1.5-2.7) assumed caching savings that
   do not apply at our prompt lengths.
5. **The hurdle is time.** Three hours a week at $25 an hour needs 39% a year on a $10k account,
   15.6% on $25k and 3.9% on $100k. A $10 monthly API budget needs 1.2%, 0.48% and 0.12%.
   ($25 an hour is our assumption, not Brian's figure; the main memo uses the same rate since
   revision 4.1. At $50 an hour the time hurdles double.)
6. **A flagship call on a real decision is cheap:** under $1 for a deep dive; it pays if it has a
   0.25% chance of changing a decision that avoids a 10% loss on $2,000. Keep flagships off routine
   volume, not off decisions.
7. **Cheap models can hide critical news.** Random audits find only gross failures (about 2,900
   audits to see one miss at a 0.5% base rate and 10% miss rate). L0 must-pass rules, canaries and
   labelled recall sets are the real controls.
8. **AI makes unfamiliar industries readable**, which is knowledge, not forecast skill or money.
   Unfamiliar groups move from excluded to a measured comparison arm; none becomes investable.
9. **Subscriptions are not API access.** Claude paid plans and the API are separate; Max, Ultra and
   Team include monthly API credits, Pro is not listed. Gemini's free tier uses content to improve
   Google's products, so private theses need a paid tier.

## Results that go against the proposed architecture

- The routed cascade costs $0.84 (Google) to $2.75 (Anthropic) a month less than putting every
  stage on one mid-tier model, and on OpenAI it costs $2.65 more, because its four flagship deep
  dives are priced at $40 per million output tokens. Its value is control over escalation, not
  cost (doc 06 §4, §6).
- A local filter on the Mac costs about $0.41 a month in electricity and saves less than that in
  tokens once small models do the triage (doc 06 §5). Worth it only for privacy or learning.
- Multi-agent designs are dominated.

## Recommended next experiments (prepared, none started; each needs Brian's yes)

| Order | Experiment | Token cost | Brian's time | What it decides |
|---|---|---|---|---|
| 1 | X1 filing extraction: rules and XBRL vs Haiku, Gemini Flash-Lite, Gemini Flash, Sonnet, terra, luna, with Opus as a reference, 48 filings | about $6.58 | about 2.5-3.5 h | Which extraction fields can stay on a small model, per field type |
| 2 | X2 news and event triage: rules vs four models, about 700 items, critical events not visible from 8-K item codes or keywords included | about $3.20 | about 3-4 h | Whether cheap triage can be trusted and where must-pass rules gate |
| 3 | X6 reading time and comprehension, 8 companies, 16 filings, randomised and counterbalanced | about $0.29 | about 7.5 h (lite 5.5 h) | Whether AI summaries save Brian time without missed risks |
| later | X3 AI arms inside E6-1 | about $0.50 per card | in E6-1 | Forecast value by familiarity; exploratory below about 144 cards |
| only if needed | X4 cross-provider diversity, X5 mid vs flagship on escalations | about $0.40 and $7.20 | about 2 h | Whether more agents or stronger models are ever worth it |

Schedule under a $10 monthly cash limit (a proposal, not spending approval): month 1 X1 on four
models ($7.46 cash), month 2 X2 ($7.24), month 3 the Opus reference, OpenAI models and X6 materials
($5.00). Total $19.70 cash, of which about $3.50 stays as unused prepaid credit. With a Claude Max,
Ultra or Team plan the Anthropic part is covered by its monthly API credit.

## Decisions for Brian

1. Approve X1, then X2 and X6, on the three-month schedule, with an API key that Brian sets on his
   own machine and a monthly cap (we suggest $10)? The execution checklist lists what each step
   needs.
2. Add AI arms and familiarity tags to E6-1 when it starts?
3. Does he count his research hours as a cost or as a hobby? That decides the account size at which
   any of this can pay.
4. Which Claude plan does he have? If it includes API credits, E6-6 costs nothing extra.

The Track A rule stands: no agent views on the Case 02 and 03 names before his submissions
(2027-01-25 and 2027-02-28).

Documents: 01 literature review, 02 universe reassessment, 03 human-AI framework (revision 5), 04
architecture (§4 revision 5), 05 routing, 06 costs (revision 5), 07 benchmark design, 08 failure
modes, 09 roadmap changes; experiment packages in `experiments/ai/`. Numbers from
`scripts/p6_ai_costs_rev5.py` and `results/p6_ai_costs_rev5.json`; the revision 1 script and JSON
are kept unchanged.
