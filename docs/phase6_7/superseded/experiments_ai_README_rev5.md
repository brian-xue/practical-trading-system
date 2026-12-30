# AI experiments X1, X2, X6 (prepared, not run)

Phase 6/7 revision 5, 2026-12-29. These three experiments test whether a language model adds
measurable value to the research process before any agent system is built. Nothing here has made
a paid API call. Every paid run needs the owner's explicit approval, an API key that the owner
sets in their own shell, a sealed protocol and a spending cap.

| Experiment | Question | Protocol | Expected API cost | Owner effort |
|---|---|---|---|---|
| X1 | Can a model extract numbers, periods, guidance and qualitative facts from filings as well as XBRL plus rules, and which tier is cheapest at an acceptable error rate? | `x1/PROTOCOL.md` | about $6.6 | 2.5-3.5 h |
| X2 | Does a model catch critical events that 8-K item codes and keyword rules miss, at an acceptable false-positive rate? | `x2/PROTOCOL.md` | about $3.2 | 3-4 h |
| X6 | Does an AI summary save the owner reading time without losing comprehension, accuracy, risks noticed or forecast quality? | `x6/PROTOCOL.md` | about $0.3 | about 7.5 h (lite 5.5 h) |

Costs come from `scripts/p6_ai_costs_rev5.py` (output
`docs/phase6_7/results/p6_ai_costs_rev5.json`) and use the official prices checked on
2026-12-29. They are estimates, not quotes.

## Layout

- `common_edgar.py`: SEC EDGAR helpers shared by the builders (needs `SEC_USER_AGENT` set by the
  owner; SEC hosts are not reachable from the cloud sessions, so builders run on the owner's
  computer).
- `freeze.py`: hashes the protocol, prompts, scorer and gold labels into `protocol.lock` before
  any paid call; `run.py` refuses a paid run if the lock does not verify.
- `run.py`: runs X1 or X2 with one adapter and scores the output.
- `x1/`, `x2/`, `x6/`: dataset builders, prompts, gold-label tools, scoring and the protocol.
- Library code: `src/pts/ai_eval/` (prices, budget, schemas, adapters, scoring, synthetic data,
  runner, deterministic baselines). Tests: `tests/test_ai_eval.py`.
- Outputs go to `runs/ai/...`, which git ignores. Raw filings and model outputs are not
  committed.

## Spending controls

- `Budget` reserves the worst-case cost of each call (prompt tokens plus `max_tokens` at list
  price) before the call and refuses it if the reservation would pass the run cap or the per-task
  cap. Actual cost is appended per call, with its task, to a JSON-lines cost log under `runs/ai/`, and the reservation released.
- A paid adapter runs only with `--live`, the environment variable `PTS_AI_EVAL_ALLOW_PAID=1`, a
  verified `protocol.lock` and an explicit `--cap-usd`.
- Mock adapters log what a call would have cost (`would_cost`) so dry runs show the bill in
  advance.

## Offline dry runs (free)

```
uv run python experiments/ai/run.py --exp x1 --synthetic --adapter mock-noisy
uv run python experiments/ai/run.py --exp x1 --synthetic --adapter regex
uv run python experiments/ai/run.py --exp x2 --synthetic --adapter mock-perfect
uv run python experiments/ai/x6/design.py --out runs/ai/x6/assignment.json
uv run python experiments/ai/x6/make_summaries_and_quiz.py --mock
```

## Order of work once approved

1. X1 builder and gold labels on the owner's computer, freeze, then the cheapest tiers first.
2. X2 builder (needs a local price file), labelling, freeze, then the same tiers.
3. X6 materials, sealed quiz, four reading sessions, scoring.

Each protocol states in advance what result would justify a cheaper model, an escalation to a
stronger one, or dropping the AI component.
