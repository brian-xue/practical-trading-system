"""Optional outside check: our simulator vs vectorbt on the same target-weight tape.

Installed with `uv sync --extra crosscheck`; skipped otherwise. Both fill at the next
bar's open with zero costs and process sells before buys, so equity should agree.
"""

import numpy as np
import pandas as pd
import pytest

from pts.backtest.costs import CostModel
from pts.backtest.simulator import simulate

vbt = pytest.importorskip("vectorbt")


def test_matches_vectorbt_target_percent(synthetic):
    bars, _ = synthetic
    close = bars.pivot(index="session", columns="symbol", values="close")
    open_ = bars.pivot(index="session", columns="symbol", values="open")
    rng = np.random.default_rng(5)
    dates = close.index[::21][:-1]
    w = pd.DataFrame(
        rng.dirichlet(np.ones(close.shape[1]), len(dates)) * 0.9, index=dates, columns=close.columns
    )
    ours = simulate(open_, close, w, cost_model=CostModel(0.0, impact_coef=0.0), initial_cash=100_000.0)
    # vectorbt: orders placed on the bar after the decision, at that bar's open
    size = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    pos = close.index.get_indexer(dates) + 1
    size.iloc[pos] = w.to_numpy()
    pf = vbt.Portfolio.from_orders(
        close=close,
        size=size,
        size_type="targetpercent",
        price=open_,
        init_cash=100_000.0,
        cash_sharing=True,
        group_by=True,
        call_seq="auto",
        freq="1D",
    )
    theirs = pf.value()
    assert np.allclose(ours.equity.to_numpy(), theirs.to_numpy(), rtol=1e-6)
