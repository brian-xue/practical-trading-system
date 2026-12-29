# P6 Part 2, doc 09: Recommended changes to the Phase 6/7 roadmap

Phase 6, AI-assisted research direction. Written 2026-12-29, after revision 4 of the Phase 6/7
research (commit d0198d2). These are proposals; doc 12 records them as an addendum, and none starts
without Brian's yes.

## 1. Changes

| # | Change | Why | Cost |
|---|---|---|---|
| R1 | Add **E6-6, cheap model benchmark** (experiments X1, X2, X4, X5, X6 of doc 07), offline on past documents | Answers which tasks need expensive models before any pipeline is built; extraction and triage on past filings are not contaminated because the answer is in the document | About $12 of batch API calls and about 6 hours of Brian's time, once |
| R2 | Add **AI arms to E6-1** (experiment X3: A1 and A2 sealed before H1; H2 after; 30% random full review) | The only way to measure whether AI improves business forecasts, inside an experiment that already exists | About $0.50 per card per arm pair; no extra cards |
| R3 | Tag every E6-1 card **familiar / partly familiar / unfamiliar** and allow up to a third of cards from unfamiliar industry groups (doc 02 §4) | Tests whether AI makes unfamiliar industries researchable, without changing E6-1's gate | None |
| R4 | Rewrite **E6-5 (agent-assisted maintenance)** as design D1 of doc 04 (L0 rules, L2 triage, L3 escalation, L4 deep dives), with L0 must-pass rules and canaries | Turns a vague "agent updates evidence" into a measurable pipeline with a miss-rate control | $2-6 a month when it runs |
| R5 | Keep **multi-agent debate (D3) and daily per-stock agents (A5) out** of the roadmap | Dominated on cost ($150-300 a month) and unsupported by evidence | Saves money |
| R6 | **Forward-only rule for AI accuracy**: any historical AI forecast result is labelled contaminated and is not evidence | Lookahead explained about 19-37% of effects in one study | None |
| R7 | Add a **trust ledger** per source, stratum and task (doc 03 §7) to E6-1's scoring | Long-term learning of when to trust which model and when Brian adds value | Script time only |
| R8 | Add a **monthly API budget cap and cost log**, starting at $10 | Prevents cost creep; $10 covers A3 with room for X3 | Cap only |

## 2. What does not change

- E6-1's gate (25 of 36 against the best simple benchmark), E6-2's, and E7-2's revision 4 gate.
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
| Brian's yes | E6-6 X1 and X2 (about $5 of API calls) with an API key and a $10 monthly cap | Yes, API key, budget |
| +2 weeks | X4, X5, X6 | Same |
| +1 month | Decide the cascade's tiers from X1-X5; write the E6-5 pipeline design as a short spec | Result review |
| With E6-1's start | AI arms (X3) on non-Track-A cards | E6-1 yes |
| After 2027-02-28 | Track A names may enter E6-1 and X1/X2 | Brian's submissions |
| +24 resolved cards | Trust ledger first read; stop rules of doc 08 §4 | — |
