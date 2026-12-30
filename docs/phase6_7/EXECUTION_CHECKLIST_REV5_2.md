# Execution checklist, revision 5.2 (X1, X2, X6 and the E6/E7 decisions)

**Superseded by `EXECUTION_CHECKLIST_REV5_3.md` (2026-12-30).** Its caps left no room for the models' thinking, so its costs and its four-month schedule no longer hold. Kept unchanged below for the record.

2026-12-30. Supersedes `EXECUTION_CHECKLIST_REV5_1.md`, which is kept in this folder. Nothing on this
list has been started and no paid API call has been made. Every item marked **Approval** waits for
Brian's explicit yes; a yes to one item covers that item only. The $10 a month figure is a proposal,
not spending approval.

## 1. What changed since revision 5.1

A review walked through the owner's steps by hand, from the builder to the decision, and found that
revision 5.1 could still fail Brian in seven places. A model that answers sensibly, rather than one
that copies the gold, would have passed or failed for the wrong reasons, and some failures would
have come only after a paid batch. All seven are fixed, with tests that fail on the revision 5.1
commit (a267cb4) and pass now; the same walk through X6 found four more of the same kind, also fixed.
Details and before-and-after evidence: `CORRECTIONS_2026-12-30_REV5_2.md`.

1. X1's pass rule could be met with almost no evidence (a bootstrap of a perfect sample gives
   [1, 1] at any size). Intervals now use the exact bound as well, and about 48 companies cannot
   show a 0.98 floor at all, so X1 is a screening stage for those fields.
2. An interrupted Anthropic batch could not be collected without paying twice. Now the same command
   collects it.
3. going_concern_language scored about 0% on healthy companies. A correct "no" now counts.
4. A blank or unknown unit in `labels.csv` crashed scoring after the batch was paid for. Now
   `make_gold.py` refuses it before anything is written.
5. No period format or range rule was given to the labeller or the model. Both are now in the
   sheet and the prompt.
6. X2 labelling meant opening the file that shows the rule's flag and the source. `label.py` now
   shows the text only.
7. Month 1 included X2, which cannot run before its labels exist. Month 1 is now X1 only.

## 2. Order of work and prerequisites (Brian's computer, all free)

| Step | Who | Time | Notes |
|---|---|---|---|
| `git switch research/phase6-7-selection-options && git pull` | Brian | | Packages live in `experiments/ai/` |
| `SEC_USER_AGENT` set in his own shell (name and contact, as SEC requires) | Brian | | Never committed; SEC hosts are not reachable from the cloud sessions |
| Free dry runs on synthetic data (commands in `experiments/ai/README.md`) | Brian | 10 min | No key, no cost |
| X1: `build_dataset.py`, then fill `labels.csv` (about 88 documents, 2 fields each) and `xbrl_audit.csv` (15 values), then `make_gold.py` until it reports no problems | Brian | 3 h | The `ask` column gives the unit and period format; range guidance goes in at the midpoint |
| X1: `freeze.py --exp x1`, then `run.py --adapter regex` and `--adapter mock-noisy` on the real data | Brian | 10 min | Free; checks the whole chain before money is spent |
| X2 (before its month): closes file `session,symbol,close` for SPY and the 48 companies, `build_dataset.py`, `label.py` (held-out items first), `label.py --cause`, `make_gold.py`, `freeze.py --exp x2`, regex dry run | Brian | 3-4 h | Never open `items.jsonl` while labelling: it shows the rule's flag and the source |
| X6 (before month 3): `design.py`, `build_materials.py`, `make_summaries_and_quiz.py --mock` | Brian | 15 min | Real materials need the month 3 and 4 approvals |
| One provider account per month with its prepayment (Anthropic $5; OpenAI $5 assumed; Google bills in arrears) | Brian, **Approval** | | Keys go in his own shell only (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`), never in chat or the repo |
| `PTS_AI_EVAL_ALLOW_PAID=1`, `--live`, `--month-cap-usd` (and `--cap-usd`) on each paid run | Brian | | The run refuses otherwise |
| A one-item smoke run per provider, with a cap of a few cents, before its full run | Brian, part of that month's approval | | A refused first call (4xx) is refunded on the ledger and the adapter is fixed before going on |

If a batch run stops before it is collected, run the same command again; it finds the open batch
and charges nothing new. `--retry-uncertain` is not for this.

## 3. Which models can run, and what each run costs

Seven models, three providers. Batch (half price) is built for Anthropic only. None has been called
for real. Per-run costs from `scripts/p6_ai_costs_rev51.py`, unchanged; "upper" is every answer at
its output cap.

| Model | X1 typical (upper) | X2 typical (upper) | X6 |
|---|---|---|---|
| claude-haiku-5-5 (batch) | $0.10 ($0.11) | $0.09 ($0.12) | |
| gpt-6-luna | $0.19 ($0.22) | $0.18 ($0.23) | |
| gemini-3.5-flash-lite | $0.68 ($1.62) | $0.64 ($1.95) | |
| gemini-3.8-flash | $2.91 ($5.73) | optional: $2.68 ($6.62) | |
| claude-sonnet-5-6 (batch) | $1.94 ($2.23) | $1.79 ($2.31) | summaries $0.19 ($0.24) |
| gpt-6.1-terra | $1.94 ($2.23) | | quiz $0.56 ($0.72) |
| claude-opus-5-6 (batch, reference, once) | $3.22 ($3.70) | | |

An Anthropic batch reserves all its requests at once, so a month cap must leave room for it:
Sonnet X1 $3.66, Sonnet X2 $3.57, Opus X1 $6.07.

## 4. Schedule within $10 a month (a proposal, not spending approval)

From `scripts/p6_ai_costs_rev52.py` (output `docs/phase6_7/results/p6_ai_costs_rev52.json`).

| Month | Work | Typical | Upper | Cash at upper |
|---|---|---|---|---|
| M1 | Anthropic: X1 Haiku and Sonnet only | $2.04 | $2.34 | $5.00 |
| M2 | Google: X1 Flash-Lite and Flash; X2 Flash-Lite once the X2 labels are sealed | $4.23 | $9.30 | $9.30 |
| M3 | OpenAI: X1 and X2 gpt-6-luna, X1 gpt-6.1-terra, X6 quiz; X2 Haiku and Sonnet from Anthropic credit | $4.74 | $5.82 | $5.00 |
| M4 | X1 Opus reference, X6 summaries | $3.41 | $3.93 | $5.00 |
| Total | | $14.42 | $21.39 | $24.30 |

Revision 5.1 had $2.12 typical for M1 because it included X2 Haiku, which needs the X2 labels; the
X2 Haiku run moved to M3. The four-month totals are the same within a cent.

## 5. Brian's time

| Experiment | Hours | Main work |
|---|---|---|
| X1 extraction | 3-4 | Builder, 2 manual fields on about 88 documents, 15 XBRL checks, relabel 10 documents a week later |
| X2 news triage | 3-4 | Closes file, builder, about 700 items in `label.py` (most take seconds), the cause pass on the anchor items, relabel about 100 two weeks later |
| X6 reading study | about 7.5 (lite 5.5) | 16 documents in 4 sessions on separate days, check the quiz key, grade about 176 rows on the blind sheet |
| Total | about 13.5-15.5 | Spread over about four months |

## 6. What each result would decide (fixed before any run; full text in each `PROTOCOL.md`)

- **X1, per field kind:** XBRL stays for the fields it tags. For manual and release fields, a tier
  passes a floor only when the conservative lower bound clears it (`meets`). Floors are unchanged:
  0.98 for numbers and periods, 0.90 for guidance and qualitative fields, an upper hallucination
  bound of 2%, within 2 points of the flagship, and run-to-run agreement of at least 0.95.
  - About 48 periodic and 40 release companies can show a 0.90 floor (at most 1 error in 48, none in
    40) but never a 0.98 floor or the 2% ceiling: those need about 149 companies with no error.
  - So for numbers, periods and hallucination, X1 screens: a tier that `fails` is dropped; a tier
    that reaches `not_shown` is a candidate, not adopted.
- **X2:** add the cheapest model that catches at least 3 critical events the rules miss (and at
  least 25% of them) at no more than 5 extra flags per 100 items; escalate only for 2 more events;
  drop the model if the best one adds fewer than 2 events or needs more than 10 flags per 100.
  Unchanged.
- **X6:** use summaries if reading time falls at least 20% with quiz accuracy and risks found no
  more than 1 lower on average; do not use them if either falls by 2 or more; otherwise
  inconclusive. Unchanged.

## 7. Decisions that need Brian

1. **Approval:** start X1 month 1 (Anthropic, Haiku and Sonnet, about $2.04 typical, $2.34 upper,
   $5 prepayment), with a monthly cap and a cap per run. This comes after the free build, his X1
   labelling, `make_gold.py`, `freeze.py` and the dry runs. Each later month is its own approval.
2. **Before the X1 lock:** how to treat the 0.98 floors that 48 companies cannot show.
   - (a) Keep the floors and treat X1 as screening; adopting a tier for numbers and periods would
     need a later confirmation set of about 150 companies, with its own approval (default).
   - (b) Set floors that 48 companies can show, which accepts a larger error rate.
   Either choice is made before `freeze.py`, not after seeing results.
3. **Approval:** which provider accounts to open, and whether a Claude plan's API credit should pay
   for the Anthropic months.
4. Whether the optional X2 Gemini Flash run gets a month of its own (up to $6.6).
5. E6-1 length: 36 cards as a learning record (default) or 72 cards for a real test; decide
   before card 13 (doc 14).
6. E6-1 loss: scaled absolute (default) or squared; decide before the first card.
7. Whether to start E6-1, E6-2 and E7-1 at all (unchanged); E7-2 stays optional.
8. ThetaData Free and Alpaca account tests from his computer, before E7-1 relies on either.

## 8. Known limits

- The builders were tested on fixture filings in the SEC formats, not on live SEC pages, because SEC
  hosts are not reachable from the cloud sessions; the first real build may need fixes.
- The provider request shapes, including batch polling and collection, come from each provider's
  documentation and are tested against stubs only.
- The "sensible model" in the new tests is a small regular-expression reader over fixture filings;
  it shows that a correct answer is scored correct through the whole chain, not how a real model
  will do.
- The blind sheets remove written cues; Brian read the X6 documents himself and labels X2 items
  he may have seen in the news, so memory can still hint.
- Token counts per document are estimates; the ledger records real counts on the first run.
- OpenAI's $5 minimum prepayment is assumed, not confirmed.
- Prices and model names change; rerun the cost scripts with checked prices before the first paid
  call. The ledger flags an API that answers with a different model name.
