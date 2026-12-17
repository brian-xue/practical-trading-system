"""Minimum detectable effects and power for event studies, without reading any return.

Two kinds of estimand appear in Track C:

- a **one-sample mean**: the average abnormal return after an event (insider purchases,
  restructuring, 8-K families). With n independent events, se = sigma / sqrt(n).
- a **two-sample difference**: the spread between a top and a bottom group (SUE deciles,
  earnings-announcement-return deciles). With independent groups, se = sigma * sqrt(1/n_a + 1/n_b),
  which is twice the one-sample se when the two tails are pooled as if they were one sample of
  n_a + n_b. The C-0 run of 2026-12-17 used the one-sample formula for the SUE spread (Stage 2
  audit, item 1).

The minimum detectable effect (MDE) is z * se with z = 2.8 = 1.96 + 0.84: a two-sided 5% test has
80% power at that effect.

Dependence is modelled with an overlapping-window factor structure. Each event's abnormal return
is the sum of ``window`` daily parts; on any day the parts of two events share a common component
with correlation ``rho`` (sector and style shocks left after market adjustment), and the parts of
two events of the same issuer are the same (correlation 1). Two events whose windows overlap for
k days then have correlation (k / window) * (rho + (1 - rho) * same_issuer). For a weighted sum of
group means, S = sum_g w_g * mean_g, this gives

    Var(S) = sigma^2 / window * sum_t [ rho * c(t)^2 + (1 - rho) * sum_i c_i(t)^2 ]

with c(t) = sum over events covering day t of w_g / n_g and c_i(t) the same sum restricted to
issuer i. For a top-minus-bottom spread the common shocks of events on the same days cancel, so a
spread can have a design effect below 1. ``rho`` is an assumption here; C-1 estimates it.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy.stats import norm

Z_MDE = 2.8
Z_ALPHA = 1.96


def mde_one_sample(n: int, sigma: float, z: float = Z_MDE, inflation: float = 1.0) -> float | None:
    """z * sigma * inflation / sqrt(n): the mean of n independent events."""
    return z * sigma * inflation / math.sqrt(n) if n > 0 else None


def mde_two_sample(
    n_a: int, n_b: int, sigma: float, z: float = Z_MDE, inflation: float = 1.0
) -> float | None:
    """z * sigma * inflation * sqrt(1/n_a + 1/n_b): the difference of two independent group
    means with equal variance."""
    if n_a <= 0 or n_b <= 0:
        return None
    return z * sigma * inflation * math.sqrt(1.0 / n_a + 1.0 / n_b)


def power(effect: float, se: float, z_alpha: float = Z_ALPHA) -> float:
    """Two-sided power of a z test with standard error ``se`` at a true ``effect``."""
    if se is None or se <= 0:
        return float("nan")
    d = abs(effect) / se
    return float(norm.cdf(d - z_alpha) + norm.cdf(-d - z_alpha))


def power_from_mde(effect: float, mde: float | None, z: float = Z_MDE) -> float:
    return power(effect, mde / z) if mde else float("nan")


def power_tier(p: float) -> str:
    """Brian's provisional tiers (2026-12-17 05:17Z)."""
    if not np.isfinite(p):
        return "unknown"
    if p >= 0.8:
        return "confirmation (>= 80%)"
    if p >= 0.5:
        return "limited evidence (50-80%)"
    return "feasibility only (< 50%)"


def _issuer_pair_term(starts: np.ndarray, weights: np.ndarray, window: int) -> float:
    """sum_t c_i(t)^2 for one issuer: sum over event pairs (including each with itself) of
    w_e * w_f * overlap_days(e, f)."""
    order = np.argsort(starts, kind="stable")
    s, w = starts[order], weights[order]
    tot = float((w**2).sum() * window)
    for i in range(len(s)):
        j = i + 1
        while j < len(s) and s[j] - s[i] < window:
            tot += 2.0 * w[i] * w[j] * (window - (s[j] - s[i]))
            j += 1
    return tot


def factor_variance(
    events: pd.DataFrame,
    *,
    rho: float,
    sigma: float,
    window: int = 21,
    weight: str = "weight",
) -> float:
    """Var of sum_e weight_e * r_e under the overlapping-window factor model (module docstring).

    ``events``: one row per event with ``cik``, ``session`` (integer index of the first session of
    the holding window) and ``weight`` (+1/n_top for the top group, -1/n_bottom for the bottom,
    1/n for a one-sample mean)."""
    if events.empty:
        return float("nan")
    s = events["session"].to_numpy(dtype=np.int64)
    w = events[weight].to_numpy(dtype=float)
    lo = int(s.min())
    cover = np.zeros(int(s.max()) - lo + window + 1)
    np.add.at(cover, s - lo, w)
    np.add.at(cover, s - lo + window, -w)
    c = np.cumsum(cover)[:-1]
    common = float((c**2).sum())
    own = 0.0
    for _cik, g in events.groupby("cik", sort=False):
        own += _issuer_pair_term(
            g["session"].to_numpy(dtype=np.int64), g[weight].to_numpy(dtype=float), window
        )
    return sigma**2 / window * (rho * common + (1.0 - rho) * own)


def spread_weights(top: pd.DataFrame, bottom: pd.DataFrame) -> pd.DataFrame:
    return pd.concat(
        [top.assign(weight=1.0 / len(top)), bottom.assign(weight=-1.0 / len(bottom))], ignore_index=True
    )


def mean_weights(events: pd.DataFrame) -> pd.DataFrame:
    return events.assign(weight=1.0 / len(events))


def spread_profile(
    top: pd.DataFrame,
    bottom: pd.DataFrame,
    *,
    sigma: float,
    rhos: tuple[float, ...] = (0.0, 0.02, 0.05, 0.10),
    window: int = 21,
    effect: float = 0.01,
    z: float = Z_MDE,
    written_inflation: float = 1.5,
) -> dict:
    """MDE and power of a top-minus-bottom mean spread: the written rule (independent groups
    times the 1.5 allowance), the one-sample number the C-0 run printed, and the factor model
    with the two tails' covariance (the spread) and without it (an upper bound that ignores the
    cancellation of shared shocks)."""
    nt, nb = len(top), len(bottom)
    if nt == 0 or nb == 0:
        return {"n_top": nt, "n_bottom": nb}
    written = mde_two_sample(nt, nb, sigma, z, written_inflation)
    out = {
        "n_top": nt,
        "n_bottom": nb,
        "written_rule_two_sample_mde": round(written, 4),
        "written_rule_power_at_effect": round(power_from_mde(effect, written, z), 3),
        "c0_run_one_sample_mde_for_reference": round(mde_one_sample(nt + nb, sigma, z, written_inflation), 4),
        "independent_no_allowance_mde": round(mde_two_sample(nt, nb, sigma, z), 4),
        "by_assumed_rho": {},
    }
    both = spread_weights(top, bottom)
    var_indep = sigma**2 * (1.0 / nt + 1.0 / nb)
    for rho in rhos:
        v = factor_variance(both, rho=rho, sigma=sigma, window=window)
        v_bound = factor_variance(mean_weights(top), rho=rho, sigma=sigma, window=window) + factor_variance(
            mean_weights(bottom), rho=rho, sigma=sigma, window=window
        )
        out["by_assumed_rho"][f"rho_{rho:g}"] = {
            "deff_spread": round(v / var_indep, 3),
            "mde_spread": round(z * math.sqrt(v), 4),
            "power_at_effect": round(power(effect, math.sqrt(v)), 3),
            "deff_no_cross_covariance_bound": round(v_bound / var_indep, 3),
            "mde_no_cross_covariance_bound": round(z * math.sqrt(v_bound), 4),
            "power_no_cross_covariance_bound": round(power(effect, math.sqrt(v_bound)), 3),
        }
    out["effect_for_power"] = effect
    return out


def mean_profile(
    events: pd.DataFrame,
    *,
    sigma: float,
    rhos: tuple[float, ...] = (0.0, 0.02, 0.05, 0.10),
    window: int = 21,
    effect: float = 0.01,
    z: float = Z_MDE,
    written_inflation: float = 1.5,
) -> dict:
    """MDE and power of a one-sample mean abnormal return: the written rule and the factor model."""
    n = len(events)
    if n == 0:
        return {"events": 0}
    written = mde_one_sample(n, sigma, z, written_inflation)
    out = {
        "events": n,
        "written_rule_mde": round(written, 4),
        "written_rule_power_at_effect": round(power_from_mde(effect, written, z), 3),
        "by_assumed_rho": {},
        "effect_for_power": effect,
    }
    ev = mean_weights(events)
    var_indep = sigma**2 / n
    for rho in rhos:
        v = factor_variance(ev, rho=rho, sigma=sigma, window=window)
        out["by_assumed_rho"][f"rho_{rho:g}"] = {
            "deff": round(v / var_indep, 3),
            "effective_n": round(n * var_indep / v, 1),
            "mde": round(z * math.sqrt(v), 4),
            "power_at_effect": round(power(effect, math.sqrt(v)), 3),
        }
    return out


def pit_tails(
    values: pd.Series, dates: pd.Series, *, q: float = 0.1, lookback_days: int = 365, min_ref: int = 200
) -> pd.Series:
    """'top', 'bottom', 'middle' or NA for each value, with breakpoints from the values dated in the
    ``lookback_days`` before its date (strictly earlier days only), so no later value is used."""
    d = pd.to_datetime(dates).dt.normalize()
    order = np.argsort(d.to_numpy(), kind="stable")
    dv = d.to_numpy()[order]
    vv = values.to_numpy(dtype=float)[order]
    out = np.full(len(vv), None, dtype=object)
    look = np.timedelta64(lookback_days, "D")
    for day in np.unique(dv):
        lo = np.searchsorted(dv, day - look, side="left")
        hi = np.searchsorted(dv, day, side="left")
        ref = vv[lo:hi]
        ref = ref[np.isfinite(ref)]
        idx = np.where(dv == day)[0]
        if len(ref) < min_ref:
            continue
        top, bot = np.quantile(ref, 1 - q), np.quantile(ref, q)
        for i in idx:
            x = vv[i]
            if not np.isfinite(x):
                continue
            out[i] = "top" if x >= top else ("bottom" if x <= bot else "middle")
    res = np.full(len(vv), None, dtype=object)
    res[order] = out
    return pd.Series(res, index=values.index, dtype="object")
