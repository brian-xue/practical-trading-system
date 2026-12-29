# 04 Industry and supply-chain research framework

Phase 6/7 research round, revision 2, 2026-12-29 (timing wording only; see
CORRECTIONS_2026-12-29.md). Tags: [E] published measurement, [C]
calculation, [A] assumption, [I] interpretation, [S] speculative.

## 1. Why industry work, and where it fails

Industry research is where Brian's background (data center networking, RDMA, AI cluster
communication, programmable switches, DPUs, distributed systems) could plausibly give him a better
view than the market. Case 01 tested that once, retrospectively: his technical judgements about
Ethernet versus InfiniBand were correct, but they were also the consensus, and the money in the
case depended on something else (which suppliers captured the demand, and at what valuation) [I].

So the framework puts **value capture** and **expectations** around the technology question,
not after it.

## 2. The method

### 2.1 Map the value chain before modelling demand

For the industry in question, list every layer between end demand and raw input, and for each
layer:

| Field | Example (AI back-end networking) |
|---|---|
| Who supplies it, with approximate share | Switch silicon: Broadcom, NVIDIA, Marvell, in-house; switch systems: Arista, NVIDIA, Celestica (white box), Cisco, Juniper/HPE |
| Who chooses | Hyperscaler network architects; NVIDIA reference designs for smaller clouds |
| Switching cost | Software stack, operational tooling, qualification cycle |
| Pricing power | Concentration, substitutability, share of the customer's total spend |
| What a unit of end demand is worth to this layer | Switch dollars per GPU deployed |
| Capacity and lead time | Wafer starts, optics capacity, power and site lead times |

Case 01's main lesson: the 2025 Ethernet share of AI back-end was large, but about half went to
NVIDIA Spectrum-X and to Celestica white boxes, and Arista was third (Dell'Oro, as reconstructed in
Case 01 Phase B) [E, from Case 01 Phase B; not re-checked here]. A demand model without this map
would have assigned the winning technology's revenue to the wrong company.

### 2.2 Find the bottleneck and the margin

The layer that is scarce captures margin; the layer that is plentiful competes it away. At any
time ask: which input has the longest lead time and the fewest suppliers? In AI infrastructure
since 2023 the answers have moved: accelerators, then advanced packaging, then high-bandwidth
memory, then power and sites [I]. A bottleneck is an investment only if the price does not already
assume it persists (doc 03, step 1).

### 2.3 Capital cycle

Marathon Asset Management's approach (Chancellor, ed., *Capital Returns: Investing Through the
Capital Cycle*, Palgrave Macmillan, 2016) [E, book details checked]: high returns attract capital;
new capacity arrives with a lag; returns fall. The investor's job is to watch supply, not demand:
industries where capital is leaving and consolidation is happening, and avoid industries where
everyone is raising capex. The asset growth effect (Cooper, Gulen and Schill, JF 2008: firms that
grow total assets fastest earn lower subsequent returns) is the systematic cousin [E, not
re-checked].

For AI infrastructure this cuts against simple enthusiasm: hyperscaler capex guidance (our Case 03
forward topic) is the demand signal for suppliers *and* the supply signal for the AI service market.
Both readings must be in a thesis.

### 2.4 Second- and third-order beneficiaries

When a demand story is consensus, first-order beneficiaries are usually priced. Look one or two
layers out: suppliers to the suppliers, enablers (power equipment, cooling, test and measurement),
and those whose costs fall. Cohen and Frazzini ("Economic Links and Predictable Returns", JF 2008)
show that news about a major customer predicts supplier returns with a lag [E, checked abstract;
the abstract gives no return magnitude]. This effect is old, published and probably weaker now
(McLean-Pontiff), but the idea of following news along disclosed customer links is cheap to apply
by hand.

Second-order names have their own risk: they are usually more cyclical and more exposed to a
pause in capex than the first-order winners.

### 2.5 Substitution and technology transitions

Every technology thesis has a substitution threat: copper vs optics, pluggable vs co-packaged
optics, merchant vs custom silicon, Ethernet vs InfiniBand vs proprietary fabrics, air vs liquid
cooling. For each:

- What is the cost and performance crossover, and what moves it?
- Who decides, and how long is the qualification cycle?
- Who wins in each outcome? Is there a company that wins in both (a "both-sides" exposure)?
- What would we see early (design wins, standards decisions, conference papers, job postings)?

Brian's comparative advantage is here: judging crossovers and adoption timing from engineering
first principles. The risk is that adoption timing is exactly where engineers tend to be early
(Exploration Round 3: optics head-fakes, Wolfspeed) [I].

### 2.6 Secular versus cyclical

A secular trend can contain violent cycles (semiconductors, memory). Separate the long-run share
of the profit pool (secular) from the inventory and capex cycle (cyclical). Memory is the clearest
example: DRAM and HBM prices swing with capacity additions even while AI demand grows (Track A
watchlist) [I].

## 3. Where does an individual have better odds? A comparison across industries

The table compares industries on the factors that decide whether a small, part-time investor can
know something the price does not reflect [I, judgement, not measured].

| Industry | Domain edge for Brian | Analyst crowding | Information complexity | Capital cycle visible? | Overall |
|---|---|---|---|---|---|
| Large-cap AI infrastructure (NVIDIA, Broadcom, hyperscalers) | High on technology | Extreme | High | Yes, but consensus | **Poor**: edge mostly priced |
| Mid- and small-cap networking, optics, test, power and cooling suppliers | High | Moderate | High | Yes | **Best fit** |
| Semiconductor equipment and materials | Medium | High | High | Yes | Moderate |
| Memory (DRAM, HBM, NAND) | Medium | High | Medium; cycle-driven | Yes, very | Moderate; a capital-cycle exercise |
| Software / SaaS | Low-medium | High | Medium | Weak | Poor |
| Small-cap industrials, niche B2B manufacturers | Low | Low | Medium | Yes | Moderate: less crowded, but no domain edge |
| Utilities and power equipment (AI power demand) | Medium (data-center power) | Moderate | Medium; regulated | Yes | Moderate |
| Energy, shipping, commodities | Low | Moderate | Cycle-driven | Yes, very | Capital-cycle only |
| Banks, insurers | Low | High | High (accounting) | Partly | Poor fit |
| Biotech | Low | High | Very high (binary) | No | Poor fit |
| Consumer brands, restaurants | Low | High | Low; observable | Partly | Event and turnaround cases only (doc 09 case 2) |

The best fit is where technical judgement meets less analyst coverage: smaller suppliers in the
AI infrastructure chain. That is also where spreads, volatility and fraud risk are higher.

## 4. Can technical domain expertise translate into economic advantage?

**Arguments for [I].**
- It speeds up and improves judgements about crossovers, adoption and which architecture wins.
- It lets one person read technical material (standards, conference papers, design documents)
  that generalist analysts summarise from the companies.
- It is most valuable early, before technical outcomes become consensus, and in small companies
  where coverage is thin.

**Arguments against [I].**
- Large-cap technology outcomes become consensus quickly; sell-side and buy-side employ engineers.
- The money is lost at the expectations and value-capture steps, not at the technology step (Case
  01; Cisco 2000; doc 09).
- Engineers tend to be early. A correct view that arrives two years before the market wastes
  capital and patience, and in options it is fatal (doc 08 §3.3).

**What would show an advantage.** In a forward journal, Brian's technical calls should be correct
*and* not reflected in consensus at the time (measured by sell-side estimates or price-implied
paths), more often than a generalist base rate. That is the purpose of experiment E6-2 (doc 12).

## 5. Abandonment

Stop industry-led stock selection in a domain if, over the E6-1 journal (first scored look about
15 months after the start, final score about 24-26 months after; doc 12), the
technical calls are right but the price-implied comparison shows they were already consensus in
most cases (more than two thirds), or if value-capture calls (which company wins) are no better
than assigning share in proportion to current share.
