# Proposed prospective screening protocol, version 2 (future cases only)

Version 2 (proposal), 2026-12-24. Status: **not adopted**; it needs Brian's decision before use.
Version 1 (`SCREENING_PROTOCOL.md`) is kept unchanged as the earlier proposal. This version replaces it
as the proposal under consideration.

Scope is unchanged: future Forward Research cases only. Nothing here touches the existing journal,
scoring rules, amendments or sealed forecasts. Cases 02 and 03 continue under their existing rules.

Evidence labels: [Math] derivation, [Sim] our simulation, [Real] published evidence, [Speculative] our
judgement. Sources: `SELECTION_THEORY.md`, `SELECTION_EXPERIMENTS.md`, `../fusion/FUSION_THEORY.md`,
`../fusion/FUSION_EXPERIMENTS.md`, `../fusion/FUSION_HUMAN_AI.md`, `../m32/capital_results.json`.

## What changed from version 1

| v1 rule | v2 | why |
|---|---|---|
| Examine 20 to 50 candidates | Breadth set by the ratio of estimation noise to the real spread of opportunities, and by how many picks the round feeds (section 5) | The best breadth moves by an order of magnitude with that ratio and with research cost [Math, Sim S1, S5, S8] |
| Two thirds source overlap = one opinion | Record sources and the analysis method; judge independence by where the errors could come from (section 4) | Source overlap is neither necessary nor sufficient for error correlation; a different model on the same evidence can add information [Math, FUSION_THEORY section 9] |
| Every deep-dive needs a new source | Every deep-dive states how it reduces decision-relevant uncertainty: new evidence, an independent analysis, a recalculation, or a competing explanation (section 6) | New information comes from a new error, not necessarily a new document [FUSION_HUMAN_AI section 4] |
| Confirmation weak when correlated | Confirmation by a *more precise* second look is valuable even when correlated; do not try to exploit correlation numerically | The exact posterior gains at r = 0.9, but the gain needs a precisely known correlation; precision differences matter about 20 times more [Sim F2, F3] |

Kept from version 1: recording every candidate including rejects, random audits of rejects, driver tags,
independent human and agent estimates, explicit disconfirming evidence, abstention as a normal outcome.

## 1. Workflow covered

1. The agent screens a set of ideas (size chosen per section 5).
2. A shortlist goes to deeper research.
3. Brian and the agent evaluate shortlisted ideas independently.
4. A few get further attention. Capital stays out of scope until a later phase.

## 2. What to record at screening (one table per round)

One row per candidate examined, rejected ones included:

| field | why |
|---|---|
| id, one-line description, date | the full denominator of ideas tried [Real: Bailey et al.; Carver] |
| economic driver tag(s) | breadth counts drivers, not ideas [Sim S4]; capital per driver matters under fixed capital [Sim A3, C3] |
| screening score and a rough uncertainty (low / medium / high) | precision-aware ranking beats raw ranking when precision varies [Sim S3; fusion F3 heterogeneous precision] |
| base rate with its source | outside view first [Real: Kahneman and Lovallo] |
| main sources (2 to 3 tags) **and method** (e.g. unit model, top-down share, read-through, consensus comparison) | lets later steps say whether a second look uses a different source, a different method, or neither |
| decision: shortlist / reject / audit, with a few words of reason | complete selection record; audits test reasons |

The table is frozen (hashed in a new journal for future cases, separate from the existing one) before
any deeper research. Corrections are appended, never edited.

## 3. Random audit of rejected ideas (unchanged)

Two rejected candidates per round, chosen with a seed derived from the frozen table's hash. Each gets a
one-paragraph view and one resolvable question. Weight audited outcomes by (number rejected / number
audited) to estimate what the screen misses. About 20 audits after 10 rounds: enough to see a large
screening failure, not a small one [Speculative].

## 4. Independence in evaluation

1. **Order** (unchanged). The agent's estimate is sealed before Brian forms his; Brian records his before
   seeing the agent's. [Real: Lorenz et al. 2011]
2. **Record source and method for each estimate.** No overlap threshold. Instead each evaluator writes one
   line: *what would make my estimate wrong in a way the other's would not be?* If neither can answer,
   treat the pair as one opinion. [Math: only error correlation matters; Real: Kim et al. 2025 on
   correlated model errors]
3. **Named shared inputs.** List any assumption both rely on (an industry growth rate, a consensus
   number). Check each once, directly; agreement does not test it. [Math: equal-loading shared error
   cannot be cancelled]
4. **Combination.** Average the two estimates by default. If one evaluation is clearly more detailed on
   this case (it did a bottom-up model; the other did not), lean toward it, but with a weight between
   0 and 1. **No negative weights and no correlation-based weighting** until there are at least a few
   hundred resolved paired cases. [Sim F2, corrected 2026-12-24: in that simulated world, fitted
   covariance-based weights first beat the better source alone between 20 and 50 resolved forecasts
   when outcome noise equals the spread of true edges, and between 100 and 500 when it is three times
   that spread; the gain was 0.1% to 0.4% of round value. F3: correlation drift turns the optimal rule
   into a loss. The "few hundred" here is a judgement that adds margin for drift and for noisier real
   outcomes, not a simulated threshold.]
5. **Disagreement.** A large disagreement triggers a search for its cause (a misread number, different
   horizon or definition), not a split-the-difference. Record both views anyway: the spread of
   disagreements across cases estimates the combined error without outcome data. [Math, FUSION_HUMAN_AI
   section 3]
6. **Pivot question (optional, one line each).** Before comparing, each evaluator writes what they expect
   the other to conclude. A view that differs from the expected consensus carries the private part of
   the information. [Real: Palley and Soll 2019; Speculative for a two-person setting]

## 5. Breadth versus depth (replaces the fixed 20 to 50)

The right breadth depends on three things, all of which the audits and outcomes will start to measure:

* **Noise-to-spread ratio** s/τ: how wrong a screening score usually is, compared with how much real
  opportunities differ. Reliability is B = τ²/(τ² + s²). [Math, SELECTION_THEORY section 1]
* **Picks per round** k: more picks can pay for more breadth [Sim S8].
* **Cost per candidate examined** relative to edge, and whether a fixed research budget is spread
  thinner as breadth grows [Sim S5].

Guidelines with reference numbers (τ = s, research cost 0.02 edge units per candidate):

| situation | guideline | evidence |
|---|---|---|
| screen reliability unknown (start) | 20 to 30 candidates for one or two picks, about 50 for five | [Sim S8: net peaks at N ≈ 20 for k = 1, 50 to 100 for k = 5] |
| scores very noisy (s/τ ≥ 2: e.g. audits find rejects do about as well as picks) | fewer candidates, more effort each; consider abstaining | [Math 2.2: breadth adds mostly noise when B is low] |
| scores informative (s/τ ≤ 0.5) and cheap | breadth pays; 100+ is fine | [Math: winner's curse share (1−B)/B small] |
| fixed total research time | stop adding candidates when attention per candidate would fall below what makes the score meaningful; with τ = s₁ and 20 units, the pick's quality peaks near N = 20 | [Math 2.2, Sim S5] |
| many candidates share one driver | count drivers, not ideas; widen across drivers before within | [Sim S4] |

Breadth is revisited after every 10 rounds using audited rejects versus shortlisted outcomes: if picks
beat rejects by a wide margin, the screen is informative and breadth can grow; if not, it should shrink.

## 6. When deeper research is worth doing (replaces "must add a new source")

Before a deep-dive, write four lines (from FUSION_HUMAN_AI section 6):

1. **Decision it could change.** Which plausible finding would move the estimate across the action line?
   If none, do not do it. [Math: value of information is zero for results on the same side of the line]
2. **Current noise on this case.** A candidate that topped a broad screen probably has a large positive
   error; more noise means a precise second look is worth more. [Math; Sim F3 heterogeneous precision,
   +0.87 per round vs +0.04 for correlation cancellation]
3. **Mechanism of new information**, one of: a new primary source; an independent analysis with a
   different method; a blind recalculation of the key numbers; a test of a named competing explanation.
   "Reading more about it" does not qualify. The same agent repeating its analysis with the same context
   counts as low value [Real: Kim et al. 2025].
4. **Cost and decay.** If the edge decays within weeks, prefer acting or abstaining on the screen
   [Sim S7: with decay 0.1, quadrupling research lowered net value 8.81 → 8.69].

Each deep-dive also writes down, before starting, what finding would make us drop the idea (kept).

## 7. Abstention (kept, with one added trigger)

Triggers: the spread of scores looks no wider than their stated uncertainty (nothing real to find,
[Sim S2 zero edge]); the best candidate's shrunk edge is below its cost; all shortlisted ideas share a
driver already covered. **Added:** the only remaining reason to proceed is that the human and the agent
agree, and section 4 item 2 found no independent error mechanism.

Abstention has a cost when real opportunities exist [Sim S2 sparse]; audits show whether we abstain too
often.

## 8. Feedback loops

* Log each evaluator's estimate after every exchange. A drift in one direction with no new resolved fact
  is a flag. [Real: Lorenz et al.]
* Count rounds a hypothesis has appeared in and what new information mechanism (section 6 item 3) each
  round added. A third appearance with none requires a written reason. (Replaces "no new source".)
* Once per round, the agent writes the strongest case against the leading idea before Brian sees the
  agent's view (kept).
* Every 10 rounds, compare shortlisted outcomes with audited rejects (kept).

## 9. What this protocol does not do

It does not size positions, trade, change the existing journal or scoring, or claim the screen has
skill. It makes the selection record complete enough for skill, or its absence, to be measured.

## 10. Decisions for Brian

1. Adopt version 2 for future cases, a reduced version, or neither.
2. If adopted: confirm 2 audited rejects per round, and whether the optional pivot question (section 4
   item 6) is worth the extra line.
3. Keep screening tables in a new Drive journal (proposed); hashes stay out of the public repository
   unless you decide otherwise.
