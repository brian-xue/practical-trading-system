"""Compare a results_v2 rerun (corrected execution engine) with the frozen v1 results.

Walks both JSON trees and reports the largest absolute difference over numeric leaves, the leaf
where it occurs and any structural differences. Run:
  uv run python scripts/p4e3_v2_compare.py confirm.json mech_capital.json explore.json:D6
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from pts.strict_json import dumps_strict

V1 = Path("docs/phase4/exp3/results")
V2 = Path("docs/phase4/exp3/results_v2")


def walk(a, b, path, acc):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                acc["structural"].append(f"{path}/{k}")
                continue
            walk(a[k], b[k], f"{path}/{k}", acc)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            acc["structural"].append(f"{path} (len {len(a)} vs {len(b)})")
        for i, (x, y) in enumerate(zip(a, b, strict=False)):
            walk(x, y, f"{path}[{i}]", acc)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if a is None or b is None or (isinstance(a, float) and math.isnan(a)):
            return
        d = abs(float(a) - float(b))
        acc["n"] += 1
        if d > acc["max"]:
            acc["max"], acc["where"], acc["values"] = d, path, (a, b)
        if d > 1e-9:
            acc["n_gt_1e9"] += 1
            if len(acc["examples"]) < 15:
                acc["examples"].append({"leaf": path, "v1": a, "v2": b})
    elif a != b:
        acc["structural"].append(f"{path} ({a!r} vs {b!r})")


def compare(name):
    fn, _, sub = name.partition(":")
    a = json.loads((V1 / fn).read_text())
    b = json.loads((V2 / fn).read_text())
    if fn.startswith(("confirm", "explore")):
        a, b = a["rows"], b["rows"]
    if fn == "mech_capital.json":  # cells come back in pool order: key them by setting

        def keyed(r):
            return {
                f"{c['env']}|{c['capital']}|{c['integer']}|{c['fee_min']}": c for c in r["result"]["cells"]
            }

        a, b = keyed(a), keyed(b)
    if sub:
        a, b = a[sub], b[sub]
    elif fn.startswith("explore"):
        raise SystemExit("explore needs :ENV")
    acc = {"n": 0, "max": 0.0, "where": None, "values": None, "n_gt_1e9": 0, "examples": [], "structural": []}
    walk(a, b, fn + (":" + sub if sub else ""), acc)
    acc["structural"] = acc["structural"][:20]
    return acc


if __name__ == "__main__":
    out = {n: compare(n) for n in sys.argv[1:]}
    (V2 / "v2_compare.json").write_text(dumps_strict(out))
    for n, r in out.items():
        print(
            n,
            "leaves",
            r["n"],
            "max diff",
            r["max"],
            "at",
            r["where"],
            "n>1e-9",
            r["n_gt_1e9"],
            "structural",
            len(r["structural"]),
        )
