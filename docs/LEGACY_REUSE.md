# What was reused from the legacy system

Source: `brian-xue/personal-trading-system` at `a5dea84` (read-only; never modified).

| Legacy file | Here | How |
|---|---|---|
| `app/providers/retry.py` | `src/pts/data/retry.py` | Same back-off and Retry-After logic; also retries plain `requests` errors |
| `app/providers/market_data/alpaca_market_data.py` (`get_daily_bars`, `_map_bar`) | `src/pts/data/alpaca.py` | Same request and session mapping; returns a DataFrame; SIP allowed for history |
| `app/services/market_data_validator.py` | `src/pts/data/checks.py` | Same rules on DataFrames, plus extreme-move, zero-volume and knowledge-time checks |
| `app/services/portfolio_service.py` | `src/pts/backtest/simulator.py` | Not copied; its order-sequencing defect is fixed by the sells-first rule |

Deliberately **not** copied yet (Stage 4, when paper trading needs them): the Alpaca
trading adapter (`alpaca_broker.py`, paper-only guard), idempotent client order IDs, the
mock broker (to gain a cost model), reconciliation, run lease, risk service, SQLAlchemy
persistence. Not reused at all: the mocked LLM regime, the six-stock universe and the
LightGBM 5-day-return-vs-0.70 threshold.
