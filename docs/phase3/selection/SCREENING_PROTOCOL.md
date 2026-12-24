# Proposed prospective screening protocol (future cases only)

Version 1 (proposal), 2026-12-24. Status: **not adopted**. It needs Brian's decision before use.

Scope: this proposal applies only to future Forward Research cases. It does not change the existing
Forward Research protocol, the append-only journal, the scoring rules or amendments, or any sealed
forecast. Cases 02 and 03 continue under their existing rules.

Design target: under 20 minutes of extra work per screening round, all of it recording things that
are already being produced.

Basis: SELECTION_THEORY.md, SELECTION_EXPERIMENTS.md and SELECTION_LITERATURE_REVIEW.md. Each rule
below names the finding it rests on; [Sim] = our simulation, [Math] = derivation, [Real] = published
evidence, [Speculative] = our judgement about practice.

## 1. The workflow it covers

1. The agent screens 50–100 ideas.
2. The agent shortlists 5–10 for deeper research.
3. Brian and the agent evaluate shortlisted ideas independently.
4. A few get further attention; capital is out of scope until a later phase.

## 2. What to record at screening (one table per round)

One row per candidate examined, including every rejected one. Fields:

| Field | Why |
|---|---|
| Candidate id, one-line description, date | Identifies the full denominator of ideas tried. [Real: Carver, Bailey et al.] |
| Economic driver tag(s) (for example ai_capex_funding) | Breadth is measured in drivers, not ideas. [Sim S4] |
| Screening score: estimated edge on a simple scale, and a rough uncertainty (low / medium / high) | Precision-aware ranking beats raw ranking when precision varies. [Sim S3] |
| Base rate: what usually happens in this kind of situation, with its source | Outside view before narrative. [Real: Kahneman and Lovallo] |
| Main information sources (2–3 tags: filings, sell-side, news, company call, model, own expertise) | Lets us see when later evidence repeats the screen's sources. [Sim S6] |
| Decision: shortlist / reject / audit | Full record of selection. |
| Rejection reason in a few words | Lets audits test the reasons, not just the ideas. |

The table is frozen (hashed into a new journal for future cases, separate from the existing one)
before any deeper research starts. Frozen means rows are never edited; corrections are appended.

## 3. Random audit of rejected ideas

At each round, pick **2 rejected candidates at random** (seed = hash of the frozen screening table,
so nobody chooses them). For each, record a one-paragraph view and one resolvable question with the
same light treatment a shortlisted idea gets at stage 1. No deep research.

Why: without outcomes for rejected ideas we cannot estimate what screening misses, and the screen's
apparent precision is inflated by selection [Math, Section 2 of the theory]. With a known random
sampling rate, outcomes of audited rejects estimate the rejected population's hit rate (weight each
audited reject by the number rejected divided by the number audited). Over 10 rounds that is about 20
audited rejects, enough to see a large screening failure but not a small one. [Speculative on the
sample size needed; to be revisited after 10 rounds.]

## 4. Independence rules for evaluation

1. **Order.** The agent's estimate is sealed before Brian forms his; Brian's is recorded before he
   sees the agent's. (This is already the rule for current cases; keep it.) [Real: Lorenz et al.]
2. **Source overlap.** Each estimate lists its main sources. If two thirds or more of the sources
   overlap, the pair counts as one opinion with extra confidence, not two opinions. [Sim S6: at
   error correlation 0.6 a "confirmation" removes only about a quarter of false discoveries.]
3. **Combination.** Average the two estimates. Do not let agreement raise confidence beyond the
   average unless sources were independent. [Real: Schoenegger et al.; Sim S6 pooling result.]

## 5. When deeper research is worth doing

Deeper research is worth doing when it is likely to change the decision:

- Spend depth on the candidates near the cut-off, not the one far ahead or far behind.
  [Real: Frazier et al., knowledge gradient; Weitzman]
- A deep-dive must name at least one **new source not used in screening** (a filing section, a
  supplier, a dataset, an expert). If none exists, the deep-dive is narrative reinforcement and is
  recorded as such. [Sim S6]
- If the edge decays quickly (event within weeks), prefer acting or abstaining on the screen over a
  long confirmation. [Sim S7]
- Each deep-dive writes down, before starting, what finding would make us drop the idea.

## 6. Breadth versus depth

- For one final pick, examining about 20 ideas captures most of the value when research time is
  fixed; beyond that each idea gets too little attention. For five picks, about 50. [Math, Sim S5,
  S8, with τ = s; the real numbers depend on how noisy our screens are, which the audits will start
  to show.]
- Count breadth by distinct drivers. Fifty ideas on one theme are closer to five ideas. [Sim S4]
- When estimates are very noisy relative to the real spread of edges, breadth adds mostly noise:
  prefer fewer candidates with more effort each. [Math, Section 2.2]

## 7. Abstention is a normal outcome

A round may end with nothing shortlisted, or nothing taken forward after evaluation. Record it the
same way as any decision. Triggers:

- the spread of screening scores looks no wider than their stated uncertainty (the empirical-Bayes
  signal that there may be nothing real to find) [Sim S2, zero edge];
- the best candidate's edge after shrinking toward the base rate is below its cost or below the
  opportunity cost of attention;
- all shortlisted ideas share one driver that is already covered by an open case.

Abstention has a cost when real opportunities exist [Sim S2, sparse], so it is a judgement, not a
default; the audits in Section 3 are how we learn whether we abstain too often.

## 8. Guarding against human–agent feedback loops

Signs of a loop: the same hypothesis reappears across rounds with no new source; confidence rises
while the sources stay the same; disconfirming evidence is explained away in both evaluations.

Light controls:

- Keep a count per hypothesis of how many rounds it has appeared in and how many new sources were
  added each time. A third appearance with no new source requires a written reason.
- Once per round, the agent writes the strongest case against the leading idea before Brian sees
  the agent's view.
- Score past screens against outcomes (shortlisted and audited rejects) every 10 rounds; if
  shortlisted ideas do no better than audited rejects, say so and reconsider the screen.

## 9. What this protocol does not do

It does not size positions, place trades, change the existing journal or scoring, or claim that the
screen has skill. Its purpose is to make the selection record complete enough that skill, or its
absence, becomes measurable.

## 10. Decisions for Brian

1. Adopt this protocol for future cases, adopt a reduced version, or not at all.
2. If adopted: confirm the audit size (2 rejected per round) and whether audited rejects get one
   resolvable question each.
3. Whether to keep the screening tables in a new Drive journal separate from the existing one
   (proposed) and whether their hashes may appear in the public repository (current answer for
   journals: no).
