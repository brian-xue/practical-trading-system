"""Shared definitions for Phase 4 Experiment 2 (exits, re-entry, signal breakdown).

Environments, policy sets, execution settings and per-path metrics used by the exploration,
calibration and confirmation scripts. The frozen protocol (docs/phase4/exp2/PROTOCOL.md) refers
to the names defined here; a change to anything used by the confirmation needs a new protocol
revision.
"""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from pts.portfolio.position import breakdown as B
from pts.portfolio.position import dynamic as D
from pts.portfolio.position import env2 as E
from pts.portfolio.position import managers as M
from pts.portfolio.position import sim as S

START = 252
YEAR = 252
MU = 0.08  # arithmetic drift of the risky asset in the base environments (premium 6% over cash)

# ------------------------------------------------------------------ environments (2A / 2B)
ENVS: dict[str, E.Env2Spec] = {
    "iid_zero_premium": E.Env2Spec("iid_zero_premium", mu=0.02),
    "iid_drift": E.Env2Spec("iid_drift", mu=MU),
    "iid_fat_tails": E.Env2Spec("iid_fat_tails", mu=MU, tails_dof=4.0),
    "trend_weak": E.Env2Spec("trend_weak", mu=MU, trend_phi=0.99, trend_r2=0.003),
    "trend_strong": E.Env2Spec("trend_strong", mu=MU, trend_phi=0.995, trend_r2=0.01),
    "mean_reversion": E.Env2Spec("mean_reversion", mu=MU, vol=0.12, mr_half_life=120, mr_sd=0.12),
    "regime_bear": E.Env2Spec("regime_bear", regime=(0.15, -0.25, 0.12, 0.30, 500, 120)),
    "regime_mild": E.Env2Spec("regime_mild", regime=(0.12, 0.00, 0.13, 0.22, 500, 120)),
    "vol_clustering": E.Env2Spec("vol_clustering", mu=MU, garch=(0.05, 0.90, 0.06)),
    "crash_gaps": E.Env2Spec("crash_gaps", mu=MU + 0.04, jump_prob=1 / 500, jump_mean=-0.08, jump_sd=0.04),
    "v_recovery": E.Env2Spec(
        "v_recovery", mu=MU, episodes=E.Episodes(rate=0.3, depth=0.25, fall=15, recover=30)
    ),
    "impairment": E.Env2Spec(
        "impairment", mu=MU + 0.0375, episodes=E.Episodes(rate=0.15, depth=0.25, recover=None)
    ),
}

# persistence sweep (question 5): latent AR(1) trend and Markov regimes
TREND_SWEEP = [(phi, r2) for phi in (0.95, 0.98, 0.99, 0.995, 0.998) for r2 in (0.001, 0.003, 0.01, 0.03)]
REGIME_SWEEP = [
    (bear, dur) for bear in (0.04, 0.0, -0.10, -0.25, -0.40) for dur in ((250, 60), (500, 120), (1000, 250))
]


def trend_env(phi, r2):
    return E.Env2Spec(f"trend_phi{phi}_r2{r2}", mu=MU, trend_phi=phi, trend_r2=r2)


def regime_env(bear, dur):
    db, ds = dur
    return E.Env2Spec(f"regime_bear{bear:+.2f}_d{db}-{ds}", regime=(0.15, bear, 0.12, 0.30, db, ds))


# ------------------------------------------------------------------ environments (2C)
IC_LEVELS = (0.02, 0.05, 0.10)
SIGNAL_KINDS = ("none", "decay", "vanish", "invert", "temporary", "temporary_invert")


def signal_env(kind: str, ic: float) -> E.Env2Spec:
    return E.Env2Spec(f"sig_{kind}_ic{ic:g}", mu=MU, signal=E.SignalEnv(ic=ic, fs_corr=0.9, kind=kind))


# ------------------------------------------------------------------ execution
def sim_cfg(k_bps: float = 5.0, cell: str = "base") -> S.SimConfig:
    if cell == "small_account":  # $10k, whole shares, $1 minimum fee
        return S.SimConfig(
            capital=10_000, hard_cap=None, max_gross=1.0, k_real_bps=k_bps, fee_min=1.0, integer_shares=True
        )
    return S.SimConfig(hard_cap=None, max_gross=1.0, k_real_bps=k_bps)


TRADE = M.Band(b=0.02, to="target", zero_exit=True)


def execute(arr, w, cfg) -> S.RunResult:
    """Run a desired-weight path (P, T) through the Phase 4 closed-loop simulator."""
    return S.run(D.desired_to_arrays(arr, w), M.Policy("desired", trade=TRADE), D.Desired(1.0), cfg)


def per_path(r: S.RunResult) -> dict[str, np.ndarray]:
    W = r.wealth
    years = (W.shape[1] - 1) / YEAR
    lr = np.log1p(np.maximum(r.ret, -0.999999))
    peak = np.maximum.accumulate(W, axis=1)
    dd = 1.0 - W / peak
    under = dd > 1e-12
    # longest underwater spell (sessions)
    longest = np.zeros(W.shape[0])
    run = np.zeros(W.shape[0])
    for t in range(under.shape[1]):
        run = np.where(under[:, t], run + 1, 0)
        longest = np.maximum(longest, run)
    mean_w = W.mean(1)
    q05 = np.quantile(r.ret, 0.05, axis=1)
    es = np.array([r.ret[i][r.ret[i] <= q05[i]].mean() for i in range(W.shape[0])])
    return {
        "log_growth": lr.sum(1) / years,
        "arith": r.ret.mean(1) * YEAR,
        "vol": r.ret.std(1, ddof=1) * math.sqrt(YEAR),
        "max_dd": dd.max(1),
        "longest_underwater": longest,
        "es05_daily": es,
        "terminal": W[:, -1] / W[:, 0],
        "turnover": r.traded.sum(1) / mean_w / years,
        "cost_drag": r.cost.sum(1) / mean_w / years,
        "gross": r.gross_id.mean(1),
        "orders_per_year": r.counts["orders"] / years,
    }


def summary(pp: dict[str, np.ndarray]) -> dict:
    s = {k: float(np.mean(v)) for k, v in pp.items()}
    n = len(pp["log_growth"])
    s["log_growth_se"] = float(pp["log_growth"].std(ddof=1) / math.sqrt(n))
    s["log_growth_p05"] = float(np.quantile(pp["log_growth"], 0.05))
    s["terminal_q05"] = float(np.quantile(pp["terminal"], 0.05))
    s["p_dd_gt_30"] = float((pp["max_dd"] > 0.30).mean())
    s["p_loss"] = float((pp["terminal"] < 1).mean())
    return s


def paired(
    a, b, keys=("log_growth", "terminal", "max_dd", "vol", "cost_drag", "gross", "es05_daily")
) -> dict:
    n = len(a["log_growth"])
    out = {}
    for k in keys:
        d = a[k] - b[k]
        out[k] = {"mean": float(d.mean()), "se": float(d.std(ddof=1) / math.sqrt(n))}
    out["p_under"] = float((a["log_growth"] < b["log_growth"]).mean())
    return out


# ------------------------------------------------------------------ 2A / 2B policy grid
EXITS = (
    [D.Exit("fixed", L=x) for x in (0.05, 0.10, 0.20)]
    + [D.Exit("trailing", L=x) for x in (0.05, 0.10, 0.20)]
    + [D.Exit("voltrail", k=x) for x in (2.0, 3.0, 4.0)]
    + [D.Exit("time", n=x) for x in (63, 126)]
    + [D.Exit("trend", n=x) for x in (50, 200)]
)
REENTRIES = [
    D.Reentry("immediate"),
    D.Reentry("cooldown", n=21),
    D.Reentry("recover", h=0.0),
    D.Reentry("recover", h=0.05),
    D.Reentry("trend", n=50),
    D.Reentry("volnorm"),
    D.Reentry("recover", h=0.0, ramp=21),
]


def grid_policies() -> list:
    pols = [D.StopPolicy()]  # buy and hold
    for ex in EXITS:
        for re in REENTRIES:
            pols.append(D.StopPolicy(ex, re))
    for ex in EXITS:  # partial: halve instead of liquidating, re-enter on recovery
        pols.append(D.StopPolicy(replace(ex, cut_to=0.5), D.Reentry("recover", h=0.0)))
    pols += [D.StopPolicy(D.Exit("trend", n=200), D.Reentry("trend", n=200))]  # simple SMA200 filter
    pols += [D.Progressive(0.05, 0.20, 0.0), D.Progressive(0.10, 0.30, 0.25), D.Progressive(0.05, 0.25, 0.5)]
    pols += [D.DrawdownCap(alpha=0.80, mult=3.0), D.DrawdownCap(alpha=0.90, mult=5.0)]
    return pols


CONST_LEVELS = tuple(np.round(np.arange(0.1, 1.01, 0.1), 2))


def interp_matched(const_rows: dict, x_key: str, x: float, y_key: str = "log_growth") -> float:
    """Value of ``y_key`` for a constant-exposure portfolio whose ``x_key`` equals x, by linear
    interpolation over the constant grid (exploration only; confirmation runs the constant)."""
    xs = np.array([const_rows[c][x_key] for c in CONST_LEVELS])
    ys = np.array([const_rows[c][y_key] for c in CONST_LEVELS])
    o = np.argsort(xs)
    return float(np.interp(x, xs[o], ys[o]))


# ------------------------------------------------------------------ 2C policy set
STRATEGY = B.Strategy(w0=0.5, kappa=0.25)
FA_TARGETS = (0.20, 0.50)  # probability of at least one false alarm in ten intact years


def switch_detectors(version: str = "v1"):
    """(name, factory(h), search range, increasing) for threshold calibration.

    ``version`` "v1" reproduces the frozen protocol (ActiveDrawdown with the pooled look-ahead
    initialisation); "v2" uses the causal per-path warm-up (correction round 2026-12-27)."""
    init = {"v1": "pooled_v1", "v2": "causal"}[version]
    return [
        ("cusum", lambda h: B.Cusum(h=h), (0.5, 400.0), True),
        ("rollmean252", lambda h: B.RollMean(n=252, h=h), (0.0, 6.0), True),
        ("active_dd", lambda h: B.ActiveDrawdown(h=h, init=init), (0.2, 8.0), True),
        ("hmm_switch", lambda h: B.HMMSwitch(h=h), (1e-6, 0.5), False),
    ]


def gradual_detectors():
    return [
        ("bayes252", B.BayesSlope(252)),
        ("bayes756", B.BayesSlope(756)),
        ("hmm_prob", B.HMMGradual()),
        ("bocpd", B.BOCPD()),
    ]
