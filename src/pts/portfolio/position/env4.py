"""Markets, cash-flow schedules and synthetic signals for Phase 4 Experiment 4.

* Single-asset markets come from the Experiment 3 generator (:mod:`env3`) and are adapted to the
  multi-asset container :class:`cashflow.MMarket` with N = 1 (:func:`from_env3`).
* Multi-asset markets (:class:`MultiSpec`): correlated log-normal assets with an optional hidden
  Markov regime that changes correlations, volatilities and drifts, optional common jumps and
  Student-t shocks. The default asset set is a synthetic analogue of SPY / EFA / IEF / GLD; its
  numbers are illustrative assumptions, not estimates from market data.
* Flow schedules: lump sum, recurring monthly contributions, mixed, and uncertain income
  (variable pay, job loss whose hazard rises in a market drawdown, liquidity shocks paid first
  from an emergency fund that sits outside the investment account). Income depends only on the
  market up to the payment date, and every policy on a path sees the same flows.
* Signals: an observable noisy signal of the hidden regime (accuracy, lag, error persistence) or
  of the hidden valuation deviation (noise ratio), drawn from a stream independent of prices so
  the same prices are paired across signal qualities.

Cash rate and inflation: ``rf`` (annual) is the cash rate; ``inflation`` (annual) builds the price
index used for real wealth. Neither is observed with error.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.stats import norm

from . import env3 as E3
from .cashflow import MONTH, YEAR, MMarket

# ----------------------------------------------------------------------------- single asset


def from_env3(mk: E3.Market, inflation: float = 0.0, warmup: int = 252, rf: float | None = None) -> MMarket:
    """Adapt an Experiment 3 market to the cash-flow container (N = 1)."""
    _P, T = mk.close.shape
    if np.any(np.abs(np.asarray(mk.spread_mult) - 1.0) > 1e-12):
        raise ValueError("from_env3: path-dependent spreads (liquidity) are not carried over")
    rf_d = np.full(T, mk.rf_d if rf is None else rf / YEAR)
    cpi = _cpi(T, inflation, warmup)
    tr = {}
    if mk.truth is not None:
        tr = {"state": mk.truth.state, "X": mk.truth.X, "exp_excess": mk.truth.exp_excess}
    return MMarket(
        open=mk.open[:, None, :],
        close=mk.close[:, None, :],
        tradable=mk.tradable[:, None, :].copy(),
        rf_d=rf_d,
        cpi=cpi,
        names=("A",),
        seed=mk.seed,
        spec_name=mk.spec_name,
        spread_fac=np.ones(1),
        cov_ann=None,
        truth=tr,
    )


def _cpi(T: int, inflation: float, warmup: int) -> np.ndarray:
    t0 = warmup - 1
    k = np.arange(T) - t0
    return (1.0 + inflation) ** (k / YEAR)


def apply_closures(mm: MMarket, per_year: float = 9.0, seed: int = 0, warmup: int = 252) -> MMarket:
    """Close the whole market on random sessions (holidays): nothing trades, the observed open
    and close stay at the previous close, the latent move arrives at the next open. Same
    sessions on every path (a calendar)."""
    rng = np.random.default_rng([seed, 4401])
    _P, _N, T = mm.close.shape
    closed = rng.random(T) < per_year / YEAR
    closed[: warmup + 1] = False
    o, c = mm.open.copy(), mm.close.copy()
    for t in np.flatnonzero(closed):
        c[:, :, t] = c[:, :, t - 1]
        o[:, :, t] = c[:, :, t - 1]
    trd = mm.tradable.copy()
    trd[:, :, closed] = False
    out = MMarket(**{**mm.__dict__, "open": o, "close": c, "tradable": trd})
    out.truth = dict(mm.truth)
    out.truth["closed"] = closed
    return out


# ----------------------------------------------------------------------------- multi asset


@dataclass(frozen=True)
class MAsset:
    name: str
    mu: float  # excess arithmetic drift over cash, per year
    vol: float
    spread_fac: float = 1.0


@dataclass(frozen=True)
class Regime:
    corr: tuple[tuple[float, ...], ...] | None = None  # None: the base correlation
    vol_mult: tuple[float, ...] | None = None
    mu_add: tuple[float, ...] | None = None


@dataclass(frozen=True)
class MultiSpec:
    name: str
    assets: tuple[MAsset, ...]
    corr: tuple[tuple[float, ...], ...]
    n_days: int = 252 + 10 * YEAR
    rf: float = 0.02
    inflation: float = 0.025
    overnight: float = 0.25
    tails_dof: float | None = None
    regimes: tuple[Regime, ...] = ()
    trans: tuple[tuple[float, ...], ...] | None = None  # daily Markov matrix over (base,)+regimes
    common_jump: tuple[float, float, float] | None = None  # (rate/yr, mean log jump, sd)
    jump_beta: tuple[float, ...] | None = None  # exposure of each asset to the common jump


SPY_EFA_IEF_GLD = (
    MAsset("EQ_US", 0.050, 0.16, 1.0),
    MAsset("EQ_INTL", 0.035, 0.18, 1.5),
    MAsset("BOND", 0.010, 0.06, 1.0),
    MAsset("GOLD", 0.020, 0.15, 1.5),
)
CORR4 = (
    (1.00, 0.85, -0.20, 0.05),
    (0.85, 1.00, -0.15, 0.15),
    (-0.20, -0.15, 1.00, 0.30),
    (0.05, 0.15, 0.30, 1.00),
)
CORR4_INFL = (  # stock-bond correlation turns positive, gold decouples
    (1.00, 0.90, 0.50, 0.00),
    (0.90, 1.00, 0.45, 0.10),
    (0.50, 0.45, 1.00, 0.10),
    (0.00, 0.10, 0.10, 1.00),
)


def cov_of(spec: MultiSpec, regime: Regime | None = None) -> np.ndarray:
    v = np.array([a.vol for a in spec.assets])
    C = np.asarray(spec.corr, float)
    if regime is not None:
        if regime.corr is not None:
            C = np.asarray(regime.corr, float)
        if regime.vol_mult is not None:
            v = v * np.asarray(regime.vol_mult, float)
    return C * np.outer(v, v)


def generate_multi(spec: MultiSpec, seed: int, paths: int, warmup: int = 252) -> MMarket:
    """Correlated multi-asset paths. Deterministic in (spec, seed, paths)."""
    P, T, N = int(paths), int(spec.n_days), len(spec.assets)
    rng = np.random.default_rng([int(seed), 20261228, 4])
    K = 1 + len(spec.regimes)
    # regime path
    st = np.zeros((P, T), dtype=np.int8)
    if K > 1 and spec.trans is not None:
        Q = np.asarray(spec.trans, float)
        w, v = np.linalg.eig(Q.T)
        pi = np.real(v[:, np.argmin(np.abs(w - 1))])
        pi = pi / pi.sum()
        cur = rng.choice(K, size=P, p=pi)
        cum = np.cumsum(Q, axis=1)
        u = rng.random((P, T))
        for t in range(T):
            if t > 0:
                cur = np.minimum((u[:, t, None] > cum[cur]).sum(1), K - 1)
            st[:, t] = cur
    e_on = _shock(rng, (P, T, N), spec.tails_dof)
    e_id = _shock(rng, (P, T, N), spec.tails_dof)
    u_j = rng.random((P, T))
    z_j = rng.standard_normal((P, T))
    mu = np.array([a.mu for a in spec.assets])
    vols = []
    Ls = []
    mus = []
    for k in range(K):
        reg = None if k == 0 else spec.regimes[k - 1]
        S = cov_of(spec, reg)
        Ls.append(np.linalg.cholesky(S + 1e-12 * np.eye(N)))
        vols.append(np.sqrt(np.diag(S)))
        madd = np.zeros(N) if reg is None or reg.mu_add is None else np.asarray(reg.mu_add, float)
        mus.append(mu + madd)
    Ls = np.stack(Ls)  # (K, N, N)
    vols = np.stack(vols)  # (K, N)
    mus = np.stack(mus)
    sh_on = np.empty_like(e_on)
    sh_id = np.empty_like(e_id)
    for k in range(K):
        idx = st == k
        if idx.any():
            sh_on[idx] = e_on[idx] @ Ls[k].T / math.sqrt(YEAR)
            sh_id[idx] = e_id[idx] @ Ls[k].T / math.sqrt(YEAR)
    var_d = vols[st] ** 2 / YEAR  # (P, T, N)
    drift = (spec.rf + mus[st]) / YEAR - 0.5 * var_d
    on, idd = math.sqrt(spec.overnight), math.sqrt(1 - spec.overnight)
    r_on = drift * spec.overnight + on * sh_on
    r_id = drift * (1 - spec.overnight) + idd * sh_id
    if spec.common_jump is not None:
        rate, jm, js = spec.common_jump
        beta = np.asarray(spec.jump_beta if spec.jump_beta is not None else np.ones(N), float)
        J = np.where(u_j < rate / YEAR, jm + js * z_j, 0.0)  # (P, T), overnight
        r_on = r_on + J[:, :, None] * beta[None, None, :]
    r_on[:, 0] = 0.0
    r_id[:, 0] = 0.0
    logc = np.cumsum(r_on + r_id, axis=1)  # (P, T, N)
    close = 100.0 * np.exp(logc)
    op = np.empty_like(close)
    op[:, 0] = close[:, 0]
    op[:, 1:] = close[:, :-1] * np.exp(r_on[:, 1:])
    close = np.ascontiguousarray(np.transpose(close, (0, 2, 1)))
    op = np.ascontiguousarray(np.transpose(op, (0, 2, 1)))
    return MMarket(
        open=op,
        close=close,
        tradable=np.ones((P, N, T), dtype=bool),
        rf_d=np.full(T, spec.rf / YEAR),
        cpi=_cpi(T, spec.inflation, warmup),
        names=tuple(a.name for a in spec.assets),
        seed=int(seed),
        spec_name=spec.name,
        spread_fac=np.array([a.spread_fac for a in spec.assets]),
        cov_ann=cov_of(spec),
        truth={"state": st},
    )


def _shock(rng, shape, dof):
    if dof is None:
        return rng.standard_normal(shape)
    z = rng.standard_t(dof, size=shape)
    return z / math.sqrt(dof / (dof - 2.0))


# ----------------------------------------------------------------------------- flows


def n_flow(T: int, warmup: int = 252) -> int:
    return T - warmup  # j = 0 .. n with n = T - 1 - (warmup - 1)


def lump(P: int, n: int, amount: float) -> np.ndarray:
    c = np.zeros((P, n + 1))
    c[:, 0] = amount
    return c


def monthly(P: int, n: int, amount: float, initial: float = 0.0, first: int = 0) -> np.ndarray:
    """``amount`` at j = first, first + 21, ...; ``initial`` at j = 0 (added to any j = 0 pay)."""
    c = np.zeros((P, n + 1))
    c[:, first::MONTH] = amount
    c[:, 0] += initial
    return c


def weekly_equiv(P: int, n: int, monthly_amount: float, initial: float = 0.0) -> np.ndarray:
    """The same annual income paid every 5 sessions (for frequency comparisons)."""
    c = np.zeros((P, n + 1))
    c[:, ::5] = monthly_amount * 5 / MONTH
    c[:, 0] += initial
    return c


@dataclass(frozen=True)
class IncomeSpec:
    """Uncertain income. Pay is monthly; each month's pay is ``base`` times a lognormal factor
    (``pay_sd``) unless the investor is unemployed. Job loss starts with monthly hazard
    ``loss_base`` (``loss_dd`` while the first asset's drawdown from its 12-month high exceeds
    ``dd_level``) and lasts ``unemp_months``. ``shock_rate`` liquidity needs per year of size
    ``shock_size`` x base are paid first from an emergency fund outside the account (target
    ``ef_months`` x base, refilled from pay before anything is invested); the excess is a
    withdrawal from the investment account. ``ef_months`` = 0: no emergency fund."""

    base: float = 1000.0
    pay_sd: float = 0.0
    loss_base: float = 0.0
    loss_dd: float | None = None
    dd_level: float = 0.20
    unemp_months: int = 6
    shock_rate: float = 0.0
    shock_size: float = 12.0
    ef_months: float = 6.0
    initial: float = 0.0
    ef_start_full: bool = True


def uncertain_income(mm: MMarket, spec: IncomeSpec, seed: int, warmup: int = 252):
    """Contributions and withdrawals for the investment account (P, n+1) each, plus diagnostics.
    Causal: month m's employment uses the drawdown observed at that month's pay date."""
    P, _N, T = mm.close.shape
    n = n_flow(T, warmup)
    t0 = warmup - 1
    rng = np.random.default_rng([int(seed), 4402])
    months = np.arange(0, n + 1, MONTH)
    M = len(months)
    u_loss = rng.random((P, M))
    z_pay = rng.standard_normal((P, M))
    u_sh = rng.random((P, M))
    z_sh = rng.random((P, M))
    px = mm.close[:, 0, :]
    contrib = np.zeros((P, n + 1))
    withdraw = np.zeros((P, n + 1))
    contrib[:, 0] += spec.initial
    ef_target = spec.ef_months * spec.base
    ef = np.full(P, ef_target if spec.ef_start_full else 0.0)
    unemp_left = np.zeros(P, dtype=int)
    months_unemp = np.zeros(P)
    shocks_total = np.zeros(P)
    from_account = np.zeros(P)
    for m, j in enumerate(months):
        t = t0 + j
        hi = px[:, max(0, t - YEAR + 1) : t + 1].max(1)
        dd = 1 - px[:, t] / hi
        haz = np.full(P, spec.loss_base)
        if spec.loss_dd is not None:
            haz = np.where(dd > spec.dd_level, spec.loss_dd, haz)
        start = (unemp_left == 0) & (u_loss[:, m] < haz) & (m > 0)
        unemp_left = np.where(start, spec.unemp_months, unemp_left)
        employed = unemp_left == 0
        pay = np.where(employed, spec.base * np.exp(spec.pay_sd * z_pay[:, m] - 0.5 * spec.pay_sd**2), 0.0)
        months_unemp += ~employed
        unemp_left = np.maximum(unemp_left - 1, 0)
        need = np.where(
            u_sh[:, m] < spec.shock_rate / 12.0, spec.shock_size * spec.base * (0.5 + z_sh[:, m]), 0.0
        )
        shocks_total += need
        take = np.minimum(need, ef)
        ef -= take
        rest = need - take
        top = np.minimum(np.maximum(ef_target - ef, 0.0), pay)
        ef += top
        invest = pay - top
        net = invest - rest
        contrib[:, j] += np.maximum(net, 0.0)
        withdraw[:, j] += np.maximum(-net, 0.0)
        from_account += np.maximum(-net, 0.0)
    diag = {
        "months_unemployed": months_unemp,
        "shocks_total": shocks_total,
        "from_account": from_account,
        "ef_end": ef,
    }
    return contrib, withdraw, diag


# ----------------------------------------------------------------------------- signals


def regime_signal(
    state: np.ndarray, good: int, accuracy: float, seed: int, lag: int = 0, rho: float = 0.0
) -> np.ndarray:
    """Observable signal z_t = a (2 g_{t-lag} - 1) + e_t, a = Phi^-1(accuracy), so that
    P(z > 0 | good) = accuracy = P(z < 0 | bad) when rho = 0. ``rho``: AR(1) persistence of the
    errors (stationary variance 1), so persistent errors produce long runs of false readings.
    accuracy 0.5: no skill. The draw stream does not depend on prices."""
    P, T = state.shape
    rng = np.random.default_rng([int(seed), 4403])
    eps = rng.standard_normal((P, T))
    if rho > 0:
        e = np.empty_like(eps)
        e[:, 0] = eps[:, 0]
        for t in range(1, T):
            e[:, t] = rho * e[:, t - 1] + math.sqrt(1 - rho * rho) * eps[:, t]
        eps = e
    g = (state == good).astype(float)
    if lag > 0:
        g = np.concatenate([np.repeat(g[:, :1], lag, axis=1), g[:, :-lag]], axis=1)
    a = float(norm.ppf(min(max(accuracy, 1e-6), 1 - 1e-6)))
    return a * (2.0 * g - 1.0) + eps


def valuation_signal(X: np.ndarray, sigma_x: float, noise_ratio: float, seed: int) -> np.ndarray:
    """Noisy observation of the hidden log deviation X: X + noise_ratio * sigma_x * e.
    noise_ratio = 0 is an oracle; large values approach no information."""
    rng = np.random.default_rng([int(seed), 4404])
    return X + noise_ratio * sigma_x * rng.standard_normal(X.shape)
