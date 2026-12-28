"""Phase 4 Experiment 4: check the analytic results of MATH_FOUNDATIONS against the engine.

Writes docs/phase4/exp4/results_v2/math_checks.json (revision v2; v1 in results/).
Run from the repository root:

    uv run python scripts/p4e4_math_check.py
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import numpy as np

from pts.portfolio.position import exp4 as X
from pts.portfolio.position import policies4 as PL

OUT = Path(os.environ.get("P4E4_RESULTS", "docs/phase4/exp4/results_v2")) / "math_checks.json"
PATHS = 12_000
SEED = 440001


def ratio_ci(a, b):
    """E[a]/E[b] - 1 with a delta-method standard error (paired)."""
    ma, mb = a.mean(), b.mean()
    g = a / mb - ma * b / mb**2
    return float(ma / mb - 1), float(g.std(ddof=1) / math.sqrt(len(a)))


def main():
    out = {}
    pol = {
        "immediate": PL.Immediate,
        "sched12": lambda: PL.Schedule(12),
        "sched3": lambda: PL.Schedule(3),
        **{f"dip{d}": (lambda d=d: PL.WaitDip(d / 100, "start", None)) for d in (5, 10, 15, 20)},
    }
    for env, mu in (("A1_iid_pos", 0.05), ("A2_iid_zero", 0.0)):
        for years in (1, 5):
            r = X.run_cell(env, years, X.flows_lump(), pol, SEED + years, PATHS)
            imm = r["immediate"].a["liquidation"]
            row = {}
            for k in pol:
                if k == "immediate":
                    continue
                est, se = ratio_ci(r[k].a["liquidation"], imm)
                if k.startswith("sched"):
                    ana = -(1 - X.dca_expected_ratio(mu, int(k[5:])))
                else:
                    d = int(k[3:]) / 100
                    ana = -(1 - X.wait_for_dip_ratio(d, years, mu, 0.18))
                rec = {"engine_EW_ratio_minus_1": est, "se": se, "analytic": ana, "z": (est - ana) / se}
                if k.startswith("dip"):
                    d = int(k[3:]) / 100
                    rec["p_arrive_engine"] = float(r[k].diag["arrived"].mean())
                    rec["p_arrive_continuous"] = X.first_passage_prob(d, years, mu, 0.18)
                    rel = r[k].diag["buy_rel_p0"]
                    rec["mean_price_paid_rel_today_when_arrived"] = float(
                        np.nanmean(rel[r[k].diag["arrived"]])
                    )
                row[k] = rec
            out[f"{env}_{years}y"] = row
    # H7: contribution-only feasibility (11.1) against the water-filling allocator
    rng = np.random.default_rng(SEED)
    bad = 0
    n = 20_000
    for _ in range(n):
        N = rng.integers(2, 5)
        tg = rng.dirichlet(np.ones(N))
        V = rng.dirichlet(np.ones(N)) * 1000
        C = float(rng.uniform(0, 1500))
        buy = PL._allocate_rows(V[None, :], np.array([C]), tg, "waterfill", None)[0]
        post = V + buy
        exact = np.allclose(post / post.sum(), tg, atol=1e-7)
        if exact != X.no_sell_feasible(V, tg, C):
            bad += 1
    out["H7_feasibility_mismatches"] = {"cases": n, "mismatches": bad}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
