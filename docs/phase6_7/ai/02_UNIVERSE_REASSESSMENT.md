# P6 Part 2, doc 02: Reassessing the opportunity universe with AI

Phase 6, AI-assisted research direction. Written 2026-12-29.

## 1. The assumption under review

Phase 6 (docs 02 and 04) narrowed single-company research to the AI infrastructure supply chain
because that is where Brian has technical depth (networking, interconnects, AI cluster
communication). Industries where he lacks that depth were deprioritised. The question here is
whether AI agents change that: can an agent make an unfamiliar industry researchable, and would
that research produce judgements the market does not already hold?

## 2. Three levels that must be kept apart

| Level | Question | How it is measured | What AI plausibly changes |
|---|---|---|---|
| L-K: knowledge acquisition | Can we understand how the industry works, who the suppliers are, what drives margins? | Quiz-style checks against filings and textbooks; extraction accuracy (doc 07) | A lot. An agent can read 10-Ks, transcripts and trade press for a new industry in hours. |
| L-F: forecast accuracy | Are our dated business forecasts better than consensus, guidance and simple baselines? | Doc 13's Ledger A, horizon-matched | Unknown. LLM forecasts trail experts and match the public (doc 01 §3.2). |
| L-E: economic advantage | After costs, time and risk, does acting on those forecasts beat the index? | Doc 13's Ledger C, investment result | Unknown, and the hardest. Needs years. |

Knowledge is necessary but far from sufficient. Case 01 (Arista) showed this directly: Brian's
technical judgements were right, but they were also consensus, so they did not translate into a
differentiated forecast. AI raises L-K for everyone who uses it, which by itself pushes the
knowledge it produces toward consensus.

## 3. Where AI might create a differentiated view

An edge needs information or interpretation the price does not reflect. AI can help in three
places, each with a reason it may not last:

1. **Coverage of neglected names.** Small and mid caps with little analyst coverage, spin-offs,
   post-bankruptcy equities, odd structures. AI makes reading them cheap. Counterpoint: these are
   where trading costs, borrow and liquidity are worst, and where Lopez-Lira and Tang found their
   effect also decaying with adoption.
2. **Joining across documents and industries.** Supplier disclosures, customer capex,
   procurement notices, regulatory filings. Cross-reading is tedious for people and cheap for
   agents. Counterpoint: professional investors run the same pipelines at scale.
3. **Speed after an event.** A filing or transcript read in minutes rather than days. This is the
   least durable edge: institutions are faster, and a part-time investor cannot act intraday.

None of these needs domain expertise from Brian. All of them need a measurement that separates
L-F from L-K before any money follows them.

## 4. Industries reassessed

Scored on the four questions that matter for an individual using AI. "Reach" is how well an
agent can learn the industry from public text; "Verifiability" is whether forecasts resolve on
public numbers within 12 months; "Crowding" is how heavily professionals already cover it.

| Industry group | Brian's depth | AI reach | Verifiability | Crowding | Reassessment |
|---|---|---|---|---|---|
| AI networking, interconnect, optics | High | High | High (segment revenue, guidance) | Very high | Keep as the familiar arm. Track A rule applies (doc 09 §3). |
| Semiconductors outside networking (memory, analog, equipment) | Partial | High | High | Very high | Partly familiar arm. Cyclical data are public and dense. |
| Power, grid equipment, data-centre power | Partial | Medium-high | Medium (backlog, utility filings) | High | Partly familiar arm. Supply chain links to his domain. |
| Software and SaaS | Low | High | High (ARR, net retention) | Very high | Unfamiliar arm candidate; well documented, heavily covered. |
| Industrials, distribution, waste | Low | Medium-high | High | Medium | Unfamiliar arm candidate; steady disclosures. |
| Regional banks, insurers | Low | Medium | Medium (credit lags) | Medium | Deprioritise: credit risk is hard to see from text and resolves slowly. |
| Biotech (clinical stage) | Low | Low-medium | Low (binary readouts) | High (specialists) | Keep excluded. Binary events, specialist edge, high variance. |
| Energy and commodities producers | Low | Medium | Medium (driven by commodity prices) | High | Deprioritise: the main driver is the commodity, not the company. |
| Consumer brands, retail | Low | High | High (same-store sales) | Very high | Unfamiliar arm candidate only for the experiment. |
| Small caps and special situations (spin-offs, post-reorg) | Low | Medium | Medium | Low | Interesting for coverage, but liquidity and cost limits apply (doc 08). |

**What changes:** the unfamiliar groups move from "excluded" to "eligible for a measured
comparison arm". They do not become investable. The P6-F design (doc 03) needs some unfamiliar
industries precisely to measure whether AI closes the expertise gap.

**What does not change:** biotech stays excluded; Track A names stay under their contamination
rule; nothing becomes a position because an agent can describe it.

## 5. Honest prior

From the literature (doc 01) and our own Case 01, the most likely result is:

- AI substantially raises Brian's knowledge in unfamiliar industries (L-K).
- His forecasts there are no better than consensus (L-F), at least for the first year.
- In his familiar industries, AI saves time but does not change accuracy much.

The experiment in doc 07 is designed so that this prior can be overturned if it is wrong, at a
cost of a few dollars and a few hours a month.
