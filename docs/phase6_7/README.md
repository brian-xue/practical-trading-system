# Phase 6 and Phase 7 — Security selection and options research

Branch `research/phase6-7-selection-options`, 2026-12-29. Desk research, small analytical
calculations and source checks only: no market data downloaded, nothing fitted to historical
returns, no paid data, no paper or live trading. The Phase 5 shadow system, the GCP deployment,
the forward records (D-0, H-E2, Track A journal) and the sealed Track A forecasts are untouched.

Start with `DECISION_MEMO_2026-12-29.md`. **Revision 2** (same day, after review) corrects the
fair put price, the worst-month figure, the instrument-choice claims, the experiment gates, the
timing and the source checks, and adds a Track A contamination rule: see
`CORRECTIONS_2026-12-29.md`. **Revision 3** (second review) redesigns the E7-2 pass mark for
shared earnings-season shocks, defines the option-implied forecast, and corrects the call-versus-stock
sentence: see `CORRECTIONS_2026-12-29_REV3.md`. Earlier calculation outputs are kept as
`results/p6p7_calcs_rev1.json` and `results/p6p7_calcs_rev2.json`.

**Result in one line.** No strategy here earns money today. Three cheap forward experiments (a
scored thesis journal, an options-information archive and earnings move forecasts against implied
moves) can show whether our research produces views the market has not priced, if the effect is
large: the journal's first look in about 15 months and its final score in about 24-26 months (end
of 2028 for a January 2027 start), the earnings forecasts after 12 seasons, about three years. Options are worth
more to us as information than as an income source.

| File | Contents |
|---|---|
| `DECISION_MEMO_2026-12-29.md` | five directions, three first experiments, reasoning, uncertainties, disagreements with earlier conclusions |
| `01_EXISTING_RESEARCH_GAP_ANALYSIS.md` | what earlier stages tested, implementation versus hypothesis failures, never-investigated areas, exclusions reconsidered |
| `02_SECURITY_SELECTION_OPPORTUNITY_MAP.md` | families A-F, four promising directions with all eleven fields, account-size feasibility, where competition is too strong |
| `03_FUNDAMENTAL_VALUATION_FRAMEWORK.md` | what makes a stock worth buying; reading the price; scenarios; variant view; turnarounds; growth versus return |
| `04_INDUSTRY_SUPPLY_CHAIN_FRAMEWORK.md` | value-chain mapping, bottlenecks, capital cycle, second-order effects, substitution, industry comparison, domain expertise |
| `05_THESIS_LIFECYCLE_DECISION_FRAMEWORK.md` | thesis card, updating, position decisions, opportunity versus impairment, scoring (P4.5 integrated) |
| `06_OPTIONS_STRATEGY_MECHANISM_MAP.md` | return sources, pricing concepts, strategy tables, high-win-rate tails, which strategies deserve work |
| `07_OPTIONS_DATA_EXECUTION_FEASIBILITY.md` | free and paid option data, quality issues, contract size, costs, broker and tax rules |
| `08_INSTRUMENT_SELECTION_FRAMEWORK.md` | forecast to instrument decision; stock, ETF, calls, spreads, protection, cash; timing; options as information |
| `09_WORKED_CASE_STUDIES.md` | Arista 2024, Chipotle 2017, Tesla S&P inclusion 2020, Cisco 2000, three hypothetical option losses |
| `10_SOURCE_LIBRARY.md` | academic and practitioner sources with links, dates, evidence quality and bias notes |
| `11_FAILURE_MODES_ADVERSARIAL_REVIEW.md` | failure modes by direction, answers to the critical questions, the case against the whole programme |
| `12_EXPERIMENTAL_ROADMAP.md` | E6-1 to E6-5 and E7-1 to E7-4 with designs, gates with false-pass rates and power, stopping rules, costs, timing and the Track A rule |
| `CORRECTIONS_2026-12-29.md` | the eight review findings on revision 1 and what changed |
| `CORRECTIONS_2026-12-29_REV3.md` | the second review's findings on revision 2 and what changed |
| `results/p6p7_calcs.json` | output of `scripts/p6p7_calcs.py` revision 3 (reverse DCF, model-priced instrument sweep, straddles, put writing at model-fair prices, experiment gates including the E7-2 season gate, instrument claim counts, contract and cost tables) |
| `results/p6p7_calcs_rev2.json` | revision 2 output, kept for the record |
| `results/p6p7_calcs_rev1.json` | revision 1 output, kept for the record |

**Code.** `src/pts/research/options_econ.py` (Black-Scholes, reverse DCF, the instrument and
put-writing models) with tests in `tests/test_research_options_econ.py` and `tests/test_p6p7_gates.py`. Rerun the calculations
with `uv run python scripts/p6p7_calcs.py` (about 12 seconds).

**Evidence tags.** [E] published fact (checked or not re-checked, as stated), [C] calculation with
stated assumptions, [A] assumption, [I] interpretation, [S] speculation. Case labels in doc 09:
PIT, RETRO, HINDSIGHT RISK, HYPO.
