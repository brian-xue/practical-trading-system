"""Standalone selection model: hidden truth, noisy estimates, policies, evaluation.

Separation of information (same discipline as the M3.0 harness):

- hidden: ``theta`` (true edge), the true error SDs, the bias, the error correlations;
- observable to a policy: ``x`` (stage-1 estimate), ``s_stated`` (the stated standard error,
  which equals the true SD only when ``Research.s_stated_scale == 1``), and for two-stage
  policies the stage-2 estimate ``x2`` of the candidates it shortlisted;
- evaluation: everything.

Common random numbers. All draws for a setting come from named streams keyed by
(seed, component) and are drawn with candidates as the leading axis, so the first n
candidates of a universe of N > n are identical to a universe of n. Comparing universe sizes,
noise levels or policies therefore pairs the same underlying opportunities, path by path.

Dependence. Candidates are assigned round-robin to ``n_clusters`` independent opportunities
(``None`` means every candidate is its own cluster). ``within_corr`` is the share of the
standardised quality draw that is common within a cluster (1 = exact duplicates). Error
dependence has two parts: ``common`` (one shared narrative for every candidate) and
``cluster_err`` (shared within a cluster). Marginal quality distributions are produced by a
Gaussian copula, so dependence never changes the marginal distribution of theta.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from scipy import stats

from pts.portfolio.harness.rng import stream

QUALITY_KINDS = ("zero", "homogeneous", "gaussian", "sparse", "heavy")


@dataclass(frozen=True)
class Quality:
    kind: str = "gaussian"
    mean: float = 0.0
    sd: float = 1.0  # gaussian / heavy scale (heavy: sd of the t distribution)
    p_good: float = 0.1  # sparse: share of candidates with edge ``good``; the rest have 0
    good: float = 1.0
    bad: float = 0.0  # sparse: edge of the others (negative for actively harmful candidates)
    df: float = 3.0  # heavy: degrees of freedom (> 2)
    n_clusters: int | None = None
    within_corr: float = 0.0

    def __post_init__(self):
        if self.kind not in QUALITY_KINDS:
            raise ValueError(f"kind must be one of {QUALITY_KINDS}")
        if not 0 <= self.within_corr <= 1:
            raise ValueError("within_corr must be in [0, 1]")
        if self.kind == "heavy" and self.df <= 2:
            raise ValueError("heavy needs df > 2 for a finite variance")
        if self.n_clusters is not None and self.n_clusters < 1:
            raise ValueError("n_clusters must be >= 1")


@dataclass(frozen=True)
class Research:
    s: float = 1.0  # error SD from one unit of research effort
    hetero: float = 0.0  # lognormal sigma of per-candidate error SDs (mean-preserving)
    bias: float = 0.0  # additive bias in every estimate (unknown to the policy)
    common: float = 0.0  # share of error variance common to all candidates
    cluster_err: float = 0.0  # share of error variance common within a cluster
    budget: float | None = None  # fixed total research units split evenly; None = 1 unit each
    floor: float = 0.0  # irreducible error SD: s_i^2 = floor^2 + s^2 / effort
    s_stated_scale: float = 1.0  # stated SE = scale * true SD (< 1 = overconfident)
    s2: float = 1.0  # stage-2 error SD (one unit of confirmation research per shortlisted)
    r12: float = 0.0  # correlation of stage-2 error with stage-1 error
    cost_per_unit: float = 0.0  # research cost per unit of effort, in edge units
    decay: float = 0.0  # proportional edge lost per unit of delay
    delay_per_unit: float = 0.0  # delay caused by one unit of research effort per candidate

    def __post_init__(self):
        if self.common < 0 or self.cluster_err < 0 or self.common + self.cluster_err > 1:
            raise ValueError("common and cluster_err must be >= 0 and sum to <= 1")
        if not -1 <= self.r12 <= 1:
            raise ValueError("r12 must be in [-1, 1]")
        if self.budget is not None and self.budget <= 0:
            raise ValueError("budget must be positive")


@dataclass(frozen=True)
class Setting:
    name: str
    n: int
    quality: Quality = field(default_factory=Quality)
    research: Research = field(default_factory=Research)
    trade_cost: float = 0.0  # cost per selected candidate, in edge units
    k: int = 5  # top-k / shortlist size
    z: float = 1.645  # one-sided confidence level for conf / LCB policies
    n_paths: int = 2000
    seed: int = 20261224


@dataclass
class Candidates:
    theta: np.ndarray  # (P, N) hidden
    x: np.ndarray  # (P, N) observable
    s_true: np.ndarray  # (P, N) hidden
    s_stated: np.ndarray  # (P, N) observable
    x2: np.ndarray  # (P, N) observable only for shortlisted candidates
    cluster: np.ndarray  # (N,) hidden (a policy never uses it)
    effort: float  # stage-1 research units per candidate


def _draw(seed: int, name: str, n: int, p: int) -> np.ndarray:
    """(P, n) standard normals, nested in n (candidates on the leading axis)."""
    return stream(seed, "selection", name).standard_normal((n, p)).T


def draw(st: Setting) -> Candidates:
    q, r, n, p = st.quality, st.research, st.n, st.n_paths
    k_cl = q.n_clusters or n
    cluster = np.arange(n) % k_cl
    z_q = math.sqrt(q.within_corr) * _draw(st.seed, "q_cluster", k_cl, p)[:, cluster] + math.sqrt(
        1 - q.within_corr
    ) * _draw(st.seed, "q_idio", n, p)
    if q.kind == "zero":
        theta = np.zeros((p, n))
    elif q.kind == "homogeneous":
        theta = np.full((p, n), q.mean)
    elif q.kind == "gaussian":
        theta = q.mean + q.sd * z_q
    elif q.kind == "sparse":
        theta = np.where(stats.norm.cdf(z_q) > 1 - q.p_good, q.good, q.bad)
    else:  # heavy
        t = stats.t.ppf(stats.norm.cdf(z_q), q.df) / math.sqrt(q.df / (q.df - 2))
        theta = q.mean + q.sd * t
    effort = (r.budget / n) if r.budget is not None else 1.0
    s_i = r.s * np.exp(r.hetero * _draw(st.seed, "s_hetero", n, p) - r.hetero**2 / 2)
    s_true = np.sqrt(r.floor**2 + s_i**2 / effort)
    idio = 1 - r.common - r.cluster_err
    z_e = (
        math.sqrt(r.common) * _draw(st.seed, "e_common", 1, p)
        + math.sqrt(r.cluster_err) * _draw(st.seed, "e_cluster", k_cl, p)[:, cluster]
        + math.sqrt(idio) * _draw(st.seed, "e_idio", n, p)
    )
    x = theta + r.bias + s_true * z_e
    z2 = r.r12 * z_e + math.sqrt(1 - r.r12**2) * _draw(st.seed, "e_stage2", n, p)
    x2 = theta + r.bias + r.s2 * z2
    return Candidates(theta, x, s_true, r.s_stated_scale * s_true, x2, cluster, effort)


# ----------------------------------------------------------------------------- policies
# A policy returns (selected mask (P, N), stage-2 used mask (P, N) or None). It may read
# c.x, c.s_stated, and c.x2 only where its own shortlist mask is True.


def _topk_mask(score: np.ndarray, k: int) -> np.ndarray:
    k = min(k, score.shape[1])
    idx = np.argpartition(-score, k - 1, axis=1)[:, :k]
    m = np.zeros(score.shape, dtype=bool)
    np.put_along_axis(m, idx, True, axis=1)
    return m


def _eb_posterior(c: Candidates) -> np.ndarray:
    """Per-path empirical Bayes (normal-normal, method of moments) posterior means."""
    x, s2 = c.x, c.s_stated**2
    m = x.mean(axis=1, keepdims=True)
    tau2 = np.maximum(x.var(axis=1, ddof=1, keepdims=True) - s2.mean(axis=1, keepdims=True), 0.0)
    return m + tau2 / (tau2 + s2) * (x - m)


def pol_cash(c, st):
    return np.zeros(c.x.shape, bool), None


def pol_all(c, st):
    return np.ones(c.x.shape, bool), None


def pol_random_k(c, st):
    u = stream(st.seed, "selection", "policy_random").random(c.x.shape)
    return _topk_mask(u, st.k), None


def pol_top1(c, st):
    return _topk_mask(c.x, 1), None


def pol_topk(c, st):
    return _topk_mask(c.x, st.k), None


def pol_threshold(c, st):
    return c.x > st.trade_cost, None


def pol_significance(c, st):
    """Classical significance filter: t = x / s > z (ignores costs and the prior)."""
    return c.x / c.s_stated > st.z, None


def pol_lcb(c, st):
    """Economic lower confidence bound: x - z s > trade cost."""
    return c.x - st.z * c.s_stated > st.trade_cost, None


def pol_threshold_topk(c, st):
    """Capacity-limited threshold: the k best raw estimates that beat the cost."""
    return _topk_mask(c.x, st.k) & (c.x > st.trade_cost), None


def pol_lcb_topk(c, st):
    """Capacity-limited LCB: the k best lower bounds that beat the cost."""
    lcb = c.x - st.z * c.s_stated
    return _topk_mask(lcb, st.k) & (lcb > st.trade_cost), None


def pol_eb_threshold(c, st):
    return _eb_posterior(c) > st.trade_cost, None


def pol_eb_topk(c, st):
    post = _eb_posterior(c)
    return _topk_mask(post, st.k) & (post > st.trade_cost), None


def pol_eb_top1(c, st):
    """Top-1 by shrunk estimate, or abstain if even that is not worth its cost."""
    post = _eb_posterior(c)
    return _topk_mask(post, 1) & (post > st.trade_cost), None


def pol_two_stage(c, st):
    """Shortlist top-k by the stage-1 estimate, then keep those whose stage-2 estimate alone
    beats the trade cost. Whether the confirmation is independent is a property of the
    research (``r12``), not of the policy."""
    short = _topk_mask(c.x, st.k)
    return short & (c.x2 > st.trade_cost), short


def pol_two_stage_pooled(c, st):
    """As two_stage, but pools both estimates by inverse variance as if independent."""
    short = _topk_mask(c.x, st.k)
    w1, w2 = 1 / c.s_stated**2, 1 / (st.research.s2 * st.research.s_stated_scale) ** 2
    pooled = (w1 * c.x + w2 * c.x2) / (w1 + w2)
    return short & (pooled > st.trade_cost), short


def pol_oracle_topk(c, st):
    """ORACLE (sees theta): the k truly best candidates if they beat the cost."""
    return _topk_mask(c.theta, st.k) & (c.theta > st.trade_cost), None


def pol_oracle_all(c, st):
    """ORACLE (sees theta): every candidate whose true edge beats the cost."""
    return c.theta > st.trade_cost, None


POLICIES: dict[str, Callable] = {
    "cash": pol_cash,
    "random_k": pol_random_k,
    "all": pol_all,
    "top1": pol_top1,
    "topk": pol_topk,
    "threshold": pol_threshold,
    "significance": pol_significance,
    "lcb": pol_lcb,
    "threshold_topk": pol_threshold_topk,
    "lcb_topk": pol_lcb_topk,
    "eb_threshold": pol_eb_threshold,
    "eb_topk": pol_eb_topk,
    "eb_top1_abstain": pol_eb_top1,
    "two_stage": pol_two_stage,
    "two_stage_pooled": pol_two_stage_pooled,
    "oracle_topk": pol_oracle_topk,
    "oracle_all": pol_oracle_all,
}


# ----------------------------------------------------------------------------- evaluation


def evaluate(st: Setting, c: Candidates, sel: np.ndarray, short: np.ndarray | None) -> dict[str, np.ndarray]:
    """Per-path metrics (arrays of length P)."""
    r = st.research
    net = c.theta - st.trade_cost
    prof = net > 0
    n_sel = sel.sum(axis=1)
    has = n_sel > 0
    stage2 = short is not None
    delay = r.delay_per_unit * (c.effort + (1.0 if stage2 else 0.0))
    keep = math.exp(-r.decay * delay)
    spend = r.cost_per_unit * (c.effort * st.n + (short.sum(axis=1) if stage2 else 0.0))
    gross_value = keep * (net * sel).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean_theta = np.where(has, (c.theta * sel).sum(axis=1) / n_sel, np.nan)
        curse = np.where(has, ((c.x - c.theta) * sel).sum(axis=1) / n_sel, np.nan)
        n_false = (sel & ~prof).sum(axis=1)
        fdp = np.where(has, n_false / n_sel, 0.0)  # BH convention: 0 when nothing is selected
        n_prof = prof.sum(axis=1)
        recall = np.where(n_prof > 0, (sel & prof).sum(axis=1) / n_prof, np.nan)
    best = np.argmax(c.theta, axis=1)
    picked_best = sel[np.arange(sel.shape[0]), best]
    oracle_value = keep * np.where(prof, net, 0.0).sum(axis=1)
    return {
        "n_selected": n_sel.astype(float),
        "abstain": (~has).astype(float),
        "theta_selected": mean_theta,
        "curse": curse,
        "fdp": fdp,
        "n_false": n_false.astype(float),
        "recall": recall,
        "picked_best": picked_best.astype(float),
        "gross_value": gross_value,
        "research_spend": np.asarray(spend, float) * np.ones(sel.shape[0]),
        "net_value": gross_value - spend,
        "net_value_per_selected": np.where(has, gross_value / np.maximum(n_sel, 1), np.nan),
        "regret_vs_oracle_all": oracle_value - gross_value,
    }


def _summ(v: np.ndarray) -> dict:
    ok = np.isfinite(v)
    k = int(ok.sum())
    if k == 0:
        return {"mean": None, "se": None, "n": 0}
    mean = float(v[ok].mean())
    se = float(v[ok].std(ddof=1) / math.sqrt(k)) if k > 1 else None
    return {"mean": mean, "se": se, "n": k}


def run_setting(st: Setting, policies: list[str] | None = None, reference: str = "eb_top1_abstain") -> dict:
    """Run every policy on the same draws. Returns summaries and paired differences of
    net value against ``reference`` (same paths, same candidates)."""
    c = draw(st)
    names = policies or list(POLICIES)
    per = {}
    out: dict = {"setting": _setting_dict(st), "policies": {}}
    for name in names:
        sel, short = POLICIES[name](c, st)
        m = evaluate(st, c, sel, short)
        per[name] = m
        s = {k: _summ(v) for k, v in m.items()}
        tot_sel = m["n_selected"].sum()
        s["pooled_fdp"] = float(m["n_false"].sum() / tot_sel) if tot_sel > 0 else None
        s["pooled_theta_selected"] = (
            float(np.nansum(m["theta_selected"] * m["n_selected"]) / tot_sel) if tot_sel > 0 else None
        )
        out["policies"][name] = s
    if reference in per:
        for name in names:
            d = per[name]["net_value"] - per[reference]["net_value"]
            out["policies"][name]["paired_net_value_vs_ref"] = _summ(d)
        out["reference"] = reference
    return out


def _setting_dict(st: Setting) -> dict:
    return {
        "name": st.name,
        "n": st.n,
        "quality": st.quality.__dict__,
        "research": st.research.__dict__,
        "trade_cost": st.trade_cost,
        "k": st.k,
        "z": st.z,
        "n_paths": st.n_paths,
        "seed": st.seed,
    }
