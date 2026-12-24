"""Fixed-capital selection study (M3.2 track A3, 2026-12-24).

The earlier selection study scored a policy by the summed net true edge of what it selected,
one unit of capital per selected candidate. That mixes two things: how good the selected
candidates are, and how much capital the policy chose to deploy. This module gives every
policy the same balance sheet (one unit of equity, long-only, gross <= 1, cash earns zero
excess return) and asks how much of the selected quality survives once capital is limited
and returns are risky.

Return model (one holding period, read as one year; all returns are in excess of cash).
Each candidate's log return is

    log(1 + r_i) = edge_scale * theta_i - v_i / 2 + e_i,
    e_i = sigma_m * z_m                                        (one market factor, all names)
        + sigma_d * z_driver(i)                                (one shock per driver tag)
        + sigma_i * (sqrt(dup) * z_dup(i) + sqrt(1 - dup) * z_i)   (idiosyncratic)

with v_i = Var(e_i), so E[r_i] = exp(edge_scale * theta_i) - 1 and no single name can lose more
than everything. (A first version used additive Gaussian simple returns, which let a single
position fall below -100% with probability ~0.2% and produced spurious ruin; replaced before
any result was reported.)

``theta`` and the candidates' driver tags (clusters) come from ``model.draw`` (the same hidden
truth and estimates as the selection study). ``dup`` is the share of idiosyncratic variance
shared inside a driver tag, so with ``Quality.within_corr`` near 1 candidates in a tag are
near-duplicates in both quality and returns. ``vol_link`` makes a candidate's idiosyncratic
volatility rise with its estimation error SD (``sigma_i ∝ (s_true_i / s)^vol_link``), the case
where the most attractive-looking estimates are also the riskiest and least certain.

Capital modes, all producing weights from a selection mask (residual is cash):

- ``per_opportunity``: ``unit`` of equity per selected candidate; scaled down only if the
  total would exceed 1;
- ``fixed_total``: all equity split equally across what was selected (cash only on abstain);
- ``risk_budget``: inverse-volatility weights over the selection, scaled so ex-ante portfolio
  volatility equals ``target_vol`` (gross <= 1); uses the true *risk* model (vols, driver tags,
  correlations), which is labeled: the policy knows risk, not edge;
- ``max_positions``: at most ``m_max`` positions (best estimates first), ``1 / m_max`` each;
- ``driver_cap``: equal weight, but no driver tag above ``driver_cap`` of equity.

Cost: ``trade_cost`` (edge units) * ``edge_scale`` per unit of capital deployed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from pts.portfolio.harness.rng import stream
from pts.selection.model import POLICIES, Setting, _summ, draw, evaluate

MODES = ("per_opportunity", "fixed_total", "risk_budget", "max_positions", "driver_cap")


@dataclass(frozen=True)
class CapitalSpec:
    edge_scale: float = 0.04
    sigma_m: float = 0.15
    sigma_d: float = 0.15
    sigma_i: float = 0.25
    dup: float = 0.0
    vol_link: float = 0.0
    unit: float = 0.10
    target_vol: float = 0.15
    m_max: int = 5
    driver_cap: float = 0.25

    def __post_init__(self):
        if not 0 <= self.dup <= 1:
            raise ValueError("dup must be in [0, 1]")
        if not 0 < self.unit <= 1 or not 0 < self.driver_cap <= 1 or self.m_max < 1:
            raise ValueError("unit and driver_cap must be in (0, 1], m_max >= 1")


def _nd(seed: int, name: str, n: int, p: int) -> np.ndarray:
    return stream(seed, "capital", name).standard_normal((n, p)).T


def draw_returns(st: Setting, cs: CapitalSpec, c) -> tuple[np.ndarray, np.ndarray]:
    """Realized excess returns (P, N) and idiosyncratic vols (P, N). Nested in N (CRN)."""
    n, p = st.n, st.n_paths
    k_cl = int(c.cluster.max()) + 1
    s_ratio = c.s_true / st.research.s if st.research.s > 0 else np.ones_like(c.s_true)
    sig_i = cs.sigma_i * s_ratio**cs.vol_link
    zi = math.sqrt(cs.dup) * _nd(st.seed, "dup", k_cl, p)[:, c.cluster] + math.sqrt(1 - cs.dup) * _nd(
        st.seed, "idio", n, p
    )
    e = (
        cs.sigma_m * _nd(st.seed, "market", 1, p)
        + cs.sigma_d * _nd(st.seed, "driver", k_cl, p)[:, c.cluster]
        + sig_i * zi
    )
    v = cs.sigma_m**2 + cs.sigma_d**2 + sig_i**2
    r = np.expm1(cs.edge_scale * c.theta - v / 2 + e)
    return r, sig_i


def _port_vol(w: np.ndarray, sig_i: np.ndarray, cluster: np.ndarray, cs: CapitalSpec) -> np.ndarray:
    """Ex-ante volatility of weights w (P, N) under the structural risk model."""
    k_cl = int(cluster.max()) + 1
    onehot = np.eye(k_cl)[cluster]  # (N, K)
    wd = w @ onehot  # (P, K) weight per driver tag
    wsi = (w * sig_i) @ onehot  # duplicate component per tag
    var = (
        cs.sigma_m**2 * w.sum(axis=1) ** 2
        + cs.sigma_d**2 * (wd**2).sum(axis=1)
        + cs.dup * (wsi**2).sum(axis=1)
        + (1 - cs.dup) * ((w * sig_i) ** 2).sum(axis=1)
    )
    return np.sqrt(var)


def weights(
    mode: str, sel: np.ndarray, x: np.ndarray, sig_i: np.ndarray, cluster: np.ndarray, cs: CapitalSpec
):
    n_sel = sel.sum(axis=1, keepdims=True)
    if mode == "per_opportunity":
        w = sel * cs.unit
        tot = w.sum(axis=1, keepdims=True)
        return np.where(tot > 1, w / np.maximum(tot, 1e-12), w)
    if mode == "fixed_total":
        return np.where(n_sel > 0, sel / np.maximum(n_sel, 1), 0.0)
    if mode == "risk_budget":
        inv = np.where(sel, 1.0 / np.sqrt(cs.sigma_m**2 + cs.sigma_d**2 + sig_i**2), 0.0)
        tot = inv.sum(axis=1, keepdims=True)
        w = np.where(tot > 0, inv / np.maximum(tot, 1e-12), 0.0)
        v = _port_vol(w, sig_i, cluster, cs)[:, None]
        scale = np.where(v > 0, np.minimum(cs.target_vol / np.maximum(v, 1e-12), 1.0), 0.0)
        return w * scale
    if mode == "max_positions":
        score = np.where(sel, x, -np.inf)
        k = min(cs.m_max, sel.shape[1])
        idx = np.argsort(-score, axis=1, kind="stable")[:, :k]
        m = np.zeros(sel.shape, bool)
        np.put_along_axis(m, idx, True, axis=1)
        return (m & sel) / cs.m_max
    if mode == "driver_cap":
        w = np.where(n_sel > 0, sel / np.maximum(n_sel, 1), 0.0)
        k_cl = int(cluster.max()) + 1
        onehot = np.eye(k_cl)[cluster]
        wd = w @ onehot
        f = np.where(wd > cs.driver_cap, cs.driver_cap / np.maximum(wd, 1e-12), 1.0)
        return w * f[:, cluster]
    raise ValueError(f"mode must be one of {MODES}")


def portfolio_metrics(w, r, theta, cluster, st: Setting, cs: CapitalSpec) -> dict[str, np.ndarray]:
    cost = st.trade_cost * cs.edge_scale
    gross = w.sum(axis=1)
    port = (w * r).sum(axis=1) - cost * gross
    with np.errstate(divide="ignore", invalid="ignore"):
        g = np.where(port > -1, np.log1p(np.maximum(port, -1 + 1e-300)), -np.inf)
    sq = (w**2).sum(axis=1)
    k_cl = int(cluster.max()) + 1
    wd = w @ np.eye(k_cl)[cluster]
    return {
        "invested": gross,
        "cash": 1 - gross,
        "eff_positions": np.where(sq > 0, gross**2 / np.where(sq > 0, sq, 1), 0.0),
        "max_driver_weight": wd.max(axis=1),
        "expected_excess": (w * (np.expm1(cs.edge_scale * theta) - cost)).sum(axis=1),
        "log_growth": g,
        "ruined": (port <= -1).astype(float),
    }


def _tail(g: np.ndarray, q: float) -> float:
    k = max(1, math.floor(q * len(g)))
    return float(np.sort(g)[:k].mean())


def run(
    st: Setting, cs: CapitalSpec, policies: list[str], modes=MODES, reference=("eb_topk", "fixed_total")
) -> dict:
    """Every policy x mode on the same draws (candidates, estimates, returns)."""
    c = draw(st)
    r, sig_i = draw_returns(st, cs, c)
    out = {"setting": st.name, "n": st.n, "capital": cs.__dict__, "rows": []}
    per = {}
    for pol in policies:
        sel, short = POLICIES[pol](c, st)
        unit = evaluate(st, c, sel, short)
        for mode in modes:
            w = weights(mode, sel, c.x, sig_i, c.cluster, cs)
            m = portfolio_metrics(w, r, c.theta, c.cluster, st, cs)
            per[(pol, mode)] = m["log_growth"]
            g = m["log_growth"]
            fin = np.isfinite(g)
            out["rows"].append(
                {
                    "policy": pol,
                    "mode": mode,
                    "n_selected": float(unit["n_selected"].mean()),
                    "theta_selected": _summ(unit["theta_selected"])["mean"],
                    "unit_capital_value": float(unit["gross_value"].mean()),
                    "invested": float(m["invested"].mean()),
                    "eff_positions": float(m["eff_positions"].mean()),
                    "max_driver_weight": float(m["max_driver_weight"].mean()),
                    "expected_excess": float(m["expected_excess"].mean()),
                    "log_growth_mean": float(g[fin].mean()) if fin.all() else -math.inf,
                    "log_growth_sd": float(g[fin].std(ddof=1)),
                    "es05_log_growth": _tail(g, 0.05),
                    "p_loss_20": float((g < math.log(0.8)).mean()),
                    "p_ruin": float(m["ruined"].mean()),
                }
            )
    if reference in per:
        ref = per[reference]
        for row in out["rows"]:
            a = per[(row["policy"], row["mode"])]
            ok = np.isfinite(a) & np.isfinite(ref)
            s = _summ(a[ok] - ref[ok])
            row["paired_log_growth_vs_ref"] = s["mean"]
            row["paired_se"] = s["se"]
        out["reference"] = list(reference)
    return out


def with_paths(st: Setting, n_paths: int, seed: int | None = None) -> Setting:
    return replace(st, n_paths=n_paths, seed=st.seed if seed is None else seed)
