# 01 Existing research and gap analysis

Phase 6/7 research round, revision 1, 2026-12-29. Tags as in
`docs/strategy/SOURCES_OF_SYSTEMATIC_RETURNS.md`: [E] published measurement (checked = read at the
source in this round or a recorded earlier round), [C] calculation in `scripts/p6p7_calcs.py`
(output `results/p6p7_calcs.json`), [A] assumption, [I] interpretation, [S] speculative.
General research, not personal financial or tax advice.

## 1. What was reviewed

| Body of work | Where | Status |
|---|---|---|
| Stage 1 (seven hypotheses) and Stage 2 (A-1..A-3, B-0/B-1, C-0/C-1, E-1/E-2/E-RR, D-0, H-E2) | `docs/stage2/CONSOLIDATED_HYPOTHESIS_EVIDENCE.md`, `docs/results/` | Closed, except the two forward records D-0 and H-E2 |
| Profitability-first review, individual investor opportunity map | `docs/strategy/` | Closed 2026-12-19 |
| Exploration rounds 2 and 3, options opportunity landscape, structural advantages | Drive (Active Trading Exploration; preliminary-work folder) | Discussion documents, no experiments |
| Case 01 Ethernet vs InfiniBand / Arista (Phases A, A.2, B) and postmortem | Drive, Case Study 01 folders | Closed 2026-12-21 |
| Forward Research protocol, screening, Cases 02/03 | Drive, Forward Research | Open forward records; agent forecasts sealed. Not read or touched in this round |
| Phase 3 portfolio construction (M1-M3.2, selection, fusion, Kelly) | `docs/phase3/` | Closed 2026-12-24 |
| Phase 4 Experiments 1-4 with all correction rounds | `docs/phase4/` | Closed; P4.5 (thesis management) not started |
| Industry research plan | `docs/phase3/INDUSTRY_RESEARCH_PLAN.md` | Plan only |

## 2. What was actually tested, and what the result means

The left column is what we ran. The right column separates "this implementation failed" from
"the economic idea failed". That distinction is the main input to this round.

| Line | What was tested | Result | Implementation or hypothesis? [I] |
|---|---|---|---|
| H-2 / H-4 / H-6 / A-2 / A-3 | Published cross-sectional factors and ML ranks on S&P 500 / Russell 2000, monthly | Null or locked IC about 0 | Mostly the hypothesis *as a large-cap quant signal after publication*. Consistent with publication decay (McLean-Pontiff) |
| H-7 | Small-cap short-term reversal | IC 0.070, no money after costs (break-even 0.9-2.6 bp) | Implementation and cost failure. The predictability exists; capturing it at retail cost does not |
| B-1a / B-1b | 10-K text change features | stop_equivalent / stop_insufficient | That feature set. Says little about reading filings with judgement |
| C-1 (H-E1, H-N2) | Mechanical 8-K event rules | Inconclusive (CI about ±0.4%) | Low power (C-0 MDE 1.4-2.7%), not a refutation |
| SUE/EAR, insiders, departures, restructuring | Mechanical event families | Failed the power gate before running | Never tested; the gate shows our sample cannot detect plausible effects |
| D-0 | VRP forecasting record (forward) | Open (first look 2030) | Forward record only; no trading |
| Case 01 (Arista) | Retrospective domain research with frozen judgements | Brian's technical judgements correct but consensus; Arista still beat the price-implied path | Neither. One case. It shows *where* value was lost (expectations, competitor share, false precision), not that expertise is useless |
| Phase 3 | Portfolio construction on synthetic forecasts | Construction cannot create edge; selection (support) carried about 82% of the Kelly gain | Design result, conditional on having a forecast |
| Phase 4 Exp 1-4 | Rebalancing, stops, dip/grid buying, capital deployment (synthetic) | No timing rule earns money without validated predictability | Design result: rules convert predictability into money, they do not create it |

**Summary [I].** Every return-seeking experiment so far was a *mechanical, price- or text-based
signal applied to a broad liquid universe*. Three kinds of idea were never tested:

1. Valuation-anchored, judgement-based single-company research where the question is "what is
   priced in and where do we differ?" (only Case 01, retrospectively, one company).
2. Options in any form: as an instrument, as an information source, or as a risk tool. The
   options landscape (2026-12-11) stopped at a literature review because historical option data
   is paid.
3. Thesis management: how a held view is monitored, falsified, resized and exited (P4.5).

## 3. Never investigated (before this round)

- Expectations investing: reverse DCF, price-implied KPI paths, scenario valuation as a routine.
- Capital-cycle and supply-side industry analysis (Marathon) outside AI networking.
- Special situations with judgement: spin-offs, index deletions and other forced selling,
  restructurings, post-bankruptcy equities, small-cap neglect.
- Option-implied information for stock selection (implied moves, skew, IV changes, put-call
  parity deviations) even without trading options.
- Instrument choice: when a view should be expressed with stock, ETF, calls, spreads, protective
  structures, cash or nothing.
- Abstention as an explicit, scored decision in single-company research (designed in the Forward
  Research protocol, but not yet scored at scale).
- Non-technology industries as a comparison set for where an individual has better odds.

## 4. Earlier exclusions reconsidered

| Earlier conclusion | Where | Reconsidered view [I] | Why |
|---|---|---|---|
| "Stop more single-stock / text / ML alpha" | Opportunity map, profitability review | **Partly reopen.** Stop mechanical single-stock alpha mining (agree). Reopen *forward, journal-scored, valuation-anchored* single-company research in a few domains, with abstention as the default | The evidence refuted quant implementations, not expectations analysis. A forward journal costs almost nothing and cannot overfit history |
| Options income / vol selling "dominated by A, not recommended now" | Opportunity map | **Keep for income strategies.** Reopen options as information and as a way to express specific views | Covered calls and put writing are equity beta plus a short-volatility premium that can be bought more cheaply or sized more safely (doc 06). But options as information was never assessed |
| Event niches have "high labour per dollar" | Opportunity map | **Weaken.** Agent-assisted reading lowers the labour per event by a large factor [S] | The labour estimate predates agent-assisted research being part of our process. Capacity and evidence limits still apply |
| Engineering lowers costs but gives no edge | Opportunity map | **Keep.** Add: engineering can make a judgement process *measurable* (journals, calibration, base rates), which is how an edge would be discovered or ruled out | A measurement advantage is not a return advantage until the measurements say so |
| Domain expertise "helps at technology/adoption steps, money is lost at expectations/valuation/timing" | Round 3, Case 01 postmortem | **Keep and build on it.** The Phase 6 frameworks put the expectations step first | Case 01 and the Cisco 2000 case (doc 09) both show the failure mode |

## 5. Gaps this round fills, and what it does not

Filled in documents 02-13: opportunity map, valuation and expectations framework, industry
framework, thesis lifecycle (P4.5 design), options mechanism map, data and execution audit,
instrument selection with calculations, five worked cases, source library, adversarial review,
roadmap, decision memo.

Not done, by the brief's scope: no historical strategy search, no parameter fitting, no data
purchase, no trading of any kind, no change to forward records, sealed forecasts, GCP or Phase 5.
Live data probes were not possible from this cloud environment (every market-data host returned
HTTP 403), so data availability claims come from providers' published pages and are marked for
a check from Brian's Mac where it matters (doc 07).
