# Phase 5 — Shadow operation: architecture (2026-12-25)

Status: offline prototype, tested. Nothing is deployed and no cloud resource was created.
Branch `feat/phase5-shadow-ops` (from `main` c66023b). No broker orders of any kind.

## 1. What it does

Every trading session, for three shadow portfolios on a small ETF universe, the system:

1. waits until the session's end-of-day prices should be out (close + 120 minutes);
2. fetches the bars, validates them and records exactly what it saw (a **data record**);
3. settles each portfolio: dividends and splits, fills of the orders decided the session before
   at this session's open, marks at the close (a **book record**);
4. decides each portfolio's orders for the next open from that information only (a
   **decision record**: TRADE, HOLD, SKIP, MISSED or HALTED, with reasons and risk
   interventions);
5. writes a daily report and a heartbeat.

The decisions are genuine forward observations: each one is recorded before the open it is for,
with the data it used. Fills are simulated (opening price, modelled costs). Nothing is sent to a
broker.

## 2. Hosting decision: keep the planned ops VM, run the work as a timed container

| | Ops VM + systemd timer (chosen) | Cloud Run job + Cloud Scheduler |
|---|---|---|
| Fit to workload | Seconds of CPU a day; needs a persistent disk for the ledger | Fits short jobs; state would live in the bucket |
| State | Local append-only files, flock, fsync; backed up to the bucket | Bucket objects only; needs generation-match locking to stop two runs writing |
| Recovery | Timer `Persistent=true` runs after downtime; runner catches up or records MISSED | Scheduler retries; same catch-up logic |
| New pieces | None: VM design already in GCP plan v2.1, scripts exist | Artifact Registry access from Run, Scheduler, service account, bucket locking |
| Paper trading later | Same host; broker calls from a fixed environment | Same, but secrets via Secret Manager |
| Cost | ~ $18/month (section 5 of OPERATIONS.md) | Probably cents for compute; Scheduler has free jobs |
| Debugging | SSH (IAP), local files | Logs only |

The container-job option is cheaper in compute, but it moves the one thing that must never
break (single-writer, append-only state) onto object storage and adds three services. The VM was
already planned and costs about $18 a month, which the Free Trial covers until early March 2027.
The image is the same either way, so moving to a job later only changes where state lives.

## 3. Components (`src/pts/ops/`)

| Module | Role |
|---|---|
| `calendar.py` | NYSE sessions, holidays, early closes (exchange_calendars); when data is ready; the decision deadline (next open − 30 min) |
| `ledger.py` | Append-only, hash-chained JSONL with an independent anchor file (`<ledger>.anchors`: record number and hash of every record, fsynced). Each record has a key; writing the same key again with the same payload is a no-op, with a different payload it is refused. On load the ledger is checked against its anchors: truncation, rollback and divergent history stop the run. A torn last line (kill mid-write) is moved aside and noted; a complete last record without its newline is kept; any other damage stops the run. `RunLock` (flock) allows one run at a time |
| `data.py` | Tiingo end-of-day source (free tier, personal use), a replay source for tests, and bar validation: missing, stale, duplicate, non-positive, OHLC order, extreme move without a split |
| `book.py` | Cash, whole shares, last valid marks and their age; dividends on the ex-date, splits with cash in lieu |
| `execution.py` | Fills at the next open: sells first, buys cut to available cash, costs from the existing `CostModel` |
| `strategies.py` | P0 buy and hold, P1 fixed weights rebalanced on the first decision of each month, P2 dollar-cost averaging in 12 monthly tranches. No forecasts |
| `risk.py` | Pre-trade checks: universe, long only, per-name cap on buys, cash with a 1% price buffer, order and turnover size limits (reject) |
| `corrections.py` | Corporate actions that reach the ledger after the decision deadline: computes the entitlement each portfolio missed (shares, cash in lieu, dividend cash, mark ratio) and records it as a separate `ca_correction`; applied once, at the next session's settlement |
| `backup.py` | Snapshots with manifests, `check-extends` before upload, staged and validated restore that never replaces a healthy local ledger and carries HALT |
| `real_data.py` | Read-only real-data check and 25-session `reconstruction` replay (`scripts/ops_validate_real_data.py`) |
| `probe.py` | Before `start_session` only: read-only note of when each symbol's bar for the latest session first appears; writes `state/probe/publication.jsonl`, never the ledger; `ops_run.py probe-report` summarises it |
| `runner.py` | The run loop, alerts, heartbeat, and `audit()`, which recomputes every book and decision from the recorded data and compares |
| `report.py` | Daily report (Markdown + JSON), labelled with the ledger's provenance |
| `broker/` | Paper path, offline only: adapter interface, mock broker, Alpaca paper adapter with live-trading isolation, order manager (PAPER_TRADING_PATH.md) |
| `rehearsal.py` | Synthetic bars and a simulated clock for the rehearsal; never accepted into a forward ledger |

CLI: `scripts/ops_run.py` (run, verify, report, status, halt, resume, unblock).
Rehearsal: `scripts/ops_rehearsal.py`.

## 4. Records and their guarantees

| Key | Written | Contents |
|---|---|---|
| `config:<version>` | first run | full config and its sha256; a changed config under the same version is refused |
| `init:<portfolio>` | first run | strategy, parameters, capital, start session |
| `data:<session>` | once per session | bars used, problems per symbol, source, snapshot id (hash of the bars), status complete/partial/missing |
| `book:<portfolio>:<session>` | once | book before and after: corporate actions, fills, unfilled orders and why, marks, stale marks |
| `decision:<portfolio>:<session>` | once | action, reason, targets, proposed orders, risk interventions, final orders, deadline, strategy/config/code versions, data snapshot id, holdings and cash |
| `session_done:<session>` | once | marks the session complete |
| `revision:<session>:<symbol>:<hash>` | when a provider later serves a different bar | the old and new bar; the recorded data is never changed |
| `ca_correction:<symbol>:<ex session>:<n>` | when a revision changes a split or dividend | per portfolio: shares and cash delta, mark ratio, the session it applies to, the revision it comes from; `audit()` recomputes it |
| `halt_state` events | halt and resume | on/off with reason; a deleted HALT file is recreated from the last one |
| events | any time | alerts, data attempts, recovery notes (`append_event`, numbered) |

- **Immutability.** Every record carries the hash of its payload and of the previous record.
  Editing, deleting or reordering a line makes the next run stop with a critical alert, and
  `ops_run.py verify` reports where. The anchor file also catches truncation, rollback and a
  different history of the same length. Heartbeats carry a `ledger_anchor` (record number and
  hash); `verify --anchor` proves an earlier backup's history is still a prefix.
- **Provenance.** Each ledger is created as `forward`, `rehearsal` or `reconstruction` and
  cannot change. A forward ledger refuses replayed or synthetic data; a rehearsal ledger refuses
  live data. Reports print the provenance at the top. Reconstruction (running past sessions
  after the fact) uses a separate state directory and is labelled as such.
- **No backdating.** If a session is processed after its decision deadline (host down, data
  late), its decision is recorded as MISSED, not computed retrospectively. Books still settle,
  so the portfolios keep their true state.
- **Restarts.** Every step checks its key first. A crash between records resumes where it
  stopped; the rehearsal shows the faulted run's records are identical to an uninterrupted run.

## 5. Universe and portfolios (shadow_v1)

| | Value | Note |
|---|---|---|
| Universe | SPY 40%, EFA 20%, IEF 30%, GLD 10% | four liquid US-listed ETFs; equities, developed ex-US, 7-10y Treasuries, gold |
| Capital | $100,000 per portfolio | same as Alpaca's default paper balance |
| Shares | whole shares, nearest-share rounding inside the cash budget | |
| Costs | 2 bp half-spread, 0.3 bp sell fee, no commission | from the existing `CostModel` |
| Minimum trade | $25 | |
| Cash | earns nothing in all three portfolios | same convention for all; P2 holds the most cash (limitation) |
| Valuation | close; missing or rejected bar → last valid mark, aged; after 5 sessions flagged stale | Phase 3 rule |
| Start | `start_session: 2027-01-04` | first trading day of 2027; set at deploy (decision) |

The weights are a documented placeholder for a fair comparison of the three mechanics, not a
recommendation. They are a financial assumption, so they are listed as a decision for Brian.

## 6. Extensibility

A strategy is a function from a `DecisionContext` (session, book, closes, targets, parameters,
own history, costs) to a `Proposal` (action, reason, orders, targets). Dynamic sizing,
stop/re-entry rules or research-driven targets plug in as new strategy functions with a new
config version; the ledger, risk checks, execution and reports do not change. Phase 4 synthetic
forecasts are not used anywhere in this package.
