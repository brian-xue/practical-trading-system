# P6 Part 2, doc 06: Model and infrastructure cost comparison (revision 5.5)

Phase 6, AI-assisted research direction. Revision 5.5, 2026-12-30. §0d corrects Google's billing
(prepaid, not billed after use) and keeps four amounts apart; it supersedes every "Google bills in
arrears" line below. Revision 5.4 (same day): §0c adds the X1 pilot's cost and
restates the five-month upper bounds (`scripts/p6_ai_costs_rev54.py`, output
`docs/phase6_7/results/p6_ai_costs_rev54.json`); it supersedes the upper bounds and the schedule in
§0b, whose typical costs still hold. §0 to §0a, §1 to §6 and the superseded §7 and §8 are as before.
Revision 5.3's text of this document is in `../superseded/ai_06_COST_COMPARISON_rev5_3.md`, and the
older revisions are listed there. No script makes an API call. This budget is a proposal, not
spending approval.

## 0d. Revision 5.5: Google is prepaid, and four amounts kept apart

Official pages read 2026-12-30:

- Google, https://ai.google.dev/gemini-api/docs/billing (updated 2026-09-28) and the April 15, 2026
  announcement. Since March 23, 2026 the Gemini API has Prepay and Postpay plans, and new billing
  accounts start on Prepay. A purchase is $5 at least and $5,000 at most, credit expires after a
  year, and Prepay credit isn't refunded except when the account type changes. At a zero balance
  requests fail with HTTP 402, with about 10 minutes of billing delay. Auto-reload has its own
  monthly limit. Project spend caps are experimental and can run about 10 minutes over. Usage tiers
  cap monthly spend (Tier 1 $250, Tier 2 $2,000). Welcome credits on accounts opened after
  March 2, 2026, and the GCP $300 Free Trial, can't pay for the Gemini API.
- Anthropic, https://support.claude.com/en/articles/8977456: credits expire a year after purchase
  and aren't refunded; the API stops at a zero balance. The $5 minimum is as before.
- OpenAI's minimum is still an assumption ($5); its help page could not be read from here.

| Amount | Pilot | Five-month plan, at the upper bound |
|---|---|---|
| Token spend (estimate) | $1.23 typical, $3.33 upper | $18.39 typical, $38.07 upper (unchanged) |
| Prepaid cash | $10.00 (Anthropic $5 + Google $5) | $50.00 (was $45.64; Google's $8.35 and $2.29 months now need $5 purchases) |
| Credit left | Anthropic $4.04 typical / $2.27 upper; Google $4.73 / $4.41 | Expires a year after each purchase, no refund |
| Enforced cap | The local ledger, `--month-cap-usd`, before every call | Same; every month stays within $10 of tokens and of cash |

The ledger is the only cap this code enforces. A provider's empty balance is a second, later stop,
not a cap to plan by. The pilot's figures are in `../results/x1_pilot_costs.json`, which also
recomputes the five-month cash line; `../results/p6_ai_costs_rev54.json` is left as written.

## 0c. Revision 5.4: the pilot first, and upper bounds that count every permitted retry

**The X1 pilot** (`scripts/x1_pilot_costs.py`, output `../results/x1_pilot_costs.json`; procedure in
`experiments/ai/x1_pilot/PILOT.md`). About 14 companies, list prices, Anthropic batch.

| Arm | Typical | Upper |
|---|---|---|
| claude-haiku-5-5 (batch, 25% repeated) | $0.04 | $0.09 |
| gemini-3.5-flash-lite (25% repeated) | $0.27 | $0.59 |
| claude-sonnet-5-6 (batch) | $0.56 | $1.47 |
| claude-opus-5-6 (batch, 8 hard documents) | $0.37 | $1.18 |
| **Base total** | **$1.23** | **$3.33** |
| gemini-3.8-flash (optional) | $0.83 | $1.73 |

With the optional arm the upper bound is $5.06. [Revision 5.5: cash is $10, Anthropic's and Google's
$5 minimums; see §0d. Revision 5.4 said about $5.59 with Google billed after use, which is wrong.]

**Five-month upper bounds.** The revision 5.3 reserve counted one resend per cut-off item; the code
permits two (at twice and four times the cap, at most 16,000 tokens), and an X6 quiz can be
regenerated once. Revision 5.4 counts all of them. Typical costs and the caps are unchanged.

| Per run, upper | Rev 5.3 | Rev 5.4 |
|---|---|---|
| X1 Haiku | $0.21 | $0.26 |
| X1 Sonnet | $4.14 | $5.12 |
| X1 Opus | $7.07 | $9.04 |
| X2 Sonnet | $5.00 | $5.43 |
| X6 quiz | $1.20 | $1.68 |

| Month | Typical | Upper | Cash at upper | Largest reservation |
|---|---|---|---|---|
| M1 | $2.46 | $5.38 | $10.00 | $5.22 |
| M2 | $4.39 | $8.35 | $8.35 | $0.41 |
| M3 | $3.69 | $7.23 | $10.00 | $0.42 |
| M4 | $3.74 | $7.72 | $7.29 | $6.07 |
| M5 | $4.11 | $9.39 | $10.00 | $8.74 |
| Total | $18.39 | $38.07 | $45.64 | |

Every month stays within $10 at the upper bound, cash and largest reservation included. Cash counts
prepayments in $5 steps, so some credit is left over. The ledger now takes a file lock for each
reserve and settle, so concurrent runs on one machine cannot overspend a cap.

## 0b. Revision 5.3: caps that leave room for thinking (upper bounds superseded by §0c)

Haiku 5.5, Sonnet 5.6 and Opus 5.6 think by default (the adapter sends effort low), and on every
provider the output cap includes thinking: Anthropic `max_tokens`, OpenAI `max_output_tokens`
(reasoning included), Google `maxOutputTokens` (thought tokens included). Revision 5.2's caps
(X1 1,500, X2 300) left too little room, and a cut-off answer would have scored as a model failure
(`../CORRECTIONS_2026-12-30_REV5_3.md`).

- Caps: X1 4,000, X2 1,000, X6 summary 3,000, X6 quiz 6,000. A resend of a cut-off item uses twice
  the cap, at most 16,000, at standard price.
- "Typical" now counts the answer plus thinking at low effort (an assumption; the first run's
  ledger gives the real figures). "Upper" prices every call at its whole cap plus a resend reserve
  of 5 items per X1 run and 10 per X2 run.
- An Anthropic batch reserves all its requests at their caps at once: Sonnet X1 $4.99 (run cap at
  least $5), Sonnet X2 $6.02, Opus X1 $8.27, Haiku runs under $0.31.

| Run | Typical | Upper |
|---|---|---|
| X1 claude-haiku-5-5 (batch) | $0.12 | $0.21 |
| X1 gpt-6-luna | $0.23 | $0.39 |
| X1 gemini-3.5-flash-lite | $0.88 | $1.62 |
| X1 gemini-3.8-flash | $3.51 | $5.77 |
| X1 claude-sonnet-5-6 (batch) | $2.34 | $4.14 |
| X1 gpt-6.1-terra | $2.34 | $3.85 |
| X1 claude-opus-5-6 (batch, once) | $3.88 | $7.07 |
| X2 claude-haiku-5-5 (batch) | $0.13 | $0.25 |
| X2 gpt-6-luna | $0.27 | $0.49 |
| X2 gemini-3.5-flash-lite | $1.08 | $2.18 |
| X2 claude-sonnet-5-6 (batch) | $2.66 | $5.00 |
| X6 summaries (claude-sonnet-5-6) | $0.23 | $0.36 |
| X6 quiz (gpt-6.1-terra) | $0.72 | $1.20 |

| Month | Work | Typical | Upper | Cash at upper |
|---|---|---|---|---|
| M1 | Anthropic: X1 Haiku and Sonnet | $2.46 | $4.34 | $5.00 |
| M2 | Google: X1 Flash-Lite and Flash | $4.39 | $7.39 | $7.39 |
| M3 | OpenAI: X1 and X2 gpt-6-luna, X1 gpt-6.1-terra, X6 quiz; X2 Haiku from the Anthropic credit | $3.69 | $6.16 | $10.00 |
| M4 | X2 Sonnet (Anthropic) and X2 Flash-Lite (Google) | $3.74 | $7.18 | $7.18 |
| M5 | X1 Opus reference and X6 summaries | $4.11 | $7.42 | $10.00 |
| Total | | $18.39 | $32.49 | $39.57 |

Revision 5.2's four months no longer fit $10 at the upper bound once the caps grew (its months 2 and
3 would pass it), so X2 on Google moves to month 4 and the Opus reference to month 5. X2 on Gemini
Flash stays optional and unscheduled. Experiment sums: X1 $13.30 typical ($23.03 upper), X2 $4.14
($7.92), X6 $0.95 ($1.55). Cash assumes one $5 prepayment for each Anthropic and OpenAI month
(OpenAI's minimum is assumed) and Google billed in arrears [wrong since March 2026; see §0d].

## 0a. Revision 5.2: month 1 is X1 only (superseded by §0b)

Revision 5.1 put X2 on Haiku in month 1, but X2 can run only after its held-out labels are sealed,
and the decision that month 1 asks for is about X1. Month 1 is now X1 only, and X2 on Haiku moves to
month 3 beside X2 on Sonnet, paid from the Anthropic credit left from month 1. The per-run prices are
the same as revision 5.1; only the order changed.

| Month | Work | Typical | Upper | Cash at upper |
|---|---|---|---|---|
| M1 | Anthropic: X1 Haiku and Sonnet (batch); needs the X1 labels first | $2.04 | $2.34 | $5.00 |
| M2 | Google: X1 Flash-Lite and Flash, X2 Flash-Lite (standard price); X2 needs its labels first | $4.23 | $9.30 | $9.30 |
| M3 | OpenAI: X1 and X2 gpt-6-luna, X1 gpt-6.1-terra, X6 quiz; X2 Haiku and Sonnet from the Anthropic credit left | $4.74 | $5.82 | $5.00 |
| M4 | X1 Opus reference, once, and X6 summaries | $3.41 | $3.93 | $5.00 |

Totals: $14.42 typical, $21.39 at the upper bound, $24.30 cash at the upper bound, the same as
revision 5.1 within a cent. The highest month is still M2 at $9.30. Before any paid call: the free
builds, Brian's labels and hand checks, `make_gold.py` (which now checks every label),
`freeze.py`, and a one-item smoke run per provider with a cap of a few cents. X2 on Gemini Flash is
still unscheduled (up to $6.6; it needs a month of its own).

What X1 can show at about 48 companies also changed what month 1 buys: it is a screening stage
that can drop a model tier, not adopt one (`../CORRECTIONS_2026-12-30_REV5_2.md`, item 1).

## 0. Revision 5.1: experiment costs as implemented (costs superseded by §0b)

### What changed and why

1. **Batch only where it is built.** Revision 5 priced every provider at the 50% batch rate. Only
   the Anthropic Message Batches path is implemented, so OpenAI and Google runs are priced at the
   standard rate.
2. **No caching.** Every X1, X2 and X6 prompt prefix is under the 1,024-token minimum or differs per
   item, so revision 5's cached prefixes do not apply.
3. **Upper bound instead of a 1.5x margin.** "Upper" prices every answer at its output cap
   (X1 1,500 tokens, X2 300, X6 1,500 or 3,000), with Google's thinking allowance. The ledger
   reserves this worst case before each call, so it is also what the caps must cover.
4. **Workload as built.** X1 has about 88 documents (48 periodic at about 18,500 input tokens,
   40 releases at about 7,500), not 48, and a fifth are sent twice (`--repeat-share 0.2`; Opus once).
   X6 quiz allows one regeneration per document.
5. **Batch peak reservation.** An Anthropic batch reserves all of its requests at once.

### Which models can run

| Provider | Models with an adapter | Batch | Not runnable here |
|---|---|---|---|
| Anthropic | claude-haiku-5-5, claude-sonnet-5-6, claude-opus-5-6 | yes | claude-fable-5-2 (reference price only) |
| OpenAI | gpt-6-luna, gpt-6.1-terra | no | gpt-6.2-sol, gpt-6.3-astra (no price entry; `run.py` refuses unknown models) |
| Google | gemini-3.5-flash-lite, gemini-3.8-flash | no | gemini-4-hydrogen, gemini-4-carbon (no price entry) |

No adapter has called a real API yet; they are tested against stubbed responses. The ledger records
the model name each API returns and flags a mismatch (`model_mismatch`), so a routed or retired
name (§3) shows up on the first call.

### Cost per run (USD, list prices in `src/pts/ai_eval/prices.py`)

| Run | Typical | Upper | Batch peak reservation |
|---|---|---|---|
| X1 claude-haiku-5-5 (batch) | 0.10 | 0.11 | 0.18 |
| X1 gpt-6-luna | 0.19 | 0.22 | |
| X1 gemini-3.5-flash-lite | 0.68 | 1.62 | |
| X1 gemini-3.8-flash | 2.91 | 5.73 | |
| X1 claude-sonnet-5-6 (batch) | 1.94 | 2.23 | 3.66 |
| X1 gpt-6.1-terra | 1.94 | 2.23 | |
| X1 claude-opus-5-6 (batch, once) | 3.22 | 3.70 | 6.07 |
| X2 claude-haiku-5-5 (batch) | 0.09 | 0.12 | |
| X2 gpt-6-luna | 0.18 | 0.23 | |
| X2 gemini-3.5-flash-lite | 0.64 | 1.95 | |
| X2 claude-sonnet-5-6 (batch) | 1.79 | 2.31 | 3.57 |
| X2 gemini-3.8-flash (optional, not scheduled) | 2.68 | 6.62 | |
| X6 summaries, claude-sonnet-5-6 | 0.19 | 0.24 | |
| X6 quiz, gpt-6.1-terra | 0.56 | 0.72 | |

Totals for the scheduled runs: about $14.41 typical, $21.40 at the upper bound (revision 5: $16.21
with its margin). X1 alone is about $11.0 typical, up from $6.58, mostly because OpenAI and Google
run at full price and the document count is near 88.

### Schedule within $10 a month (revision 5.1; superseded by §0a)

One provider per month where it can, so each prepaid minimum is bought once. Cash is what is paid
that month at the upper bound, prepaid purchases included (Anthropic $5 minimum, official; OpenAI
$5 assumed; Google bills in arrears [wrong since March 2026; see §0d]).

| Month | Work | Typical | Upper | Cash at upper |
|---|---|---|---|---|
| M1 | Anthropic: X1 Haiku and Sonnet, X2 Haiku | $2.12 | $2.46 | $5.00 |
| M2 | Google: X1 Flash-Lite and Flash, X2 Flash-Lite | $4.23 | $9.30 | $9.30 |
| M3 | OpenAI: X1 and X2 gpt-6-luna, X1 gpt-6.1-terra, X6 quiz; X2 Sonnet from the Anthropic credit left | $4.65 | $5.71 | $5.00 |
| M4 | X1 Opus reference, X6 summaries | $3.41 | $3.93 | $5.00 |

Highest month $9.30 at the upper bound; cash total $24.30 at the upper bound (about $19.2 typical),
with about $1.30 Anthropic and $1.60 OpenAI credit left over. M2 is the tight month: run Gemini
Flash last in it, so the month cap stops it rather than an earlier, cheaper run. The X2 Gemini
Flash run, if wanted, needs a month of its own (up to $6.6). With a Claude plan that includes API
credit, the Anthropic months cost no new cash.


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
2026-12-29). Not verified: Third-party reports that Gemini 2.5 Pro routes to 3.8 Flash and 2.5 Flash to 3.5 Flash-Lite from 2026-12-01; the official changelog copies read end 2026-10-30.; OpenAI minimum cacheable prompt length (not stated on the pricing page; 1,024 assumed).; Minimum prepaid purchase outside Anthropic ($5 assumed for OpenAI; Google: verified 2026-12-30 as a $5 prepaid minimum, §0d).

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
change. The adapters record the model name returned by the API on every call in the ledger, and
flag one that differs from the requested name (implemented in revision 5.1; revision 5 stated it
before it existed).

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

## 7. One-time experiment costs (revision 5; superseded by §0)

| Experiment | Items | Batch, cached prefixes | No batch | Per model (batch) |
|---|---|---|---|---|
| X1_extraction | 48 | $6.58 | $13.17 | claude-haiku-5-5 $0.07, gpt-6-luna $0.07, gemini-3.5-flash-lite $0.28, gemini-3.8-flash $1.09, claude-sonnet-5-6 $1.45, gpt-6.1-terra $0.72, claude-opus-5-6 $2.90 |
| X2_triage | 700 | $3.20 | $6.39 | claude-haiku-5-5 $0.08, gpt-6-luna $0.08, gemini-3.5-flash-lite $0.28, gemini-3.8-flash $1.21, claude-sonnet-5-6 $1.54 |
| X6_summaries | 8 | $0.11 | $0.23 | claude-sonnet-5-6 $0.11 |
| X6_quiz | 16 | $0.18 | $0.35 | gpt-6.1-terra $0.18 |

Total one-time token cost of X1, X2 and X6: $16.21 with a 1.5x
margin for retries and longer outputs; cash paid $19.70 because
of the $5 prepaid minimums (unused credit stays in the account).

## 8. Schedule that respects a $10 monthly budget (revision 5; superseded by §0)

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
