# AI experiments X1, X2, X6 (prepared, not run)

Phase 6/7 revision 5.6, 2026-12-31. These three experiments test whether a language model adds
measurable value to the research process before any agent system is built. Nothing here has made
a paid API call. Every paid run needs the owner's explicit approval, an API key that the owner
sets in their own shell, a sealed protocol and a monthly spending cap.

| Experiment | Question | Protocol | API cost, typical (upper) | Owner effort |
|---|---|---|---|---|
| X1 | Can a model extract numbers, periods, guidance and qualitative facts from filings, and which tier is cheapest at an acceptable error rate? | `x1/PROTOCOL.md` | see `scripts/p6_ai_costs_rev54.py` | 3-4 h, on the owner's Mac |
| X2 | Does a model catch critical events that 8-K item codes and keyword rules miss, at an acceptable false-positive rate? | `x2/PROTOCOL.md` | see `scripts/p6_ai_costs_rev54.py`; Gemini Flash optional and unscheduled | 3-4 h |
| X6 | Does an AI summary save the owner reading time without losing comprehension, accuracy, risks noticed or forecast quality? | `x6/PROTOCOL.md` | see `scripts/p6_ai_costs_rev54.py` | about 7.5 h (lite 5.5 h) |

Per-run costs and the month-by-month schedule come from `scripts/p6_ai_costs_rev54.py` (output
`docs/phase6_7/results/p6_ai_costs_rev54.json`), with the prices in `src/pts/ai_eval/prices.py`;
the revision 5.1 to 5.3 cost scripts are kept as records. Five months: $18.39 typical, $38.07
upper, $50.00 cash (revision 5.5: Google's Gemini API is prepaid in $5 purchases, not billed after use;
the script's own $45.64 assumed the old billing, see `docs/phase6_7/ai/06_COST_COMPARISON.md` §0d); every month's upper bound, largest reservation and cash within $10. "Typical" counts thinking at low effort.
"Upper" assumes every answer runs to its output cap, plus both permitted resends of each cut-off
answer in the reserve (revision 5.4) and one regeneration per X6 quiz.

Output caps (revision 5.3, `adapters.CAPS`): X1 4,000 tokens, X2 1,000, X6 summary 3,000, X6 quiz
6,000. On all three providers the cap covers thinking as well as the answer, so revision 5.2's caps
(1,500 and 300) could cut answers off. A cut-off answer is recorded with its stop value, scored
`truncated` (never as a model failure), left out of the rates and listed in the summary; the
group's verdict is `incomplete`. `run.py ... --resend-truncated N` (without `--batch`) resends only
those items at twice the cap, at most twice per item, and sends nothing if more than N qualify. They are estimates, not quotes; the ledger
records the actual cost of each call.

## Start here: the X1 pilot (revision 5.6)

Before the five-month plan, a small exploratory X1 pilot (`x1_pilot/PILOT.md`): 14 companies,
about 2-3 days and 2.5-3 hours of the owner's time once approved, $1.23 typical and $3.33 upper in
API cost (Haiku, Gemini Flash-Lite, Sonnet, and Opus on 8 hard filings only), paid from $10 of
prepaid credit (Anthropic's and Google's $5 minimums; what is left stays as credit for a year). It finds systematic
errors, compares tiers on routine fields and tests the whole pipeline. It cannot show any floor,
and its companies are kept out of the confirmatory X1 sample.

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
- `x1_pilot/`: the exploratory pilot (pool, `select_sample.py`, `tag_cases.py`, `make_subset.py`,
  `compare.py`, `PILOT.md`).
- `x2/decide.py`: applies the X2 decision rule to the scored runs (flags beyond the deterministic
  rule, incremental critical recall).
- `x6/`: design, materials, summaries and quiz (`--stage summaries|quiz`, run separately), reading sessions (each answer saved as typed),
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
  $4.99, Opus X1 about $8.27, Sonnet X2 about $6.02; caps unchanged in revision 5.4). If a run stops before the batch is collected, the same command
  collects it on the next run and charges nothing new; the batch id is kept in
  `out/<exp>_<model>_batch.json`. Answers are written as each result is read; a result line that
  cannot be read goes to a side file and is charged as uncertain.
- Revision 5.4: every reserve, dispatch marker and settle is written under an exclusive file lock,
  so two processes cannot both reserve the same dollars. A hold stays counted at its worst case
  until settled, also across a crash or restart. A settle or refund is counted in the month of its
  hold, and the room never exceeds the month cap or the run cap.
- Revision 5.4: each recorded answer is bound to hashes of the document and the prompt, the model,
  the effort and the cap. A changed document, prompt or model raises `StaleRecord` instead of
  replaying an old answer.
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
regex and mock dry runs on the real data. The pilot's own checklist is section 9 of
`x1_pilot/PILOT.md`; the five-month checklist is `docs/phase6_7/EXECUTION_CHECKLIST_REV5_4.md`
(Google corrected to prepaid in revision 5.6). The five-month schedule
(`scripts/p6_ai_costs_rev54.py`) keeps every month under $10 at the upper bound, cash included:

1. Month 1, Anthropic: X1 Haiku and Sonnet only, about $2.46 typical, $5.38 upper bound, $10 prepaid credit (about $4.62 left for later
   months at the upper bound).
   X2 is not in month 1, because its held-out labels must be finished and sealed first.
2. Month 2, Google: X1 Flash-Lite and Flash.
3. Month 3, OpenAI: X1 and X2 gpt-6-luna, X1 gpt-6.1-terra, X6 quiz; X2 Haiku from the Anthropic
   credit left over.
4. Month 4: X2 Sonnet and X2 Flash-Lite.
5. Month 5: X1 Opus reference, X6 summaries.

X1 is a screening stage for numeric, period and guidance_revision fields: about 48 companies (40
releases) can rule a tier out but cannot show a 0.98 floor or the 2% hallucination ceiling, so
adopting one for those fields needs a larger confirmation set (see `x1/PROTOCOL.md`). Revision 5.4: a
required part with no data (for example no absent fields for the hallucination ceiling, or too few
going-concern positives for recall) gives `not_shown` or `screening_only`, never `passes`. Every month 1 to 4 verdict is provisional until the month
5 Opus reference, because "within 2 points of the flagship" needs it.

Each protocol states in advance what result would justify a cheaper model, an escalation to a
stronger one, or dropping the AI component. The X6 reading sessions can start once its materials
are made (month 5, when the summaries are written).
