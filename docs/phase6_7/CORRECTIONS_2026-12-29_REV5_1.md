# Corrections, revision 5.1 (the X1, X2 and X6 packages)

2026-12-30. Reviews commit 520c5b5 (revision 5). Revision 5 called the X1, X2 and X6 packages
"execution-ready". A review of the code found ten ways in which they were not. Each was checked
against the revision 5 code before anything changed; all ten hold. Six more gaps were found while
fixing them. Nothing here makes a paid API call, starts an experiment, touches Track A or the sealed
forecasts, or changes a forward record. No decision rule was loosened; one X1 rule that could never
be met is withdrawn and replaced (§2, item 7). Revision 5's documents are kept, either marked
superseded in place or copied to `superseded/`.

New evidence: `tests/test_ai_eval_e2e.py` (22 tests) runs fixture filings in SEC formats through
the builder, gold, freeze, loader, each provider's request and response shape (stubbed transport),
the spending ledger and the scorer. Costs as implemented: `scripts/p6_ai_costs_rev51.py`, output
`results/p6_ai_costs_rev51.json` (no API calls). Revision 5's cost script and output are unchanged.

## 1. What "ready" now means, and what it still does not

Ready means: every step from building the data to the decision table runs on fixture data with the
real file layouts, and every provider path runs against a stub that returns that provider's
documented response shape. It does **not** mean that a real provider has accepted a request, that
the builders have read a live SEC page (SEC hosts are not reachable from the cloud sessions), or
that token counts per document are measured. §4 lists these limits.

## 2. The ten gaps

| # | Gap in revision 5 | Confirmed by | Revision 5.1 | Test |
|---|---|---|---|---|
| 1 | X1 had no loader: `run.py x1` could score only the synthetic set | `run.py` called the synthetic generator whatever `--data` said | `src/pts/ai_eval/datasets.py` `load_x1` reads `documents.jsonl`, `gold.jsonl` and the freeze lock | `test_x1_end_to_end_with_each_provider` |
| 2 | X2 ignored `--data`; the regex adapter fell through to the mock; no script merged Brian's labels | Same code path; `RuleAdapter` returned the mock's answer for unknown items | `load_x2`; the rule baseline reads the real items; new `x2/make_gold.py` merges `labels.csv`, sets hard negatives, writes kappa from `relabel.csv` | `test_x2_rule_baseline_uses_the_real_items`, `test_x2_builder_anchor_split_and_gold`, `test_x2_heldout_label_is_required` |
| 3 | Only an Anthropic adapter, though the plan ran OpenAI and Google models | `adapters.py` had one provider class | OpenAI Responses and Gemini generateContent adapters beside Anthropic, all on one replaceable transport | `test_x1_end_to_end_with_each_provider` (all three) |
| 4 | Batch was costed at half price but not built | No batch code | `AnthropicBatch`: submit, poll until ended, read the results file, settle each request; OpenAI and Google run without batch and are costed at full price | `test_x2_anthropic_batch_end_to_end` |
| 5 | The cap was per log file; a timeout released the reservation; a rerun opened the log with "w" and forgot spending | `budget.py` | One shared ledger with a monthly cap and a run cap; reserve, dispatch, then settle, release (4xx only) or keep the worst case (timeout, 5xx); a call already paid blocks a rerun unless `--retry-uncertain`; append only | `test_timeout_keeps_the_worst_case_and_blocks_a_silent_repeat`, `test_refused_request_is_refunded`, `test_ledger_month_and_run_caps`, `test_monthly_cap_spans_experiments` |
| 6 | The X1 builder's field names differed from the protocol's | Field lists compared | One field list in the protocol table, used by builder, gold, prompts and scorer | `test_x1_builder_selection_track_a_and_gold` |
| 7 | Gold and baseline were both XBRL, so "keep XBRL unless a model beats it by 2 points" could never be met | XBRL scored 1.0 against itself by construction | Rule withdrawn. XBRL stays for the fields it tags; model accuracy on those fields only answers whether a model could stand in where XBRL is missing (0.98 floor, on releases). Manual fields carry the decision. XBRL gold is used only where its value appears in the text sent, and Brian checks 15 values (`xbrl_audit`) | `test_x1_mock_and_xbrl_floor_on_real_layout`, `test_unverified_xbrl_field_is_left_out_of_decision_groups` |
| 8 | Cutting each filing to its first 72k characters dropped the financial statements | Fixture 10-Q with statements after 72k | The cut keeps a window around the statements and the guidance section | `test_select_text_keeps_the_statements` |
| 9 | The Track A check read only the first 20k characters | `is_track_a` | Reads the full text; a dropped company is replaced from a reserve list | `test_x1_builder_selection_track_a_and_gold` |
| 10 | With two documents a company, the protocol did not say which document each field is asked of | Protocol table | An "Asked of" column; results are reported by source and document kind | `test_x1_mock_and_xbrl_floor_on_real_layout` |

## 3. Gaps found while fixing

| Gap | Revision 5.1 | Test |
|---|---|---|
| X2's event anchor used calendar days, so a Friday filing's next-day return was a Monday return in some rows and not others | Anchored to trading sessions from the closes file; start date moved to 2025-01-01 | `test_x2_builder_anchor_split_and_gold` |
| X2's hard negatives were chosen by the builder, before labelling | Set by `make_gold.py` and counted only if Brian labels them 0 | `test_x2_builder_anchor_split_and_gold` |
| The freeze hashed the protocol and prompts but not the documents or rules; `verify` crashed when no lock existed | Hashes documents, gold, rules and scorer; `verify` refuses a missing lock | `test_freeze_notices_an_edited_document`, `test_paid_run_refuses_without_lock_cap_or_matching_provider` |
| Run-to-run agreement was in the decision rule but nothing measured it | `--repeat-share 0.2` reruns a fixed subset; agreement below 0.95 means not adopted | `test_x1_repeat_share_measures_run_to_run_agreement` |
| X6 refused every paid run, so its materials could not be made | Paid generation wired, with a check that the quiz writer and the summary writer are different providers, one regeneration for a failed summary, and a shortfall file | `test_x6_paid_generation_with_stubs` |
| Doc 06 §3 said the run logs the model name the API returns; no code did | Each settle line records the returned model and flags a different one | `test_a_routed_model_name_is_flagged_on_the_ledger` |

Also added: X1 `relabel.csv` (10 seeded documents, relabelled a week later; agreement written to
`gold_audit.json`) and per-source, per-document-kind summaries in the X1 result.

## 4. Costs, before and after

Revision 5 assumed batch prices and cached prompts at every provider. Only Anthropic batch is
built, and the X1 inputs grew because the statements window now keeps the statements.

| | Revision 5 | Revision 5.1 typical (upper) |
|---|---|---|
| X1 | $6.58 | $10.98 ($15.84) |
| X2 | $3.20 | $2.69 ($4.61), four scheduled models; Gemini Flash optional $2.68 ($6.62) |
| X6 | $0.29 | $0.75 ($0.95) |
| Tokens, scheduled | $16.21 | $14.41 ($21.40) |
| Cash | $19.70 over 3 months | about $19.2 typical, $24.30 at the upper bound, over 4 months |
| Largest month | $7.46 | $9.30 at the upper bound (Google month) |

Revision 5's token total included a 1.5x margin and repeat runs; revision 5.1 states typical and
upper bounds instead (upper: every answer at its output cap). The two totals are not on the same
basis, so the change in total is not a saving. The direction of revision 5's AI conclusion does not
change: the experiments cost a few dollars a month, and Brian's time (about 13.5 to 15.5 hours) is
the larger cost.

## 5. Decision rules that changed, with reasons

1. **X1, XBRL fields:** "keep XBRL unless a model beats it by 2 points" is withdrawn, because XBRL
   was the gold and the rule could never be met. Replaced by: XBRL stays for tagged fields; model
   accuracy there only answers the stand-in question (lower 90% bound at least 0.98, on releases).
2. **X1, unverified XBRL values:** left out of every decision group, because a value not found in
   the text sent cannot be extracted from it.
3. **X1 and X2, run-to-run agreement:** below 0.95 on the repeat subset means the tier is not
   adopted. Revision 5 stated the rule but nothing measured it.
4. **X2, hard negatives:** counted only when Brian labels them 0, because the builder cannot know
   the label.

No other threshold changed. X2's and X6's decision rules are as in revision 5.

## 6. Remaining limits

- No provider has been called for real. A first refused request is refunded on the ledger and the
  adapter is fixed before going on.
- The builders have not read a live SEC page; the first build on Brian's computer may need fixes.
- Tokens per document are estimates until the first run; the ledger records real counts.
- OpenAI's $5 minimum prepayment is assumed.
- Five model names in the plan (gpt-6.2-sol, gpt-6.3-astra, gemini-4-hydrogen, gemini-4-carbon,
  claude-fable-5-2) have no checked price entry and cannot run; the run stops at once on a model without one.
