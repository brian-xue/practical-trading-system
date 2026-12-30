# X6: does an AI summary make the owner read filings faster without missing things?

Revision 5.3, 2026-12-30. Status: prepared, not run. The owner runs the sessions; Claude does not take part in them and does
not see the answers before scoring. `assignment.json` and `quiz.json` are hashed into
`protocol.lock` before session 1.

## Question

Reading a quarterly filing with an AI summary beside it, compared with reading it alone: how much
time is saved, and is anything lost in comprehension, factual accuracy, risks noticed and the
quality of a simple forecast? Separately for industries the owner knows and ones the owner does
not.

## Design

- 8 companies: 4 from industries the owner knows, 4 from ones the owner does not, drawn by
  `design.py` (seed 20270104). Track A companies are excluded.
- Two consecutive 10-Q filings per company (filing 1 and filing 2, about a quarter apart), both
  filed before 2026-01-01, so the next filing that resolves the forecast already exists.
- Each company is read twice, once with AI and once without. Which filing gets AI is balanced
  within each familiarity group (2 companies AI-first, 2 AI-second). Reading a company's second
  filing is easier than its first whatever the condition; the balance makes that learning effect
  cancel, and `estimate` reports it separately (lam).
- The same document is never read twice. That avoids the bias of reading one text first with and
  then without help.
- 16 documents in 4 sessions of 4, all first filings before any second filing, each session
  ordered AI, plain, plain, AI or the reverse.
- Documents: MD&A plus the notes on liquidity, debt and contingencies, cut to about 5,000 words
  (15 to 25 minutes of reading).

## Measures

Recorded by `session.py` for each document:

- Reading time (seconds, timer paused on request).
- Comprehension and factual accuracy: 10 short-answer questions from the sealed quiz, at least 4
  from the notes and liquidity sections rather than the overview, so the quiz does not only reward
  what a summary tends to cover.
- Missed risks: the owner lists the material risks seen; scored against a key of 3 to 6 risks per
  document, each with a supporting quote.
- Decision quality: probability that next quarter's revenue is above this quarter's, scored by
  Brier score against the next 10-Q. Answers where the owner says they remember the actual result
  are excluded.
- Knowledge kept: the same 3 questions per company asked again at the start of the next session.

## Materials

- Summaries: claude-sonnet-5-6, one frozen prompt (`materials/summary_prompt.txt`), written only
  for the 8 AI-condition documents.
- Quiz and risk key: gpt-6.1-terra, from a different provider so the summariser does not set the
  test (the script refuses a quiz model from the summary model's provider), each answer with a
  verbatim quote that is checked against the document. Questions and risks whose quote is not found
  are dropped. If fewer than 10 questions or 3 risks survive, the document is generated once more
  (`#r2`); if it still falls short, it is listed in `quiz_shortfall.json` and the owner writes the
  missing questions by hand before sealing. The owner checks the key before sealing, without
  seeing which documents are AI-condition.
- Grading: `grade.py` writes `grading_sheet.csv`, one row per quiz answer and one per risk list,
  each with an opaque row number, shuffled across documents, showing the question, the key and the
  owner's answer, but no company, filing or condition. The owner fills `correct` (1 or 0; for a
  risk row, how many key risks were named). `grade.py --finish` checks every row before writing
  `grades.csv` from the hidden map. The owner read the documents, so memory can still hint at the
  condition; the sheet removes the written cue. Revision 5.1 asked for a sheet without the
  condition column but built none, and `answers.jsonl` stores the condition next to each answer.

## What 8 companies can and cannot show

With 8 companies and a within-company standard deviation of about 0.3 in log reading time, the
standard error of the time effect is about 0.15. A 30% time saving has roughly two-in-three power
to show up; a 10% saving will not. Comprehension, risks and the forecast are exploratory at this
size: they can show a large loss but cannot show "no loss". The lite version (6 companies, 12
documents) is weaker still and only checks that the procedure works.

## Decision rules (fixed now)

- Use AI summaries for routine filing reading if time falls by at least 20% (point estimate) and
  quiz accuracy and risks found are each no more than 1 point (of 10) or 1 risk lower on average.
- Do not use them if quiz accuracy or risks found fall by 2 or more on average, whatever the time
  saving; that is the pattern of a summary replacing reading.
- Otherwise, inconclusive: keep reading without summaries and, if wanted, run another 8 companies.
- Familiar and unfamiliar industries are reported separately; a difference between them is
  exploratory.

## Cost

From `scripts/p6_ai_costs_rev54.py`: summaries about $0.23 typical, $0.36 at most (8 calls, Sonnet,
no batch, cap 3,000 tokens); quiz about $0.72 typical, $1.68 at most (revision 5.4 counts the
one permitted regeneration of every quiz at twice the cap) (16 documents, up to 2 calls
each, gpt-6.1-terra, cap 6,000 tokens). The caps cover thinking (revision 5.3; revision 5.2's 1,500
and 3,000 could cut answers off). A cut-off summary is never used: the script stops and writes
nothing, and raising the cap is the owner's decision. A cut-off quiz is regenerated once at twice
the cap; if that is also short it is listed in `quiz_shortfall.json` with `cut_off`. The quiz runs in
month 3 and the summaries in month 5, so the reading sessions start after month 5.
Both go through the same monthly ledger and caps as X1 and X2, and every answer is recorded in
`x6_calls.jsonl`, so a rerun replays it and pays nothing.

## Owner effort

About 7.5 hours: 16 documents at about 20 minutes reading plus 8 minutes of questions, in 4
sessions on different days, plus about 45 minutes checking the quiz key and 30 minutes grading
(about 176 sheet rows).
Lite version about 5.5 hours.

## Steps

1. `design.py`, then `build_materials.py` on the owner's machine (SEC hosts).
2. `freeze.py --exp x6 --data runs/ai/x6` (stage `protocol`: design, assignment, prompts, documents).
3. Dry run: `make_summaries_and_quiz.py --data runs/ai/x6 --mock`. With approval, the two stages run
   separately, each in its own month (revision 5.4): `--stage quiz` (OpenAI, month 3) and
   `--stage summaries` (Anthropic, month 5), each with `--live --month-cap-usd 10 --cap-usd 2`
   (needs `PTS_AI_EVAL_ALLOW_PAID=1` and that provider's key in the owner's shell). Owner checks the
   key.
4. Once both exist: `freeze.py --exp x6 --data runs/ai/x6 --stage materials` writes
   `materials.lock` over the quiz and its key, the summaries, the assignment, the documents, the
   prompt and the X6 code.
   `session.py`, `grade.py` and `score.py` check every file against it and stop on any change or a
   missing seal (revision 5.4).
5. Four sessions with `session.py`, on separate days. Each answer is saved as it is typed; if a
   session stops mid-quiz, the same command resumes at the next question without timing the
   reading again. A reading under one minute (a stray Enter) restarts the clock.
6. `grade.py`, fill the sheet, `grade.py --finish`; add `outcomes.json`; run `score.py`, which
   stops with a list if any answered question has no grade; apply the rules.

## Changes in revision 5.4, with reasons

1. Quiz and summary generation ran in one invocation, so the month-3 quiz could not run without the
   month-5 summaries. `--stage summaries|quiz|both` now runs either alone.
2. The seal covered only the protocol files, so a quiz, summary or assignment changed after
   generation was never detected. A second seal (`--stage materials`) covers them and is checked
   before sessions, grading and scoring.
3. Recorded answers are bound to the document, prompt, model, effort and cap (`StaleRecord` on a
   mismatch), so a changed document cannot replay an old summary.
4. The quiz upper bound counts its regeneration ($1.20 -> $1.68). No decision rule changed.

## Changes from revision 5.2, with reasons

1. Output caps 1,500 / 3,000 -> 3,000 / 6,000 tokens, since the cap covers thinking. A cut-off
   summary stops the script with nothing written; a cut-off quiz is regenerated once at twice the
   cap and otherwise marked `cut_off` in the shortfall list. Costs restated; summaries move to
   month 5.

## Changes from revision 5.1, with reasons

Found by walking the steps by hand in the same way as the X1 and X2 review.

1. Blind grading sheet (`grade.py`); see Materials. Reason: the sheet was promised but not built.
2. `session.py` saves each answer as typed and resumes. Reason: revision 5.1 saved a document only
   after its last answer, so a stop mid-quiz lost the reading time, and re-reading would spoil it.
3. The forecast probability must be a number from 0 to 1, asked again otherwise, and a reading
   under 60 seconds restarts the clock. Reason: a typo or a zero time crashed `score.py` at the end.
4. `score.py` refuses a missing or non-numeric grade instead of quietly scoring fewer questions.

No decision rule, threshold or design choice changed.

## Changes from revision 5, with reasons

1. Paid generation is wired (revision 5 refused every paid run, so the package was not runnable).
   It uses the same adapters, ledger and caps as X1 and X2.
2. The quiz model must be from a different provider than the summary model, enforced in code.
   Reason: the protocol required it but nothing checked it.
3. A fixed regeneration rule (one retry, then hand-written questions) replaces "dropped and
   regenerated", which set no limit on retries and so no limit on cost.
4. Cost restated at full price with the worst case: about $0.75 typical, $0.95 at most, from $0.29.
   Reason: revision 5 assumed batch prices and a 1.5x margin for providers without a batch path here.
