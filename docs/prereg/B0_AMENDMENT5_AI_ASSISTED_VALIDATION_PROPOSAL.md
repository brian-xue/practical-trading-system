# B-0 Amendment 5 (proposal text): AI-assisted validation with targeted human verification

> **Adopted with changes on 2026-12-18.** The adopted rule is Amendment 5 in
> `docs/prereg/B0_TEXT_FEASIBILITY.md`; where they differ, that text governs. This file is kept
> as proposed.

Status: **proposal, 2026-12-18.** Not in force until Brian adopts it in writing and it is recorded
in the ledger. Until then the original criterion in `docs/prereg/B0_TEXT_FEASIBILITY.md` stands
unchanged: "of 30 sections read by hand, at least 27 start and end at the right headings." This
file adds to the pre-registration and does not edit it. No price or return is read.

## Why it is proposed, and when

An AI review of the 30 spot-check sections was completed before this proposal was written
(`reports/b0/ai_review/ai_review__20261216-5cad21be81a9.md`: 28 of 30 pass on the AI read; the
human sheet is still blank). Because that result was known first, the proposal is open to the
charge that the rule is being changed to fit an outcome. Two provisions address that:

1. **B-0's own gate is not moved.** For the B-0 pilot sample (snapshot
   `20261216-5cad21be81a9`), the hand read of all 30 sections stays the binding criterion. The AI
   read and shortlist only make that hand read faster. If Brian decides instead that the B-0 gate
   may be settled under this amendment, that decision and its date are recorded as a departure
   from the pre-registration and reported next to the result. It is never presented as the
   original criterion.
2. **Forward use.** The workflow below is offered for checks not yet run: B-1 extraction checks,
   the full S&P 500 run, and any later re-extraction. For those, adopting it before the sample is
   drawn makes it a true pre-registration.

## Workflow

**W1. Sample.** Drawn by a fixed seed before any review, as now. Since AI review is cheap, the
sample may be larger than 30 (proposed: 100 sections for a full-universe run). The size, seed and
gate are fixed at adoption.

**W2. Audit subset, fixed before the AI read.** Using a second seed recorded at adoption, draw a
random audit subset of the sample (proposed: 10 of 30, or 20 of 100), without looking at the
sections. A human labels these blind, without seeing the AI labels, the evidence pack or the
shortlist.

**W3. AI review.** The AI reviewer:
- works from the original filing (the SHA-256-verified primary document, or sec.gov), never from
  the extracted excerpt alone;
- uses a text conversion independent of the extractor's (`scripts/b0_ai_boundary_check.py` is the
  current reference) and an independent word-count cross-check;
- records for every section start_ok, end_ok, confidence (high/medium/low), source and evidence;
- writes `reviewer_type = ai` and the model id on every row, in a separate file that the scorer's
  default search cannot pick up;
- does not modify the extractor, read returns, or write any human label file.

**W4. Targeted human verification.** A human checks, using the side-by-side boundary excerpts:
- every section the AI marks as a failure, uncertain, low confidence or medium confidence;
- every section in the blind audit subset from W2.

**W5. Final labels.** Each section's final label is the human label where a human read it, and
the AI label otherwise. Each row keeps both labels and says which one is final.

**W6. Gate.** The pre-registered pass threshold is applied to the final labels (for 30 sections:
at least 27). In addition, the AI read is accepted only if, in the blind audit subset, the AI and
the human agree on every section's pass/fail. **Any audit disagreement where the AI said pass and
the human said fail voids the AI read: every section then gets a full human read, and the gate
is applied to that.** A disagreement in the other direction (AI fail, human pass) is recorded and
reported but does not void the read, because every AI failure is already checked by a human.

**W7. Reporting.** The result is reported as "AI-assisted, human-verified (Amendment 5)". It is
never called "human validation". The report gives: AI pass count; final pass count; number of
sections read by a human; audit agreement (n agree / n audited); every AI-human disagreement with
its reason; the model id and the evidence script version.

## Scorer changes needed (not made)

`scripts/b0_score_spot_check.py` takes one reviewer kind per file, and only `human` can pass.
Adoption would need:
- a merged file type with per-row `ai_start_ok`, `ai_end_ok`, `human_start_ok`, `human_end_ok`,
  `final_source` (ai/human) and an `audit` flag;
- the W6 void rule, under which an audit AI-pass/human-fail sets `passes_gate` to null with the
  reason "AI read voided; full human read required";
- tests for each rule, including that a file with no human rows can never pass.

Until these exist, AI files stay comparison-only, as the scorer enforces today.

## Limitations of the revised procedure

- **Correlated errors.** The extractor and the AI reviewer both come from AI-assisted work. An
  independent converter reduces shared blind spots but does not remove them. A heading that
  neither parser sees as a heading (an image, unusual markup, a heading without the word "Item")
  can be missed by both. The blind human audit is the only check on this.
- **The audit has low power at small sizes.** If the AI wrongly passes a fraction p of sections,
  the chance that an audit of k sections catches at least one is 1 − (1 − p)^k. For p = 10%, that
  is 41% for k = 5, 65% for k = 10, and 88% for k = 20. A clean audit of 10 is weak evidence that
  the AI's false-pass rate is low; that is why W2 proposes more than 5.
- **A small sample stays small.** Whoever labels it, 30 sections cannot show a low failure rate:
  with 2 failures in 30, the 95% interval for the true rate is about 0.8% to 22%. AI review makes
  a larger sample affordable, and W1 proposes using that.
- **Absence judgements are weaker.** Calling a boundary correct because a heading does not exist
  (for example a 10-Q with no Item 3) rests on a search that found nothing. The AI should mark such
  cases medium so that a human reads them (W4).
- **The AI's own accuracy is not yet measured.** Nobody has compared the AI and human labels on
  this task. The first adopted use doubles as that calibration, and its agreement figures should
  be reported as such.
- **"Intended content" is judged structurally.** The AI checks boundaries, sub-headings and word
  counts. It does not certify that every paragraph of a 40,000-word MD&A is present and in order.
- **Model drift.** A different model or version may label differently. Every report records the
  model id, and a model change counts as a new reviewer.
- **Timing.** This proposal was written after an AI result was known (see above). Its B-0 use is
  therefore limited to speeding up the hand read unless Brian records a departure.

## What stays the same

The 27-of-30 threshold, the sample and its seed, the section definitions, the rule that parser
fixes use only spot-check text, the ban on reading returns, and the human label file
`reports/b0/spot_check_labels__20261216-5cad21be81a9.csv`, which no AI process writes.
