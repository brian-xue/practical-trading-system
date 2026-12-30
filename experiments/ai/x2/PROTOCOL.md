# X2: news and event triage

Revision 5.3, 2026-12-30. Status: prepared, not run. A paid run needs the owner's approval, a spending cap and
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
  - Price anchor: every item filed on the session of, or the trading session before, a move of at
    least 3 standard deviations in the stock's return minus SPY's (rolling 250-session window, from
    the owner's own daily closes; "the session before" is counted on SPY's trading calendar, so a
    Friday filing anchors a Monday move). After every held-out item has a severity, the owner says
    in a separate pass whether each anchor item explains its move (`cause.csv`).
  - Natural stream: a seeded sample of 600 other items, at most 20 per company.
- Hard negatives: stream items the rule flags with no move after them ("covenant" in a routine
  refinancing, a scheduled CFO retirement, a lawsuit already disclosed). `make_gold.py` sets the
  flag from the frozen rule and the item's source; it counts in scoring only if the owner labelled
  the item 0. The owner labels them like any other item and never sees the flag.
- Models never see the price move or the rule's flag.
- Split by time: items before 2025-11-01 are the development set (prompt wording may be tuned on
  them). Items from 2025-11-01 are held out: labelled blind and sealed before any model run.

## Ground truth

The owner labels every item 0 to 3 with the rubric in `prompts/system.txt` (0 routine, 1 minor,
2 material, 3 critical). `labels.csv` holds only the item id, severity, category and note, in a
shuffled order. The item text sits in `items.jsonl` next to the rule's flag and the item's source,
so the owner never opens that file: `label.py` shows one item at a time (position, item id, form,
filing day, 8-K item numbers and the text, nothing else), saves each answer to the sheet as it is
typed, and starts where it stopped. `label.py --export DIR` writes the same view as one text file
per item for reading in an editor. Revision 5.1 described a blind sheet but gave no blind way to
read the items; this tool is the fix.

A second pass, `label.py --cause`, runs only once every held-out item has a severity. It shows the
anchor items only, says that the stock moved, and asks whether the item is the cause; answers go to
`cause.csv`, never to `labels.csv`, so the severity labels were made without knowing about the move.
`make_gold.py` refuses a blank held-out row (development rows may stay blank), adds
`is_cause_of_move` for anchor items from `cause.csv` (`n/a` for stream items) and writes
`gold.json`. `is_cause_of_move` is reported next to the results; it is not part of any decision
rule. A 20% random subset of the held-out set is relabelled two weeks later in
`relabel.csv`, in a new order; `make_gold.py` writes Cohen's kappa (all four classes, and critical
versus the rest) to `label_agreement.json`. The first pass is the gold; results are read as
uncertain where kappa on the critical class is under 0.6.

The synthetic fixtures (`src/pts/ai_eval/synthetic.py`) include critical events that the rule
cannot see by construction: loss of a large distributor described without the word "customer",
bookings below the outlook, a lender waiver, a regulator's letter, so the scorer and the counts of
"events the rule misses" are tested before real data exists.

## Methods compared

Rule (`rules.yaml`, frozen before labelling and hashed into the lock), claude-haiku-5-5,
gpt-6-luna, gemini-3.5-flash-lite, claude-sonnet-5-6. Same prompt and schema; batch mode for the
Anthropic models (the only batch path built). gemini-3.8-flash is optional: it is not in the
five-month schedule, because at full price with thinking billed as output it is the most
expensive X2 run and fits no month beside other work; it runs only if the owner approves a month
for it.

## Scoring (fixed now)

`summarise_x2` in `src/pts/ai_eval/scoring.py`. A model flags an item at severity 2 or more.

- Critical recall (gold severity 3) for the model, for the rule, and for "rule or model".
- Critical events the rule misses and the model catches (the incremental value). Revision 5.4
  computes the decision quantities directly: `critical_missed_by_rules`,
  `critical_missed_by_rules_caught_by_model`, `incremental_critical_recall` (that count over the
  rule's misses), `critical_caught_rules_or_model`, and `extra_flags_beyond_rules` /
  `extra_flags_per_100_items` (flags on items the rule does not flag). Before revision 5.4 the
  extra-flag figure in the rules below had no code behind it.
- False positives on gold-0 items and on hard negatives separately; flags per 100 items.
- Missed-severity weight: 3 per missed critical event, 1 per missed material one.
- Schema failures. Intervals are 90% bootstrap over filing days, since items on one day share news. Since
  revision 5.2 each bound is the more conservative of that bootstrap and the exact one-sided 95%
  bound over filing days, so a perfect score on a few days no longer gives an interval of [1, 1].
  The X2 decision rules are counts (critical misses, false-positive rates), so no rule changed.

## Decision rules (fixed now), on the held-out set

- Add the cheapest model that catches at least 3 critical events the rule misses, and at least 25%
  of them, while adding no more than 5 flags per 100 items.
- Prefer a cheaper model when its "rule or model" recall is within one event of a stronger model's.
- Escalate to a stronger model only when it adds at least 2 critical events beyond the cheaper one.
- Abandon the AI component if the best model catches fewer than 2 critical events the rule misses,
  or needs more than 10 flags per 100 items to do so. Keep the rule either way.
- Revision 5.4: these rules are applied in code by `x2_decision` in `scoring.py`, run with
  `experiments/ai/x2/decide.py runs/ai/out/x2_*.summary.json` (free; reads files only). It ranks the
  models cheapest first by list price, gives `add`, `abandon` or `keep_rule_only` with the reason,
  and gives no decision while any summary is incomplete. "No more than 5 flags per 100 items" is
  read as extra flags beyond the rule.
- The held-out set has perhaps 15 to 40 critical events. These rules are about counts of events,
  so they say how many events the model would have caught, not a precise rate.

## Cost and limits

Output cap 1,000 tokens (revision 5.3; it covers thinking on all three providers, and revision
5.2's 300 could cut answers off). A cut-off answer is recorded with its stop value, left out of the
recall and false-positive rates and listed in `truncated_items`; the summary says `complete: false`
until it is resent (`run.py ... --resend-truncated 10`, without `--batch`: only those items, at
twice the cap, at most twice each, nothing sent if more than 10 qualify) or the owner accepts the
gap.

From `scripts/p6_ai_costs_rev54.py` (700 items, about 1,800 input tokens each; the upper bound
counts both permitted resends in the reserve), typical / upper bound per run: Haiku $0.13 / $0.27,
gpt-6-luna $0.27 / $0.51, Flash-Lite $1.08 / $2.29, Sonnet $2.66 / $5.43 (batch peak reservation
$6.02); Gemini Flash optional and unscheduled. The scheduled
four models are about $4.1 typical. Same monthly ledger and caps as X1. No X2 model runs in month
1, because the held-out labels have to exist and be sealed first; the schedule puts gpt-6-luna and
Haiku in month 3 and Sonnet and Flash-Lite in month 4.

## Owner effort

About 3 to 4 hours: provide the closes file (already on the owner's machine for SPY and the 48
names, or fetched free), run the builder, label about 700 items at 15 to 20 seconds each for
routine ones and longer for the rest, relabel about 100.

## Steps

1. `build_dataset.py` (owner's machine); `label.py` (severities, held-out first); `label.py
   --cause`; `make_gold.py`. Two weeks later, `label.py --sheet relabel` and `make_gold.py` again
   (reports kappa only).
2. `freeze.py --exp x2 --data runs/ai/x2`.
3. Dry runs with `--adapter mock-noisy` and the rule baseline.
4. With approval: one model at a time, for example `run.py --exp x2 --data runs/ai/x2 --adapter
   anthropic --model claude-haiku-5-5 --batch --live --month-cap-usd 10 --cap-usd 1` (held-out split
   by default).
5. Score on the held-out set, apply the rules, write the result note.

## Changes in revision 5.4, with reasons

1. The decision rules had no code, and the extra-flag figure was not computed. `summarise_x2` now
   reports the incremental quantities and `decide.py` applies the rules. No rule changed.
2. Recorded answers are bound to the item text, prompt, model, effort and cap (`StaleRecord` on a
   mismatch), and the ledger is locked across processes, as for X1.
3. Upper bounds restated with both permitted resends.

## Changes from revision 5.2, with reasons

1. Output cap 300 -> 1,000 tokens, since the cap covers thinking; cut-off answers are recorded,
   left out of the rates, listed, and resent only on purpose (capped). Costs restated
   (`p6_ai_costs_rev53.py`); Sonnet and Flash-Lite move to month 4.

## Changes from revision 5.1, with reasons

1. `label.py` added: a blind way to read and label items, with an answer saved at each step and a
   separate cause pass after the severities. Reason: labelling `labels.csv` meant opening
   `items.jsonl`, which shows the rule's flag and the source, so the blind design could not be
   followed.
2. `labels.csv` has four columns (item id, severity, category, note); the builder had written five
   values into a four-column header.
3. X2 runs move out of month 1, since they wait on the labels.
4. Intervals use the conservative bound shared with X1 (see Metrics). Reason: the bootstrap alone
   gives [1, 1] whenever nothing is missed.

## Changes from revision 5, with reasons

1. `run.py --data` now loads the real items and gold (revision 5 ignored it and fell back to the
   synthetic set), and `make_gold.py` merges the owner's labels. Reason: the package could not run
   on real data.
2. The builder's start date is 2025-01-01, as this protocol always said (the code had 2025-07-01).
3. The "session before" anchor uses trading sessions; it used calendar days, which missed Friday
   filings before Monday moves.
4. `hard_negative` is set by `make_gold.py` from the frozen rule; revision 5 described it but never
   set it, so false positives on hard negatives could not be counted.
5. Batch and its 50% price apply to Anthropic only; gemini-3.8-flash moved to optional for cost.
   Reason: the implemented cost at full price. Dropping it from the schedule removes a candidate,
   not a criterion: the decision rules are unchanged, and if the four scheduled models all fail,
   the Flash run is the next thing to approve before abandoning.
