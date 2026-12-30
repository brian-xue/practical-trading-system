# AI experiments X1, X2, X6 (prepared, not run)

Phase 6/7 revision 5.2, 2026-12-30. These three experiments test whether a language model adds
measurable value to the research process before any agent system is built. Nothing here has made
a paid API call. Every paid run needs the owner's explicit approval, an API key that the owner
sets in their own shell, a sealed protocol and a monthly spending cap.

| Experiment | Question | Protocol | API cost, typical (upper) | Owner effort |
|---|---|---|---|---|
| X1 | Can a model extract numbers, periods, guidance and qualitative facts from filings, and which tier is cheapest at an acceptable error rate? | `x1/PROTOCOL.md` | about $11.0 ($15.8) for seven models | 3-4 h |
| X2 | Does a model catch critical events that 8-K item codes and keyword rules miss, at an acceptable false-positive rate? | `x2/PROTOCOL.md` | about $2.7 ($4.6) for four models; Gemini Flash optional, +$2.7 ($6.6) | 3-4 h |
| X6 | Does an AI summary save the owner reading time without losing comprehension, accuracy, risks noticed or forecast quality? | `x6/PROTOCOL.md` | about $0.75 ($0.95) | about 7.5 h (lite 5.5 h) |

Per-run costs come from `scripts/p6_ai_costs_rev51.py` (output
`docs/phase6_7/results/p6_ai_costs_rev51.json`) and the month-by-month schedule from
`scripts/p6_ai_costs_rev52.py` (output `docs/phase6_7/results/p6_ai_costs_rev52.json`), with the prices in `src/pts/ai_eval/prices.py`.
"Upper" assumes every answer runs to its output cap. They are estimates, not quotes; the ledger
records the actual cost of each call.

## Which models can run

Seven models, through three provider adapters that call each provider's REST API directly
(`src/pts/ai_eval/adapters.py`; no SDK dependency):

| Provider | Models | Batch (half price) | Key the owner sets |
|---|---|---|---|
| Anthropic | claude-haiku-5-5, claude-sonnet-5-6, claude-opus-5-6 | yes (`--batch`) | `ANTHROPIC_API_KEY` |
| OpenAI | gpt-6-luna, gpt-6.1-terra | no | `OPENAI_API_KEY` |
| Google | gemini-3.5-flash-lite, gemini-3.8-flash | no | `GEMINI_API_KEY` |

The request shapes follow each provider's documentation and are tested against stubbed responses
(`tests/test_ai_eval_e2e.py`); none has been sent to a real API yet. If a first real call is
refused (a 4xx), it is refunded in the ledger and the adapter is fixed before going on.

## Layout

- `common_edgar.py`: SEC EDGAR helpers shared by the builders (needs `SEC_USER_AGENT` set by the
  owner; SEC hosts are not reachable from the cloud sessions, so builders run on the owner's
  computer). `is_track_a` scans the whole text sent.
- `x1/build_dataset.py`, `x1/make_gold.py`, `x2/build_dataset.py`, `x2/make_gold.py`: datasets and
  gold from the owner's labels. `make_gold.py` checks every row (blank labels, units, periods,
  values) and writes nothing while a problem remains.
- `x2/label.py`: blind labelling. It shows one item's text at a time without the rule's flag or
  the source, saves each answer, and runs the "did this item cause the move" pass only after the
  severities are done.
- `freeze.py`: hashes the protocol, prompts, rules, scorer, documents and gold into
  `protocol.lock`; `run.py` refuses a paid run if the lock is missing or does not verify.
- `run.py`: runs X1 or X2 on `--synthetic` or `--data <dir>` with one adapter and scores it.
- `x6/`: design, materials, summaries and quiz, reading sessions (each answer saved as typed),
  a blind grading sheet (`grade.py`), scoring.
- Library code: `src/pts/ai_eval/` (prices, budget, schemas, adapters, datasets, scoring, synthetic
  data, runner, deterministic baselines). Tests: `tests/test_ai_eval.py` (units) and
  `tests/test_ai_eval_e2e.py` (fixture filings through gold, freeze, loader, stubbed providers,
  ledger and scoring, for X1, X2 and X6), and `tests/test_ai_eval_rev52.py` (the owner's steps
  by hand with a model that reads the documents rather than copying the gold, interrupted batches,
  label checks, blind labelling and grading).
- Outputs go to `runs/ai/...`, which git ignores. Raw filings and model outputs are not committed.

## Spending controls

- One ledger for all three experiments: `runs/ai/spend_ledger.jsonl`, or the path in
  `PTS_AI_LEDGER`. Before each call the worst case (all input uncached, output at the cap, thinking
  allowance for Google) is reserved and a pending line written. The call is refused if it could pass
  the run cap (`--cap-usd`) or this calendar month's cap (`--month-cap-usd`, UTC month).
- After the call the line is settled at the billed cost. A timeout or server error keeps the worst
  case counted, because the provider may have billed it; a refused request (4xx) is refunded.
- A call already settled or uncertain is never sent again silently: answers are recorded and
  replayed, and an uncertain call is resent only with `--retry-uncertain`.
- An Anthropic batch reserves the whole batch at once, so the caps must cover it (Sonnet X1 about
  $3.66, Opus X1 about $6.07). If a run stops before the batch is collected, the same command
  collects it on the next run and charges nothing new; the batch id is kept in
  `out/<exp>_<model>_batch.json`. Answers are written as each result is read; a result line that
  cannot be read goes to a side file and is charged as uncertain.
- A paid adapter runs only with `--live`, `PTS_AI_EVAL_ALLOW_PAID=1`, the provider's key, a
  verified `protocol.lock` and `--month-cap-usd`.

## Offline dry runs (free)

```
uv run python experiments/ai/run.py --exp x1 --synthetic --adapter mock-noisy
uv run python experiments/ai/run.py --exp x1 --synthetic --adapter regex
uv run python experiments/ai/run.py --exp x2 --synthetic --adapter mock-perfect
uv run python experiments/ai/x6/design.py --out runs/ai/x6/assignment.json
uv run python experiments/ai/x6/make_summaries_and_quiz.py --mock
```

On real data, after the builders and `make_gold.py`: `--data runs/ai/x1` (or `x2`) in place of
`--synthetic`, with `--adapter regex` or `--adapter mock-noisy`.

## A paid run, once approved

```
export PTS_AI_EVAL_ALLOW_PAID=1          # and the provider's key, in the owner's own shell
uv run python experiments/ai/freeze.py --exp x1 --data runs/ai/x1
uv run python experiments/ai/run.py --exp x1 --data runs/ai/x1 --adapter anthropic \
    --model claude-haiku-5-5 --batch --live --month-cap-usd 10 --cap-usd 1 --repeat-share 0.2
```

## Order of work once approved

Free work comes first: the builders, the owner's labelling, `make_gold.py`, `freeze.py` and the
regex and mock dry runs on the real data. The checklist is
`docs/phase6_7/EXECUTION_CHECKLIST_REV5_2.md`. The four-month schedule
(`scripts/p6_ai_costs_rev52.py`) keeps every month under $10 at the upper bound and one provider per
month where it can:

1. Month 1, Anthropic: X1 Haiku and Sonnet only, about $2.04 typical, $2.34 upper bound. X2 is not
   in month 1, because its held-out labels must be finished and sealed first.
2. Month 2, Google: X1 Flash-Lite and Flash, X2 Flash-Lite (if the X2 labels are sealed).
3. Month 3, OpenAI: X1 and X2 gpt-6-luna, X1 gpt-6.1-terra, X6 quiz; X2 Haiku and Sonnet from the
   Anthropic credit left over.
4. Month 4: X1 Opus reference, X6 summaries.

The X1 result for numeric fields is a screening result: about 48 companies can rule a tier out
but cannot show a 0.98 floor, so adopting one for those fields needs a larger confirmation set
(see `x1/PROTOCOL.md`).

Each protocol states in advance what result would justify a cheaper model, an escalation to a
stronger one, or dropping the AI component. The X6 reading sessions can start once its materials
are made (month 3 to 4).
