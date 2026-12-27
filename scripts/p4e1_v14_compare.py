"""Compare the v1.2 Experiment 1 results with the v1.4 rerun (minimum-fee correction, 2026-12-27).

v1.3 changed no result, so v1.2 is the latest result set. The v1.4 rerun lives in results/v1_4/.

None of the earlier result sets (results/, results/v1_1_bugfix/, results/v1_2/) is touched.
This script writes a strict-JSON summary of what changed:

    uv run --frozen python scripts/p4e1_v14_compare.py
"""

from __future__ import annotations

import json
from pathlib import Path

from pts.strict_json import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs/phase4/exp1/results"
OLD = RES / "v1_2"
NEW = RES / "v1_4"
OUT = ROOT / "docs/phase4/exp1/bugfix_v14/result_changes.json"
TOL = 1e-12
SKIP = {"runtime_s", "python", "numpy"}


def _leaves(x, p=""):
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in SKIP:
                yield from _leaves(v, f"{p}/{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _leaves(v, f"{p}[{i}]")
    else:
        yield p, x


def _numeric_changes(a, b):
    la, lb = dict(_leaves(a)), dict(_leaves(b))
    n, changed, struct = 0, 0, []
    for k in la.keys() | lb.keys():
        if k not in la or k not in lb:
            struct.append(k)
            continue
        x, y = la[k], lb[k]
        n += 1
        if isinstance(x, (int, float)) and isinstance(y, (int, float)) and not isinstance(x, bool):
            if abs(x - y) > TOL * max(1.0, abs(x)):
                changed += 1
        elif x != y:
            changed += 1
    return {"leaves": n, "changed": changed, "structural_differences": sorted(struct)}


def _growth_rows(rows_a, rows_b):
    out = []
    for ra, rb in zip(rows_a, rows_b, strict=True):
        assert (ra["stage"], ra["env"], ra["label"], ra["cost_bp"]) == (
            rb["stage"],
            rb["env"],
            rb["label"],
            rb["cost_bp"],
        )
        for p, va in ra["policies"].items():
            sa, sb = va["summary"], rb["policies"][p]["summary"]
            d = sb["log_growth"] - sa["log_growth"]
            if abs(d) > TOL or abs(sb["turnover"] - sa["turnover"]) > 1e-9:
                out.append(
                    {
                        "stage": ra["stage"],
                        "cell": ra["label"],
                        "env": ra["env"],
                        "cost_bp": ra["cost_bp"],
                        "policy": p,
                        "log_growth_v1_2": sa["log_growth"],
                        "log_growth_v1_4": sb["log_growth"],
                        "change_pp": 100 * d,
                        "se_pp": 100 * sa["log_growth_se"],
                        "turnover_v1_2": sa["turnover"],
                        "turnover_v1_4": sb["turnover"],
                    }
                )
    return sorted(out, key=lambda r: -abs(r["change_pp"]))


def main():
    files = ["confirmation", "exploration", "turnover", "attribution", "reviewer_repro"]
    old = {f: json.loads((OLD / f"{f}.json").read_text()) for f in files}
    new = {f: json.loads((NEW / f"{f}.json").read_text()) for f in files}
    res = {"tolerance_relative": TOL, "files": {f: _numeric_changes(old[f], new[f]) for f in files}}

    expl = _growth_rows(old["exploration"]["rows"], new["exploration"]["rows"])
    res["exploration"] = {
        "policy_cells": sum(len(r["policies"]) for r in old["exploration"]["rows"]),
        "changed_policy_cells": len(expl),
        "max_abs_change_pp_outside_1000_accounts": max(
            (abs(r["change_pp"]) for r in expl if "$1,000" not in r["cell"]), default=0.0
        ),
        "max_abs_change_pp_outside_small_account_stage": max(
            (abs(r["change_pp"]) for r in expl if r["stage"] != "b4"), default=0.0
        ),
        "changes": expl,
    }

    c0, c1 = old["confirmation"], new["confirmation"]
    cells = []
    for c in c0["cells"]:
        for p, s in c0["cells"][c]["summary"].items():
            t = c1["cells"][c]["summary"][p]
            cells.append(
                {
                    "cell": c,
                    "policy": p,
                    "log_growth_v1_2": s["log_growth"],
                    "log_growth_v1_4": t["log_growth"],
                    "change_pp": 100 * (t["log_growth"] - s["log_growth"]),
                    "se_pp": 100 * s["log_growth_se"],
                }
            )
    cells.sort(key=lambda r: -abs(r["change_pp"]))
    res["confirmation"] = {
        "classifications_unchanged": c0["overall_class"] == c1["overall_class"],
        "primary_test_means_max_abs_change_pp": max(
            100 * abs(c1["primary_tests"][k]["mean"] - v["mean"]) for k, v in c0["primary_tests"].items()
        ),
        "largest_cell_changes": cells[:10],
    }
    t0, t1 = old["turnover"], new["turnover"]
    res["turnover"] = {
        "decomposition_h5_5bp_unchanged": t0["decomposition_h5_5bp"] == t1["decomposition_h5_5bp"],
        "ablations_unchanged": t0["ablations_frictionless_h5"] == t1["ablations_frictionless_h5"],
    }
    OUT.write_text(dumps_strict(res, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
    for f, v in res["files"].items():
        print(f"{f:15s} {v['changed']:5d} of {v['leaves']:6d} numbers changed")
    print("confirmation classes unchanged:", res["confirmation"]["classifications_unchanged"])
    print(
        "max primary-test change (pp):", round(res["confirmation"]["primary_test_means_max_abs_change_pp"], 6)
    )
    print(
        "exploration max change outside $1,000 cells (pp):",
        round(res["exploration"]["max_abs_change_pp_outside_1000_accounts"], 3),
    )
    print(
        "exploration max change outside the small-account stage (pp):",
        round(res["exploration"]["max_abs_change_pp_outside_small_account_stage"], 3),
    )


if __name__ == "__main__":
    main()
