# P6 Part 2, doc 05: Cost-aware routing and resource allocation (P6-H)

Phase 6, AI-assisted research direction. Written 2026-12-29; revision 5 the same day. Design and
offline calculation only. No API was called and nothing was deployed. Revision 5 corrects the
Gemini model names and prices, the caching claims and the tier list; the earlier text is in
`../superseded/ai_05_COST_AWARE_ROUTING_v1.md`. Current prices and costs: doc 06 (revision 5).

## 1. Tiers

| Tier | What | Examples | Cost per 1M tokens (input/output) |
|---|---|---|---|
| L0 | Deterministic code, SQL, statistics | XBRL parsing, form-type rules, keyword rules, change detection, price and option math | $0 |
| L1 | Local small models, embeddings, classifiers | Sentence embeddings for deduplication and relevance; a small local model for yes/no triage | Electricity only |
| L2 | Inexpensive small API models | claude-haiku-5-5, gpt-6-luna, gemini-3.5-flash-lite (3.1 Flash-Lite shuts down 2027-05-07) | $0.10-0.30 / $0.50-2.50 |
| L3 | Intermediate reasoning models | claude-sonnet-5-6, gpt-6.1-terra, gemini-3.8-flash (3.5 Flash now routes to 3.6 Flash; both Flash models $0.75/$3.75 until 2026-12-31, $1.50/$7.50 from 2027-01-01) | $1-2 / $5-10 |
| L4 | Flagship models | claude-opus-5-6, claude-fable-5-2, gpt-6.3-astra, gemini-4-carbon | $4-8 / $20-40 |
| H | Brian | Review, judgement, final decisions | His time (dominant cost, doc 06 §4) |

Prices were read on 2026-12-29 from each provider's pricing page (doc 06 §1).

## 2. The cascade

```
all new items
  -> L0 rules: must-pass items go straight to escalation; obvious noise is dropped
  -> L1 (optional): embedding relevance to the watch list; drop the bottom share
  -> L2: triage (relevant? severity 0-3?) and extraction into a fixed schema
  -> L3: only severity >= 2, contradictions, or anything touching an open card
  -> L4: new card, major event, unresolved contradiction, or monthly deep dive
  -> Brian: L0 must-pass items, card changes of 15 points or more, abstentions near resolution
```

In the cost model's default workload (60 watch-list names, 3,000 discovery names, 4 deep dives a
month), L2 handles about 900 items a month, L3 about 90 and L4 4. With the Anthropic stack, L3 and
L4 are about 94% of the cost; all of L2 together is about 15 cents (doc 06 §3).

## 3. Methods considered

| Method | What it does | Use here |
|---|---|---|
| Static routing by task type | Each task always goes to a fixed tier | Default. Simple and auditable. |
| Learned router (RouteLLM-style) | A classifier picks cheap or strong model per query | Not yet: needs labelled finance data we do not have. Revisit after experiment X1. |
| Cascade with confidence (FrugalGPT-style) | Cheap model answers; escalate if its confidence is low | Yes for triage, once calibration of the cheap model's confidence is measured. |
| Selective prediction / abstention | Model may say "not enough evidence" | Yes at every tier; abstentions are logged and counted. |
| Prompt caching | Reuse a long shared prefix (industry record, schema) at about a tenth of the input price | Only for prefixes above the provider's minimum (about 1,024 tokens) that are reused within the cache lifetime; writes cost 1.25x input at Anthropic and on Gemini 4 models. Doc 06 §5: it saves cents a month at our volume. |
| Batch APIs | Half price, results within hours | Yes for everything except L0 must-pass escalation. |
| Local inference | Run L1 on the Mac | Optional (§7). Saves cents, costs setup time. |
| Early exit | Stop reading a long filing once the needed sections are found | Yes, via section-level change detection (L0). |
| Value of information | Spend on a deep dive only when the decision it could change is worth more than the call | Yes, as a sanity check (§4). |

## 4. Value of information: when is an expensive call worth it?

A deep dive (80k input tokens, 4k output, four times the output for reasoning) costs about:
Haiku $0.012, Sonnet $0.24, Opus $0.49, Fable $0.97. If acting on the call avoids a 10% loss on the
position, the break-even probability that the call changes the decision is:

| Model | $500 position | $2,000 position | $10,000 position |
|---|---|---|---|
| claude-haiku-5-5 | 0.025% | 0.006% | 0.001% |
| claude-sonnet-5-6 | 0.49% | 0.12% | 0.02% |
| claude-opus-5-6 | 0.98% | 0.24% | 0.05% |
| claude-fable-5-2 | 1.94% | 0.48% | 0.10% |

So a flagship call on a decision that matters is cheap. The cost problem is volume (thousands of
routine items) and human time, not individual expensive calls. This contradicts a naive reading of
the brief: the flagship model is not the thing to economise on for high-value decisions; it is the
thing to keep off routine work.

## 5. Preventing cheap models from silently suppressing evidence

The main risk of a cascade is a false negative at a cheap tier that nobody ever sees.

1. **L0 must-pass rules.** Critical event types (doc 04 §2) bypass every model and go to Brian.
   These rules are code and are tested.
2. **Canaries.** Each month, insert a small number of known-critical synthetic or past items into
   the stream (labelled in a separate file the models do not see). Any canary the cascade drops is
   a measured miss.
3. **Random audits of rejected items.** Necessary but weak for rare events. For an 80% chance of
   seeing even one missed critical item when 90% of items are rejected:

   | Critical base rate | L2 miss rate | Audits needed |
   |---|---|---|
   | 0.2% | 10% | 7,242 |
   | 0.5% | 10% | 2,897 |
   | 2% | 25% | 289 |

   So random audits find gross failures only. Canaries and labelled sets are the real control.
4. **Labelled recall checks.** With zero misses on n labelled critical items, the 95% upper bound
   on the miss rate is 13.9% (n=20), 5.8% (n=50), 2.95% (n=100), 0.99% (n=300). A claim of "under
   5% misses" needs at least about 60 labelled critical items with no misses.
5. **Asymmetric thresholds.** Triage prompts are tuned to over-escalate; the L3 cost of false
   positives is small (doc 06).

## 6. Reusing work across companies

- One industry record per industry, refreshed monthly by L3, cached and prefixed to every company
  call in that industry. A cached read of that prefix costs about a tenth of the input price, but
  only if calls on the same prefix arrive within the cache lifetime (5 minutes by default), which
  batch jobs do not guarantee. Writes are charged extra. Revision 1 counted the saving without the
  write cost or the minimum length; doc 06 §5 puts it at cents a month.
- Peer comparison tables built by L0 from XBRL, not by a model.
- Supplier and customer links stored once and reused.

## 7. Where it could run

**Apple Silicon Mac (L1, optional L2 substitute).** Published measurements (arXiv 2508.08531) give
about 13.5 tokens a second for a 70B model at 4-bit on an M2 Ultra and about 7.0 on an M2 Max;
small models (7-8B) are several times faster, and embeddings are fast. That is plenty for
embedding-based filtering and yes/no triage of a few hundred items a day. Running it two hours a day
at 40 W costs about $0.41 a month in electricity at $0.17 per kWh (assumed). We do not know which
Mac Brian has; the figures are for 2023-era chips. Practical concerns: the Mac must be awake when
the job runs; local models are weaker than L2 API models on extraction, so L1 should filter, not
extract.

**GCP.** Google's Always Free tier includes one e2-micro VM a month in us-west1, us-central1 or
us-east1, 30 GB of standard disk and 1 GB of egress, but it needs an active billing account. The
existing Phase 5 VM is an e2-small running on promotional credits that end around early March 2027;
at list E2 rates it would cost about $12.84 a month afterwards (our estimate from the published
per-vCPU and per-GiB hourly rates). An orchestration job that only fetches documents and calls APIs
fits in an e2-micro. Nothing is changed on GCP in this round; moving or adding a job is Brian's
decision.

**Assessment.** Lightweight orchestration (fetch, diff, L0 rules, API calls, write results) is
practical on either. Local L1 saves at most about 40 cents a month at our scale (A4 vs A3 in doc 06),
which does not repay the setup and maintenance time unless Brian wants it for privacy (nothing
leaves his machine) or for learning.

## 8. Privacy and terms of use

- Google's free Gemini API tier states that content may be used to improve Google's products. Private
  thesis text should not go there; the paid tier is required for that.
- DeepSeek's data-use terms were not reviewed in this round; treat it as unsuitable for private
  material until they are.
- Consumer chat subscriptions are separate products from API access (doc 06 §2). Automated pipelines
  need API keys and are billed separately.
