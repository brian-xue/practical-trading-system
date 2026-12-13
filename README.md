# practical-trading-system

A personal systematic trading research system. **Stage 1** (this code): free-data
snapshots with quality checks, a small daily backtest simulator with a cost model, one
first-wave strategy (H-1 ETF trend with volatility sizing), benchmarks, and an
experiment ledger that records git commit, config and data version for every trial.

Nothing in this repository places orders. There is no trading client in Stage 1.
Research reports and plans live in Google Drive (`trading/Stage 1 - Data and Research
Infrastructure/`); this repository holds code, configs, tests, experiment scripts and
technical docs. Data, run outputs, models and credentials are never committed.

## Setup (macOS)

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/) (`brew install uv`).

Run everything from the repository root.

```bash
git pull origin main            # first time, if your local repo has no commits yet:
                                #   git fetch origin && git checkout -B main origin/main
uv sync --extra dev             # creates .venv from uv.lock
uv run pytest                   # all tests run offline on synthetic data
cp .env.example .env            # then fill in Alpaca PAPER keys and SEC_USER_AGENT
```

Optional outside check against vectorbt: `uv sync --extra dev --extra crosscheck`, then
`uv run pytest tests/test_crosscheck_vectorbt.py`.

## First real run (about 5 minutes)

```bash
uv run python scripts/probe_sources.py                       # which free sources work from here
uv run python scripts/download_data.py configs/data/etf_daily.yaml   # prints a snapshot id
uv run python scripts/validate_snapshot.py latest            # integrity, quality, SPY vs market check
git status                                                    # commit any local changes first
uv run python scripts/run_experiment.py configs/experiments/h1_trend_v0.yaml
uv run python scripts/run_experiment.py configs/experiments/h1_trend_v0_sensitivity.yaml
git add ledger/trials.jsonl reports/ && git commit -m "ledger: H-1 v0 trials on <snapshot id>"
```

`probe_sources.py` writes `reports/probe/<time>.json`; `download_data.py` writes
`data/snapshots/<id>/` (Parquet + `manifest.json`, kept local); `validate_snapshot.py`
adds `validation.json` there and a small copy without any data rows to
`reports/data/<id>.json`; each experiment writes `runs/<run id>/` (local) and appends one
line per trial to `ledger/trials.jsonl`. Everything under `reports/` and `ledger/` is
small, has keys, the SEC user agent and your home folder redacted, and is committed so
the Drive reports can cite it.

Without network access to data sources you can still dry-run the whole pipeline:
`uv run python scripts/make_synthetic_snapshot.py` then run an experiment. Synthetic runs
are flagged, and logged to `ledger/trials_synthetic.jsonl` (not committed), so they never
count as research trials.

## Longer history from Tiingo

Needs `TIINGO_API_KEY` in `.env` (free account). Tiingo data is for personal use and is
never committed; only small check reports are.

```bash
uv run python scripts/download_data.py configs/data/etf_daily_tiingo.yaml
uv run python scripts/validate_snapshot.py latest:etf_daily_tiingo_v1
uv run python scripts/compare_snapshots.py latest:etf_daily_tiingo_v1 latest:etf_daily_v1
uv run python scripts/run_experiment.py configs/experiments/h1_trend_long_history.yaml
git add ledger reports && git commit -m "ledger: H-1 on Tiingo history" && git push
```

To test whether a strategy's Sharpe really differs from its benchmarks (paired, with a
block bootstrap) and see calendar-year and stress-period returns, without logging a new
trial: `uv run python scripts/analyze_run.py --last 4` (writes `reports/runs/`).

## H-3: volatility forecasts (about 5 minutes on a laptop)

Does a HAR forecast of volatility (Corsi 2009, fed by an overnight-gap plus Garman-Klass
range proxy) beat H-1's 63-day sample vol, and does it make H-1's vol targeting more
accurate? The estimator and the outcomes were fixed before any real-data result; see the
comments in `configs/experiments/h3_har_sizing.yaml`.

```bash
uv run python scripts/eval_vol_forecasts.py configs/experiments/h3_vol_forecast_eval.yaml
uv run python scripts/run_experiment.py configs/experiments/h3_har_sizing.yaml
uv run python scripts/compare_strategies.py --auto H-3 H-1
git add ledger reports && git commit -m "ledger: H-3 HAR sizing on Tiingo history" && git push
```

Step 1 scores the forecasts only (no trial). Step 2 logs four H-3 trials that mirror
H-1-0010..0013. Step 3 pairs each with its H-1 twin: Sharpe difference, how far realised
vol strayed from the 10% target, max drawdown.

## H-2 data: S&P 500 stocks without survivorship bias (a few minutes)

Downloads every stock that was in the S&P 500 at any time since 2016, with the dates it
was a member, and reports how many member-days the free source actually covers (stocks
that were acquired or delisted are the ones that tend to go missing).

```bash
uv run python scripts/download_sp500.py
git add reports/h2 && git commit -m "H-2 data coverage report" && git push
```

Only the coverage report is committed; prices and membership stay in `data/`.

## H-2: momentum and low-volatility tilts in S&P 500 stocks (a few minutes)

The rules and the pass mark are fixed in `configs/experiments/h2_large_cap_tilts.yaml`
before any result. Five runs: momentum, low volatility, each again at 10 bps costs, and
momentum on today's members applied backwards (to measure survivorship bias).

```bash
uv run python scripts/h2_checks.py
uv run python scripts/run_experiment.py configs/experiments/h2_large_cap_tilts.yaml
uv run python scripts/analyze_run.py --last 5
git add ledger reports && git commit -m "H-2 runs" && git push
```

`h2_checks.py` is not a trial: it checks our momentum spread against Ken French's UMD
factor and measures the survivorship gap, writing `reports/h2/checks__<snapshot>.json`.

## H-4: earnings drift and insider buying from SEC filings (about 15-25 minutes)

Adds two free SEC EDGAR datasets to the H-2 snapshot: earnings releases (8-K item 2.02, with
the time the SEC accepted them) and open-market purchases by officers and directors (Form 4).
Needs `SEC_USER_AGENT` in `.env` ("Your Name you@example.com"); the SEC asks every client to
identify itself and to stay under 10 requests a second (the script uses 5). Raw files are
cached in `data/raw/edgar/`, so a rerun downloads nothing twice. The rules and the pass mark
are fixed in `configs/experiments/h4_event_signals.yaml` before any result.

```bash
uv run python scripts/download_edgar.py          # ~10-20 min the first time
uv run python scripts/h4_checks.py               # timing, coverage, event studies
uv run python scripts/run_experiment.py configs/experiments/h4_event_signals.yaml
uv run python scripts/analyze_run.py --last 4
git add ledger reports && git commit -m "H-4 runs" && git push
```

`h4_checks.py` is not a trial. It checks that the event dates are right (price moves should
peak on the event day, not the day before or after), that most member-quarters have an
earnings release, and how many names each portfolio holds, and it runs the event studies.
If the timing check fails, stop there: the portfolio runs would not mean anything.

## H-6: machine-learning stock ranking (about 5-10 minutes)

Uses the H-4 snapshot as it is (no new download). Twelve features from the H-2 price factors
and the H-4 event data feed two models (gradient boosting and ridge regression, fixed
settings), trained walk-forward: refitted each January on earlier months only, and only on
months whose next-month return was already known. Each month the top 20% of names by model
score are held. The rules and the pass mark are fixed in
`configs/experiments/h6_ml_ranking.yaml` before any result.

```bash
git pull origin main
uv sync --extra dev                              # adds scikit-learn
uv run python scripts/h6_checks.py               # coverage, shuffled-label control, prediction ICs
uv run python scripts/run_experiment.py configs/experiments/h6_ml_ranking.yaml
uv run python scripts/analyze_run.py --last 5
git add ledger reports && git commit -m "H-6 runs" && git push
```

`h6_checks.py` is not a trial. Its control refits the model on next-month returns shuffled
across stocks; a model that still "predicts" those would mean leakage in the pipeline, so if
that check fails, stop there.


## H-7 data: mid and small caps (about 20-40 minutes the first time)

No free list of past S&P 400/600 or Russell 2000 members exists, so the membership record is
the holdings iShares reports to the SEC each quarter for IWM (Russell 2000), IJH (S&P 400) and
IJR (S&P 600), public from September 2019 (Form N-PORT-P). Holdings list CUSIPs, not tickers:
tickers come from SEC fails-to-deliver files (the ticker in use near each report date), then
OpenFIGI for the rest. Each stock's prices are asked from Alpaca under its ticker as of its
last report date, so stocks that left the index or changed ticker are still found. The report
includes a replication check: each fund's reported holdings, held for the quarter, against
the fund's own return.

```bash
git pull origin main
# optional: a free OpenFIGI key (openfigi.com/api) in .env as OPENFIGI_API_KEY makes the
# ticker lookup about 10x faster; without one it waits on OpenFIGI's public rate limit
uv run python scripts/download_smallcap.py      # writes reports/h7/coverage__<snapshot>.json
git add reports && git commit -m "H-7 coverage" && git push
```

## H-7: momentum, low volatility and model ranking in small caps (about 10-20 minutes)

Russell 2000 members from the H-7 snapshot above. The rules and pass mark are fixed in
`configs/experiments/h7_small_cap.yaml` before any result. `h7_checks.py` runs first: its
price-identity audit compares every one-day move over 50% with the unadjusted price SEC
fails-to-deliver files give for that stock's CUSIP, and writes the stocks whose prices look
joined from two companies to `reports/h7/excluded_keys__<snapshot>.json`, which the
experiment leaves out. If any check fails, stop there.

```bash
git pull origin main
uv run python scripts/h7_checks.py               # identity audit, coverage, UMD check, shuffled control
uv run python scripts/run_experiment.py configs/experiments/h7_small_cap.yaml
uv run python scripts/analyze_run.py --last 6
git add ledger reports && git commit -m "H-7 runs" && git push
```
## H-8: small-cap loser filter (about 10-15 minutes)

Every Russell 2000 member at equal weight except the lowest-ranked fifth (by 252-day
volatility, and by the H-7 model), on the H-7 snapshot and exclusions. The idea came from the
H-7 results on the same years, so a pass is only a candidate; the rules, pass mark and the
confirmation a pass would need are in `configs/experiments/h8_loser_filter.yaml`.

```bash
git pull origin main
uv run python scripts/run_experiment.py configs/experiments/h8_loser_filter.yaml
uv run python scripts/analyze_run.py --last 6
uv run python scripts/h8_diagnostics.py
git add ledger reports && git commit -m "H-8 runs" && git push
```

## Cloud

The same code runs in a container on GCP or any VPS. See `docs/CLOUD.md`. Every cloud script is a
dry run unless `--apply` is given, and nothing is created without approval.

## Layout

```
configs/data/            data snapshot definitions (universe, window, feed)
configs/experiments/     experiment configs; *_sensitivity.yaml = variants of a base config
src/pts/data/            Alpaca bars, Ken French factors, FRED/SEC probes, checks, snapshots
src/pts/backtest/        simulator (sells first, next-bar fills, band), cost model, metrics
src/pts/strategies/      H-1 trend / vol-target rule and benchmark weights
src/pts/data/membership.py  point-in-time S&P 500 membership (H-2)
src/pts/data/panel.py    point-in-time stock panel: eligibility, ticker-reuse guard (H-2)
src/pts/strategies/cross_section.py  H-2 momentum / low-vol tilts with a holding buffer
src/pts/data/edgar.py    SEC EDGAR: Form 4 purchases, 8-K earnings dates, ticker->CIK per spell (H-4)
src/pts/strategies/events.py  H-4 earnings drift and insider purchase signals, event studies
src/pts/data/fund_holdings.py  H-7 ETF holdings, CUSIP-to-ticker mapping, membership spells
src/pts/data/splice_audit.py   H-7 check of big price moves against SEC fails-to-deliver prices
src/pts/ml/              H-6 features, labels, purged walk-forward models, rank ICs
src/pts/strategies/ml_rank.py  H-6 model-ranked and composite-ranked portfolios
src/pts/forecast/        H-3 volatility forecasts (sample, EWMA, HAR) and forecast scoring
src/pts/causality.py     look-ahead canary used in tests
src/pts/ledger.py        append-only trial ledger (commit, config hash, data snapshot)
src/pts/experiment.py    one experiment end to end
scripts/                 command-line entry points
docs/                    DATA.md, CONVENTIONS.md, LEGACY_REUSE.md
ledger/trials.jsonl      research trial ledger (committed)
reports/                 probe results and snapshot validation summaries (committed, no data rows)
```

## Rules this code follows

- Decisions use data up to the close of day t and fill at the next open (or close).
- Every trial is logged; synthetic runs are kept apart.
- Data versions are content hashes; experiments name the snapshot they used.
- No orders, no live trading, no paid data. Legacy repo `personal-trading-system` is
  read-only; reused code is credited in `docs/LEGACY_REUSE.md`.
