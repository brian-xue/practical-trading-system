"""Residual reversal features (plan rev 4, Track E; Avellaneda and Lee 2010, PCA version).

On each session, using only returns up to and including that session's close:

1. factors: the first ``k`` eigenportfolios of the correlation matrix of the last
   ``pca_window`` daily returns (stocks with a full window only). Eigenportfolio j holds
   v_j,i / sigma_i in stock i, so its return is sum_i v_j,i R_i / sigma_i.
2. residuals: each stock's last ``ou_window`` returns regressed on those factor returns (with an
   intercept); the residuals are the idiosyncratic returns.
3. s-score: the cumulative residual X is fitted as an AR(1), X_n+1 = a + b X_n + e. With
   kappa = -ln(b) * 252, m = a / (1 - b) and sigma_eq = sqrt(var(e) / (1 - b^2)), the s-score is
   -(m - mean m) / sigma_eq (the residual sums to zero over the window, so X at its end is 0;
   m is centred across the stocks scored that day). Only stocks with 0 < b < 1 and
   kappa > 252 / (ou_window / 2) get a score: their mean-reversion time is under half the window.

Parameters are the paper's (15 factors, 252-day correlation window, 60-day window, the
half-window speed filter), not tuned. Residual returns over 1, 5 and 21 days are the sums of
the last 1, 5 and 21 residuals of the same regression.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

PCA_WINDOW = 252
OU_WINDOW = 60
N_FACTORS = 15
PERIODS = 252


def pca_factor_returns(window: np.ndarray, k: int = N_FACTORS) -> tuple[np.ndarray, np.ndarray]:
    """(factor returns over the window, portfolio weights per stock) from a T x N return block
    with no missing values. Weights are v / sigma for the top-k eigenvectors."""
    sd = window.std(axis=0, ddof=1)
    sd[sd == 0] = np.nan
    z = (window - window.mean(axis=0)) / sd
    ok = np.isfinite(sd)
    corr = np.corrcoef(z[:, ok], rowvar=False)
    vals, vecs = np.linalg.eigh(corr)
    top = vecs[:, np.argsort(vals)[::-1][: min(k, ok.sum())]]
    w = np.zeros((window.shape[1], top.shape[1]))
    w[ok] = top / sd[ok, None]
    return window @ w, w


def scores_on_day(
    returns: pd.DataFrame,
    pos: int,
    eligible: pd.Series | None = None,
    *,
    k: int = N_FACTORS,
    pca_window: int = PCA_WINDOW,
    ou_window: int = OU_WINDOW,
) -> pd.DataFrame:
    """Scores for the session at row ``pos`` of ``returns`` (sessions x stocks). A stock is
    scored if it is eligible that day and has ``ou_window`` returns ending that day; the
    factors use the stocks with a full ``pca_window``."""
    cols = returns.columns
    out = pd.DataFrame(
        np.nan, index=cols, columns=["s", "kappa", "m", "sigma_eq", "res_1", "res_5", "res_21"]
    )
    if pos + 1 < pca_window:
        return out
    block = returns.iloc[pos + 1 - pca_window : pos + 1].to_numpy(dtype=float)
    full = np.isfinite(block).all(axis=0)
    if full.sum() <= k + 1:
        return out
    _, w = pca_factor_returns(block[:, full], k)
    recent = block[-ou_window:]
    # factor returns over the OU window from the stocks with a full PCA window
    f = recent[:, full] @ w
    x = np.column_stack([np.ones(ou_window), f])
    have = np.isfinite(recent).all(axis=0)
    if eligible is not None:
        have &= eligible.reindex(cols).fillna(False).to_numpy(dtype=bool)
    if not have.any():
        return out
    y = recent[:, have]
    coef, *_ = np.linalg.lstsq(x, y, rcond=None)
    resid = y - x @ coef
    cum = np.cumsum(resid, axis=0)
    # AR(1) of X_{n+1} on X_n, one regression per stock
    x0, x1 = cum[:-1], cum[1:]
    mx0, mx1 = x0.mean(axis=0), x1.mean(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):  # flat series: NaN, scored as missing
        b = ((x0 - mx0) * (x1 - mx1)).sum(axis=0) / ((x0 - mx0) ** 2).sum(axis=0)
    a = mx1 - b * mx0
    e = x1 - (a + b * x0)
    var_e = e.var(axis=0, ddof=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        kappa = -np.log(b) * PERIODS
        m = a / (1 - b)
        sigma_eq = np.sqrt(var_e / (1 - b**2))
    valid = (b > 0) & (b < 1) & (kappa > PERIODS / (ou_window / 2)) & np.isfinite(sigma_eq) & (sigma_eq > 0)
    idx = np.flatnonzero(have)
    out.iloc[idx, out.columns.get_loc("kappa")] = kappa
    out.iloc[idx, out.columns.get_loc("m")] = m
    out.iloc[idx, out.columns.get_loc("sigma_eq")] = sigma_eq
    for n in (1, 5, 21):
        out.iloc[idx, out.columns.get_loc(f"res_{n}")] = resid[-n:].sum(axis=0)
    if valid.any():
        mc = m[valid] - m[valid].mean()
        out.iloc[idx[valid], out.columns.get_loc("s")] = -mc / sigma_eq[valid]
    return out


def s_scores(
    returns: pd.DataFrame, eligible: pd.DataFrame | None, dates: pd.DatetimeIndex, **kw
) -> pd.DataFrame:
    """s-scores (sessions in ``dates`` x stocks), NaN where a stock is not scored."""
    pos = pd.Series(np.arange(len(returns.index)), index=returns.index)
    rows = {}
    for d in dates:
        el = eligible.loc[d] if eligible is not None else None
        rows[d] = scores_on_day(returns, int(pos[d]), el, **kw)["s"]
    return pd.DataFrame(rows).T.reindex(columns=returns.columns)


def avellaneda_lee_positions(
    s: pd.DataFrame,
    *,
    open_long: float = -1.25,
    open_short: float = 1.25,
    close_long: float = -0.50,
    close_short: float = 0.75,
) -> pd.DataFrame:
    """+1 long, -1 short, 0 flat for each session and stock, from the paper's thresholds. A
    position is closed when its stock has no score that day (not eligible or not
    mean-reverting fast enough)."""
    state = np.zeros(s.shape[1])
    out = np.zeros(s.shape)
    vals = s.to_numpy(dtype=float)
    for t in range(len(vals)):
        v = vals[t]
        scored = np.isfinite(v)
        new = state.copy()
        new[~scored] = 0
        long_, short_, flat = state > 0, state < 0, state == 0
        new[scored & long_ & (v > close_long)] = 0
        new[scored & short_ & (v < close_short)] = 0
        new[scored & flat & (v < open_long)] = 1
        new[scored & flat & (v > open_short)] = -1
        state = new
        out[t] = state
    return pd.DataFrame(out, index=s.index, columns=s.columns)


# ----------------------------------------------------------------------------- E-2 features

# feature name in the monthly models -> column of scores_on_day
DECISION_FEATURES = {"res_s": "s", "res_1d": "res_1", "res_5d": "res_5", "res_21d": "res_21"}
_CACHE: dict = {}


def decision_features(
    close_raw: pd.DataFrame, eligible: pd.DataFrame, dates: pd.DatetimeIndex
) -> dict[str, pd.DataFrame]:
    """E-2: residual features on the decision dates only (dates x stocks, NaN where not scored).

    Daily returns are ``close_raw`` changes (real bars only, as in the E-RR pilot). On each
    date the factors and residuals use the stocks eligible that day, so a stock's features
    depend only on prices up to that close. The paper's parameters (module constants) are
    used unchanged. Results are cached by content, since every E-2 variant uses one panel."""
    dates = pd.DatetimeIndex(dates)
    elig = eligible.reindex(index=close_raw.index, columns=close_raw.columns).fillna(False).astype(bool)
    key = (
        tuple(close_raw.columns),
        close_raw.index[0],
        close_raw.index[-1],
        len(close_raw.index),
        float(np.nansum(close_raw.to_numpy(dtype=float))),
        int(elig.to_numpy().sum()),
        tuple(dates),
    )
    if key in _CACHE:
        return _CACHE[key]
    ret = close_raw.pct_change(fill_method=None)
    pos = pd.Series(np.arange(len(ret.index)), index=ret.index)
    out = {f: {} for f in DECISION_FEATURES}
    for d in dates:
        if d not in pos.index:
            continue
        cols = elig.columns[elig.loc[d].to_numpy()]
        if len(cols) <= N_FACTORS + 1:
            continue
        sc = scores_on_day(ret[cols], int(pos[d]))
        for f, c in DECISION_FEATURES.items():
            out[f][d] = sc[c]
    res = {f: pd.DataFrame(v).T.reindex(index=dates, columns=close_raw.columns) for f, v in out.items()}
    _CACHE.clear()
    _CACHE[key] = res
    return res
