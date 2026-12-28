"""Phase 4 Experiment 2 closeout (v3, 2026-12-28): documentation checks, no new experiment.

Reproduces, on the frozen v2 cap paths, where each residual drawdown-cap breach came from: the
session on which the executed account first passed the limit, split into its overnight part
(open / previous close) and its intraday part (close / open). It also reports, from env2's
own construction, which return components are overnight and which intraday, for the V-shaped
episode environments. Nothing in docs/phase4/exp2/results/ or results/v2/ is rewritten.

Usage: uv run --frozen python scripts/p4e2_closeout.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import p4e2_common as C
import p4e2_confirm as K
import p4e2_v2 as V

from pts.portfolio.position import dynamic as D
from pts.portfolio.position import env2 as E
from pts.strict_json import dumps_strict

OUT = Path("docs/phase4/exp2/results/v3/breach_attribution.json")


def breaches(env_idx: int, name: str) -> list[dict]:
    arr, _ = E.generate(C.ENVS[name], K.SEED_CONFIRM + 1000 * env_idx, K.PATHS_AB)
    rows = []
    for lab, (a, m) in V.CAP_RULES.items():
        r = V.run_exec_cap(arr, D.ExecutedDrawdownCap(alpha=a, mult=m), C.sim_cfg(5.0))
        w = r.wealth
        dd = 1.0 - w / np.maximum.accumulate(w, axis=1)
        lim = 1.0 - a
        for p in np.flatnonzero(dd.max(1) > lim):
            k = int(np.flatnonzero(dd[p] > lim)[0])  # index in the wealth record
            t = k + C.START  # session in the market arrays
            o, c = arr.open[p, :, 0], arr.close[p, :, 0]
            rows.append(
                {
                    "rule": lab,
                    "env": name,
                    "path": int(p),
                    "session": t,
                    "max_dd": float(dd[p].max()),
                    "dd_before": float(dd[p, k - 1]),
                    "dd_after": float(dd[p, k]),
                    "overnight_return": float(o[t] / c[t - 1] - 1.0),
                    "intraday_return": float(c[t] / o[t] - 1.0),
                    "account_return": float(w[p, k] / w[p, k - 1] - 1.0),
                }
            )
    return rows


def main() -> None:
    rows = []
    for i, name in enumerate(K.AB_ENVS):
        rows += breaches(i, name)
        print(name, "done", flush=True)
    for r in rows:
        on, idr = abs(r["overnight_return"]), abs(r["intraday_return"])
        r["source"] = "intraday" if idr > 2 * on else ("overnight" if on > 2 * idr else "both")
    doc = {
        "protocol": "exp2-closeout-v3",
        "note": "residual breaches of the executed drawdown cap, k5 base cell, v1 confirmation paths",
        "env2_components": {
            "overnight": "share `overnight` (0.25) of the diffusion variance and drift, plus jumps J",
            "intraday": "the rest of the diffusion, the mean-reversion increments and the episode path E",
        },
        "breaches": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(dumps_strict(doc, indent=1))
    print("WROTE", OUT)


if __name__ == "__main__":
    main()
