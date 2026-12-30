# Execution checklist, revision 5.1 (X1, X2, X6 and the E6/E7 decisions)

2026-12-30. Supersedes `EXECUTION_CHECKLIST_REV5.md`, which is kept. Nothing on this list has been
started and no paid API call has been made. Every item marked **Approval** waits for Brian's
explicit yes; a yes to one item covers that item only. The $10 a month figure is a proposal, not
spending approval.

## 1. What changed since revision 5

Revision 5 called X1 and X2 ready to run. They were not: X1 had no loader for real data, X2's
`--data` was ignored, only an Anthropic adapter existed, batch was costed but not built, the cap
was per log file and a crash could forget money already spent, and X6 refused every paid run. All
of that is now built and tested end to end against stubbed providers (`tests/test_ai_eval_e2e.py`),
and costs are restated as implemented. Details: `CORRECTIONS_2026-12-29_REV5_1.md`.

## 2. Prerequisites (Brian's computer)

| Item | Who | Notes |
|---|---|---|
| `git switch research/phase6-7-selection-options && git pull` | Brian | Packages live in `experiments/ai/` |
| `SEC_USER_AGENT` set in his own shell (name and contact, as SEC requires) | Brian | Never committed; SEC hosts are not reachable from the cloud sessions |
| Free dry runs pass (commands in `experiments/ai/README.md`) | Brian, 10 minutes | No key, no cost |
| A daily closes file for SPY and the X1 companies, columns `session,symbol,close` | Brian | X2 only; from his own data or a free source |
| One provider account per month, with its prepayment (Anthropic $5; OpenAI $5 assumed; Google bills in arrears) | Brian, **Approval** | Keys go in his own shell only (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`), never in chat or the repo |
| `PTS_AI_EVAL_ALLOW_PAID=1`, `--live` and `--month-cap-usd` on each paid run | Brian | The run refuses otherwise; `--cap-usd` sets a per-run cap as well |
| `freeze.py` lock verified before each paid run | Brian | Seals protocol, prompts, rules, scorer, documents and gold |

## 3. Which models can run, and what each run costs

Seven models, three providers. Batch (half price) is built for Anthropic only. None has been
called for real; a first call refused by the provider is refunded on the ledger and the adapter is
fixed before going on. Costs from `scripts/p6_ai_costs_rev51.py`; "upper" is every answer at its
output cap.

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

| Month | Work | Typical | Upper | Cash at upper |
|---|---|---|---|---|
| M1 | Anthropic: X1 Haiku and Sonnet, X2 Haiku | $2.12 | $2.46 | $5.00 |
| M2 | Google: X1 Flash-Lite, then X1 Flash; X2 Flash-Lite | $4.23 | $9.30 | $9.30 |
| M3 | OpenAI: X1 and X2 gpt-6-luna, X1 gpt-6.1-terra, X6 quiz; X2 Sonnet from Anthropic credit | $4.65 | $5.71 | $5.00 |
| M4 | X1 Opus reference, X6 summaries | $3.41 | $3.93 | $5.00 |
| Total | | $14.41 | $21.40 | $24.30 |

Typical cash is about $19.2. Revision 5 said $19.70 cash over three months, but on batch prices it
could not get. M1 can start before M2's data exists, because X1 needs only SEC filings.

## 5. Brian's time

| Experiment | Hours | Main work |
|---|---|---|
| X1 extraction | 3-4 | Run the builder, label 2 manual fields on about 88 documents, check 15 XBRL values, relabel 10 documents a week later |
| X2 news triage | 3-4 | Provide closes, run the builder, label about 700 items (most take seconds), relabel about 100 two weeks later |
| X6 reading study | about 7.5 (lite 5.5) | 16 documents in 4 sessions on separate days, check the quiz key, grade |
| Total | about 13.5-15.5 | Spread over about four months |

## 6. What each result would decide (fixed before any run; full text in each `PROTOCOL.md`)

- **X1, per field kind:** XBRL stays for the fields it tags. For manual and release fields, use the
  cheapest tier whose lower 90% accuracy bound is at least 0.98 (numbers, periods) or 0.90
  (guidance, qualitative), whose upper 90% hallucination bound is at most 2%, which is within
  2 points of the flagship, and whose run-to-run agreement is at least 0.95. No tier passing means
  no model for that field kind. (Revision 5's "beat XBRL by 2 points" is withdrawn: XBRL is the
  gold for those fields, so the rule could never be met.)
- **X2:** add the cheapest model that catches at least 3 critical events the rules miss (and at
  least 25% of them) at no more than 5 extra flags per 100 items; escalate only for 2 more events;
  drop the model if the best one adds fewer than 2 events or needs more than 10 flags per 100.
  Unchanged.
- **X6:** use summaries if reading time falls at least 20% with quiz accuracy and risks found no
  more than 1 lower on average; do not use them if either falls by 2 or more; otherwise
  inconclusive. Unchanged.

## 7. Decisions that need Brian

1. **Approval:** start X1 month 1 (Anthropic, about $2.1 typical, $5 prepayment), with a monthly
   cap and a cap per run. Each later month is its own approval.
2. **Approval:** which provider accounts to open, and whether a Claude plan's API credit should pay
   for the Anthropic months.
3. Whether the optional X2 Gemini Flash run gets a month of its own (up to $6.6).
4. E6-1 length: 36 cards as a learning record (default) or 72 cards for a real test; decide
   before card 13 (doc 14).
5. E6-1 loss: scaled absolute (default) or squared; decide before the first card.
6. Whether to start E6-1, E6-2 and E7-1 at all (unchanged from revision 5); E7-2 stays optional.
7. ThetaData Free and Alpaca account tests from his computer, before E7-1 relies on either.

## 8. Known limits

- The builders were tested on fixture filings in the SEC formats, not on live SEC pages, because
  SEC hosts are not reachable from the cloud sessions; the first real build on Brian's computer may
  need fixes.
- The provider request shapes come from each provider's documentation and are tested against
  stubs only.
- Token counts per document are estimates; the ledger records real counts on the first run.
- OpenAI's $5 minimum prepayment is assumed, not confirmed.
- Prices and model names change; rerun `scripts/p6_ai_costs_rev51.py` with checked prices before
  the first paid call. The ledger flags an API that answers with a different model name.
