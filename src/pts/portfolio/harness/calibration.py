"""Checks that generated data match the configured assumptions.

Each check compares a statistic pooled over independent paths with its configured value.
The standard error is taken across paths (paths are independent by construction, while
days within a path share the factor and the latent signal), so the test does not
overstate precision. A check passes when |z| <= Z_TOL.

Z_TOL = 4: under a correct generator each check fails with probability about 6e-5, so a
suite of ~25 checks has a family false-alarm rate near 0.2%. With fixed seeds the result
is deterministic; the tolerance is about what a deviation of that size would mean, not
about luck in a test run. A check that measures an exact property (identical duplicate
columns) uses equality instead.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy import stats

from pts.portfolio.harness.dgp import (
    YEAR,
    EventSpec,
    LiquiditySpec,
    MarketSpec,
    Regime,
    SignalSpec,
    StressWindow,
    generate,
    theoretical_ic,
)

Z_TOL = 4.0


@dataclass
class Check:
    name: str
    expected: float
    observed: float
    se: float
    passed: bool
    note: str = ""

    @property
    def z(self) -> float:
        return (self.observed - self.expected) / self.se if self.se > 0 else float("nan")

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "expected": self.expected,
            "observed": self.observed,
            "se": self.se,
            "z": self.z,
            "passed": self.passed,
            "note": self.note,
        }


def _z_check(name: str, expected: float, per_path: np.ndarray, note: str = "") -> Check:
    x = np.asarray(per_path, float)
    obs = float(x.mean())
    se = float(x.std(ddof=1) / math.sqrt(len(x)))
    return Check(name, expected, obs, se, bool(abs(obs - expected) <= Z_TOL * se), note)


def _binom_check(name: str, p: float, hits: int, n: int, note: str = "") -> Check:
    se = math.sqrt(p * (1 - p) / n) if 0 < p < 1 else 1.0 / n
    obs = hits / n
    return Check(name, p, obs, se, bool(abs(obs - p) <= Z_TOL * se), note)


def intraday(world) -> np.ndarray:
    o = world.observable
    return (o.close.to_numpy() / o.open.to_numpy() - 1.0)[1:]


def check_moments(spec: MarketSpec, n_paths: int, seed: int) -> list[Check]:
    """Means, volatilities and the pairwise correlation of open-to-close returns."""
    beta = np.broadcast_to(np.asarray(spec.beta, float), (spec.n_assets,))
    ivol = np.broadcast_to(np.asarray(spec.idio_vol, float), (spec.n_assets,)) / math.sqrt(YEAR)
    alpha = np.broadcast_to(np.asarray(spec.alpha, float), (spec.n_assets,)) / YEAR
    fv = spec.factor_vol / math.sqrt(YEAR)
    mu = spec.cash_rate / YEAR + beta * spec.premium / YEAR + alpha
    var = beta**2 * fv**2 + ivol**2
    means, variances, corrs = [], [], []
    for p in range(n_paths):
        r = intraday(generate(spec, seed, p))
        means.append(r.mean(axis=0))
        variances.append(r.var(axis=0, ddof=1))
        corrs.append(np.corrcoef(r[:, 0], r[:, 1])[0, 1])
    means, variances = np.array(means), np.array(variances)
    out = []
    for j in range(min(spec.n_assets, 3)):
        out.append(_z_check(f"mean daily return A{j:02d}", float(mu[j]), means[:, j]))
        out.append(_z_check(f"daily variance A{j:02d}", float(var[j]), variances[:, j]))
    rho = beta[0] * beta[1] * fv**2 / math.sqrt(var[0] * var[1])
    out.append(_z_check("correlation A00-A01", float(rho), np.array(corrs)))
    return out


def check_tails(n_paths: int, seed: int, nu: float = 4.0) -> list[Check]:
    """Student-t shocks: share of |standardised idiosyncratic shock| above 3 sd."""
    spec = MarketSpec(n_assets=4, tails="t", t_dof=nu, factor_vol=0.0)
    scale = math.sqrt(nu / (nu - 2))
    p_exp = float(2 * stats.t.sf(3 * scale, nu))
    hits = n = 0
    for p in range(n_paths):
        w = generate(spec, seed, p)
        z = (w.truth.shocks["idio"].to_numpy()[1:]) / (0.20 / math.sqrt(YEAR))
        hits += int((np.abs(z) > 3).sum())
        n += z.size
    return [
        _binom_check(f"t({nu:g}) share beyond 3 sd", p_exp, hits, n, "normal would give 0.0027"),
    ]


def check_jumps(n_paths: int, seed: int) -> list[Check]:
    spec = MarketSpec(n_assets=4, jump_prob=0.01, jump_mean=-0.05, jump_vol=0.03)
    hits = n = 0
    sizes = []
    for p in range(n_paths):
        g = generate(spec, seed, p)
        o = g.observable
        gap = (o.open.to_numpy()[1:] / o.close.to_numpy()[:-1]) - 1
        hit = np.abs(gap) > 1e-12
        hits += int(hit.sum())
        n += gap.size
        sizes.append(np.log1p(gap[hit]).mean() if hit.any() else np.nan)
    sizes = np.array([s for s in sizes if np.isfinite(s)])
    return [
        _binom_check("overnight jump frequency", 0.01, hits, n),
        _z_check("mean log jump size", -0.05, sizes),
    ]


def check_signal(n_paths: int, seed: int) -> list[Check]:
    """Information coefficient before and after a change in the predictive loading."""
    sig = SignalSpec(
        pred_vol=0.003, persistence=0.5, noise_ratio=1.0, coef_before=1.0, coef_after=-0.5, change_day=252
    )
    spec = MarketSpec(n_assets=10, factor_vol=0.0, signal=sig)
    before, after = [], []
    for p in range(n_paths):
        w = generate(spec, seed, p)
        f = w.observable.forecast.to_numpy()
        r = intraday(w)  # r[t-1] is session t
        x, y = f[:-1], r  # forecast at t, return of t+1
        before.append(np.corrcoef(x[:250].ravel(), y[:250].ravel())[0, 1])
        after.append(np.corrcoef(x[260:].ravel(), y[260:].ravel())[0, 1])
    return [
        _z_check("IC with loading 1", theoretical_ic(spec, 1.0), np.array(before)),
        _z_check("IC after loading turns -0.5", theoretical_ic(spec, -0.5), np.array(after)),
    ]


def check_noise_corr(n_paths: int, seed: int, rho: float = 0.5) -> list[Check]:
    sig = SignalSpec(pred_vol=0.002, noise_ratio=2.0, noise_corr=rho)
    spec = MarketSpec(n_assets=6, signal=sig)
    cs = []
    for p in range(n_paths):
        w = generate(spec, seed, p)
        e = w.observable.forecast.to_numpy() - w.truth.latent.to_numpy()
        cs.append(np.corrcoef(e[:, 0], e[:, 1])[0, 1])
    return [_z_check("forecast-error correlation", rho, np.array(cs))]


def check_regimes(n_paths: int, seed: int) -> list[Check]:
    spec = MarketSpec(
        n_assets=3,
        idio_vol=0.0,
        regimes=(Regime(0, 0.30, factor_vol=0.10), Regime(252, -0.30, factor_vol=0.30)),
    )
    m1, m2, v1, v2 = [], [], [], []
    for p in range(n_paths):
        r = intraday(generate(spec, seed, p))[:, 0]
        m1.append(r[:251].mean())
        m2.append(r[251:].mean())
        v1.append(r[:251].var(ddof=1))
        v2.append(r[251:].var(ddof=1))
    return [
        _z_check("regime 1 mean", 0.30 / YEAR, np.array(m1)),
        _z_check("regime 2 mean", -0.30 / YEAR, np.array(m2)),
        _z_check("regime 1 variance", 0.10**2 / YEAR, np.array(v1)),
        _z_check("regime 2 variance", 0.30**2 / YEAR, np.array(v2)),
    ]


def check_events(n_paths: int, seed: int) -> list[Check]:
    ev = EventSpec(per_year=12, p_low=0.4, p_high=0.8, stated_slope=1.5, stated_bias=-0.05)
    spec = MarketSpec(n_assets=5, events=ev)
    n_ev = ups = 0
    cells = 0
    gaps, exp_gaps, stated, true_p = [], [], [], []
    for p in range(n_paths):
        w = generate(spec, seed, p)
        out = w.truth.event_outcome.to_numpy()
        pt = w.truth.event_p.to_numpy()
        on = np.isfinite(out)
        n_ev += int(on.sum())
        ups += int((out[on] > 0).sum())
        cells += out[1:].size
        o = w.observable
        gap = o.open.to_numpy() / np.vstack([o.close.to_numpy()[:1], o.close.to_numpy()[:-1]]) - 1
        gaps.append(gap[on].mean())
        exp_gaps.append((pt[on] * ev.up - (1 - pt[on]) * ev.down).mean())
        stated.append(o.events["stated_p"].mean())
        true_p.append(pt[on].mean())
    stated_exp = 0.5 + ev.stated_slope * (0.6 - 0.5) + ev.stated_bias
    return [
        _binom_check("event frequency per session", ev.per_year / YEAR, n_ev, cells),
        _binom_check("event up share", 0.6, ups, n_ev, "true p ~ U[0.4, 0.8]"),
        _z_check("event move minus its expectation", 0.0, np.array(gaps) - np.array(exp_gaps)),
        _z_check("mean stated probability", stated_exp, np.array(stated), "slope 1.5, bias -0.05"),
    ]


def check_liquidity(n_paths: int, seed: int) -> list[Check]:
    liq = LiquiditySpec(adv_shares=1e6, volume_vol=0.3, stress=(StressWindow(200, 40, 0.25, -0.10),))
    spec = MarketSpec(n_assets=3, liquidity=liq)
    ratio, shock = [], []
    for p in range(n_paths):
        w = generate(spec, seed, p)
        v = np.log(w.observable.volume.to_numpy()[:, 0])
        ratio.append(v[200:240].mean() - np.r_[v[:200], v[240:]].mean())
        o = w.observable
        shock.append(o.open.iat[200, 0] / o.close.iat[199, 0] - 1)
    return [
        _z_check("log volume drop in stress", math.log(0.25), np.array(ratio)),
        Check(
            "stress price gap", -0.10, float(np.mean(shock)), 0.0, bool(np.allclose(shock, -0.10)), "exact"
        ),
    ]


def check_duplicates(seed: int) -> list[Check]:
    spec = MarketSpec(
        n_assets=4,
        duplicates=((3, 1),),
        signal=SignalSpec(),
        events=EventSpec(),
        jump_prob=0.02,
        jump_vol=0.05,
    )
    w = generate(spec, seed, 0)
    o = w.observable
    same = all(
        np.array_equal(f.iloc[:, 3].to_numpy(), f.iloc[:, 1].to_numpy())
        for f in (o.open, o.close, o.volume, o.forecast)
    )
    return [Check("duplicate asset identical", 1.0, float(same), 0.0, same, "exact")]


def check_zero_alpha_premium(n_paths: int, seed: int) -> list[Check]:
    """Positive premium, zero alpha: an equal-weight basket earns the premium on average."""
    spec = MarketSpec(n_assets=10, premium=0.06, cash_rate=0.02)
    ex = []
    for p in range(n_paths):
        r = intraday(generate(spec, seed, p)).mean(axis=1)
        ex.append(r.mean() - 0.02 / YEAR)
    return [_z_check("EW excess return with zero alpha", 0.06 / YEAR, np.array(ex))]


def run_calibration(n_paths: int = 200, seed: int = 20261223) -> list[Check]:
    base = MarketSpec(
        n_assets=5,
        premium=0.05,
        cash_rate=0.03,
        beta=(0.8, 1.2, 1.0, 1.0, 1.0),
        idio_vol=(0.15, 0.30, 0.2, 0.2, 0.2),
    )
    out = []
    out += check_moments(base, n_paths, seed)
    out += check_moments(MarketSpec(n_assets=3, tails="t", t_dof=5.0), n_paths, seed + 1)
    out += check_tails(max(50, n_paths // 4), seed + 2)
    out += check_jumps(n_paths, seed + 3)
    out += check_signal(n_paths, seed + 4)
    out += check_noise_corr(n_paths, seed + 5)
    out += check_regimes(n_paths, seed + 6)
    out += check_events(n_paths, seed + 7)
    out += check_liquidity(n_paths, seed + 8)
    out += check_duplicates(seed + 9)
    out += check_zero_alpha_premium(n_paths, seed + 10)
    return out
