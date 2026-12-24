"""Simulation of two-source fusion in a shortlist-then-confirm research process.

One decision round: N candidates with hidden true edge theta_i ~ N(0, tau^2). Source 1 (the
screen) reports X1 = theta + e1 for every candidate; the top k by X1 are shortlisted; source 2
reports X2 = theta + e2 for the shortlist only. A rule scores each shortlisted candidate and
accepts it when the score beats the trade cost. The value of a round is the sum of
(theta - cost) over accepted candidates (one unit of capital per accepted candidate; see
``docs/phase3/fusion/FUSION_EXPERIMENTS.md`` for why that matches the selection study S6).

Information boundary. Every rule except those labelled ORACLE sees only:
  - X1 for the current round, X2 for its shortlist;
  - a calibration history of ``n_cal`` resolved candidates from earlier rounds, each with
    (X1, X2, Y), where Y = theta + eta is the realized outcome, not theta itself;
  - the nominal ("stated") SDs and correlation, for the rules that use stated parameters.
The calibration history is drawn from rounds strictly before the current one, so nothing a
rule fits can contain the current outcome.

Departures from the textbook model (all off by default), each independently configurable:
  r_cal          error correlation in the calibration rounds (time-varying correlation)
  s2_stated_scale, r_stated   what the stated-parameter rules believe
  shared_sd      a per-candidate error shared by both sources with EQUAL loading
  round_bias_sd  a per-round bias common to every candidate and both sources
  df             Student-t errors (scaled to unit variance) instead of Gaussian
  delta_sd       source 2 measures theta + delta, a related but different quantity
  hetero         lognormal spread of source-1 error SDs across candidates (unknown to rules)
  cal_from       'shortlist' (calibrate on shortlisted candidates, as in practice) or 'random'
  p_regime_b, s2_b, r_b   a second regime with different source-2 reliability
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace

import numpy as np
from scipy import stats

from pts.portfolio.harness.rng import stream

CHUNK = 250  # paths per chunk; fixed so that results do not depend on the total path count


@dataclass(frozen=True)
class World:
    n: int = 100
    k: int = 10
    tau: float = 1.0
    s1: float = 1.0
    s2: float = 0.5
    r: float = 0.9
    cost: float = 0.25
    n_cal: int = 100
    sigma_y: float = 1.0  # outcome noise: Y = theta + eta
    r_cal: float | None = None
    s2_stated_scale: float = 1.0
    r_stated: float | None = None
    shared_sd: float = 0.0
    round_bias_sd: float = 0.0
    df: float | None = None
    delta_sd: float = 0.0
    hetero: float = 0.0
    cal_from: str = "shortlist"
    p_regime_b: float = 0.0
    s2_b: float = 1.0
    r_b: float = 0.3

    def __post_init__(self):
        if not 1 <= self.k <= self.n:
            raise ValueError("need 1 <= k <= n")
        for name in ("r", "r_b") + (("r_cal",) if self.r_cal is not None else ()):
            if not -1 < getattr(self, name) < 1:
                raise ValueError(f"{name} must lie strictly inside (-1, 1)")
        if self.r_stated is not None and not -1 < self.r_stated < 1:
            raise ValueError("r_stated must lie strictly inside (-1, 1)")
        if self.n_cal < 10:
            raise ValueError("n_cal must be >= 10 (the regression rules need a sample)")
        if self.cal_from not in ("shortlist", "random"):
            raise ValueError("cal_from must be 'shortlist' or 'random'")
        if self.df is not None and self.df <= 2:
            raise ValueError("df must be > 2 (finite variance)")
        if not 0 <= self.p_regime_b <= 1:
            raise ValueError("p_regime_b must be in [0, 1]")


def _std_t(z: np.ndarray, df: float | None) -> np.ndarray:
    if df is None:
        return z
    return stats.t.ppf(stats.norm.cdf(z), df) / math.sqrt(df / (df - 2))


def _round(w: World, g: np.random.Generator, p: int, r_err: float) -> dict[str, np.ndarray]:
    """One round for p paths. Draws every component in a fixed layout (common random numbers)."""
    n = w.n
    z = g.standard_normal((8, p, n))
    u_reg = g.random((p, 1))
    z_bias = g.standard_normal((p, 1))
    regime_b = u_reg < w.p_regime_b
    s2 = np.where(regime_b, w.s2_b, w.s2)
    rr = np.where(regime_b, w.r_b, r_err)
    s1_i = w.s1 * np.exp(w.hetero * z[3] - w.hetero**2 / 2)
    z1, z2 = _std_t(z[1], w.df), _std_t(z[2], w.df)
    theta = w.tau * z[0]
    shared = w.shared_sd * _std_t(z[4], w.df)
    bias = w.round_bias_sd * z_bias
    delta = w.delta_sd * z[5]
    e1 = s1_i * z1 + shared + bias
    e2 = s2 * (rr * z1 + np.sqrt(1 - rr**2) * z2) + shared + delta + bias
    y = theta + w.sigma_y * z[6]
    return {
        "theta": theta,
        "x1": theta + e1,
        "x2": theta + e2,
        "y": y,
        "s1_i": s1_i,
        "s2": np.broadcast_to(s2, (p, n)),
        "rr": np.broadcast_to(rr, (p, n)),
        "rank_u": z[7],
    }


def _topk(score: np.ndarray, k: int) -> np.ndarray:
    idx = np.argpartition(-score, k - 1, axis=1)[:, :k]
    m = np.zeros(score.shape, bool)
    np.put_along_axis(m, idx, True, axis=1)
    return m


def _take(d: dict, mask: np.ndarray, k: int) -> dict:
    """Keep the k masked candidates of each path, in index order -> arrays (p, k)."""
    p = mask.shape[0]
    return {key: v[mask].reshape(p, k) for key, v in d.items()}


def draw_calibration(w: World, seed: int, chunk: int, p: int) -> dict[str, np.ndarray]:
    """Resolved candidates from earlier rounds: (p, n_cal) arrays of x1, x2, y."""
    r_err = w.r if w.r_cal is None else w.r_cal
    n_rounds = math.ceil(w.n_cal / w.k)
    parts = []
    for i in range(n_rounds):
        d = _round(w, stream(seed, "fusion", "cal", chunk, i), p, r_err)
        mask = _topk(d["x1"], w.k) if w.cal_from == "shortlist" else _topk(d["rank_u"], w.k)
        parts.append(_take({kk: d[kk] for kk in ("x1", "x2", "y")}, mask, w.k))
    return {kk: np.concatenate([q[kk] for q in parts], axis=1)[:, : w.n_cal] for kk in ("x1", "x2", "y")}


def draw_current(w: World, seed: int, chunk: int, p: int) -> dict[str, np.ndarray]:
    d = _round(w, stream(seed, "fusion", "now", chunk), p, w.r)
    short = _topk(d["x1"], w.k)
    return _take(d, short, w.k)


# ----------------------------------------------------------------------------- fitting helpers


def _ols(y: np.ndarray, cols: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Batched OLS with an intercept. Returns beta (p, q), (Z'Z)^{-1} (p, q, q), SSE (p,)."""
    z = np.stack([np.ones_like(y), *cols], axis=-1)
    zz = np.einsum("pti,ptj->pij", z, z)
    zy = np.einsum("pti,pt->pi", z, y)
    inv = np.linalg.inv(zz)
    beta = np.einsum("pij,pj->pi", inv, zy)
    resid = y - np.einsum("pti,pi->pt", z, beta)
    return beta, inv, (resid**2).sum(axis=1)


def _apply(beta: np.ndarray, cols: list[np.ndarray]) -> np.ndarray:
    out = beta[:, :1].copy()
    for j, c in enumerate(cols):
        out = out + beta[:, j + 1 : j + 2] * c
    return out


def _direction_fit(cal: dict, cur: dict, w1: np.ndarray, w2: np.ndarray) -> np.ndarray:
    """Fix the combination direction (w1, w2) per path; fit intercept and scale on calibration."""
    sc = w1[:, None] * cal["x1"] + w2[:, None] * cal["x2"]
    beta, _, _ = _ols(cal["y"], [sc])
    return _apply(beta, [w1[:, None] * cur["x1"] + w2[:, None] * cur["x2"]])


def _gls_dir(s11, s22, s12) -> tuple[np.ndarray, np.ndarray]:
    """Relative GLS weights from a 2x2 error covariance (falls back to equal if singular)."""
    a, b = s22 - s12, s11 - s12
    tot = a + b
    bad = ~np.isfinite(tot) | (np.abs(tot) < 1e-12) | (s11 * s22 - s12**2 <= 1e-12)
    w1 = np.where(bad, 0.5, a / np.where(bad, 1.0, tot))
    return w1, 1 - w1


def _resid_cov(cal: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    r1, r2 = cal["x1"] - cal["y"], cal["x2"] - cal["y"]
    r1 = r1 - r1.mean(axis=1, keepdims=True)
    r2 = r2 - r2.mean(axis=1, keepdims=True)
    t = r1.shape[1]
    s11, s22, s12 = (r1**2).mean(axis=1), (r2**2).mean(axis=1), (r1 * r2).mean(axis=1)
    # Ledoit-Wolf intensity toward the diagonal target (zero correlation)
    pi12 = ((r1 * r2 - s12[:, None]) ** 2).mean(axis=1)
    gamma = np.maximum(s12**2, 1e-300)
    delta = np.clip(pi12 / gamma / t, 0.0, 1.0)
    return s11, s22, s12, delta


# ----------------------------------------------------------------------------- rules
# A rule maps (world, calibration, current shortlist) -> scores (p, k); accept if score > cost.
# Rules named oracle_* read hidden quantities and are reference points only.


def rule_topk_all(w, cal, cur):
    return np.full(cur["x1"].shape, np.inf)


def rule_cash(w, cal, cur):
    return np.full(cur["x1"].shape, -np.inf)


def rule_x1(w, cal, cur):
    beta, _, _ = _ols(cal["y"], [cal["x1"]])
    return _apply(beta, [cur["x1"]])


def rule_x2(w, cal, cur):
    beta, _, _ = _ols(cal["y"], [cal["x2"]])
    return _apply(beta, [cur["x2"]])


def rule_avg(w, cal, cur):
    p = cur["x1"].shape[0]
    return _direction_fit(cal, cur, np.full(p, 0.5), np.full(p, 0.5))


def rule_ivw_indep(w, cal, cur):
    """Inverse-variance weights from the STATED SDs, as if the errors were independent."""
    p = cur["x1"].shape[0]
    a, b = 1 / w.s1**2, 1 / (w.s2 * w.s2_stated_scale) ** 2
    return _direction_fit(cal, cur, np.full(p, a / (a + b)), np.full(p, b / (a + b)))


def rule_stated_bayes(w, cal, cur):
    """The textbook posterior with the STATED parameters and the known prior; no calibration."""
    s2 = w.s2 * w.s2_stated_scale
    r = w.r if w.r_stated is None else w.r_stated
    s12 = r * w.s1 * s2
    sx = np.array([[w.tau**2 + w.s1**2, w.tau**2 + s12], [w.tau**2 + s12, w.tau**2 + s2**2]])
    c = w.tau**2 * np.linalg.solve(sx, np.ones(2))
    return c[0] * cur["x1"] + c[1] * cur["x2"]


def rule_oracle_bayes(w, cal, cur):
    """ORACLE: the Gaussian posterior with the TRUE second moments of every error component,
    per candidate and regime (known covariance). Exact under Gaussian errors only."""
    t2 = w.tau**2
    bias2, sh2 = w.round_bias_sd**2, w.shared_sd**2
    s11 = cur["s1_i"] ** 2 + sh2 + bias2
    s22 = cur["s2"] ** 2 + sh2 + w.delta_sd**2 + bias2
    s12 = cur["rr"] * cur["s1_i"] * cur["s2"] + sh2 + bias2
    a, b, d = t2 + s11, t2 + s12, t2 + s22
    det = a * d - b * b
    c1, c2 = t2 * (d - b) / det, t2 * (a - b) / det
    return c1 * cur["x1"] + c2 * cur["x2"]


def rule_oracle_theta(w, cal, cur):
    """ORACLE (perfect foresight within the shortlist): accept exactly the profitable ones."""
    return cur["theta"]


def rule_ols(w, cal, cur):
    """Regression of the realized outcome on both estimates (unrestricted: weights may be < 0)."""
    beta, _, _ = _ols(cal["y"], [cal["x1"], cal["x2"]])
    return _apply(beta, [cur["x1"], cur["x2"]])


def rule_est_cov(w, cal, cur):
    """GLS direction from the sample covariance of the residuals X - Y. The outcome noise eta
    enters both residuals with equal loading; that adds sigma_y^2 * 1 1' to the covariance,
    which leaves the GLS direction unchanged (Sherman-Morrison) but inflates both variances.
    The scale is refitted on the calibration data, so only the direction matters here."""
    s11, s22, s12, _ = _resid_cov(cal)
    w1, w2 = _gls_dir(s11, s22, s12)
    return _direction_fit(cal, cur, w1, w2)


def rule_est_cov_lw(w, cal, cur):
    """As est_cov, with the residual correlation shrunk toward zero (Ledoit-Wolf intensity)."""
    s11, s22, s12, delta = _resid_cov(cal)
    w1, w2 = _gls_dir(s11, s22, (1 - delta) * s12)
    return _direction_fit(cal, cur, w1, w2)


def rule_nonneg(w, cal, cur):
    """Least squares with both weights >= 0 (best feasible fit among the four supports)."""
    y = cal["y"]
    b_full, _, sse_full = _ols(y, [cal["x1"], cal["x2"]])
    b1, _, sse1 = _ols(y, [cal["x1"]])
    b2, _, sse2 = _ols(y, [cal["x2"]])
    b0 = y.mean(axis=1)
    sse0 = ((y - b0[:, None]) ** 2).sum(axis=1)
    inf = np.inf
    cand = np.stack(
        [
            np.where((b_full[:, 1] >= 0) & (b_full[:, 2] >= 0), sse_full, inf),
            np.where(b1[:, 1] >= 0, sse1, inf),
            np.where(b2[:, 1] >= 0, sse2, inf),
            sse0,
        ],
        axis=1,
    )
    best = np.argmin(cand, axis=1)[:, None]
    s_full = _apply(b_full, [cur["x1"], cur["x2"]])
    s1 = _apply(b1, [cur["x1"]])
    s2 = _apply(b2, [cur["x2"]])
    s0 = np.broadcast_to(b0[:, None], cur["x1"].shape)
    return np.select([best == 0, best == 1, best == 2], [s_full, s1, s2], s0)


RIDGE_GRID = (0.0, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 1e6)


def rule_ridge_avg(w, cal, cur):
    """Ridge toward the simple average: features A=(X1+X2)/2, D=(X2-X1)/2, penalty on D only,
    strength (per observation) chosen by exact leave-one-out error on the calibration data."""
    y = cal["y"]
    a, d = (cal["x1"] + cal["x2"]) / 2, (cal["x2"] - cal["x1"]) / 2
    z = np.stack([np.ones_like(y), a, d], axis=-1)
    zz = np.einsum("pti,ptj->pij", z, z)
    zy = np.einsum("pti,pt->pi", z, y)
    t = y.shape[1]
    best_err = np.full(y.shape[0], np.inf)
    best_beta = np.zeros((y.shape[0], 3))
    for g in RIDGE_GRID:
        lam = np.zeros((3, 3))
        lam[2, 2] = g * t
        inv = np.linalg.inv(zz + lam)
        beta = np.einsum("pij,pj->pi", inv, zy)
        h = np.einsum("pti,pij,ptj->pt", z, inv, z)
        res = (y - np.einsum("pti,pi->pt", z, beta)) / np.maximum(1 - h, 1e-9)
        err = (res**2).mean(axis=1)
        better = err < best_err
        best_err = np.where(better, err, best_err)
        best_beta = np.where(better[:, None], beta, best_beta)
    ca, cd = (cur["x1"] + cur["x2"]) / 2, (cur["x2"] - cur["x1"]) / 2
    return best_beta[:, :1] + best_beta[:, 1:2] * ca + best_beta[:, 2:3] * cd


def rule_conservative(w, cal, cur):
    """OLS score minus 1.645 standard errors of the fitted value (parameter uncertainty)."""
    y = cal["y"]
    beta, inv, sse = _ols(y, [cal["x1"], cal["x2"]])
    t = y.shape[1]
    s2 = sse / max(t - 3, 1)
    z = np.stack([np.ones_like(cur["x1"]), cur["x1"], cur["x2"]], axis=-1)
    var = s2[:, None] * np.einsum("pki,pij,pkj->pk", z, inv, z)
    return _apply(beta, [cur["x1"], cur["x2"]]) - 1.645 * np.sqrt(np.maximum(var, 0.0))


RULES: dict[str, Callable] = {
    "topk_all": rule_topk_all,
    "cash": rule_cash,
    "x1_only": rule_x1,
    "x2_only": rule_x2,
    "average": rule_avg,
    "ivw_indep": rule_ivw_indep,
    "stated_bayes": rule_stated_bayes,
    "est_cov": rule_est_cov,
    "est_cov_lw": rule_est_cov_lw,
    "ols": rule_ols,
    "nonneg": rule_nonneg,
    "ridge_avg": rule_ridge_avg,
    "conservative": rule_conservative,
    "oracle_bayes": rule_oracle_bayes,
    "oracle_theta": rule_oracle_theta,
}
ORACLES = ("oracle_bayes", "oracle_theta")


def _fitted_weights(cal: dict) -> dict[str, np.ndarray]:
    """Diagnostics: OLS coefficients on X1 and X2 for each path."""
    beta, _, _ = _ols(cal["y"], [cal["x1"], cal["x2"]])
    return {"ols_b1": beta[:, 1], "ols_b2": beta[:, 2]}


def simulate(w: World, n_paths: int, seed: int, rules: list[str] | None = None) -> dict:
    """Per-path value of each rule (sum of theta - cost over accepted candidates)."""
    if n_paths % CHUNK:
        raise ValueError(f"n_paths must be a multiple of {CHUNK}")
    names = list(rules or RULES)
    vals = {nm: [] for nm in names}
    nacc = {nm: [] for nm in names}
    nfalse = {nm: [] for nm in names}
    diag = {"ols_b1": [], "ols_b2": []}
    for ci in range(n_paths // CHUNK):
        cal = draw_calibration(w, seed, ci, CHUNK)
        cur = draw_current(w, seed, ci, CHUNK)
        net = cur["theta"] - w.cost
        for nm in names:
            acc = RULES[nm](w, cal, cur) > w.cost
            vals[nm].append((net * acc).sum(axis=1))
            nacc[nm].append(acc.sum(axis=1))
            nfalse[nm].append((acc & (net <= 0)).sum(axis=1))
        for kk, v in _fitted_weights(cal).items():
            diag[kk].append(v)
    cat = lambda d: {k: np.concatenate(v) for k, v in d.items()}  # noqa: E731
    return {
        "world": asdict(w),
        "value": cat(vals),
        "n_accept": cat(nacc),
        "n_false": cat(nfalse),
        "diag": cat(diag),
    }


def summarize(res: dict, reference: str = "topk_all") -> dict:
    """Means with Monte Carlo SEs; paired differences against ``reference`` and the oracle."""
    v = res["value"]
    n = len(next(iter(v.values())))
    out = {}
    for nm, x in v.items():
        row = {
            "mean": float(x.mean()),
            "se": float(x.std(ddof=1) / math.sqrt(n)),
            "accept": float(res["n_accept"][nm].mean()),
            "false_per_round": float(res["n_false"][nm].mean()),
        }
        for ref in (reference, "oracle_bayes"):
            if ref in v and ref != nm:
                dlt = x - v[ref]
                row[f"diff_vs_{ref}"] = float(dlt.mean())
                row[f"diff_se_vs_{ref}"] = float(dlt.std(ddof=1) / math.sqrt(n))
        out[nm] = row
    d = res["diag"]
    out["_diag"] = {
        "ols_b1_mean": float(d["ols_b1"].mean()),
        "ols_b1_sd": float(d["ols_b1"].std(ddof=1)),
        "ols_b2_mean": float(d["ols_b2"].mean()),
        "ols_b2_sd": float(d["ols_b2"].std(ddof=1)),
        "share_b1_negative": float((d["ols_b1"] < 0).mean()),
    }
    return out


def vary(w: World, **kw) -> World:
    return replace(w, **kw)
