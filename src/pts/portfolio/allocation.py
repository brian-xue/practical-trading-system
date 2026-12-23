"""Baseline allocators (Phase 3, M2): cash-only, equal weight, inverse volatility, and
fixed sleeve budgets that combine them.

Eligibility comes first and is decided outside the allocator (by a signal, a thesis or
a hand-written list). An allocator only spreads a sleeve's capital across the assets it
is told are eligible; it never sees, and never tries to infer, an expected return. With
no eligible asset a sleeve holds cash.

Causality: the weights for decision date t use closes up to and including t only. The
function slices the history itself, so passing a longer frame cannot leak future data.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

from pts.portfolio.types import Budget, PortfolioTargets

Method = Literal["cash", "equal", "inverse_vol"]


@dataclass(frozen=True)
class InverseVolConfig:
    """Settings for inverse-volatility weights inside a sleeve.

    - ``lookback``: number of most recent daily returns used (calendar of the price frame).
    - ``min_obs``: valid returns needed inside the lookback; fewer -> the asset is excluded.
    - ``vol_floor``: floor on daily volatility, so a near-constant price cannot take the
      whole sleeve. 0.002 a day is about 3% a year.
    - ``max_stale``: an asset whose last valid close is more than this many sessions before
      the decision date is excluded (stale data).
    """

    lookback: int = 63
    min_obs: int = 40
    vol_floor: float = 0.002
    max_stale: int = 3


@dataclass
class AllocationLog:
    excluded: list[dict] = field(default_factory=list)  # {sleeve, asset, reason}
    vols: dict[str, dict[str, float]] = field(default_factory=dict)


def equal_weights(eligible: Sequence[str]) -> dict[str, float]:
    assets = sorted(set(eligible))
    return {a: 1.0 / len(assets) for a in assets} if assets else {}


def inverse_vol_weights(
    close: pd.DataFrame,
    date: pd.Timestamp,
    eligible: Sequence[str],
    cfg: InverseVolConfig | None = None,
    *,
    sleeve: str = "",
    log: AllocationLog | None = None,
) -> dict[str, float]:
    """Weights proportional to 1 / max(daily vol, floor) over eligible assets with history."""
    cfg = cfg or InverseVolConfig()
    log = log if log is not None else AllocationLog()
    hist = close.loc[:date]
    if hist.empty or hist.index[-1] != date:
        raise ValueError(f"decision date {date} not in price history")
    inv: dict[str, float] = {}
    vols: dict[str, float] = {}
    for a in sorted(set(eligible)):
        if a not in hist.columns:
            log.excluded.append({"sleeve": sleeve, "asset": a, "reason": "no price column"})
            continue
        s = hist[a]
        valid_idx = np.flatnonzero(np.isfinite(s.to_numpy(dtype=float)))
        if len(valid_idx) == 0 or (len(s) - 1 - valid_idx[-1]) > cfg.max_stale:
            log.excluded.append({"sleeve": sleeve, "asset": a, "reason": "stale or missing price"})
            continue
        r = s.pct_change(fill_method=None).iloc[-cfg.lookback :]
        r = r[np.isfinite(r)]
        if len(r) < cfg.min_obs:
            log.excluded.append(
                {"sleeve": sleeve, "asset": a, "reason": f"insufficient history ({len(r)} < {cfg.min_obs})"}
            )
            continue
        v = max(float(r.std(ddof=1)), cfg.vol_floor)
        vols[a] = v
        inv[a] = 1.0 / v
    log.vols[sleeve] = vols
    tot = sum(inv.values())
    return {a: x / tot for a, x in inv.items()} if tot > 0 else {}


def allocate(
    date: pd.Timestamp,
    close: pd.DataFrame,
    budget: Budget,
    eligible: Mapping[str, Sequence[str]],
    methods: Mapping[str, Method],
    *,
    inverse_vol: InverseVolConfig | None = None,
    log: AllocationLog | None = None,
) -> PortfolioTargets:
    """Fixed sleeve budgets; inside each sleeve, the named method over its eligible assets.

    Sleeves in ``budget`` but missing from ``eligible`` have no eligible asset and hold cash.
    Portfolio weight = budget fraction x sleeve weight. Residual budget is cash.
    """
    log = log if log is not None else AllocationLog()
    weights: dict[str, dict[str, float]] = {}
    for s in sorted(budget.fractions):
        elig = list(eligible.get(s, ()))
        m = methods.get(s, "cash")
        if m == "cash" or not elig:
            inner: dict[str, float] = {}
        elif m == "equal":
            inner = equal_weights(elig)
        elif m == "inverse_vol":
            inner = inverse_vol_weights(close, date, elig, inverse_vol, sleeve=s, log=log)
        else:
            raise ValueError(f"unknown method {m!r}")
        b = budget.fractions[s]
        weights[s] = {a: b * w for a, w in inner.items() if w > 0}
    return PortfolioTargets(date=date, weights=weights, budgets=dict(budget.fractions))


def cash_only(date: pd.Timestamp, sleeves: Sequence[str] = ("main",)) -> PortfolioTargets:
    """Everything in cash: every named sleeve is liquidated and its budget set to zero."""
    return PortfolioTargets(date=date, weights={s: {} for s in sleeves}, budgets=dict.fromkeys(sleeves, 0.0))
