"""Data-generating processes for M3 synthetic experiments.

One path is a ``World`` with two strictly separate parts:

- ``Observable``: what a market participant could see (open, close, volume, a noisy
  forecast, a schedule of binary events with stated probabilities, the cash rate).
- ``Truth``: the hidden parameters and shocks (expected returns and their components,
  latent signal, regime, event probabilities and outcomes).

Policies only ever receive slices of ``Observable`` (see ``harness.runner``). ``Truth`` is
used to generate the observable data and, after the fact, to evaluate decisions.

The model, for asset i and session t (simple returns; day 0 only sets prices to 100):

    gap_it    overnight move from close t-1 to open t: idiosyncratic jumps, common jumps,
              stress-window shocks and binary-event outcomes, combined multiplicatively
    r_it      open-to-close move:
              r_it = rf + beta_i * F_t + alpha_i + k_t * s_i,t-1 + idio_it
    F_t       factor return = premium_t + factor_vol_t * z_t   (z normal or unit-variance t)
    s_it      latent predictive state, AR(1); a forecast f_it = s_it + noise is observable
              at the close of t and predicts r_i,t+1 through the loading k_t+1
    close_t   = close_t-1 * (1 + gap_t) * (1 + r_t);  open_t = close_t-1 * (1 + gap_t)

Annual inputs are converted with 252 sessions a year. Expected returns in ``Truth.mu``
are conditional on information at the close of t-1 and on the DGP parameters, so a
"parameter oracle" may see them; the stress-window shocks are treated as unmodelled
shocks and are not part of ``mu`` (otherwise a parameter oracle would foresee a crash).

Each random component has its own named stream (``rng.stream``), so switching one
component on or off leaves the draws of the others unchanged.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

from pts.portfolio.harness.rng import stream

YEAR = 252
Vec = float | tuple[float, ...]


@dataclass(frozen=True)
class Regime:
    """A segment of the path starting at session ``start`` (0-based)."""

    start: int
    premium: float  # annual expected excess return of the factor
    factor_vol: float | None = None  # annual; None keeps MarketSpec.factor_vol
    signal_scale: float = 1.0  # multiplies the predictive loading k in this regime
    noise_scale: float = 1.0  # multiplies the forecast-noise sd in this regime (reliability)


@dataclass(frozen=True)
class SignalSpec:
    """A latent predictive state and a noisy, observable forecast of it.

    ``pred_vol``: daily standard deviation of the predictable component s (return units).
    ``noise_ratio``: forecast-noise sd / pred_vol (0 = the forecast equals s).
    ``noise_corr``: cross-sectional correlation of forecast errors.
    ``coef_before`` / ``coef_after``: the loading k of realized returns on s before and
    after ``change_day``; ``decay_days`` > 0 moves k linearly over that many sessions.
    A negative ``coef_after`` models a relationship that reverses.

    Four persistences are configured separately (added 2026-12-24, all off by default):

    - signal persistence ``persistence``: AR(1) coefficient of the latent state s
      (``from_half_life`` sets it from a half-life in sessions);
    - edge persistence ``edge_persistence`` with ``edge_vol``: the loading wanders around its
      schedule, k_t = k_sched_t + d_t, d_t AR(1) with stationary sd ``edge_vol``; the
      relationship itself is then uncertain and drifts, not only the state it loads on;
    - estimation-error persistence ``noise_persistence``: the forecast error is AR(1)
      (stationary sd unchanged), so a forecaster can be wrong in the same direction for weeks;
    - regime persistence: ``MarketSpec.regime_chain`` (Markov switching), see ``RegimeChain``.
    """

    pred_vol: float = 0.001
    persistence: float = 0.9
    noise_ratio: float = 1.0
    noise_corr: float = 0.0
    coef_before: float = 1.0
    coef_after: float = 1.0
    change_day: int | None = None
    decay_days: int = 0
    edge_persistence: float = 0.0
    edge_vol: float = 0.0
    noise_persistence: float = 0.0

    @staticmethod
    def from_half_life(half_life: float, **kw) -> SignalSpec:
        """A signal whose latent state halves its expected value every ``half_life`` sessions."""
        if half_life <= 0:
            raise ValueError("half_life must be positive")
        return SignalSpec(persistence=0.5 ** (1.0 / half_life), **kw)

    @property
    def half_life(self) -> float:
        return (
            math.inf
            if self.persistence >= 1
            else (0.0 if self.persistence <= 0 else math.log(0.5) / math.log(self.persistence))
        )


def horizon_multiplier(persistence: float, h: int) -> float:
    """sum_{j=0..h-1} phi^j: the expected cumulative predictable return over h sessions is
    k * s_t times this (constant loading k, AR(1) state with coefficient phi)."""
    if h < 1:
        raise ValueError("h must be >= 1")
    phi = float(persistence)
    return float(h) if phi == 1.0 else (1.0 - phi**h) / (1.0 - phi)


@dataclass(frozen=True)
class RegimeChain:
    """Markov-switching regimes (an alternative to fixed ``MarketSpec.regimes``).

    The chain starts in ``start_state``; each session it leaves its current state with
    probability 1 / mean_duration[state] and moves to one of the other states uniformly. The
    ``start`` field of each ``Regime`` is ignored here. Regime persistence is therefore set
    by ``mean_duration`` independently of signal, edge and noise persistence."""

    states: tuple[Regime, ...]
    mean_duration: tuple[float, ...]
    start_state: int = 0

    def __post_init__(self) -> None:
        if len(self.states) < 2 or len(self.states) != len(self.mean_duration):
            raise ValueError("a regime chain needs >= 2 states, each with a mean duration")
        if any(d < 1 for d in self.mean_duration):
            raise ValueError("mean durations must be >= 1 session")
        if not (0 <= self.start_state < len(self.states)):
            raise ValueError("bad start_state")


@dataclass(frozen=True)
class VolSpec:
    """GJR-GARCH(1,1) volatility clustering with a leverage effect.

    A unit-mean variance multiplier h evolves as
        h_t = w + (alpha + gamma * 1[z_{t-1} < 0]) * h_{t-1} * z_{t-1}^2 + beta * h_{t-1},
    w = 1 - alpha - beta - gamma / 2, so E[h] = 1 and the configured annual vol is the
    unconditional vol. The factor shock becomes factor_vol_t * sqrt(h_t) * z_t. gamma > 0 makes
    a negative factor return raise next-session variance more than a positive one (leverage
    effect). ``idio=True`` also gives each asset's idiosyncratic shock its own GJR process
    driven by its own shocks."""

    alpha: float = 0.06
    beta: float = 0.90
    gamma: float = 0.0
    idio: bool = False

    def __post_init__(self) -> None:
        if min(self.alpha, self.beta, self.gamma) < 0:
            raise ValueError("GARCH coefficients must be >= 0")
        if self.alpha + self.beta + self.gamma / 2 >= 1:
            raise ValueError("need alpha + beta + gamma/2 < 1 for a finite unconditional variance")


@dataclass(frozen=True)
class StressCorrSpec:
    """Correlations that rise in stress, with each asset's own variance unchanged.

    A stress level L_t in [0, 1] is 1 inside any ``StressWindow`` and otherwise rises linearly
    from 0 to 1 as the factor's conditional vol relative to ``MarketSpec.factor_vol`` (regime
    vol times sqrt(h)) goes from ``vol_low`` to ``vol_high``. The idiosyncratic shock becomes
    ivol * (sqrt(1 - c_t) * z_it + sqrt(c_t) * z_t^common), c_t = extra_corr * L_t, so the
    pairwise correlation of idiosyncratic shocks is c_t. L_t uses only information at the
    start of session t (h_t is known then)."""

    extra_corr: float = 0.5
    vol_low: float = 1.2
    vol_high: float = 2.0

    def __post_init__(self) -> None:
        if not (0 <= self.extra_corr < 1):
            raise ValueError("extra_corr must lie in [0, 1)")
        if not (0 < self.vol_low < self.vol_high):
            raise ValueError("need 0 < vol_low < vol_high")


@dataclass(frozen=True)
class EventSpec:
    """Sparse binary events, applied overnight: +up with probability p, else -down.

    The event schedule and a stated probability are observable before the event; the true
    p (uniform on [p_low, p_high]) and the outcome are hidden. Stated probabilities follow
    p_s = 0.5 + stated_slope * (p - 0.5) + stated_bias + noise, clipped to [0.01, 0.99]:
    slope < 1 is underconfidence, slope > 1 overconfidence, bias is miscalibration.
    """

    per_year: float = 4.0
    p_low: float = 0.35
    p_high: float = 0.65
    up: float = 0.15
    down: float = 0.15
    stated_slope: float = 1.0
    stated_bias: float = 0.0
    stated_noise: float = 0.0


@dataclass(frozen=True)
class StressWindow:
    """Volume falls to ``volume_mult`` of normal for ``length`` sessions from ``start``;
    every asset gaps by ``price_shock`` (simple return) at the start."""

    start: int
    length: int
    volume_mult: float = 0.2
    price_shock: float = 0.0


@dataclass(frozen=True)
class LiquiditySpec:
    adv_shares: float = 1_000_000.0  # mean daily volume, shares
    volume_vol: float = 0.25  # sd of log volume around its mean
    stress: tuple[StressWindow, ...] = ()
    stress_volume_drop: float = 0.0  # volume *= 1 - drop * L_t (stress level, StressCorrSpec)


@dataclass(frozen=True)
class MarketSpec:
    n_assets: int = 5
    n_days: int = 504
    start: str = "2031-01-01"  # synthetic business-day calendar, far from any real data
    cash_rate: float = 0.0  # annual, simple
    premium: float = 0.0  # annual expected factor excess return (overridden by regimes)
    factor_vol: float = 0.16
    beta: Vec = 1.0
    idio_vol: Vec = 0.20
    alpha: Vec = 0.0  # annual static expected excess return beyond beta * premium
    tails: Literal["normal", "t"] = "normal"
    t_dof: float = 4.0
    jump_prob: float = 0.0  # per asset per session, overnight
    jump_mean: float = 0.0  # mean of the log jump
    jump_vol: float = 0.0  # sd of the log jump
    common_jump_prob: float = 0.0  # market-wide overnight jump, same size distribution
    signal: SignalSpec | None = None
    events: EventSpec | None = None
    liquidity: LiquiditySpec = field(default_factory=LiquiditySpec)
    regimes: tuple[Regime, ...] = ()
    regime_jitter: int = 0  # each regime start after the first moves by U{-j..j}
    duplicates: tuple[tuple[int, int], ...] = ()  # (copy, source): identical assets
    regime_chain: RegimeChain | None = None  # Markov regimes; excludes ``regimes``
    vol: VolSpec | None = None  # volatility clustering and leverage effect
    stress_corr: StressCorrSpec | None = None  # correlations that rise with stress

    def __post_init__(self) -> None:
        if self.n_assets < 1 or self.n_days < 2:
            raise ValueError("need at least one asset and two sessions")
        if self.tails == "t" and self.t_dof <= 2:
            raise ValueError("t_dof must exceed 2 for a finite variance")
        for name in ("beta", "idio_vol", "alpha"):
            v = getattr(self, name)
            if isinstance(v, tuple) and len(v) != self.n_assets:
                raise ValueError(f"{name} has {len(v)} values for {self.n_assets} assets")
        if any(not (0 <= p <= 1) for p in (self.jump_prob, self.common_jump_prob)):
            raise ValueError("jump probabilities must lie in [0, 1]")
        starts = [r.start for r in self.regimes]
        if starts and (starts[0] != 0 or starts != sorted(starts) or len(set(starts)) != len(starts)):
            raise ValueError("regimes must start at 0 and have increasing starts")
        for c, s in self.duplicates:
            if not (0 <= c < self.n_assets and 0 <= s < self.n_assets) or c == s:
                raise ValueError(f"bad duplicate pair {(c, s)}")
        if len({c for c, _ in self.duplicates}) != len(self.duplicates):
            raise ValueError("an asset can copy only one source")
        if {c for c, _ in self.duplicates} & {s for _, s in self.duplicates}:
            raise ValueError("a copied asset cannot itself be a source")
        sig = self.signal
        if sig is not None and not (0 <= sig.persistence < 1):
            raise ValueError("signal persistence must lie in [0, 1)")
        if sig is not None and not (0 <= sig.noise_corr < 1):
            raise ValueError("signal noise_corr must lie in [0, 1)")
        if sig is not None and not (0 <= sig.edge_persistence < 1 and 0 <= sig.noise_persistence < 1):
            raise ValueError("edge_persistence and noise_persistence must lie in [0, 1)")
        if sig is not None and sig.edge_vol < 0:
            raise ValueError("edge_vol must be >= 0")
        if self.regime_chain is not None and self.regimes:
            raise ValueError("use either fixed regimes or a regime chain, not both")
        if not (0 <= self.liquidity.stress_volume_drop < 1):
            raise ValueError("stress_volume_drop must lie in [0, 1)")

    @property
    def names(self) -> list[str]:
        return [f"A{j:02d}" for j in range(self.n_assets)]


@dataclass
class Observable:
    open: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    cash_rate: pd.Series  # daily simple rate applied to cash each session
    forecast: pd.DataFrame | None  # f_t, known at the close of t, about session t+1
    events: pd.DataFrame  # columns asset, session, stated_p, up, down (schedule known ahead)


@dataclass
class Truth:
    mu: pd.DataFrame  # E[total return of session t | close t-1, parameters]
    components: dict[str, pd.DataFrame]  # cash, premium, alpha, predictive, gap (expected parts)
    shocks: dict[str, pd.DataFrame]  # factor, idio, gap (realized minus expected), stress
    beta: pd.Series
    latent: pd.DataFrame | None  # s_t
    coef: pd.Series  # loading k_t applied in session t (times the regime scale)
    regime: pd.Series  # regime number per session
    premium: pd.Series  # daily factor premium per session
    event_p: pd.DataFrame  # true p on event sessions, NaN elsewhere
    event_outcome: pd.DataFrame  # +1 up / -1 down on event sessions, NaN elsewhere
    clipped: int  # open-to-close returns floored at -99.9% (should be 0 in sane configs)
    coef_base: pd.Series | None = None  # scheduled loading x regime scale (without edge drift)
    cond_vol: pd.Series | None = None  # factor sd of session t (daily), known at its start
    stress_level: pd.Series | None = None  # L_t in [0, 1] (StressCorrSpec / stress windows)


@dataclass
class World:
    spec: MarketSpec
    seed: int
    path: int
    observable: Observable
    truth: Truth


def _vec(x: Vec, n: int) -> np.ndarray:
    return np.asarray(x, float) if isinstance(x, tuple) else np.full(n, float(x))


def _shocks(rng: np.random.Generator, shape, spec: MarketSpec) -> np.ndarray:
    if spec.tails == "normal":
        return rng.standard_normal(shape)
    nu = spec.t_dof
    return rng.standard_t(nu, shape) / math.sqrt(nu / (nu - 2.0))


def regime_path(spec: MarketSpec, seed: int, path: int) -> tuple[np.ndarray, ...]:
    """Daily premium, daily factor vol, signal scale and regime number per session.
    (``regime_noise_scale`` gives the forecast-noise scale per session.)"""
    T = spec.n_days
    if spec.regime_chain is not None:
        ch = spec.regime_chain
        regimes = list(ch.states)
        rng = stream(seed, "path", path, "regime_chain")
        u = rng.random(T)
        pick = rng.random(T)
        rid = np.empty(T, int)
        cur = ch.start_state
        n = len(regimes)
        for t in range(T):
            if t > 0 and u[t] < 1.0 / ch.mean_duration[cur]:
                others = [i for i in range(n) if i != cur]
                cur = others[min(int(pick[t] * len(others)), len(others) - 1)]
            rid[t] = cur
    else:
        regimes = list(spec.regimes) or [Regime(0, spec.premium)]
        starts = [r.start for r in regimes]
        if spec.regime_jitter and len(regimes) > 1:
            rng = stream(seed, "path", path, "regime")
            j = spec.regime_jitter
            starts = [0] + [int(np.clip(s + rng.integers(-j, j + 1), 1, T - 1)) for s in starts[1:]]
            starts = [starts[0], *np.maximum.accumulate(starts[1:]).tolist()]
        rid = np.zeros(T, int)
        for n, s in enumerate(starts):
            rid[s:] = n
    prem = np.array([regimes[n].premium for n in rid]) / YEAR
    vols = [spec.factor_vol if r.factor_vol is None else r.factor_vol for r in regimes]
    fvol = np.array([vols[n] for n in rid]) / math.sqrt(YEAR)
    scale = np.array([regimes[n].signal_scale for n in rid])
    return prem, fvol, scale, rid


def regime_noise_scale(spec: MarketSpec, rid: np.ndarray) -> np.ndarray:
    regimes = (
        list(spec.regime_chain.states) if spec.regime_chain else (list(spec.regimes) or [Regime(0, 0.0)])
    )
    return np.array([regimes[n].noise_scale for n in rid])


def gjr_variance(z: np.ndarray, v: VolSpec) -> np.ndarray:
    """Unit-mean GJR-GARCH variance multipliers h_t for shocks z (first axis = time).
    h_t depends on z_0..z_{t-1} only."""
    w = 1.0 - v.alpha - v.beta - v.gamma / 2.0
    h = np.empty_like(z, dtype=float)
    h[0] = 1.0
    for t in range(1, len(z)):
        zz = z[t - 1]
        h[t] = w + (v.alpha + v.gamma * (zz < 0)) * h[t - 1] * zz**2 + v.beta * h[t - 1]
    return h


def signal_coef(sig: SignalSpec, T: int) -> np.ndarray:
    """Loading k_t of the session-t return on s_{t-1} (before any regime scale)."""
    k = np.full(T, sig.coef_before, float)
    if sig.change_day is not None:
        d0 = int(sig.change_day)
        if sig.decay_days > 0:
            ramp = np.clip((np.arange(T) - d0 + 1) / sig.decay_days, 0.0, 1.0)
            k = sig.coef_before + (sig.coef_after - sig.coef_before) * ramp
        else:
            k[d0:] = sig.coef_after
    return k


def generate(spec: MarketSpec, seed: int, path: int) -> World:
    """Generate one path. Depends only on (spec, seed, path)."""
    T, m = spec.n_days, spec.n_assets
    idx = pd.bdate_range(spec.start, periods=T, name="session")
    names = spec.names
    rf = spec.cash_rate / YEAR
    beta = _vec(spec.beta, m)
    ivol = _vec(spec.idio_vol, m) / math.sqrt(YEAR)
    alpha = _vec(spec.alpha, m) / YEAR
    prem, fvol, kscale, rid = regime_path(spec, seed, path)

    zf = _shocks(stream(seed, "path", path, "factor"), T, spec)
    zi = _shocks(stream(seed, "path", path, "idio"), (T, m), spec)
    hf = gjr_variance(zf, spec.vol) if spec.vol is not None else np.ones(T)
    fsd = fvol * np.sqrt(hf)  # factor sd of session t, known at its start
    factor_shock = (fsd * zf)[:, None] * beta[None, :]
    # stress level L_t: stress windows, and conditional factor vol relative to the base vol
    level = np.zeros(T)
    sc = spec.stress_corr
    if sc is not None:
        rel = fsd / (spec.factor_vol / math.sqrt(YEAR)) if spec.factor_vol > 0 else np.zeros(T)
        level = np.clip((rel - sc.vol_low) / (sc.vol_high - sc.vol_low), 0.0, 1.0)
    for w_ in spec.liquidity.stress:
        level[w_.start : w_.start + w_.length] = 1.0
    zi_eff = zi
    if spec.vol is not None and spec.vol.idio:
        zi_eff = np.sqrt(gjr_variance(zi, spec.vol)) * zi
    if sc is not None:
        zc = _shocks(stream(seed, "path", path, "stress_common"), T, spec)
        c = sc.extra_corr * level
        zi_eff = np.sqrt(1.0 - c)[:, None] * zi_eff + np.sqrt(c)[:, None] * zc[:, None]
    idio_shock = ivol[None, :] * zi_eff

    latent = None
    pred = np.zeros((T, m))
    coef = np.zeros(T)
    coef_base = np.zeros(T)
    forecast = None
    sig = spec.signal
    if sig is not None:
        rs = stream(seed, "path", path, "signal")
        e = rs.standard_normal((T, m))
        s = np.empty((T, m))
        s[0] = sig.pred_vol * e[0]
        innov = sig.pred_vol * math.sqrt(1.0 - sig.persistence**2)
        for t in range(1, T):
            s[t] = sig.persistence * s[t - 1] + innov * e[t]
        coef_base = signal_coef(sig, T) * kscale
        coef = coef_base
        if sig.edge_vol > 0:
            re_ = stream(seed, "path", path, "edge").standard_normal(T)
            d = np.empty(T)
            d[0] = sig.edge_vol * re_[0]
            q = sig.edge_persistence
            for t in range(1, T):
                d[t] = q * d[t - 1] + sig.edge_vol * math.sqrt(1.0 - q * q) * re_[t]
            coef = coef_base + d
        pred[1:] = coef[1:, None] * s[:-1]
        rn = stream(seed, "path", path, "forecast")
        common = rn.standard_normal(T)[:, None]
        own = rn.standard_normal((T, m))
        rho = sig.noise_corr
        innov_n = math.sqrt(rho) * common + math.sqrt(1.0 - rho) * own
        qn = sig.noise_persistence
        if qn > 0:
            z = np.empty_like(innov_n)
            z[0] = innov_n[0]
            for t in range(1, T):
                z[t] = qn * z[t - 1] + math.sqrt(1.0 - qn * qn) * innov_n[t]
            innov_n = z
        nscale = regime_noise_scale(spec, rid)[:, None]
        noise = sig.noise_ratio * sig.pred_vol * nscale * innov_n
        latent = s
        forecast = s + noise

    base = rf + beta[None, :] * prem[:, None] + alpha[None, :]
    r = base + pred + factor_shock + idio_shock
    clipped = int((r < -0.999).sum())
    r = np.maximum(r, -0.999)

    # overnight gaps: jumps, common jumps, stress shocks, events
    rj = stream(seed, "path", path, "jumps")
    gap = np.zeros((T, m))
    gap_exp = np.zeros((T, m))
    ej = math.exp(spec.jump_mean + 0.5 * spec.jump_vol**2) - 1.0
    if spec.jump_prob > 0:
        hit = rj.random((T, m)) < spec.jump_prob
        size = np.exp(spec.jump_mean + spec.jump_vol * rj.standard_normal((T, m))) - 1.0
        gap = np.where(hit, size, 0.0)
        gap_exp += spec.jump_prob * ej
    if spec.common_jump_prob > 0:
        rc = stream(seed, "path", path, "common_jumps")
        hit = rc.random(T) < spec.common_jump_prob
        size = np.exp(spec.jump_mean + spec.jump_vol * rc.standard_normal(T)) - 1.0
        g = np.where(hit, size, 0.0)[:, None]
        gap = (1 + gap) * (1 + g) - 1
        gap_exp = (1 + gap_exp) * (1 + spec.common_jump_prob * ej) - 1
    stress_gap = np.zeros(T)
    for w in spec.liquidity.stress:
        if 0 < w.start < T:
            stress_gap[w.start] = (1 + stress_gap[w.start]) * (1 + w.price_shock) - 1
    gap = (1 + gap) * (1 + stress_gap[:, None]) - 1

    event_p = np.full((T, m), np.nan)
    outcome = np.full((T, m), np.nan)
    ev_rows: list[dict] = []
    ev = spec.events
    if ev is not None:
        re_ = stream(seed, "path", path, "events")
        on = re_.random((T, m)) < ev.per_year / YEAR
        on[0] = False
        p = re_.uniform(ev.p_low, ev.p_high, (T, m))
        u = re_.random((T, m))
        noise = re_.standard_normal((T, m)) * ev.stated_noise
        up = u < p
        g = np.where(up, ev.up, -ev.down)
        stated = np.clip(0.5 + ev.stated_slope * (p - 0.5) + ev.stated_bias + noise, 0.01, 0.99)
        event_p = np.where(on, p, np.nan)
        outcome = np.where(on, np.where(up, 1.0, -1.0), np.nan)
        gap = np.where(on, (1 + gap) * (1 + g) - 1, gap)
        gap_exp = np.where(on, (1 + gap_exp) * (1 + p * ev.up - (1 - p) * ev.down) - 1, gap_exp)
        for t, j in zip(*np.nonzero(on), strict=True):
            ev_rows.append(
                {
                    "asset": names[j],
                    "session": idx[t],
                    "stated_p": float(stated[t, j]),
                    "up": ev.up,
                    "down": ev.down,
                }
            )

    # volume
    liq = spec.liquidity
    rv = stream(seed, "path", path, "volume")
    vol = liq.adv_shares * np.exp(liq.volume_vol * rv.standard_normal((T, m)) - 0.5 * liq.volume_vol**2)
    mult = np.ones(T)
    for w in liq.stress:
        mult[w.start : w.start + w.length] *= w.volume_mult
    vol = vol * mult[:, None]
    if liq.stress_volume_drop:
        vol = vol * (1.0 - liq.stress_volume_drop * level)[:, None]

    gap[0] = 0.0
    r[0] = 0.0
    arrays = [r, gap, gap_exp, pred, factor_shock, idio_shock, vol, event_p, outcome]
    if latent is not None:
        arrays += [latent, forecast]
    for c, s in spec.duplicates:
        for a in arrays:
            a[:, c] = a[:, s]
        alpha[c], beta[c] = alpha[s], beta[s]
        ev_rows = [x for x in ev_rows if x["asset"] != names[c]] + [
            dict(x, asset=names[c]) for x in ev_rows if x["asset"] == names[s]
        ]
    base = rf + beta[None, :] * prem[:, None] + alpha[None, :]

    growth = (1 + gap) * (1 + r)
    close = 100.0 * np.cumprod(growth, axis=0)
    open_ = np.empty_like(close)
    open_[0] = 100.0
    open_[1:] = close[:-1] * (1 + gap[1:])

    exp_r = base + pred
    mu = (1 + gap_exp) * (1 + exp_r) - 1
    mu[0] = 0.0
    df = lambda a: pd.DataFrame(a, index=idx, columns=names)  # noqa: E731
    comps = {
        "cash": df(np.full((T, m), rf)),
        "premium": df(beta[None, :] * prem[:, None] * np.ones((T, m))),
        "alpha": df(np.tile(alpha, (T, 1))),
        "predictive": df(pred),
        "gap": df(gap_exp),
    }
    for v in comps.values():
        v.iloc[0] = 0.0
    shocks = {
        "factor": df(factor_shock),
        "idio": df(idio_shock),
        "gap": df(gap - gap_exp),
        "stress": pd.Series(stress_gap, index=idx),
    }
    events = pd.DataFrame(ev_rows, columns=["asset", "session", "stated_p", "up", "down"])
    if len(events):
        events = events.sort_values(["session", "asset"], kind="stable").reset_index(drop=True)
    obs = Observable(
        open=df(open_),
        close=df(close),
        volume=df(vol),
        cash_rate=pd.Series(rf, index=idx, name="cash_rate"),
        forecast=df(forecast) if forecast is not None else None,
        events=events,
    )
    truth = Truth(
        mu=df(mu),
        components=comps,
        shocks=shocks,
        beta=pd.Series(beta, index=names),
        latent=df(latent) if latent is not None else None,
        coef=pd.Series(coef, index=idx),
        regime=pd.Series(rid, index=idx),
        premium=pd.Series(prem, index=idx),
        event_p=df(event_p),
        event_outcome=df(outcome),
        clipped=clipped,
        coef_base=pd.Series(coef_base, index=idx),
        cond_vol=pd.Series(fsd, index=idx),
        stress_level=pd.Series(level, index=idx),
    )
    return World(spec=spec, seed=seed, path=path, observable=obs, truth=truth)


def theoretical_ic(spec: MarketSpec, k: float = 1.0) -> float:
    """Correlation between f_t and the open-to-close return of t+1 for one asset, in the
    stationary state with loading k, normal tails and no gaps (for calibration checks)."""
    sig = spec.signal
    if sig is None:
        return 0.0
    sv = sig.pred_vol**2
    nv = (sig.noise_ratio * sig.pred_vol) ** 2
    beta = _vec(spec.beta, spec.n_assets)[0]
    ivol = _vec(spec.idio_vol, spec.n_assets)[0] / math.sqrt(YEAR)
    rv = (beta * spec.factor_vol / math.sqrt(YEAR)) ** 2 + ivol**2 + k**2 * sv
    return k * sv / math.sqrt((sv + nv) * rv)
