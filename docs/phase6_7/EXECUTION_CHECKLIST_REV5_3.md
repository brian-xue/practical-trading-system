# Execution checklist, revision 5.3 (X1, X2, X6 and the E6/E7 decisions)

2026-12-30. Supersedes `EXECUTION_CHECKLIST_REV5_2.md`, which is kept in this folder. Nothing on this
list has been started and no paid API call has been made. Every item marked **Approval** waits for
Brian's explicit yes; a yes to one item covers that item only. The $10 a month figure is a proposal,
not spending approval.

## 1. What changed since revision 5.2

A check of revision 5.2 (dc47294) before the X1 lock found four gaps. All are fixed, with tests that
fail on dc47294 and pass now (`tests/test_ai_eval_rev53.py`). Details and before-and-after evidence:
`CORRECTIONS_2026-12-30_REV5_3.md`.

1. **Answers cut off by the output cap would have scored as model failures.** Haiku 5.5, Sonnet 5.6
   and Opus 5.6 think by default, and on all three providers the output cap covers thinking. X1's
   cap was 1,500 tokens for a 10-field answer of about 800 to 900. A cut-off answer scored every
   field as a schema failure, which read as `fails`; a rerun replayed it, and the summary never
   said why.
   - Caps are now X1 4,000, X2 1,000, X6 summary 3,000 and X6 quiz 6,000.
   - A cut-off answer is recorded with its stop value, scored `truncated`, left out of every rate and
     listed in the summary. A group with any cut-off answer gets `incomplete`, never a verdict.
   - `--resend-truncated N` resends only the cut-off items, at twice the cap, at most twice each,
     and sends nothing if more than N qualify.
   - Costs restated for the larger caps and the resend reserve: five months instead of four.
2. **"fails" meant two different things.** `x1/PROTOCOL.md` said a tier fails when the point
   estimate is on the wrong side of the floor; the code needed the whole interval on the wrong side
   (45 of 48 against 0.98 read `not_shown`). The code now follows the protocol. This checklist uses
   the same rule (section 6). No floor or ceiling changed.
3. **guidance_revision could never pass on X1.** Its 2% hallucination ceiling needs 149 releases
   with no guidance and its 0.90 floor needs 29 releases that state guidance, out of about 40. It
   is now marked screening only, like numbers and periods, and the summary says what each field kind
   can decide at the size it has. The ceiling is not loosened.
4. **The decision is stated with what a yes commits Brian to** (section 7), and month 1 to 4
   verdicts are provisional until the month 5 Opus reference.

## 2. Order of work and prerequisites (Brian's Mac, all free)

SEC pages are not reachable from the cloud sessions, so the builders and the labelling run on
Brian's Mac.

| Step | Who | Time | Notes |
|---|---|---|---|
| `git switch research/phase6-7-selection-options && git pull` | Brian | | Packages live in `experiments/ai/` |
| `SEC_USER_AGENT` set in his own shell (name and contact, as SEC requires) | Brian | | Never committed |
| Free dry runs on synthetic data (commands in `experiments/ai/README.md`) | Brian | 10 min | No key, no cost |
| X1: `build_dataset.py`, then fill `labels.csv` (about 88 documents, 2 fields each) and `xbrl_audit.csv` (15 values), then `make_gold.py` until it reports no problems | Brian | about 3 h | The `ask` column gives the unit and period format; range guidance goes in at the midpoint |
| X1: Brian's choice on the floors (section 7, decision 2), written into `x1/PROTOCOL.md` if he picks (b) | Brian | 5 min | Before the lock, never after results |
| X1: `freeze.py --exp x1`, then `run.py --adapter regex` and `--adapter mock-noisy` on the real data | Brian | 10 min | Free; checks the whole chain before money is spent |
| X2 (before month 3): closes file `session,symbol,close` for SPY and the 48 companies, `build_dataset.py`, `label.py` (held-out items first), `label.py --cause`, `make_gold.py`, `freeze.py --exp x2`, regex dry run | Brian | 3-4 h | Never open `items.jsonl` while labelling: it shows the rule's flag and the source |
| X6 (before month 3): `design.py`, `build_materials.py`, `make_summaries_and_quiz.py --mock` | Brian | 15 min | Real materials need the month 3 and month 5 approvals |
| One provider account per month with its prepayment (Anthropic $5; OpenAI $5 assumed; Google bills in arrears) | Brian, **Approval** | | Keys go in his own shell only (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`), never in chat or the repo |
| `PTS_AI_EVAL_ALLOW_PAID=1`, `--live`, `--month-cap-usd` (and `--cap-usd`) on each paid run | Brian | | The run refuses otherwise |
| A one-item smoke run per provider, with a cap of a few cents, before its full run | Brian, part of that month's approval | | A refused first call (4xx) is refunded on the ledger and the adapter is fixed before going on |

If a batch run stops before it is collected, run the same command again; it finds the open batch
and charges nothing new. `--retry-uncertain` is not for this.

If a run's summary lists cut-off answers (`truncated_items`), resend only those with the same
command without `--batch`, plus `--resend-truncated 5` for X1 or `--resend-truncated 10` for X2.
The resend is at standard price, inside the month's cap. If more items are cut off than that, the
command sends nothing: the cap itself needs a decision.

## 3. Which models can run, and what each run costs

Seven models, three providers. Batch (half price) is built for Anthropic only. None has been called
for real. Per-run costs from `scripts/p6_ai_costs_rev53.py` (output
`docs/phase6_7/results/p6_ai_costs_rev53.json`). "Typical" counts the answer plus thinking at low
effort, an assumption; "upper" is every call at its whole cap plus the resend reserve.

| Model | X1 typical (upper) | X2 typical (upper) | X6 |
|---|---|---|---|
| claude-haiku-5-5 (batch) | $0.12 ($0.21) | $0.13 ($0.25) | |
| gpt-6-luna | $0.23 ($0.39) | $0.27 ($0.49) | |
| gemini-3.5-flash-lite | $0.88 ($1.62) | $1.08 ($2.18) | |
| gemini-3.8-flash | $3.51 ($5.77) | optional, unscheduled | |
| claude-sonnet-5-6 (batch) | $2.34 ($4.14) | $2.66 ($5.00) | summaries $0.23 ($0.36) |
| gpt-6.1-terra | $2.34 ($3.85) | | quiz $0.72 ($1.20) |
| claude-opus-5-6 (batch, reference, once) | $3.88 ($7.07) | | |

An Anthropic batch reserves all its requests at once at their caps, so the caps must leave room for
it: Sonnet X1 $4.99 (so `--cap-usd 5` at least), Sonnet X2 $6.02, Opus X1 $8.27. A $10 month cap
covers each.

## 4. Schedule within $10 a month (a proposal, not spending approval)

From `scripts/p6_ai_costs_rev53.py`. Every month stays at or under $10 at the upper bound, cash
included.

| Month | Work | Typical | Upper | Cash at upper |
|---|---|---|---|---|
| M1 | Anthropic: X1 Haiku and Sonnet only | $2.46 | $4.34 | $5.00 |
| M2 | Google: X1 Flash-Lite and Flash | $4.39 | $7.39 | $7.39 |
| M3 | OpenAI: X1 and X2 gpt-6-luna, X1 gpt-6.1-terra, X6 quiz; X2 Haiku from Anthropic credit | $3.69 | $6.16 | $10.00 |
| M4 | X2 Sonnet (Anthropic) and X2 Flash-Lite (Google) | $3.74 | $7.18 | $7.18 |
| M5 | X1 Opus reference, X6 summaries | $4.11 | $7.42 | $10.00 |
| Total | | $18.39 | $32.49 | $39.57 |

Revision 5.2 had $14.42 typical, $21.39 upper and $24.30 cash over four months. The increase comes
from counting thinking in the typical output, the larger caps in the upper bound and the resend
reserve; months 3 and 4 of revision 5.2 no longer fit $10 at the upper bound, so the work spreads
over five months. The ledger records real token counts on the first run, and the later months can
be re-priced from them.

## 5. Brian's time

| Experiment | Hours | Main work |
|---|---|---|
| X1 extraction | 3-4, on his Mac | Builder, 2 manual fields on about 88 documents, 15 XBRL checks, relabel 10 documents a week later |
| X2 news triage | 3-4 | Closes file, builder, about 700 items in `label.py` (most take seconds), the cause pass on the anchor items, relabel about 100 two weeks later |
| X6 reading study | about 7.5 (lite 5.5) | 16 documents in 4 sessions on separate days after month 5, check the quiz key, grade about 176 rows on the blind sheet |
| Total | about 13.5-15.5 | Spread over about five months |

## 6. What each result would decide (fixed before any run; full text in each `PROTOCOL.md`)

- **One rule for every floor and ceiling (X1 and X2):** a tier `fails` when the point estimate is
  on the wrong side; it `meets` when the conservative bound (the more cautious of the 90% cluster
  bootstrap and the exact one-sided 95% bound) clears it; otherwise it is `not_shown`. Only `meets`
  passes. A group with any cut-off answer is `incomplete` until those answers are resent.
- **X1, per field kind:** XBRL stays for the fields it tags. Floors are unchanged: 0.98 for numbers
  and periods, 0.90 for guidance and qualitative fields, an upper hallucination bound of 2%, within
  2 points of the flagship, and run-to-run agreement of at least 0.95.
  - Numbers and periods: screening only. A 0.98 floor needs 149 companies with no error; X1 has
    about 48. A tier can be dropped, not adopted.
  - guidance_revision: screening only. The 2% ceiling needs 149 releases without guidance and the
    0.90 floor 29 with it; X1 has about 40 releases in all. A tier can be dropped, not adopted.
  - Qualitative (going concern, always stated): can pass on X1 alone with 29 or more companies.
  - Adopting a tier for a screening-only field needs a later confirmation set (about 150
    companies), with its own approval and cost.
  - Every month 1 to 4 result is provisional until the month 5 Opus reference, because "within 2
    points of the flagship" needs it. A `fails` stands; nothing is adopted before month 5.
- **X2:** add the cheapest model that catches at least 3 critical events the rules miss (and at
  least 25% of them) at no more than 5 extra flags per 100 items; escalate only for 2 more events;
  drop the model if the best one adds fewer than 2 events or needs more than 10 flags per 100.
  Unchanged.
- **X6:** use summaries if reading time falls at least 20% with quiz accuracy and risks found no
  more than 1 lower on average; do not use them if either falls by 2 or more; otherwise
  inconclusive. Unchanged.

## 7. Decisions that need Brian

1. **Approval: prepare X1 month 1.** A yes commits Brian to three steps, in order, each of which he
   can stop at:
   - the free build and his X1 labelling on his Mac, about 3 hours;
   - the lock (`freeze.py`), after he picks how to treat the floors (decision 2);
   - the paid month 1 run (Anthropic, Haiku and Sonnet, about $2.46 typical, $4.34 upper, $5
     prepayment), with his own API key in his shell and a monthly cap and run caps he sets.
   Month 1's results are provisional: they can drop a tier but not adopt one until the month 5 Opus
   reference. Each later month is its own approval.
2. **Before the X1 lock:** how to treat the floors that about 48 companies cannot show.
   - (a) Keep the floors and treat X1 as screening for numbers, periods and guidance_revision;
     adopting a tier for those would need a later confirmation set of about 150 companies, with its
     own approval (default).
   - (b) Set floors that 48 companies can show, which accepts a larger error rate (for example 0.90
     for numbers; a hallucination ceiling of about 6% with none in 48).
   Either choice is made before `freeze.py`, not after seeing results.
3. **Approval:** which provider accounts to open, and whether a Claude plan's API credit should pay
   for the Anthropic months.
4. Whether the optional X2 Gemini Flash run gets a month of its own.
5. E6-1 length: 36 cards as a learning record (default) or 72 cards for a real test; decide
   before card 13 (doc 14).
6. E6-1 loss: scaled absolute (default) or squared; decide before the first card.
7. Whether to start E6-1, E6-2 and E7-1 at all (unchanged); E7-2 stays optional.
8. ThetaData Free and Alpaca account tests from his computer, before E7-1 relies on either.

## 8. Known limits

- The builders were tested on fixture filings in the SEC formats, not on live SEC pages; the first
  real build may need fixes.
- The provider request shapes, including batch polling and collection and the cut-off stop values,
  come from each provider's documentation and are tested against stubs only.
- The new caps are sized from an estimated answer length (about 800 to 900 tokens for X1) and an
  assumed thinking length at low effort; the first run's ledger gives the real figures. A cut-off
  rate above the resend limit stops the resend and is the owner's decision.
- Cut-off repeat items (`#r2`) are not resent; they are left out of run-to-run agreement.
- The "sensible model" in the tests is a small regular-expression reader over fixture filings; it
  shows that a correct answer is scored correct through the whole chain, not how a real model will
  do.
- The blind sheets remove written cues; Brian read the X6 documents himself and labels X2 items he
  may have seen in the news, so memory can still hint.
- OpenAI's $5 minimum prepayment is assumed, not confirmed.
- Prices and model names change; rerun the cost script with checked prices before the first paid
  call. The ledger flags an API that answers with a different model name.
