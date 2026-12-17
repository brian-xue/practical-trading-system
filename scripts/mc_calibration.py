"""Run the synthetic calibration suite for selection corrections (Stage 2 methods work).

Synthetic data only: nothing here reads market data or writes to ledger/trials.jsonl.

    uv run python scripts/mc_calibration.py [configs/methods/mc_calibration_v1.yaml] [--reps N]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pts.methods.selection_mc import Suite, run_scenario, summarize  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default=str(ROOT / "configs/methods/mc_calibration_v1.yaml"))
    ap.add_argument("--reps", type=int, default=None, help="override reps (for a quick check)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)

    cfg = yaml.safe_load(Path(a.config).read_text())
    if a.reps:
        cfg["base"]["reps"] = a.reps
        for sc in cfg["scenarios"]:
            sc.pop("reps", None)
    digest = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]
    scenarios = Suite(base=cfg["base"], scenarios=cfg["scenarios"]).build()

    t0 = time.time()
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        results = list(ex.map(run_scenario, scenarios))
    for r in results:
        print(f"  {r['scenario']['name']:<18} selected-null share {r['selected_null_share']:.2f}")

    report = {
        "name": cfg["name"],
        "config_hash": digest,
        "synthetic": True,
        "ledger": "not logged: synthetic methodology experiment",
        "seconds": round(time.time() - t0, 1),
        "scenarios": results,
        "summary": summarize(results),
    }
    out = Path(a.out) if a.out else ROOT / "reports/methods" / f"{cfg['name']}__{digest}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, default=float))
    print(json.dumps(report["summary"], indent=1))
    print(f"wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
