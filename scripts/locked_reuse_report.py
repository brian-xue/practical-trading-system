"""Every look at the locked 2022-2026 period, per signal (plan rev 4, section 5.4).

Reads the ledger (and worker shards) and writes reports/locked/reuse.json: per signal, the
number of locked looks, their dates, pre-registration hashes and reuse reasons. Results are
not copied into the report, so it can be shared with the discovery side.

    uv run python scripts/locked_reuse_report.py
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from pts import ledger
from pts.locked import PURPOSE

ROOT = Path(__file__).resolve().parents[1]


def build(paths: list[Path]) -> dict:
    files: list[Path] = []
    for p in paths:
        files += sorted(p.glob("*.jsonl")) if p.is_dir() else [p]
    looks = defaultdict(list)
    for f in files:
        for r in ledger.read_trials(f):
            if r.get("purpose") != PURPOSE:
                continue
            lk = r.get("locked") or {}
            looks[lk.get("signal_id", "unknown")].append(
                {
                    "trial_id": r.get("trial_id"),
                    "run_id": r.get("run_id"),
                    "prereg_sha256": lk.get("prereg_sha256"),
                    "reuse_reason": lk.get("reuse_reason"),
                }
            )
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "signals": {s: {"looks": len(v), "runs": v} for s, v in sorted(looks.items())},
        "signals_with_reuse": sorted(s for s, v in looks.items() if len(v) > 1),
    }


def main(argv: list[str] | None = None) -> int:
    rep = build([ROOT / "ledger" / "trials.jsonl", ROOT / "ledger" / "shards"])
    out = ROOT / "reports" / "locked" / "reuse.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=1) + "\n")
    print(f"{len(rep['signals'])} signals with locked looks, reused: {rep['signals_with_reuse']}")
    print(f"wrote reports/locked/{out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
