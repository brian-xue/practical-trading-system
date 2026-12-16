"""H-6 ML ranking strategies on the point-in-time S&P 500 panel.

``ml_rank_weights``: each month-end, a walk-forward model (gradient boosting or ridge,
fixed hyperparameters, refitted each January on all earlier months whose labels are known)
scores every eligible name from the H-6 features; hold the top 20% at equal weight, with a
30% holding buffer as in H-2. ``composite_rank_weights``: the same portfolio rule on a plain
equal-weight sum of the ranked features with the signs the literature gives them, as a
no-learning comparison.

Decisions start at ``first_oos`` (the first month with a model trained on >= 24 months).
"""

from __future__ import annotations

import pandas as pd

from pts.ml.features import FEATURES, build_dataset
from pts.ml.walkforward import walk_forward_predict
from pts.strategies.cross_section import _decision_dates, construct, exclude_with_buffer, select_with_buffer

# literature signs: +1 = higher rank expected to earn more
COMPOSITE_SIGNS = {
    "mom_12_1": 1.0,
    "rev_1m": -1.0,
    "vol_252": -1.0,
    "max_ret_21": -1.0,
    "high_52w": 1.0,
    "ear_latest": 1.0,
    "insider_n_126": 1.0,
}


TARGETS = {"rank": "label", "raw_excess": "fwd_excess"}


def _dataset(
    close,
    eligible,
    close_raw,
    member,
    volume,
    earnings_events,
    insider_purchases,
    rebalance,
    features,
    include_endings=False,
):
    dates = _decision_dates(eligible, rebalance)
    return build_dataset(
        close,
        close_raw=close_raw,
        eligible=eligible,
        member=eligible if member is None else member,
        dates=dates,
        volume=volume,
        earnings_events=earnings_events,
        insider_purchases=insider_purchases,
        features=features,
        include_endings=include_endings,
    )


def ml_rank_weights(
    close: pd.DataFrame,
    *,
    eligible: pd.DataFrame,
    close_raw: pd.DataFrame,
    member: pd.DataFrame | None = None,
    volume: pd.DataFrame | None = None,
    earnings_events: pd.DataFrame | None = None,
    insider_purchases: pd.DataFrame | None = None,
    model: str = "gbm",
    model_params: dict | None = None,
    features: list[str] | None = None,
    first_oos: str = "2019-01-01",
    min_train_periods: int = 24,
    refit: str = "Y",
    top: float = 0.2,
    keep: float = 0.3,
    rebalance: str = "ME",
    target: str = "rank",
    construction: str = "top",
    include_endings: bool = False,
) -> pd.DataFrame:
    """``target`` (Stage 2, E-1): ``rank`` trains on the cross-sectional rank of next-month
    return (Stage 1), ``raw_excess`` on the raw return minus the equal-weight mean, extremes
    kept. ``construction``: ``top`` or ``tilt`` (pts.strategies.cross_section.construct)."""
    scores = ml_scores(
        close,
        eligible=eligible,
        close_raw=close_raw,
        member=member,
        volume=volume,
        earnings_events=earnings_events,
        insider_purchases=insider_purchases,
        model=model,
        model_params=model_params,
        features=features,
        first_oos=first_oos,
        min_train_periods=min_train_periods,
        refit=refit,
        rebalance=rebalance,
        target=target,
        include_endings=include_endings,
    )
    if scores.empty:
        return pd.DataFrame(columns=close.columns, dtype=float)
    return construct(scores, eligible, construction, top=top, keep=keep)


def ml_scores(
    close: pd.DataFrame,
    *,
    eligible: pd.DataFrame,
    close_raw: pd.DataFrame,
    member: pd.DataFrame | None = None,
    volume: pd.DataFrame | None = None,
    earnings_events: pd.DataFrame | None = None,
    insider_purchases: pd.DataFrame | None = None,
    model: str = "gbm",
    model_params: dict | None = None,
    features: list[str] | None = None,
    first_oos: str = "2019-01-01",
    min_train_periods: int = 24,
    refit: str = "Y",
    rebalance: str = "ME",
    target: str = "rank",
    include_endings: bool = False,
) -> pd.DataFrame:
    """Walk-forward model scores, decision dates x symbols (empty before ``first_oos``)."""
    features = list(features or FEATURES)
    if target not in TARGETS:
        raise ValueError(f"unknown target {target}; one of {sorted(TARGETS)}")
    data = _dataset(
        close,
        eligible,
        close_raw,
        member,
        volume,
        earnings_events,
        insider_purchases,
        rebalance,
        features,
        include_endings,
    )
    pred = walk_forward_predict(
        data,
        features,
        model=model,
        model_params=model_params,
        first_oos=first_oos,
        min_train_periods=min_train_periods,
        refit=refit,
        label=TARGETS[target],
    )
    if pred.empty:
        return pd.DataFrame(columns=close.columns, dtype=float)
    return pred.unstack("symbol").reindex(columns=close.columns)


def ml_filter_weights(
    close: pd.DataFrame,
    *,
    eligible: pd.DataFrame,
    close_raw: pd.DataFrame,
    member: pd.DataFrame | None = None,
    volume: pd.DataFrame | None = None,
    earnings_events: pd.DataFrame | None = None,
    insider_purchases: pd.DataFrame | None = None,
    model: str = "gbm",
    model_params: dict | None = None,
    features: list[str] | None = None,
    first_oos: str = "2019-01-01",
    min_train_periods: int = 24,
    refit: str = "Y",
    drop: float = 0.2,
    keep_out: float = 0.3,
    rebalance: str = "ME",
) -> pd.DataFrame:
    """H-8: every eligible name at equal weight except the lowest-scored ``drop`` fraction."""
    scores = ml_scores(
        close,
        eligible=eligible,
        close_raw=close_raw,
        member=member,
        volume=volume,
        earnings_events=earnings_events,
        insider_purchases=insider_purchases,
        model=model,
        model_params=model_params,
        features=features,
        first_oos=first_oos,
        min_train_periods=min_train_periods,
        refit=refit,
        rebalance=rebalance,
    )
    if scores.empty:
        return pd.DataFrame(columns=close.columns, dtype=float)
    return exclude_with_buffer(scores, eligible, scores.index, drop=drop, keep_out=keep_out)


def composite_scores(data: pd.DataFrame, signs: dict[str, float] | None = None) -> pd.Series:
    signs = signs or COMPOSITE_SIGNS
    return sum(data[f] * s for f, s in signs.items()) / len(signs)


def composite_rank_weights(
    close: pd.DataFrame,
    *,
    eligible: pd.DataFrame,
    close_raw: pd.DataFrame,
    member: pd.DataFrame | None = None,
    volume: pd.DataFrame | None = None,
    earnings_events: pd.DataFrame | None = None,
    insider_purchases: pd.DataFrame | None = None,
    first_oos: str = "2019-01-01",
    top: float = 0.2,
    keep: float = 0.3,
    rebalance: str = "ME",
) -> pd.DataFrame:
    data = _dataset(
        close, eligible, close_raw, member, volume, earnings_events, insider_purchases, rebalance, FEATURES
    )
    score = composite_scores(data)
    score = score[score.index.get_level_values("date") >= pd.Timestamp(first_oos)]
    scores = score.unstack("symbol").reindex(columns=close.columns)
    return select_with_buffer(scores, eligible, scores.index, top=top, keep=keep)


def vol_high_scores(data: pd.DataFrame) -> pd.Series:
    """Stage 2 mandatory benchmark: equal-weight ranks of low 252-day volatility and closeness
    to the 52-week high (features are already cross-sectional ranks in ``data``)."""
    return (-data["vol_252"] + data["high_52w"]) / 2


def composite_vh_weights(
    close: pd.DataFrame,
    *,
    eligible: pd.DataFrame,
    close_raw: pd.DataFrame,
    member: pd.DataFrame | None = None,
    volume: pd.DataFrame | None = None,
    first_oos: str = "2019-01-01",
    top: float = 0.2,
    keep: float = 0.3,
    rebalance: str = "ME",
    construction: str = "top",
) -> pd.DataFrame:
    data = _dataset(
        close, eligible, close_raw, member, volume, None, None, rebalance, ["vol_252", "high_52w"]
    )
    score = vol_high_scores(data)
    score = score[score.index.get_level_values("date") >= pd.Timestamp(first_oos)]
    scores = score.unstack("symbol").reindex(columns=close.columns)
    return construct(scores, eligible, construction, top=top, keep=keep)
