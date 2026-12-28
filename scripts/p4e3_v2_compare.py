"""Compare a rerun on a corrected execution engine with an earlier set of results.

Walks both JSON trees and reports the largest absolute difference over numeric leaves, the leaf
where it occurs and any structural differences. Run from the repository root:
  uv run --frozen python scripts/p4e3_v2_compare.py confirm.json mech_capital.json \
      explore.json:D6_suspension_illiquidity
compares results_v2 with the frozen v1 results and writes results_v2/v2_compare.json. v3 (2026-12-28):
  uv run --frozen python scripts/p4e3_v2_compare.py --base docs/phase4/exp3/results_v2 \
      --new docs/phase4/exp3/results_v3 --out docs/phase4/exp3/results_v3/v3_compare.json \
      confirm.json mech_capital.json explore.json:D6_suspension_illiquidity
An explore key may be abbreviated to a unique prefix of the environment name (D6 for
D6_suspension_illiquidity); the full name is the documented form.
"""

from __future__ import annotations

import argparse
import json
import math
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


def _resolve(sub, keys):
    if sub in keys:
        return sub
    hits = [k for k in keys if k.startswith(sub)]
    if len(hits) == 1:
        return hits[0]
    raise KeyError(f"{sub!r} matches {len(hits)} of {sorted(keys)}")


def compare(name, base=V1, new=V2):
    fn, _, sub = name.partition(":")
    a = json.loads((Path(base) / fn).read_text())
    b = json.loads((Path(new) / fn).read_text())
    if fn.startswith(("confirm", "explore")):
        a, b = a["rows"], b["rows"]
    if fn == "mech_capital.json":  # cells come back in pool order: key them by setting

        def keyed(r):
            return {
                f"{c['env']}|{c['capital']}|{c['integer']}|{c['fee_min']}": c for c in r["result"]["cells"]
            }

        a, b = keyed(a), keyed(b)
    if sub:
        sub = _resolve(sub, set(a) & set(b))
        a, b = a[sub], b[sub]
    elif fn.startswith("explore"):
        raise SystemExit("explore needs :ENV")
    acc = {"n": 0, "max": 0.0, "where": None, "values": None, "n_gt_1e9": 0, "examples": [], "structural": []}
    walk(a, b, fn + (":" + sub if sub else ""), acc)
    acc["structural"] = acc["structural"][:20]
    return acc


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="+", help="file[:ENV] under both result directories")
    ap.add_argument("--base", default=str(V1), help="earlier results (default: frozen v1)")
    ap.add_argument("--new", default=str(V2), help="rerun results (default: results_v2)")
    ap.add_argument("--out", default=str(V2 / "v2_compare.json"))
    args = ap.parse_args()
    out = {n: compare(n, args.base, args.new) for n in args.names}
    Path(args.out).write_text(dumps_strict(out))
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
