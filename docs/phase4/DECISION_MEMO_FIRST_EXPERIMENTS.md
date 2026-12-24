# Phase 4 — Decision memo: the first three experiments

Date: 2026-12-24. For: Brian. Status: recommendation; nothing frozen or run beyond the
demonstrations.

## Recommendation

Run three synthetic experiments, in this order, after a small closed-loop runner (P4.0) that
lets a rule see its own holdings. Together they test the only three ways a dynamic rule can add
expected value: spending less, betting on persistence, and betting on reversion.

### Experiment 1 — Cost-aware tracking of Phase 3 targets

- **Question:** do partial adjustment, cost-scaled no-trade bands and eligibility hysteresis
  beat immediate adjustment net of costs, and does the Phase 3 ranking of capped linear versus
  Kelly change once adjustment is cost-aware?
- **Design:** Phase 3 environments (signal half-lives 5, 20, 60; forecast-error persistence low
  and high; costs 5 and 20 bp); targets from equal weight on eligible names, capped linear and
  capped half Kelly; managers immediate, α ∈ {0.2, 0.33, 0.5}, band ∝ cost and volatility,
  entry/exit threshold gap; rebalance offsets averaged.
- **Primary comparisons:** best simple manager versus immediate adjustment for each target at
  20 bp; Kelly versus linear under the best manager.
- **Decision value:** a default adjustment rule for every later strategy; a check on the Phase 3
  research defaults.
- **Evidence so far:** theory (Davis–Norman, Gârleanu–Pedersen) and D5 (net 3.3% versus 0.8%
  for a fast signal at 20 bp).

### Experiment 2 — Stops and exits against fair benchmarks

- **Question:** under what return persistence, regime duration and gap risk do stop and exit
  rules beat a constant position of the same average exposure after costs, and how much of the
  available benefit do they capture relative to a simple Bayesian regime filter?
- **Design:** i.i.d. with premium; AR(1) momentum at several weekly ρ; Markov regimes at several
  durations; overnight jumps. Rules: 10% and 20% trailing stops with 5/21/63-session cooldowns,
  progressive reduction, trend exit; benchmarks buy-and-hold, exposure-matched, volatility-
  matched, filter-based. Metrics include whipsaw cost, missed recovery and losses avoided.
- **Primary comparisons:** each rule versus exposure-matched at each persistence level;
  break-even persistence.
- **Decision value:** whether stop rules have any role beyond explicit risk constraints.
- **Evidence so far:** Kaminski and Lo (2014); D4 (−0.7 to −3.1 pp a year under i.i.d.;
  +1.5 pp under persistent regimes).

### Experiment 3 — Dip buying and grids under uncertain mean reversion

- **Question:** how strong and how stable must price-level mean reversion be for a capped dip-
  buying or grid rule to beat a matched constant position, once the level can drift or the asset
  can be impaired, and do inventory caps and invalidation rules make the tail acceptable?
- **Design:** zero-log-drift and premium worlds; log-price OU around a fixed level, a drifting
  level and a level with a one-off impairment; reversion half-lives 10–120 days; rules: capped
  grid, capped averaging down, constant mix, each with and without an invalidation exit.
- **Primary comparisons:** each rule versus exposure-matched, by environment; worst 1% total
  outcome relative to mean realised profit.
- **Decision value:** whether any concave rule deserves forward research; if not, the motivating
  idea of the phase is closed with a clear negative result.
- **Evidence so far:** theory (martingale limit, short convexity); D3 (the grid books a profit on
  91–93% of martingale and premium paths, yet ends below its start with a booked profit on 22–29%
  of them; it wins only around a stable level).

## Why not other first experiments

- **Entry and cash-flow deployment** mostly confirms known results (lump sum versus DCA) and is
  fourth in the roadmap.
- **Thesis-based management** depends on the Forward Research process and is design work, not a
  simulation; it runs alongside.
- **Intraday execution** is not needed while all rules trigger at the close.

## What needs your decision

Nothing blocks Experiments 1–3; they are within the authorised research. Three points are yours
when convenient:

1. Confirm these three experiments, or reorder them.
2. The exposure question from Phase 3 stays open: Phase 4 rules are evaluated relative to a given
   target exposure, not as a way to choose it.
3. Phase 4 rules stay out of any paper-trading pilot until a confirmed synthetic result and your
   explicit decision.
