# Individual investor opportunity map

Revision 1, 2026-12-19. Part of the profitability-first review. Tags as in
`SOURCES_OF_SYSTEMATIC_RETURNS.md`. General research, not personal financial or tax advice.

The map compares candidate directions on the same criteria, in words, with the reason for each
word. There are no scores and no expected returns, because the evidence does not support numbers
at that precision [I]. Whether we already have code for a direction is listed last and does not
decide anything.

## 1. Comparative advantages: engineering or economic?

| Claimed advantage | Does it make money? | How it could | Verdict [I] |
|---|---|---|---|
| Strong software engineering | Not by itself | Automating rebalancing, tax lots, contributions and checks removes errors and the behaviour gap | Real, but it lowers costs; it does not create an edge over other investors |
| Maths, ML, signal processing, optimal control | Rarely | Better estimation of risk and costs; avoiding overfitting | Weak as an edge: institutions have the same tools plus better data. Stage 1-2 is our own evidence (H-6 IC 0.002; H-7 IC 0.070 with no money) [E, project] |
| Automation of data and execution | Indirectly | Lower error rate; discipline | Cost saving |
| Small capital, low market impact | Somewhat | Can trade small, illiquid names funds cannot size into | Real but small: retail spreads and borrow costs in those names are high [I] |
| No mandate or benchmark | Yes, if used | Can hold unpopular assets and sit through long drawdowns that force institutions to sell | Real economic advantage, worth something only if he actually holds on |
| Can tolerate inactivity | Yes | Not trading avoids costs and taxes | Real |
| Long horizon | Yes | Collect risk premia that pay over decades; defer taxes | Real and the largest of these [I] |
| Unusual horizons or data combinations | Unproven | Niches too small for funds | Speculative [S]; Stage 2 tested several (text, events, small caps) without finding one |
| Tax flexibility (own account, lot choice, harvesting) | Yes, in taxable accounts | About 1% a year early on from loss harvesting before costs [E, Chaudhuri et al 2020]; deferral | Real, and institutions with tax-exempt money do not compete for it |

**Summary [I].** The genuine economic advantages are patience, horizon, freedom from mandates
and tax control. They are all ways of collecting risk premia more completely and paying less to
do it. The engineering advantages are real but mostly reduce costs and errors. None of them is
an edge in predicting prices against professionals.

## 2. Where competing with professionals is structurally unattractive

- **Short-horizon price prediction** (daily reversal, intraday, microstructure): professionals
  have speed, lower costs and rebates; our E-RR needed costs of 0.9-2.6 bp to break even against
  realistic retail costs of several times that [E, project].
- **Large-cap cross-sectional equity signals**: the most studied market in the world; post-
  publication decay averages 58% [E]. Our H-2, H-4, H-6, A-2, A-3 and B-1a found nothing usable.
- **Text and news signals at filing frequency**: institutions read filings within seconds with
  licensed data; our B-1a was equivalent to zero [E, project].
- **Volatility selling with leverage**: the premium is real but the tail can wipe out an account;
  professionals with risk systems still blew up in such episodes [I].
- **Anything needing paid institutional data or prime brokerage** at modest capital: the data cost
  alone exceeds the plausible edge (see the break-even table) [C].

## 3. The map

Criteria, in order: source of value; strength of evidence; accessibility; net profitability
after costs; capital needed; downside and tail risk; dependence on hard-to-estimate parameters;
data; complexity; capacity; can it be validated without more data mining; independence from what
we already tested; contribution to whole-portfolio growth. Then: existing code.

### A. Low-cost diversified core (global equity and bonds at a chosen risk level)

- **Value:** equity and term premia, diversification. **Evidence:** strongest available (a century
  of data, 5.2% real for global equities 1900-2024 [E]).
- **Access:** full. **Net profitability:** close to the gross premium; costs of a few bp.
- **Capital:** any. **Tail:** deep equity drawdowns; mitigated by the bond share and horizon.
- **Parameters:** only the stock/bond split, which Brian sets from his drawdown tolerance.
- **Data and complexity:** none. **Capacity:** unlimited. **Validation:** no mining needed.
- **Independence:** not an alpha bet. **Portfolio contribution:** it is the portfolio.
- **Code we have:** none needed.

### B. Cost, tax and behaviour engine around the core

- **Value:** avoided fees, deferred and harvested taxes, avoided behaviour gap. **Evidence:**
  behaviour gap 1.2 points a year [E]; harvesting about 0.8-1.1% a year early on, before costs,
  taxable accounts only [E]; deferral under placeholder rates worth up to about 2 points a year
  against yearly realisation at 35% [C].
- **Access:** full, but only the tax part needs taxable assets.
- **Net profitability:** depends on Brian's account mix; zero for the tax part if most assets are
  tax-advantaged. Competes with robo-advisors that do the same for a fee [I].
- **Tail:** none added; the main risk is implementation error (wash-sale violations).
- **Parameters:** few. **Data:** his own holdings and prices. **Complexity:** moderate.
- **Validation:** arithmetic on his own account, no backtest needed.
- **Independence:** complete. **Portfolio contribution:** raises after-tax growth directly.
- **Code we have:** simulator, cost model, data pipeline; the tax engine was deferred in Stage 1.

### C. Trend or managed-futures sleeve (small share of the portfolio)

- **Value:** time-series momentum; gains in long bear markets. **Evidence:** long simulated record
  [E, from sellers], weak 2010s, disputed asset by asset [E]; our H-1 +14.9% in 2008 but ΔSharpe
  +0.11, p 0.54 [E, project].
- **Access:** via ETFs (fees) or a simple self-run rule on a few ETFs (taxes, discipline).
- **Net profitability:** uncertain; its case is portfolio insurance, not standalone return.
- **Tail:** whipsaws; long flat spells test patience. **Parameters:** lookback and sizing; results
  are not very sensitive to reasonable choices [I, not re-checked].
- **Validation:** decision can be made from published long-run series and simple arithmetic on
  correlation in crises, without a new backtest on our consumed windows [I].
- **Independence:** different mechanism from our equity lines. **Portfolio contribution:**
  possible reduction in drawdown depth; a sleeve too small to matter changes nothing.
- **Code we have:** H-1 code and data.

### D. Factor-tilt ETFs (value, quality, momentum, low volatility)

- **Value:** factor premia. **Evidence:** weakened after publication [E]; large tracking error.
- **Access:** easy. **Net:** fees above index funds; premium uncertain.
- **Independence:** overlaps our failed equity lines in mechanism. **Contribution:** unclear.
- **Code:** some (A-2, A-3), with nothing found.

### E. Modest, rule-based leverage on a diversified portfolio

- **Value:** more exposure to the same premia. **Evidence:** theory plus [E, not re-checked].
- **Risk:** the growth calculation shows 2x on equity at a 2% premium grows slower than cash, and
  at 4% still slower than 1x [C]. Borrowing above the cash rate makes it worse.
- **Verdict [I]:** only for someone who has run the core for years, with a tested drawdown
  tolerance; not a starting point.

### F. Options income and volatility selling

- **Value:** insurance premium. **Tail:** severe. **Access:** options approval and margin.
- **Verdict [I]:** dominated by A for an individual unless sized very small; not recommended now.

### G. Event-driven niches (merger arbitrage, small spin-offs, index changes)

- **Value:** insurance on deals; forced sellers. **Evidence:** modest and put-like [E].
- **Complexity:** deal-by-deal research; short holding periods taxed at higher rates.
- **Independence:** partly tested in C-1 (inconclusive). **Verdict [I]:** labour per dollar is
  high; small capital helps only in tiny deals with wide spreads.

### H. More single-stock, text, event or ML alpha research

- **Value:** claimed alpha. **Evidence:** our 28 lines, none above evidence level 1; external
  evidence on individual traders is poor [E].
- **Validation:** windows used up; forward records take years.
- **Verdict [I]:** stop (see the strategic review).

### I. Keeping existing forward records (D-0 VRP, H-E2 8-K) running

- **Cost:** minutes a month for D-0; a nightly collector for H-E2 from 2027-01-29.
- **Value:** cheap options on an independent answer by 2030; no capital at risk.
- **Verdict [I]:** keep if the running cost stays small; drop H-E2 if the nightly collector becomes
  a burden.

## 4. Paid data and commercial infrastructure (hypothetical only)

Nothing here is to be bought. At modest capital, any subscription is a direct drag on returns: a
$3,000 a year data budget costs 3% a year at $100k and 0.6% at $500k [C]. The directions that
survive this map (A, B, C) need no paid data. Paid fundamental or alternative data matters only
for direction H, which this review recommends stopping.
