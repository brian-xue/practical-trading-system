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
`results/p6p7_calcs_rev1.json` and `results/p6p7_calcs_rev2.json`. **Revision 4** (third review)
replaces the E6-1 benchmark (new doc 13), redesigns the E7-2 skill gate, adds whole-contract
sizing and correlated-forecast gates, and restricts option data to sources whose terms allow
storage: see `CORRECTIONS_2026-12-29_REV4.md`. Revision 3 copies of the changed documents are in
`superseded/`; revision 3's calculation output is unchanged in `results/p6p7_calcs.json`.
**Revision 4.1** (review of revision 4) adds pre-declared averages of benchmarks to E6-1 and
20-, 40- and 80-move price-history blends to the E7-2 skill set, after each gap was reproduced;
both cost power, and E6-1 now detects only a very large edge. It also aligns the hourly value of
time and fixes the decision numbering: see `CORRECTIONS_2026-12-29_REV4_1.md`. Revision 4 copies of
the changed documents are in `superseded/`; revision 4's output is unchanged in
`results/p6p7_rev4.json`.
**Revision 5** (review of revision 4.1) withdraws E6-1's 25-of-36 gate, which a copy of a
benchmark could pass, and replaces it with a scaled-error test against every benchmark (new
doc 14, with an end-to-end simulation of the protocol); rescores E6-2 against the benchmarks'
own calls; corrects the options per-year loss, the Alpaca and ThetaData limits and the E7-2
snapshot day; and, in `ai/`, corrects the agent-vote correlation, the cost comparison, the human-AI
design and the experiment schedule. It also prepares the first AI experiments (X1, X2, X6) in
`experiments/ai/`, none run. See `CORRECTIONS_2026-12-29_REV5.md` and
`EXECUTION_CHECKLIST_REV5.md`. Revision 4.1 copies are in `superseded/`; revisions 4 and 4.1
outputs are unchanged.
**Revision 5.1** (2026-12-30) makes the X1, X2 and X6 packages runnable end to end, which
revision 5 claimed and they were not: real-data loaders, OpenAI and Gemini adapters beside
Anthropic, an Anthropic batch path, one crash-safe monthly spending ledger, X1 builder fixes
(statements window, full-text Track A scan, XBRL gold only where it is in the text sent), X2 label
merging and hard negatives, and X6 paid generation. Tests run fixture filings through gold, freeze,
loader, stubbed providers, ledger and scoring. Costs are restated as implemented (doc 06 §0). See
`CORRECTIONS_2026-12-29_REV5_1.md` and `EXECUTION_CHECKLIST_REV5_1.md`; revision 5 copies of the
changed documents are in `superseded/`.
**Revision 5.2** (2026-12-30) fixes seven faults found by walking Brian's own steps with a model
that answers sensibly, and four more in X6: X1's pass rule could be met with no evidence (now an
exact bound, with verdicts meets, fails, not shown or no data; about 48 companies make X1 a screening
stage); an interrupted Anthropic batch can now be collected without paying twice; a correct "no" on
going-concern language scores correct; `make_gold.py` checks every label before writing; periods
and range guidance have a format; X2 labelling is blind (`experiments/ai/x2/label.py`); X6 grading
is blind (`experiments/ai/x6/grade.py`) and an interrupted session resumes; month 1 is X1 only. See
`CORRECTIONS_2026-12-30_REV5_2.md` and `EXECUTION_CHECKLIST_REV5_2.md`; revision 5.1 copies of the
changed documents are in `superseded/` (suffix `_rev5_1`).
**Revision 5.3** (2026-12-30) fixes four gaps found before the X1 lock: output caps now leave room
for the models' thinking (X1 4,000 tokens, X2 1,000), and an answer cut off at the cap is shown,
never scored, with a capped resend of only those items (`--resend-truncated N`); "fails" means the
point estimate on the wrong side of the floor in the protocol, the code and the checklist alike;
guidance_revision is screening only at X1's size, its 2% ceiling unchanged; and the checklist says
what a yes to X1 month 1 commits Brian to. Costs restated over five months (month 1 about $2.46
typical, $4.34 at most). See `CORRECTIONS_2026-12-30_REV5_3.md` and `EXECUTION_CHECKLIST_REV5_3.md`;
revision 5.2 copies of the changed documents are in `superseded/` (suffix `_rev5_2`).
**Revision 5.4** (2026-12-30) answers an independent review of revision 5.3; every finding was
reproduced and confirmed. X1 scoring checks unit dimension, the XBRL fiscal period and that a quote
carries its value; a missing population or a going-concern field with no positives can no longer
pass, and going concern gets recall; repeatability leaves out cut-off pairs and splits consistent
errors from consistent answers. The spending ledger is locked across processes and settles in the
hold's month, and upper bounds count every permitted resend (five months $18.39 typical, $38.07 at
most). For E6, the sign-flip test assumes symmetry and is now descriptive; bounded tests with a
guaranteed level need about 200+ cards (doc 14 §12); the interim is futility only at two thirds.
X2 decisions run in code, X6 stages run separately under a second seal, recorded answers are bound
to their inputs. A small X1 pilot (`../../experiments/ai/x1_pilot/PILOT.md`, about $1.23 typical,
$3.33 at most, 2-3 days) now comes first. See `CORRECTIONS_2026-12-30_REV5_4.md` and
`EXECUTION_CHECKLIST_REV5_4.md`.
**Revision 5.5** (2026-12-30) fixes seven defects from a review of revision 5.4: XBRL facts chosen
by reporting context, the small-model screen on identical document-field pairs, a wrong fiscal
period vetoes, guidance-only range midpoints, issuer and filing deduplication, reports refuse
unsealed or mismatched data, and batch resumes bound to the original requests; Google's Gemini API
is prepaid. See `CORRECTIONS_2026-12-30_REV5_5.md`.
**Revision 5.6** (2026-12-31) fixes five more: value, unit, scale and period errors recorded apart,
a 10-Q's year-to-date cash flow tied to the fiscal-year start, reports that run with missing model
records (still counted as errors), the built sample's exact size and 4/4/4 quotas, and stricter
evidence checks for quantity words, scales and mixed ranges. See `CORRECTIONS_2026-12-31_REV5_6.md`
and `results/p6p7_rev55_review_probe_before_after.txt`.

**Part 2: AI-assisted research** (same day, separate commit). A new Phase 6 direction in `ai/`:
whether AI agents widen the researchable universe, how human and AI judgement compare, an agent
architecture, cost-aware routing, verified model prices, the return needed to pay for each design
at $5k-$100k, a benchmark design and failure modes. Start with `ai/DECISION_MEMO_AI_2026-12-29.md`.
Offline numbers: `scripts/p6_ai_costs.py` writes `results/p6_ai_costs.json` (no API calls).

**Result in one line.** No strategy here earns money today. Cheap forward experiments (a thesis
journal scored against consensus, guidance and simple baselines, and an options-information
archive) can show whether our short-term business forecasts beat simple benchmarks and averages of them.
Revision 5: at 36 cards the journal is a learning record (a large edge passes about one time in
four); 72 cards would test a large edge. The 36-card score comes in about 24-27 months (early 2029
for a January 2027 start).
Earnings move forecasts are now optional and take about 4.5 years. Options are worth more to us as
information than as an income source, and as instruments only in accounts of roughly $50k or more.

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
| `13_FORECAST_BENCHMARKS_REV4.md` | revision 4: three ledgers (business forecast, valuation, investment), horizon-matched benchmarks, data and scoring rules, reverse DCF as a family, dependence between forecasts |
| `CORRECTIONS_2026-12-29_REV4.md` | the third review's findings, their reproduction and a before-and-after table |
| `CORRECTIONS_2026-12-29_REV4_1.md` | revision 4.1: benchmark averages for E6-1, longer-history blends for E7-2, wording fixes, before and after |
| `14_E6_EVALUATION_REV5.md` | revision 5: the E6-1 and E6-2 rules (scaled loss, driver sign-flip test against every benchmark), the review's counterexample, scoring methods compared, end-to-end simulation, cards needed, limitations |
| `CORRECTIONS_2026-12-29_REV5.md` | revision 5: each finding of the review of revision 4.1, its reproduction, what changed, before and after |
| `EXECUTION_CHECKLIST_REV5.md` | revision 5 (superseded by revision 5.1): what X1, X2 and X6 need before they can run |
| `CORRECTIONS_2026-12-31_REV5_6.md` | revision 5.6: the five review findings, before and after, and the tests that fail on revision 5.5 |
| `results/p6p7_rev55_review_probe_before_after.txt` | the reviewer's probe run unchanged on revision 5.5 and on revision 5.6 |
| `CORRECTIONS_2026-12-30_REV5_5.md` | revision 5.5: the seven review findings, before and after |
| `EXECUTION_CHECKLIST_REV5_4.md` | revision 5.4 (current, Google corrected to prepaid in revision 5.6): what changed, the X1 pilot first, the five-month plan with restated upper bounds, Brian's hours, the decision rules, the decisions that need him, known limits |
| `CORRECTIONS_2026-12-30_REV5_4.md` | revision 5.4: each review finding with before and after evidence and the tests that fail on revision 5.3 |
| `results/p6p7_rev54_review_probe_before_after.txt` | the reviewer's probe run unchanged on revision 5.3 and on revision 5.4 |
| `results/p6_ai_costs_rev54.json`, `results/x1_pilot_costs.json` | outputs of `scripts/p6_ai_costs_rev54.py` and `scripts/x1_pilot_costs.py` |
| `results/p6p7_rev54_stats.json` | output of `scripts/p6p7_rev54_stats.py` (E6 counterexamples, level and power of the bounded tests, human-AI design power) |
| `EXECUTION_CHECKLIST_REV5_3.md` | revision 5.3 (superseded by revision 5.4): what changed, the order of work on Brian's Mac, per-run costs with thinking-sized caps and the batch reservations, the five-month schedule, Brian's hours, one decision rule for every floor, what a yes to month 1 commits him to, known limits |
| `CORRECTIONS_2026-12-30_REV5_3.md` | revision 5.3: the four gaps found before the X1 lock, each with before and after and the tests that fail on revision 5.2 |
| `results/p6_ai_costs_rev53.json` | output of `scripts/p6_ai_costs_rev53.py` (caps, per-run typical, upper and batch peak, five-month schedule) |
| `results/p6_rev53_before_after.json` | output of `scripts/p6_rev53_before_after.py` run on the revision 5.2 commit and on revision 5.3 |
| `EXECUTION_CHECKLIST_REV5_2.md` | revision 5.2 (superseded by revision 5.3): what changed, the order of work (free work first, month 1 X1 only), costs, schedule, Brian's hours, decision rules, the decisions that need his yes, known limits |
| `CORRECTIONS_2026-12-30_REV5_2.md` | revision 5.2: the seven faults from the walk-through and four more in X6, each with before and after and the tests that fail on revision 5.1 |
| `results/p6_ai_costs_rev52.json` | output of `scripts/p6_ai_costs_rev52.py` (revision 5.1 per-run costs, month 1 X1 only) |
| `results/p6_rev52_before_after.json` | output of `scripts/p6_rev52_before_after.py` run on the revision 5.1 commit and on revision 5.2 (the same cases scored by each) |
| `EXECUTION_CHECKLIST_REV5_1.md` | revision 5.1 (superseded by revision 5.2): prerequisites, which models can run and each run's cost, the four-month schedule, Brian's hours, what each result decides, the decisions that need his yes |
| `CORRECTIONS_2026-12-29_REV5_1.md` | revision 5.1: each gap in the revision 5 packages, how it was confirmed, what changed, before and after |
| `results/p6_ai_costs_rev51.json` | output of `scripts/p6_ai_costs_rev51.py` (experiment costs as implemented: per run typical, upper and batch peak; runnable models; four-month schedule) |
| `results/p6p7_rev5.json` | output of `scripts/p6p7_rev5.py` (counterexample, E6-1 protocol simulation in 10 worlds, E6-2, agent-vote calibration, options annualisation, E7-2 final-protocol nulls) |
| `results/p6_ai_costs_rev5.json` | output of `scripts/p6_ai_costs_rev5.py` (identical-workload tier comparison, savings by source, monthly costs with and without batch and cache, Gemini price change, experiment costs, $10 schedule) |
| `results/p6p7_rev41.json` | output of `scripts/p6p7_rev41.py` (E7-2 long-history blends and power on both benchmark sets; E6-1 benchmark averages with two and four benchmarks) |
| `results/p6p7_rev4.json` | output of `scripts/p6p7_rev4.py` (reproduction, benchmark simulation, E7-2 scenarios, whole-contract sizing, dependence study) |
| `ai/DECISION_MEMO_AI_2026-12-29.md` | Part 2: AI-assisted research in one page: findings, results against the proposed design, next experiments |
| `ai/01_LITERATURE_REVIEW.md` ... `ai/09_ROADMAP_CHANGES.md` | Part 2: literature, opportunity universe, human-AI framework, architecture, routing, costs and hurdles, benchmark design, failure modes, roadmap changes |
| `results/p6_ai_costs.json` | output of `scripts/p6_ai_costs.py` (prices, architecture costs, hurdles, value of information, audits, correlated agents, sample sizes, experiment costs) |
| `superseded/` | revision 3 copies of docs 07, 08, 12, the memo and this README; revision 4 copies of docs 07, 08, 12, 13, the memo and this README; revision 4.1 copies of docs 12, 13, the memo and this README; revision 5 and 5.1 copies (`_rev5`, `_rev5_1`); earlier AI documents |
| `results/p6p7_calcs.json` | output of `scripts/p6p7_calcs.py` revision 3 (reverse DCF, model-priced instrument sweep, straddles, put writing at model-fair prices, experiment gates including the E7-2 season gate, instrument claim counts, contract and cost tables) |
| `results/p6p7_calcs_rev2.json` | revision 2 output, kept for the record |
| `results/p6p7_calcs_rev1.json` | revision 1 output, kept for the record |

**Code.** `src/pts/research/options_econ.py` (Black-Scholes, reverse DCF, the instrument and
put-writing models) with tests in `tests/test_research_options_econ.py` and `tests/test_p6p7_gates.py`. Rerun the calculations
with `uv run python scripts/p6p7_calcs.py` (about 12 seconds). Revision 4: `src/pts/research/e72_gate.py`,
tests in `tests/test_p6p7_rev4.py`; `uv run python scripts/p6p7_rev4.py` (about 35 minutes; add
`--quick` for a short check). Revision 4.1: `scripts/p6p7_rev41.py` (about 20 minutes; `--quick`
for a short check), tests in `tests/test_p6p7_rev41.py`. Revision 5: `src/pts/research/e61_eval.py`
and `src/pts/research/agent_votes.py`, tests in `tests/test_p6p7_rev5.py`;
`uv run python scripts/p6p7_rev5.py` (about 30 minutes; `--quick` for a short check) and
`uv run python scripts/p6_ai_costs_rev5.py` (seconds, no API calls). AI experiment harness:
`src/pts/ai_eval/` and `experiments/ai/`, tests in `tests/test_ai_eval.py` and (revision 5.1)
`tests/test_ai_eval_e2e.py`, (revision 5.2) `tests/test_ai_eval_rev52.py` and (revision 5.3) `tests/test_ai_eval_rev53.py`, (revision 5.4) `tests/test_ai_eval_rev54.py`, `tests/test_e6_bounded_rev54.py` and `tests/test_x1_pilot.py`;
`uv run python scripts/p6_ai_costs_rev53.py` restates the experiment costs. It refuses any paid call unless a live flag, an environment switch, a monthly cap and a
verified protocol lock are all present.

**Evidence tags.** [E] published fact (checked or not re-checked, as stated), [C] calculation with
stated assumptions, [A] assumption, [I] interpretation, [S] speculation. Case labels in doc 09:
PIT, RETRO, HINDSIGHT RISK, HYPO.
