"""Null-world diagnostic for the B-1 size check (synthetic only, reads no real data).

Usage: uv run python scripts/b1_null_diagnostic.py START N DRAWS  (one JSON line per seed)
Records Newey-West p at lags 3, 6 and 12, the IC autocorrelation, the bootstrap p, the
issuer-clustered t for B-1a, and the Driscoll-Kraay, bootstrap and issuer-clustered results for
B-1b. See reports/b1/synthetic/NULL_SIZE_CHECK.md.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import b1_run as R  # noqa: E402
import numpy as np  # noqa: E402

from pts.text import b1_eval as be  # noqa: E402
from pts.text import b1_pipeline as bp  # noqa: E402


def one(seed: int, draws: int) -> dict:
    panel, ev = R.synthetic_world(seed, 0.0, "zero")
    x = np.asarray(be.partial_ic(panel, "sim_rank", "label", R.SYN_PRICE, R.SYN_FUND).dropna(), float)
    a = {f"nw{lag}": be.nw_test(x, lag)["p"] for lag in (3, 6, 12)}
    a["boot"] = be.block_bootstrap_mean_p(x, 6, draws, seed)["p"]
    a["acf"] = [float(np.corrcoef(x[:-k], x[k:])[0, 1]) for k in (1, 2, 3, 6)]
    a["t_issuer"] = bp._issuer_cluster_ic_t(panel, "sim_rank", R.SYN_PRICE, R.SYN_FUND, 30)
    el = ev[ev["eligible"].fillna(False).astype(bool)]
    reg = be.b1b_regression(el, 4)
    b = {"dk": reg["p"], "boot": be.b1b_bootstrap(el, 6, draws, seed)["p"]}
    b.update({k: reg[k] for k in reg if k.startswith("t_")})
    return {"seed": seed, "a": a, "b": b}


if __name__ == "__main__":
    start, n, draws = (int(v) for v in sys.argv[1:4])
    for i in range(start, start + n):
        print(json.dumps(one(i, draws)), flush=True)
