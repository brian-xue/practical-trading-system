# X2: news and event triage

Status: prepared, not run. A paid run needs the owner's approval, a spending cap and
`PTS_AI_EVAL_ALLOW_PAID=1`. Hashed into `protocol.lock` before the first model call.

## Question

Does a model find critical company events that a fixed rule (8-K item codes plus key phrases)
misses, without burying the owner in false alarms? The model is worth adding only for what it
catches beyond the rule. If it catches little beyond the rule, the rule stays and the model goes.

## Data

- Companies: the same 48 as X1 (Track A excluded).
- Items: 8-K filings (main document plus the start of exhibit 99.1) and the liquidity and
  risk-factor passages of 10-Q and 10-K filings, filed 2025-01-01 to 2026-06-30, cut to 6,000
  characters (about 1,500 tokens).
- Where critical events come from, so they do not depend on item codes or keywords:
  - Price anchor: every item filed on the session of, or the session before, a move of at least
    3 standard deviations in the stock's return minus SPY's (rolling 250-session window, from the
    owner's own daily closes). The owner labels whether the item explains the move.
  - Natural stream: a seeded sample of 600 other items, at most 20 per company.
- Hard negatives: stream items the rule flags with no move after them ("covenant" in a routine
  refinancing, a scheduled CFO retirement, a lawsuit already disclosed). The owner labels them like
  any other item.
- Models never see the price move or the rule's flag.
- Split by time: items before 2025-11-01 are the development set (prompt wording may be tuned on
  them). Items from 2025-11-01 are held out: labelled blind and sealed before any model run.

## Ground truth

The owner labels every item 0 to 3 with the rubric in `prompts/system.txt` (0 routine, 1 minor,
2 material, 3 critical), from a sheet that shows neither the rule's flag nor the price move. A 20%
random subset of the held-out set is relabelled two weeks later; Cohen's kappa is reported, and
results are read as uncertain where kappa on the critical class is under 0.6.

The synthetic fixtures (`src/pts/ai_eval/synthetic.py`) include critical events that the rule
cannot see by construction: loss of a large distributor described without the word "customer",
bookings below the outlook, a lender waiver, a regulator's letter, so the scorer and the counts of
"events the rule misses" are tested before real data exists.

## Methods compared

Rule (`rules.yaml`, frozen before labelling), claude-haiku-5-5, gpt-6-luna,
gemini-3.5-flash-lite, gemini-3.8-flash, claude-sonnet-5-6. Same prompt and schema, batch mode.

## Scoring (fixed now)

`summarise_x2` in `src/pts/ai_eval/scoring.py`. A model flags an item at severity 2 or more.

- Critical recall (gold severity 3) for the model, for the rule, and for "rule or model".
- Critical events the rule misses and the model catches (the incremental value).
- False positives on gold-0 items and on hard negatives separately; flags per 100 items.
- Missed-severity weight: 3 per missed critical event, 1 per missed material one.
- Schema failures. Intervals are 90% bootstrap over filing days, since items on one day share news.

## Decision rules (fixed now), on the held-out set

- Add the cheapest model that catches at least 3 critical events the rule misses, and at least 25%
  of them, while adding no more than 5 flags per 100 items.
- Prefer a cheaper model when its "rule or model" recall is within one event of a stronger model's.
- Escalate to a stronger model only when it adds at least 2 critical events beyond the cheaper one.
- Abandon the AI component if the best model catches fewer than 2 critical events the rule misses,
  or needs more than 10 flags per 100 items to do so. Keep the rule either way.
- The held-out set has perhaps 15 to 40 critical events. These rules are about counts of events,
  so they say how many events the model would have caught, not a precise rate.

## Cost and limits

About $3.2 for all five models at list price with batch and a 1.5x margin (month 2 of the $10
schedule holds the four Anthropic and Google models, month 3 gpt-6-luna). Same hard cap and
per-call log as X1.

## Owner effort

About 3 to 4 hours: provide the closes file (already on the owner's machine for SPY and the 48
names, or fetched free), run the builder, label about 700 items at 15 to 20 seconds each for
routine ones and longer for the rest, relabel about 100.

## Steps

1. `build_dataset.py` (owner's machine), label `labels.csv`, relabel subset.
2. `freeze.py --exp x2 --data runs/ai/x2`.
3. Dry runs with `--adapter mock-noisy` and the rule baseline.
4. With approval: one model at a time, `--live --cap-usd <cap>`.
5. Score on the held-out set, apply the rules, write the result note.
