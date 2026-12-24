"""M3.2 position-sizing policies (authorized 2026-12-24): minimal and interpretable.

A sized policy has three separate parts, so two policies can share the same eligible set
and differ only in size:

1. an **estimator** turns what the policy may know into per-asset estimates over the holding
   interval it can earn (fill open to exit open, ``h = rebalance_every`` sessions): expected
   excess return ``mu``, variance ``var``, a covariance ``cov``, and for binary events the
   stated probability and payoffs;
2. an **eligibility rule** says which assets may be held (from the eligibility estimator);
3. a **sizer** turns the sizing estimator's numbers for the eligible assets into long-only
   weights with gross <= 1 (cash is the residual).

Estimators: ``ForecastEstimator`` (raw forecast, or shrunk by its own track record),
``OracleMeanEstimator`` (parameter oracle: true conditional means, sample variances; labeled),
``EventEstimator`` (stated probabilities of scheduled binary events, as published, which may be
miscalibrated by the DGP's ``EventSpec``).

Sizers: ``CashSizer``, ``EqualWeightSizer``, ``FixedFractionSizer``, ``ScenarioLossSizer``,
``KellySizer`` (Gaussian or binary model, never mixed silently), ``InverseVolSizer``.

Return models used by ``KellySizer`` (see docs/phase3/m32/SIZING_REPORT.md section 2):

- ``model="gaussian"``: excess returns over the holding interval have mean mu and covariance
  Sigma; the policy maximizes the second-order approximation of expected log growth,
  w'mu - w'Sigma w / 2, so the unconstrained optimum is Sigma^-1 mu. This is an approximation of
  E[log(1 + w'r)] that is accurate for small per-interval returns and wrong for jumps and
  binary payoffs. Long-only: assets with a negative optimal weight are removed and the rest
  re-solved (active set). Then fraction lambda, per-name cap and gross <= 1 are applied, in
  that order; capping and scaling make the result no longer the constrained optimum.
- ``model="binary"``: each eligible asset has one scheduled event in the interval: +up with
  probability p, -down otherwise. The exact log-optimal fraction for one such bet is
  f* = p / down - (1 - p) / up. With several events at once the policy treats them as
  independent and sizes each alone, then scales to gross <= 1 (an approximation, stated).
  The rest of the interval's return (market, idiosyncratic) is ignored by this model.

Nothing here levers, shorts or trades derivatives. These are research policies for synthetic
experiments, not a recommendation of any sizing rule.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np

from pts.portfolio.harness.dgp import horizon_multiplier
from pts.portfolio.harness.policies import Access, Observation, OracleInfo, Policy


@dataclass
class Estimates:
    assets: list[str]
    mu: np.ndarray  # expected excess return over the holding interval, per unit weight
    var: np.ndarray  # variance of the interval return
    cov: np.ndarray | None = None  # covariance of interval returns (shrunk)
    beta: np.ndarray | None = None  # sensitivity to the equal-weight average return
    p: np.ndarray | None = None  # binary events: stated probability of the up move
    up: np.ndarray | None = None
    down: np.ndarray | None = None
    info: dict = field(default_factory=dict)


def _sample_moments(obs: Observation, h: int, lookback: int, shrink: float):
    C = obs.close_array()[-(lookback + 1) :]
    m = C.shape[1]
    if len(C) < 21 or not np.isfinite(C).all() or (C <= 0).any():
        v = np.full(m, 0.02**2 * h)
        return v, np.diag(v), np.ones(m)
    r = C[1:] / C[:-1] - 1.0
    S = np.cov(r.T, ddof=1).reshape(m, m)
    d = np.diag(np.diag(S))
    S = (1 - shrink) * S + shrink * d  # shrink correlations toward 0
    mk = r.mean(axis=1)
    vm = mk.var(ddof=1)
    beta = np.array([np.cov(r[:, j], mk, ddof=1)[0, 1] / vm if vm > 0 else 1.0 for j in range(m)])
    return np.diag(S) * h, S * h, beta


@dataclass
class ForecastEstimator:
    """Expected excess return from the published forecast f_t (in units of the next session's
    open-to-close return, loading assumed 1 unless shrunk).

    ``mode="raw"``: mu = scale * f * H + bias, H = horizon_multiplier(phi, h) with phi the AR(1)
    coefficient of the forecast's own history (pooled over assets, observable) or
    ``assumed_persistence``. ``mode="shrunk"``: the loading is estimated from the forecast's
    track record over ``lookback`` sessions (pooled OLS of open-to-close returns of j+1 on f_j,
    only pairs resolved by t), and multiplied by b^2 / (b^2 + se^2), the precision weight of
    amendment 2026-12-23 section 3.4; a non-positive estimate gives zero edge. ``scale`` > 1
    models overconfidence, ``bias`` a constant optimism (both deliberate miscalibrations)."""

    mode: str = "raw"
    lookback: int = 252
    vol_lookback: int = 63
    cov_shrink: float = 0.5
    assumed_persistence: float | None = None
    scale: float = 1.0
    bias: float = 0.0
    name: str = "forecast"

    def params(self) -> dict:
        return {
            k: getattr(self, k)
            for k in (
                "mode",
                "lookback",
                "vol_lookback",
                "cov_shrink",
                "assumed_persistence",
                "scale",
                "bias",
            )
        }

    def __call__(self, obs: Observation, oracle: OracleInfo | None, h: int) -> Estimates:
        F = obs.forecast
        if F is None:
            raise ValueError("ForecastEstimator needs MarketSpec.signal")
        f_all = F.to_numpy()[-(self.lookback + 1) :]
        f = f_all[-1]
        phi = self.assumed_persistence
        if phi is None:
            a, b = f_all[:-1], f_all[1:]
            den = float((a * a).sum())
            phi = float(np.clip((a * b).sum() / den, 0.0, 0.999)) if den > 0 else 0.0
        H = horizon_multiplier(phi, h)
        info = {"phi": phi, "H": H}
        if self.mode == "raw":
            load = 1.0
        elif self.mode == "shrunk":
            Op = obs.open.to_numpy()[-(self.lookback + 1) :]
            Cc = obs.close_array()[-(self.lookback + 1) :]
            r = (Cc / Op - 1.0)[1:]  # open-to-close of sessions j+1
            x = f_all[:-1]
            rf = obs.cash_rate.to_numpy()[-len(r) :][:, None]
            y = r - rf
            ok = np.isfinite(x) & np.isfinite(y)
            x, y = x[ok], y[ok]
            if len(x) < 30 or (x * x).sum() == 0:
                load, b, se = 0.0, 0.0, math.inf
            else:
                xm, ym = x - x.mean(), y - y.mean()
                b = float((xm * ym).sum() / (xm * xm).sum())
                resid = ym - b * xm
                se = float(math.sqrt((resid**2).sum() / (len(x) - 2) / (xm * xm).sum()))
                load = max(b, 0.0) * b * b / (b * b + se * se)
            info.update({"b": b, "se": se, "load": load})
        else:
            raise ValueError("mode must be 'raw' or 'shrunk'")
        mu = self.scale * load * f * H + self.bias
        var, cov, beta = _sample_moments(obs, h, self.vol_lookback, self.cov_shrink)
        return Estimates(obs.assets, np.nan_to_num(mu), var, cov, beta, info=info)


@dataclass
class OracleMeanEstimator:
    """Parameter oracle: true conditional expected excess return over the holding interval
    (``OracleInfo.mu_hold - cash_hold``), sample variances. It knows the DGP's parameters and
    current state, not future shocks; a benchmark for estimation error, not a strategy."""

    vol_lookback: int = 63
    cov_shrink: float = 0.5
    name: str = "oracle_mean"
    access: Access = "parameter_oracle"

    def params(self) -> dict:
        return {"vol_lookback": self.vol_lookback, "cov_shrink": self.cov_shrink}

    def __call__(self, obs: Observation, oracle: OracleInfo | None, h: int) -> Estimates:
        if oracle is None or oracle.mu_hold is None:
            raise ValueError("OracleMeanEstimator needs parameter_oracle access")
        mu = (oracle.mu_hold - oracle.cash_hold).reindex(obs.assets).to_numpy(float)
        var, cov, beta = _sample_moments(obs, h, self.vol_lookback, self.cov_shrink)
        return Estimates(obs.assets, mu, var, cov, beta)


@dataclass
class EventEstimator:
    """Binary events in the first overnight gap a new position carries, with their published
    stated probabilities. mu = p * up - (1 - p) * down for assets with such an event, NaN
    otherwise (no event, no binary estimate)."""

    vol_lookback: int = 63
    name: str = "event"

    def params(self) -> dict:
        return {"vol_lookback": self.vol_lookback}

    def __call__(self, obs: Observation, oracle: OracleInfo | None, h: int) -> Estimates:
        m = len(obs.assets)
        p, up, dn = np.full(m, np.nan), np.full(m, np.nan), np.full(m, np.nan)
        ev = obs.events
        tgt = obs.first_exposed_session
        if len(ev) and tgt is not None:
            col = {a: j for j, a in enumerate(obs.assets)}
            for _, row in ev[ev["session"] == tgt].iterrows():
                j = col[row["asset"]]
                p[j], up[j], dn[j] = row["stated_p"], row["up"], row["down"]
        mu = p * up - (1 - p) * dn
        var, cov, beta = _sample_moments(obs, h, self.vol_lookback, 0.5)
        return Estimates(obs.assets, mu, var, cov, beta, p=p, up=up, down=dn)


# ------------------------------------------------------------------ eligibility
@dataclass
class EdgeAbove:
    """Eligible when the estimated excess return per session exceeds ``threshold``."""

    threshold: float = 0.0
    top_k: int | None = None

    def params(self) -> dict:
        return {"threshold": self.threshold, "top_k": self.top_k}

    def __call__(self, est: Estimates, h: int) -> np.ndarray:
        mu = np.where(np.isfinite(est.mu), est.mu, -np.inf) / h
        ok = mu > self.threshold
        if self.top_k is not None and ok.sum() > self.top_k:
            order = np.lexsort((np.arange(len(mu)), -mu))
            keep = np.zeros_like(ok)
            keep[order[: self.top_k]] = True
            ok &= keep
        return ok


@dataclass
class AllAssets:
    def params(self) -> dict:
        return {}

    def __call__(self, est: Estimates, h: int) -> np.ndarray:
        return np.ones(len(est.assets), bool)


# ------------------------------------------------------------------ sizers
def _cap_gross(w: np.ndarray, cap: float | None, gross: float) -> np.ndarray:
    w = np.maximum(w, 0.0)
    if cap is not None:
        w = np.minimum(w, cap)
    s = w.sum()
    return w * (gross / s) if s > gross else w


@dataclass
class CashSizer:
    def params(self) -> dict:
        return {}

    def __call__(self, est: Estimates, ok: np.ndarray) -> np.ndarray:
        return np.zeros(len(ok))


@dataclass
class EqualWeightSizer:
    gross: float = 1.0

    def params(self) -> dict:
        return {"gross": self.gross}

    def __call__(self, est, ok):
        n = int(ok.sum())
        return np.where(ok, self.gross / n, 0.0) if n else np.zeros(len(ok))


@dataclass
class FixedFractionSizer:
    """A fixed weight per eligible asset; scaled down only if their sum would exceed gross."""

    fraction: float = 0.10
    gross: float = 1.0

    def params(self) -> dict:
        return {"fraction": self.fraction, "gross": self.gross}

    def __call__(self, est, ok):
        return _cap_gross(np.where(ok, self.fraction, 0.0), None, self.gross)


@dataclass
class InverseVolSizer:
    gross: float = 1.0

    def params(self) -> dict:
        return {"gross": self.gross}

    def __call__(self, est, ok):
        inv = np.where(ok, 1.0 / np.sqrt(np.maximum(est.var, 1e-12)), 0.0)
        s = inv.sum()
        return inv * (self.gross / s) if s > 0 else inv


@dataclass
class ScenarioLossSizer:
    """Size so that two stated scenarios stay within loss budgets (fractions of equity):

    - single name: each held asset falls by ``floor`` (the downside-floor assumption, e.g. 0.5 =
      a 50% loss); weight <= ``name_budget / floor``;
    - common driver: every held asset moves by beta_i * ``driver_shock`` (beta estimated against
      the equal-weight average); if sum w_i * beta_i * driver_shock > ``driver_budget``, all
      weights are scaled down together.

    Then gross <= 1. Losses are computed as L = sum_i w_i * l_i, never by adding standalone
    scenario losses (M3.1). Weights do not depend on expected returns: this is a risk rule
    applied to whatever the eligibility rule admits."""

    name_budget: float = 0.05
    floor: float = 0.50
    driver_shock: float = 0.30
    driver_budget: float = 0.20
    gross: float = 1.0

    def params(self) -> dict:
        return {
            k: getattr(self, k) for k in ("name_budget", "floor", "driver_shock", "driver_budget", "gross")
        }

    def __call__(self, est, ok):
        if not (0 < self.floor <= 1):
            raise ValueError("floor must lie in (0, 1]")
        w = np.where(ok, self.name_budget / self.floor, 0.0)
        beta = est.beta if est.beta is not None else np.ones(len(ok))
        loss = float((w * np.maximum(beta, 0.0)).sum() * self.driver_shock)
        if loss > self.driver_budget:
            w = w * (self.driver_budget / loss)
        return _cap_gross(w, None, self.gross)


@dataclass
class KellySizer:
    """Capped fractional Kelly; see the module docstring for the two return models."""

    fraction: float = 0.5
    cap: float | None = 0.25
    gross: float = 1.0
    model: str = "gaussian"
    use_cov: bool = True

    def params(self) -> dict:
        return {k: getattr(self, k) for k in ("fraction", "cap", "gross", "model", "use_cov")}

    def __call__(self, est, ok):
        m = len(ok)
        w = np.zeros(m)
        if self.model == "binary":
            if est.p is None:
                raise ValueError("binary Kelly needs binary estimates (EventEstimator)")
            has = ok & np.isfinite(est.p) & (est.down > 0) & (est.up > 0)
            f = np.where(
                has, est.p / np.where(has, est.down, 1) - (1 - est.p) / np.where(has, est.up, 1), 0.0
            )
            w = self.fraction * np.maximum(f, 0.0)
            return _cap_gross(w, self.cap, self.gross)
        if self.model != "gaussian":
            raise ValueError("model must be 'gaussian' or 'binary'")
        idx = np.nonzero(ok & np.isfinite(est.mu))[0]
        S = est.cov if (self.use_cov and est.cov is not None) else np.diag(est.var)
        while len(idx):
            sub = S[np.ix_(idx, idx)]
            try:
                x = np.linalg.solve(sub, est.mu[idx])
            except np.linalg.LinAlgError:
                x = est.mu[idx] / np.diag(sub)
            if (x > 0).all():
                w[idx] = x
                break
            idx = idx[x > 0]
        return _cap_gross(self.fraction * w, self.cap, self.gross)


@dataclass
class SizedPolicy(Policy):
    """Eligibility from ``elig_est`` + ``rule``; sizes from ``size_est`` (default: the same
    estimator) + ``sizer``. Access is the highest any estimator needs."""

    name: str = "sized"
    elig_est: object = field(default_factory=ForecastEstimator)
    rule: object = field(default_factory=EdgeAbove)
    sizer: object = field(default_factory=EqualWeightSizer)
    size_est: object | None = None
    rebalance_every: int = 5

    def __post_init__(self):
        acc = [getattr(e, "access", "observable") for e in (self.elig_est, self.size_est) if e is not None]
        self.access = "parameter_oracle" if "parameter_oracle" in acc else "observable"

    def params(self):
        def d(o):
            return None if o is None else {"class": type(o).__name__, **o.params()}

        return {
            "elig_est": d(self.elig_est),
            "rule": d(self.rule),
            "sizer": d(self.sizer),
            "size_est": d(self.size_est),
            "h": self.rebalance_every,
        }

    def decide(self, obs: Observation, oracle: OracleInfo | None) -> Mapping[str, float]:
        h = self.rebalance_every
        e1 = self.elig_est(obs, oracle, h)
        ok = self.rule(e1, h)
        e2 = e1 if self.size_est is None else self.size_est(obs, oracle, h)
        w = self.sizer(e2, ok)
        return {a: float(x) for a, x in zip(obs.assets, w, strict=True) if x > 1e-12}
