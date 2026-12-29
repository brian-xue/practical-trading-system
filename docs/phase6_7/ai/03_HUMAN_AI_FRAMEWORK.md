# P6 Part 2, doc 03: Human-AI comparative advantage framework (P6-F)

Phase 6, AI-assisted research direction. Written 2026-12-29. Design only; nothing has started.

## 1. Arms

| Arm | Who forecasts | Information allowed | Cost per card (estimate) |
|---|---|---|---|
| B0 | Market consensus (analyst mean, guidance midpoint) | Public, as of the card date | $0 |
| B1 | Simple statistical model (doc 13: seasonal random walk, trailing growth, damped trend) | Company history only | $0 (L0) |
| A1 | General-purpose LLM, no tools | Prompt with the card question and the dated fact sheet only | under $0.01 (L2) |
| A2 | Retrieval and tool agent, one model | Filings, transcripts, news up to the card date | $0.05-0.50 (L3) |
| A3 | Three independent agents, at least two different providers, then a fixed aggregation (median) | Same as A2, each run separately | 3x A2 |
| H1 | Brian alone | Whatever he reads, logged | His time |
| H2 | Brian after seeing A2's sealed forecast and evidence | H1 plus A2 | His time plus A2 |

Arms that cost money (A2, A3) are designed here but are not run in this round.

## 2. Order of operations that prevents leakage

For each card:

1. The card question, horizon, resolution source and benchmark values (B0, B1) are written and
   hashed (doc 05's journal format).
2. A1, A2, A3 run and their forecasts are sealed (hash recorded) before Brian sees them.
3. Brian writes H1 and seals it, without seeing the sealed AI forecasts.
4. Only then does Brian open A2's forecast and evidence and write H2. H2 is sealed separately.
5. Nothing is edited after sealing; updates are new entries.

This gives a clean H1 vs A2 comparison and a clean measure of what collaboration added
(H2 minus H1, and H2 minus A2).

## 3. Randomised human review

If Brian reviews only the cards the AI flagged as interesting, the review rate is confounded with
the AI's own judgement. So:

- Every month, a fixed share of cards (proposed 30%) is drawn at random for full H2 review,
  regardless of what the AI said.
- The rest get H2 only where Brian chooses. Both groups are logged.
- The random group gives an unbiased estimate of what human review adds; the chosen group shows
  how good Brian is at picking where to intervene.

The same applies to items the cheap filters reject (doc 05 §5): a random sample is reviewed so the
miss rate is measured, not assumed.

## 4. Familiarity strata

Cards are tagged familiar, partly familiar or unfamiliar (doc 02 §4) before any forecast. The
analysis compares arms within each stratum. The main hypotheses:

- **F1:** In unfamiliar industries, A2 is closer to H2 than H1 is (AI supplies what Brian lacks).
- **F2:** In familiar industries, H1 beats A2 (domain knowledge still matters).
- **F3:** H2 beats both H1 and A2 overall (collaboration adds).
- **F4:** A3 beats A2 only if the agents disagree often (diversity matters, not count).

With realistic sample sizes most of these can only detect large effects (doc 07 §6). The
framework is long-term: it accumulates evidence over years rather than delivering a verdict next
quarter.

## 5. Contamination and trust in historical AI evaluations

A model whose training data extends past the decision date may know the outcome. Doc 01 §3.3 shows
this is material (lookahead explained about 19-37% of effects in one study, and masking company
names did not remove it). Rules:

1. **Forward only for anything that counts.** A forecast counts only if it was sealed before the
   resolution data existed.
2. **Historical tests are diagnostics, never evidence.** They may be used to debug prompts or
   extraction, labelled "contaminated", and never quoted as accuracy.
3. **Cutoff check.** Where a historical test is unavoidable, use a model whose published training
   cutoff is earlier than the decision date, and record the cutoff with the result. Published
   cutoffs can be approximate, so leave a margin of at least six months.
4. **No outcome in the context.** Retrieval for a dated card filters every document by
   publication time; the filter is tested with planted future documents (doc 07 §4).
5. **Track A safeguard.** No agent may produce views on the Track A names' AI revenue or capex
   before Brian's Case 02 and 03 submissions (Case 03 due 2027-01-25, Case 02 due 2027-02-28).
   Cards in that area wait until then.

## 6. Failure modes this design must detect

| Risk | How it shows up | Control |
|---|---|---|
| Model correlation | A3's agents agree because they share training data | Use two or more providers; measure pairwise error correlation; report effective number of agents |
| Shared training data with consensus | AI forecast collapses onto consensus | Score against B0; report distance from consensus as well as accuracy |
| Sycophancy | H2 shifts AI toward Brian's view, or the AI agrees with his framing | AI forecasts sealed before Brian writes; prompts do not include his thesis |
| Anchoring | Brian adopts AI numbers without checking | Measure H2-H1 shift vs accuracy; random review group |
| Hindsight | Late-published documents leak outcomes | Timestamp filter and planted-document test |
| Correlated reasoning failure | All arms miss the same event | Track jointly missed events separately; this is the true tail risk |

## 7. Learning when to trust whom

A long-run ledger keeps, per source (model, agent design, Brian) and per stratum and task type:

- Brier score or log score for probabilistic forecasts; absolute percentage error for numbers.
- Calibration curve (do 70% forecasts happen about 70% of the time?).
- Distance from consensus.
- Cost per forecast and human minutes.

Weights for combining sources come from a simple, shrunk rule: start equal, move toward
inverse-error weights only after at least 40 resolved forecasts per source and stratum, and cap
any single source at 60%. Anything more adaptive would overfit at our sample sizes. Model
versions change every few months, so a version change resets that source's weight toward the
average of its predecessors rather than to zero.
