# Phase 5 — Paper-trading path (offline only, 2026-12-25)

Built and tested against a mock broker. **No paper order has been sent and no Alpaca account or
key is used.** Enabling paper trading is a separate decision after the shadow system has run
reliably.

## 1. Pieces (`src/pts/ops/broker/`)

| Module | Role |
|---|---|
| `base.py` | `BrokerAdapter` protocol (submit, query by client id, positions, cash, cancel all), `OrderRequest` (market, opening auction `opg`), `OrderStatus`, errors (`BrokerError`, `BrokerTimeout`, `TradingDisabled`) |
| `mock.py` | Persistent mock broker: rejects duplicate client ids; injectable faults (reject, reply lost after acceptance, timeout before acceptance, partial fill, position drift); fills at a given open, sells first, cash-limited |
| `alpaca_paper.py` | Alpaca adapter, paper only |
| `order_manager.py` | Order lifecycle, duplicate prevention, reconciliation, halt; `PaperMirror` connects it to the shadow runner |

## 2. Isolation from live trading

The Alpaca adapter refuses to start unless all of these hold, and the tests check each one:

1. `LIVE_TRADING_ENABLED = False` in `alpaca_paper.py`. No code builds a live client; turning
   this on is a visible code change.
2. `PTS_ENV=paper` in the process environment (the shadow service runs with `PTS_ENV=shadow`).
3. The ops config sets `paper.enabled: true` (absent in `shadow_v1.yaml`).
4. `APCA_API_BASE_URL`, if set, is exactly `https://paper-api.alpaca.markets`.
5. The alpaca-py client it builds (`paper=True`) reports exactly that base URL.

Keys would come only from `APCA_API_KEY_ID` / `APCA_API_SECRET_KEY` in `/etc/pts/.env` (0600).

## 3. Order lifecycle

- **Client order id** `<env>-<portfolio>-<decision date>-<symbol>-<side>-<seq>`, deterministic.
  Every step is recorded in its own append-only ledger `paper_<portfolio>.jsonl`.
- **Window**: opening-auction orders are submitted between 19:00 ET on the decision day and
  09:28 ET (Alpaca accepts `opg` orders outside 09:28-19:00). Before 19:00 the run defers; after
  09:28 any unsent order is recorded `paper_not_sent` with an alert. An order is never sent late.
- **Duplicate prevention**: before submitting, the manager checks its ledger and then queries
  the broker by client id. The broker also rejects a repeated id. Restarts, duplicate timer runs
  and lost replies cannot create a second order.
- **Timeouts**: after a timeout the manager queries. Found: recorded. Not found: the next run
  queries again and only then resubmits under the same id.
- **Rejections**: recorded final, never retried automatically.
- **Partial fills / expiry**: final status and filled quantity are recorded; expected positions
  use filled quantities.
- **Reconciliation**: after each open, broker positions are compared with positions implied by
  recorded fills. Any difference records a mismatch, raises a critical alert and blocks new
  orders until `ops_run.py unblock --reason "..."`.
- **Emergency stop**: the `HALT` file (`ops_run.py halt`) blocks submissions and shadow
  decisions; `OrderManager.halt()` also cancels open orders. Nothing is liquidated automatically.

## 4. Tests and rehearsal

`tests/test_ops_broker.py` (14 tests): isolation guards, live constant, real alpaca-py paper
client URL, deterministic ids, duplicate runs and restarts, lost reply, timeout before
acceptance then safe retry, rejection, partial fill reconciliation, drift block and unblock,
halt. The 37-session rehearsal mirrors P1 through the mock broker (REHEARSAL_RESULTS.md §4).

## 5. Gaps to close before enabling paper trading

1. **Corporate actions in reconciliation.** Expected positions come from fills only. A split
   (the broker adjusts shares) would show as a mismatch and block orders. It fails safe, but
   expected positions must apply recorded splits first. The mock broker also does not apply
   splits or dividends, which is why the rehearsal's paper GLD position differs from the shadow.
2. **Real API behaviour.** Timeout detection in the Alpaca adapter is by exception text;
   order statuses (`new`, `accepted`, `pending_new`, `partially_filled`, `done_for_day`) and the
   paper account's opening-auction handling must be checked against the paper API once, with a
   one-share test order, on Brian's go-ahead.
3. **Divergence policy.** The paper mirror sends the shadow decision's orders. After a rejected
   or partial order the broker account differs from the shadow book (rehearsal: EFA 240 vs 244).
   The shadow stays the record of the strategy; paper results are reported separately. Whether
   the paper portfolio should instead size from its own broker positions is a design choice to
   settle before enabling.
4. Account set-up (Brian creates the Alpaca paper account and keys himself), and whether to
   mirror only P1 or one paper account per portfolio.
5. **Cash reconciliation** (deferred to a separate task, 2026-12-25). Reconciliation compares
   broker positions with expected positions only; broker cash is not compared with expected
   cash, so a cash difference (fees, a fill at another price, a dividend) would go unnoticed.
   Not relevant to shadow operation; must be closed before paper trading.
