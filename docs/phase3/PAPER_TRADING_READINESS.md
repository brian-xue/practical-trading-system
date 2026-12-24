# Paper-trading readiness assessment and minimal pilot plan

Date: 2026-12-24. Status: **proposal.** Nothing here starts paper trading, creates an account,
reads credentials, provisions infrastructure or spends money. Each stage in §7 needs Brian's go-ahead.

Broker facts were read from Alpaca's official documentation and support pages on 2026-12-24 (§2,
with links). Where the documentation is silent this is said, and the pilot is designed to measure it.

## 1. Existing infrastructure inventory

| Component | What exists | Classification |
|---|---|---|
| Market data acquisition | `pts.data.alpaca` (daily bars, SIP history, `asof` ticker mapping, retry), Tiingo, snapshot store with content hashes | **Reusable with minor changes**: needs a "latest finished session" fetch with a freshness check; history fetch is ready |
| Data validation | `pts.data.checks` (expected sessions via `exchange_calendars`, extreme moves, zero volume, knowledge time); `pts.portfolio.pricing` (missing and stale price policy, 5-session limit) | **Ready** for daily data |
| Market calendar | `exchange_calendars` XNYS, already a dependency; used for sessions and early closes in the H-E2 collector | **Ready**; cross-check against the broker's `/v2/calendar` at start-up |
| Universe management | S&P 500 membership (`pts.data.membership`), ETF universe configs | **Reusable**; a P1 pilot needs only a fixed ETF list |
| Feature / signal generation | Frozen research strategies; forward collectors (`forward_8k`, `forward_vrp`) write records, not orders | **Not needed for P1**; P2 needs a signal-to-target adapter per frozen spec |
| Portfolio construction | `pts.portfolio` allocation (inverse vol, cash), harness `g·q` rules (equal, capped linear) | **Reusable with minor changes**: move the two adopted `q` rules (equal, capped linear) out of the harness into a small stable module when a pilot needs them |
| Risk constraints | `pts.portfolio.constraints` (name caps, driver caps, risk-budget headroom), `scenario` reporting | **Ready** as pre-trade checks on targets |
| Order generation | `accounting.rebalance` computes executable integer-share trades with sells first and cash feasibility | **Reusable**: produces quantities; needs conversion to broker order requests and a `client_order_id` scheme |
| Execution simulation | `engine.run_portfolio` fills at the next open with a cost model | **Ready** as the shadow portfolio (§5) |
| Broker adapter | none in this repo; the legacy repo has `alpaca_broker.py` with a paper-only guard (not copied, by design) | **Requires implementation** (read the legacy code for reference, never import it) |
| Position reconciliation | none | **Requires implementation** |
| Experiment logging | ledger (`trials.jsonl`), forward registry with hash chain, private record dir with public hashes | **Reusable**: the pattern fits an append-only order and fill log |
| Monitoring and recovery | none beyond run guards and write-once records | **Requires implementation** (minimal: daily report, alert on failure, kill switch) |
| Intraday data, streaming | none | **Not needed for the initial pilot** (daily decisions) |
| Options, shorts, margin | none | **Not needed**; long-only unlevered stays the rule |

## 2. Broker and data assessment: Alpaca Paper Trading

**Account.** Anyone can open a paper-only account with an email address; paper accounts use keys
separate from live keys and the base URL `https://paper-api.alpaca.markets`; new accounts start at
$100,000, and the dashboard now creates and deletes paper accounts instead of resetting them
([Paper Trading](https://docs.alpaca.markets/us/docs/paper-trading)). The project's `.env` already
expects paper keys for market data (README); no key was read for this assessment.

**API.** The same API spec serves paper and live (switching is a key and endpoint change, which is
exactly why isolation matters, §3). Order types: market, limit, stop, stop-limit, trailing stop,
bracket/OCO/OTO; time in force `day`, `gtc`, `opg`, `cls`, `ioc`, `fok`. Opening-auction (`opg`)
orders are accepted only for whole-share market and limit orders and are rejected between 09:28 and
19:00 ET; orders sent after 19:00 queue for the next open; unfilled auction orders are cancelled.
`client_order_id` is up to 128 characters and orders can be fetched by it. The documentation does not
say what happens when a `client_order_id` is reused, and advises not to resend after a timeout until
the order status is confirmed ([Placing Orders](https://docs.alpaca.markets/us/docs/orders-at-alpaca),
[Create an Order](https://docs.alpaca.markets/us/reference/postorder),
[Working with /orders](https://docs.alpaca.markets/us/docs/working-with-orders)). Rate limit: 200
requests per minute per account, HTTP 429 above it
([support](https://alpaca.markets/support/usage-limit-api-calls)). Order status changes stream on the
`trade_updates` websocket.

**Free market data (Basic).** Real-time equities from IEX only; historical bars since 2016; SIP
history allowed only if the query ends at least 15 minutes ago; 200 historical calls a minute; 30
websocket symbols. Algo Trader Plus (all exchanges, no 15-minute restriction) costs $99 a month and is
**not** proposed ([Market Data API](https://docs.alpaca.markets/us/docs/about-market-data-api),
[FAQ](https://docs.alpaca.markets/us/docs/market-data-faq)). IEX is a small slice of volume (the FAQ's
AAPL example: about 1.8% of shares). For daily decisions on the previous close, end-of-day SIP bars
fetched after 16:15 ET are within the free terms.

**Simulated fills.** Paper orders are matched against the current NBBO from real-time quotes; size is
not checked against quoted quantity, so any order fills in full at the touch; 10% of eligible fills
are partial with a random size, the rest re-evaluated later. Not simulated: market impact,
information leakage, latency slippage, queue position for resting limits, price improvement,
regulatory fees, **dividends**, borrow fees ([Paper Trading](https://docs.alpaca.markets/us/docs/paper-trading)).
Community reports describe delayed limit fills and occasional fills away from the market; these are
anecdotal and are exactly what the shadow comparison (§5) should measure, not assume.

**Corporate actions.** Paper accounts do not credit dividends. The documentation reviewed does not
say how splits are applied to paper positions. The pilot must reconcile around every split and
dividend in its universe and treat broker equity as wrong by the dividend amount.

**SDK.** `alpaca-py` 0.45.0 (released 2026-11-05, Python ≥ 3.10) is the maintained official SDK; the
older `alpaca-trade-api` is described as the previous SDK ([PyPI](https://pypi.org/project/alpaca-py)).
The repo already depends on `alpaca-py` for data.

**What could make paper results misleading.**

1. Fills at the touch for any size overstate execution quality for anything less liquid than large
   ETFs. Keep the pilot to liquid ETFs and small orders, and never read paper P&L as cost evidence.
2. Missing dividends understate total return in the broker's equity; compare with the shadow book,
   which accrues them.
3. Opening-auction orders in paper fill against simulated auction prices; whether they match the
   official opening print is unknown and must be measured against the SIP open.
4. A $100,000 default balance with no relation to Brian's capital changes integer rounding and cost
   proportions. Use a balance close to an illustrative capital level and record it.
5. Partial fills are random, not liquidity-driven: useful to test handling, useless as data.

**Alternatives.** Interactive Brokers has a paper account tied to a funded live account and a heavier
API; Tradier and others offer sandboxes with delayed data. None gives a meaningful advantage for a
daily, long-only ETF pilot, and Alpaca's data adapter already exists here. Recommendation: Alpaca
Paper for P1.

## 3. Minimal paper-trading architecture

```
Market data (EOD SIP bars after 16:15 ET)
  -> Data validation (calendar, freshness, missing/stale policy)       pts.data.checks, pricing
  -> Strategy or research input (P1: fixed schedule; P2: frozen spec)   adapter per strategy
  -> Eligibility                                                        explicit list + rules
  -> Portfolio targets (w = g * q; g set by config, never by code)      pts.portfolio
  -> Risk checks (caps, driver limits, cash, max order notional)        pts.portfolio.constraints
  -> Order generation (integer shares, sells first, client_order_id)    accounting.rebalance + new
  -> Paper broker (Alpaca paper, opg or day orders)                     new adapter
  -> Fill reconciliation (orders, fills, positions, cash)               new
  -> Portfolio accounting (shadow book + broker book)                   engine + new
  -> Monitoring and reporting (daily report, alerts, kill switch)       new
```

**Sources of truth.**

| Item | Source of truth | Reason |
|---|---|---|
| Cash | broker account endpoint, reconciled daily against the internal book | the broker is where orders are checked |
| Positions | broker positions endpoint | same |
| Open orders | broker orders endpoint (query by `client_order_id`) | the local log can miss an acknowledgement |
| Fills | broker account activities / `trade_updates`, stored append-only locally | needed for audit after the broker purges history |
| Pending settlement | not modelled by paper; the internal book tracks it for realism | paper accounts do not enforce T+1 cash |
| Portfolio valuation | internal book on SIP closes | broker equity omits dividends |
| Strategy state (targets, decision inputs, hashes) | internal append-only log | the broker knows nothing about intent |

**Design requirements.**

- *Idempotency and duplicate prevention.* `client_order_id = <env>-<strategy>-<decision_date>-<symbol>-<side>-<seq>`.
  Before submitting, query by that id; if found, never resubmit. After a timeout, query, do not retry
  blindly (the documentation's own advice).
- *Restart recovery.* Each run is a state machine over the decision date: `decided -> orders_written
  -> submitted -> reconciled`. A restart resumes from the last completed state using the broker as the
  truth for orders and fills.
- *Stale data rejection.* No decision if the latest bar is not the latest finished XNYS session or if
  any eligible symbol fails the freshness check; the day becomes an explicit "no trade, reason".
- *Holidays and early closes.* Calendar-driven schedule; no run on non-sessions; broker calendar
  cross-checked at start-up and a mismatch stops the run.
- *Missing observations.* Existing policy: never mark at zero; stale beyond 5 sessions terminates.
- *Partial fills and rejections.* Remainders of `opg` orders are cancelled by the broker; the next
  decision recomputes from actual positions. Rejections are logged with the reason and alert.
- *Broker disconnection.* Bounded retries with back-off (existing `retry`), then stop and alert;
  never submit from a stale local view.
- *Position discrepancies.* Any difference beyond rounding between broker and internal positions
  stops new orders until explained (dividends and splits are expected, known causes).
- *Corporate actions.* Split and dividend calendar for the universe checked daily; expected
  differences recorded before they happen.
- *Emergency stop.* A `HALT` file or config flag checked before every submission; a command that
  cancels all open orders. Neither liquidates positions automatically.
- *Audit log.* Append-only JSONL of decisions, orders, broker responses and fills, hash-chained like
  the forward registry; private by default, hashes public if Brian wants.
- *Paper/live isolation.* Separate config file and environment variables for paper; the adapter
  refuses to start unless the base URL is exactly the paper URL and a `PTS_ENV=paper` flag is set;
  no live keys anywhere in the environment; a test asserts that the live URL is rejected. Live
  trading stays disabled in code, not only by configuration.

## 4. Two evaluation tracks

**P1: operational validation.** Purpose: prove the plumbing. Strategy: a deliberately simple,
transparent scheduled portfolio with no claim to alpha, for example 3–5 liquid ETFs at fixed weights
with a weekly rebalance and one deliberate cash-only day a week. Records: separate account or sleeve
labelled `ops`, never counted as research evidence. Measures: data availability, scheduling,
order-to-fill conversion, fill price vs SIP open, reconciliation, risk-check enforcement (including
injected violations), recovery from killed runs, daily report delivery.

**P2: forward strategy evaluation.** Candidates reviewed:

| Candidate | Status | Fit for P2 |
|---|---|---|
| H-E2 material agreements reaction spread (`HE2 v1`, frozen 2026-12-18, activation 2027-02-01) | forward record frozen; outcome valuation and looks not built; spec trades long and short at the next open | **Possible later, as a shadow of the frozen record only.** The spec defines a record, not an account; a paper expression must not change the spec, its start date or its outcome rules. Its short leg conflicts with long-only paper; a long-only expression would be a new hypothesis needing its own justification. |
| D-0 VRP forward (frozen, activation 2027-01-04, monthly) | forward record; no positions | Not a trading candidate as specified. |
| C-1 New Obligations (H-N2), B-1, E-2, reversal | inconclusive or stopped | **Not eligible.** No research justification exists to promote them. |
| Track A forecasts (Cases 02, 03) | journal; sealed forecasts | **Not eligible.** Forecasts are not trading authorizations (§ Industry research plan). |

Recommendation: run P1 only at first. Consider P2 for H-E2 after its first months of forward records
exist, as a shadow portfolio that mirrors the frozen record, kept in a separate account or virtual
sleeve, with performance reported only under the frozen spec's own outcome rules.

**Separation.** Ops trades and research records never share a sleeve or a report. If one paper
account is used, each order carries the sleeve in its `client_order_id` and the internal book keeps
sleeves apart; separate paper accounts are cleaner and free, so they are preferred.

## 5. Shadow portfolio

For every paper order, the internal engine runs the same decision on the same data and records:

| Field | Meaning |
|---|---|
| decision timestamp, data snapshot hash | what was known |
| intended target weight and shares | before broker constraints |
| expected execution price | SIP open for `opg` orders (known only after the fact) or last close |
| simulated fill (engine) | our cost model's fill |
| broker paper fill | price, quantity, time |
| expected transaction cost | cost model |
| realized paper execution difference | broker fill minus SIP open, in bp |
| position and cash discrepancies | broker minus internal, with known causes (dividends, splits) |

**Informative:** order handling (rejections, partial fills, cancellations), timing (did `opg` orders
fill at the open), reconciliation drift, calendar and data failures, cost model vs a reference price.
**Not informative:** real execution quality, slippage, market impact, or liquidity, because the
broker itself simulates the fill at the touch. Paper P&L differences against the shadow book say
nothing about whether a strategy works.

## 6. Deployment options

| Option | Reliability | Scheduling | Storage | Recovery | Security | Maintenance | Monthly cost | Inspecting failures |
|---|---|---|---|---|---|---|---|---|
| **Brian's Mac** (launchd job after 16:15 ET and before 09:28 ET) | depends on the Mac being awake and online; sleep and travel are the main risks | launchd, catches up on wake | local disk plus the existing backup | rerun by hand; state machine makes it safe | keys in the macOS keychain or `.env`, never in the repo | low; same environment as research | $0 | easiest: local logs and editor |
| **GCP: Cloud Run job + Cloud Scheduler + Cloud Storage** | high | Scheduler cron in America/New_York | bucket for logs and state | automatic retries; state in the bucket | Secret Manager for keys; service account with no other rights | moderate: container image, IAM | about $0 within Free Tier (3 scheduler jobs, 180,000 vCPU-s, 5 GB storage) but **requires a billing account after the Free Trial** (credits expire about early March 2027; unupgraded trial resources are deleted) | Cloud Logging; less convenient |
| **GCP e2-micro VM (Free Tier, us-central1)** | high, single VM | cron | 30 GB disk | manual if the VM breaks | OS patching is on us | highest | $0 within Free Tier, same billing caveat | SSH |
| Cheap VPS | high | cron | disk | manual | on us | high | a few dollars | SSH |

Recommendation: **start on the Mac** for offline dry runs, connectivity and the first controlled
paper orders, because the failure modes are easiest to see there and it costs nothing. Move to a
Cloud Run job only after P1 passes multi-session testing, and only if Brian approves a billing upgrade
or chooses to keep it within the Free Trial window. Nothing is provisioned now.

## 7. Staged implementation and acceptance plan

| Stage | Work | Acceptance criteria | Stop or revert if |
|---|---|---|---|
| 0. Offline dry runs | adapter with a fake broker; full pipeline on recorded data; isolation tests | 20 consecutive simulated sessions with zero reconciliation differences; duplicate-submission test passes; live URL refused in tests; kill switch blocks submission | any invariant failure not explained by a test bug |
| 1. Sandbox connectivity | paper keys loaded by Brian; read clock, calendar, account | calendar matches `exchange_calendars` for the next 60 sessions; account read works; no order endpoint called | any call reaches a non-paper URL |
| 2. Read-only reconciliation | daily read of positions, orders, activities for 5 sessions | internal and broker books agree on an empty or manually seeded account | unexplained difference |
| 3. Controlled paper orders | P1 portfolio, small notional, `opg` orders, one rebalance | every order acknowledged, filled or cancelled with a logged reason; positions reconcile next morning; no duplicate ids | duplicate or orphan order; position mismatch |
| 4. Multi-session operation | P1 daily for 20 sessions, including a holiday, an early close, a dividend and an injected failure (killed run, stale data, rejected order) | ≥ 95% of scheduled sessions run without manual help; 100% of failures detected and alerted; zero unreconciled differences at the end of each day; restart recovers without duplicates | two silent failures, or any order sent on stale data |
| 5. Extended forward observation | P1 continues; P2 shadow considered for H-E2 once its records exist | stable operation for 3 months; monthly report of fill differences vs SIP open | operational criteria above fail |

Short-term profit is not an acceptance criterion at any stage.

## 8. What needs a decision

Creating the paper account and keys (Brian does this himself); which balance to set; local versus
cloud; whether P2 for H-E2 is ever considered; whether audit hashes are published. Live trading is
out of scope.
