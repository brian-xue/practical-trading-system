# Execution checklist, revision 5 (X1, X2, X6 and the E6/E7 decisions)

> Superseded 2026-12-30 by `EXECUTION_CHECKLIST_REV5_1.md`. Kept as written; its costs assumed
> batch prices at every provider and its "ready to run" was wrong (see `CORRECTIONS_2026-12-29_REV5_1.md`).

2026-12-29. Nothing on this list has been started. Every item marked **Approval** waits for
Brian's explicit yes; a yes to one item covers that item only. The $10 a month figure is a
proposal, not spending approval.

## 1. Prerequisites (Brian's computer)

| Item | Who | Notes |
|---|---|---|
| `git switch research/phase6-7-selection-options && git pull` | Brian | Packages live in `experiments/ai/` |
| `SEC_USER_AGENT` set in his own shell (name and contact, as SEC requires) | Brian | Never committed; SEC hosts are not reachable from the cloud sessions |
| Free dry runs pass (commands in `experiments/ai/README.md`) | Brian, 10 minutes | No key, no cost |
| Provider accounts with a $5 prepayment each (Anthropic; OpenAI only for month 3; Google AI Studio with billing) | Brian, **Approval** | Keys go in his own shell only, never in chat or the repo |
| `PTS_AI_EVAL_ALLOW_PAID=1`, `--live` and `--cap-usd` on each paid run | Brian | All three are required; the run refuses otherwise |
| `freeze.py` lock verified before each paid run | Brian | Seals prompts, scorer and gold labels |

## 2. Expected API cost (list prices checked 2026-12-29, batch, 1.5x margin)

| Month | Work | Token cost | Cash paid |
|---|---|---|---|
| M1 | X1 on Haiku, Gemini Flash-Lite, Gemini Flash, Sonnet | $5.20 | $7.46 |
| M2 | X2 on the same four models | $4.67 | $7.24 |
| M3 | X1 Opus reference and OpenAI models; X2 on gpt-6-luna; X6 summaries and quiz | $6.34 | $5.00 |
| Total | | $16.21 | $19.70 |

Without batch pricing the experiments cost about $20 in tokens. Cash exceeds tokens in M1-M2
because of the $5 prepayments; the leftover credit is used in M3. A Gemini free-tier variant
lowers total cash to about $16 (largest month $5.50) but free-tier inputs may be used by Google
for training, so it is not the default. Recurring use after the experiments ($3.43-$5.73 a month
for a routed stack) is a separate decision and is not proposed until X1 and X2 report.

## 3. Brian's time

| Experiment | Hours | Main work |
|---|---|---|
| X1 extraction | 2.5-3.5 | Run the builder, label manual fields on about 48 filings, relabel 10 |
| X2 news triage | 3-4 | Label about 700 items (most take seconds), relabel about 100 |
| X6 reading study | about 7.5 (lite 5.5) | 16 documents in 4 sessions on separate days, check the quiz key, grade |
| Total | about 13-15 | Spread over about three months |

## 4. What each result would decide (fixed before any run; full text in each `PROTOCOL.md`)

- **X1, per field kind:** keep XBRL wherever it covers a field unless a model beats it by 2 points
  at the lower 90% bound. Otherwise use the cheapest tier whose lower 90% accuracy bound is at
  least 0.98 (numbers, periods) or 0.90 (guidance, qualitative), whose upper 90% hallucination
  bound is at most 2%, and which is within 2 points of the flagship. No tier passing means no
  model for that field kind.
- **X2:** add the cheapest model that catches at least 3 critical events the rules miss (and at
  least 25% of them) at no more than 5 extra flags per 100 items; escalate only for 2 more events;
  drop the model if the best one adds fewer than 2 events or needs more than 10 flags per 100.
- **X6:** use summaries if reading time falls at least 20% with quiz accuracy and risks found no
  more than 1 lower on average; do not use them if either falls by 2 or more; otherwise
  inconclusive.

## 5. Decisions that need Brian

1. **Approval:** start X1 (then X2, then X6) under the schedule above, with a cap per run.
2. **Approval:** open the provider accounts and pay the $5 prepayments.
3. E6-1 length: 36 cards as a learning record (default) or 72 cards for a real test; decide
   before card 13 (doc 14).
4. E6-1 loss: scaled absolute (default) or squared; decide before the first card.
5. Whether to start E6-1, E6-2 and E7-1 at all (unchanged from revision 4); E7-2 stays optional.
6. ThetaData Free and Alpaca account tests from his computer (do the free tier's quote fields and
   historical option quotes exist), before E7-1 relies on either.

## 6. Known gaps before execution

- X6 paid summary and quiz generation is not wired to a live adapter yet; only `--mock` works.
  This is small and will be added once X6 is approved.
- Dataset builders have been tested on synthetic data only, because SEC hosts are not reachable
  from the cloud sessions; the first real build on Brian's computer may need fixes.
- Prices and model names change; rerun `scripts/p6_ai_costs_rev5.py` with checked prices
  before the first paid call.
