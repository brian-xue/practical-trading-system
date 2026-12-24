"""Mathematical audit of the M3.2 Gaussian Kelly sizer on real decision inputs (synthetic only).

    uv run --frozen python scripts/m32_kelly_audit.py [--paths 20] [--seed 20261225]

For every decision of ``--paths`` base-market paths it takes the exact inputs the sizer sees
(mu, Sigma over the eligible set) and compares:

A. the active-set long-only step with the exact non-negative quadratic optimum (NNLS on the
   Cholesky factor: max w'mu - w'Sigma w / 2 s.t. w >= 0);
B. the sizer's output (fraction, then clip at the cap, then scale to gross <= 1) with the exact
   optimum of lambda * (w'mu) - w'Sigma w / 2 s.t. 0 <= w <= cap, sum w <= 1 (SLSQP), in the
   quadratic objective, which is the objective the sizer claims to approximate;
C. the quadratic objective with the exact expected log growth E[log(1 + w'r)], r ~ N(mu, Sigma)
   (Gauss-Hermite in the portfolio return), at the sizer's weights and at the exact optimum;
D. conditioning of the shrunk covariance on the eligible set.

Writes docs/phase3/m32/kelly_audit.json.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.optimize import minimize, nnls

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from m32_sizing_study import BASE_EX, BASE_MK  # noqa: E402

from pts.portfolio.harness.dgp import generate  # noqa: E402
from pts.portfolio.harness.gq import active_set_kelly  # noqa: E402
from pts.portfolio.harness.policies import Observation  # noqa: E402
from pts.portfolio.harness.runner import decision_positions  # noqa: E402
from pts.portfolio.harness.sizing import EdgeAbove, ForecastEstimator, KellySizer  # noqa: E402

GH_X, GH_W = np.polynomial.hermite_e.hermegauss(40)  # probabilists' Hermite: weight exp(-x^2/2)
GH_W = GH_W / GH_W.sum()


def nnqp(mu: np.ndarray, S: np.ndarray) -> np.ndarray:
    """Exact argmax w'mu - w'Sw/2, w >= 0, via NNLS: ||L'w - L^-1 mu||^2 with S = L L'."""
    L = np.linalg.cholesky(S)
    b = np.linalg.solve(L, mu)
    w, _ = nnls(L.T, b, maxiter=50 * len(mu))
    return w


def box_qp(mu, S, lam, cap, gross, w0) -> np.ndarray:
    n = len(mu)

    def f(w):
        return -(lam * w @ mu - 0.5 * w @ S @ w)

    def g(w):
        return -(lam * mu - S @ w)

    cons = [{"type": "ineq", "fun": lambda w: gross - w.sum(), "jac": lambda w: -np.ones(n)}]
    r = minimize(
        f,
        np.clip(w0, 0, cap if cap else None),
        jac=g,
        bounds=[(0.0, cap)] * n,
        constraints=cons,
        method="SLSQP",
        options={"ftol": 1e-15, "maxiter": 500},
    )
    return np.clip(r.x, 0.0, cap if cap else np.inf)


def quad(w, mu, S, lam=1.0):
    return float(lam * w @ mu - 0.5 * w @ S @ w)


def elog(w, mu, S):
    m, v = float(w @ mu), float(w @ S @ w)
    if v <= 0:
        return math.log1p(m)
    x = m + math.sqrt(v) * GH_X
    return float(GH_W @ np.log1p(np.maximum(x, -0.999999)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", type=int, default=20)
    ap.add_argument("--seed", type=int, default=20261225)
    ap.add_argument("--market", choices=["base", "duplicates", "het_vol"], default="base")
    a = ap.parse_args()
    market = BASE_MK
    if a.market == "duplicates":
        market = replace(BASE_MK, duplicates=((1, 0), (3, 2), (5, 4)))
    elif a.market == "het_vol":
        market = replace(BASE_MK, idio_vol=tuple(np.linspace(0.10, 0.46, BASE_MK.n_assets)))
    h = BASE_EX.rebalance_every
    est, rule = ForecastEstimator(), EdgeAbove(0.0)
    sz = KellySizer(0.5)
    rec = {
        k: []
        for k in (
            "supp_diff",
            "l1_as",
            "gap_as",
            "cap_bind",
            "gross_bind",
            "gap_box",
            "l1_box",
            "gross_sizer",
            "gross_box",
            "cond",
            "mineig",
            "elog_err",
            "elog_gap_box",
            "n_elig",
            "share_at_cap",
            "all_at_cap_but_one",
            "n_support",
            "gross_minus_cap_count",
        )
    }
    n_dec = 0
    for p in range(a.paths):
        world = generate(market, a.seed, p)
        for t in decision_positions(market.n_days, BASE_EX):
            e = est(Observation(world.observable, t), None, h)
            ok = rule(e, h)
            idx = np.nonzero(ok)[0]
            n_dec += 1
            if len(idx) == 0:
                continue
            mu, S = e.mu[idx], e.cov[np.ix_(idx, idx)]
            ev = np.linalg.eigvalsh(S)
            rec["cond"].append(float(ev[-1] / ev[0]))
            rec["mineig"].append(float(ev[0]))
            rec["n_elig"].append(len(idx))
            # A: active set vs exact NNQP
            x_as = active_set_kelly(e.mu, e.cov, ok)[idx]
            x_ex = nnqp(mu, S)
            rec["supp_diff"].append(float(((x_as > 1e-12) != (x_ex > 1e-12)).any()))
            rec["l1_as"].append(float(np.abs(x_as - x_ex).sum() / max(np.abs(x_ex).sum(), 1e-12)))
            q_ex = quad(x_ex, mu, S)
            rec["gap_as"].append((q_ex - quad(x_as, mu, S)) / q_ex if q_ex > 0 else 0.0)
            # B: sizer vs exact constrained optimum (fraction 0.5, cap 0.25, gross 1)
            w_s = sz(e, ok)[idx]
            raw = 0.5 * x_as
            rec["cap_bind"].append(float((raw > 0.25).any()))
            rec["gross_bind"].append(float(np.minimum(raw, 0.25).sum() > 1.0))
            w_b = box_qp(mu, S, 0.5, 0.25, 1.0, w_s)
            qb, qs = quad(w_b, mu, S, 0.5), quad(w_s, mu, S, 0.5)
            rec["gap_box"].append((qb - qs) / abs(qb) if qb > 0 else 0.0)
            rec["l1_box"].append(float(np.abs(w_b - w_s).sum()))
            rec["gross_sizer"].append(float(w_s.sum()))
            rec["gross_box"].append(float(w_b.sum()))
            # E: how much of the sizer's output is the cap: share of held names at 25%, and how
            # far gross is from 0.25 x (number of held names)
            nz = w_s[w_s > 1e-12]
            if len(nz):
                rec["share_at_cap"].append(float(np.isclose(nz, 0.25, atol=1e-9).mean()))
                rec["all_at_cap_but_one"].append(float((~np.isclose(nz, 0.25, atol=1e-9)).sum() <= 1))
                rec["n_support"].append(len(nz))
                rec["gross_minus_cap_count"].append(float(w_s.sum() - min(1.0, 0.25 * len(nz))))
            # C: quadratic approximation vs exact Gaussian expected log growth, at full Kelly scale
            w_full = np.minimum(x_ex, 1.0)
            if w_full.sum() > 1:
                w_full = w_full / w_full.sum()
            ql = quad(w_full, mu, S)
            rec["elog_err"].append(abs(elog(w_full, mu, S) - ql) / max(abs(ql), 1e-12))
            rec["elog_gap_box"].append(elog(w_b, mu, S) - elog(w_s, mu, S))

    def s(x, pct=(5, 50, 95)):
        x = np.asarray(x, float)
        return {"mean": float(x.mean()), **{f"p{q}": float(np.percentile(x, q)) for q in pct}, "n": len(x)}

    out = {
        "market": a.market,
        "seed": a.seed,
        "paths": a.paths,
        "decisions": n_dec,
        "decisions_with_eligible": len(rec["cond"]),
        "A_active_set_vs_exact_nnqp": {
            "share_support_differs": float(np.mean(rec["supp_diff"])),
            "relative_L1_weight_diff": s(rec["l1_as"]),
            "relative_objective_gap": s(rec["gap_as"]),
        },
        "B_sizer_vs_exact_constrained": {
            "share_cap_binds": float(np.mean(rec["cap_bind"])),
            "share_gross_binds_after_clip": float(np.mean(rec["gross_bind"])),
            "relative_objective_gap": s(rec["gap_box"]),
            "L1_weight_diff": s(rec["l1_box"]),
            "gross_sizer": s(rec["gross_sizer"]),
            "gross_exact": s(rec["gross_box"]),
            "elog_gain_of_exact_per_interval": s(rec["elog_gap_box"]),
        },
        "C_quadratic_vs_exact_elog_relative_error": s(rec["elog_err"]),
        "D_cov_condition_number": s(rec["cond"]),
        "D_min_eigenvalue": s(rec["mineig"]),
        "n_eligible": s(rec["n_elig"]),
        "E_cap_structure": {
            "share_of_held_names_at_cap": float(np.mean(rec["share_at_cap"])),
            "share_decisions_all_held_at_cap_but_at_most_one": float(np.mean(rec["all_at_cap_but_one"])),
            "n_held": s(rec["n_support"]),
            "gross_minus_min_1_quarter_times_n_held": s(rec["gross_minus_cap_count"]),
        },
    }
    suffix = "" if a.market == "base" else f"_{a.market}"
    p = ROOT / "docs" / "phase3" / "m32" / f"kelly_audit{suffix}.json"
    p.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
