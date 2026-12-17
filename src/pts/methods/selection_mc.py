"""Monte Carlo calibration of selection corrections (synthetic data with known ground truth).

The project picks the best of several candidate signals on a discovery window and then tests the
pick on a later window. This module simulates that process with known true effects so that the
corrections we use (or might use) can be judged on bias, mean squared error, interval coverage,
false positives, false discoveries, power, replication and calibration.

Nothing here reads market data or writes to the trial ledger.

Model, for candidate k and month t:
    x[k, t] = mu_k(t) + sigma_k * e[k, t]
where e has cross-sectional correlation (independent, equicorrelated or block), AR(1) persistence
phi and an overlapping-horizon moving sum of length h (as with h-month returns sampled monthly).
mu_k(t) is the true monthly effect: zero for null signals; for others it is stable, decays
linearly to a fraction of its starting value by the end of confirmation, or breaks to a fraction
at the start of confirmation. Discovery and confirmation windows are consecutive and use
independent noise.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import numpy as np
from scipy import stats

Z95 = 1.959963984540054
Z_ONE = 1.6448536269514722  # one-sided 5%

ESTIMATORS = (
    "unadjusted",
    "eb_grand",
    "eb_morris",
    "eb_zero",
    "eb_corr",
    "eb_family",
    "tweedie",
    "bootstrap",
)
DECISIONS = (
    "unadjusted",
    "bonferroni",
    "holm",
    "holm_t",
    "bh",
    "bh_t",
    "sidak_neff_mean_rho",
    "sidak_neff_eigen",
    "eb_grand",
    "eb_morris",
    "eb_zero",
    "eb_corr",
    "eb_family",
    "tweedie",
    "bootstrap",
    "maxt_sim",
)


@dataclass(frozen=True)
class Scenario:
    name: str
    k: int = 30  # candidate signals
    t_disc: int = 60  # discovery months
    t_conf: int = 60  # confirmation months
    corr: str = "indep"  # indep | equi | block
    rho: float = 0.0  # equicorrelation, or within-block correlation
    rho_between: float = 0.0  # between-block correlation (block only)
    block_size: int = 5
    pi1: float = 0.0  # share of non-null signals
    effect_t: tuple[float, float] = (2.5, 2.5)  # non-null effect, as a discovery t, uniform range
    sigma_dispersion: float = 0.0  # log-sd of sigma_k across signals
    phi: float = 0.0  # AR(1) of the noise
    horizon: int = 1  # overlapping return horizon in months
    regime: str = "stable"  # stable | decay | break
    regime_fraction: float = 0.5  # end value of a decay, or level after a break, as share of start
    top_m: int = 0  # signals carried forward; 0 means max(1, k // 10)
    reps: int = 400
    boot: int = 100
    seed: int = 20261217
    family_known: bool = True  # whether block membership is used by family shrinkage

    def m(self) -> int:
        return self.top_m if self.top_m > 0 else max(1, self.k // 10)


# ---------------------------------------------------------------- data generation


def correlation_matrix(s: Scenario) -> np.ndarray:
    k = s.k
    if s.corr == "indep":
        return np.eye(k)
    if s.corr == "equi":
        c = np.full((k, k), s.rho)
        np.fill_diagonal(c, 1.0)
        return c
    if s.corr == "block":
        blocks = np.arange(k) // s.block_size
        c = np.where(blocks[:, None] == blocks[None, :], s.rho, s.rho_between)
        np.fill_diagonal(c, 1.0)
        return c
    raise ValueError(f"unknown correlation structure {s.corr!r}")


def families(s: Scenario) -> np.ndarray:
    if s.corr == "block" and s.family_known:
        return np.arange(s.k) // s.block_size
    return np.zeros(s.k, dtype=int)


def noise(rng: np.random.Generator, chol: np.ndarray, t: int, phi: float, h: int) -> np.ndarray:
    """(t, k) unit-variance noise with the given cross-correlation, AR(1) and h-month overlap."""
    k = chol.shape[0]
    burn = 50 + h
    z = rng.standard_normal((t + burn, k)) @ chol.T
    if phi:
        u = np.empty_like(z)
        u[0] = z[0]
        for i in range(1, len(z)):
            u[i] = phi * u[i - 1] + math.sqrt(1 - phi * phi) * z[i]
        z = u
    if h > 1:
        c = np.cumsum(z, axis=0)
        z = (c[h:] - c[:-h]) / math.sqrt(h)
    return z[-t:]


def true_effects(rng: np.random.Generator, s: Scenario, sigma: np.ndarray) -> np.ndarray:
    """Monthly effect at the start of discovery, scaled so a non-null has the given discovery t
    (ignoring autocorrelation, which the NW error then reflects)."""
    nonnull = rng.random(s.k) < s.pi1
    lo, hi = s.effect_t
    t_target = rng.uniform(lo, hi, s.k)
    return np.where(nonnull, t_target * sigma / math.sqrt(s.t_disc), 0.0)


def effect_path(mu0: np.ndarray, s: Scenario) -> np.ndarray:
    """(t_disc + t_conf, k) true monthly effect."""
    n = s.t_disc + s.t_conf
    if s.regime == "stable":
        f = np.ones(n)
    elif s.regime == "decay":
        f = np.linspace(1.0, s.regime_fraction, n)
    elif s.regime == "break":
        f = np.r_[np.ones(s.t_disc), np.full(s.t_conf, s.regime_fraction)]
    else:
        raise ValueError(f"unknown regime {s.regime!r}")
    return f[:, None] * mu0[None, :]


# ---------------------------------------------------------------- statistics


def nw_lag(n: int, h: int) -> int:
    return max(h - 1, math.floor(4 * (n / 100) ** (2 / 9)), 1)


def nw_se(x: np.ndarray, lag: int) -> np.ndarray:
    """Newey-West standard error of the column means of (t, k) x."""
    n = x.shape[0]
    d = x - x.mean(axis=0)
    v = (d * d).sum(axis=0) / n
    for j in range(1, lag + 1):
        w = 1 - j / (lag + 1)
        v = v + 2 * w * (d[j:] * d[:-j]).sum(axis=0) / n
    return np.sqrt(np.maximum(v, 1e-300) / n)


def bh_reject(p: np.ndarray, q: float) -> np.ndarray:
    k = len(p)
    order = np.argsort(p)
    ok = p[order] <= q * np.arange(1, k + 1) / k
    out = np.zeros(k, dtype=bool)
    if ok.any():
        out[order[: np.max(np.nonzero(ok)) + 1]] = True
    return out


def holm_reject(p: np.ndarray, alpha: float) -> np.ndarray:
    k = len(p)
    order = np.argsort(p)
    out = np.zeros(k, dtype=bool)
    for i, j in enumerate(order):
        if p[j] <= alpha / (k - i):
            out[j] = True
        else:
            break
    return out


def neff_mean_rho(c: np.ndarray) -> float:
    k = c.shape[0]
    if k < 2:
        return 1.0
    rbar = (c.sum() - k) / (k * (k - 1))
    return float(k / (1 + (k - 1) * max(rbar, 0.0)))


def neff_eigen(c: np.ndarray) -> float:
    """Li and Ji (2005): sum over eigenvalues of I(lam >= 1) + (lam - floor(lam))."""
    lam = np.clip(np.linalg.eigvalsh(c), 0, None)
    return float(np.sum((lam >= 1) + (lam - np.floor(lam))))


def eb_shrink(t: np.ndarray, noise_var: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """Normal-normal empirical Bayes on t statistics: shrunk t and posterior sd (in t units)."""
    m = t.mean()
    tau2 = max(0.0, t.var(ddof=1) - noise_var) if len(t) > 1 else 0.0
    b = tau2 / (tau2 + noise_var) if tau2 + noise_var > 0 else 0.0
    return m + b * (t - m), np.full_like(t, math.sqrt(b * noise_var))


def eb_morris(t: np.ndarray, noise_var: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """Morris (1983) parametric EB toward the grand mean.

    Uses the (k-3) shrinkage factor and a posterior variance that adds the uncertainty in the
    estimated mean and shrinkage factor, which the plug-in eb_shrink leaves out.
    """
    k = len(t)
    if k < 4:
        return t.copy(), np.full_like(t, math.sqrt(noise_var))
    m = t.mean()
    ss = float(((t - m) ** 2).sum())
    b = min(1.0, (k - 3) * noise_var / ss) if ss > 0 else 1.0
    est = m + (1 - b) * (t - m)
    var = noise_var * (1 - (k - 1) / k * b) + 2 / (k - 3) * b * b * (t - m) ** 2
    return est, np.sqrt(var)


def eb_zero(t: np.ndarray, noise_var: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
    """James-Stein toward zero (the null value) with the matching Morris-style posterior variance.

    A common shock shared by all signals moves the grand mean; shrinking toward zero does not
    chase it.
    """
    k = len(t)
    if k < 3:
        return t.copy(), np.full_like(t, math.sqrt(noise_var))
    ss = float((t**2).sum())
    b = min(1.0, (k - 2) * noise_var / ss) if ss > 0 else 1.0
    est = (1 - b) * t
    var = noise_var * (1 - (k - 2) / k * b) + 2 / (k - 2) * b * b * t**2
    return est, np.sqrt(var)


def eb_family(t: np.ndarray, fam: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Shrink within each family toward the family mean (families must have 3+ members)."""
    out, sd = np.empty_like(t), np.empty_like(t)
    for f in np.unique(fam):
        i = fam == f
        if i.sum() >= 3:
            out[i], sd[i] = eb_shrink(t[i])
        else:
            out[i], sd[i] = eb_shrink(t)[0][i], eb_shrink(t)[1][i]
    return out, sd


def tweedie(t: np.ndarray) -> np.ndarray:
    """Efron (2011): E[theta | t] = t + d/dt log f(t), f a Gaussian kernel density of the t's."""
    k = len(t)
    if k < 5:
        return t.copy()
    sd = t.std(ddof=1)
    iqr = np.subtract(*np.percentile(t, [75, 25])) / 1.349
    bw = 1.06 * max(min(sd, iqr) if iqr > 0 else sd, 0.5) * k ** (-0.2)
    d = (t[:, None] - t[None, :]) / bw
    w = np.exp(-0.5 * d * d)
    f = w.sum(axis=1)
    fp = (-d / bw * w).sum(axis=1)
    return t + fp / f


# ---------------------------------------------------------------- one replication


def replicate(s: Scenario, rng: np.random.Generator, chol: np.ndarray, fam: np.ndarray) -> dict:
    k, td, tc, m = s.k, s.t_disc, s.t_conf, s.m()
    sigma = np.exp(s.sigma_dispersion * rng.standard_normal(k)) if s.sigma_dispersion else np.ones(k)
    mu0 = true_effects(rng, s, sigma)
    path = effect_path(mu0, s)
    e = noise(rng, chol, td + tc, s.phi, s.horizon)
    x = path + sigma * e
    xd, xc = x[:td], x[td:]
    mu_d, mu_c = path[:td].mean(axis=0), path[td:].mean(axis=0)
    lag_d, lag_c = nw_lag(td, s.horizon), nw_lag(tc, s.horizon)
    md, sd = xd.mean(axis=0), nw_se(xd, lag_d)
    mc, sc = xc.mean(axis=0), nw_se(xc, lag_c)
    td_stat, tc_stat = md / sd, mc / sc
    p = stats.norm.sf(td_stat)
    p_t = stats.t.sf(td_stat, td - 1)  # Student-t reference: a small-sample guard for NW t's
    null = mu0 == 0

    # estimators, all in t units on the discovery scale
    est = {"unadjusted": td_stat.copy()}
    post_sd = {"unadjusted": np.ones(k)}
    est["eb_grand"], post_sd["eb_grand"] = eb_shrink(td_stat)
    est["eb_morris"], post_sd["eb_morris"] = eb_morris(td_stat)
    est["eb_zero"], post_sd["eb_zero"] = eb_zero(td_stat)
    corr_hat = np.corrcoef(xd, rowvar=False) if k > 1 else np.ones((1, 1))
    rbar = float((corr_hat.sum() - k) / (k * (k - 1))) if k > 1 else 0.0
    # under equicorrelation the noise part of the t's disperses with variance 1 - rho
    est["eb_corr"], post_sd["eb_corr"] = eb_shrink(td_stat, noise_var=max(1 - max(rbar, 0.0), 0.05))
    est["eb_family"], post_sd["eb_family"] = eb_family(td_stat, fam)
    est["tweedie"] = tweedie(td_stat)
    post_sd["tweedie"] = np.ones(k)

    # block bootstrap of months (same months for all signals): winner's-curse bias by rank
    order = np.argsort(-td_stat)
    sel = order[:m]
    blen = max(s.horizon, 3)
    nblocks = math.ceil(td / blen)
    bias_by_rank = np.zeros(m)
    max_t_null = np.empty(s.boot)
    for b in range(s.boot):
        starts = rng.integers(0, td - blen + 1, nblocks)
        idx = (starts[:, None] + np.arange(blen)[None, :]).ravel()[:td]
        mb = xd[idx].mean(axis=0)
        tb = mb / sd
        ob = np.argsort(-tb)[:m]
        bias_by_rank += (tb[ob] - td_stat[ob]) / s.boot
        # studentize each resample with its own standard error (an unstudentized max-t under-covers)
        xb = xd[idx]
        max_t_null[b] = ((xb.mean(axis=0) - md) / nw_se(xb, lag_d)).max()
    est["bootstrap"] = td_stat.copy()
    est["bootstrap"][sel] = td_stat[sel] - bias_by_rank
    post_sd["bootstrap"] = np.ones(k)
    crit_maxt = float(np.quantile(max_t_null, 0.95))

    # decisions over all k
    c_true = corr_hat
    dec = {
        "unadjusted": td_stat > Z_ONE,
        "bonferroni": p <= 0.05 / k,
        "holm": holm_reject(p, 0.05),
        "holm_t": holm_reject(p_t, 0.05),
        "bh": bh_reject(p, 0.10),
        "bh_t": bh_reject(p_t, 0.10),
        "sidak_neff_mean_rho": p <= 1 - 0.95 ** (1 / neff_mean_rho(c_true)),
        "sidak_neff_eigen": p <= 1 - 0.95 ** (1 / neff_eigen(c_true)),
        "eb_grand": est["eb_grand"] / post_sd["eb_grand"].clip(1e-9) > Z_ONE,
        "eb_morris": est["eb_morris"] / post_sd["eb_morris"] > Z_ONE,
        "eb_zero": est["eb_zero"] / post_sd["eb_zero"] > Z_ONE,
        "eb_corr": est["eb_corr"] / post_sd["eb_corr"].clip(1e-9) > Z_ONE,
        "eb_family": est["eb_family"] / post_sd["eb_family"].clip(1e-9) > Z_ONE,
        "tweedie": est["tweedie"] > Z_ONE,
        "bootstrap": np.isin(np.arange(k), sel) & (est["bootstrap"] > Z_ONE),
        "maxt_sim": td_stat > crit_maxt,
    }
    # an EB posterior with zero variance means "shrunk to the mean": decide on the shrunk t
    for name in ("eb_grand", "eb_corr", "eb_family"):
        zero = post_sd[name] < 1e-9
        dec[name] = np.where(zero, est[name] > Z_ONE, dec[name])

    # true discovery and confirmation effects in t units
    theta_d = mu_d / sd
    scale_c = sd / sc  # converts a discovery-scale t into the confirmation scale
    rep_ok = tc_stat > Z_ONE

    out = {"est": {}, "dec": {}}
    for name, v in est.items():
        err = v[sel] - theta_d[sel]
        half = Z95 * post_sd[name][sel]
        # predicted confirmation t if the effect carries over unchanged (the planning assumption)
        pred_tc = v[sel] * scale_c[sel]
        p_rep = stats.norm.sf(Z_ONE - pred_tc)
        out["est"][name] = {
            "bias": float(err.mean()),
            "sq": float((err**2).mean()),
            "cover": float((np.abs(err) <= half).mean()) if name != "tweedie" else float("nan"),
            "pred_rep": float(p_rep.mean()),
            "real_rep": float(rep_ok[sel].mean()),
            "brier": float(((p_rep - rep_ok[sel]) ** 2).mean()),
            "pred_tc": float(pred_tc.mean()),
            "real_tc": float(tc_stat[sel].mean()),
        }
    for name, d in dec.items():
        nd = int(d.sum())
        out["dec"][name] = {
            "declared": nd,
            "false": int((d & null).sum()),
            "true": int((d & ~null).sum()),
            "nulls": int(null.sum()),
            "nonnulls": int((~null).sum()),
            "replicated": int((d & rep_ok).sum()),
            "any_false": bool((d & null).any()),
        }
    out["selected_null_share"] = float(null[sel].mean())
    out["rbar_hat"] = rbar
    return out


# ---------------------------------------------------------------- scenario runner


def run_scenario(s: Scenario) -> dict:
    rng = np.random.default_rng(s.seed)
    c = correlation_matrix(s)
    chol = np.linalg.cholesky(c)
    fam = families(s)
    reps = [replicate(s, rng, chol, fam) for _ in range(s.reps)]
    res: dict = {"scenario": asdict(s), "estimators": {}, "decisions": {}}
    for name in ESTIMATORS:
        r = [x["est"][name] for x in reps]
        bias = np.array([x["bias"] for x in r])
        res["estimators"][name] = {
            "bias_t": float(bias.mean()),
            "bias_t_se": float(bias.std(ddof=1) / math.sqrt(len(bias))),
            "rmse_t": float(math.sqrt(np.mean([x["sq"] for x in r]))),
            "coverage_95": float(np.nanmean([x["cover"] for x in r])) if name != "tweedie" else None,
            "predicted_replication": float(np.mean([x["pred_rep"] for x in r])),
            "realised_replication": float(np.mean([x["real_rep"] for x in r])),
            "brier": float(np.mean([x["brier"] for x in r])),
            "predicted_conf_t": float(np.mean([x["pred_tc"] for x in r])),
            "realised_conf_t": float(np.mean([x["real_tc"] for x in r])),
        }
    for name in DECISIONS:
        r = [x["dec"][name] for x in reps]
        decl = sum(x["declared"] for x in r)
        false = sum(x["false"] for x in r)
        nulls = sum(x["nulls"] for x in r)
        nonnulls = sum(x["nonnulls"] for x in r)
        true = sum(x["true"] for x in r)
        fdp = [x["false"] / x["declared"] if x["declared"] else 0.0 for x in r]
        res["decisions"][name] = {
            "per_test_false_positive_rate": false / nulls if nulls else None,
            "familywise_error": float(np.mean([x["any_false"] for x in r])),
            "fdr": float(np.mean(fdp)),
            "power": true / nonnulls if nonnulls else None,
            "declared_per_rep": decl / len(r),
            "replication_rate_of_declared": (sum(x["replicated"] for x in r) / decl) if decl else None,
        }
    res["selected_null_share"] = float(np.mean([x["selected_null_share"] for x in reps]))
    res["rbar_hat_mean"] = float(np.mean([x["rbar_hat"] for x in reps]))
    return res


@dataclass
class Suite:
    base: dict = field(default_factory=dict)
    scenarios: list[dict] = field(default_factory=list)

    def build(self) -> list[Scenario]:
        out = []
        for sc in self.scenarios:
            kw = {**self.base, **sc}
            if "effect_t" in kw:
                kw["effect_t"] = tuple(kw["effect_t"])
            out.append(Scenario(**kw))
        return out


# ---------------------------------------------------------------- cross-scenario summary


def _mean(xs: list) -> float | None:
    xs = [x for x in xs if x is not None and np.isfinite(x)]
    return float(np.mean(xs)) if xs else None


def _max(xs: list) -> float | None:
    xs = [x for x in xs if x is not None and np.isfinite(x)]
    return float(np.max(xs)) if xs else None


def summarize(results: list[dict]) -> dict:
    """Condense the scenarios into one row per method.

    Estimators: mean |bias| and RMSE of the selected signals' discovery t, mean 95% coverage and its
    worst case, and the replication calibration gap (predicted minus realised replication rate,
    averaged, plus its largest absolute value). Decisions: worst family-wise error in the all-null
    scenarios, mean FDR and power in the mixture scenarios, and how often a declared signal replicated.
    """
    null = [r for r in results if r["scenario"]["pi1"] == 0]
    mix = [r for r in results if r["scenario"]["pi1"] > 0]
    est = {}
    for name in ESTIMATORS:
        rows = [r["estimators"][name] for r in results]
        gap = [x["predicted_replication"] - x["realised_replication"] for x in rows]
        est[name] = {
            "mean_abs_bias_t": _mean([abs(x["bias_t"]) for x in rows]),
            "mean_rmse_t": _mean([x["rmse_t"] for x in rows]),
            "mean_coverage_95": _mean([x["coverage_95"] for x in rows]),
            "worst_coverage_95": (
                float(min(x["coverage_95"] for x in rows)) if rows[0]["coverage_95"] is not None else None
            ),
            "mean_replication_gap": _mean(gap),
            "worst_abs_replication_gap": _max([abs(g) for g in gap]),
            "mean_brier": _mean([x["brier"] for x in rows]),
        }
    dec = {}
    for name in DECISIONS:
        dec[name] = {
            "worst_fwer_all_null": _max([r["decisions"][name]["familywise_error"] for r in null]),
            "mean_fdr_mixtures": _mean([r["decisions"][name]["fdr"] for r in mix]),
            "worst_fdr_mixtures": _max([r["decisions"][name]["fdr"] for r in mix]),
            "mean_power_mixtures": _mean([r["decisions"][name]["power"] for r in mix]),
            "mean_replication_of_declared": _mean(
                [r["decisions"][name]["replication_rate_of_declared"] for r in mix]
            ),
        }
    return {"estimators": est, "decisions": dec, "n_null": len(null), "n_mixture": len(mix)}
