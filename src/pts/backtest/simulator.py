"""A small, explicit daily portfolio simulator for target-weight strategies.

Conventions (one place for all of them, shared later by paper and live replay):
- A strategy decides target weights from data up to and including the close of day t.
- Orders fill at the next session's open (``fill="next_open"``) or close
  (``fill="next_close"``). Never on the decision bar.
- Sells are executed before buys, and buys are scaled down so cash never goes negative.
  (The legacy PortfolioService processed intents in list order, so at full investment
  buys were rejected for lack of cash; this fixes that.)
- A no-trade band skips a name whose weight is within ``band`` of its target.
- Costs come from ``CostModel`` and are paid in cash at fill time.
- Idle cash earns ``cash_rate`` (daily simple rate), e.g. the Ken French RF series.
- Long-only, no leverage: target weights must be >= 0 and sum to <= 1.
- Prices are split- and dividend-adjusted, so dividends are implicitly reinvested; share
  counts are therefore research quantities, not broker quantities.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from pts.backtest.costs import CostModel


@dataclass
class SimResult:
    equity: pd.Series
    cash: pd.Series
    positions: pd.DataFrame  # shares held at each close
    weights: pd.DataFrame  # weights at each close
    trades: pd.DataFrame  # one row per fill
    costs: pd.Series  # cost paid per day

    @property
    def returns(self) -> pd.Series:
        return self.equity.pct_change().fillna(0.0)


def simulate(
    open_: pd.DataFrame,
    close: pd.DataFrame,
    targets: pd.DataFrame,
    *,
    cost_model: CostModel | None = None,
    fill: str = "next_open",
    initial_cash: float = 100_000.0,
    band: float = 0.0,
    cash_rate: pd.Series | None = None,
    volume: pd.DataFrame | None = None,
    vol_window: int = 63,
    adv_window: int = 20,
) -> SimResult:
    if fill not in ("next_open", "next_close"):
        raise ValueError("fill must be 'next_open' or 'next_close'")
    cost_model = cost_model or CostModel()
    close = close.sort_index()
    index = close.index
    symbols = list(close.columns)
    open_ = open_.reindex(index=index, columns=symbols)
    targets = targets.reindex(columns=symbols).fillna(0.0).sort_index()
    if (targets < -1e-12).any().any():
        raise ValueError("long-only simulator: negative target weight")
    if (targets.sum(axis=1) > 1 + 1e-9).any():
        raise ValueError("target weights sum above 1 (no leverage)")
    unknown = targets.index.difference(index)
    if len(unknown):
        raise ValueError(f"target dates not in price index: {list(unknown[:3])}")

    rets = close.pct_change()
    daily_vol = rets.rolling(vol_window, min_periods=20).std().shift(1)  # known before t
    if volume is not None:
        adv = (volume.reindex(index=index, columns=symbols) * close).rolling(adv_window).mean()
        adv = adv.shift(1)
    else:
        adv = pd.DataFrame(np.nan, index=index, columns=symbols)
    rate = cash_rate.reindex(index).fillna(0.0) if cash_rate is not None else pd.Series(0.0, index=index)

    shares = np.zeros(len(symbols))
    cash = float(initial_cash)
    pending: np.ndarray | None = None
    eq_out, cash_out, pos_out, cost_out = [], [], [], []
    trades: list[dict] = []
    target_dates = set(targets.index)

    for i, day in enumerate(index):
        day_cost = 0.0
        if pending is not None:
            px_row = (open_ if fill == "next_open" else close).loc[day].to_numpy(dtype=float)
            px_row = np.where(np.isfinite(px_row), px_row, close.loc[day].to_numpy(dtype=float))
            cash, shares, day_cost, fills = _rebalance(
                day,
                symbols,
                shares,
                cash,
                pending,
                px_row,
                band,
                cost_model,
                daily_vol.loc[day].to_numpy(dtype=float),
                adv.loc[day].to_numpy(dtype=float),
            )
            trades.extend(fills)
            pending = None
        px_close = close.loc[day].to_numpy(dtype=float)
        if i > 0:
            cash *= 1.0 + float(rate.iloc[i])
        held = np.nan_to_num(px_close) * shares
        equity = cash + held.sum()
        eq_out.append(equity)
        cash_out.append(cash)
        pos_out.append(shares.copy())
        cost_out.append(day_cost)
        if day in target_dates and i + 1 < len(index):
            pending = targets.loc[day].to_numpy(dtype=float)

    positions = pd.DataFrame(pos_out, index=index, columns=symbols)
    equity_s = pd.Series(eq_out, index=index, name="equity")
    weights = positions.mul(close.fillna(0.0)).div(equity_s, axis=0)
    trade_df = pd.DataFrame(
        trades, columns=["session", "symbol", "side", "shares", "price", "notional", "cost"]
    )
    return SimResult(
        equity=equity_s,
        cash=pd.Series(cash_out, index=index, name="cash"),
        positions=positions,
        weights=weights,
        trades=trade_df,
        costs=pd.Series(cost_out, index=index, name="cost"),
    )


def _rebalance(day, symbols, shares, cash, target_w, px, band, cost_model, dvol, adv):
    valid = np.isfinite(px) & (px > 0)
    equity = cash + float(np.sum(np.where(valid, px * shares, 0.0)))
    current_w = np.where(valid, px * shares / equity, 0.0) if equity > 0 else shares * 0
    desired = target_w * equity / np.where(valid, px, 1.0)
    # names inside the no-trade band, or without a price today, keep their shares
    keep = (~valid) | (np.abs(target_w - current_w) <= band)
    desired = np.where(keep, shares, desired)
    delta = desired - shares
    fills: list[dict] = []
    total_cost = 0.0

    def record(j, qty):
        nonlocal cash, total_cost
        notional = qty * px[j]
        c = cost_model.cost(
            symbols[j],
            notional,
            px[j],
            is_sell=qty < 0,
            daily_vol=float(np.nan_to_num(dvol[j])),
            adv_dollars=float(adv[j]),
        )
        cash -= notional + c
        total_cost += c
        shares[j] += qty
        fills.append(
            {
                "session": day,
                "symbol": symbols[j],
                "side": "sell" if qty < 0 else "buy",
                "shares": abs(qty),
                "price": px[j],
                "notional": abs(notional),
                "cost": c,
            }
        )

    # 1) sells first
    for j in np.where(delta < -1e-12)[0]:
        record(j, delta[j])
    # 2) buys, scaled so cash (after estimated costs) stays non-negative
    buy_idx = np.where(delta > 1e-12)[0]
    if len(buy_idx):
        notional = delta[buy_idx] * px[buy_idx]
        est_cost = np.array(
            [
                cost_model.cost(
                    symbols[j],
                    n,
                    px[j],
                    is_sell=False,
                    daily_vol=float(np.nan_to_num(dvol[j])),
                    adv_dollars=float(adv[j]),
                )
                for j, n in zip(buy_idx, notional, strict=True)
            ]
        )
        need = float(notional.sum() + est_cost.sum())
        scale = min(1.0, cash / need) if need > 0 else 1.0
        scale = max(scale, 0.0) * (1 - 1e-12)
        for j in buy_idx:
            record(j, delta[j] * scale)
    return cash, shares, total_cost, fills
