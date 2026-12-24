"""Closed-form results for fusing two or more noisy measurements of one quantity.

Model (all Gaussian, everything known unless a caller says otherwise):

    theta ~ N(m, tau^2)
    X_j = theta + e_j,   e = (e_1, ..., e_J) ~ N(0, S),   e independent of theta

The best linear estimate (and, under Gaussianity, the posterior mean) is

    E[theta | X] = m + c' (X - m 1),   c = tau^2 Sigma_X^{-1} 1,   Sigma_X = tau^2 1 1' + S.

By Sherman-Morrison, Sigma_X^{-1} 1 = S^{-1} 1 / (1 + tau^2 1' S^{-1} 1), so

    c = B * w,   w = S^{-1} 1 / (1' S^{-1} 1)    (the GLS weights, summing to one)
                 B = tau^2 I / (1 + tau^2 I),   I = 1' S^{-1} 1   (shrinkage toward m)

and Var[theta | X] = tau^2 / (1 + tau^2 I). The prior changes only the overall shrinkage B,
never the relative weights w, which depend on the error covariance alone. I is the
"error information": the precision about theta that the measurements carry.

For two measurements with SDs s1, s2 and error correlation r:

    I(r) = (s1^2 + s2^2 - 2 r s1 s2) / (s1^2 s2^2 (1 - r^2))
    w1 is proportional to s2^2 - r s1 s2, w2 to s1^2 - r s1 s2

so w1 < 0 exactly when r > s2 / s1 (the first measurement being the noisier one), and
I(r) is smallest at r = s2 / s1, where it equals 1 / s2^2: the noisier measurement then
adds nothing. Above that correlation the combination cancels part of the common error and
I rises again, without bound as r -> 1 when s1 != s2.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import stats


def error_cov(sds, corr) -> np.ndarray:
    """Error covariance from SDs and a correlation matrix (or a scalar correlation for J=2)."""
    s = np.asarray(sds, float)
    if np.ndim(corr) == 0:
        if s.size != 2:
            raise ValueError("a scalar correlation needs exactly two SDs")
        r = float(corr)
        corr = np.array([[1.0, r], [r, 1.0]])
    c = np.asarray(corr, float)
    if c.shape != (s.size, s.size) or not np.allclose(c, c.T) or not np.allclose(np.diag(c), 1.0):
        raise ValueError("corr must be a symmetric matrix with a unit diagonal")
    if np.any(s <= 0):
        raise ValueError("SDs must be positive")
    return c * np.outer(s, s)


def _check_pd(S: np.ndarray) -> None:
    ev = np.linalg.eigvalsh(S)
    if ev.min() <= 0:
        raise ValueError("error covariance is singular or not positive definite")


def error_information(S) -> float:
    """I = 1' S^{-1} 1, the precision about theta carried by the measurements."""
    S = np.asarray(S, float)
    _check_pd(S)
    one = np.ones(S.shape[0])
    return float(one @ np.linalg.solve(S, one))


def gls_weights(S) -> np.ndarray:
    """Relative weights w = S^{-1} 1 / (1' S^{-1} 1); they sum to one and can be negative."""
    S = np.asarray(S, float)
    _check_pd(S)
    one = np.ones(S.shape[0])
    v = np.linalg.solve(S, one)
    return v / v.sum()


def posterior(S, tau: float, m: float = 0.0) -> dict:
    """Posterior-mean coefficients c (E[theta|X] = m + c'(X - m)), shrinkage B and variance."""
    if tau <= 0:
        raise ValueError("tau must be positive")
    info = error_information(S)
    b = tau**2 * info / (1 + tau**2 * info)
    w = gls_weights(S)
    return {"c": b * w, "w": w, "B": b, "info": info, "post_var": tau**2 / (1 + tau**2 * info)}


def negative_weight_threshold(s1: float, s2: float) -> float:
    """Correlation above which the noisier measurement gets a negative weight (min(s)/max(s))."""
    if s1 <= 0 or s2 <= 0:
        raise ValueError("SDs must be positive")
    return min(s1, s2) / max(s1, s2)


def information_two(s1: float, s2: float, r: float) -> float:
    """I(r) for two measurements (closed form; see the module docstring)."""
    if not -1 < r < 1:
        raise ValueError("|r| must be below 1 (r = +-1 is singular)")
    return (s1**2 + s2**2 - 2 * r * s1 * s2) / (s1**2 * s2**2 * (1 - r**2))


def loading_cov(loadings, common_sd: float, idio_sds) -> np.ndarray:
    """Error covariance when e_j = a_j * C + u_j with one common error C (SD common_sd).

    A shared bias that loads equally on every source (all a_j equal) cannot be removed by
    any weights that sum to one: it passes through with coefficient a. Cancellation needs
    the common error to load differently on different sources.
    """
    a = np.asarray(loadings, float)
    u = np.asarray(idio_sds, float)
    if a.shape != u.shape or np.any(u < 0) or common_sd < 0:
        raise ValueError("loadings and idio_sds need one entry per source and SDs >= 0")
    return common_sd**2 * np.outer(a, a) + np.diag(u**2)


def common_error_passthrough(w, loadings) -> float:
    """Coefficient on the common error after combining with weights w: sum_j w_j a_j."""
    return float(np.dot(np.asarray(w, float), np.asarray(loadings, float)))


def efficiency(w, S) -> float:
    """Precision of the combination w'X (weights summing to one) relative to the GLS optimum.

    Equals (1 / w'Sw) / (1' S^{-1} 1), in (0, 1]; 1 only for the GLS weights. Used to measure
    how much of the fusion gain survives weights computed from a wrong covariance.
    """
    w = np.asarray(w, float)
    if not math.isclose(w.sum(), 1.0, rel_tol=1e-9, abs_tol=1e-12):
        raise ValueError("weights must sum to one")
    S = np.asarray(S, float)
    return float(1.0 / (w @ S @ w) / error_information(S))


def value_of_acting(post_mean_sd: float, cost: float) -> float:
    """E[max(P - cost, 0)] for a posterior mean P ~ N(0, post_mean_sd^2) (unselected candidate).

    This is the expected value of a candidate to a decision-maker who acts when the posterior
    mean beats the cost. post_mean_sd^2 = tau^2 - post_var grows with the information I, so the
    value of a second measurement follows I(r): it is non-monotone in the error correlation.
    """
    s = post_mean_sd
    if s <= 0:
        return max(-cost, 0.0)
    z = cost / s
    return float(s * stats.norm.pdf(z) - cost * stats.norm.sf(z))


def two_source_table(s1: float, s2: float, tau: float, cost: float, rs) -> list[dict]:
    """Weights, information and value of acting for a grid of error correlations."""
    out = []
    for r in rs:
        S = error_cov([s1, s2], r)
        p = posterior(S, tau)
        out.append(
            {
                "r": float(r),
                "w1": float(p["w"][0]),
                "w2": float(p["w"][1]),
                "c1": float(p["c"][0]),
                "c2": float(p["c"][1]),
                "info": p["info"],
                "post_sd": math.sqrt(p["post_var"]),
                "value_unselected": value_of_acting(math.sqrt(tau**2 - p["post_var"]), cost),
            }
        )
    return out
