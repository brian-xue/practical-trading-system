"""Closed-form results for the Gaussian selection model.

theta_i ~ N(m, tau^2) independently, x_i = theta_i + e_i, e_i ~ N(0, s^2) independently.
Then x_i ~ N(m, tau^2 + s^2) and E[theta | x] = m + B (x - m), B = tau^2 / (tau^2 + s^2),
Var[theta | x] = B s^2. Selection acts on x only, so every conditional expectation given a
selection event follows from the distribution of the selected x (see SELECTION_THEORY.md).
"""

from __future__ import annotations

import math

import numpy as np
from scipy import integrate, stats


def expected_max_normal(n: int) -> float:
    """e_N = E[max of N iid standard normals] (exact by numerical integration)."""
    if n < 1:
        raise ValueError("n must be >= 1")
    if n == 1:
        return 0.0
    f = lambda z: z * n * stats.norm.pdf(z) * stats.norm.cdf(z) ** (n - 1)  # noqa: E731
    val, _ = integrate.quad(f, -12, 12, limit=200)
    return float(val)


def _max_density(n: int):
    return lambda z: n * stats.norm.pdf(z) * stats.norm.cdf(z) ** (n - 1)


def gaussian_top1(n: int, m: float, tau: float, s: float, cost: float = 0.0) -> dict:
    """Top-1 by raw estimate among n candidates.

    Returns E[max x], E[theta_sel], E[e_sel] (winner's curse), P(theta_sel > cost),
    and P(the selected candidate is the truly best one) (numerical, two-dimensional).
    """
    sx = math.sqrt(tau**2 + s**2)
    en = expected_max_normal(n)
    b = tau**2 / sx**2 if sx > 0 else 0.0
    out = {
        "e_n": en,
        "e_max_x": m + sx * en,
        "e_theta_sel": m + b * sx * en,
        "e_curse": (1 - b) * sx * en,
    }
    post_sd = math.sqrt(b) * s
    dens = _max_density(n)
    if post_sd > 0:
        p_pos = integrate.quad(
            lambda z: dens(z) * stats.norm.cdf((m + b * sx * z - cost) / post_sd), -12, 12, limit=200
        )[0]
    else:  # tau = 0 (theta = m for all) or s = 0 (theta observed)
        p_pos = (
            float(m > cost)
            if tau == 0
            else integrate.quad(lambda z: dens(z) * (m + sx * z > cost), -12, 12)[0]
        )
    out["p_theta_sel_gt_cost"] = float(p_pos)
    out["p_pick_best"] = p_pick_best(n, tau, s)
    return out


def p_pick_best(n: int, tau: float, s: float) -> float:
    """P(argmax x = argmax theta) for iid Gaussian theta and errors.

    Condition on the winner's (theta, e) = (t, u): every other candidate j must have
    theta_j < t and theta_j + e_j < t + u. For one other candidate that probability is
    g(t, u) = E_{e}[Phi(min(t, t + u - e) / tau)] with theta standardised by tau; then
    P = n * E_{t,u}[g(t, u)^(n-1)]. Computed by Gauss-Hermite quadrature.
    """
    if n == 1:
        return 1.0
    if tau == 0:
        return 1.0 / n
    if s == 0:
        return 1.0
    r = s / tau
    nodes, weights = np.polynomial.hermite_e.hermegauss(80)
    weights = weights / weights.sum()
    t = nodes[:, None, None]
    u = r * nodes[None, :, None]
    e = r * nodes[None, None, :]
    g = (stats.norm.cdf(np.minimum(t, t + u - e)) * weights[None, None, :]).sum(axis=2)
    w2 = weights[:, None] * weights[None, :]
    return float(n * (w2 * g ** (n - 1)).sum())


def gaussian_threshold(m: float, tau: float, s: float, c: float, cost: float = 0.0) -> dict:
    """Select every candidate with x > c (independent of N per candidate).

    Inverse Mills ratio lam = phi(a) / (1 - Phi(a)), a = (c - m) / sx.
    """
    sx = math.sqrt(tau**2 + s**2)
    a = (c - m) / sx
    sel = float(stats.norm.sf(a))
    lam = float(stats.norm.pdf(a) / sel) if sel > 0 else float("inf")
    b = tau**2 / sx**2
    e_theta = m + b * sx * lam
    # P(theta > cost, x > c) via the bivariate normal of (theta, x)
    rho = tau / sx if sx > 0 else 0.0
    if tau > 0:
        joint = stats.multivariate_normal(mean=[0, 0], cov=[[1, rho], [rho, 1]]).cdf([-(cost - m) / tau, -a])
    else:
        joint = sel * float(m > cost)
    prof = float(stats.norm.sf((cost - m) / tau)) if tau > 0 else float(m > cost)
    return {
        "select_prob": sel,
        "e_theta_sel": e_theta,
        "e_curse": (1 - b) * sx * lam,
        "precision": joint / sel if sel > 0 else float("nan"),
        "recall": joint / prof if prof > 0 else float("nan"),
        "value_per_candidate": sel * (e_theta - cost),
    }


def optimal_breadth_fixed_budget(
    total_budget: float, m: float, tau: float, s1: float, n_grid=(2, 3, 5, 10, 20, 50, 100, 200, 500, 1000)
) -> dict:
    """Top-1 with a fixed total research budget split evenly: s^2 = s1^2 * n / budget,
    where s1 is the error from one unit of research. E[theta_sel] - m = tau^2 e_N / sx,
    which rises with n while e_N grows faster than sx, then falls (e_N ~ sqrt(2 ln n),
    sx ~ sqrt(n)). Returns E[theta_sel] on the grid and the best grid point."""
    rows = {}
    for n in n_grid:
        s = s1 * math.sqrt(n / total_budget)
        rows[n] = gaussian_top1(n, m, tau, s)["e_theta_sel"]
    best = max(rows, key=rows.get)
    return {"e_theta_sel": rows, "best_n": best}
