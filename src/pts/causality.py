"""Look-ahead canary: a strategy's decision at t must not change when data after t is
removed. Run on every strategy in tests; a leaky rule (e.g. one that peeks at
tomorrow's price) fails it."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd


def check_causal(
    strategy: Callable[[pd.DataFrame], pd.DataFrame],
    close: pd.DataFrame,
    probe_dates: list[pd.Timestamp],
    atol: float = 1e-10,
) -> list[str]:
    full = strategy(close)
    problems = []
    for t in probe_dates:
        truncated = strategy(close.loc[:t])
        if t not in full.index:
            continue
        if t not in truncated.index:
            problems.append(f"{t.date()}: decision missing when future data removed")
            continue
        a = full.loc[t].to_numpy(dtype=float)
        b = truncated.loc[t].reindex(full.columns).to_numpy(dtype=float)
        if not np.allclose(a, b, atol=atol, equal_nan=True):
            problems.append(f"{t.date()}: decision changes when future data removed")
    return problems
