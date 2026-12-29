# P6 Part 2, doc 09: Recommended changes to the Phase 6/7 roadmap

Phase 6, AI-assisted research direction. Written 2026-12-29, after revision 4 of the Phase 6/7
research (commit d0198d2); revision 5 the same day. These are proposals; doc 12 records them as an
addendum, and none starts without Brian's yes. Revision 5 changes R1, R2, R8, §2 and §4: E6-6 now
runs over three months inside a $10 monthly cash limit, the human-AI arms follow doc 03 revision 5,
and E6-1's gate is the revision 5 rule of doc 14. Revision 1 is in
`../superseded/ai_09_ROADMAP_CHANGES_v1.md`.

## 1. Changes

| # | Change | Why | Cost |
|---|---|---|---|
| R1 | Add **E6-6, cheap model benchmark**: X1 extraction, X2 triage and X6 reading time first (packages in `experiments/ai/`); X4 and X5 only if X1 or X2 calls for them | Answers which tasks need expensive models before any pipeline is built. Extraction and triage are scored against labels that come from the document itself, but a model may still have seen the filing in training, so X1 and X2 measure reading, not forecasting | About $16 of token cost ($20 cash with prepaid minimums) over three months, and about 13-15 hours of Brian's time (doc 06 §7-8, execution checklist) |
| R2 | Add **AI arms to E6-1** (experiment X3, doc 03 revision 5: A2 sealed, H1 sealed, then a 1:1 random draw between an AI second review H2 and a time-matched second review without AI H1') | The only way to measure whether AI improves business forecasts, inside an experiment that already exists. Every contrast is scored against the resolved outcome, so copying the AI earns nothing | About $0.50 per card for A2; no extra cards. All four contrasts are exploratory below about 144 cards |
| R3 | Tag every E6-1 card **familiar / partly familiar / unfamiliar** and allow up to a third of cards from unfamiliar industry groups (doc 02 §4) | Tests whether AI makes unfamiliar industries researchable, without changing E6-1's gate | None |
| R4 | Rewrite **E6-5 (agent-assisted maintenance)** as design D1 of doc 04 (L0 rules, L2 triage, L3 escalation, L4 deep dives), with L0 must-pass rules and canaries | Turns a vague "agent updates evidence" into a measurable pipeline with a miss-rate control | $2-6 a month when it runs |
| R5 | Keep **multi-agent debate (D3) and daily per-stock agents (A5) out** of the roadmap | Dominated on cost ($150-300 a month) and unsupported by evidence | Saves money |
| R6 | **Forward-only rule for AI accuracy**: any historical AI forecast result is labelled contaminated and is not evidence | Lookahead explained about 19-37% of effects in one study | None |
| R7 | Add a **trust ledger** per source, stratum and task (doc 03 §7) to E6-1's scoring | Long-term learning of when to trust which model and when Brian adds value | Script time only |
| R8 | Add a **monthly API budget cap and cost log**, starting at $10 (a proposal, not an approval) | Prevents cost creep. `pts.ai_eval.budget` refuses a call whose worst-case cost would pass the cap and logs every call | Cap only |

## 2. What does not change

- E6-1's and E6-2's gates are not changed by the AI work; they were changed for their own reasons in
  revision 5 (doc 14). E7-2's gate is unchanged.
- No paper or live trading; no order path.
- No GCP change in this round. A future pipeline would be a separate job and would not touch the
  Phase 5 shadow configuration.
- Paid data stays out.

## 3. Track A safeguard

No agent may produce or show Brian views on Broadcom's AI revenue or guidance, or on the 2027 AI
capex of Microsoft, Alphabet, Amazon or Meta, before his Case 03 (due 2027-01-25) and Case 02 (due
2027-02-28) submissions. The sealed agent forecasts stay sealed. X1/X2 test sets exclude filings and
news on those five companies until then. Cards in that area wait.

## 4. Proposed order

| When | Step | Needs |
|---|---|---|
| Brian's yes | Month 1: X1 on Haiku, Gemini Flash-Lite, Gemini Flash and Sonnet, with the deterministic baseline (about $7.46 cash) | Yes, API key set by Brian, monthly cap |
| Month 2 | X2 on the same four models plus the rules baseline (about $7.24 cash) | X1 result review |
| Month 3 | X1 Opus reference once and OpenAI models; X2 on gpt-6-luna; X6 summaries and quiz (about $5.00 cash) | Same |
| After month 3 | Decide the cascade's tiers from X1/X2/X6; X4 and X5 only if justified | Result review |
| With E6-1's start | AI arms (X3) on non-Track-A cards | E6-1 yes |
| After 2027-02-28 | Track A names may enter E6-1 and X1/X2 | Brian's submissions |

X6 itself (Brian's reading sessions) needs no API money beyond the summaries and quiz; it can run
in any month once its materials exist.
