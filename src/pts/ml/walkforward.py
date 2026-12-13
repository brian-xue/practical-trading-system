"""Walk-forward (expanding window) training and prediction with a purge on label overlap.

For each refit period (calendar year by default) the model is fitted once, on the first
out-of-sample decision date f of that period, using only rows whose label ended on or before
f. It then scores every decision date in the period. Nothing about a row's future enters a
model before that future is known. Hyperparameters are fixed in the config, not tuned.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

GBM_DEFAULTS = dict(
    max_iter=200,
    learning_rate=0.05,
    max_leaf_nodes=15,
    min_samples_leaf=200,
    l2_regularization=1.0,
    early_stopping=False,
    random_state=0,
)
RIDGE_DEFAULTS = dict(alpha=1.0)


def make_model(name: str, params: dict | None = None):
    params = dict(params or {})
    if name == "gbm":
        from sklearn.ensemble import HistGradientBoostingRegressor

        return HistGradientBoostingRegressor(**{**GBM_DEFAULTS, **params})
    if name == "ridge":
        from sklearn.linear_model import Ridge

        return Ridge(**{**RIDGE_DEFAULTS, **params})
    raise ValueError(f"unknown model {name}")


def walk_forward_predict(
    data: pd.DataFrame,
    features: list[str],
    *,
    model: str = "gbm",
    model_params: dict | None = None,
    first_oos: str | pd.Timestamp = "2019-01-01",
    min_train_periods: int = 24,
    refit: str = "Y",
    label: str = "label",
) -> pd.Series:
    """Out-of-sample predictions indexed like ``data`` rows on OOS dates. ``attrs['fits']``
    lists each fit: date, training rows, training dates, last label end used."""
    dates = pd.DatetimeIndex(data.index.get_level_values("date"))
    uniq = dates.unique().sort_values()
    oos = uniq[uniq >= pd.Timestamp(first_oos)]
    preds = []
    fits = []
    label_end = pd.DatetimeIndex(data["label_end"])
    has_label = data[label].notna().to_numpy()
    for _, group in pd.Series(oos, index=oos).groupby(oos.to_period(refit[0])):
        f = group.iloc[0]
        train = has_label & np.asarray(label_end <= f)
        n_dates = dates[train].nunique()
        if n_dates < min_train_periods:
            continue
        m = make_model(model, model_params)
        m.fit(data.loc[train, features].to_numpy(), data.loc[train, label].to_numpy())
        score = np.asarray(dates.isin(group.to_numpy()))
        p = pd.Series(m.predict(data.loc[score, features].to_numpy()), index=data.index[score])
        preds.append(p)
        fits.append(
            {
                "fit_date": str(f.date()),
                "train_rows": int(train.sum()),
                "train_dates": int(n_dates),
                "last_label_end": str(label_end[train].max().date()),
                "scored_dates": len(group),
            }
        )
    out = pd.concat(preds) if preds else pd.Series(dtype=float)
    out.attrs["fits"] = fits
    return out


def information_coefficients(data: pd.DataFrame, score: pd.Series, target: str = "fwd_excess") -> pd.Series:
    """Spearman rank correlation of score and realised target across names, per date."""
    df = pd.DataFrame({"s": score, "y": data[target]}).dropna()
    out = {}
    for d, g in df.groupby(level="date"):
        if len(g) >= 10 and g["s"].nunique() > 1:
            out[d] = g["s"].rank().corr(g["y"].rank())
    return pd.Series(out, dtype=float)


def mean_t(x: pd.Series) -> dict:
    x = x.dropna()
    if len(x) < 2:
        return {"mean": None, "t": None, "n": len(x)}
    se = x.std(ddof=1) / np.sqrt(len(x))
    return {"mean": float(x.mean()), "t": float(x.mean() / se) if se > 0 else None, "n": len(x)}
