# P6 Part 2, doc 06: Model and infrastructure cost comparison, and the return needed to pay for it

Phase 6, AI-assisted research direction. Written 2026-12-29. Offline calculation:
`scripts/p6_ai_costs.py` writes `docs/phase6_7/results/p6_ai_costs.json`. The script makes no API
calls. Prices were read from official pages on 2026-12-29 and will change.

## 1. Prices used (USD per 1M tokens)

| Provider | Model | Tier | Input | Output | Cached input | Batch |
|---|---|---|---|---|---|---|
| Anthropic | claude-haiku-5-5 (prompts up to 100K) | L2 | 0.10 | 0.50 | 0.01 | 50% off |
| Anthropic | claude-sonnet-5-6 | L3 | 2.00 | 10.00 | 0.10 | 50% off |
| Anthropic | claude-opus-5-6 | L4 | 4.00 | 20.00 | 0.20 | 50% off |
| Anthropic | claude-fable-5-2 | L4 | 8.00 | 40.00 | 0.20 | 50% off |
| OpenAI | gpt-6-luna | L2 | 0.10 | 0.50 | 0.01 | 50% off |
| OpenAI | gpt-6.1-terra | L3 | 1.00 | 5.00 | 0.05 | 50% off |
| OpenAI | gpt-6.3-astra | L4 | 8.00 | 40.00 | 0.40 | 50% off |
| Google | gemini-3.1-flash-lite | L2 | 0.25 | 1.50 | 0.025 | 50% off |
| Google | gemini-3.5-flash | L3 | 1.50 | 9.00 | 0.15 | 50% off |
| Google | gemini-3.1-pro-preview (prompts up to 200k) | L4 | 2.00 | 12.00 | not used | 50% off |
| DeepSeek | deepseek-flash, peak / off-peak | L2 | 0.30 / 0.15 | 1.20 / 0.60 | 0.006 at peak | none listed |

Notes:
- Anthropic: Haiku 5.5 is $0.50/$2.50 above 100K-token prompts; cache writes cost 1.25x input
  (5-minute) or 2x (1-hour). Web search $10 per 1,000 searches; web fetch costs only tokens.
- Google: Flash and Flash-Lite have a free tier whose content "Used to improve our products"; Pro
  has none. Search grounding has 5,000 free prompts a month, then $14 per 1,000.
- DeepSeek: off-peak is outside 01:00-04:00 and 06:00-10:00 UTC on weekdays. Its data-use terms
  were not reviewed.
- Search: Brave Search API $5 per 1,000 requests with a $5 monthly credit.
- Sources: platform.claude.com/docs/about-claude/pricing, developers.openai.com/api/docs/pricing,
  ai.google.dev/gemini-api/docs/pricing, api-docs.deepseek.com, Brave's API pricing page, Google
  Cloud free-tier documentation (URLs in the JSON).

## 2. Existing costs vs incremental costs; subscriptions vs API

- **Claude paid plans and the API are separate products.** Anthropic's help centre states that
  "Claude paid plans and the Claude Console are separate products" and that API usage is billed
  separately. Max, Ultra and Team plans include monthly API credits; Pro is not listed as including
  them. We do not know Brian's plan, so we count API use as incremental unless he confirms credits.
- **Interactive use is not automation.** Using a chat subscription by hand (as Brian does now) is an
  existing cost. Running a scheduled pipeline needs API keys. We did not assume that any consumer
  subscription allows automated use.
- **Existing costs not counted here:** his current subscriptions, his Mac, his internet, the Phase 5
  VM while promotional credits last (to about early March 2027).
- **Incremental costs counted:** API tokens, paid search above free credits, any new cloud compute,
  local electricity for L1, paid data, and human time.

## 3. Monthly cost by architecture (default workload)

Default workload: 60 watch-list names, 20 news items per name a month, 1.5 filings per name, 20
transcripts, a discovery scan of 4,500 filings over 3,000 names, 4 deep dives, 200 searches. Batch
and caching on where the provider supports them.

| Architecture | Anthropic | OpenAI | Google | Cheapest mix |
|---|---|---|---|---|
| A0 rules and Brian only | $0 | $0 | $0 | $0 |
| A1 flagship model for everything | $90.44 | $180.88 | $47.92 | $90.44 |
| A2 one mid-tier model, watch list only | $3.52 | $1.76 | $2.85 | $1.76 |
| A3 cascade L0-L4 | $2.24 | $2.66 | $1.91 | $1.94 |
| A4 cascade with local L1 filter | $1.83 | $2.63 | $1.52 | $1.83 |
| A5 daily multi-agent per stock (TradingAgents-style) | $301.04 | $150.52 | $260.29 | $150.52 |

Cheapest mix: DeepSeek off-peak at L2, gpt-6.1-terra at L3, claude-opus-5-6 at L4. A4 includes
about $0.41 of local electricity. Search fits inside Brave's free credit at 200 searches.

**Without batch or caching** (Anthropic): A3 $5.89, A1 $92.68, A5 $332.64. Batch and caching
matter most for the cascade (a 62% cut) and little for the flagship-everything design, whose cost is
dominated by non-batchable triage.

**Where A3's money goes** (Anthropic): L3 escalated analysis $1.12, L4 deep dives $0.98, all L2
triage and extraction together about $0.15.

**If the workload grows** (Anthropic stack vs every stage on Haiku):

| Scale | A1 | A3 | A3 all-Haiku | A5 | A5 all-Haiku |
|---|---|---|---|---|---|
| x1 | $90 | $2.24 | $0.23 | $301 | $15 |
| x3 | $271 | $6.73 | $0.68 | $903 | $45 |
| x10 | $909 | $27.44 | $7.27 | $3,015 | $156 |

**Smallest monthly budget that fits** (of $0, $5, $10, $25, $50, $100): A0 fits $0; A2, A3 and A4
fit $5 on every stack; A1 fits $50 on Google and $100 on Anthropic, and no budget on OpenAI; A5 fits
none.

## 4. The return needed to pay for it

Required extra annual return = 12 x monthly cost / capital at work. For the whole account and for a
25% active sleeve:

| Account | Budget $5 | $10 | $25 | $50 | $100 | Brian's time, 3 h/week at $25/h |
|---|---|---|---|---|---|---|
| $5k (whole) | 1.2% | 2.4% | 6.0% | 12.0% | 24.0% | 78% |
| $5k (25% sleeve) | 4.8% | 9.6% | 24.0% | 48.0% | 96.0% | 312% |
| $10k (whole) | 0.6% | 1.2% | 3.0% | 6.0% | 12.0% | 39% |
| $10k (25% sleeve) | 2.4% | 4.8% | 12.0% | 24.0% | 48.0% | 156% |
| $25k (whole) | 0.24% | 0.48% | 1.2% | 2.4% | 4.8% | 15.6% |
| $25k (25% sleeve) | 0.96% | 1.92% | 4.8% | 9.6% | 19.2% | 62.4% |
| $50k (whole) | 0.12% | 0.24% | 0.6% | 1.2% | 2.4% | 7.8% |
| $50k (25% sleeve) | 0.48% | 0.96% | 2.4% | 4.8% | 9.6% | 31.2% |
| $100k (whole) | 0.06% | 0.12% | 0.3% | 0.6% | 1.2% | 3.9% |
| $100k (25% sleeve) | 0.24% | 0.48% | 1.2% | 2.4% | 4.8% | 15.6% |

The $0 budget needs 0% for tokens. The time column ($325 a month) is the same whatever architecture
is chosen, and it is the largest cost at every account size. If Brian counts the time as a hobby,
the token hurdle for a cascade (A3, about $2-6) is under 0.5% a year above $25k, and under 0.1% at
$100k. If he counts it at $25 an hour, nothing in this project pays below about $50k unless it
saves him time.

**Maintenance and failure recovery** are part of the time column: a pipeline breaks when a source
changes format, a model is retired, or a key expires. We assume about 1-2 hours a month once
running, inside the 3 hours a week.

**Data.** The plan uses free sources: SEC EDGAR, company investor-relations pages, free
end-of-day option data (Phase 6/7 doc 07). Paid real-time OPRA option data through Alpaca costs
$99 a month and would need a 12% return on $10k to justify; it is not proposed.

## 5. Quality-cost frontier

Cost is now known to within a factor of two. Quality is not measured at all: no model has been
scored on our tasks. So the frontier today is a cost frontier with break-even conditions:

- A3/A4 cost $2-6 a month. They are worth it if they save Brian about 5-15 minutes a month at
  $25 an hour, before any effect on returns.
- A1 costs $48-181 a month for the same coverage, so it must be meaningfully better than A3 on
  triage and extraction. The literature (RouteLLM, FrugalGPT) says it usually is not for routine
  tasks; experiment X1 in doc 07 tests this for about $3-4 of batch API calls.
- A5 costs $150-300 a month with no evidence of benefit. Dominated.
- The marginal value of more inference on routine items is near zero (§4 of doc 05: a flagship
  call is worth it for a decision, not for a news headline).

## 6. Sensitivity and caveats

- Token counts per item are our estimates (600 tokens per news item, 15,000 per filing section set,
  80,000 per deep dive). A factor of two either way does not change any ranking.
- Reasoning tokens are modelled as a multiple of output (2x at L3, 4x for deep dives). Models with
  long hidden reasoning could cost more; capping effort controls that.
- Prices fall over time; that strengthens the conclusion that tokens are not the binding constraint.
