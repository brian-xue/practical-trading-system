# P6 Part 2, doc 04: Agent architecture and alternatives (P6-G)

**Revision 5 (2026-12-29).** Section 4 corrected: the copula is now calibrated to the observed error correlation (see CORRECTIONS_2026-12-29_REV5.md). Revision 1 is in `../superseded/ai_04_AGENT_ARCHITECTURE_v1.md`.

Phase 6, AI-assisted research direction. Written 2026-12-29. Design only; nothing is built or
deployed, and GCP is unchanged.

## 1. Principle

Build the simplest system that can be measured, and add parts only when a measurement shows they
help. The literature (doc 01 §3.4) and our simulation below both say that more agents, more
rounds and more reasoning tokens do not reliably improve decisions. They reliably increase cost.

## 2. Components and what each is for

| Component | Purpose | Simplest form | Needed now? |
|---|---|---|---|
| Ingestion | Pull filings, transcripts, news, prices for the watch list | Scheduled scripts (L0) writing to a local store | Yes, when an experiment starts |
| Evidence store | Persistent company and industry records with provenance | SQLite or Parquet: document id, source URL, publication time, retrieval time, hash | Yes |
| Change detector | Process only what is new | Hash diff on documents; section diff on filings | Yes |
| Rule filters (L0) | Must-pass rules for critical events (guidance change, auditor change, restatement, going concern, large insider sale, debt default, delisting notice) | Keyword and form-type rules, regular expressions | Yes |
| Triage (L1/L2) | Relevance and severity of everything else | Embedding similarity or a Flash-class model with a fixed prompt | Yes |
| Extraction (L2) | Numbers and statements from filings into a schema | Flash-class model with structured output, checked against XBRL where available | Yes |
| Analysis (L3) | Read the escalated items; update the card's thesis status | Mid-tier model | Yes, at low volume |
| Deep dive (L4) | New card, major event, or contradiction | Flagship model, a few times a month | Occasionally |
| Adversarial review | Argue the strongest case against the current thesis | Separate call with a different model and no access to the thesis author's reasoning | For deep dives only |
| Hypothesis generation | Propose new cards | Monthly batch over the industry records | Later |
| Confidence | Probability with each forecast; abstain when unsure | Stated probability plus a rule: abstain if evidence count is low | Yes |
| Escalation to Brian | Items that are critical, contradictory or high-impact | Weekly digest plus immediate flag for L0 must-pass items | Yes |
| Feedback | Resolved forecasts update the trust ledger (doc 03 §7) | Monthly script | Yes |

## 3. Three candidate designs

### D1: Rules plus one model (recommended starting point)

L0 rules and change detection, a Flash-class model for triage and extraction, a mid-tier model for
escalated items, a flagship model only for deep dives. One agent, one evidence store. This is
architecture A3/A4 in the cost model (doc 06): about $2-6 a month at our scale.

### D2: Specialist agents with a fixed workflow

Separate prompts and tool sets for filings, news, industry, valuation and risk, run in a fixed
order with a final synthesis. Same models as D1. More prompts to maintain; little extra cost if
each specialist runs only when its input changes.

### D3: Free-form multi-agent debate

TradingAgents-style roles (bull, bear, trader, risk) debating per stock per day. About 11 LLM calls
per stock per day in the original paper. Architecture A5: $150-300 a month at 60 names, with no
measured benefit.

**Recommendation:** start with D1. Add D2's specialists only when one task (for example filing
extraction) clearly needs its own tools. Do not build D3. The one multi-model element worth keeping
is the adversarial review on deep dives, run on a different provider, because it adds diversity
where the stakes are highest.

## 4. Why more agents add little: correlated errors (corrected in revision 5)

**Correction.** Revision 1 of this section put the target error correlation straight into a
Gaussian copula as its latent correlation and read the result as the correlation of the agents'
right/wrong outcomes. It is not: thresholding a latent normal at accuracy 0.70 turns a latent
correlation r into a smaller observed correlation of the binary errors. Revision 5 inverts the
mapping (observed = (Phi2(z, z; r) - p^2) / (p (1 - p)), solved for r by root-finding;
`src/pts/research/agent_votes.py`, `scripts/p6p7_rev5.py`, key `agent_votes_calibrated`), so each row
below has the stated **observed** error correlation [C]. The old table understated how much
correlation hurts. Single-agent accuracy 0.70, exact majority-vote accuracy:

| Observed error correlation | Latent r used | Vote of 3 | Vote of 5 | Vote of 9 |
|---|---|---|---|---|
| 0.0 (independent) | 0.00 | 0.784 | 0.837 | 0.901 |
| 0.1 | 0.17 | 0.762 | 0.795 | 0.828 |
| 0.2 | 0.33 | 0.746 | 0.766 | 0.785 |
| 0.3 | 0.48 | 0.733 | 0.746 | 0.758 |
| 0.4 | 0.61 | 0.723 | 0.732 | 0.739 |
| 0.6 | 0.82 | 0.710 | 0.713 | 0.715 |
| 0.8 | 0.95 | 0.702 | 0.703 | 0.704 |

Revision 1 said nine agents reach 74.0% at correlation 0.6; at an observed error correlation of
0.6 they reach 71.5%. At 0.3, nine agents reach 75.8%, not 79.3%.

The largest observed error correlation at which a majority still beats one agent by a given margin
(accuracy 0.70; other accuracies in the JSON key `breakeven`):

| Agents | +1 point | +2 points | +5 points |
|---|---|---|---|
| 3 | 0.59 | 0.44 | 0.17 |
| 5 | 0.64 | 0.51 | 0.28 |
| 9 | 0.67 | 0.55 | 0.34 |

Agents built on the same model with different role prompts are likely to have high error
correlation, because they share training data and reasoning habits. Different providers lower the
correlation; that is the one form of "more agents" worth testing (doc 07, experiment X4, whose
decision rule is now stated on the observed correlation, below the 0.44 needed for a 2-point gain
from three agents).

## 5. Evidence provenance and timestamps

Every stored item carries: source URL, publisher, publication time (from the source), retrieval
time, content hash, and the model and prompt version that produced any derived field. A card's
forecast stores the ids of the items it used. This makes three things possible:

1. Checking a citation later (citation accuracy, doc 07).
2. Proving that no item used was published after the card date (contamination control).
3. Replaying a forecast with a new model on exactly the same evidence.

## 6. Event-driven and incremental processing

- Filings: process on new accession numbers only; diff against the prior filing of the same form
  type and send only changed sections onward.
- News: deduplicate by story cluster; triage each cluster once.
- Industry records: one shared record per industry, refreshed monthly, reused by every company card
  in that industry (reduces L3/L4 input tokens).
- Prices and options: deterministic code only.

## 7. Human escalation rule

Escalate immediately when an L0 must-pass rule fires on a watch-list name. Otherwise escalate in the
weekly digest when (a) the analysis changes a card's probability by 15 points or more, (b) two
sources contradict each other on a number that matters to a card, or (c) the model abstains on a
card that resolves within 60 days. Everything else waits for the monthly review.

## 8. Where this sits relative to existing infrastructure

The Phase 5 VM (pts-ops) runs the shadow ledger on a systemd timer. An AI research pipeline would be
a separate job with separate credentials; nothing in this design touches the shadow configuration,
and nothing is deployed in this round. Doc 05 §7 assesses where it could run.
