# Experiment 4 recommendation memo

For: Brian. From: Experiment 4 (synthetic simulation and literature review only). Full evidence:
`FINAL_REPORT.md`, `CONFIRMATION_RESULTS.md`, `FAILURE_MODES.md`. Revision v2 (after the
independent review of 897ea36; details in `CORRECTIONS_V2.md`): no recommendation changed; three
explanations were corrected (marked below).

**Bottom line.** With no information that predicts returns, invest investment capital when it
arrives, invest every contribution when it arrives, and use contributions to rebalance before
selling. Every "wait", "reserve" or "dip" rule tested lowered expected wealth, and none showed an
advantage over simply holding the same lower exposure (the 12-month schedule and the 10% reserve
differ from their exposure-matched glides by +0.003 and +0.011, both intervals containing zero,
H1b and H3b; v1's +0.25 to +0.28 came from a benchmark that lagged by one month). Conditional rules paid only with a
signal of a quality that no real signal in this project has shown.

## 1. The default when no predictive information is available

- Invest a lump sum now. A 12-month schedule cost 1.2 log points of terminal wealth after 5 years, about 2.2% of
  mean wealth (H1a);
  waiting for a 10% dip cost 8.3% (H2a), with a deadline 2.4% (H2b).
- Invest each contribution on arrival. A 10% tactical reserve cost 0.8 to 0.9% over 10 years for a
  saver, with mixed capital and with job loss in downturns (H3a, H5, H7); a 30% reserve 2.2% (H4).
  Job loss tied to downturns changes the reserve's cost by only 0.02 points (v2: the earlier
  claim that it makes the reserve clearly worse is withdrawn).
- Rebalance through contributions: sell only outside a band (or not at all while contributions are
  large), and send new money to the most underweight assets. Same terminal wealth as monthly
  rebalancing (H6a, H6b), with far fewer sales. The selling rule produces the savings; where new
  money goes keeps tracking error low (v2 attribution).

## 2. Decisions that depend on personal risk preferences

- **The strategic allocation itself.** This is the decision that matters most for risk. A fixed
  lower allocation beats a temporary schedule for anyone who finds 100% equity too risky.
  Experiment 4 did not set it, and it remains Brian's call.
- **A short schedule for comfort.** Spreading a lump sum over up to 3 months costs about 0.2%
  (H1c, within the margin). Longer schedules are a risk preference with a stated cost (12 months
  1.2%, 24 months 2.6% after 5 years).
- **How tightly to track the target.** Contributions-only rebalancing gives tracking error of about
  0.5% instead of 0.13% in exchange for no sales; a 5-point band sits in between.
- **The size of the emergency fund.** It depends on income risk. It sits outside the investment
  account and is never used for dip buying.

## 3. Policies that require independently validated predictive information

- Any conditional deployment rule: dip buying, drawdown-triggered reserves, trend or volatility
  pacing, valuation gates.
- Required quality in this experiment's designs: a daily regime signal of about 60% accuracy with
  independent errors (H8b Better, 55% not enough), or a valuation estimate with error well below
  the deviation's spread (H8d at one spread not enough). Persistent signal errors halve the value.
  The regimes in this design last hundreds of sessions, so the 60% daily signal identifies the
  current regime 86% of the time after smoothing (base rate 72%); 55% gives 71%, below the base
  rate. The figure is not a threshold for real trading forecasts.
- Experiment 3 found that a ten-year test detects only strong mean reversion. None of these rules
  should run on real money before such a signal is validated out of sample.

## 4. Improvements that come purely from better execution and cash management

- Contribution-first rebalancing with a band: about 80% lower trading cost, no sales and no realised
  gain (H6a) or about 80% less selling and about 60% less realised gain (H6b), at no cost in
  terminal wealth. The savings come from selling less; routing new cash to underweight assets
  keeps tracking error low.
- Small accounts with whole shares and a minimum fee: put each contribution into the single most
  underweight asset (H9, +0.46%, confirmed positive, below the margin); batch $100 contributions
  every 2 to 3 months only when a fixed fee is about 1% or more of each purchase.
- Keep uninvested cash earning the cash rate while it waits: it cut the cost of a 12-month
  schedule from 2.2% to 1.2% (`MECHANISM_SENSITIVITY.md` section 1). This is not a reason to wait.

## 5. Findings that justify future historical or forward validation

- **Contribution-led rebalancing on the SPY/EFA/IEF/GLD portfolio** (historical, low risk): count
  sales, realised gains and tracking error on real prices with Brian's actual contribution size.
  This is the most practical result and the cheapest to check. It could be added to the Phase 5
  shadow run as a fourth arm later, with his approval; the shadow configuration is not changed now.
- **Lump sum versus 3- and 12-month schedules** on historical data, only to confirm sizes; the
  direction is already established in the literature.
- **No validation is proposed for dip, reserve or signal rules** until a candidate signal exists.

## 6. Strategies to abandon

- Waiting for a dip below today's price, with or without a deadline.
- Waiting for a dip measured from the running peak (it often buys above today's price).
- A tactical cash reserve funded from contributions, at any size tested (5% to 30%).
- Volatility-paced deployment (cost as much as a 24-month schedule for a 12-month target).
- Averaging down into losses (negative in every regime cell) and pyramiding (not reliably positive).
- Long DCA schedules (12 months or more) presented as a strategy rather than as a risk preference.

## 7. What this memo does not decide

No paper or live trading, no change to Phase 5, the shadow configuration or the drawdown limit, no
merge. Experiment 4 does not choose Brian's allocation, emergency fund or contribution size; it
shows the cost of the deployment choices around them.
