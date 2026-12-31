# Decision memo: AI-assisted investment research, 2026-12-29

Phase 6, Part 2 of the 2026-12-29 round. Desk research, offline cost modelling and synthetic
calculations only. No paid API call, no subscription, no GCP change, no forward experiment started.

**Revision 5.3 (2026-12-30).** A check before the X1 lock found four gaps
(`../CORRECTIONS_2026-12-30_REV5_3.md`). Haiku 5.5, Sonnet 5.6 and Opus 5.6 think by default, and
the output cap covers thinking on every provider; X1's 1,500-token cap would have cut answers off
and scored them as model failures. Caps are now sized for thinking (X1 4,000, X2 1,000), a cut-off
answer is shown, left out of the rates and marks the group `incomplete`, and `--resend-truncated N`
resends only those items, at a capped count. "fails" now means the same in the protocol, the code
and the checklist: the point estimate on the wrong side of the floor. guidance_revision is
screening only at X1's size (its 2% ceiling needs 149 releases without guidance); the ceiling is
unchanged. Costs restated with thinking counted: about $18.4 typical, $32.5 at the upper bound and
$39.6 cash over five months, no month above $10 even at the upper bound; month 1 about $2.46
typical, $4.34 at most, $5 cash. Month 1 to 4 results are provisional until the month 5 Opus
reference. The revision 5.2 text of this memo is in
`../superseded/DECISION_MEMO_AI_2026-12-29_rev5_2.md`; the current checklist is
`../EXECUTION_CHECKLIST_REV5_3.md` (superseded by revision 5.4 below).

**Revision 5.4 (2026-12-30).** An independent review of revision 5.3 was reproduced and every
finding held (`../CORRECTIONS_2026-12-30_REV5_4.md`). Scoring checks unit dimension, the XBRL fiscal
period and that a quote prints its value; going concern gets recall, so answering `no` everywhere
fails; a missing population gives `not_shown`, not a pass; agreement leaves out cut-off pairs and
splits consistent errors from consistent answers. The ledger is locked across processes; upper
bounds count both permitted resends and the quiz regeneration ($38.1 at most, $45.6 cash, typical
unchanged). X2 decisions run in code; X6 stages run separately under a second seal; recorded answers
are bound to document, prompt, model, effort and cap. **A small X1 pilot comes first**
(`../../../experiments/ai/x1_pilot/PILOT.md`): 14 companies across industries and familiarity,
deterministic XBRL gold with about 50 manual labels and 10 spot checks, the rule baseline, Haiku and
Gemini Flash-Lite, Sonnet, and Opus on the 8 hardest documents; about $1.23 typical, $3.33 at most,
2-3 days and 2.5-3 hours of Brian's time. It is exploratory and kept apart from the confirmatory
sample. The current checklist is `../EXECUTION_CHECKLIST_REV5_4.md`.

**Revision 5.2 (2026-12-30).** A review walked the packages through Brian's own steps with a model
that answers sensibly and found seven faults; each was reproduced and fixed, and X6 had four more of
the same kind (`../CORRECTIONS_2026-12-30_REV5_2.md`). The one that changes a decision: X1's pass
rule could be met with no evidence, because a perfect score gave an interval of [1, 1] at any sample
size. With an honest interval, about 48 companies cannot show a 0.98 floor (that needs 149 with no
error) and can show a 0.90 floor with at most one error. X1 is therefore a screening stage: it can
drop a model tier for numbers, periods or hallucination, not adopt one. The floors are unchanged;
Brian may instead set floors that 48 companies can show, before the lock. Month 1 is now X1 only
(about $2.04 typical, $2.34 at most); totals are unchanged. The revision 5.1 text of this memo is in
`../superseded/DECISION_MEMO_AI_2026-12-29_rev5_1.md`; the current checklist is
`../EXECUTION_CHECKLIST_REV5_2.md`.

**Revision 5.1 (2026-12-30).** The X1, X2 and X6 packages that revision 5 called ready were not
runnable end to end; they now are, tested against stubbed providers, and their costs are restated as
implemented: about $14.4 of tokens typical ($21.4 at the upper bound), about $19 to $24 of cash
over four months, no month above $10 even at the upper bound. X1's "beat XBRL by 2 points" rule is
withdrawn because it could never be met. See `../CORRECTIONS_2026-12-29_REV5_1.md` and
`../EXECUTION_CHECKLIST_REV5_1.md`; the revision 5 text of this memo is in
`../superseded/DECISION_MEMO_AI_2026-12-29_rev5.md`.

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
triage and X6 reading time**, about $18.4 of tokens typical ($32.5 at most) spread over five months
so no month passes $10 even at the upper bound (packages in `experiments/ai/`; revision 5.3). At
about 48 companies X1 can rule a tier out, not in, for numbers, periods and guidance revisions. AI arms inside the E6-1 journal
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
| 1 | X1 filing extraction: XBRL vs Haiku, Gemini Flash-Lite, Gemini Flash, Sonnet, terra, luna, with Opus as a reference, 48 companies (about 88 documents) | about $13.3 ($23.0 at most) | about 3-4 h, on his Mac | Which model tiers to drop for numbers, periods, guidance revisions or hallucination; a screening stage at this size (revision 5.3) |
| 2 | X2 news and event triage: rules vs four models (Gemini Flash optional), about 700 items, critical events not visible from 8-K item codes or keywords included | about $4.1 ($7.9 at most) | about 3-4 h | Whether cheap triage can be trusted and where must-pass rules gate |
| 3 | X6 reading time and comprehension, 8 companies, 16 filings, randomised and counterbalanced | about $0.95 ($1.55 at most) | about 7.5 h (lite 5.5 h) | Whether AI summaries save Brian time without missed risks |
| later | X3 AI arms inside E6-1 | about $0.50 per card | in E6-1 | Forecast value by familiarity; exploratory below about 144 cards |
| only if needed | X4 cross-provider diversity, X5 mid vs flagship on escalations | about $0.40 and $7.20 | about 2 h | Whether more agents or stronger models are ever worth it |

Schedule under a $10 monthly cash limit (a proposal, not spending approval; revision 5.3, one
provider account per month): month 1 X1 on Haiku and Sonnet ($2.46 typical, $4.34 at most, $5.00
cash), month 2 X1 on Google ($7.39 at most), month 3 OpenAI (X1, X2 luna, X6 quiz) and X2 Haiku
($10.00 cash), month 4 X2 Sonnet and Flash-Lite ($7.18), month 5 the Opus reference and X6
summaries ($10.00 cash). Total $39.57 cash at the upper bound, $18.39 typical. With a Claude Max,
Ultra or Team plan the Anthropic part is covered by its monthly API credit.

## Decisions for Brian

0. Revision 5.4: run the X1 pilot first (a $5 cap, Anthropic and Google $5 prepayments, $10 cash in all (revision 5.6: it said Google post-paid);
   about $1.23 typical, $3.33 at most; optional gemini-3.8-flash arm to $5.06)? The five-month plan
   below would follow only if the pilot says a larger study is worth it.
1. Prepare X1 month 1? A yes commits Brian to three steps, each of which he can stop at: the free
   build and his labelling on his Mac (about 3 hours; SEC pages are not reachable from the cloud),
   then the lock with his choice of floors (decision 2), then the paid month 1 run on Haiku and
   Sonnet (about $2.46 typical, $5.38 at most in revision 5.4, $5 prepayment) with an API key he sets on his own
   machine and caps he chooses. Month 1 results are provisional until the month 5 Opus reference.
   Each later month is its own approval. The execution checklist lists what each step needs.
2. Keep X1's floors and read X1 as a screening stage (the default), or set floors that about 48
   companies can show? This must be decided before `freeze.py` seals the protocol.
3. Add AI arms and familiarity tags to E6-1 when it starts?
4. Does he count his research hours as a cost or as a hobby? That decides the account size at which
   any of this can pay.
5. Which Claude plan does he have? If it includes API credits, E6-6 costs nothing extra.

The Track A rule stands: no agent views on the Case 02 and 03 names before his submissions
(2027-01-25 and 2027-02-28).

Documents: 01 literature review, 02 universe reassessment, 03 human-AI framework (revision 5), 04
architecture (§4 revision 5), 05 routing, 06 costs (revision 5.4), 07 benchmark design, 08 failure
modes, 09 roadmap changes; experiment packages in `experiments/ai/`. Numbers from
`scripts/p6_ai_costs_rev53.py` and `results/p6_ai_costs_rev53.json` (revision 5, 5.1 and 5.2 scripts kept); the revision 1 script and JSON
are kept unchanged.
