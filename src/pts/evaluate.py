"""Stage 2 evaluation layer (S2-0; plan rev 4, sections 5.2 and 5.5).

Rank IC is necessary evidence, not sufficient. Every Stage 2 candidate is reported with:

  ic_summary         rank IC per date, mean, Newey-West t, by year
  decile_table       mean forward return per score decile, top-minus-bottom spread with NW t,
                     and how monotone the deciles are
  factor_alpha       OLS alpha of a return series on factor returns, with HAC (Newey-West)
                     standard errors, annualised
  tost               two one-sided tests: is the mean inside +-margin (an economic margin
                     set in advance)? Used to call a result "no better than X", not only
                     "not significantly different"
  permutation_test   within-date shuffles of the score; >= 100 for exploratory work, about
                     1,000 for key confirmations; p = (k + 1) / (n + 1)
  build_vs_buy       does the strategy add anything over a fund one could simply buy?
                     Alpha and correlation of the strategy on each buyable alternative
  benchmark scores   mandatory Track E benchmarks: the vol + 52-week-high composite and a
                     walk-forward ridge on the same features
  spreads            Corwin-Schultz and Abdi-Ranaldo bid-ask estimates from daily bars

Panels use a (date, symbol) MultiIndex, as pts.ml.walkforward does. numpy and pandas only.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from pts.forecast.evaluate import newey_west_var

# ----------------------------------------------------------------------------- statistics


def default_lag(n: int) -> int:
    """Newey-West (1994) rule of thumb: floor(4 (n/100)^(2/9))."""
    return max(1, math.floor(4 * (n / 100) ** (2 / 9)))


def _norm_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def nw_mean(x: pd.Series | np.ndarray, lag: int | None = None) -> dict:
    """Mean, Newey-West standard error and t of a series (NaNs dropped)."""
    a = pd.Series(x).dropna().to_numpy(dtype=float)
    n = len(a)
    if n < 3:
        return {"mean": None, "se": None, "t": None, "n": n, "lag": None}
    lag = default_lag(n) if lag is None else lag
    var = newey_west_var(a, min(lag, n - 2))
    se = math.sqrt(var) if var > 0 else float("nan")
    m = float(a.mean())
    return {"mean": m, "se": se, "t": m / se if se and se > 0 else None, "n": n, "lag": lag}


def tost(x: pd.Series | np.ndarray, margin: float, lag: int | None = None) -> dict:
    """Equivalence test of H0: |mean| >= margin against H1: |mean| < margin, with NW errors
    and a normal approximation. ``equivalent`` at the 5% level when p < 0.05."""
    if margin <= 0:
        raise ValueError("margin must be positive")
    s = nw_mean(x, lag)
    if s["t"] is None:
        return {**s, "margin": margin, "p": None, "equivalent": None}
    p_low = _norm_sf((s["mean"] + margin) / s["se"])  # H0: mean <= -margin
    p_high = _norm_sf((margin - s["mean"]) / s["se"])  # H0: mean >= +margin
    p = max(p_low, p_high)
    return {**s, "margin": margin, "p": p, "equivalent": p < 0.05}


def factor_alpha(
    returns: pd.Series, factors: pd.DataFrame, lag: int | None = None, periods_per_year: int = 252
) -> dict:
    """OLS of returns on factor returns (same frequency, excess of cash where relevant) with
    a HAC sandwich covariance. Alpha is reported per period and annualised."""
    df = pd.concat([returns.rename("_y"), factors], axis=1, join="inner").dropna()
    n, k = len(df), factors.shape[1]
    if n <= k + 5:
        raise ValueError("too few observations for the regression")
    y = df["_y"].to_numpy(float)
    X = np.column_stack([np.ones(n), df[factors.columns].to_numpy(float)])
    xtx_inv = np.linalg.inv(X.T @ X)
    b = xtx_inv @ X.T @ y
    e = y - X @ b
    lag = default_lag(n) if lag is None else lag
    u = X * e[:, None]
    S = u.T @ u
    for j in range(1, lag + 1):
        w = 1 - j / (lag + 1)
        G = u[j:].T @ u[:-j]
        S += w * (G + G.T)
    cov = xtx_inv @ S @ xtx_inv
    se = np.sqrt(np.diag(cov))
    r2 = 1 - (e @ e) / ((y - y.mean()) @ (y - y.mean())) if n > 1 else float("nan")
    return {
        "alpha": float(b[0]),
        "alpha_ann": float(b[0] * periods_per_year),
        "alpha_t": float(b[0] / se[0]) if se[0] > 0 else None,
        "betas": {c: float(v) for c, v in zip(factors.columns, b[1:], strict=True)},
        "beta_t": {c: float(v / s) for c, v, s in zip(factors.columns, b[1:], se[1:], strict=True)},
        "r2": float(r2),
        "n": n,
        "lag": lag,
    }


# ----------------------------------------------------------------------------- cross-section


def rank_ic(score: pd.Series, target: pd.Series, min_names: int = 10) -> pd.Series:
    """Spearman correlation of score and target across names, per date."""
    df = pd.DataFrame({"s": score, "y": target}).dropna()
    out = {}
    for d, g in df.groupby(level=0):
        if len(g) >= min_names and g["s"].nunique() > 1 and g["y"].nunique() > 1:
            out[d] = g["s"].rank().corr(g["y"].rank())
    return pd.Series(out, dtype=float)


def ic_summary(score: pd.Series, target: pd.Series, lag: int | None = None) -> dict:
    ic = rank_ic(score, target)
    s = nw_mean(ic, lag)
    s["by_year"] = {str(y): float(v.mean()) for y, v in ic.groupby(pd.DatetimeIndex(ic.index).year)}
    return s


def decile_table(score: pd.Series, target: pd.Series, n_bins: int = 10, lag: int | None = None) -> dict:
    """Mean target per score bin (1 = lowest score), the top-minus-bottom spread per date
    with its NW t, and the rank correlation of bin number with bin mean (1 = monotone)."""
    df = pd.DataFrame({"s": score, "y": target}).dropna()
    rows = []
    for d, g in df.groupby(level=0):
        if len(g) < n_bins * 2 or g["s"].nunique() < n_bins:
            continue
        b = pd.qcut(g["s"].rank(method="first"), n_bins, labels=False) + 1
        rows.append(g["y"].groupby(b.to_numpy()).mean().rename(d))
    if not rows:
        return {"bins": {}, "spread": nw_mean([]), "monotonicity": None, "dates": 0}
    tab = pd.DataFrame(rows)
    means = tab.mean()
    spread = tab[n_bins] - tab[1]
    mono = float(pd.Series(means.index, dtype=float).corr(pd.Series(means.to_numpy()), method="spearman"))
    return {
        "bins": {int(k): float(v) for k, v in means.items()},
        "spread": nw_mean(spread, lag),
        "monotonicity": mono,
        "dates": len(tab),
    }


def permutation_test(
    score: pd.Series,
    target: pd.Series,
    stat=None,
    n: int = 100,
    seed: int = 0,
) -> dict:
    """Null distribution of ``stat(score, target)`` (default: mean rank IC) when scores are
    shuffled across names within each date, which keeps the cross-sectional distribution
    and the time structure of the target. One-sided p for "higher than chance"."""
    if n < 100:
        raise ValueError("use at least 100 permutations (about 1,000 for key confirmations)")
    stat = stat or (lambda s, y: float(rank_ic(s, y).mean()))
    df = pd.DataFrame({"s": score, "y": target}).dropna()
    observed = stat(df["s"], df["y"])
    rng = np.random.default_rng(seed)
    codes = df.index.get_level_values(0)
    groups = [np.flatnonzero(codes == d) for d in pd.unique(codes)]
    vals = df["s"].to_numpy().copy()
    null = np.empty(n)
    for i in range(n):
        perm = vals.copy()
        for idx in groups:
            perm[idx] = vals[rng.permutation(idx)]
        null[i] = stat(pd.Series(perm, index=df.index), df["y"])
    k = int((null >= observed).sum())
    return {
        "observed": observed,
        "p": (k + 1) / (n + 1),
        "n": n,
        "null_mean": float(null.mean()),
        "null_p95": float(np.quantile(null, 0.95)),
        "seed": seed,
    }


# ----------------------------------------------------------------------------- build vs buy


def build_vs_buy(strategy: pd.Series, alternatives: pd.DataFrame, lag: int | None = None) -> dict:
    """For each buyable alternative (an ETF's returns), the strategy's alpha on it, the
    correlation, and the strategy's mean return minus the alternative's. ``adds_value`` is
    True only when the alpha's NW t is at least 2 against every alternative."""
    out = {}
    for c in alternatives.columns:
        fa = factor_alpha(strategy, alternatives[[c]], lag)
        df = pd.concat([strategy, alternatives[c]], axis=1, join="inner").dropna()
        out[c] = {
            "alpha_ann": fa["alpha_ann"],
            "alpha_t": fa["alpha_t"],
            "beta": fa["betas"][c],
            "correlation": float(df.iloc[:, 0].corr(df.iloc[:, 1])),
            "mean_diff": nw_mean(df.iloc[:, 0] - df.iloc[:, 1], lag),
        }
    adds = all((v["alpha_t"] or 0) >= 2 for v in out.values()) if out else None
    return {"alternatives": out, "adds_value": adds}


# ----------------------------------------------------------------------------- benchmarks


def cs_rank(x: pd.Series) -> pd.Series:
    """Cross-sectional percentile rank per date, centred on 0 (range about -0.5..0.5)."""
    return x.groupby(level=0).rank(pct=True) - 0.5


def composite_vol_high(vol: pd.Series, high_52w: pd.Series) -> pd.Series:
    """Mandatory benchmark 1: mean of the ranks of low volatility and nearness to the
    52-week high (Stage 1 audit: composite IC 0.088 beat the gbm's 0.070)."""
    return (cs_rank(-vol) + cs_rank(high_52w)) / 2


def ridge_walkforward(
    features: pd.DataFrame, target: pd.Series, alpha: float = 1.0, embargo: int = 1, min_train: int = 12
) -> pd.Series:
    """Mandatory benchmark 2: ridge on cross-sectionally ranked features, refit at each date
    on all earlier dates, skipping ``embargo`` dates before the test date so overlapping
    targets do not leak. Returns out-of-sample scores."""
    X = features.apply(cs_rank)
    y = cs_rank(target)
    dates = pd.unique(X.index.get_level_values(0))
    out = []
    for i, d in enumerate(dates):
        train_dates = dates[: max(0, i - embargo)]
        if len(train_dates) < min_train:
            continue
        tr = pd.concat([X, y.rename("_y")], axis=1).loc[list(train_dates)].dropna()
        if len(tr) < X.shape[1] + 5:
            continue
        A = tr[X.columns].to_numpy(float)
        b = tr["_y"].to_numpy(float)
        w = np.linalg.solve(A.T @ A + alpha * np.eye(A.shape[1]), A.T @ b)
        te = X.loc[[d]].dropna()
        out.append(pd.Series(te.to_numpy(float) @ w, index=te.index))
    return pd.concat(out) if out else pd.Series(dtype=float)


# ----------------------------------------------------------------------------- spreads


def corwin_schultz(high: pd.DataFrame, low: pd.DataFrame) -> pd.DataFrame:
    """Corwin-Schultz (2012) two-day high-low spread estimate per symbol and day; negative
    estimates set to 0, as the paper suggests. Frames are sessions x symbols, raw prices."""
    hl = np.log(high / low) ** 2
    beta = hl + hl.shift(1)
    h2 = pd.concat([high, high.shift(1)]).groupby(level=0).max().reindex(high.index)
    l2 = pd.concat([low, low.shift(1)]).groupby(level=0).min().reindex(low.index)
    gamma = np.log(h2 / l2) ** 2
    k = 3 - 2 * math.sqrt(2)
    a = (np.sqrt(2 * beta) - np.sqrt(beta)) / k - np.sqrt(gamma / k)
    s = 2 * (np.exp(a) - 1) / (1 + np.exp(a))
    return s.clip(lower=0)


def abdi_ranaldo(
    close: pd.DataFrame, high: pd.DataFrame, low: pd.DataFrame, window: int = 21
) -> pd.DataFrame:
    """Abdi-Ranaldo (2017) close-high-low estimate over a rolling window (two-day version,
    averaged): s^2 = 4 E[(c_t - eta_t)(c_t - eta_{t+1})], eta = mid of log high and low."""
    c = np.log(close)
    eta = (np.log(high) + np.log(low)) / 2
    prod = (c - eta) * (c - eta.shift(-1))
    m = prod.rolling(window, min_periods=max(5, window // 2)).mean()
    return np.sqrt((4 * m).clip(lower=0))


# ----------------------------------------------------------------------------- multiple testing (A-2)


def _norm_ppf(p: float) -> float:
    """Inverse standard normal CDF (Acklam's rational approximation, |error| < 1.2e-9)."""
    if not 0 < p < 1:
        raise ValueError("p must be in (0, 1)")
    a = [
        -39.69683028665376,
        220.9460984245205,
        -275.9285104469687,
        138.357751867269,
        -30.66479806614716,
        2.506628277459239,
    ]
    b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572]
    c = [
        -0.007784894002430293,
        -0.3223964580411365,
        -2.400758277161838,
        -2.549732539343734,
        4.374664141464968,
        2.938163982698783,
    ]
    d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996, 3.754408661907416]
    lo, hi = 0.02425, 1 - 0.02425
    if p < lo:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1
        )
    if p > hi:
        return -_norm_ppf(1 - p)
    q = p - 0.5
    r = q * q
    return (
        (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5])
        * q
        / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    )


def one_sided_p(t: float | None) -> float | None:
    """P(Z >= t) for a t statistic oriented so that the pre-registered sign is positive."""
    return None if t is None or not np.isfinite(t) else _norm_sf(float(t))


def holm(pvals: dict) -> dict:
    """Holm-adjusted p-values (family-wise error control); None entries are skipped."""
    items = sorted(((k, p) for k, p in pvals.items() if p is not None), key=lambda kv: kv[1])
    m, out, running = len(items), {}, 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return {k: out.get(k) for k in pvals}


def benjamini_hochberg(pvals: dict) -> dict:
    """BH q-values (false discovery rate); None entries are skipped."""
    items = sorted(((k, p) for k, p in pvals.items() if p is not None), key=lambda kv: kv[1])
    m, out, running = len(items), {}, 1.0
    for i in range(m - 1, -1, -1):
        k, p = items[i]
        running = min(running, p * m / (i + 1))
        out[k] = min(1.0, running)
    return {k: out.get(k) for k in pvals}


def deflated_sharpe(returns: pd.Series | np.ndarray, trial_sharpes: list[float]) -> dict | None:
    """Bailey and Lopez de Prado (2014): the probability that the true per-period Sharpe ratio
    of ``returns`` exceeds the best one expected from ``len(trial_sharpes)`` unskilled trials
    (per-period Sharpe ratios of all trials in the family, this one included)."""
    r = pd.Series(returns).dropna().to_numpy(float)
    srs = [s for s in trial_sharpes if s is not None and np.isfinite(s)]
    n_obs, n_trials = len(r), len(srs)
    if n_obs < 10 or n_trials < 2 or r.std(ddof=1) == 0:
        return None
    sr = r.mean() / r.std(ddof=1)
    g = 0.5772156649
    var_sr = float(np.var(srs, ddof=1))
    sr0 = math.sqrt(var_sr) * (
        (1 - g) * _norm_ppf(1 - 1 / n_trials) + g * _norm_ppf(1 - 1 / (n_trials * math.e))
    )
    z = (r - r.mean()) / r.std(ddof=0)
    skew, kurt = float((z**3).mean()), float((z**4).mean())
    denom = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    if denom <= 0:
        return None
    stat = (sr - sr0) * math.sqrt(n_obs - 1) / math.sqrt(denom)
    return {
        "sharpe_per_period": float(sr),
        "expected_max_null": float(sr0),
        "dsr": float(1 - _norm_sf(stat)),
        "trials": n_trials,
    }


def complete_months(monthly: pd.Series, data_end: pd.Timestamp | str, calendar: str = "XNYS") -> dict:
    """Keep only calendar months whose last exchange session is on or before ``data_end``.

    ``monthly`` is indexed by month end (``resample('ME')`` labels). ``resample`` keeps a partial
    final month; Stage 2 rule 1 (runbook) drops it and reports the count. Returns the kept series
    and the dropped labels.
    """
    from pts.data.checks import expected_sessions

    if monthly.empty:
        return {"series": monthly, "dropped": []}
    idx = pd.DatetimeIndex(monthly.index)
    end = pd.Timestamp(data_end)
    s = expected_sessions(idx.min() - pd.offsets.MonthBegin(1), idx.max() + pd.Timedelta(days=7), calendar)
    s = pd.Series(s, index=s)
    last = s.groupby(s.index.to_period("M")).max()
    keep = [last.get(m.to_period("M"), pd.NaT) <= end for m in idx]
    kept = monthly[keep]
    dropped = [str(m.date()) for m, k in zip(idx, keep, strict=True) if not k]
    return {"series": kept, "dropped": dropped}
