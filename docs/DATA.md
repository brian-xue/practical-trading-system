# Data sources and their limits (Stage 1)

Checked 2026-12-12. Run `scripts/probe_sources.py` on your own machine to refresh.

| Source | Used for | Access | History | Terms | Point-in-time / bias notes |
|---|---|---|---|---|---|
| Alpaca Market Data (Basic, free with the paper account) | Daily OHLCV for the ETF universe | API keys in `.env` | Since 2016 on Basic; latest 15 minutes restricted; 200 calls/min | For your own use; do not redistribute | `adjustment=all` restates history after each split/dividend: returns are right, raw levels are not point-in-time. Only currently listed symbols can be requested, so a stock universe built this way is survivor-biased (minor for these ETFs). |
| Kenneth French Data Library | Daily market return and risk-free rate (cash leg, replication check) | Keyless HTTPS zip | 1926 onward | Free academic data; cite the source | Factor files are revised when CRSP updates; snapshot them. |
| FRED (St. Louis Fed) | Probe only (T-bill rates etc.) | Keyless CSV | Series-dependent | Most U.S. government series public domain; check each series | Values can be revised; ALFRED has vintages if needed later. |
| SEC EDGAR | H-4: 8-K item 2.02 earnings dates (submissions API) and Form 4 purchases (Insider Transactions Data Sets) | Keyless; User-Agent "Name email" required (SEC_USER_AGENT in .env) | Form 3/4/5 sets 2006 onward; filings 1994 onward | Public; fair access <= 10 requests/second (we use 5) | 8-K acceptance time gives the first tradable session; Form 4 sets give a filing date only, so a purchase counts from the next session. Tickers are matched to companies (CIK) per membership spell. |
| Tiingo EOD | Six-ETF history from 2006 (`configs/data/etf_daily_tiingo.yaml`) | Free account token in `.env` as `TIINGO_API_KEY`, sent in a header | 1993+ for SPY; common window from 2006-03 (DBC inception) | Personal and internal use only; no redistribution, so data stays in `data/` | Adjusted fields (adjOpen..adjClose, adjVolume, CRSP-style). Cross-checked against Alpaca on 2016+ with `scripts/compare_snapshots.py`. |
| Cboe VIX history | Probe only | Keyless CSV | 1990 onward | Cboe site terms | Index values, not tradable prices. |

Not used, and why:
- **Stooq**: has required an API key for downloads since about March 2026.
- **Yahoo Finance (yfinance)**: unofficial endpoint, terms unclear for automated use.

## Snapshot layout

`data/snapshots/<YYYYMMDD>-<content hash>/` with `bars.parquet`, `factors.parquet`,
`manifest.json` (config, feed used, window, row counts, per-dataset content SHA-256,
quality report) and `validation.json`. The id changes only when the content changes, and
`load_snapshot` refuses a dataset whose content no longer matches its hash.

## Columns

Bars: `symbol, session, open, high, low, close, volume, vwap, trade_count, source, feed,
adjustment, knowledge_time, fetched_at`. `knowledge_time` = 16:00 New York on the session
date, in UTC (early closes not modelled). `fetched_at` = download time, which is also the
basis date of the adjustment factors.

## Known limits of the Stage 1 data

1. **2016 start for Alpaca.** No 2008 or 2011 from Alpaca Basic; the Tiingo snapshot
   covers 2006 onward. Experiments name the snapshot they use (`latest:<data config name>`).
2. **IEX fallback.** If the SIP feed is refused, `download_data.py` falls back to IEX,
   whose OHLC and volume cover IEX trades only. The manifest records which feed was used.
3. **Volume-based impact.** The cost model uses 20-day average dollar volume; with IEX
   volume it overstates impact.
