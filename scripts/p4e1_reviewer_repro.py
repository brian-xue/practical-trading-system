"""Experiment 1, section 13: independent reproduction of the reviewer's D5 sensitivity test,
then the formal closed-loop timeline, one realism step at a time.

Setup (as in scripts/p4_demos.py, demo D5): one asset, 2,000 paths, 10 years, daily signal
s AR(1) with half-life 5, daily R^2 0.5% (IC about 0.07), sigma 20%/yr, gamma 3, target weight
clip(0.5 + s / (gamma var), 0, 1), costs 5 and 20 bp per unit traded, full adjustment
(alpha 1) and alpha 0.2. The paths are the D5 paths: same generator, seed and draw order.

Steps:

1. original: the signal seen at a close is traded at that close; the weight is held fixed
   between trades (no drift);
2. + weight drift: between trades the weight follows the asset return,
   w <- w (1 + r) / (1 + w r);
3. + one-session lag: the adjustment uses the target from the previous close;
4. formal timeline: decide at close t with s_t, fill at the next open. The session return is
   split into an overnight part (earned with the old weight) and an intraday part (earned with
   the new weight) by a Brownian bridge: e_ov = theta e + sqrt(theta (1 - theta)) sigma z,
   e_id = e - e_ov, and the predictable part s splits in the same proportion theta. The total
   session return is unchanged, so steps 1-4 use the same paths. theta = 0 is the original
   timing; theta = 0.3 and 0.5 are reported (assumptions, not estimates);
5. the same formal timeline run through the Phase 4.0 closed-loop simulator (wealth
   accounting, compounding, share orders), as a check of step 4 and of the framework.

The reported figure, as in D5, is the net arithmetic mean excess return per year of the
position (additive P&L, costs subtracted); step 5 also reports annual log growth. Paired
standard errors are across paths, for the difference alpha 0.2 minus alpha 1.

    uv run --frozen python scripts/p4e1_reviewer_repro.py --out docs/phase4/exp1/results/reviewer_repro.json
"""

from __future__ import annotations

import argparse
import math
import platform
import time
from pathlib import Path

import numpy as np

from pts.portfolio.position import arrays, sim
from pts.portfolio.position import managers as M
from pts.strict_json import dumps_strict

D = 252
SEED = 20261224  # scripts/p4_demos.py SEED; D5 used SEED + 10
REVIEWER = {
    ("original", 5): (6.96, 5.30),
    ("drift", 5): (6.96, 5.31),
    ("drift_lag1", 5): (5.89, 4.55),
    ("original", 20): (0.84, 3.29),
    ("drift", 20): (0.84, 3.29),
    ("drift_lag1", 20): (-0.23, 2.54),
}


def d5_paths(P: int = 2000, hl: float = 5.0):
    """Exactly the D5 draws for the first half-life of its loop (hl = 5)."""
    T = D * 10
    sig_e = 0.20 / math.sqrt(D)
    rng = np.random.default_rng(SEED + 10)
    phi = 0.5 ** (1 / hl)
    sd_s = math.sqrt(0.005 / 0.995) * sig_e
    u = rng.standard_normal((P, T)) * sd_s * math.sqrt(1 - phi**2)
    s = np.zeros((P, T))
    s[:, 0] = rng.standard_normal(P) * sd_s
    for t in range(1, T):
        s[:, t] = phi * s[:, t - 1] + u[:, t]
    e = rng.standard_normal((P, T)) * sig_e
    ret = np.zeros((P, T))
    ret[:, 1:] = s[:, :-1] + e[:, 1:]
    tgt = np.clip(0.5 + s / (3.0 * sig_e**2), 0.0, 1.0)
    return s, e, ret, tgt, sig_e


def additive(ret, tgt, cost, alpha, drift=False, lag=0):
    P, T = ret.shape
    w = np.full(P, 0.5)
    pnl = np.zeros(P)
    turn = np.zeros(P)
    for t in range(1, T):
        pnl += w * ret[:, t]
        if drift:
            w = w * (1 + ret[:, t]) / (1 + w * ret[:, t])
        gap = tgt[:, max(t - lag, 0)] - w
        dw = alpha * gap
        pnl -= cost * np.abs(dw)
        turn += np.abs(dw)
        w = w + dw
    return pnl / 10, turn / 10


def split(s, e, sig_e, theta, seed):
    """Overnight / intraday parts of each session return (Brownian bridge on the noise)."""
    z = np.random.default_rng(seed).standard_normal(e.shape)
    e_ov = theta * e + math.sqrt(theta * (1 - theta)) * sig_e * z
    r_ov = np.zeros_like(e)
    r_id = np.zeros_like(e)
    r_ov[:, 1:] = theta * s[:, :-1] + e_ov[:, 1:]
    r_id[:, 1:] = (1 - theta) * s[:, :-1] + (e[:, 1:] - e_ov[:, 1:])
    return r_ov, r_id


def formal_additive(r_ov, r_id, tgt, cost, alpha):
    """Decide at close t on tgt_t; fill at the open of t+1. Weight drifts overnight and intraday."""
    P, T = r_ov.shape
    w = np.full(P, 0.5)
    pnl = np.zeros(P)
    turn = np.zeros(P)
    pending = None
    for t in range(1, T):
        pnl += w * r_ov[:, t]
        w = w * (1 + r_ov[:, t]) / (1 + w * r_ov[:, t])
        if pending is not None:  # target decided at the previous close
            dw = alpha * (pending - w)
            pnl -= cost * np.abs(dw)
            turn += np.abs(dw)
            w = w + dw
        pnl += w * r_id[:, t]
        w = w * (1 + r_id[:, t]) / (1 + w * r_id[:, t])
        pending = tgt[:, t]
    return pnl / 10, turn / 10


class FixedFunctionTarget:
    """Target = clip(0.5 + f / (gamma var), 0, 1) for the one-asset framework check."""

    def __init__(self, sig_e):
        self.sig_e, self.g, self.cap = sig_e, 1.0, None

    def __call__(self, f, var=None):
        return np.clip(0.5 + f / (3.0 * self.sig_e**2), 0.0, 1.0), np.zeros(f.shape[0])


def framework(r_ov, r_id, s, sig_e, cost_bps, alpha):
    P, T = r_ov.shape
    close = np.zeros((P, T))
    opn = np.zeros((P, T))
    close[:, 0] = opn[:, 0] = 100.0
    for t in range(1, T):
        opn[:, t] = close[:, t - 1] * (1 + r_ov[:, t])
        close[:, t] = opn[:, t] * (1 + r_id[:, t])
    z = np.zeros((P, T, 1))
    a = arrays.MarketArrays(
        open=opn[..., None],
        close=close[..., None],
        forecast=s[..., None],
        rf=np.zeros(T),
        latent=z,
        pred=z,
        base=z,
        gap_exp=z,
        stress=np.zeros((P, T)),
        seed=0,
        paths=tuple(range(P)),
    )
    # start at weight 0.5 like D5: first decision at close 1 with warmup 1 is not allowed, so
    # warm up 2 sessions in cash; the first fill moves to alpha of the way to the target.
    cfg = sim.SimConfig(k_real_bps=cost_bps, warmup=2, hard_cap=None, max_gross=1.0)
    pol = M.Policy("p", M.Partial(alpha) if alpha < 1 else M.Immediate())
    r = sim.run(a, pol, FixedFunctionTarget(sig_e), cfg)
    yrs = r.ret.shape[1] / D
    w_id = r.gross_id
    arith = (r.ret.sum(1)) / yrs
    logg = np.log1p(r.ret).sum(1) / yrs
    turn = r.traded.sum(1) / r.wealth.mean(1) / yrs
    return arith, logg, turn, float(w_id.mean())


def summ(x):
    return {"mean": float(x.mean()), "se": float(x.std(ddof=1) / math.sqrt(len(x)))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", type=int, default=2000)
    ap.add_argument("--framework-paths", type=int, default=500)
    ap.add_argument("--out", type=Path, default=Path("docs/phase4/exp1/results/reviewer_repro.json"))
    a = ap.parse_args()
    t0 = time.time()
    s, e, ret, tgt, sig_e = d5_paths(a.paths)
    rows = []
    for cost_bp in (5, 20):
        c = cost_bp / 1e4
        for step, kw in (
            ("original", {}),
            ("drift", {"drift": True}),
            ("drift_lag1", {"drift": True, "lag": 1}),
        ):
            full, tf = additive(ret, tgt, c, 1.0, **kw)
            slow, ts = additive(ret, tgt, c, 0.2, **kw)
            rev = REVIEWER.get((step, cost_bp))
            rows.append(
                {
                    "step": step,
                    "cost_bp": cost_bp,
                    "full": summ(full),
                    "alpha_0.2": summ(slow),
                    "diff_alpha0.2_minus_full": summ(slow - full),
                    "turnover_full": float(tf.mean()),
                    "turnover_alpha_0.2": float(ts.mean()),
                    "reviewer_full_pct": rev[0] if rev else None,
                    "reviewer_alpha_0.2_pct": rev[1] if rev else None,
                }
            )
        for theta in (0.0, 0.3, 0.5):
            r_ov, r_id = split(s, e, sig_e, theta, SEED + 1310)
            full, tf = formal_additive(r_ov, r_id, tgt, c, 1.0)
            slow, ts = formal_additive(r_ov, r_id, tgt, c, 0.2)
            rows.append(
                {
                    "step": f"formal_next_open_theta{theta}",
                    "cost_bp": cost_bp,
                    "full": summ(full),
                    "alpha_0.2": summ(slow),
                    "diff_alpha0.2_minus_full": summ(slow - full),
                    "turnover_full": float(tf.mean()),
                    "turnover_alpha_0.2": float(ts.mean()),
                    "reviewer_full_pct": None,
                    "reviewer_alpha_0.2_pct": None,
                }
            )
    # framework check (subset of paths, theta 0.3)
    Pf = min(a.framework_paths, a.paths)
    r_ov, r_id = split(s, e, sig_e, 0.3, SEED + 1310)
    fw = []
    for cost_bp in (5, 20):
        res = {}
        for alpha in (1.0, 0.2):
            ar, lg, tu, gid = framework(r_ov[:Pf], r_id[:Pf], s[:Pf], sig_e, cost_bp, alpha)
            add, _ = formal_additive(r_ov[:Pf], r_id[:Pf], tgt[:Pf], cost_bp / 1e4, alpha)
            res[f"alpha_{alpha}"] = {
                "framework_arith": summ(ar),
                "framework_log_growth": summ(lg),
                "framework_turnover": float(tu.mean()),
                "additive_same_paths": summ(add),
                "mean_intraday_weight": gid,
            }
        fw.append({"cost_bp": cost_bp, "theta": 0.3, "paths": Pf, **res})
    out = {
        "experiment": "Phase 4 Exp1 section 13 reviewer reproduction",
        "setup": __doc__.split("Steps:")[0].strip(),
        "rows": rows,
        "framework_check": fw,
        "runtime_s": round(time.time() - t0, 1),
        "python": platform.python_version(),
        "numpy": np.__version__,
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(dumps_strict(out, indent=1))
    for r in rows:
        print(
            f"{r['step']:28s} {r['cost_bp']:>3d}bp full {r['full']['mean'] * 100:6.2f}"
            f"  a0.2 {r['alpha_0.2']['mean'] * 100:6.2f}"
            f"  diff {r['diff_alpha0.2_minus_full']['mean'] * 100:6.2f}"
            f" (se {r['diff_alpha0.2_minus_full']['se'] * 100:.2f})"
            f"  reviewer {r['reviewer_full_pct']} / {r['reviewer_alpha_0.2_pct']}"
        )
    for f in fw:
        print(f)


if __name__ == "__main__":
    main()
