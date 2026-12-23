# Phase 3 Design Amendment, 2026-12-23

Amends the Phase 3 Preparation documents uploaded on 2026-12-23 at about 17:24 UTC. Those documents are left unchanged; this amendment is the record of what changed and why. Where they disagree, this amendment wins.

Labels: [C] calculation, [I] judgement, [A] assumption.

## 1. Kelly sizing: invested weight vs capital at risk

### 1.1 The error

PHASE3_POSITION_SIZING.md §2 and §3 used the betting formula f* = p − (1−p)/b and reported "half-Kelly gives 2.5%". It then compared that 2.5% with a loss-cap size of "2% of capital" and took the smaller one.

The two numbers measure different things:

- f* from the betting formula is the **fraction of capital at risk**: what is lost if the bad outcome happens.
- The loss-cap size w_loss = B / L is an **invested weight**: the fraction of capital put into the asset.

Taking the minimum of a capital-at-risk number and an invested weight is a unit error. The §3 conclusion (2%) survives by chance, because the correctly converted Kelly weight is larger, but the reasoning was wrong.

### 1.2 The correct derivation (verified)

Asset return is +u with probability p and −d with probability 1 − p. Invest weight w, hold the rest in cash at zero return. Expected log growth:

G(w) = p log(1 + w u) + (1 − p) log(1 − w d)

Set G′(w) = 0:

p u / (1 + w u) = (1 − p) d / (1 − w d)
p u (1 − w d) = (1 − p) d (1 + w u)
w (p u d + (1 − p) d u) = p u − (1 − p) d
w* = [p u − (1 − p) d] / (u d) = **p/d − (1 − p)/u**

G is concave on its domain, so this is the maximum. [C] I checked it with a grid search over w ∈ [0, 1] in steps of 10⁻⁵: the maximum is at w = 0.33333.

Link to the betting formula: with b = u/d, the capital at risk is w* × d = p − (1 − p)/b. So the old formula was right for capital at risk and wrong for invested weight.

### 1.3 The example, corrected

p = 0.525, u = d = 0.15:

| Quantity | Value | Meaning |
|---|---|---|
| Full-Kelly invested weight | 33.33% | Fraction of capital in the asset |
| Half-Kelly invested weight | 16.67% | Fraction of capital in the asset |
| Half-Kelly capital at risk in the −15% outcome | 2.5% | 16.67% × 15% |
| Maximum possible loss of the half-Kelly position | 16.67% of capital | If the asset goes to zero (long-only, no leverage) |

[C] At p = 0.60 (the unshrunk input in the old example), w* = 133%. Long-only and no-leverage rules cap it at 100%, which shows how quickly unshrunk edges reach the constraint.

### 1.4 The §3 illustration, restated in one unit

Using invested weights only:

- Loss cap: B = 0.5% of capital, scenario loss L = 25% → w_loss = **2% invested**, 0.5% of capital lost in that scenario.
- Edge cap: half-Kelly on the shrunk edge → **16.67% invested**.
- Smaller: 2% invested.

The old example also mixed two payoff models: a −25% gap scenario for the loss cap and a ±15% binary for Kelly. A real sizing record has to use one return model per position.

### 1.5 Scope

No Kelly sizing is implemented in M1–M2. M3 and later use the corrected formula, and every sizing output states its unit.

## 2. Four loss and exposure terms

These terms are used, with these meanings, in documents, interfaces and tests from now on.

| Term | Definition | Example (2% invested, long-only) |
|---|---|---|
| Invested weight | Market value of the position ÷ portfolio equity | 2% |
| Capital at risk (scenario) | Loss in a named scenario, as a share of equity | 0.5% in the "−25% gap" scenario |
| Scenario loss | Loss under a stated hypothetical move. A stress test, not a bound | −25% gap → 0.5% of equity |
| Maximum possible loss | The largest loss the position can produce under its contract terms | 2% of equity (price to zero). Unbounded for a short; not applicable here |

Two corrections follow from the table:

- PHASE3_POSITION_SIZING.md §3 said ten such positions "would risk at most about 5% of capital on simultaneous bad cases". The 5% is a **scenario loss**. The maximum possible loss of ten 2% long positions is 20% of equity.
- PHASE3_RISK_MANAGEMENT.md §1 used "plausible maximum loss". It should read "scenario loss" with the scenario named. A 25% adverse move does not establish that the maximum possible loss is 25%.

## 3. Signal eligibility is separate from allocation

### 3.1 The error

PHASE3_VALIDATION_PLAN.md test S1 expected an allocator to "give more to positive, nothing to negative" expected returns, and S10 expected it to "recognize there is nothing to do". An inverse-volatility or equal-weight allocator cannot know an asset's expected return. Volatility says nothing about sign or size of edge.

### 3.2 The corrected pipeline

1. **Signal layer** produces, per sleeve and date, an eligibility mask (and in later milestones, expected returns or scenarios).
2. **Eligibility policy** turns signals into the set of assets the allocator may hold. It is written per sleeve and recorded with the sleeve.
3. **Allocator** distributes the sleeve budget across eligible assets. It sees only eligibility and causal market data (for example, trailing volatility).
4. **Constraints** cap the result; any capital not allocated stays in cash.

### 3.3 The four validation cases replacing S1 and S10

| Case | Allocator input | Expected behaviour | What is measured |
|---|---|---|---|
| V-a No eligible signals | Empty mask | 100% cash for that sleeve | Exact: weight = 0, no trades, no costs |
| V-b Explicit zero or negative expected returns | Expected-return estimates supplied | Follow the sleeve's written eligibility policy (default: ineligible if ≤ 0) | Exact policy compliance. Only rules that consume expected returns are tested here; none exist in M2 |
| V-c Hidden zero-edge signals | Noisy eligibility from signals whose true expected return is 0. Truth not shown | No expectation that the allocator detects the zero edge | Turnover, cost drag, distribution of losses vs cash and vs equal weight |
| V-d Valid positive-edge signals | Eligibility from signals with a real synthetic edge. Truth not shown | Different allocators distribute capital differently | Capital distribution, net growth, drawdown, turnover |

Synthetic ground truth (true means, true correlations, true signal strength) is kept in the test fixture and never passed to the allocator, unless an experiment states that it is.

## 4. Positions can carry several economic drivers

### 4.1 The error

PHASE3_RISK_MANAGEMENT.md §5 gave each position **one** primary cluster tag. A semiconductor position can depend on AI capex, the semiconductor cycle, cloud financing, networking and interest rates at once. A single tag hides overlaps.

### 4.2 The corrected rule

- Each asset carries a set of binary driver tags (an exposure matrix: assets × drivers, entries 0 or 1). Tags may overlap.
- Each driver can have its own exposure limit: the sum of invested weights of assets tagged with that driver ≤ limit.
- All driver limits must hold at once. An asset with three tags counts in full against all three.
- Scenario losses for different drivers are reported per driver. They are **not** summed into one portfolio loss, because the same position appears in several drivers. A combined scenario loss must be computed from a joint scenario that moves each asset once.

M2 implements driver limits on invested weight with binary tags. Scenario-loss limits by driver belong to M3 or later.

## 5. Where each correction lands

| Correction | Document affected | Implementation |
|---|---|---|
| 1 Kelly units | PHASE3_POSITION_SIZING §2, §3 | M3+ only |
| 2 Loss terms | POSITION_SIZING §3, RISK_MANAGEMENT §1 | Names used in M1–M2 interfaces and logs |
| 3 Eligibility vs allocation | VALIDATION_PLAN §3 (S1, S10) | M1 interfaces, M2 allocators, tests V-a, V-c |
| 4 Multiple drivers | RISK_MANAGEMENT §5, ARCHITECTURE | M2 driver limits and tests |

## Addendum B, 2026-12-23 (after the independent review)

Sections 1–6 above are unchanged. The review found that three assumptions of the M1–M2
design were wrong, not just its code:

1. **"Buy scaling against an estimated cost bound keeps cash ≥ 0."** It assumed every
   planned sale fills. With participation limits, sales can fill partly or not at all.
   Replaced by a sequence that plans fills (crosses and market capacity included) and funds
   purchases only from realized proceeds and available cash.
2. **"A missing price is an asset to leave out."** Leaving it out valued the holding at
   zero and shrank every other target. Replaced by an explicit price policy: carried marks
   with an age limit, explicit delisting events, and no fill without an execution price.
3. **"The caller's schedule key is the decision date."** Nothing enforced it. The engine
   now rejects targets dated differently from their key.

Details, repros and the remaining limitations:
[CORRECTNESS_AUDIT_2026-12-23.md](CORRECTNESS_AUDIT_2026-12-23.md). The existing simulator
keeps its old conventions; a versioning path is proposed there (§5) and needs a decision.

## Addendum C, 2026-12-23 (final M1–M2 round)

Sections 1–6 and addendum B are unchanged. Two more design assumptions were wrong.

1. **"One safety factor serves fractional and whole shares."** The `(1 − 1e-12)` factor
   protects a fractional quantity from rounding a hair above available cash. Applied
   before truncating to whole shares it removes a share whenever the order is an exact
   integer. Whole-share mode now works on integers throughout:
   - a computed count `x` becomes `floor(x + 1e-12 × max(1, |x|))`. One floating operation
     has relative error ≤ 1.1e-16, and a count passes through a handful of them (weight ×
     capital ÷ price), so a true integer arrives within ~1e-15 relative of itself. The
     1e-12 margin is about a thousand times that error and still a millionth of a share
     at a million shares, so it only ever undoes float error. A genuinely fractional count
     such as 29.99999 is still floored to 29;
   - affordability and limits are then checked exactly on those integers, with costs, so
     the snap can never make an order unaffordable; and after the feasibility loop shares
     are added back one at a time while the plan stays feasible.
   Fractional mode keeps the factor, so it still reproduces the existing simulator.
2. **"Cash that is available can be spent."** Residual cash that the targets leave
   unallocated is a risk decision, not spare money. When a sale cannot fill, purchases
   that would have been funded by it must not draw on that cash. Purchases are now capped
   by realized risk headroom (INTERFACES §4b): a sleeve may not exceed
   `max(capital, holdings after its realized sales)`, and with `execution_limits` a gross,
   single-name or driver group may not exceed `max(limit, exposure after realized
   sales)`. Sales are never blocked, so a breach can always be reduced. The rule is on by
   default (`budget_headroom=True`); the old behaviour needs an explicit opt-out.

Interface changes (all keyword arguments with backward-compatible defaults):
`rebalance(..., limits=None, budget_headroom=True)`,
`run_portfolio(..., execution_limits=None, budget_headroom=True)`, and the new
`StepReport.exposure` (pre, target, executed, realized). The one behaviour change for
existing callers is the default sleeve headroom: a sleeve that could not sell no longer
buys past its capital with other money. In the existing tests, the helper that lists
shortfall reasons now splits a combined reason (`cash+risk:sleeve_budget:s`) into its
parts; the one test whose buy now has two reasons keeps its `cash` check and gained a check
for the `risk:` part. No other existing test changed.
