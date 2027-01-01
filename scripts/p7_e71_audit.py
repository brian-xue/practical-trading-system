"""Reproduce the Phase 7 methodology-audit tables (synthetic, offline, no market data).

python scripts/p7_e71_audit.py --out docs/phase7/results/e71_audit_sims.json
python scripts/p7_e71_audit.py --quick        # smaller gate runs, prints only
"""

from __future__ import annotations

import argparse
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from pts.research.options_info import audit_sims as a


def clean(x):
    """NaN and infinity are not valid JSON."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, float):
        return round(x, 6) if math.isfinite(x) else (None if math.isnan(x) else "inf")
    return x


def gate_table(reps: int) -> dict:
    jobs = [(n, e) for e in (False, True) for n in a.GATE_CELLS]
    with ProcessPoolExecutor(max_workers=4) as ex:
        vals = list(ex.map(a.gate_cell, *zip(*jobs, strict=True), [reps] * len(jobs)))
    out: dict = {"doc12_benchmarks": {}, "extended_benchmarks": {}}
    for (n, e), v in zip(jobs, vals, strict=True):
        out["extended_benchmarks" if e else "doc12_benchmarks"][n] = v
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args()
    reps = 400 if args.quick else 4_000
    t0 = time.time()
    res = {
        "about": "Synthetic. Every parameter is an assumption; see audit_sims.py for each one.",
        "gate_reps": reps,
        "s01_parity_circularity": a.parity_circularity(),
        "s02_american_effects": a.american_effects(),
        "s03_shape_bias": a.shape_bias(),
        "s03_shape_score_cost": [a.shape_score_cost(ratio=r) for r in (0.90, 0.95, 1.10)],
        "s04_noise_and_exclusions": a.noise_and_exclusions(),
        "s05_term_structure_bias": a.term_structure_bias(),
        "s06_second_event_bias": a.second_event_bias(),
        "s06b_combined_error": a.combined_error(),
        "s07_clock_errors": a.clock_errors(),
        "s08_contamination": a.contamination(),
        "s09_stage1_gate": a.stage1_gate(),
        "s09_proposed_gate": a.proposed_gate(),
        "s09_card_gate": a.card_gate(),
        "s10_calibration_vs_skill": gate_table(reps),
        "s11_implied_move_meaning": a.implied_move_meaning(),
        "s12_sizing_value": {
            f"implied noise {n}, event drift {d}": a.sizing_value(imp_noise=n, drift=d)
            for n, d in ((0.20, 0.35), (0.35, 0.35), (0.20, 0.15), (0.35, 0.15))
        },
        "s13_crash_probability_power": a.crash_probability_power(),
    }
    text = json.dumps(clean(res), indent=1)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n")
    else:
        print(text)
    print(f"done in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
