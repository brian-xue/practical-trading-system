"""Single-asset synthetic markets for Phase 4 Experiment 3 (dip buying, grids, inventory).

Log price = fundamental + deviation + episode overlay::

    log P_t = F_t + X_t + O_t

* ``F`` (fundamental, permanent): drift ``rf + mu_s`` (arithmetic, per year) minus half the
  variance, a diffusion with constant, GJR-GARCH or regime-dependent volatility, optional
  Student-t shocks, an optional latent AR(1) trend (momentum) and permanent log jumps (structural
  breaks, overnight). ``mu_s`` is the *excess* arithmetic drift over cash of the hidden state s.
* ``X`` (deviation, transient): AR(1) ``X_t = phi_s X_{t-1} + sx_s eta_t``. ``phi < 1`` is mean
  reversion with half-life ``-ln 2 / ln phi`` around the fundamental; ``phi = 1`` ("no reversion")
  keeps the same shocks as a random walk; that is the same-shock counterfactual used to measure
  how much of a gain comes from reversion.
* ``O`` (episode overlay): deterministic shapes (V-shaped crash, temporary bear, slow decline,
  repeated false recoveries) started at a random session per path; ``recover=None`` makes the fall
  permanent. A fall can happen inside the session (intraday) or in one overnight gap.

A hidden Markov chain (or a deterministic schedule) selects the state s of each session: its
drift, volatility multiplier, deviation half-life and innovation, momentum, and an optional
permanent log jump when the state is entered. Group E environments use the hidden chain.

Observable: ``open``, ``close`` (stale and untradable during a suspension), ``tradable``,
``spread_mult`` (wider spreads in deep drawdowns when ``liquidity`` > 0; for an opening fill it
uses only the open and earlier closes) and the delisting session.
Hidden (diagnostics only, never read by an implementable policy): state, fundamental, deviation,
the expected next-session excess return and the deviation parameters (``Truth``).

Price conventions (see MATH_FOUNDATIONS in docs/phase4/exp3):
``mu = 0`` with ``rf > 0`` is a *discounted* martingale (no excess return over cash);
``mu = -rf`` is a martingale in the price itself; ``mu = sigma^2 / 2 - rf`` is zero log drift.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import numpy as np

YEAR = 252


@dataclass(frozen=True)
class State:
    mu: float = 0.06  # excess arithmetic drift over cash, per year
    vol: float = 1.0  # multiplier on the fundamental volatility
    x_hl: float | None = None  # deviation half-life in sessions; None: no reversion (phi = 1)
    x_vol: float = 0.0  # annualised volatility of deviation innovations
    trend: tuple[float, float] | None = None  # momentum (phi, share r2 of daily variance)
    entry_jump: float = 0.0  # permanent log jump to F when the state is entered


@dataclass(frozen=True)
class Overlay:
    """Deterministic log-price shape added at a random start in ``start`` (fractions of path).

    ``kind``: ``v`` (fall ``depth`` over ``fall`` sessions, recover over ``recover``; None = no
    recovery), ``slow`` (linear decline of ``depth`` over ``fall`` sessions, permanent),
    ``false`` (``legs`` falls of depth/legs each, each followed by a bounce of ``bounce`` x leg,
    permanent net loss of depth x (1 - bounce) / ... see ``_shape``). ``overnight`` puts each
    falling leg into one overnight gap. ``rate`` > 0 makes starts Poisson (per year) instead."""

    kind: str = "v"
    depth: float = 0.30
    fall: int = 20
    recover: int | None = 60
    legs: int = 3
    bounce: float = 0.6
    start: tuple[float, float] = (0.2, 0.7)
    rate: float = 0.0
    overnight: bool = False


@dataclass(frozen=True)
class Env3Spec:
    name: str
    n_days: int = 252 + 10 * YEAR
    rf: float = 0.02
    f_vol: float = 0.18  # annual volatility of the fundamental (state vol multiplier applies)
    overnight: float = 0.25  # share of diffusion variance overnight
    tails_dof: float | None = None
    garch: tuple[float, float, float] | None = None  # GJR (alpha, beta, gamma), daily
    states: tuple[State, ...] = (State(),)
    trans: tuple[tuple[float, ...], ...] | None = None  # daily Markov transition matrix
    schedule: tuple[tuple[float, int], ...] | None = None  # (fraction of path, state) switches
    start_state: int | None = None  # None: drawn from the stationary distribution
    breaks: tuple[float, float, float] | None = None  # Poisson permanent jumps (rate/yr, mean, sd)
    overlays: tuple[Overlay, ...] = ()
    suspension: tuple[float, int] | None = None  # (rate per year, length in sessions)
    liquidity: float = 0.0  # spread multiplier rises by this much at a 50% drawdown
    delist: tuple[float, float] | None = None  # (probability over the path, price fraction left)

    def key(self) -> dict:
        return asdict(self)


@dataclass
class Market:
    open: np.ndarray  # (P, T) observed
    close: np.ndarray  # (P, T) observed
    sig_id: np.ndarray  # (P, T) daily intraday log-vol (for the intraday bridge)
    tradable: np.ndarray  # (P, T) bool
    spread_mult: np.ndarray  # (P, T) for orders filled at the open of t (causal at that open)
    delist_t: np.ndarray  # (P,) session of delisting, -1 if none
    rf_d: float
    seed: int
    spec_name: str
    truth: Truth | None = None
    spread_close: np.ndarray | None = None  # (P, T) known at the close of t (liquidation value)

    @property
    def shape(self) -> tuple[int, int]:
        return self.close.shape


@dataclass
class Truth:
    state: np.ndarray  # (P, T) int8 hidden state
    F: np.ndarray  # (P, T) fundamental (log)
    X: np.ndarray  # (P, T) deviation (log)
    phi: np.ndarray  # (P, T) deviation AR coefficient in force for the step t -> t+1
    exp_excess: np.ndarray  # (P, T) E[log return t -> t+1 | hidden] - rf, per session (approx.)
    var_d: np.ndarray  # (P, T) daily variance of the next log return (diffusion + deviation)
    meta: dict = field(default_factory=dict)


def _shocks(rng, shape, dof):
    if dof is None:
        return rng.standard_normal(shape)
    z = rng.standard_t(dof, size=shape)
    return z / math.sqrt(dof / (dof - 2.0))


def _phi(hl):
    return 1.0 if hl is None else 0.5 ** (1.0 / hl)


def stationary_sd(hl, x_vol):
    """Stationary standard deviation of the AR(1) deviation X for half-life ``hl`` (sessions) and
    annualised innovation volatility ``x_vol``: sigma_X = x_vol / sqrt(252 (1 - phi^2)).

    ``State.x_vol`` is the innovation volatility, not sigma_X (added 2026-12-28, correction round:
    several v1 reports read x_vol as sigma_X). With no reversion (hl None) X is a random walk and
    has no stationary deviation: returns inf for x_vol > 0."""
    phi = _phi(hl)
    if phi >= 1.0:
        return math.inf if x_vol > 0 else 0.0
    return x_vol / math.sqrt(YEAR * (1.0 - phi * phi))


def innovation_vol(hl, sigma_x):
    """Inverse of ``stationary_sd``: the innovation volatility that gives stationary SD ``sigma_x``."""
    phi = _phi(hl)
    if phi >= 1.0:
        raise ValueError("no stationary deviation without mean reversion")
    return sigma_x * math.sqrt(YEAR * (1.0 - phi * phi))


def implied_autocorr(hl, sigma_x, f_vol, k):
    """First-order autocorrelation of non-overlapping k-session log returns when log price =
    random-walk fundamental (annual vol ``f_vol``) + AR(1) deviation with stationary SD ``sigma_x``:
    -sigma_x^2 (1 - phi^k)^2 / (k f_vol^2 / 252 + 2 sigma_x^2 (1 - phi^k)). Drift ignored."""
    a = 1.0 - _phi(hl) ** k
    return -(sigma_x**2) * a * a / (k * f_vol**2 / YEAR + 2.0 * sigma_x**2 * a)


def _states_path(spec: Env3Spec, rng, P, T) -> np.ndarray:
    K = len(spec.states)
    st = np.zeros((P, T), dtype=np.int8)
    if spec.schedule is not None:
        cur = np.full(P, spec.start_state or 0)
        sw = sorted(spec.schedule)
        tt = 0
        for frac, s in sw:
            t1 = int(frac * T)
            st[:, tt:t1] = cur[:, None]
            cur = np.full(P, s)
            tt = t1
        st[:, tt:] = cur[:, None]
        return st
    if K == 1 or spec.trans is None:
        return st
    Q = np.asarray(spec.trans, float)
    if Q.shape != (K, K) or not np.allclose(Q.sum(1), 1.0):
        raise ValueError("bad transition matrix")
    if spec.start_state is None:
        w, v = np.linalg.eig(Q.T)
        pi = np.real(v[:, np.argmin(np.abs(w - 1))])
        pi = pi / pi.sum()
        cur = rng.choice(K, size=P, p=pi)
    else:
        cur = np.full(P, spec.start_state)
    cum = np.cumsum(Q, axis=1)
    u = rng.random((P, T))
    for t in range(T):
        if t > 0:
            cur = (u[:, t, None] > cum[cur]).sum(1)
            cur = np.minimum(cur, K - 1)
        st[:, t] = cur
    return st


def _shape(o: Overlay) -> np.ndarray:
    """Cumulative log overlay (relative to start), length = episode length + 1 (last = final)."""
    if o.kind == "v":
        f = np.linspace(0, -o.depth, o.fall + 1)
        if o.recover is None:
            return f
        r = np.linspace(-o.depth, 0, o.recover + 1)[1:]
        return np.concatenate([f, r])
    if o.kind == "slow":
        return np.linspace(0, -o.depth, o.fall + 1)
    if o.kind == "false":
        leg = o.depth / max(1e-9, o.legs * (1 - o.bounce) + o.bounce)  # net = depth
        seg_f = max(1, o.fall // o.legs)
        seg_b = max(1, seg_f)
        out = [0.0]
        lvl = 0.0
        for i in range(o.legs):
            out += list(np.linspace(lvl, lvl - leg, seg_f + 1)[1:])
            lvl -= leg
            if i < o.legs - 1:
                out += list(np.linspace(lvl, lvl + o.bounce * leg, seg_b + 1)[1:])
                lvl += o.bounce * leg
        if o.recover is not None:
            out += list(np.linspace(lvl, 0.0, o.recover + 1)[1:])
        return np.asarray(out)
    if o.kind == "bear":  # temporary bear: slow fall then slow recovery
        f = np.linspace(0, -o.depth, o.fall + 1)
        r = np.linspace(-o.depth, 0, (o.recover or o.fall) + 1)[1:]
        return np.concatenate([f, r])
    raise ValueError(f"unknown overlay {o.kind}")


def generate(spec: Env3Spec, seed: int, paths: int, with_truth: bool = True) -> Market:
    """Draw ``paths`` independent paths. Deterministic in (spec, seed, paths).

    The random streams are drawn in a fixed order that does not depend on the deviation
    half-lives, so two specs that differ only in ``x_hl`` share every shock (same-shock
    counterfactual)."""
    P, T = int(paths), int(spec.n_days)
    rng = np.random.default_rng([int(seed), 20261228])
    K = len(spec.states)
    st = _states_path(spec, rng, P, T)
    e_on = _shocks(rng, (P, T), spec.tails_dof)
    e_id = _shocks(rng, (P, T), spec.tails_dof)
    eta = rng.standard_normal((P, T))  # deviation shocks
    eta_tr = rng.standard_normal((P, T))  # momentum shocks
    x0 = rng.standard_normal(P)
    m0 = rng.standard_normal(P)
    u_brk = rng.random((P, T))
    z_brk = rng.standard_normal((P, T))
    u_ov = rng.random((P, len(spec.overlays), T))
    u_susp = rng.random((P, T))
    u_del = rng.random(P)
    t_del = rng.integers(int(0.2 * T), T - 1, size=P)

    mu = np.array([s.mu for s in spec.states])
    vm = np.array([s.vol for s in spec.states])
    ph = np.array([_phi(s.x_hl) for s in spec.states])
    sx = np.array([s.x_vol for s in spec.states]) / math.sqrt(YEAR)
    jump_in = np.array([s.entry_jump for s in spec.states])

    v0 = spec.f_vol**2 / YEAR
    var = (vm[st] ** 2) * v0
    on, idd = math.sqrt(spec.overnight), math.sqrt(1 - spec.overnight)
    if spec.garch is not None:
        a, b, g = spec.garch
        omega = 1.0 - a - b - 0.5 * g
        if omega <= 0:
            raise ValueError("GARCH not covariance stationary")
        h = np.ones(P)
        u_tot = on * e_on + idd * e_id
        for t in range(T):
            var[:, t] = var[:, t] * h
            x = u_tot[:, t] * np.sqrt(h)
            h = omega + (a + g * (x < 0)) * x * x + b * h

    # momentum latent drift per state (only in states with a trend)
    mom = np.zeros((P, T))
    if any(s.trend for s in spec.states):
        tphi = np.array([(s.trend or (0.0, 0.0))[0] for s in spec.states])
        tr2 = np.array([(s.trend or (0.0, 0.0))[1] for s in spec.states])
        x = m0 * 0.0
        for t in range(T):
            p_, r2 = tphi[st[:, t]], tr2[st[:, t]]
            sd = np.sqrt(r2 / np.maximum(1e-12, 1 - r2) * var[:, t])
            x = np.where(r2 > 0, p_ * x + sd * np.sqrt(1 - p_**2) * eta_tr[:, t], 0.0)
            mom[:, t] = x

    # deviation AR(1)
    X = np.zeros((P, T))
    phi_t = ph[st]
    sx_t = sx[st]
    s0 = sx_t[:, 0] / np.sqrt(np.maximum(1e-12, 1 - phi_t[:, 0] ** 2))
    xcur = np.where(phi_t[:, 0] < 1, x0 * s0, 0.0)
    X[:, 0] = xcur
    for t in range(1, T):
        xcur = phi_t[:, t] * xcur + sx_t[:, t] * eta[:, t]
        X[:, t] = xcur

    # fundamental increments
    rf_d = spec.rf / YEAR
    drift_f = rf_d + mu[st] / YEAR - 0.5 * var + mom
    jumps = np.zeros((P, T))
    entered = np.zeros((P, T), dtype=bool)
    entered[:, 1:] = st[:, 1:] != st[:, :-1]
    if np.any(jump_in != 0):
        jumps += np.where(entered, jump_in[st], 0.0)
    if spec.breaks is not None:
        rate, jm, js = spec.breaks
        hit = u_brk < rate / YEAR
        jumps += np.where(hit, jm + js * z_brk, 0.0)

    # overlays
    O_on = np.zeros((P, T))
    O_id = np.zeros((P, T))
    for k, ov in enumerate(spec.overlays):
        shp = _shape(ov)
        inc = np.diff(shp)
        L = len(inc)
        if ov.rate > 0:
            starts_mask = u_ov[:, k, :] < ov.rate / YEAR
        else:
            lo, hi = ov.start
            s0i = (lo + (hi - lo) * u_ov[:, k, 0]) * T
            starts_mask = np.zeros((P, T), dtype=bool)
            starts_mask[np.arange(P), np.clip(s0i.astype(int), 1, T - 1)] = True
        for p in range(P):
            idx = np.flatnonzero(starts_mask[p])
            t_free = 0
            for t0 in idx:
                if t0 < t_free or t0 < 1:
                    continue
                t1 = min(T, t0 + L)
                seg = inc[: t1 - t0]
                if ov.overnight:
                    neg = seg < 0
                    O_on[p, t0:t1] += np.where(neg, seg, 0.0)
                    O_id[p, t0:t1] += np.where(neg, 0.0, seg)
                else:
                    O_id[p, t0:t1] += seg
                t_free = t0 + L
    # assemble log returns
    dX = np.zeros((P, T))
    dX[:, 1:] = X[:, 1:] - X[:, :-1]
    sd = np.sqrt(var)
    r_on = drift_f * spec.overnight + sd * on * e_on + jumps + O_on
    r_id = drift_f * (1 - spec.overnight) + sd * idd * e_id + dX + O_id
    r_on[:, 0] = 0.0
    r_id[:, 0] = 0.0
    logc = np.cumsum(r_on + r_id, axis=1) + X[:, :1]  # log(P/100) = F + X, F_0 = 0
    close = 100.0 * np.exp(logc)
    open_ = np.empty_like(close)
    open_[:, 0] = close[:, 0]
    open_[:, 1:] = close[:, :-1] * np.exp(r_on[:, 1:])
    sig_id = np.sqrt(var * (1 - spec.overnight) + sx_t**2)

    tradable = np.ones((P, T), dtype=bool)
    if spec.suspension is not None:
        rate, length = spec.suspension
        st_mask = u_susp < rate / YEAR
        for p in np.flatnonzero(st_mask.any(1)):
            for t0 in np.flatnonzero(st_mask[p]):
                tradable[p, t0 : min(T, t0 + length)] = False
        tradable[:, :2] = True
    delist_t = np.full(P, -1)
    if spec.delist is not None:
        prob, frac = spec.delist
        hit = u_del < prob
        delist_t = np.where(hit, t_del, -1)
        for p in np.flatnonzero(hit):
            t0 = delist_t[p]
            lvl = close[p, t0 - 1] * frac
            open_[p, t0:] = lvl
            close[p, t0:] = lvl
            tradable[p, t0 + 1 :] = False

    # observed prices: stale during suspensions (the latent path continues)
    if not tradable.all():
        oc, oo = close.copy(), open_.copy()
        for p in np.flatnonzero(~tradable.all(1)):
            for t in np.flatnonzero(~tradable[p]):
                oc[p, t] = oc[p, t - 1]
                oo[p, t] = oc[p, t - 1]
        close, open_ = oc, oo

    spread, spread_close = liquidity_spread(open_, close, spec.liquidity)

    truth = None
    if with_truth:
        phi_next = np.empty_like(phi_t)
        phi_next[:, :-1] = phi_t[:, 1:]
        phi_next[:, -1] = phi_t[:, -1]
        mu_next = np.empty((P, T))
        mu_next[:, :-1] = mu[st[:, 1:]] / YEAR
        mu_next[:, -1] = mu[st[:, -1]] / YEAR
        var_next = np.empty((P, T))
        var_next[:, :-1] = var[:, 1:] + sx_t[:, 1:] ** 2
        var_next[:, -1] = var[:, -1] + sx_t[:, -1] ** 2
        exp_ex = mu_next + mom + (phi_next - 1.0) * X  # excess arithmetic, approx.
        truth = Truth(
            state=st,
            F=logc - X,  # includes overlays, jumps and momentum
            X=X,
            phi=phi_next,
            exp_excess=exp_ex,
            var_d=var_next,
            meta={"K": K},
        )
    return Market(
        open=open_,
        close=close,
        sig_id=sig_id,
        tradable=tradable,
        spread_mult=spread,
        spread_close=spread_close,
        delist_t=delist_t,
        rf_d=rf_d,
        seed=int(seed),
        spec_name=spec.name,
        truth=truth,
    )


def liquidity_spread(open_: np.ndarray, close: np.ndarray, liquidity: float):
    """Spread multipliers (opening fill, closing valuation) that widen in deep drawdowns.

    v2 (2026-12-28): the multiplier for an order filled at the open of t uses only what is known
    at that open: the opening price against the peak of the closes through t - 1 (and the open
    itself). v1 used the drawdown at the close of t, so the opening cost depended on the
    session's later closing price (look-ahead). The closing multiplier (drawdown at the close of
    t) is used only to value a liquidation at the final close.
    """
    P, T = close.shape
    if liquidity <= 0:
        return np.ones((P, T)), np.ones((P, T))
    peak_c = np.maximum.accumulate(close, axis=1)
    prev_peak = np.empty_like(peak_c)
    prev_peak[:, 0] = open_[:, 0]
    prev_peak[:, 1:] = peak_c[:, :-1]
    dd_open = 1 - open_ / np.maximum(prev_peak, open_)
    dd_close = 1 - close / peak_c

    def f(dd):
        return 1.0 + liquidity * np.clip((dd - 0.1) / 0.4, 0.0, 1.0)

    return f(dd_open), f(dd_close)


def with_hl(spec: Env3Spec, hl: float | None, name: str | None = None) -> Env3Spec:
    """Same spec with every state's deviation half-life replaced (same shocks)."""
    from dataclasses import replace

    sts = tuple(replace(s, x_hl=hl) for s in spec.states)
    return replace(spec, states=sts, name=name or f"{spec.name}_hl{hl}")
