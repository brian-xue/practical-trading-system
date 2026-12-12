"""Post-run analysis of saved equity curves: is the strategy's Sharpe really different from
a benchmark's, and how did each series do year by year and in stress periods?

Two tests of the Sharpe difference on the same days (the series are correlated, so their
separate standard errors overstate the uncertainty of the difference):
- Jobson-Korkie with Memmel's (2003) correction: closed form, assumes iid normal returns.
- Circular block bootstrap (in the spirit of Ledoit and Wolf 2008): resamples blocks of
  days, so fat tails and short-range autocorrelation are kept. This is the one to trust.
Both are two-sided. Neither accounts for how many trials were run before this one; the
ledger's trial count is the guide for that.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

PERIODS = 252


def _sharpe(x: np.ndarray) -> float:
    sd = x.std(ddof=1)
    return float(x.mean() / sd) if sd > 0 else float("nan")


def sharpe_difference(
    excess_a: pd.Series,
    excess_b: pd.Series,
    *,
    block: int = 21,
    n_boot: int = 2000,
    seed: int = 0,
) -> dict:
    both = pd.concat([excess_a, excess_b], axis=1, keys=["a", "b"]).dropna()
    a, b = both["a"].to_numpy(), both["b"].to_numpy()
    t = len(both)
    sa, sb = _sharpe(a), _sharpe(b)
    rho = float(np.corrcoef(a, b)[0, 1])
    var = (2 * (1 - rho) + 0.5 * (sa**2 + sb**2 - 2 * sa * sb * rho**2)) / t
    z = (sa - sb) / math.sqrt(var) if var > 0 else float("nan")
    p_jkm = math.erfc(abs(z) / math.sqrt(2)) if not math.isnan(z) else float("nan")

    rng = np.random.default_rng(seed)
    n_blocks = math.ceil(t / block)
    diffs = np.empty(n_boot)
    for i in range(n_boot):
        starts = rng.integers(0, t, n_blocks)
        idx = ((starts[:, None] + np.arange(block)[None, :]) % t).ravel()[:t]
        diffs[i] = _sharpe(a[idx]) - _sharpe(b[idx])
    diff = sa - sb
    # two-sided p-value from the bootstrap distribution centred on the observed difference
    centred = diffs - diffs.mean()
    p_boot = float((np.abs(centred) >= abs(diff)).mean())
    ann = math.sqrt(PERIODS)
    lo, hi = np.percentile(diffs, [2.5, 97.5]) * ann
    return {
        "days": t,
        "sharpe_a": sa * ann,
        "sharpe_b": sb * ann,
        "difference": diff * ann,
        "return_correlation": rho,
        "jkm_z": z,
        "jkm_p": p_jkm,
        "bootstrap_p": p_boot,
        "bootstrap_ci95": [float(lo), float(hi)],
        "bootstrap_block_days": block,
        "bootstrap_draws": n_boot,
    }


def calendar_year_returns(equity: pd.DataFrame) -> dict:
    yearly = equity.resample("YE").last()
    first = equity.iloc[:1].copy()
    first.index = [equity.index[0] - pd.Timedelta(days=1)]
    yearly = pd.concat([first, yearly]).pct_change().dropna()
    return {str(ts.year): {c: float(v) for c, v in row.items()} for ts, row in yearly.iterrows()}


def window_stats(equity: pd.DataFrame, start: str, end: str) -> dict | None:
    part = equity.loc[start:end]
    if len(part) < 2:
        return None
    total = part.iloc[-1] / part.iloc[0] - 1
    dd = (part / part.cummax() - 1).min()
    return {c: {"return": float(total[c]), "max_drawdown": float(dd[c])} for c in part.columns}


STRESS_WINDOWS = {
    "2008_crisis": ("2007-10-09", "2009-03-09"),
    "2020_covid": ("2020-02-19", "2020-03-23"),
    "2022_rates": ("2022-01-03", "2022-12-30"),
}


def vol_tracking(
    returns: pd.Series,
    decisions: pd.DataFrame,
    target: float,
    *,
    max_gross: float = 1.0,
    horizon: int = 21,
    fill_lag: int = 1,
) -> dict:
    """How closely a vol-targeting strategy hit its target: for each decision date where the
    target weights were not capped at ``max_gross``, the realised vol of the strategy's daily
    returns over the next ``horizon`` sessions (starting after the fill, ``fill_lag`` sessions
    later) versus ``target``. Capped decisions are left out because the cap, not the vol
    forecast, set their size. Returns RMS and mean of log(realised / target)."""
    r = returns.dropna()
    pos = r.index
    logs = []
    for t, w in decisions.iterrows():
        if w.abs().sum() >= max_gross - 1e-6 or w.abs().sum() == 0:
            continue
        i = pos.searchsorted(t, side="right") + fill_lag
        window = r.iloc[i : i + horizon]
        if len(window) < horizon:
            continue
        rv = float(window.std(ddof=0)) * math.sqrt(PERIODS)
        if rv > 0:
            logs.append(math.log(rv / target))
    x = np.asarray(logs)
    return {
        "decisions_scored": len(x),
        "decisions_total": len(decisions),
        "rms_log_ratio": float(np.sqrt((x**2).mean())) if len(x) else float("nan"),
        "mean_log_ratio": float(x.mean()) if len(x) else float("nan"),
        "median_realised_over_target": float(np.exp(np.median(x))) if len(x) else float("nan"),
    }


def max_drawdown(equity: pd.Series) -> float:
    return float((equity / equity.cummax() - 1).min())
