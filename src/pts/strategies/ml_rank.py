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
from pts.strategies.cross_section import _decision_dates, exclude_with_buffer, select_with_buffer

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


def _dataset(
    close, eligible, close_raw, member, volume, earnings_events, insider_purchases, rebalance, features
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
) -> pd.DataFrame:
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
    return select_with_buffer(scores, eligible, scores.index, top=top, keep=keep)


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
) -> pd.DataFrame:
    """Walk-forward model scores, decision dates x symbols (empty before ``first_oos``)."""
    features = list(features or FEATURES)
    data = _dataset(
        close, eligible, close_raw, member, volume, earnings_events, insider_purchases, rebalance, features
    )
    pred = walk_forward_predict(
        data,
        features,
        model=model,
        model_params=model_params,
        first_oos=first_oos,
        min_train_periods=min_train_periods,
        refit=refit,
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
