"""Phase 4 Experiment 4, v2.2: standard errors of the H6 rebalancing attribution, two ways.

Run from the repository root (writes docs/phase4/exp4/results_v2/se_check_h6.json, a new file;
corrections_rebal.json is not touched):

    uv run python scripts/p4e4_se_check.py

Reruns the same five H6a / H6b arms on the same frozen seeds and path counts as
``p4e4_corrections_v2.py rebal`` and reports, for every paired log difference, the mean and
two standard errors:

  * ``se_chunk``: SD of the 1,000-path chunk means (ddof 1) / sqrt(chunks). This is the method in
    corrections_rebal.json; with 4,000 paths it rests on 4 chunks (3 degrees of freedom), so the
    SE itself is noisy (its relative SD is about 40%).
  * ``se_path``: SD of the per-path differences (ddof 1) / sqrt(paths), the method used by the
    frozen confirmation (``exp4.paired``).

Both estimate the same quantity on independent paths; the path SE is the more precise.
"""

from __future__ import annotations

import json
import os
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p4e4_corrections_v2 as C

OUT = Path(os.environ.get("P4E4_RESULTS", "docs/phase4/exp4/results_v2"))
PAIRS = (
    ("no_sale_prop", "monthly_prop"),
    ("no_sale_waterfill", "no_sale_prop"),
    ("band5_prop", "monthly_prop"),
    ("band5_waterfill", "band5_prop"),
    ("no_sale_waterfill", "monthly_prop"),
    ("band5_waterfill", "monthly_prop"),
)


def main() -> None:
    out = {
        "method": "se_chunk: SD of the 1,000-path chunk means (ddof 1) / sqrt(chunks), as in "
        "corrections_rebal.json (4 chunks, 3 degrees of freedom). se_path: SD of the per-path "
        "differences (ddof 1) / sqrt(paths), as in the frozen confirmation (exp4.paired). Same seeds "
        "and paths as p4e4_corrections_v2.py rebal; d_log_x100 is the mean paired log difference x 100."
    }
    idx = {n: i for i, (n, _, _) in enumerate(C.ARMS)}
    with Pool(C.WORKERS) as pool:
        for hid in ("H6a", "H6b"):
            a = np.stack(pool.map(C._rebal, [(hid, k) for k in C._chunks(hid)]))
            lw = np.log(a[:, :, 0])  # (chunks, arms, paths)
            cell = {"paths": int(lw.shape[0] * lw.shape[2]), "chunks": int(lw.shape[0])}
            for p, q in PAIRS:
                v = 100 * (lw[:, idx[p]] - lw[:, idx[q]])
                flat = v.ravel()
                cell[f"{p}_vs_{q}"] = {
                    "d_log_x100": float(flat.mean()),
                    "se_chunk": C._se(v),
                    "se_path": float(flat.std(ddof=1) / np.sqrt(flat.size)),
                }
            out[hid] = cell
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "se_check_h6.json").write_text(json.dumps(C._r(out), indent=1))
    print(json.dumps(C._r(out), indent=1))


if __name__ == "__main__":
    main()
