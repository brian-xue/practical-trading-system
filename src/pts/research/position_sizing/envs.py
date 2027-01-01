"""Synthetic markets for the sizing experiments.

Every environment returns daily total returns for ``N`` stocks over an estimation
history followed by an evaluation window, the forecasts a strategy may read, and the
true conditional parameters, which only the oracle strategies may read.

Parameters are constant within a 21-day month. Means are annual and in excess of cash.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

MONTH = 21
YEAR_M = 12
RF = 0.03


@dataclass(frozen=True)
class Env:
    """One environment. Defaults: a 4% premium, constant volatility and no alpha."""

    name: str = "drift"
    premium: float = 0.04
    premium_sd: float = 0.0  # spread of the premium across paths, unknown to strategies
    mkt_vol: float = 0.16
    vol_ar: float = 0.0  # monthly persistence of log market volatility
    vol_sd: float = 0.0  # stationary sd of log market volatility
    idio_lo: float = 0.20
    idio_hi: float = 0.40
    beta_sd: float = 0.20
    tail_df: float = 0.0  # Student-t degrees of freedom, 0 for Gaussian
    alpha_sd: float = 0.0  # cross-sectional sd of annual alpha
    alpha_half_life_y: float = 0.0  # 0: alpha fixed over the whole path
    alpha_flip: bool = False  # alpha changes sign when the evaluation window opens
    rare_rate: float = 0.0  # chance per name-month that a six-month opportunity opens
    rare_alpha: float = 0.0
    momentum: float = 0.0  # alpha = momentum * own residual return over the past year
    signal_noise: float = 0.08  # noise sd of the stated annual alpha forecast
    conf_informative: bool = False  # stated confidence tracks the forecast's accuracy
    impair_rate: float = 0.0  # chance per name-year of a permanent -85% loss
    gap_sd: float = 0.0  # sd of the quarterly earnings move
    crash_rate: float = 0.0  # correlated crashes per year
    crash_size: float = -0.25
    regime: bool = False  # bull and bear markets
    regime_drop: float = 0.18  # how far the premium falls in a bear market
    regime_bear_m: int = 12  # average bear market in months; bull markets last three times as long
    corr_shift: float = 0.0  # extra common-driver volatility in the evaluation window
    vol_priced: bool = False  # the premium rises in proportion to market variance
    premium_shift: float = 0.0  # change of the premium when the evaluation window opens


@dataclass
class Panel:
    """A batch of simulated paths. ``true_*`` fields are for oracles only."""

    ret: np.ndarray  # (P, days, N) daily total returns
    hist_m: int
    n_m: int
    signal: np.ndarray  # (P, months, N) stated annual alpha, known at the month start
    conf: np.ndarray  # (P, months, N) stated confidence in 0..1
    earn_day: np.ndarray  # (P, months, N) day in month of an earnings report, -1 if none
    gap_sd: float
    rf_d: float
    true_mu: np.ndarray = field(repr=False, default=None)
    true_cov: np.ndarray = field(repr=False, default=None)


def _ar_path(rng, shape, months, phi, sd):
    x = np.empty((shape[0], months, *shape[1:]))
    x[:, 0] = rng.standard_normal(shape) * sd
    e = sd * np.sqrt(max(1 - phi * phi, 0.0))
    for m in range(1, months):
        x[:, m] = phi * x[:, m - 1] + e * rng.standard_normal(shape)
    return x


def generate(
    env: Env, seed: int, paths: int, hist_years: int = 10, eval_years: int = 20, n: int = 10
) -> Panel:
    rng = np.random.default_rng([seed, *env.name.encode()])
    hm, em = hist_years * YEAR_M, eval_years * YEAR_M
    M = hm + em
    P, N = paths, n
    days = M * MONTH
    rf_d = RF / 252

    beta = 1 + env.beta_sd * rng.standard_normal((P, N))
    idio = np.exp(rng.uniform(np.log(env.idio_lo), np.log(env.idio_hi), (P, N)))
    prem = np.repeat((env.premium + env.premium_sd * rng.standard_normal(P))[:, None], M, 1)
    prem[:, hm:] += env.premium_shift
    mvol = np.full((P, M), env.mkt_vol)
    if env.vol_sd:
        lv = _ar_path(rng, (P,), M, env.vol_ar, env.vol_sd)
        mvol = env.mkt_vol * np.exp(lv - env.vol_sd**2)  # keeps the mean variance
    if env.vol_priced:
        prem = prem * mvol**2 / (mvol**2).mean()
    if env.regime:
        state = np.zeros((P, M), bool)
        state[:, 0] = rng.random(P) < 0.25
        u = rng.random((P, M))
        for m in range(1, M):
            state[:, m] = np.where(
                state[:, m - 1], u[:, m] > 1 / env.regime_bear_m, u[:, m] < 1 / (3 * env.regime_bear_m)
            )
        prem = np.where(state, prem - env.regime_drop, prem + env.regime_drop / 3)
        mvol = np.where(state, 0.26, 0.12)

    alpha = np.zeros((P, M, N))
    if env.alpha_sd:
        if env.alpha_half_life_y:
            phi = 0.5 ** (1 / (12 * env.alpha_half_life_y))
            alpha = _ar_path(rng, (P, N), M, phi, env.alpha_sd)
        else:
            alpha = np.repeat(env.alpha_sd * rng.standard_normal((P, 1, N)), M, 1)
        if env.alpha_flip:
            alpha[:, hm:] *= -1
    if env.rare_rate:
        opens = rng.random((P, M, N)) < env.rare_rate
        on = np.zeros_like(opens)
        for lag in range(6):
            on[:, lag:] |= opens[:, : M - lag]
        alpha = alpha + env.rare_alpha * on

    def shocks(shape):
        z = rng.standard_normal(shape, dtype=np.float32)
        if env.tail_df:
            w = rng.chisquare(env.tail_df, shape).astype(np.float32) / env.tail_df
            z = z / np.sqrt(w) * np.sqrt((env.tail_df - 2) / env.tail_df)
        return z

    mret = shocks((P, M, MONTH)) * (mvol[:, :, None] / np.sqrt(252)).astype(np.float32)
    crash_comp = 0.0
    if env.crash_rate:
        hit = rng.random((P, M)) < env.crash_rate / 12
        first = rng.integers(0, MONTH - 5, (P, M))
        for d in range(5):
            p, m = np.nonzero(hit)
            mret[p, m, first[p, m] + d] += env.crash_size / 5
        crash_comp = -env.crash_rate * env.crash_size  # the stated premium is net of crashes
    res = shocks((P, M, MONTH, N)) * (idio[:, None, None, :] / np.sqrt(252)).astype(np.float32)
    if env.corr_shift:
        theme = shocks((P, em, MONTH)) * np.float32(env.corr_shift / np.sqrt(252))
        res[:, hm:] += theme[..., None]

    earn = np.full((P, M, N), -1)
    if env.gap_sd:
        phase = rng.integers(0, 3, (P, 1, N))
        due = (np.arange(M)[None, :, None] + phase) % 3 == 0
        day = rng.integers(1, MONTH, (P, M, N))
        earn = np.where(due, day, -1)
        p, m, i = np.nonzero(due)
        t = rng.standard_t(4, p.size) / np.sqrt(2)
        res[p, m, day[p, m, i], i] += (env.gap_sd * t).astype(np.float32)
    if env.impair_rate:
        dead = np.zeros((P, N), bool)
        for m in range(M):
            hit = (rng.random((P, N)) < env.impair_rate / 12) & ~dead
            p, i = np.nonzero(hit)
            res[p, m, rng.integers(0, MONTH, p.size), i] = -0.85
            dead |= hit
    if env.momentum:
        ms = res.sum(2)
        a = np.zeros((P, M, N))
        for m in range(M):
            past = ms[:, max(0, m - 12) : m].sum(1) + (a[:, max(0, m - 12) : m].sum(1) / 12) if m else 0
            a[:, m] = np.clip(env.momentum * past, -0.3, 0.3)
        alpha = alpha + a

    mu = beta[:, None, :] * prem[:, :, None] + alpha
    drift = ((mu + RF + crash_comp * beta[:, None, :]) / 252).astype(np.float32)
    ret = drift[:, :, None, :] + beta[:, None, None, :].astype(np.float32) * mret[..., None] + res
    ret = np.maximum(ret, -0.95).reshape(P, days, N).astype(np.float64)

    acc = rng.random((P, M, N))
    scale = np.where(env.conf_informative, 1.5 - acc, 1.0)
    signal = alpha + env.signal_noise * scale * rng.standard_normal((P, M, N))

    bb = beta[:, :, None] * beta[:, None, :]
    idv = idio**2 + (4 * env.gap_sd**2 if env.gap_sd else 0) + env.impair_rate * 0.85**2
    mv = mvol**2 + env.crash_rate * env.crash_size**2
    cov = mv[:, :, None, None] * bb[:, None] + np.eye(N)[None, None] * idv[:, None, :, None]
    if env.corr_shift:
        cov[:, hm:] += env.corr_shift**2
    true_mu = mu - 0.85 * env.impair_rate
    return Panel(ret, hm, em, signal, acc, earn, env.gap_sd, rf_d, true_mu, cov)


DEVELOPMENT = [
    Env("dev_drift", premium=0.05, mkt_vol=0.15),
    Env(
        "dev_mixed",
        premium=0.05,
        premium_sd=0.02,
        mkt_vol=0.17,
        vol_ar=0.85,
        vol_sd=0.3,
        tail_df=5,
        alpha_sd=0.02,
    ),
    Env("dev_regime", premium=0.04, regime=True),
]

#: The realistic central case: unknown premium, small unstable alpha, changing volatility,
#: fat tails, rare crashes, earnings moves and occasional permanent losses.
MIXED = Env(
    "mixed",
    premium=0.04,
    premium_sd=0.03,
    vol_ar=0.90,
    vol_sd=0.35,
    tail_df=4,
    alpha_sd=0.03,
    alpha_half_life_y=3.0,
    impair_rate=0.005,
    gap_sd=0.06,
    crash_rate=0.05,
)

EVALUATION = [
    MIXED,
    Env("drift"),
    Env("zero", premium=0.0),
    Env("weak_alpha", alpha_sd=0.04, alpha_half_life_y=2.0),
    Env("rare_strong", rare_rate=0.01, rare_alpha=0.30),
    Env("wrong_alpha", alpha_sd=0.06, alpha_flip=True),
    Env("momentum", momentum=0.10),
    Env("reversal", momentum=-0.10),
    Env("vol_cluster", vol_ar=0.90, vol_sd=0.45),
    Env("vol_priced", vol_ar=0.90, vol_sd=0.45, vol_priced=True),
    Env("conf_good", alpha_sd=0.04, alpha_half_life_y=2.0, conf_informative=True),
    Env("fat_tails", tail_df=3, crash_rate=0.10, crash_size=-0.15),
    Env("impairment", impair_rate=0.02),
    Env("gaps", gap_sd=0.09),
    Env("crashes", crash_rate=0.12, crash_size=-0.30),
    Env("regimes", regime=True),
    Env("corr_shift", corr_shift=0.20),
    Env("premium_fall", premium=0.07, premium_shift=-0.06),
]


def variant(env: Env, name: str, **kw) -> Env:
    return replace(env, name=name, **kw)
