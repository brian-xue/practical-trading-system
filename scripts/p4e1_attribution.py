"""Phase 4 Experiment 1: economic attribution and break-even quantities (brief section 10).

Reads the frozen confirmation output and the exploration output; runs no new simulation.

Identity used (exact, per path, then averaged): annual arithmetic net return difference
    = gross return difference (before costs) + transaction costs saved.
Log growth is not split additively; its difference is reported next to the arithmetic identity.

    uv run --frozen python scripts/p4e1_attribution.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs/phase4/exp1/results"
BASE = "A5 immediate weekly"
NEAR_ZERO = 0.005  # capture below 0.5 % a year makes a ratio meaningless


def _num(x):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else x


def _crossings(xs, ys):
    """Every sign change of ys, by linear interpolation, with its direction."""
    out = []
    for (x0, y0), (x1, y1) in zip(zip(xs, ys, strict=True), zip(xs[1:], ys[1:], strict=True), strict=False):
        if (y0 < 0) != (y1 < 0):
            out.append(
                {
                    "bp": x0 + (x1 - x0) * (-y0) / (y1 - y0),
                    "direction": "becomes better above" if y1 >= 0 else "becomes worse above",
                }
            )
    return out


def confirmation_attribution(conf):
    out = {}
    for cid, c in conf["cells"].items():
        b = c["summary"][BASE]
        a1 = c["summary"]["A1 immediate daily"]
        rows = {}
        for p, v in c["vs_baseline"].items():
            s = c["summary"][p]
            arith = s["arith"] - b["arith"]
            ident = v["gross_return_diff"] + v["cost_saved"]
            cap_a1 = a1["pred_capture"]
            rows[p] = {
                "log_growth_diff": v["log_growth"]["mean"],
                "log_growth_diff_se": v["log_growth"]["se"],
                "arith_diff": arith,
                "gross_return_diff": v["gross_return_diff"],
                "cost_saved": v["cost_saved"],
                "identity_residual": arith - ident,
                "pred_capture_diff": v["pred_capture_diff"],
                "capture_retained_vs_daily": (
                    None if abs(cap_a1) < NEAR_ZERO else s["pred_capture"] / cap_a1
                ),
                "capture_retained_vs_weekly": (
                    None if abs(b["pred_capture"]) < NEAR_ZERO else s["pred_capture"] / b["pred_capture"]
                ),
                "gross_ratio": v["gross_ratio"],
                "turnover_ratio": v["turnover_ratio"],
                "layer": v["layer"],
                "near_zero_denominator": abs(cap_a1) < NEAR_ZERO,
            }
        out[cid] = {"env": c["env"], "cost_bp": c["cost_bp"], "rows": rows}
    return out


def break_even_cost(conf):
    """Cost (bp) at which a policy's log growth equals the weekly rule, from cells C0, C1, C2."""
    costs = [0, 5, 20]
    cells = ["C0", "C1", "C2"]
    out = {}
    for p in conf["cells"]["C1"]["vs_baseline"]:
        ys = [conf["cells"][c]["vs_baseline"][p]["log_growth"]["mean"] for c in cells]
        out[p] = {
            "diff_by_cost": dict(zip([str(k) for k in costs], ys, strict=True)),
            "crossings": _crossings(costs, ys),
        }
    return out


def exploration_break_evens(expl):
    rows = [r for r in expl["rows"] if r["stage"] == "b2" and r["label"] == "speed"]
    by = {(r["env"], r["cost_bp"]): r["policies"] for r in rows}
    hls = [1, 5, 20, 60, 120]
    costs = sorted({r["cost_bp"] for r in rows})
    lg = lambda P, p: P[p]["summary"]["log_growth"]  # noqa: E731
    out = {"monthly_vs_weekly": {}, "partial_0.1_vs_weekly": {}, "weekly_vs_daily": {}}
    for h in hls:
        for name, x, y in (
            ("monthly_vs_weekly", "A21 immediate monthly", BASE),
            ("partial_0.1_vs_weekly", "B partial 0.1", BASE),
            ("weekly_vs_daily", BASE, "A1 immediate daily"),
        ):
            ys = [lg(by[(f"hl{h}", k)], x) - lg(by[(f"hl{h}", k)], y) for k in costs]
            out[name][f"hl{h}"] = {
                "diff_by_cost": dict(zip([str(k) for k in costs], ys, strict=True)),
                "crossings": _crossings(costs, ys),
            }
    # forecast strength: weak / base / strong at 5 and 20 bp
    b3 = {(r["env"], r["cost_bp"]): r["policies"] for r in expl["rows"] if r["stage"] == "b3"}
    b1 = {r["cost_bp"]: r["policies"] for r in expl["rows"] if r["stage"] == "b1"}
    strength = {}
    for k in (5, 20):
        cells = {
            "zero_info": b3[("zero_info", k)],
            "weak": b3[("weak", k)],
            "base": b1[k],
            "strong_diag": b3[("strong_diag", k)],
        }
        strength[str(k)] = {
            env: {
                p: P[p]["summary"]["log_growth"]
                for p in (
                    "A1 immediate daily",
                    BASE,
                    "A21 immediate monthly",
                    "B partial 0.1",
                    "B partial 0.2",
                    "F forecast EWMA 5",
                )
                if p in P
            }
            for env, P in cells.items()
        }
    out["by_forecast_strength"] = strength
    return out


def main():
    import argparse

    global RES
    ap = argparse.ArgumentParser()
    ap.add_argument("--res-dir", type=Path, default=RES, help="directory holding the input and output JSON")
    RES = ap.parse_args().res_dir
    conf = json.loads((RES / "confirmation.json").read_text())
    expl = json.loads((RES / "exploration.json").read_text())
    res = {
        "source": [
            "results/confirmation.json (frozen protocol exp1-confirmation-v1)",
            "results/exploration.json",
        ],
        "baseline": BASE,
        "near_zero_threshold": NEAR_ZERO,
        "confirmation": confirmation_attribution(conf),
        "break_even_cost_confirmation": break_even_cost(conf),
        "exploration": exploration_break_evens(expl),
    }
    txt = json.dumps(res, indent=1, allow_nan=False, default=_num)
    (RES / "attribution.json").write_text(txt + "\n")
    print("wrote results/attribution.json")
    be = res["break_even_cost_confirmation"]
    for p, v in be.items():
        cr = [(round(c["bp"], 1), c["direction"]) for c in v["crossings"]]
        print(f"{p:45s} {cr}  {[round(100 * y, 2) for y in v['diff_by_cost'].values()]}")
    for name in ("monthly_vs_weekly", "partial_0.1_vs_weekly", "weekly_vs_daily"):
        print(
            name,
            {
                h: [(round(c["bp"], 1), c["direction"]) for c in v["crossings"]]
                for h, v in res["exploration"][name].items()
            },
        )
    for cid in ("C1", "C2"):
        for p, r in res["confirmation"][cid]["rows"].items():
            print(
                cid, f"{p:45s} resid {r['identity_residual']:.1e} keep_daily {r['capture_retained_vs_daily']}"
            )


if __name__ == "__main__":
    main()
