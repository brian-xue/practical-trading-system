"""Sizing rules. All are long-only and unlevered unless ``max_gross`` is raised.

Rules whose target does not depend on wealth are computed for every month at once from
trailing statistics; wealth-dependent rules are small callbacks run by the engine.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pts.research.position_sizing.envs import MONTH, RF, Panel

NAME_CAP = 0.25


# ---------------------------------------------------------------- estimation
@dataclass
class Estimates:
    """What a strategy knows at each monthly decision, from earlier returns only."""

    mean: np.ndarray  # (P, M, N) annual excess mean
    se: np.ndarray  # (P, M, N) its standard error
    cov: np.ndarray  # (P, M, N, N) annual covariance, shrunk
    port_vol: np.ndarray  # (P, M) recent volatility of the equal-weight basket
    mkt_mean: np.ndarray  # (P, M) annual excess mean of the equal-weight basket
    mkt_se: np.ndarray
    years: float


def _roll(x: np.ndarray, start: int, count: int, window: int) -> np.ndarray:
    """Sums of ``x`` (months on axis 1) over the ``window`` months before each decision."""
    c = np.concatenate([np.zeros_like(x[:, :1]), np.cumsum(x, 1)], 1)
    hi = np.arange(start, start + count)
    return c[:, hi] - c[:, hi - window]


def estimate(panel: Panel, mean_years: float = 10, cov_months: int = 24, shrink: float = 0.5) -> Estimates:
    P, D, N = panel.ret.shape
    ex = (panel.ret - panel.rf_d).reshape(P, D // MONTH, MONTH, N)
    s1 = ex.sum(2)
    s2 = np.einsum("pmdi,pmdj->pmij", ex, ex)
    h, n_m = panel.hist_m, panel.n_m
    wm = round(mean_years * 12)
    mean = _roll(s1, h, n_m, wm) / (wm * MONTH) * 252
    var_long = _roll(np.einsum("pmii->pmi", s2), h, n_m, wm) / (wm * MONTH) * 252
    se = np.sqrt(var_long / mean_years)
    cov = _roll(s2, h, n_m, cov_months) / (cov_months * MONTH) * 252
    sd = np.sqrt(np.einsum("pmii->pmi", cov))
    corr = cov / (sd[..., :, None] * sd[..., None, :])
    avg = (corr.sum((2, 3)) - N) / (N * (N - 1)) if N > 1 else np.zeros(corr.shape[:2])
    target = np.broadcast_to(avg[..., None, None], corr.shape).copy()
    idx = np.arange(N)
    target[..., idx, idx] = 1.0
    cov = ((1 - shrink) * corr + shrink * target) * (sd[..., :, None] * sd[..., None, :])
    b = ex.mean(3)
    b2 = (b * b).sum(2)
    port_vol = np.sqrt(_roll(b2, h, n_m, 3) / (3 * MONTH) * 252)
    mkt_mean = _roll(b.sum(2), h, n_m, wm) / (wm * MONTH) * 252
    mkt_se = np.sqrt(_roll(b2, h, n_m, wm) / (wm * MONTH) * 252 / mean_years)
    return Estimates(mean, se, cov, port_vol, mkt_mean, mkt_se, mean_years)


# ---------------------------------------------------------------- optimisers
def project(v: np.ndarray, cap: float, gross: float) -> np.ndarray:
    """Projection onto ``0 <= w <= cap`` and ``sum(w) <= gross`` along the last axis."""
    w = np.clip(v, 0, cap)
    over = w.sum(-1) > gross
    if not over.any():
        return w
    x = v[over]
    lo = np.zeros(x.shape[0])
    hi = np.maximum(x.max(-1), 0)
    for _ in range(14):
        mid = 0.5 * (lo + hi)
        big = np.clip(x - mid[:, None], 0, cap).sum(-1) > gross
        lo = np.where(big, mid, lo)
        hi = np.where(big, hi, mid)
    for _ in range(3):  # exact on the active set the bisection has found
        u = x - lo[:, None]
        free = (u > 0) & (u < cap)
        excess = np.clip(u, 0, cap).sum(-1) - gross
        lo = lo + excess / np.maximum(free.sum(-1), 1)
    w[over] = np.clip(x - lo[:, None], 0, cap)
    return w


def maximise(mean: np.ndarray, cov: np.ndarray, cap: float = NAME_CAP, gross: float = 1.0, iters: int = 400):
    """Long-only weights maximising ``w'mean - w'cov w / 2`` by accelerated gradient steps."""
    shape = mean.shape
    N = shape[-1]
    m, C = mean.reshape(-1, N), cov.reshape(-1, N, N)
    step = 1.0 / np.linalg.eigvalsh(C)[:, -1:]
    out = np.zeros_like(m)
    live = np.arange(len(m))
    w, y, t = np.zeros_like(m), np.zeros_like(m), np.ones((len(m), 1))
    for k in range(iters):
        new = project(y + step * (m - np.matmul(C, y[..., None])[..., 0]), cap, gross)
        move = new - w
        back = ((y - new) * move).sum(-1, keepdims=True) > 0  # restart the momentum
        t = np.where(back, 1.0, t)
        t2 = 0.5 * (1 + np.sqrt(1 + 4 * t * t))
        y = new + (t - 1) / t2 * move
        w, t = new, t2
        if k % 5 == 4:
            out[live] = w
            go = np.abs(move).max(-1) > 1e-6
            if not go.any():
                break
            live, w, y, t, m, C, step = live[go], w[go], y[go], t[go], m[go], C[go], step[go]
    else:
        out[live] = w
    return out.reshape(shape)


def equal_risk(cov: np.ndarray, iters: int = 40) -> np.ndarray:
    """Equal-risk-contribution weights summing to one (cyclical coordinate updates)."""
    N = cov.shape[-1]
    diag = np.einsum("...ii->...i", cov)
    x = 1 / np.sqrt(diag)
    for _ in range(iters):
        for i in range(N):
            c = np.einsum("...j,...j->...", cov[..., i, :], x) - diag[..., i] * x[..., i]
            x[..., i] = (-c + np.sqrt(c * c + 4 * diag[..., i])) / (2 * diag[..., i])
    return x / x.sum(-1, keepdims=True)


# ---------------------------------------------------------------- precomputed targets
PRIOR_MEAN, PRIOR_SD = 0.04, 0.03  # stated assumption of the Bayesian rules, not a finding
VOL_TARGET = 0.14
FIXED_GROSS = 0.60
SIMPLE_GROSS = 0.75


def bayes_mean(e: Estimates, prior_mean: float = PRIOR_MEAN, prior_sd: float = PRIOR_SD) -> np.ndarray:
    """Posterior mean: the basket toward the prior, then each name toward the basket."""
    w = prior_sd**2 / (prior_sd**2 + e.mkt_se**2)
    base = prior_mean + w * (e.mkt_mean - prior_mean)
    dev = e.mean - e.mean.mean(-1, keepdims=True)
    N = dev.shape[-1]
    noise = np.maximum((e.se**2).mean(-1) - e.mkt_se**2, 1e-8)
    tau2 = np.maximum((dev**2).sum(-1) / (N - 1) - noise, 0)
    return base[..., None] + (tau2 / (tau2 + noise))[..., None] * dev


def targets(
    panel: Panel, names: list[str], e: Estimates | None = None, gross: float = 1.0, cap: float = NAME_CAP
) -> dict[str, np.ndarray]:
    """Monthly target weights ``(P, M, N)`` for the wealth-independent rules in ``names``."""
    e = e or estimate(panel)
    P, M, N = e.mean.shape
    h = panel.hist_m
    sig = panel.signal[:, h:]
    conf = panel.conf[:, h:]
    eq = np.full((P, M, N), 1.0 / N)
    vol = np.sqrt(np.einsum("pmii->pmi", e.cov))
    prior = np.full_like(e.mean, PRIOR_MEAN)
    out = {}
    for s in names:
        if s == "ew":
            w = eq
        elif s == "fixed60":
            w = FIXED_GROSS * eq
        elif s == "invvol":
            w = (1 / vol) / (1 / vol).sum(-1, keepdims=True)
        elif s == "erc":
            w = equal_risk(e.cov)
        elif s == "voltarget":
            w = eq * np.minimum(1, VOL_TARGET / e.port_vol)[..., None]
        elif s.startswith("kelly_sig"):  # stated forecasts taken at face value
            w = maximise(0.5 * (prior + sig), e.cov, cap=cap, gross=gross)
        elif s == "kelly_conf":  # the same, scaled by stated confidence
            w = maximise(0.5 * (prior + 2 * conf * sig), e.cov, cap=cap, gross=gross)
        elif s.startswith("kelly"):
            w = maximise(int(s[5:]) / 100 * e.mean, e.cov, cap=cap, gross=gross)
        elif s.startswith("bayes"):
            w = maximise(int(s[5:]) / 100 * bayes_mean(e), e.cov, cap=cap, gross=gross)
        elif s == "robust":
            w = maximise(0.5 * np.maximum(e.mean - e.se, 0), e.cov, cap=cap, gross=gross)
        elif s == "minvar":
            big = np.full_like(e.mean, 100.0)
            w = maximise(big, e.cov, cap=cap, gross=gross)
        elif s == "linear_sig":  # capped linear tilt around equal weight
            z = np.clip(sig / 0.08, -1, 1)
            w = eq * (1 + 0.5 * z)
            w = w / w.sum(-1, keepdims=True)
        elif s == "shuffled_sig":
            rng = np.random.default_rng(7)
            w = maximise(0.5 * (prior + rng.permuted(sig, axis=-1)), e.cov, cap=cap, gross=gross)
        elif s.startswith("oracle"):
            w = maximise(int(s[6:]) / 100 * panel.true_mu[:, h:], panel.true_cov[:, h:], cap=cap, gross=gross)
        else:
            raise KeyError(s)
        out[s] = w
    return out


# ---------------------------------------------------------------- wealth-dependent rules
@dataclass
class State:
    """What a path-dependent rule can see at a monthly decision."""

    m: int
    wealth: np.ndarray
    peak: np.ndarray
    weights: np.ndarray
    year_ret: np.ndarray  # each name's own return over the previous twelve months


def buy_hold(st: State):
    return np.full_like(st.weights, 1 / st.weights.shape[1]) if st.m == 0 else None


def capped_hold(st: State, cap: float = 0.15):
    """Buy and hold, but any name above the cap is cut back and the rest topped up."""
    if st.m == 0:
        return np.full_like(st.weights, 1 / st.weights.shape[1])
    w = st.weights.copy()
    if not (w > cap).any():
        return None
    for _ in range(12):
        over = np.maximum(w - cap, 0)
        room = np.where(w < cap, w, 0)
        w = np.minimum(w, cap) + room * (over.sum(1) / np.maximum(room.sum(1), 1e-12))[:, None]
    return np.minimum(w, cap)


def drawdown_control(st: State, floor: float = 0.75, mult: float = 4.0):
    """Equal weight, scaled by the cushion above a floor at 75% of the past peak."""
    g = np.clip(mult * (1 - floor * st.peak / st.wealth), 0, 1)
    return np.repeat(g[:, None] / st.weights.shape[1], st.weights.shape[1], 1)


def no_add_losers(st: State, limit: float = -0.30):
    """Equal weight, but never buy more of a name down 30% or more over the past year."""
    N = st.weights.shape[1]
    w = np.full_like(st.weights, 1 / N)
    if st.m == 0:
        return w
    low = st.year_ret <= limit
    w = np.where(low, np.minimum(w, st.weights), w)
    free = np.where(low, 0, w)
    spare = np.maximum(1 - w.sum(1), 0)
    return w + free * (spare / np.maximum(free.sum(1), 1e-12))[:, None] * (free.sum(1) > 0)[:, None]


def simple_rule(st: State, gross: float = SIMPLE_GROSS):
    """75% in equal positions, 25% cash, reset once a year."""
    return np.full_like(st.weights, gross / st.weights.shape[1]) if st.m % 12 == 0 else None


CALLBACKS = {
    "buyhold": buy_hold,
    "cap15": capped_hold,
    "ddcontrol": drawdown_control,
    "noadd": no_add_losers,
    "simple": simple_rule,
}

__all__ = ["CALLBACKS", "RF", "State", "estimate", "maximise", "targets"]
