"""Single-asset synthetic markets for Phase 4 Experiment 2 (exits, re-entry, signal breakdown).

Each environment draws P independent paths of daily opens and closes for one risky asset plus a
cash rate. Everything a trader may use is in ``open``, ``close`` and ``forecast`` (the published
signal, only in the signal environments). Hidden quantities (the latent drift, the regime, the
crash or drawdown episode, the signal loading and the true breakdown session) are returned in
``latent`` and in :class:`Truth` for diagnostics and attribution; no policy reads them.

Return model (log, per session t, excess of nothing; cash earns ``rf``)::

    r_t = m - v_t / 2 + d_t + lam_{t-1} a s_{t-1} + sqrt(v_t) e_t + J_t + E_t

* ``m`` daily drift, ``v_t`` daily variance (constant, Markov regime or GJR-GARCH);
* ``d_t`` latent drift: an AR(1) trend (momentum), the reversion of an Ornstein-Uhlenbeck
  price deviation (mean reversion), or the regime drift;
* ``a s_{t-1}`` the predictable part known through the published forecast f_{t-1} = s_{t-1} +
  noise, with loading ``lam`` (1 before the breakdown, then decaying, 0, -1 or 0 for a while);
* ``J_t`` overnight jumps (crashes), ``E_t`` drawdown episodes (a fall, then either a recovery
  to the pre-episode path or none: permanent impairment).

The session return is split into an overnight part (share ``overnight`` of the diffusion
variance plus all jumps) and an intraday part, so open = previous close x exp(overnight) and
close = open x exp(intraday). Orders sized at a close fill at the next open, so a stop decided
at a close is executed after the overnight gap, never at the stop level.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import numpy as np

from .arrays import MarketArrays

YEAR = 252


@dataclass(frozen=True)
class Episodes:
    """Drawdown episodes: Poisson starts, a linear fall of ``depth`` (log) over ``fall`` sessions,
    then a linear recovery over ``recover`` sessions (``None``: permanent impairment)."""

    rate: float = 0.0  # per year
    depth: float = 0.25
    fall: int = 15
    recover: int | None = 30


@dataclass(frozen=True)
class SignalEnv:
    """A published forecast f_t = s_t + noise about r_{t+1}; s is AR(1) with persistence ``phi``.

    ``ic`` is the correlation of f_t with r_{t+1} while the loading is 1. The loading after the
    hidden breakdown session tau (uniform in ``tau_range``, as fractions of the path) follows
    ``kind``: ``none``, ``decay`` (linear to 0 over ``decay_days``), ``vanish`` (0), ``invert``
    (-1), ``temporary`` (0 for ``fail_days``, then 1 again), ``temporary_invert`` (-1 for
    ``fail_days``, then 1)."""

    ic: float = 0.03
    phi: float = 0.95
    fs_corr: float = 0.7  # corr(f, s): forecast noise
    kind: str = "none"
    tau_range: tuple[float, float] = (0.3, 0.6)
    decay_days: int = 504
    fail_days: int = 252


@dataclass(frozen=True)
class Env2Spec:
    name: str
    n_days: int = 252 + 10 * YEAR  # warm-up year plus ten years
    mu: float = 0.06  # annual expected log return before - v/2 (i.e. arithmetic drift)
    vol: float = 0.16
    rf: float = 0.02  # annual simple cash rate
    overnight: float = 0.25  # share of diffusion variance overnight
    tails_dof: float | None = None  # Student-t shocks (scaled to unit variance)
    # momentum: latent AR(1) drift with persistence phi and share r2 of daily variance
    trend_phi: float = 0.0
    trend_r2: float = 0.0
    # mean reversion: OU deviation of log price with half-life (sessions) and stationary sd
    mr_half_life: float = 0.0
    mr_sd: float = 0.0
    # Markov regimes: (bull, bear) annual drift and vol, expected durations in sessions
    regime: tuple[float, float, float, float, float, float] | None = None
    # GJR-GARCH(1,1) daily: alpha, beta, leverage gamma (target variance = vol^2/252)
    garch: tuple[float, float, float] | None = None
    # overnight crash jumps: probability per session, mean and sd of the log jump
    jump_prob: float = 0.0
    jump_mean: float = 0.0
    jump_sd: float = 0.0
    episodes: Episodes = field(default_factory=Episodes)
    signal: SignalEnv | None = None

    def key(self) -> dict:
        return asdict(self)


@dataclass
class Truth:
    drift: np.ndarray  # (P, T) expected log return of session t given everything hidden
    regime: np.ndarray  # (P, T) 1 bull / 0 bear (1 when no regimes)
    episode: np.ndarray  # (P, T) 1 during a falling episode, 2 recovering, 0 otherwise
    loading: np.ndarray  # (P, T) signal loading lam_t (0 when no signal)
    tau: np.ndarray  # (P,) breakdown session (-1 when none)
    s: np.ndarray  # (P, T) latent signal state


def _shocks(rng, P, T, dof):
    if dof is None:
        return rng.standard_normal((P, T))
    z = rng.standard_t(dof, size=(P, T))
    return z / math.sqrt(dof / (dof - 2.0))


def generate(spec: Env2Spec, seed: int, paths: int) -> tuple[MarketArrays, Truth]:
    """Draw ``paths`` independent paths. Deterministic in (spec, seed, paths)."""
    P, T = int(paths), int(spec.n_days)
    rng = np.random.default_rng([seed, 20261227])
    m = spec.mu / YEAR
    v0 = spec.vol**2 / YEAR

    # ---- variance and regime
    regime = np.ones((P, T))
    drift_reg = np.full((P, T), m)
    var = np.full((P, T), v0)
    if spec.regime is not None:
        mb, ms, vb, vs, db, ds = spec.regime
        p_bb, p_ss = 1.0 - 1.0 / db, 1.0 - 1.0 / ds
        st = (rng.random(P) < (1 - p_ss) / ((1 - p_bb) + (1 - p_ss))).astype(float)  # stationary start
        u = rng.random((P, T))
        for t in range(T):
            if t > 0:
                stay = np.where(st == 1, p_bb, p_ss)
                st = np.where(u[:, t] < stay, st, 1 - st)
            regime[:, t] = st
        drift_reg = np.where(regime == 1, mb / YEAR, ms / YEAR)
        var = np.where(regime == 1, vb**2 / YEAR, vs**2 / YEAR)

    e = _shocks(rng, P, T, spec.tails_dof)  # overnight part of the diffusion shock
    z2 = _shocks(rng, P, T, spec.tails_dof)  # intraday part
    on = math.sqrt(spec.overnight)
    idd = math.sqrt(1 - spec.overnight)
    u_tot = on * e + idd * z2  # unit-variance total shock of the session
    if spec.garch is not None:
        a, b, g = spec.garch
        omega = v0 * (1 - a - b - 0.5 * g)
        if omega <= 0:
            raise ValueError("GARCH not covariance stationary")
        h = np.full(P, v0)
        for t in range(T):
            var[:, t] = h
            x = u_tot[:, t] * np.sqrt(h)
            h = omega + (a + g * (x < 0)) * x * x + b * h

    # ---- latent drift components
    d = np.zeros((P, T))
    if spec.trend_phi > 0 and spec.trend_r2 > 0:
        sd_d = math.sqrt(spec.trend_r2 / (1 - spec.trend_r2) * v0)
        eta = rng.standard_normal((P, T)) * sd_d * math.sqrt(1 - spec.trend_phi**2)
        x = rng.standard_normal(P) * sd_d
        for t in range(T):
            x = spec.trend_phi * x + eta[:, t]
            d[:, t] = x
    mr = np.zeros((P, T))
    if spec.mr_half_life > 0 and spec.mr_sd > 0:
        k = 1.0 - 0.5 ** (1.0 / spec.mr_half_life)
        sd_eps = spec.mr_sd * math.sqrt(1 - (1 - k) ** 2)
        eps = rng.standard_normal((P, T)) * sd_eps
        y = rng.standard_normal(P) * spec.mr_sd
        for t in range(T):
            y_new = (1 - k) * y + eps[:, t]
            mr[:, t] = y_new - y  # log return contribution of the deviation
            y = y_new

    # ---- signal
    loading = np.zeros((P, T))
    s = np.zeros((P, T))
    fcst = np.zeros((P, T))
    tau = np.full(P, -1)
    pred = np.zeros((P, T))
    if spec.signal is not None:
        sg = spec.signal
        eta = rng.standard_normal((P, T)) * math.sqrt(1 - sg.phi**2)
        x = rng.standard_normal(P)
        for t in range(T):
            x = sg.phi * x + eta[:, t]
            s[:, t] = x
        noise_sd = math.sqrt(1.0 / sg.fs_corr**2 - 1.0)
        fcst = s + rng.standard_normal((P, T)) * noise_sd
        # a s_{t-1} with corr(f_{t-1}, r_t) = ic: corr = a * fs_corr / sqrt(a^2 + v0)
        c = sg.ic / sg.fs_corr
        aa = math.sqrt(c * c * v0 / (1 - c * c))
        loading[:] = 1.0
        if sg.kind != "none":
            lo, hi = sg.tau_range
            tau = rng.integers(int(lo * T), int(hi * T), size=P)
            tt = np.arange(T)[None, :]
            after = tt >= tau[:, None]
            if sg.kind == "decay":
                frac = np.clip((tt - tau[:, None]) / sg.decay_days, 0.0, 1.0)
                loading = np.where(after, 1.0 - frac, 1.0)
            elif sg.kind == "vanish":
                loading = np.where(after, 0.0, 1.0)
            elif sg.kind == "invert":
                loading = np.where(after, -1.0, 1.0)
            elif sg.kind in ("temporary", "temporary_invert"):
                lvl = 0.0 if sg.kind == "temporary" else -1.0
                inside = after & (tt < tau[:, None] + sg.fail_days)
                loading = np.where(inside, lvl, 1.0)
            else:
                raise ValueError(f"unknown signal kind {sg.kind}")
        pred[:, 1:] = loading[:, :-1] * aa * s[:, :-1]  # known at close t-1 through f_{t-1}

    # ---- jumps and episodes
    J = np.zeros((P, T))
    if spec.jump_prob > 0:
        hit = rng.random((P, T)) < spec.jump_prob
        J = np.where(hit, spec.jump_mean + spec.jump_sd * rng.standard_normal((P, T)), 0.0)
    E = np.zeros((P, T))
    epi = np.zeros((P, T))
    ep = spec.episodes
    if ep.rate > 0:
        starts = rng.random((P, T)) < ep.rate / YEAR
        length = ep.fall + (ep.recover or 0)
        for p in range(P):
            t = 0
            while t < T:
                if starts[p, t]:
                    f_end = min(T, t + ep.fall)
                    E[p, t:f_end] -= ep.depth / ep.fall
                    epi[p, t:f_end] = 1
                    if ep.recover:
                        r_end = min(T, f_end + ep.recover)
                        E[p, f_end:r_end] += ep.depth / ep.recover
                        epi[p, f_end:r_end] = 2
                    t += length
                else:
                    t += 1

    mean_part = drift_reg - 0.5 * var + d + pred
    drift = mean_part + E + spec.jump_prob * spec.jump_mean  # expected log return, hidden state known
    r_on = mean_part * spec.overnight + np.sqrt(var) * e * on + J
    r_id = mean_part * (1 - spec.overnight) + np.sqrt(var) * z2 * idd + mr + E
    r_on[:, 0] = 0.0
    r_id[:, 0] = 0.0
    logc = np.cumsum(r_on + r_id, axis=1)
    close = 100.0 * np.exp(logc)
    open_ = np.empty_like(close)
    open_[:, 0] = 100.0
    open_[:, 1:] = close[:, :-1] * np.exp(r_on[:, 1:])
    rf_d = spec.rf / YEAR
    rf = np.full(T, rf_d)
    rf[0] = 0.0
    z = np.zeros((P, T, 1))
    arr = MarketArrays(
        open=open_[:, :, None],
        close=close[:, :, None],
        forecast=fcst[:, :, None],
        rf=rf,
        latent=(d + drift_reg)[:, :, None],
        pred=z,
        base=z,
        gap_exp=z,
        stress=np.zeros((P, T)),
        seed=int(seed),
        paths=tuple(range(P)),
    )
    truth = Truth(drift=drift, regime=regime, episode=epi, loading=loading, tau=tau, s=s)
    return arr, truth
