"""Portfolios from a precomputed fundamentals score panel (Stage 2, A-3).

The score panel (decision dates x symbols, NaN where a stock is not scored) is built outside
the simulator, point in time, by scripts/a3_run.py and passed in as the ``fundamental_scores``
dataset. Names without a score are never held.
"""

from __future__ import annotations

import pandas as pd

from pts.strategies.cross_section import construct


def score_weights(
    close: pd.DataFrame,
    *,
    eligible: pd.DataFrame,
    fundamental_scores: pd.DataFrame,
    construction: str = "tilt",
    top: float = 0.2,
    keep: float = 0.3,
    first_decision: str | None = None,
) -> pd.DataFrame:
    """``tilt`` (weight proportional to score rank), ``top`` (top fifth, equal weight, 30%
    buffer) or ``equal`` (every scored name at equal weight: the scored-universe benchmark)."""
    s = fundamental_scores.reindex(columns=close.columns)
    s = s.loc[s.index.isin(close.index)]
    if first_decision:
        s = s.loc[s.index >= pd.Timestamp(first_decision)]
    elig = eligible.reindex(index=s.index, columns=s.columns).fillna(False).astype(bool)
    if construction == "equal":
        e = (s.notna() & elig).astype(float)
        w = e.div(e.sum(axis=1), axis=0)
        return w.loc[e.sum(axis=1) > 0]
    return construct(s, elig, construction, top=top, keep=keep)
