"""Exposure-matched sizing decomposition (M3.2 follow-up, 2026-12-24): ``w_i(t) = g(t) * q_i(t)``.

Every policy here writes its target weights as a target gross exposure ``g(t)`` (the sum of the
target weights, before execution) times a relative allocation ``q(t)`` (non-negative, summing to
1 over the assets it holds). Two policies can then share ``g`` and differ only in ``q``, or share
``q`` and differ only in ``g``, so a performance difference can be attributed to one mechanism at
a time. ``g`` is a *target*: realized post-execution exposure also moves with prices between
rebalances and with costs, and the runner reports it separately (``mean_gross``,
``mean_gross_overnight``, ``mean_gross_intraday``).

Relative-allocation rules (``q``), all computed from the same ``Estimates`` (the M3.2
``ForecastEstimator``: mu = forecast x horizon multiplier, var and cov from 63 sessions of returns
with correlations shrunk halfway to zero) over the same eligible set:

========================  ===============================================================
``QEqual``                equal over eligible assets
``QRank``                 proportional to the rank of mu among eligible assets (1 = lowest)
``QLinear``               proportional to mu (positive on the eligible set by construction)
``QConfidence``           proportional to a per-asset forecast precision weight
                          b^2 / (b^2 + se^2) from that asset's own track record
``QInvVol``               proportional to 1 / sigma
``QSigVol``               proportional to mu / sigma
``QDiagKelly``            proportional to mu / sigma^2 (Kelly with a diagonal covariance)
``QCovKelly``             normalized long-only active-set solution of Sigma q = mu, unclipped
``QKellyExact``           exact constrained Kelly (0 <= w <= cap, sum <= 1) by SLSQP, normalized
``QKellyRef``             the existing ``KellySizer`` weights (fraction, cap, gross), normalized;
                          with ``GKelly`` of the same sizer it reproduces that policy exactly
``QSupportEqual``         equal over the assets another rule holds (e.g. Kelly's support)
``QShuffled``             another rule's weight values, assigned to randomly chosen eligible
                          assets (fresh, persistent or slowly changing assignment)
``QRankPreserving``       another rule's weight values, assigned by the rank of mu
========================  ===============================================================

Gross rules (``g``): ``GKelly`` (the sum of an existing Kelly sizer's weights: that policy's
endogenous target exposure), ``GConst``, ``GBreadth`` (share of the universe that is eligible,
a schedule that does not use Kelly), ``GFull`` (1 whenever something is eligible).

Risk matching (``match=``): instead of matching gross, scale ``q`` so that a stated ex-ante risk
measure equals that of a reference ``(q, g)`` pair at the same decision, using only decision-time
estimates: ``"vol"`` (sqrt(w' Sigma w) with the estimator's shrunk covariance) or ``"driver"``
(the M3.1 common-driver scenario loss, sum_i w_i max(beta_i, 0), beta estimated against the
equal-weight average). The result is capped at gross 1.

Caps: one per-name cap for every rule (default 0.25, the M3.2 Kelly cap), applied by water-filling:
weights above the cap are set to it and the excess is spread over the uncapped assets in
proportion to their ``q``. If ``g`` exceeds ``cap x (number of assets with q > 0)`` the target is
infeasible; the policy then holds every such asset at the cap and records the shortfall
(``diag``). The existing ``KellySizer`` clips at the cap *without* redistribution; that is why
``QKellyRef`` uses its weights as they are instead of re-capping them.

Kelly-matched exposure (``GKelly``) is a diagnostic: it needs the Kelly computation to choose
``g``, so a policy that uses it is not an implementable alternative independent of Kelly.

Research code for synthetic experiments only. Long-only, unlevered.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from pts.portfolio.harness.policies import Observation, OracleInfo, Policy
from pts.portfolio.harness.sizing import EdgeAbove, Estimates, ForecastEstimator, KellySizer

_EPS = 1e-12


@dataclass
class Ctx:
    est: Estimates
    ok: np.ndarray  # eligible assets
    h: int
    obs: Observation
    rng: np.random.Generator
    state: dict  # per-path, per-policy memory (assignment priorities)
    cache: dict = field(default_factory=dict)


def _norm(x: np.ndarray) -> np.ndarray:
    x = np.where(np.isfinite(x), np.maximum(x, 0.0), 0.0)
    s = x.sum()
    return x / s if s > _EPS else np.zeros_like(x)


def _sd(est: Estimates) -> np.ndarray:
    return np.sqrt(np.maximum(est.var, _EPS))


# ------------------------------------------------------------------------ q rules
@dataclass
class QEqual:
    name: str = "equal"

    def __call__(self, c: Ctx) -> np.ndarray:
        return _norm(c.ok.astype(float))


@dataclass
class QRank:
    name: str = "rank"

    def __call__(self, c: Ctx) -> np.ndarray:
        idx = np.nonzero(c.ok)[0]
        q = np.zeros(len(c.ok))
        if len(idx):
            mu = c.est.mu[idx]
            order = np.lexsort((-idx, mu))  # ascending mu; ties: lower index ranks higher
            r = np.empty(len(idx))
            r[order] = np.arange(1, len(idx) + 1)
            q[idx] = r
        return _norm(q)


@dataclass
class QLinear:
    name: str = "linear"

    def __call__(self, c: Ctx) -> np.ndarray:
        return _norm(np.where(c.ok, c.est.mu, 0.0))


@dataclass
class QInvVol:
    name: str = "invvol"

    def __call__(self, c: Ctx) -> np.ndarray:
        return _norm(np.where(c.ok, 1.0 / _sd(c.est), 0.0))


@dataclass
class QSigVol:
    name: str = "sigvol"

    def __call__(self, c: Ctx) -> np.ndarray:
        return _norm(np.where(c.ok, c.est.mu / _sd(c.est), 0.0))


@dataclass
class QDiagKelly:
    name: str = "diagkelly"

    def __call__(self, c: Ctx) -> np.ndarray:
        return _norm(np.where(c.ok, c.est.mu / np.maximum(c.est.var, _EPS), 0.0))


def active_set_kelly(mu: np.ndarray, S: np.ndarray, ok: np.ndarray) -> np.ndarray:
    """The M3.2 long-only procedure: solve S x = mu on the candidate set, drop every asset with
    a non-positive solution, re-solve, until all are positive. Returns x (unscaled, unclipped).
    Same algorithm as ``KellySizer`` (audited in KELLY_DECOMPOSITION.md section 3)."""
    m = len(ok)
    w = np.zeros(m)
    idx = np.nonzero(ok & np.isfinite(mu))[0]
    while len(idx):
        sub = S[np.ix_(idx, idx)]
        try:
            x = np.linalg.solve(sub, mu[idx])
        except np.linalg.LinAlgError:
            x = mu[idx] / np.diag(sub)
        if (x > 0).all():
            w[idx] = x
            break
        idx = idx[x > 0]
    return w


@dataclass
class QCovKelly:
    name: str = "covkelly"

    def __call__(self, c: Ctx) -> np.ndarray:
        S = c.est.cov if c.est.cov is not None else np.diag(c.est.var)
        return _norm(active_set_kelly(c.est.mu, S, c.ok))


@dataclass
class QKellyRef:
    """Weights of an existing ``KellySizer`` (default: raw half Kelly, cap 0.25), normalized."""

    sizer: KellySizer = field(default_factory=lambda: KellySizer(0.5))
    name: str = "kellyref"

    def weights(self, c: Ctx) -> np.ndarray:
        key = ("kelly", id(self.sizer))
        if key not in c.cache:
            c.cache[key] = self.sizer(c.est, c.ok)
        return c.cache[key]

    def __call__(self, c: Ctx) -> np.ndarray:
        return _norm(self.weights(c))


def exact_box_kelly(
    mu: np.ndarray, S: np.ndarray, lam: float, cap: float | None, gross: float, w0: np.ndarray | None = None
) -> np.ndarray:
    """Exact argmax of lam * w'mu - w'S w / 2 s.t. 0 <= w <= cap, sum w <= gross (SLSQP on at most
    a few dozen variables). The audit reference for what ``KellySizer``'s clip-then-scale
    approximates; used by ``QKellyExact`` only."""
    from scipy.optimize import minimize

    n = len(mu)
    if n == 0:
        return np.zeros(0)
    hi = np.inf if cap is None else cap
    x0 = np.zeros(n) if w0 is None else np.clip(w0, 0.0, hi)
    r = minimize(
        lambda w: -(lam * w @ mu - 0.5 * w @ S @ w),
        x0,
        jac=lambda w: -(lam * mu - S @ w),
        bounds=[(0.0, cap)] * n,
        constraints=[{"type": "ineq", "fun": lambda w: gross - w.sum(), "jac": lambda w: -np.ones(n)}],
        method="SLSQP",
        options={"ftol": 1e-15, "maxiter": 500},
    )
    return np.clip(r.x, 0.0, hi)


@dataclass
class QKellyExact:
    """Exact constrained Gaussian Kelly (``exact_box_kelly``) on the eligible set, normalized.
    With ``GKellyExact`` it is the policy the existing sizer approximates."""

    lam: float = 0.5
    cap: float | None = 0.25
    gross: float = 1.0
    name: str = "kellyexact"

    def weights(self, c: Ctx) -> np.ndarray:
        key = ("kexact", self.lam, self.cap, self.gross)
        if key not in c.cache:
            w = np.zeros(len(c.ok))
            idx = np.nonzero(c.ok & np.isfinite(c.est.mu))[0]
            if len(idx):
                S = c.est.cov if c.est.cov is not None else np.diag(c.est.var)
                w0 = KellySizer(self.lam, self.cap, self.gross)(c.est, c.ok)[idx]
                w[idx] = exact_box_kelly(
                    c.est.mu[idx], S[np.ix_(idx, idx)], self.lam, self.cap, self.gross, w0
                )
            w[w < 1e-10] = 0.0
            c.cache[key] = w
        return c.cache[key]

    def __call__(self, c: Ctx) -> np.ndarray:
        return _norm(self.weights(c))


@dataclass
class QSupportEqual:
    """Equal weights over the assets that ``base`` holds."""

    base: object = field(default_factory=QKellyRef)
    name: str = "support_equal"

    def __call__(self, c: Ctx) -> np.ndarray:
        return _norm((self.base(c) > _EPS).astype(float))


def _assign(values: np.ndarray, targets: np.ndarray, priority: np.ndarray, m: int) -> np.ndarray:
    """Give the largest value to the target with the highest priority, and so on."""
    q = np.zeros(m)
    v = np.sort(values)[::-1]
    order = targets[np.lexsort((targets, -priority[targets]))]
    q[order[: len(v)]] = v
    return q


@dataclass
class QShuffled:
    """``base``'s non-zero weight values (count, distribution and concentration preserved)
    assigned to eligible assets in an order that ignores every estimate.

    ``mode``: ``"fresh"`` draws a new random order at each decision; ``"persistent"`` draws
    one order per path; ``"slow"`` lets each asset's random priority follow an AR(1) with
    coefficient ``rho`` per decision (``rho = 0.95`` is a half-life of about 13.5 decisions).
    Priorities come from the policy's own random stream (``Policy.reset``), never from data."""

    base: object = field(default_factory=QKellyRef)
    mode: str = "fresh"
    rho: float = 0.95
    name: str = "shuffled"

    def __call__(self, c: Ctx) -> np.ndarray:
        if self.mode not in ("fresh", "persistent", "slow"):
            raise ValueError("mode must be fresh, persistent or slow")
        m = len(c.ok)
        st = c.state
        if self.mode == "fresh" or "prio" not in st:
            st["prio"] = c.rng.standard_normal(m)
        elif self.mode == "slow":
            st["prio"] = self.rho * st["prio"] + math.sqrt(1 - self.rho**2) * c.rng.standard_normal(m)
        b = self.base(c)
        vals = b[b > _EPS]
        return _assign(vals, np.nonzero(c.ok)[0], st["prio"], m)


@dataclass
class QSupportShuffled:
    """``base``'s non-zero weight values reassigned only among the assets ``base`` already holds.

    Support, weight distribution, gross and concentration are exactly ``base``'s; only which
    held asset gets which value changes. Priorities are fixed per path: ``prio`` if given (one
    value per asset, set by the caller, e.g. from a seeded generator), otherwise drawn once per
    path from the policy's own random stream. The largest value goes to the held asset with the
    highest priority. Priorities never depend on data."""

    base: object = field(default_factory=QKellyRef)
    prio: np.ndarray | None = None
    name: str = "support_shuffled"

    def __call__(self, c: Ctx) -> np.ndarray:
        m = len(c.ok)
        st = c.state
        if "prio" not in st:
            st["prio"] = np.asarray(self.prio, float) if self.prio is not None else c.rng.random(m)
        b = self.base(c)
        held = np.nonzero(b > _EPS)[0]
        return _assign(b[held], held, st["prio"], m)


@dataclass
class QTopK:
    """Equal weights over the ``k`` eligible assets with the highest estimated mu, where ``k``
    is the number of assets ``base`` holds at this decision (ties: lower index first).

    ``k`` comes from ``base``, so this is a diagnostic control, not a rule that stands alone."""

    base: object = field(default_factory=QKellyRef)
    name: str = "topk"

    def __call__(self, c: Ctx) -> np.ndarray:
        k = int((self.base(c) > _EPS).sum())
        idx = np.nonzero(c.ok & np.isfinite(c.est.mu))[0]
        q = np.zeros(len(c.ok))
        if k == 0 or len(idx) == 0:
            return q
        order = idx[np.lexsort((idx, -c.est.mu[idx]))]
        q[order[:k]] = 1.0
        return _norm(q)


@dataclass
class QTopFixed:
    """Equal weights over the ``k`` eligible assets with the highest estimated mu (fewer if
    fewer are eligible; ties: lower index first). Uses no other rule's output."""

    k: int = 3
    name: str = "topfixed"

    def __call__(self, c: Ctx) -> np.ndarray:
        idx = np.nonzero(c.ok & np.isfinite(c.est.mu))[0]
        q = np.zeros(len(c.ok))
        if len(idx):
            q[idx[np.lexsort((idx, -c.est.mu[idx]))][: self.k]] = 1.0
        return _norm(q)


@dataclass
class QAboveMean:
    """Among eligible assets, keep those whose estimated mu is at least the mean estimated mu
    of the eligible set; weight them equally (``weighting="equal"``) or in proportion to mu
    (``"linear"``). A second, forecast-only threshold; uses no other rule's output."""

    weighting: str = "equal"
    name: str = "abovemean"

    def __call__(self, c: Ctx) -> np.ndarray:
        if self.weighting not in ("equal", "linear"):
            raise ValueError("weighting must be equal or linear")
        idx = np.nonzero(c.ok & np.isfinite(c.est.mu))[0]
        q = np.zeros(len(c.ok))
        if len(idx):
            mu = c.est.mu[idx]
            keep = idx[mu >= mu.mean() - 1e-15]
            q[keep] = 1.0 if self.weighting == "equal" else np.maximum(c.est.mu[keep], 0.0)
        return _norm(q)


@dataclass
class QRankPreserving:
    """``base``'s weight values assigned to eligible assets in order of estimated mu."""

    base: object = field(default_factory=QKellyRef)
    name: str = "rankpres"

    def __call__(self, c: Ctx) -> np.ndarray:
        b = self.base(c)
        vals = b[b > _EPS]
        mu = np.where(np.isfinite(c.est.mu), c.est.mu, -np.inf)
        return _assign(vals, np.nonzero(c.ok)[0], mu, len(c.ok))


@dataclass
class QConfidence:
    """Proportional to a per-asset precision weight pi_j = b_j^2 / (b_j^2 + se_j^2) (0 if
    b_j <= 0), where b_j is the OLS loading of asset j's next open-to-close excess return on its
    published forecast over the last ``lookback`` resolved sessions and se_j its standard error.
    The size of the current forecast does not enter (only its track record). If no eligible asset
    has a positive precision weight, the rule falls back to equal weights over eligible assets."""

    lookback: int = 252
    name: str = "confidence"

    def __call__(self, c: Ctx) -> np.ndarray:
        obs = c.obs
        F = obs.forecast.to_numpy()[-(self.lookback + 1) :]
        Op = obs.open.to_numpy()[-(self.lookback + 1) :]
        Cc = obs.close_array()[-(self.lookback + 1) :]
        r = (Cc / Op - 1.0)[1:]
        rf = obs.cash_rate.to_numpy()[-len(r) :][:, None]
        Y, X = r - rf, F[:-1]
        m = len(c.ok)
        pi = np.zeros(m)
        for j in np.nonzero(c.ok)[0]:
            x, y = X[:, j], Y[:, j]
            k = np.isfinite(x) & np.isfinite(y)
            x, y = x[k], y[k]
            if len(x) < 30:
                continue
            xm, ym = x - x.mean(), y - y.mean()
            sxx = float((xm * xm).sum())
            if sxx <= 0:
                continue
            b = float((xm * ym).sum() / sxx)
            res = ym - b * xm
            se2 = float((res * res).sum() / (len(x) - 2) / sxx)
            pi[j] = b * b / (b * b + se2) if b > 0 else 0.0
        q = _norm(pi)
        return q if q.sum() > 0 else _norm(c.ok.astype(float))


# ------------------------------------------------------------------------ g rules
@dataclass
class GKelly:
    """Target gross of an existing Kelly sizer (sum of its capped, scaled weights)."""

    ref: QKellyRef = field(default_factory=QKellyRef)
    name: str = "gkelly"

    def __call__(self, c: Ctx) -> float:
        return float(self.ref.weights(c).sum())


@dataclass
class GKellyExact:
    """Target gross of the exact constrained Kelly solution."""

    ref: QKellyExact = field(default_factory=QKellyExact)
    name: str = "gkellyexact"

    def __call__(self, c: Ctx) -> float:
        return float(self.ref.weights(c).sum())


@dataclass
class GConst:
    g: float = 0.7
    name: str = "gconst"

    def __call__(self, c: Ctx) -> float:
        return self.g if c.ok.any() else 0.0


@dataclass
class GBreadth:
    """Share of the universe that is eligible (does not use Kelly)."""

    name: str = "gbreadth"

    def __call__(self, c: Ctx) -> float:
        return float(c.ok.mean())


@dataclass
class GFull:
    name: str = "gfull"

    def __call__(self, c: Ctx) -> float:
        return 1.0 if c.ok.any() else 0.0


# ------------------------------------------------------------------------ helpers
def cap_fill(g: float, q: np.ndarray, cap: float | None) -> tuple[np.ndarray, float]:
    """Weights g * q with a per-name cap, excess redistributed in proportion to q among the
    uncapped assets (water-filling). Returns (weights, shortfall >= 0). Deterministic."""
    w = g * q
    if cap is None or g <= 0:
        return w, 0.0
    support = q > _EPS
    if g > cap * support.sum() + 1e-12:
        w = np.where(support, cap, 0.0)
        return w, float(g - w.sum())
    fixed = np.zeros(len(q), bool)
    for _ in range(len(q) + 1):
        over = (w > cap + 1e-15) & ~fixed
        if not over.any():
            break
        fixed |= over
        rest = g - cap * fixed.sum()
        free = support & ~fixed
        qs = q[free].sum()
        w = np.where(fixed, cap, np.where(free, rest * q / qs if qs > 0 else 0.0, 0.0))
    return w, 0.0


def risk_vol(w: np.ndarray, est: Estimates) -> float:
    S = est.cov if est.cov is not None else np.diag(est.var)
    return float(math.sqrt(max(w @ S @ w, 0.0)))


def risk_driver(w: np.ndarray, est: Estimates) -> float:
    beta = est.beta if est.beta is not None else np.ones(len(w))
    return float((w * np.maximum(beta, 0.0)).sum())


RISK = {"vol": risk_vol, "driver": risk_driver}


def concentration(w: np.ndarray) -> dict[str, float]:
    g = float(w.sum())
    if g <= _EPS:
        return {"herfindahl": float("nan"), "eff_n": 0.0, "n_nonzero": 0.0}
    q = w / g
    hhi = float((q * q).sum())
    return {"herfindahl": hhi, "eff_n": 1.0 / hhi, "n_nonzero": float((w > _EPS).sum())}


# ------------------------------------------------------------------------ policy
@dataclass
class GQPolicy(Policy):
    """Target weights ``cap_fill(g, q, cap)`` on the eligible set of ``est`` + ``rule``.

    ``match=("vol" | "driver", ref_q, ref_g)`` replaces ``g`` by the gross at which this
    ``q`` has the same ex-ante risk as ``cap_fill(ref_g, ref_q, cap)`` (capped at 1)."""

    name: str = "gq"
    q: object = field(default_factory=QEqual)
    g: object = field(default_factory=GFull)
    est: object = field(default_factory=ForecastEstimator)
    rule: object = field(default_factory=lambda: EdgeAbove(0.0))
    cap: float | None = 0.25
    match: tuple | None = None
    rebalance_every: int = 5
    diag: list = field(default_factory=list, repr=False)

    def params(self) -> dict:
        def d(o):
            if o is None:
                return None
            out = {"class": type(o).__name__}
            for k, v in vars(o).items():
                out[k] = d(v) if hasattr(v, "__dict__") and not isinstance(v, int | float | str) else v
            return out

        m = None if self.match is None else [self.match[0], d(self.match[1]), d(self.match[2])]
        return {
            "q": d(self.q),
            "g": d(self.g),
            "est": d(self.est),
            "rule": d(self.rule),
            "cap": self.cap,
            "match": m,
            "h": self.rebalance_every,
        }

    def reset(self, assets: Sequence[str], rng: np.random.Generator) -> None:
        self._rng = rng
        self._state: dict = {}
        self.diag = []

    def decide(self, obs: Observation, oracle: OracleInfo | None) -> Mapping[str, float]:
        h = self.rebalance_every
        est = self.est(obs, oracle, h)
        ok = self.rule(est, h)
        c = Ctx(est, ok, h, obs, getattr(self, "_rng", np.random.default_rng(0)), getattr(self, "_state", {}))
        q = self.q(c)
        g_target = float(self.g(c))
        if self.match is not None:
            kind, rq, rg = self.match
            ref_w, _ = cap_fill(float(rg(c)), rq(c), self.cap)
            r_ref = RISK[kind](ref_w, est)
            r_unit = RISK[kind](q, est)
            g_target = min(1.0, r_ref / r_unit) if r_unit > _EPS else 0.0
        w, short = cap_fill(g_target, q, self.cap)
        self.diag.append(
            {
                "t": obs.t,
                "g_target": g_target,
                "g_set": float(w.sum()),
                "shortfall": short,
                "n_eligible": int(ok.sum()),
                "vol_ex_ante": risk_vol(w, est),
                **concentration(w),
            }
        )
        return {a: float(x) for a, x in zip(obs.assets, w, strict=True) if x > 1e-12}
