"""B-1a / B-1b statistics: partial rank IC, volatility targets, fixed-effect regression with
dependence-robust errors, block bootstrap, forecast comparison, decision rules and power.

Pre-registration drafts: docs/prereg/B1A_DISCLOSURE_SIMILARITY_DRAFT.md and
docs/prereg/B1B_NEW_RISK_FACTORS_DRAFT.md (revision 2). The functions are pure; the script
scripts/b1_run.py decides which data reach them.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from pts.evaluate import _norm_ppf, _norm_sf, holm
from pts.forecast.evaluate import newey_west_var

VAR_FLOOR = 1e-8  # floor on a daily variance before taking logs (a 0.01% daily move)
HAR_LAGS = (1, 5, 22)

# ----------------------------------------------------------------------------- basic tests


def t_sf(t: float, df: int | None) -> float:
    """Upper tail of Student t with ``df`` degrees of freedom (normal when df is None). The time
    dimension is short (about 60 months for B-1a, fewer 10-K origin months for B-1b), so the
    tests use t(G - 1) where G is the number of time clusters."""
    if t is None or not np.isfinite(t):
        return float("nan")
    if df is None:
        return _norm_sf(t)
    from scipy.stats import t as student_t

    return float(student_t.sf(t, df))


def t_ppf(q: float, df: int | None) -> float:
    if df is None:
        return _norm_ppf(q)
    from scipy.stats import t as student_t

    return float(student_t.ppf(q, df))


def nw_test(x, lag: int) -> dict:
    """Mean, Newey-West SE (Bartlett, ``lag``), t and one-sided p for mean > 0 against t(n - 1)."""
    a = pd.Series(x).dropna().to_numpy(float)
    n = len(a)
    if n < 3:
        return {"n": n, "mean": None, "se": None, "t": None, "p": None, "lag": lag}
    var = newey_west_var(a, min(lag, n - 2))
    se = math.sqrt(var) if var > 0 else float("nan")
    m = float(a.mean())
    t = m / se if se and se > 0 else float("nan")
    return {"n": n, "mean": m, "se": se, "t": t, "p": t_sf(t, n - 1), "df": n - 1, "lag": lag}


def tost_from(est: float, se: float, margin: float, df: int | None = None) -> dict:
    """Equivalence H0: |effect| >= margin, t(df) reference (normal when df is None)."""
    p = max(t_sf((est + margin) / se, df), t_sf((margin - est) / se, df))
    return {"margin": margin, "p": p, "df": df, "equivalent": bool(p < 0.05)}


def _finite_pos(x) -> bool:
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x) and x > 0


def tost_robust(est: float | None, ses: dict[str, float | None], margin: float, df: int | None) -> dict:
    """Dependence-robust equivalence (draft rev 3.1): TOST with the largest of the listed standard
    errors (time-series, bootstrap, issuer-aware). Equivalence is never shown when the estimate or
    any listed standard error is missing, so an understated time-series SE alone cannot produce
    stop_equivalent; the outcome is then stop_insufficient."""
    if est is None or not math.isfinite(est) or not ses or not all(_finite_pos(v) for v in ses.values()):
        return {
            "margin": margin,
            "p": None,
            "df": df,
            "ses": ses,
            "se_used": None,
            "equivalent": False,
            "reason": "an estimate or standard error is missing",
        }
    src = max(ses, key=lambda k: ses[k])
    out = tost_from(est, ses[src], margin, df)
    return {**out, "ses": ses, "se_used": ses[src], "se_source": src}


def _blocks(n: int, block: int) -> list[np.ndarray]:
    return [np.arange(i, min(i + block, n)) for i in range(0, n, block)]


def block_bootstrap_mean_p(x, block: int, draws: int, seed: int) -> dict:
    """One-sided p for mean > 0 from a moving-block bootstrap of a time series, centred at the
    sample mean (p = share of draws with mean* - mean >= mean)."""
    a = pd.Series(x).dropna().to_numpy(float)
    n = len(a)
    rng = np.random.default_rng(seed)
    m = a.mean()
    starts = np.arange(0, n - block + 1)
    k = math.ceil(n / block)
    idx = (rng.choice(starts, size=(draws, k))[:, :, None] + np.arange(block)[None, None, :]).reshape(
        draws, -1
    )[:, :n]
    means = a[idx].mean(axis=1)
    return {
        "draws": draws,
        "block": block,
        "seed": seed,
        "p": float(np.mean(means - m >= m)),
        "se": float(means.std(ddof=1)) if draws > 1 else None,
    }


# ----------------------------------------------------------------------------- B-1a


def control_matrix(g: pd.DataFrame, price_cols: list[str], fund_cols: list[str]) -> np.ndarray:
    """Price-feature ranks as given; fundamental ranks with missing values set to 0 (the
    cross-sectional median of a [-0.5, 0.5] rank) and one indicator for any missing."""
    P = g[price_cols].to_numpy(float) if price_cols else np.empty((len(g), 0))
    if not fund_cols:
        return P
    F = g[fund_cols].to_numpy(float)
    miss = np.isnan(F).any(axis=1).astype(float)
    F = np.nan_to_num(F, nan=0.0)
    cols = [P, F]
    if miss.any() and not miss.all():
        cols.append(miss[:, None])
    return np.column_stack(cols)


def _resid(y: np.ndarray, X: np.ndarray) -> np.ndarray:
    X1 = np.column_stack([np.ones(len(y)), X])
    b, *_ = np.linalg.lstsq(X1, y, rcond=None)
    return y - X1 @ b


def one_row_per_issuer(df: pd.DataFrame, liquidity: str = "dollar_vol_63") -> tuple[pd.DataFrame, int]:
    """Keep one row per (date, cik): an issuer with several listed share classes (GOOG and GOOGL)
    shares one filing, so each share class would otherwise count as a separate observation.
    The kept row is the most liquid class at formation (highest ``liquidity``), ties and missing
    values broken by symbol. Returns the frame in its original order and the number dropped."""
    if df.empty or "cik" not in df or not df.duplicated(["date", "cik"]).any():
        return df, 0
    keys = ["date", "cik"]
    work = df.assign(_pos=np.arange(len(df)))
    sort_cols, asc = keys[:], [True, True]
    if liquidity in work:
        work["_liq"] = pd.to_numeric(work[liquidity], errors="coerce").fillna(-np.inf)
        sort_cols.append("_liq")
        asc.append(False)
    if "symbol" in work:
        sort_cols.append("symbol")
        asc.append(True)
    sort_cols.append("_pos")
    asc.append(True)
    kept = work.sort_values(sort_cols, ascending=asc, kind="mergesort").drop_duplicates(keys, keep="first")
    kept = kept.sort_values("_pos").drop(columns=[c for c in ("_pos", "_liq") if c in kept])
    return kept, len(df) - len(kept)


def partial_ic(
    df: pd.DataFrame, signal: str, label: str, price_cols: list[str], fund_cols: list[str], min_n: int = 30
) -> pd.Series:
    """Per date: Spearman correlation between the signal's residual on the controls and the
    label. Dates with fewer than ``min_n`` names with a signal and a label are skipped."""
    out = {}
    for d, g in df.dropna(subset=[signal, label]).groupby("date"):
        g = g.dropna(subset=price_cols)
        if len(g) < min_n:
            continue
        r = _resid(g[signal].to_numpy(float), control_matrix(g, price_cols, fund_cols))
        out[d] = pd.Series(r).corr(pd.Series(g[label].to_numpy(float)), method="spearman")
    return pd.Series(out, dtype=float).sort_index()


def monthly_ic_twoway(
    df: pd.DataFrame, signal: str, label: str, price_cols: list[str], fund_cols: list[str], min_n: int = 30
) -> dict:
    """Issuer-aware inference on the primary estimand itself (draft rev 3.1).

    The equal-weighted mean of monthly partial Spearman ICs is a weighted mean of firm-month
    products: with ranks standardised within the month (population sd), IC_t = mean_i zs_it zl_it,
    so mean IC = sum_it w_it zs_it zl_it with w_it = 1 / (T N_t). Its variance is estimated with
    two-way clustering by issuer and by month (Cameron, Gelbach and Miller 2011), treating the
    within-month ranks as fixed. The month part is the usual iid time-series variance of the
    monthly ICs; the issuer part captures persistent issuer effects that a time-series SE cannot
    see. Same rows, controls and minimum names as ``partial_ic``; the mean equals its mean."""
    parts = []
    for d, g in df.dropna(subset=[signal, label]).groupby("date"):
        g = g.dropna(subset=price_cols)
        if len(g) < min_n:
            continue
        r = _resid(g[signal].to_numpy(float), control_matrix(g, price_cols, fund_cols))
        zs = pd.Series(r).rank().to_numpy(float)
        zl = pd.Series(g[label].to_numpy(float)).rank().to_numpy(float)
        if zs.std() <= 0 or zl.std() <= 0:
            continue
        zs = (zs - zs.mean()) / zs.std()
        zl = (zl - zl.mean()) / zl.std()
        parts.append(pd.DataFrame({"date": d, "cik": g["cik"].to_numpy(), "prod": zs * zl, "n": len(g)}))
    if len(parts) < 3:
        return {"months": len(parts), "mean": None, "se_twoway": None, "t": None, "p": None}
    x = pd.concat(parts, ignore_index=True)
    T = x["date"].nunique()
    x["w"] = 1.0 / (T * x["n"])
    theta = float((x["w"] * x["prod"]).sum())
    x["c"] = x["w"] * (x["prod"] - theta)

    def v(groups: str) -> tuple[float, int]:
        s = x.groupby(groups)["c"].sum().to_numpy()
        G = len(s)
        return float((s**2).sum() * G / max(G - 1, 1)), G

    vi, gi = v("cik")
    vt, gt = v("date")
    vh = float((x["c"] ** 2).sum())
    v2 = max(vi + vt - vh, 0.0)
    se = math.sqrt(v2) if v2 > 0 else float("nan")
    dof = min(gi, gt) - 1
    t = theta / se if se and se > 0 else float("nan")
    return {
        "months": T,
        "issuers": gi,
        "mean": theta,
        "se_issuer": math.sqrt(vi),
        "se_month": math.sqrt(vt),
        "se_twoway": se,
        "t": t,
        "df": dof,
        "p": t_sf(t, dof),
    }


def tilt_economics(
    df: pd.DataFrame, signal: str, fwd: str, half_spread: float, top: float = 0.2
) -> pd.DataFrame:
    """Monthly top-fifth (by signal) equal-weight portfolio against all names with a signal at
    equal weight. Cost: half-spread on each side of the change in the active weights."""
    rows, prev = {}, None
    for d, g in df.dropna(subset=[signal, fwd]).groupby("date"):
        if len(g) < 30:
            continue
        cut = g[signal].quantile(1 - top)
        w_top = (g[signal] >= cut).astype(float)
        w_top /= w_top.sum()
        w_all = pd.Series(1.0 / len(g), index=g.index)
        active = pd.Series((w_top - w_all).to_numpy(), index=g["cik"].to_numpy())
        turn = (
            float(active.abs().sum()) if prev is None else float(active.sub(prev, fill_value=0).abs().sum())
        )
        gross = float(((w_top - w_all) * g[fwd]).sum())
        rows[d] = {
            "gross": gross,
            "turnover": turn,
            "cost": turn * half_spread,
            "net": gross - turn * half_spread,
        }
        prev = active
    return pd.DataFrame(rows).T.sort_index()


# ----------------------------------------------------------------------------- B-1b targets


def vol_targets(
    returns: pd.DataFrame, events: pd.DataFrame, horizon: int, last_session, read_outcomes: bool = True
) -> pd.DataFrame:
    """HAR inputs through each event's origin and the realised variance over the next
    ``horizon`` sessions. ``returns``: daily total returns, sessions x cik.

    Ex-ante eligibility (known at the origin): the origin is a session, all 22 HAR input returns
    exist, and the target window ends on or before ``last_session`` (the last session of the
    discovery window, from the trading calendar). Outcome accounting: the target is the mean
    squared return over the observed returns in the window if at least ``horizon // 3`` exist;
    otherwise the outcome is missing and counted, never imputed. With ``read_outcomes=False``
    (the inputs check) nothing after an event's origin is read."""
    sess = pd.DatetimeIndex(returns.index)
    last = pd.Timestamp(last_session)
    R = returns.to_numpy(float)
    col = {c: i for i, c in enumerate(returns.columns)}
    rows = []
    for e in events.itertuples(index=False):
        rec = {"accession": e.accession, "eligible": False, "reason": None}
        p = sess.searchsorted(pd.Timestamp(e.origin))
        if p >= len(sess) or sess[p] != pd.Timestamp(e.origin):
            rec["reason"] = "origin_not_a_session"
        elif e.cik not in col:
            rec["reason"] = "no_price_series"
        elif p < max(HAR_LAGS) - 1:
            rec["reason"] = "har_history_short"
        elif p + horizon >= len(sess) or sess[p + horizon] > last:
            rec["reason"] = "window_past_discovery_end"
        else:
            r = R[:, col[e.cik]]
            hist = r[p - max(HAR_LAGS) + 1 : p + 1]
            if np.isnan(hist).any():
                rec["reason"] = "har_inputs_missing"
            else:
                rec["eligible"] = True
                for k in HAR_LAGS:
                    rec[f"lrv{k}"] = math.log(max(float(np.mean(hist[-k:] ** 2)), VAR_FLOOR))
                rec["window_end"] = sess[p + horizon]
                if not read_outcomes:
                    rows.append(rec)
                    continue
                fut = r[p + 1 : p + 1 + horizon]
                obs = fut[~np.isnan(fut)]
                rec["n_obs"] = len(obs)
                if len(obs) >= horizon // 3:
                    rv = max(float(np.mean(obs**2)), VAR_FLOOR)
                    rec["rv"] = rv
                    rec["y"] = math.log(rv)
                else:
                    rec["reason"] = "outcome_missing"
        rows.append(rec)
    if not rows:  # no events (e.g. a --limit corpus): nothing to merge
        return events.assign(eligible=pd.Series(dtype=bool), reason=pd.Series(dtype=object))
    out = events.merge(pd.DataFrame(rows), on="accession", how="left")
    if out["eligible"].any():
        assert out.loc[out["eligible"], "window_end"].max() <= last, "target window past the discovery end"
    return out


# ----------------------------------------------------------------------------- B-1b regression


def _within(df: pd.DataFrame, cols: list[str], fe: str) -> pd.DataFrame:
    return df[cols] - df.groupby(fe)[cols].transform("mean")


def fe_ols(df: pd.DataFrame, y: str, xcols: list[str], fe: str) -> dict:
    """OLS of y on xcols after removing ``fe`` group means (within estimator)."""
    d = _within(df, [y, *xcols], fe)
    X, Y = d[xcols].to_numpy(float), d[y].to_numpy(float)
    XtX_inv = np.linalg.pinv(X.T @ X)
    b = XtX_inv @ X.T @ Y
    return {"beta": b, "resid": Y - X @ b, "X": X, "XtX_inv": XtX_inv}


def dk_se(X: np.ndarray, u: np.ndarray, time: np.ndarray, lag: int, XtX_inv: np.ndarray) -> np.ndarray:
    """Driscoll-Kraay: scores summed within each time period, Newey-West across periods."""
    periods = np.unique(time)
    S = np.vstack([(X[time == t] * u[time == t, None]).sum(axis=0) for t in periods])
    T = len(periods)
    V = S.T @ S
    for k in range(1, min(lag, T - 1) + 1):
        w = 1 - k / (lag + 1)
        G = S[k:].T @ S[:-k]
        V += w * (G + G.T)
    return np.sqrt(np.diag(XtX_inv @ V @ XtX_inv))


def event_mean_test(diff, period, lag: int) -> dict:
    """Event-weighted mean of a per-event loss differential, with a Driscoll-Kraay SE over the
    periods (months) and a t(G - 1) one-sided p for mean > 0. Weighting every event equally keeps
    a month with two forecasts from counting as much as a month with two hundred."""
    d = np.asarray(diff, float)
    t_ = np.asarray(period).astype(str)
    ok = np.isfinite(d)
    d, t_ = d[ok], t_[ok]
    n, G = len(d), len(np.unique(t_))
    if n < 3 or G < 3:
        return {"n": n, "months": G, "mean": None, "se": None, "t": None, "p": None, "lag": lag}
    m = float(d.mean())
    X = np.ones((n, 1))
    se = float(dk_se(X, d - m, t_, lag, np.array([[1.0 / n]]))[0])
    t = m / se if se > 0 else float("nan")
    return {"n": n, "months": G, "mean": m, "se": se, "t": t, "p": t_sf(t, G - 1), "df": G - 1, "lag": lag}


def cluster_se(X: np.ndarray, u: np.ndarray, groups: np.ndarray, XtX_inv: np.ndarray) -> np.ndarray:
    V = np.zeros((X.shape[1], X.shape[1]))
    for g in np.unique(groups):
        s = (X[groups == g] * u[groups == g, None]).sum(axis=0)
        V += np.outer(s, s)
    G = len(np.unique(groups))
    V *= G / max(G - 1, 1)
    return np.sqrt(np.diag(XtX_inv @ V @ XtX_inv))


def twoway_se(X, u, g1, g2, XtX_inv) -> np.ndarray:
    inter = np.array([f"{a}|{b}" for a, b in zip(g1, g2, strict=True)])
    v = (
        cluster_se(X, u, g1, XtX_inv) ** 2
        + cluster_se(X, u, g2, XtX_inv) ** 2
        - cluster_se(X, u, inter, XtX_inv) ** 2
    )
    return np.sqrt(np.clip(v, 0, None))


B1B_X = ["lrv1", "lrv5", "lrv22", "x"]


def b1b_regression(ev: pd.DataFrame, lag: int) -> dict:
    """Primary B-1b model: y on HAR inputs and the rank, origin-month fixed effects; the rank's
    coefficient with Driscoll-Kraay (primary), issuer-cluster and issuer x quarter two-way SEs."""
    d = ev.dropna(subset=["y", *B1B_X]).copy()
    d["month"] = pd.to_datetime(d["origin"]).dt.to_period("M").astype(str)
    d["quarter"] = pd.to_datetime(d["origin"]).dt.to_period("Q").astype(str)
    f = fe_ols(d, "y", B1B_X, "month")
    j = B1B_X.index("x")
    b = float(f["beta"][j])
    se_dk = float(dk_se(f["X"], f["resid"], d["month"].to_numpy(), lag, f["XtX_inv"])[j])
    se_is = float(cluster_se(f["X"], f["resid"], d["cik"].to_numpy(), f["XtX_inv"])[j])
    se_2w = float(
        twoway_se(f["X"], f["resid"], d["cik"].to_numpy(), d["quarter"].to_numpy(), f["XtX_inv"])[j]
    )
    t = b / se_dk if se_dk > 0 else float("nan")
    df = int(d["month"].nunique()) - 1
    crit = t_ppf(0.95, df)
    return {
        "n": len(d),
        "months": df + 1,
        "df": df,
        "issuers": int(d["cik"].nunique()),
        "beta_x": b,
        "har_betas": dict(zip(B1B_X[:3], map(float, f["beta"][:3]), strict=True)),
        "se_dk": se_dk,
        "t": t,
        "p": t_sf(t, df),
        "ci90": [b - crit * se_dk, b + crit * se_dk],
        "se_issuer": se_is,
        "t_issuer": b / se_is if se_is > 0 else None,
        "se_twoway": se_2w,
        "t_twoway": b / se_2w if se_2w > 0 else None,
        "resid_sd": float(np.std(f["resid"])),
        "lag": lag,
    }


def b1b_bootstrap(ev: pd.DataFrame, block_months: int, draws: int, seed: int) -> dict:
    """Moving-block bootstrap over origin months (blocks of consecutive calendar months, empty
    months included), refitting the within estimator; one-sided p for beta_x > 0, centred."""
    d = ev.dropna(subset=["y", *B1B_X]).copy()
    d["month"] = pd.to_datetime(d["origin"]).dt.to_period("M")
    w = _within(d.assign(month=d["month"].astype(str)), ["y", *B1B_X], "month")
    months = pd.period_range(d["month"].min(), d["month"].max(), freq="M")
    k = len(B1B_X)
    XX = np.zeros((len(months), k, k))
    XY = np.zeros((len(months), k))
    pos = {m: i for i, m in enumerate(months)}
    for m, idx in d.groupby("month").groups.items():
        X, Y = w.loc[idx, B1B_X].to_numpy(float), w.loc[idx, "y"].to_numpy(float)
        XX[pos[m]] = X.T @ X
        XY[pos[m]] = X.T @ Y
    j = B1B_X.index("x")
    b_hat = np.linalg.pinv(XX.sum(0)) @ XY.sum(0)
    rng = np.random.default_rng(seed)
    n = len(months)
    starts = np.arange(0, n - block_months + 1)
    nb = math.ceil(n / block_months)
    stats = np.empty(draws)
    for i in range(draws):
        idx = (rng.choice(starts, nb)[:, None] + np.arange(block_months)).ravel()[:n]
        stats[i] = (np.linalg.pinv(XX[idx].sum(0)) @ XY[idx].sum(0))[j]
    return {
        "draws": draws,
        "block_months": block_months,
        "seed": seed,
        "p": float(np.mean(stats - b_hat[j] >= b_hat[j])),
        "se": float(stats.std(ddof=1)) if draws > 1 else None,
    }


def yearly_slopes(ev: pd.DataFrame, months: tuple[int, ...] = (2, 3, 4)) -> dict:
    """Non-overlapping sensitivity: one cross-sectional regression per year on the main filing
    season only (origins in February to April), whose target windows do not overlap other
    years' windows; mean and SE over the yearly slopes."""
    d = ev.dropna(subset=["y", *B1B_X])
    d = d[pd.to_datetime(d["origin"]).dt.month.isin(months)]
    out = {}
    for y, g in d.groupby(pd.to_datetime(d["origin"]).dt.year):
        if len(g) < 30:
            continue
        X = np.column_stack([np.ones(len(g)), g[B1B_X].to_numpy(float)])
        b, *_ = np.linalg.lstsq(X, g["y"].to_numpy(float), rcond=None)
        out[int(y)] = float(b[-1])
    s = pd.Series(out)
    res = {"by_year": out, "years": len(s), "positive_years": int((s > 0).sum())}
    if len(s) >= 2:
        se = float(s.std(ddof=1) / math.sqrt(len(s)))
        res.update(mean=float(s.mean()), se=se, t=float(s.mean() / se) if se > 0 else None)
    return res


def monthly_slopes(ev: pd.DataFrame, lag: int, min_n: int = 30) -> dict:
    """The draft-1 test, kept as a sensitivity: per-month cross-sectional slope of y on the rank
    with the HAR inputs, months with at least ``min_n`` filings, Newey-West mean."""
    d = ev.dropna(subset=["y", *B1B_X])
    s = {}
    for m, g in d.groupby(pd.to_datetime(d["origin"]).dt.to_period("M")):
        if len(g) >= min_n:
            X = np.column_stack([np.ones(len(g)), g[B1B_X].to_numpy(float)])
            b, *_ = np.linalg.lstsq(X, g["y"].to_numpy(float), rcond=None)
            s[str(m)] = float(b[-1])
    return {"months_used": len(s), **nw_test(pd.Series(s), lag)}


# ----------------------------------------------------------------------------- B-1b forecasts


def matured_mask(window_end: pd.Series, origin) -> pd.Series:
    """Training rows whose target window ended strictly before the forecast origin."""
    return pd.to_datetime(window_end) < pd.Timestamp(origin)


def forecast_comparison(ev: pd.DataFrame, min_train: int, lag: int) -> dict:
    """Fixed baseline (HAR) against augmented (HAR + rank), both refitted at the start of each
    origin month by OLS on the same training rows: events whose target window ended before the
    month's first origin. Both forecast the same events. Losses on log variance (squared and
    absolute error) and QLIKE on variance, the variance forecast being exp(prediction + s^2/2)
    with s^2 the training residual variance. The inferential secondary is the squared-error
    differential (the OOS R^2 against HAR), event-weighted with month-clustered errors; the
    absolute-error and QLIKE differentials are pre-specified diagnostics."""
    d = ev.dropna(subset=["y", *B1B_X]).copy().sort_values("origin")
    d["month"] = pd.to_datetime(d["origin"]).dt.to_period("M")
    base_cols, aug_cols = B1B_X[:3], B1B_X
    preds = []
    for _m, g in d.groupby("month"):
        first = pd.to_datetime(g["origin"]).min()
        tr = d[matured_mask(d["window_end"], first)]
        assert (pd.to_datetime(tr["window_end"]) < first).all()
        if len(tr) < min_train:
            continue
        out = g[["accession", "cik", "origin", "y", "rv"]].copy()
        for name, cols in (("base", base_cols), ("aug", aug_cols)):
            X = np.column_stack([np.ones(len(tr)), tr[cols].to_numpy(float)])
            b, *_ = np.linalg.lstsq(X, tr["y"].to_numpy(float), rcond=None)
            s2 = float(np.var(tr["y"].to_numpy(float) - X @ b))
            p = np.column_stack([np.ones(len(g)), g[cols].to_numpy(float)]) @ b
            out[f"pred_{name}"] = p
            out[f"var_{name}"] = np.exp(p + s2 / 2)
        out["train_n"] = len(tr)
        preds.append(out)
    if not preds:
        return {"n": 0}
    P = pd.concat(preds)
    P["month"] = pd.to_datetime(P["origin"]).dt.to_period("M")
    res = {"n": len(P), "months": int(P["month"].nunique()), "first_forecast": str(P["origin"].min().date())}
    for name in ("base", "aug"):
        e = P["y"] - P[f"pred_{name}"]
        ratio = P["rv"] / P[f"var_{name}"]
        P[f"se_{name}"], P[f"ae_{name}"], P[f"ql_{name}"] = e**2, e.abs(), ratio - np.log(ratio) - 1
        X = np.column_stack([np.ones(len(P)), P[f"pred_{name}"]])
        mz, *_ = np.linalg.lstsq(X, P["y"].to_numpy(float), rcond=None)
        res[name] = {
            "mse_log": float(P[f"se_{name}"].mean()),
            "mae_log": float(P[f"ae_{name}"].mean()),
            "qlike": float(P[f"ql_{name}"].mean()),
            "bias_log": float(e.mean()),
            "mincer_zarnowitz": {"intercept": float(mz[0]), "slope": float(mz[1])},
        }
    res["oos_r2_vs_har"] = 1 - P["se_aug"].sum() / P["se_base"].sum()
    for loss in ("se", "ae", "ql"):
        diff = P[f"{loss}_base"] - P[f"{loss}_aug"]  # > 0: augmented better
        res[f"{loss}_improvement"] = event_mean_test(diff, P["month"].astype(str), lag)
    res["by_year"] = {
        int(y): {
            "oos_r2": float(1 - g["se_aug"].sum() / g["se_base"].sum()),
            "qlike_diff": float((g["ql_base"] - g["ql_aug"]).mean()),
            "n": len(g),
        }
        for y, g in P.groupby(pd.to_datetime(P["origin"]).dt.year)
    }
    return res


# ----------------------------------------------------------------------------- decisions


def classify(
    t: float | None,
    holm_p: float | None,
    boot_holm_p: float | None,
    est: float | None,
    threshold: float,
    tost: dict | None,
    eligible_checks: dict,
    alpha: float = 0.05,
    threshold_p: float | None = None,
    cluster_holm_p: float | None = None,
    require_cluster: bool = False,
) -> dict:
    """One of six mutually exclusive outcomes for a primary hypothesis (prereg rev 2, section 6).

    stop_equivalent      t < 1 (any opposite sign included) and TOST shows |effect| < margin
    stop_insufficient    t < 1 and equivalence not shown: not evidence of absence
    inconclusive         t >= 1 but not statistically supported (t between 1 and the critical
                         value, or the primary and the bootstrap disagree)
    supported_small      the inferences pass after Holm; point estimate below the economic threshold
                         (draft rev 3, ``require_cluster``: the issuer-clustered test must pass too)
    supported_meaningful both pass and the point estimate reaches the threshold, but a
                         prospective-eligibility check fails
    eligible_prospective supported_meaningful and every eligibility check passes

    A result in the opposite direction is a stop for the registered direction (t < 1); when it is
    beyond the one-sided critical value it is flagged, never turned into a reversed strategy, and
    can only seed a new, separately frozen hypothesis. ``threshold_p`` is the one-sided p of
    "true effect > economic threshold"; the outcome uses the point estimate, and
    ``threshold_exceeded_with_confidence`` reports whether the threshold itself is cleared at 5%."""
    if t is None or (isinstance(t, float) and math.isnan(t)):
        return {"outcome": "inconclusive", "reason": "no statistic"}
    extra = {
        "threshold_p": threshold_p,
        "threshold_exceeded_with_confidence": bool(threshold_p is not None and threshold_p < alpha),
    }
    if t < 1.0:
        eq = bool(tost and tost.get("equivalent"))
        return {
            "outcome": "stop_equivalent" if eq else "stop_insufficient",
            "t": t,
            "opposite_sign": bool(t < 0),
            "opposite_sign_beyond_critical": bool(t <= -1.645),
            **extra,
        }
    supported = holm_p is not None and boot_holm_p is not None and holm_p < alpha and boot_holm_p < alpha
    if require_cluster:
        supported = supported and cluster_holm_p is not None and cluster_holm_p < alpha
    if not supported:
        return {
            "outcome": "inconclusive",
            "t": t,
            "holm_p": holm_p,
            "bootstrap_holm_p": boot_holm_p,
            "cluster_holm_p": cluster_holm_p,
            **extra,
        }
    if est is None or est < threshold:
        return {"outcome": "supported_small", "t": t, "estimate": est, **extra}
    failed = [k for k, v in eligible_checks.items() if not v]
    return {
        "outcome": "eligible_prospective" if not failed else "supported_meaningful",
        "t": t,
        "estimate": est,
        "failed_checks": failed,
        **extra,
    }


def primary_family(
    p: dict[str, float | None],
    p_boot: dict[str, float | None],
    p_cluster: dict[str, float | None] | None = None,
) -> dict:
    """Holm over the two primary hypotheses, separately for the primary, the bootstrap and the
    issuer-clustered p (draft rev 3: all three must pass; see ``cluster_p``)."""
    names = list(p)
    out: dict = {"missing": {}}
    for key, d in (("holm", p), ("holm_bootstrap", p_boot), ("holm_cluster", p_cluster or {})):
        full, missing = family_p(d, names)
        out[key] = holm(full)
        out["missing"][key] = missing
    return out


def family_p(d: dict, names: list[str]) -> tuple[dict, list[str]]:
    """Every planned hypothesis stays in the family: a missing or undefined p counts as 1 (not
    rejected), so a failed computation never shrinks the multiplicity correction."""
    full, missing = {}, []
    for k in names:
        v = d.get(k)
        if v is None or not isinstance(v, (int, float)) or not math.isfinite(v):
            full[k] = 1.0
            missing.append(k)
        else:
            full[k] = float(v)
    return full, missing


def cluster_p(t: float | None) -> float | None:
    """One-sided p of an issuer-clustered t (normal reference: hundreds of issuer clusters)."""
    if t is None or (isinstance(t, float) and math.isnan(t)):
        return None
    return _norm_sf(t)


# ----------------------------------------------------------------------------- power


def power_one_sided(effect: float, se: float, alpha: float) -> float:
    return 0.5 * math.erfc(-((effect / se) - _norm_ppf(1 - alpha)) / math.sqrt(2))


def mde(se: float, alpha: float, power: float = 0.8) -> float:
    return (_norm_ppf(1 - alpha) + _norm_ppf(power)) * se


def tost_power_at_zero(se: float, margin: float) -> float:
    """Chance that TOST shows equivalence when the true effect is zero (normal approximation)."""
    c = margin - 1.645 * se
    if c <= 0:
        return 0.0
    return 1 - math.erfc(c / se / math.sqrt(2))
