# Forward evaluation framework

Written 2026-12-17, before any forward record exists. Decision: Brian, 2026-12-17 ("Choose
Option 1: forward-only confirmation"). Code: `src/pts/forward.py` (records),
`src/pts/forward_registry.py` (specs, events, outcomes), `scripts/forward_registry.py` (CLI).

## 1. What this is for

The 2022-2026 window is used up for every hypothesis that has looked at it, and 2008-2016 is
not usable for stock universes under free data (HISTORICAL_DATA_FEASIBILITY rev 4: removed
companies covered at most about 63% overall and 69% in 2012-2016, against 85% and 80%). So for
any hypothesis without an eligible, untouched historical period, the only independent evidence
left is what happens after its rules are fixed. The forward record, from January 2027, is that
evidence. Nothing here trades: no broker, no paper or live trading.

**What counts as confirmation.** Only a forward record of a strategy version that was frozen in
`ledger/forward_specs.jsonl` before its activation date, written on or before each decision date
with its hash pushed the same day, and evaluated at a scheduled look under section 9.
`forward_registry.audit()` separates records that count from records that do not, with the
reason.

**What does not count.** Historical results of any kind (discovery, walk-forward, parameter
stability, cost sensitivity, portfolio construction, risk attribution, robustness) stay
exploratory however often they are rerun. Repeating a historical evaluation never promotes a
result to confirmed (section 12).

## 2. Freezing a strategy version

A version is frozen by one line in `ledger/forward_specs.jsonl`:

```
uv run python scripts/forward_registry.py freeze --strategy <id> --version v1 \
    --signal <signal_id> --spec docs/prereg/<FILE>.md --activate <YYYY-MM-DD>
```

The line records the SHA-256 of the specification file. The specification must state, before
freezing:

1. universe and its point-in-time membership rule;
2. signal or model definition, inputs and their availability times (as in the C-0 Amendment 3
   timestamp rules: acceptance time read against filing dates, early closes, first executable
   session);
3. data sources, snapshot rule and how a vendor restatement is handled (section 10);
4. model fitting window and refit schedule, fixed in advance (for example "refit each January on
   all data through the prior December", never "refit when performance drops");
5. decision dates, rebalancing frequency and execution assumption (section 5);
6. benchmark (section 6) and cost model (section 7);
7. one primary metric and its test, secondary metrics (section 8);
8. minimum observations, maximum horizon and the power at that horizon (section 9);
9. the scheduled looks and what each possible result would mean.

Rules enforced by code: the activation date is on or after 2027-01-01 and strictly after the
freeze day (New York time); a version is frozen once; a signal_id belongs to one version; the
spec hash shows any later edit of the file.

## 3. Activation dates

Each version's record starts on its own activation date, never earlier and never pooled with an
earlier version's record. A strategy frozen in March 2027 starts its record after that day; it
does not inherit January and February.

## 4. Data and model versioning

- Data: every input is a content-hashed snapshot (`snapshot_id`), stored in the record.
- Code: `model_version` is `<signal_id>@<git commit>`; the record keeps it.
- Spec: the record keeps the strategy id, version and spec SHA-256
  (`write_registered_record`).
- A changed snapshot rule, model, universe, parameter, cost model or execution rule is a new
  version (section 11), never an update of the old one.

## 5. Decisions, rebalancing and execution

A record holds the predictions and target weights for one decision date, written after the last
input is public and before the decision date's 09:30 New York open. The fill assumption (next
open or next close, with the spec's cost model) is fixed in the spec. Signals that use a market
reaction state when the reaction window closes and the first session a trade could start; the
record is written after the first and before the second.

## 6. Benchmarks

Fixed in each spec, by kind:

| Kind | Benchmark |
|---|---|
| Long-only equity tilt | the cap-weighted universe in the same simulator (S&P 500: SPY as a check) |
| ETF-hedged long-short (research only) | zero, after the spec's ETF hedge |
| Return forecast (D-0) | the historical mean forecast, out-of-sample R² and Clark-West |
| Diversifier or premium | judged separately from alpha (Stage 2 rule): its own stated target |

## 7. Costs

The spec's cost model applies to every rebalance, as in the Stage 2 simulator (for example A-3:
10 bps half spread; Track E: 3 bps half spread plus square-root impact). Each look also reports
the result at twice the modelled cost and the break-even cost. A result that holds only below
the modelled cost is not confirmed.

## 8. Metrics

One primary metric per spec, with its test:

- portfolios: mean monthly net active return, Newey-West t (lag in the spec), against a
  pre-set economic margin;
- cross-sectional signals: mean rank IC across decision dates, Newey-West t;
- forecasts: out-of-sample R² against the benchmark forecast and the Clark-West test.

Secondary (reported, not tested): information ratio, maximum drawdown, turnover, cost drag,
break-even cost, factor attribution (FF5 plus momentum, as in the Stage 2 regime check),
benchmark-relative return, hit rate.

## 9. Minimum observations, power and scheduled looks

**Minimum.** No verdict before 24 monthly observations (or the spec's larger number).

**Power is low, and the spec must say so.** For a strategy with annualised information ratio IR,
the t statistic after T years is about IR·√T. Power of 80% at a two-sided 5% level needs
IR·√T ≥ 2.8, so T ≥ (2.8 / IR)²:

| IR | Years for 80% power |
|---|---|
| 0.3 | 87 |
| 0.5 | 31 |
| 0.75 | 14 |
| 1.0 | 8 |
| 1.5 | 3.5 |

So the forward record can confirm only strong effects within a few years. Most results will be
*inconclusive* for a long time, and they must be reported that way (section 9.3), not as
failures and not as successes. Each spec states its expected IR or IC, the MDE at each look and
the power at the final look, computed before freezing.

**Scheduled looks.** Every January, from the first January with at least 24 observations, up to
the spec's horizon (default 10 years). Between looks, only operational checks are run (record
present, hash verified, outcome written); performance statistics are not computed or viewed.

**Repeated looks.** Each strategy's tests use a Lan-DeMets alpha-spending function of
O'Brien-Fleming type, α(t) = 2 − 2Φ(z₀.₀₂₅ / √t), with t the share of the spec's maximum
observations reached; boundaries are computed by the evaluation script at each look (to be
written and frozen before the first look, before January 2029). With five equally spaced looks
this gives the familiar boundaries of about 4.56, 3.23, 2.63, 2.28 and 2.04.

**Across strategies.** All strategies evaluated at the same look form one family; Holm's
procedure is applied to their primary tests at that look's boundaries.

**9.3 Outcomes of a look.** *Confirmed* (crosses its boundary, holds at twice the cost);
*equivalent to no edge* (two one-sided tests within the spec's margin); *harmful* (upper
confidence bound below minus the margin); otherwise *inconclusive*. Only the final look may
retire a strategy for futility; earlier looks retire only for the harmful outcome.

## 10. Data corrections and operational failures

- A record is never rewritten or backfilled. A decision date with no record written in time is a
  missed observation; it stays missing and is logged as `operational_failure`.
- A vendor restatement found later: the outcome as first written stays; a corrected outcome is a
  new file under `corrections/` with a `data_correction` event naming the affected dates. Looks
  report both; the primary test uses the version the spec names (default: first written).
- A code bug that changed what the record computed relative to the spec: logged as
  `data_correction`; if the intended rule cannot be met without a change, that change is a new
  version.
- More than 10% missed records in a year is reported at the next look as an operational
  finding.

## 11. Modification, retirement and replacement

- Any material change (signal, universe, parameters, refit rule, execution, costs, benchmark) is
  a new version with a new freeze and activation date, and the old version is marked replaced
  from that date. The new version's record starts empty.
- Retirement and replacement take effect on or after the day they are logged, never backdated.
  Reasons are limited to: a scheduled look's outcome (section 9.3), a data source that
  disappears, or Brian's decision recorded with its reason.
- Looking at forward performance between scheduled looks, then changing the same strategy and
  continuing to call its record out-of-sample, is not allowed. A change made after seeing
  forward results is a new version, and the old version's record is reported as it stands.

## 12. Exploratory work alongside the forward record

Historical work goes on in parallel on eligible periods (period registry: stock universes
2017-2021 for discovery and walk-forward; 2022-2026 only for hypotheses that have not used it,
under their own locked rules; 2008-2016 not for return experiments). It may motivate a new
version but never confirms one. Every report states which kind of evidence it is.

## 13. Append-only records

| Log | Public | Private |
|---|---|---|
| `ledger/forward_hashes.jsonl` | hash of each record | the record (`data/forward_private/<signal>/<date>.json`) |
| `ledger/forward_outcomes.jsonl` | hash of each outcome | the outcome (`_outcomes/<signal>/<date>.json`, corrections beside it) |
| `ledger/forward_specs.jsonl` | each frozen version and its spec hash | — |
| `ledger/forward_events.jsonl` | every event | — |

All are pushed the day they are written.

## 14. Current registry

- **D-0 v1** (`d0_vrp_har_h3_spy_forecast`, spec `docs/prereg/D0_VRP_LOCKED.md`): frozen
  2026-12-16 as a forecast record; registered here with activation 2027-01-04, the first
  session of 2027. Its own pre-registration sets 24 monthly forecasts with complete targets
  before any verdict (out-of-sample R², Clark-West), so its first look is January 2030 at the
  earliest (24 three-month targets complete in early 2029, reviewed at the next January look).
- No other strategy is frozen for the forward record yet. B-1 and C-1 candidates are frozen
  only after their pre-registrations are approved.
