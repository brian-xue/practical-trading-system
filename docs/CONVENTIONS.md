# Execution and backtest conventions

These are implemented in `src/pts/backtest/simulator.py` and tested in
`tests/test_simulator.py`. The same conventions will be reused for paper replay (Stage 4).

1. **Timing.** A decision on day t uses data up to and including t's close. It fills at
   t+1's open (`fill: next_open`, default) or t+1's close (`fill: next_close`).
   `tests/test_strategy_trend.py::test_canary_detects_lookahead` shows the causality
   check catching a rule that peeks at tomorrow.
2. **Sells first.** On a rebalance all sells execute before any buy; buys are scaled so
   cash never goes negative. This fixes the legacy PortfolioService, which processed
   intents in list order and had buys rejected at full investment.
3. **No-trade band.** A name is left alone when |target - current weight| <= band.
4. **Costs.** `half_spread + impact_coef * daily_vol * sqrt(notional / ADV$)` per fill,
   plus optional commission and sell-side fees (`src/pts/backtest/costs.py`). Volatility
   and ADV are lagged one day. Defaults: 2 bp half-spread (5 bp for DBC), impact 0.1.
5. **Cash.** Idle cash earns the Ken French daily risk-free rate when `cash_rate: ff_rf`.
6. **Constraints.** Long-only, weights sum to at most 1, fractional shares.
7. **Prices.** Adjusted prices; dividends are implicitly reinvested. Share counts are
   research quantities, not broker quantities.
8. **Metrics.** Sharpe on daily excess returns; Lo (2002) iid standard error; one-way
   turnover = half the traded notional per year over average equity; cost drag = costs
   per year over average equity.
9. **Cross-check.** With zero costs our equity matches vectorbt's
   `Portfolio.from_orders(size_type="targetpercent", call_seq="auto")` to 1e-6
   (`tests/test_crosscheck_vectorbt.py`).
