# P6 Part 2, doc 06: Model and infrastructure cost comparison (revision 5)

Phase 6, AI-assisted research direction. Revision 5, 2026-12-29. Offline calculation:
`scripts/p6_ai_costs_rev5.py` writes `docs/phase6_7/results/p6_ai_costs_rev5.json`. The script
makes no API calls. Revision 1 (`scripts/p6_ai_costs.py`, kept unchanged) is in
`../superseded/ai_06_COST_COMPARISON_v1.md`; its §4 (the return needed to pay for it) still holds
and is not repeated here.

## 1. What revision 1 got wrong

1. **Tiers were compared on different workloads.** The flagship design ran triage on every item
   while the cascade ran it on filtered items, so the gap mixed model price with filtering and
   coverage. §4 now prices every tier on one identical workload, and §5 separates the levers.
2. **Caching was overstated.** Most prompts in the workload were below the providers' minimum
   cacheable length (1,024 tokens assumed), and cache writes were not charged. Revision 5 caches
   only prefixes at or above the minimum, charges writes (Anthropic 1.25x input for the 5-minute
   cache; Gemini 4 models 1.25x from 2027-01-12) and amortises them over the run of items that
   reuse the prefix. Caching now saves cents, not dollars.
3. **One Gemini price was outdated.** "gemini-3.5-flash $1.50/$9.00" no longer exists as listed:
   Google's deprecation page routes 3.5 Flash to 3.6 Flash and 3.7 Flash to 3.8 Flash, both
   $0.75/$3.75 until 2026-12-31 and $1.50/$7.50 from 2027-01-01.
4. **One-time experiment costs and recurring costs were not separated** (§7).

## 2. Prices used (USD per 1M tokens, checked 2026-12-29 on the providers' own pages)

| Provider | Model | Tier here | Input | Output | Cache read | Cache write | Free tier | Note |
|---|---|---|---|---|---|---|---|---|
| Anthropic | claude-haiku-5-5 | small | 0.10 | 0.50 | 0.010 | 1.25x input | no | <=100K prompt |
| Anthropic | claude-sonnet-5-6 | mid | 2.00 | 10.00 | 0.100 | 1.25x input | no |  |
| Anthropic | claude-opus-5-6 | flagship | 4.00 | 20.00 | 0.200 | 1.25x input | no |  |
| Anthropic | claude-fable-5-2 | flagship | 8.00 | 40.00 | 0.200 | 1.25x input | no | reference only |
| Openai | gpt-6-luna | small | 0.10 | 0.50 | 0.010 | none | no |  |
| Openai | gpt-6.1-terra | mid | 1.00 | 5.00 | 0.050 | none | no |  |
| Openai | gpt-6.2-sol | mid | 2.00 | 10.00 | 0.100 | none | no |  |
| Openai | gpt-6.3-astra | flagship | 8.00 | 40.00 | 0.400 | none | no |  |
| Google | gemini-3.5-flash-lite | small | 0.30 | 2.50 | 0.030 | none | no |  |
| Google | gemini-3.1-flash-lite | small | 0.25 | 1.50 | 0.025 | none | no | shutdown 2027-05-07 |
| Google | gemini-3.8-flash | flash | 1.50 | 7.50 | 0.150 | none | yes | 0.75/3.75 until 2026-12-31; 3.7 Flash routes here |
| Google | gemini-4-hydrogen | flash | 1.50 | 7.50 | 0.150 | 1.25x input | yes |  |
| Google | gemini-4-carbon | flagship | 4.00 | 20.00 | 0.400 | 1.25x input | no |  |

Batch processing is 50% off at all three providers. Sources: https://platform.claude.com/docs/en/about-claude/pricing,
https://platform.claude.com/docs/en/build-with-claude/prompt-caching, https://developers.openai.com/api/docs/pricing,
https://aistudio.google.com/docs/pricing, https://ai.google.dev/gemini-api/docs/deprecations (all checked
2026-12-29). Not verified: Third-party reports that Gemini 2.5 Pro routes to 3.8 Flash and 2.5 Flash to 3.5 Flash-Lite from 2026-12-01; the official changelog copies read end 2026-10-30.; OpenAI minimum cacheable prompt length (not stated on the pricing page; 1,024 assumed).; Minimum prepaid purchase outside Anthropic ($5 assumed for OpenAI; Google bills in arrears).

- **Anthropic.** Prepaid credit, minimum purchase $5. Claude Max ($100 a month of API credit),
  Ultra ($200) and Team ($20 or $100 by seat type) include monthly API credits; Pro does not. If
  Brian has one of those plans, the Anthropic share of every table below is covered by credit he
  already pays for.
- **Google.** The free tier covers 3.8 Flash, 3.6 Flash and Gemini 4 Hydrogen, with the condition
  that content is "used to improve our products". Free-tier use is shown separately (§8) and is
  not assumed by default. Gemini 3.1 Flash-Lite shuts down on 2027-05-07, so it is not used for
  experiments that may run past then.
- **OpenAI.** Cached input discount shown; no separate write charge.

## 3. Gemini routing and the January 2027 change

From 2027-01-01 the Flash price doubles ($0.75/$3.75 to $1.50/$7.50). On the routed Google stack
that raises the monthly estimate from $3.62 to
$3.84. Requests to retired model names are redirected by Google (3.5 Flash to
3.6 Flash, 3.7 Flash to 3.8 Flash), so a pinned name can change model and price without a code
change. The X1/X2 adapters log the model name returned by the API on every call, and a run whose
returned name differs from the requested one is flagged in the cost log.

## 4. Tiers on an identical workload (monthly USD)

Same 60-name workload for every row (news triage, filing and transcript extraction, discovery
triage, escalated analysis, deep dives; token counts in the JSON key `workload`), same coverage,
no filtering; only the model tier changes.

| Provider | Tier for every stage | No batch, no cache | Batch | Batch and cache |
|---|---|---|---|---|
| Anthropic | small | $0.69 | $0.38 | $0.31 |
| Anthropic | mid | $13.85 | $7.58 | $6.18 |
| Anthropic | flagship | $27.69 | $15.15 | $12.36 |
| Openai | small | $0.69 | $0.38 | $0.31 |
| Openai | mid | $6.92 | $3.79 | $3.08 |
| Openai | flagship | $55.38 | $30.30 | $24.65 |
| Google | small | $2.46 | $1.36 | $1.16 |
| Google | mid | $10.38 | $5.68 | $4.68 |
| Google | flagship | $27.69 | $15.15 | $12.51 |

## 5. Where the savings come from (monthly USD)

Levers applied in order, starting from every stage on the flagship with no filter, no batch and no
cache. "Saving" is the step's own saving given the steps above it; "alone" is the saving of that
lever applied by itself to the starting point. The two disagree because the levers overlap: once
cheap models do the triage, filtering it saves little.

Anthropic stack:

| Step | Cost after | Saving | Saving alone |
|---|---|---|---|
| start: every stage on the flagship, no filter, no batch, no cache | $110.11 | | $110.11 |
| model selection (small/mid/flagship by stage) | $6.56 | $103.55 | $103.55 |
| deterministic filter (rules, 8-K item codes) | $4.50 | $2.06 | $82.42 |
| local model filter on the Mac | $4.68 | $-0.18 | $74.29 |
| batch processing | $3.85 | $0.83 | $53.75 |
| prompt caching (writes charged) | $3.76 | $0.09 | $33.14 |
| discovery coverage cut to a third | $3.75 | $0.01 | $55.48 |

Google stack:

| Step | Cost after | Saving | Saving alone |
|---|---|---|---|
| start: every stage on the flagship, no filter, no batch, no cache | $110.11 | | $110.11 |
| model selection (small/mid/flagship by stage) | $12.28 | $97.83 | $97.83 |
| deterministic filter (rules, 8-K item codes) | $5.55 | $6.73 | $82.42 |
| local model filter on the Mac | $5.20 | $0.35 | $74.29 |
| batch processing | $4.11 | $1.09 | $53.75 |
| prompt caching (writes charged) | $4.00 | $0.11 | $31.39 |
| discovery coverage cut to a third | $3.97 | $0.03 | $55.48 |

Model selection does almost all the work. The local filter costs more in electricity (about
$0.41 a month) than it saves in tokens once small models do the triage. Reduced coverage saves
cents and loses information, so it is not recommended.

## 6. Monthly estimates with and without batch and cache (routed: small for triage and extraction, mid for escalation, flagship for deep dives)

| Provider | Option | USD a month |
|---|---|---|
| Anthropic | routed, rules filter, no batch, no cache | $4.50 |
| Anthropic | routed, rules filter, batch | $3.55 |
| Anthropic | routed, rules filter, batch, cache | $3.43 |
| Anthropic | routed, rules + local filter, batch, cache | $3.76 |
| Anthropic | as above, discovery coverage cut to a third | $3.75 |
| Openai | routed, rules filter, no batch, no cache | $6.44 |
| Openai | routed, rules filter, batch | $5.83 |
| Openai | routed, rules filter, batch, cache | $5.73 |
| Openai | routed, rules + local filter, batch, cache | $6.06 |
| Openai | as above, discovery coverage cut to a third | $6.05 |
| Google | routed, rules filter, no batch, no cache | $5.55 |
| Google | routed, rules filter, batch | $4.08 |
| Google | routed, rules filter, batch, cache | $3.84 |
| Google | routed, rules + local filter, batch, cache | $4.00 |
| Google | as above, discovery coverage cut to a third | $3.97 |

These are recurring costs of a pipeline that does not exist and is not approved
(`recurring_is_not_approved`). Quality is unmeasured, which is what X1 and X2 are for.

## 7. One-time experiment costs

| Experiment | Items | Batch, cached prefixes | No batch | Per model (batch) |
|---|---|---|---|---|
| X1_extraction | 48 | $6.58 | $13.17 | claude-haiku-5-5 $0.07, gpt-6-luna $0.07, gemini-3.5-flash-lite $0.28, gemini-3.8-flash $1.09, claude-sonnet-5-6 $1.45, gpt-6.1-terra $0.72, claude-opus-5-6 $2.90 |
| X2_triage | 700 | $3.20 | $6.39 | claude-haiku-5-5 $0.08, gpt-6-luna $0.08, gemini-3.5-flash-lite $0.28, gemini-3.8-flash $1.21, claude-sonnet-5-6 $1.54 |
| X6_summaries | 8 | $0.11 | $0.23 | claude-sonnet-5-6 $0.11 |
| X6_quiz | 16 | $0.18 | $0.35 | gpt-6.1-terra $0.18 |

Total one-time token cost of X1, X2 and X6: $16.21 with a 1.5x
margin for retries and longer outputs; cash paid $19.70 because
of the $5 prepaid minimums (unused credit stays in the account).

## 8. Schedule that respects a $10 monthly budget (a proposal, not spending approval)

Revision 1 proposed running X1, X2, X4, X5 and X6 in one month for about $12, which breaks a $10
cap. Revision 5 spreads the work over three months; each month's cash (prepaid purchases included)
stays under $10.

| Month | Work | Token cost (with margin) | Cash paid |
|---|---|---|---|
| M1 | X1 on Haiku, Gemini Flash-Lite, Gemini Flash and Sonnet (a fifth of items twice) | $5.20 | $7.46 |
| M2 | X2 on the same four models | $4.67 | $7.24 |
| M3 | X1 Opus reference (once) and OpenAI models; X2 on gpt-6-luna; X6 summaries and quiz | $6.34 | $5.00 |

Highest month $7.46, total cash $19.70, fits $10 every
month: True. With the Gemini free tier for the Flash runs (data used by Google):
months $5.50, $5.43, $5.00, total $15.93.
Prepaid minimums: Anthropic $5 (official); OpenAI $5 assumed. With a Claude Max or Ultra plan the Anthropic part is covered by the plan's monthly API credit instead.

X4 and X5 are not scheduled: X4 needs X2's labels, and X5 (flagship versus mid-tier on hard items)
is only worth running if X1 or X2 shows an escalation need.

## 9. Caveats

- Token counts per item are estimates; X1 and X2 log real counts and will replace them.
- Reasoning tokens are modelled as a multiple of output; capping effort controls that.
- Prices are list prices on 2026-12-29 and change often; the Gemini change on 2027-01-01 is the
  one known in advance.
