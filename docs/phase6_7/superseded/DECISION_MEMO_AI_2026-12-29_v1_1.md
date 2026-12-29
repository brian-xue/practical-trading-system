# Decision memo: AI-assisted investment research, 2026-12-29

Phase 6, Part 2 of the 2026-12-29 round. Desk research, offline cost modelling and synthetic
calculations only. No paid API call, no subscription, no GCP change, no forward experiment started.

**Revision 1.1 (2026-12-29, review).** Wording only: the time cost of X1 and X2 alone, and the
hourly rate stated as an assumption. No number changed. The first version is in
`../superseded/DECISION_MEMO_AI_2026-12-29_v1.md`.

## Bottom line

**Tokens are cheap; evidence and Brian's time are not.** A sensible AI research pipeline for a
60-name watch list costs about $2-6 a month in API calls, which fits even a $5 budget. Nothing in the
literature shows that LLM agents earn excess returns after costs, LLMs still forecast worse than
skilled people, and historical tests of LLMs are contaminated by default. The cheapest acceptable
architecture is **rules plus one cheap model, escalating a few items to a mid-tier model and a
handful of deep dives a month to a flagship** (A3/A4). The highest-value next step is **about $12 of
one-off API tests** that show which tasks need expensive models, followed by **AI arms inside the
E6-1 journal**, the only measurement that speaks to investment value.

## What we found

1. **Evidence of investment value: none credible.** The one live, uncontaminated benchmark
   (AI-Trader) found most agents did poorly. TradingAgents' Sharpe of 5.6-8.2 comes from 3 stocks
   over 3 months inside the model's training period; its authors call it implausible.
2. **Forecasting: AI is about as good as the public, worse than experts.** Best LLM Brier 0.122 vs
   superforecasters 0.096 (ForecastBench); o3 about six times worse than professional forecasters on
   one tournament. AI plus a crowd helps a little.
3. **More agents add little.** Debate often loses to simpler methods at equal compute. In our
   simulation, at an error correlation of 0.6, nine agents of 70% accuracy reach only 74%.
4. **Costs (monthly, default workload, batch and cache on):** cascade $1.5-2.7; one mid-tier model
   $1.8-3.5; flagship for everything $48-181; daily multi-agent per stock $150-301.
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

- The elaborate cascade saves only about a dollar a month over one mid-tier model at our scale. Its
  value is control over escalation, not cost.
- Local inference on a Mac saves about 40 cents a month; worth it only for privacy or learning.
- Multi-agent designs are dominated.

## Recommended next experiments (none started; each needs Brian's yes)

| Rank | Experiment | Cost | What it decides |
|---|---|---|---|
| 1 | X1 filing extraction vs XBRL, 5 models, 50 filings | about $3.40 API, 1 hour | Whether extraction can stay on a Flash-class model |
| 2 | X2 news triage recall, 1,000 items, 300 labelled, about 60 critical | about $1.25 API, 2-3 hours | Whether cheap triage can be trusted, and where L0 rules must gate |
| 3 | AI arms inside E6-1 (X3) | about $0.50 per card, no extra cards | Whether AI improves business forecasts, by familiarity |
| 4 | X6 time study, 10 filings with and without AI | under $1, about 3 hours | Whether AI cuts Brian's time, the largest cost |
| 5 | X5 mid vs flagship on 100 escalated items | about $7.20 API, 2 hours | Whether L3 is enough for escalations |
| 6 | X4 cross-provider diversity, 300 items | about $0.40 API | Whether more than one agent is ever worth it |

Together about $12 in API calls and about 6-9 hours of Brian's time. The first two alone (X1 and
X2) cost about $4.65 in API calls and about 3-4 hours. (Revision 4.1 note: an earlier report gave
6-9 hours for the first two; that figure is for all six.)

## Decisions for Brian

1. Approve E6-6 (X1, X2, then X4-X6) with an API key and a monthly cap (we suggest $10)?
2. Add AI arms and familiarity tags to E6-1 when it starts?
3. Does he count his research hours as a cost or as a hobby? That decides the account size at which
   any of this can pay.
4. Which Claude plan does he have? If it includes API credits, E6-6 costs nothing extra.

The Track A rule stands: no agent views on the Case 02 and 03 names before his submissions
(2027-01-25 and 2027-02-28).

Documents: 01 literature review, 02 universe reassessment, 03 human-AI framework, 04 architecture,
05 routing, 06 costs, 07 benchmark design, 08 failure modes, 09 roadmap changes. Numbers from
`scripts/p6_ai_costs.py` and `results/p6_ai_costs.json`.
