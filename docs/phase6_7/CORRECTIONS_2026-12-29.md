# Corrections to the Phase 6/7 research round, 2026-12-29 (revision 2)

Revision 1 is commit 4250bb5. A review of it found eight problems. This note lists each finding,
what we checked, and what changed. Nothing was started: no experiment, collector, journal entry or
trade. The sealed Track A forecasts, the forward records, Phase 5 and the GCP system are untouched.
Revision 1's calculation output is kept as `results/p6p7_calcs_rev1.json`; revision 2's is
`results/p6p7_calcs.json` (key `experiment_gates` is new). Rerun with
`uv run python scripts/p6p7_calcs.py`.

## Summary of what changes for decisions

- **Directions.** The same five, but numbers 4 and 5 swap: the instrument-choice rule moves up to
  4 and is reworded (its revision 1 wording was false); spin-offs move to 5 because a one-year
  forward cohort cannot test them.
- **Experiments.** E6-1 (with E6-2) and E7-1 stay. **E7-2, earnings move forecasts against
  implied moves, replaces E6-3 as the third**, because it is the only Phase 6/7 forward test with
  useful power. E6-3, the spin-off cohort, becomes an optional descriptive record.
- **Put selling** looks worse than revision 1 said: at the model's own fair price it trails both
  the index and the index held at the same exposure.
- **Timing.** The thesis journal's final score comes about 24-26 months after the start (end of
  2028 for a January 2027 start), not within 12-18 months.

## 1. The experiment gates were weak against luck

**Finding.** The pass marks in doc 12 would often pass a process with no skill.

**Checked** [C] (exact binomial; `experiment_gates` in the JSON):

| Gate | Revision 1 | False pass with no skill | Revision 2 |
|---|---|---|---|
| E6-1 variant accuracy, 30 cards | at least 18 closer (60%) | 18.1% | at least 20 of 30 effective cards: false pass 4.9%; power 29% / 51% / 73% / 89% / 97% at a true 60 / 65 / 70 / 75 / 80% hit rate; 80% power needs about 72% |
| E6-2 differing technical calls, 8 calls | at least 6 correct | 14.5% | descriptive below 20 calls; at 20, pass at 15 or more (false pass 2.1%; power 42% at 70%, 80% at 80%) |
| E6-3 spin-off cohort | cohort above +3% or picked half ahead by 5% | 52-66% | demoted: cohort standard error 5.5-12.9%, a 5%-false-pass threshold sits at +9% to +21%, 80% power needs a 14-32% effect; a 5% effect needs about 437 spin-offs |
| E7-2 earnings move forecasts | "stop after 40 events if no gain" | not stated | paired per-event log-score difference, clustered by company, one-sided p < 0.05 at 80 events; detects about 0.39 / 0.28 / 0.23 standard deviations at 40 / 80 / 120 events |

E6-1's interim futility rule (stop at 20 resolved cards if 9 or fewer were closer) wrongly stops a
real 60% hit rate 12.8% of the time. Cards that share a driver and resolve in the same month now
count as one effective card, as in the Track A protocol. Doc 12 states every gate with its
false-pass rate and power, and says plainly that E6-1 is a pilot that can find a large effect but
will usually miss a modest one. Doc 11 and the memo say the same.

## 2. Timing was understated

**Finding.** The memo and README said the experiments would show a result "within about 12-18
months". E6-1 writes cards over about 12 months and each resolves 12 months later.

**Changed.** Doc 12 has a corrected timeline: E7-2 judged at 80 events about 12-15 months after
the start; E6-1 first scored look about 15 months after; interim at 20 resolved cards about 16-20
months; final score about 24-26 months (end of 2028). The memo, README and doc 04 now say this.

## 3. The "fair" put price was too high

**Finding.** Revision 1 priced the put at the variance-matched implied volatility of 17.05% and
called that fair. The model's own risk-neutral price is lower.

**Checked** [C]. `jump_index_put_price` prices the one-month at-the-money put by Monte Carlo under
the model's risk-neutral measure (jump probability kept, drift set to the risk-free rate, four
million paths): price 1.677% of spot (Monte Carlo standard error 0.0015%), implied volatility 16.0%, against
1.798% at 17.05%. A test checks this. At the model-fair price a monthly put seller's median
compound growth is 4.3% a year, against 5.7% for the index and 5.2% for the index held at the same
average exposure; probability of trailing cash over 20 years 47% against 35% and 28%. The seller
matches the exposure-matched index at an implied volatility of about 16.7% and the full index at
about 17.0%.

**Changed.** Doc 06 §3.5 has a new table and a section "What fair means"; the memo's sentence
that put selling "roughly matches the index" at fair pricing is withdrawn.

## 4. The worst-month figure was misleading

**Finding.** The −36% worst month is the single worst of 960,000 simulated months, and the index's
own single worst month in the same run is −38%.

**Changed.** Doc 06, doc 11 and the memo now report the 1% CVaR (the mean of the worst 1% of
months): −16.8% for the put seller at fair price, −18.7% for the index and −8.5% for the index at
the same exposure. The seller's tail is about twice that of an index position with the same
exposure, which is the fair comparison.

## 5. The instrument-choice claims were false

**Finding.** Revision 1 said that "with no view the ETF always won" and that "a call beat the
stock only when the catalyst fell inside the expiry and implied volatility was at or below fair".
The reviewer also found that the flat variance-matched volatility underprices calls (the 120 call
at 12.62 against about 13.05 under the model).

**Checked** [C]. `model_option_price` now prices every option under the model's risk-neutral
measure, and the sweep uses that price scaled by the IV ratio (`best_with_flat_variance_matched_iv`
is kept for comparison). Results over 96 cells:

- IV ratio 0.9 (options 10% below fair): the out-of-the-money call won all 24 cells, including all
  6 with no view. That is a volatility bet, not a stock view.
- Ratio 1.0: with no view the ETF won 6 of 6; with a view the call won 15 cells and the ETF 3.
- Ratios 1.2 and 1.5: no call beat the stock in any cell.
- Model pricing changed the best instrument in 5 cells relative to flat pricing, all between the
  stock and a protective put or collar.
- With the thesis right and the stock up, an at-the-money call still lost money 23-34% of the time
  and an out-of-the-money call 35-62%.

**Changed.** Doc 08 §3 reports the model-priced results and withdraws the two claims; doc 08's
decision rules note what the model does and does not support; the memo's direction 4 and doc 11
are reworded. The `fair_implied_vol` docstring now says that variance matching misprices other
strikes.

## 6. Smaller errors

- **Doc 08, CVaR below −100%.** Revision 1 said a CVaR below −100% of premium is "premium plus
  costs". It is the forgone cash return on the money not spent on the option (returns are measured
  against the account). Corrected.
- **`evaluate_instruments` docstring.** It described the exit spread wrongly. It now says an option
  with value at expiry is closed at intrinsic value less the half-spread and commission.
- **Doc 10, Gao, Xing and Zhang.** Revision 1 said the straddles are "sold just before the
  announcement". The abstract says they are bought three days before and held to the announcement
  date. Corrected (doc 06 already said "held through it").

## 7. Sources, fund letters and repositories

**Finding.** Revision 1 left 14 sources not re-checked, read no fund letters and audited no
repositories, though the brief asked for these.

**Done** (all retrieved 2026-12-29; doc 10):

- Re-checked: Goyal and Saretto; Cao and Han; Boyer and Vorkink; Dubinsky, Johannes, Kaeck and
  Seeger; Cremers and Weinbaum; Xing, Zhang and Zhao; An, Ang, Bali and Cakici; Cooper, Gulen and
  Schill; Cusatis, Miles and Woolridge (which turns out to say the gains were limited to firms in
  takeover activity); McLean and Pontiff (secondary summary); *Capital Returns*; Greenblatt; Sinclair's
  *Positional Option Trading*; Damodaran's implied-premium page; Option Alpha, Robot Wealth and
  QuantStart home pages. The papers were checked at the abstract or publisher page, so effect sizes
  in their tables are not verified; doc 10 marks these "checked (abstract)".
- Fund letters read: Berkshire Hathaway 2024, Oaktree "On Bubble Watch", Pershing Square Holdings
  2024 annual report, Fundsmith 2024.
- Failure postmortems: OptionSellers.com (2018) and Allianz Structured Alpha (SEC 2022).
- Repository audit of eight projects (QuantLib, py_vollib, vectorbt, yfinance, Lean, OpenBB,
  optopsy, zipline-reloaded): licence, activity and fit. None changes the plan.
- Not reached: Moontower's post and Bloomberg's OptionSellers article (paywalls); Consilient
  Observer, Quantpedia, Alpha Architect and Flirting with Models (not re-fetched); Sinclair's
  *Volatility Trading* (located only); OpenBB's free option providers; the last fifth of the
  Pershing report.

None of the re-checks changed a conclusion. The Cusatis finding weakens the spin-off case a
little further, consistent with demoting E6-3.

## 8. Keeping Track A uncontaminated

**Finding.** The experiments could put agent-written views on Track A topics in front of Brian
before he submits his own forecasts.

**Checked.** No document in `docs/phase6_7` contains an agent forecast, base rate or view on
Broadcom's AI revenue or guidance or on 2027 hyperscaler capex; doc 04 mentions those topics only
structurally.

**Changed.** Doc 12 principle 6 and the memo add a rule: until Brian submits Case 03 (due
2027-01-25) and Case 02 (due 2027-02-28), no E6-1 card or E7-2 forecast on Broadcom, Microsoft,
Alphabet, Amazon or Meta; cards on other companies that depend on hyperscaler capex use only
Brian's own figure or a public consensus figure he chooses; E7-1 may archive those names' option
data but shows no agent-derived view on them; the sealed agent forecasts are never revealed. Each
restriction lifts for its case after his submission.

## Files changed

`DECISION_MEMO_2026-12-29.md`, `README.md`, docs 02, 04, 06, 08, 10, 11, 12, this note,
`results/p6p7_calcs.json` (regenerated), `results/p6p7_calcs_rev1.json` (new copy of revision 1),
`scripts/p6p7_calcs.py`, `src/pts/research/options_econ.py` and
`tests/test_research_options_econ.py` (five new tests). Docs 01, 03, 05, 07 and 09 are unchanged.
Full test suite: 1,448 passed; ruff clean.
