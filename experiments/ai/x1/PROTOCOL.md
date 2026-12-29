# X1: financial document extraction

Status: prepared, not run. A paid run needs the owner's approval, a spending cap and
`PTS_AI_EVAL_ALLOW_PAID=1`. This file is hashed into `protocol.lock` before the first model call;
any change after that breaks the lock and the run refuses to start.

## Question

For each kind of field we might want from a filing, which is the cheapest method that is accurate
enough: the SEC's own XBRL data (free, deterministic), a small model, a Flash-class model, a
mid-tier model or a flagship model? The answer can differ by field kind. A component with no
passing method is abandoned, not kept "because it mostly works".

## Data

- 48 companies in `sample_tickers.txt`, 12 industries, in three familiarity groups. Track A
  companies (AVGO, MSFT, GOOGL, AMZN, META) and AI-infrastructure suppliers whose filings centre on
  hyperscaler spending are excluded, and `build_dataset.py` drops any document that names a
  Track A company.
- One 10-Q or 10-K per company, drawn with seed 20270104 from filings dated 2025-07-01 to
  2026-06-30, plus the earnings release (8-K exhibit 99.1) filed within 10 days before it where one
  exists. That gives about 48 structured documents and about 40 narrative ones.
- Documents are cut to 72,000 characters (about 18,000 tokens), the size the cost estimate uses.
- Built on the owner's machine (`build_dataset.py`), because SEC hosts are not reachable from the
  cloud. Output stays in `runs/ai/x1/`, which git ignores.

## Fields and ground truth

| Field | Kind | Gold source |
|---|---|---|
| revenue, net_income, diluted_eps, operating_cash_flow, shares_outstanding | numeric | XBRL companyfacts matched on accession number and period end |
| fiscal_period | period | XBRL `fp`/`fy` of the matched fact |
| revenue_guidance_next_fy | numeric | owner's label from the earnings release |
| guidance_revision (raised, lowered, maintained, introduced, withdrawn) | guidance_revision | owner's label, compared with the previous release |
| largest_customer_share | numeric | owner's label; "not stated" when the filing gives none |
| going_concern_language (yes, no) | qualitative | owner's label |

The owner fills `labels_template.csv` before any model is run, then `make_gold.py` writes
`gold.json`, which refuses blank labels. A second person is not available, so 10 documents are
labelled a second time a week later to measure self-agreement; disagreements are settled by
re-reading and logged.

Fields absent from a document are part of the test: they measure hallucination. The synthetic
fixtures put about 30% of the manual fields in the absent state; on real filings the share is
whatever the filings show.

## Methods compared

1. Deterministic: the XBRL value (structured fields only; it abstains on the rest).
2. Small: claude-haiku-5-5, gpt-6-luna, gemini-3.5-flash-lite.
3. Flash-class: gemini-3.8-flash.
4. Mid-tier: claude-sonnet-5-6, gpt-6.1-terra.
5. Flagship reference: claude-opus-5-6, run once on every document.

Same frozen prompt (`prompts/system.txt`, `prompts/user.txt`) and output schema for every model,
low reasoning effort where the API has a setting, batch mode where offered. A fifth of documents
are run twice per model to measure run-to-run agreement.

## Scoring (fixed now)

`src/pts/ai_eval/scoring.py`, per (document, field):

- correct: value within 0.5% after unit conversion, right period, and a supporting quote found
  verbatim in the document.
- wrong_value, wrong_unit (right digits, wrong scale), wrong_period (for example prior-year column).
- unsupported: right value, but the quote is not in the document.
- false_abstention: "not stated" for a field the document states.
- hallucination: a value for a field the document does not state.
- correct_abstention, schema_failure.

Reported per field kind, never as one aggregate: accuracy on stated fields, hallucination rate on
absent fields, false-abstention rate, unsupported rate, schema-failure rate. Fields within one
document are correlated (a model that misreads "in thousands" gets every number wrong), so every
interval is a 90% bootstrap over whole documents, not over fields. "Filings all correct" is
reported as well.

## Decision rules (fixed now)

For each field kind separately, on the real held set:

- Use XBRL where it covers the field. A model has to beat XBRL by 2 points of accuracy at the lower
  90% bound to replace it.
- Otherwise use the cheapest tier that passes all of: lower 90% bound of accuracy at least 0.98
  for numeric and period fields, 0.90 for guidance and qualitative fields; upper 90% bound of
  hallucination at most 2%; accuracy within 2 points of the flagship reference.
- Escalate to the next tier when the cheaper one misses only the floor. Escalation is worth it only
  if the stronger tier passes; a tier that fails in the same way does not count.
- Abandon AI for a field kind that no tier passes. With 48 documents a floor of 0.98 can be shown
  only if nearly every document is right, so "abandon or keep testing" is a likely outcome for
  manual fields; that is a real result, not a failure of the experiment.
- The flagship is a reference, not a candidate for routine use, unless it is the only tier that
  passes and its monthly cost (doc 05) is inside the approved budget.

## Cost and limits

- Estimate (`scripts/p6_ai_costs_rev5.py`, list prices for 2027-01-01, batch, 1.5x margin):
  about $6.6 for all seven models; month 1 of the $10 schedule holds the four Anthropic and
  Google models, month 3 Opus and the OpenAI models.
- Hard cap: `run.py --cap-usd`; each call reserves its worst case (all input uncached, output at
  the cap) and the run stops before a call that could pass the cap. Every call is logged with
  tokens and cost in `runs/ai/x1/cost_log.jsonl`.

## Owner effort

About 2.5 to 3.5 hours: run the builder (15 minutes), label the manual fields on about 48 filings
(about 3 minutes each), relabel 10 (30 minutes).

## Steps

1. `build_dataset.py` (owner's machine), fill `labels_template.csv`, `make_gold.py`.
2. `python experiments/ai/freeze.py --exp x1 --data runs/ai/x1` (seals prompts, protocol, scorer,
   gold).
3. Dry run: `python experiments/ai/run.py --exp x1 --adapter regex --data runs/ai/x1` and
   `--adapter mock-noisy` (no cost).
4. With approval: one model at a time with `--adapter anthropic --live --cap-usd <cap>`.
5. Score, apply the decision rules above, write the result note.
