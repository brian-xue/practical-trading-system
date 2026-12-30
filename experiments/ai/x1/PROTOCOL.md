# X1: financial document extraction

Revision 5.2, 2026-12-30. Status: prepared, not run. A paid run needs the owner's approval, a
monthly cap, `--live` and `PTS_AI_EVAL_ALLOW_PAID=1`. This file is hashed into `protocol.lock`
before the first model call; any change after that breaks the lock and a paid run refuses to start.
The changes from revisions 5 and 5.1, each with its reason, are listed at the end.

## Question

For each kind of field we might want from a filing, which is the cheapest method that is accurate
enough: the SEC's own XBRL data (free, deterministic), a small model, a Flash-class model, a
mid-tier model or a flagship model? The answer can differ by field kind. A component with no
passing method is abandoned, not kept "because it mostly works".

## Data

- Companies from `sample_tickers.txt`: 48 primary tickers in 12 industries and three familiarity
  groups, then a reserve list. Track A companies (AVGO, MSFT, GOOGL, AMZN, META) and AI-infrastructure
  suppliers whose filings centre on hyperscaler spending are excluded.
- Per company, one 10-Q or 10-K drawn with seed 20270104 from filings dated 2025-07-01 to
  2026-06-30 (the periodic document), plus the earnings release (8-K item 2.02, exhibit 99.1)
  filed within 10 days before it where one exists. Each document is its own model item, so a
  company gives one or two items: about 48 periodic documents and about 40 releases.
- Each document is cut to 72,000 characters (about 18,000 tokens) by `select_text`: the first third
  of the budget from the start, the rest from the first income-statement heading after that, so the
  financial statements are inside the text sent.
- The whole text sent is scanned for Track A names. A company whose periodic document names one is
  dropped; a release that names one is dropped on its own. Reserve tickers replace dropped companies
  in order until 48 companies survive.
- Built on the owner's machine (`build_dataset.py`), because SEC hosts are not reachable from the
  cloud. Output stays in `runs/ai/x1/`, which git ignores.

## Fields, and which document each is asked of

A document is asked only the fields that have gold for it (found or not stated).

| Field | Kind | Asked of | Gold source |
|---|---|---|---|
| revenue, net_income, diluted_eps, operating_cash_flow | numeric (period) | periodic and release | XBRL companyfacts of the periodic filing, matched on accession number; current period = latest end date |
| cash_and_equivalents, total_debt_long_term, shares_outstanding | numeric (instant) | periodic and release | as above, "as of" the period end |
| fiscal_period | period | periodic | XBRL `fy`/`fp` of the matched facts |
| largest_customer_share | numeric | periodic | owner's label; not stated when the filing gives none |
| going_concern_language (yes, no) | qualitative | periodic | owner's label |
| revenue_guidance_next_period | numeric | release | owner's label, with the period the guidance is for |
| guidance_revision (raised, lowered, maintained, introduced, withdrawn) | guidance_revision | release | owner's label, compared with the prior guidance |

- An XBRL value is gold for a document only if `value_in_text` finds it in that document's text as
  sent (as the comma integer, as "12.3 billion" style words for whole numbers under 100 at a scale,
  or to one or two decimals when small). The others are listed in `gold_audit.json` and not asked.
  So "found" never means "found somewhere the model was not shown".
- The prompt names the period wanted ("the period from S to E", or "as of E").
- `labels.csv` holds the manual fields, one row per document and field. `make_gold.py` checks every
  row before it writes anything and lists all problems at once; nothing is written while one
  remains. It refuses: a blank label; found without a number; a unit that is blank or not one of
  the field's units (largest_customer_share: `percent`; revenue_guidance_next_period: `USD`,
  `USD_thousands`, `USD_millions`, `USD_billions`); guidance without a period, or a period not
  written like `Q1FY2027` or `FY2027` (spaces, lower case and a `_guidance` suffix are accepted
  and normalised); not_stated with a value, unit or period; and not_stated for
  going_concern_language. Reason: a blank or unknown unit used to pass `make_gold.py` and
  `freeze.py` and crash the scorer only after a paid batch.
- Labelling rules, printed in the sheet's `ask` column and in the system prompt alike: guidance
  given as a range is labelled at its midpoint, with the range as the quote; the period is the one
  the guidance is for, in the company's fiscal calendar; going_concern_language is always found,
  `yes` when the document has going-concern language and `no` otherwise.
- `xbrl_audit.csv` lists 15 seeded XBRL gold values for the owner to check against the document by
  hand, because XBRL is both the baseline and the gold. A "no" marks that field unverified in every
  document; its results are reported but not used for a decision until the owner settles it.
- A second person is not available. `relabel.csv` repeats the manual rows of 10 seeded documents, in
  shuffled order, for a second labelling a week later without looking at the first.
  `make_gold.py` writes the agreement to `gold_audit.json`; disagreements are settled by re-reading
  the document and logged.
- Fields absent from a document measure hallucination. Only manual fields can be absent (XBRL
  fields are asked only where found). The synthetic fixtures put about 30% of manual fields in the
  absent state; on real filings the share is whatever the filings show.

## Methods compared

1. Deterministic: the XBRL value (tagged fields only; it abstains on the rest).
2. Small: claude-haiku-5-5, gpt-6-luna, gemini-3.5-flash-lite.
3. Flash-class: gemini-3.8-flash.
4. Mid-tier: claude-sonnet-5-6, gpt-6.1-terra.
5. Flagship reference: claude-opus-5-6, run once on every document.

Same frozen prompt (`prompts/system.txt`, `prompts/user.txt`) and output schema for every model,
low reasoning effort where the API has a setting. Batch mode is used for Anthropic models only (the
only batch path implemented). Every model except the flagship runs with `--repeat-share 0.2`: a
seeded fifth of the documents is sent a second time (as `id#r2`) and scored apart, to measure
run-to-run agreement.

## Scoring (fixed now)

`src/pts/ai_eval/scoring.py`, per (document, field):

- correct: value within 0.5% (1% for EPS) after unit conversion, right period, and a supporting quote
  found verbatim in the document.
- wrong_value, wrong_unit (right digits, wrong scale), wrong_period (for example the prior-year
  column).
- unsupported: right value, but the quote is not in the document.
- going_concern_language is a field whose absence is the answer: when the gold is `no`, a model
  answer of `no` is correct with or without a quote (there is nothing to quote), and "not stated"
  counts as `no`. A `yes` still needs a quote. Reason: in revision 5.1 a correct `no` with a null
  quote was scored unsupported and "not stated" a false abstention, so the field scored about 0% on
  healthy companies.
- Periods are compared after removing spaces, upper-casing and dropping a `_GUIDANCE` suffix;
  values after removing `$`, `%` and thousands separators.
- false_abstention: "not stated" for a field the document states.
- hallucination: a value for a field the document does not state.
- correct_abstention, schema_failure.

Reported per field kind, and again per gold source and document kind (`by_source_and_document`:
xbrl/periodic, xbrl/release, manual/periodic, manual/release, with unverified XBRL fields left
out), never as one aggregate: accuracy
on stated fields, hallucination rate on absent fields, false-abstention rate, unsupported rate,
schema-failure rate. Fields within one document are correlated (a model that misreads "in
thousands" gets every number wrong), and a company's two documents are correlated too, so every
interval is over companies, not over fields. "Documents all correct" and run-to-run agreement are
reported as well.

Each interval bound is the more conservative of two: the 90% cluster bootstrap over companies, and
the exact one-sided 95% Clopper-Pearson bound with n = companies and k = rate x n. Reason: a
bootstrap of a sample with no errors returns [1, 1] at any n, so in revision 5.1 a perfect score on
5 companies "passed" a 0.98 floor. The exact bound for 48 out of 48 is 0.9395.

## Decision rules (fixed now)

For each field kind separately, on the real set:

- Tagged fields (XBRL gold). XBRL is the free method and is kept for these fields whatever the
  models score. A model's accuracy here measures how well it reads numbers from text; it is used
  only to say whether a model could stand in where XBRL is missing (for example an earnings release
  before the 10-Q is filed). That use needs the same floor as below: lower 90% bound of accuracy at
  least 0.98 on the release documents.
- Manual fields and release-only fields: use the cheapest tier that passes all of: lower 90% bound
  of accuracy at least 0.98 for numeric and period fields, 0.90 for guidance and qualitative fields;
  upper 90% bound of hallucination at most 2%; accuracy within 2 points of the flagship reference.
- Escalate to the next tier when the cheaper one misses only the floor. Escalation is worth it only
  if the stronger tier passes; a tier that fails in the same way does not count.
- Abandon AI for a field kind that no tier passes.
- Each floor gets one of four verdicts per tier and group (`x1_verdicts` in `scoring.py`, written
  into the summary): `meets` (the conservative bound clears it), `fails` (the point estimate is on
  the wrong side of it), `not_shown` (the point estimate clears it but the bound does not, so the
  sample is too small to say) and `no_data`. Only `meets` counts as passing. `not_shown` is never
  read as a pass.
- What this sample can show, from the exact bound (`min_clusters_to_show`): a 0.98 floor needs at
  least 149 companies with no error (236 with one); a 0.90 floor needs 29 with no error, 46 with one,
  61 with two; a 2% hallucination ceiling needs at least 149 absent-field companies with no
  hallucination. With about 48 periodic and 40 release companies, X1 can show a 0.90 floor
  (at most one error in 48, none in 40) but can never show a 0.98 floor or the 2% ceiling. The
  revision 5.1 sentence "a floor of 0.98 can be shown only if nearly every document is right" was
  wrong: it cannot be shown at all.
- So X1 is a screening stage for numeric, period and hallucination checks: a tier is dropped there
  when it `fails`, and a tier that reaches `not_shown` is a candidate, not adopted. Adopting a tier
  for those field kinds needs a confirmation set large enough to reach `meets` (about 150
  companies), which is a separate step with its own owner approval and cost. Guidance and
  qualitative fields can be decided on X1 alone. The floors are unchanged; this rule is stated
  before the lock, and the owner may instead set floors that 48 companies can show (see the
  execution checklist). Any such change is made before `freeze.py`, not after seeing results.
- Results on an unverified XBRL field (see the audit above) are not used for a decision.
- A run-to-run agreement below 0.95 on a field kind is reported next to its accuracy, and that tier
  is not adopted for the field kind even if it passes the floor.
- The flagship is a reference, not a candidate for routine use, unless it is the only tier that
  passes and its monthly cost is inside the approved budget.

## Cost and limits

- Estimate: per-run figures from `scripts/p6_ai_costs_rev51.py` (output
  `docs/phase6_7/results/p6_ai_costs_rev51.json`); the month-by-month schedule from
  `scripts/p6_ai_costs_rev52.py` (output `docs/phase6_7/results/p6_ai_costs_rev52.json`), where
  month 1 is X1 only (Haiku and Sonnet, about $2.04 typical, $2.34 upper bound);
  list prices in `src/pts/ai_eval/prices.py`, batch for Anthropic only, no prompt caching, 1.2x for
  the repeat subset (Opus once). Typical / upper bound per run: Haiku $0.10 / $0.11, gpt-6-luna
  $0.19 / $0.22, Flash-Lite $0.68 / $1.62, Gemini Flash $2.91 / $5.73, Sonnet $1.94 / $2.23,
  gpt-6.1-terra $1.94 / $2.23, Opus $3.22 / $3.70. Upper bound = every answer at its output cap.
- One shared ledger (`runs/ai/spend_ledger.jsonl`, or `PTS_AI_LEDGER`) covers X1, X2 and X6. Each
  call reserves its worst case and writes a pending line before it is sent; the run stops before a
  call that could pass the run cap (`--cap-usd`) or the month's cap (`--month-cap-usd`). A timeout or
  server error keeps the worst case counted; a refused request (4xx) is refunded. A rerun replays
  recorded answers and pays nothing.
- An Anthropic batch reserves the whole batch at once, so the caps must cover it: about $0.18 for
  Haiku, $3.66 for Sonnet and $6.07 for Opus.

## Owner effort

About 3 to 4 hours: run the builder (15 minutes), label the manual fields (2 per document, about
88 documents, about 2 minutes each), check 15 XBRL values (20 minutes), relabel 10 documents a week
later (20 minutes).

## Steps

1. `build_dataset.py` (owner's machine); fill `labels.csv` and `xbrl_audit.csv`; `make_gold.py`.
2. `uv run python experiments/ai/freeze.py --exp x1 --data runs/ai/x1` (seals protocol, prompts,
   scorer, documents and gold).
3. Dry runs, free: `run.py --exp x1 --data runs/ai/x1 --adapter regex` and `--adapter mock-noisy`.
4. With approval, one model at a time, for example
   `run.py --exp x1 --data runs/ai/x1 --adapter anthropic --model claude-haiku-5-5 --batch --live
   --month-cap-usd 10 --cap-usd 1 --repeat-share 0.2`.
   If the run stops before the batch is collected (network, laptop closed), run the same command
   again: it finds the open batch in `out/`, collects it and charges nothing new. Do not add
   `--retry-uncertain` for this; it is for answers already charged as uncertain.
5. A week later, fill `relabel.csv` and rerun `make_gold.py` only to report agreement (gold.json is
   already sealed; a changed label is a logged correction).
6. Score, apply the decision rules above, write the result note.

## Changes from revision 5.1, with reasons

1. Intervals use the more conservative of the bootstrap and the exact bound, and every floor gets
   a verdict (`meets`, `fails`, `not_shown`, `no_data`). The wrong sentence about what 48 companies
   can show is replaced by the counts above, and X1 is stated to be a screening stage for the 0.98
   and 2% checks. No floor or margin was changed.
2. going_concern_language: a correct `no` needs no quote and "not stated" counts as `no`; labels
   must be found.
3. Units, labels and periods are checked by `make_gold.py` before anything is written.
4. Range guidance is labelled and asked at the midpoint; the period format is printed in the sheet
   and the prompt.
5. An interrupted Anthropic batch is collected on the next run of the same command, with no second
   charge (`adapters.AnthropicBatch.resume`); answers are written as each result is read, and an
   unreadable result line goes to a side file and is charged as uncertain instead of stopping the
   run.

## Changes from revision 5, with reasons

1. Field table rewritten to match the builder: release fields (`revenue_guidance_next_period`,
   `guidance_revision`) are asked of releases only; the manual periodic fields are
   `largest_customer_share` and `going_concern_language`; `cash_and_equivalents` and
   `total_debt_long_term` are listed; `revenue_guidance_next_fy` is renamed, since releases guide
   for a quarter as often as a year. Reason: the protocol and the code disagreed.
2. "A model has to beat XBRL by 2 points to replace it" is withdrawn. Gold for tagged fields is
   XBRL itself, so XBRL scores 100% by construction and the rule could never be met. XBRL is kept
   for tagged fields, and model accuracy there is used only for the stand-in question.
3. The 72,000-character cut now keeps the statements window (it used to cut from the start and
   could drop the statements), and XBRL gold counts only when the value is in the text sent.
4. The Track A scan reads the whole text sent (it used to read the first 20,000 characters), with
   reserve tickers replacing dropped companies.
5. Batch mode and its 50% price apply to Anthropic only, because that is the only batch path built;
   the cost estimate changed from about $6.6 to about $11.0 typical for X1 (the difference is mostly
   OpenAI and Google at full price, more documents and the repeat subset).
6. Intervals are over companies, not documents, because a company's two documents are correlated.
7. Spending moved from a per-run log to one monthly ledger with crash-safe reservations.
8. A relabel file for self-agreement and the 15-value XBRL audit were added; revision 5 described
   the relabel but built no file for it.
9. Added: results grouped by gold source and document kind, which the decision rules need, and a
   run-to-run agreement threshold (0.95). Reason: revision 5 promised the repeat subset but set no
   rule for it, and it scored all fields together, which mixed XBRL-gold and manual-gold fields.
   The threshold only adds a condition; no floor or margin was lowered.
