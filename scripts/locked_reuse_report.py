"""Every access to the locked 2022-2026 period (plan rev 4, section 5.4).

Reads the ledger (and worker shards) and writes reports/locked/reuse.json with:

- per signal: every locked_validation look, every exploratory_reuse access and every
  diagnostic_reuse re-reading of a look that already happened, with the
  universe, whether the run counts as confirmatory, pre-registration hashes and reasons;
- per universe: how many ledger rows of any purpose (Stage 1 included) have seen its
  2022-2026 window, so a "confirmation" on an already-seen universe is visible.

Results are not copied into the report, so it can be shared with the discovery side.

    uv run python scripts/locked_reuse_report.py
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

from pts import ledger
from pts.locked import DIAGNOSTIC, DISCOVERY_END, PURPOSE, REUSE, universe_key

ROOT = Path(__file__).resolve().parents[1]


def build(paths: list[Path]) -> dict:
    files: list[Path] = []
    for p in paths:
        files += sorted(p.glob("*.jsonl")) if p.is_dir() else [p]
    signals: dict[str, list] = defaultdict(list)
    universes: dict[str, Counter] = defaultdict(Counter)
    for f in files:
        for r in ledger.read_trials(f):
            end = (r.get("window") or {}).get("end")
            if end and end > str(DISCOVERY_END.date()):
                universes[universe_key(r.get("config") or {})][r.get("purpose", "research")] += 1
            if r.get("purpose") not in (PURPOSE, REUSE, DIAGNOSTIC):
                continue
            lk = r.get("locked") or {}
            signals[lk.get("signal_id", "unknown")].append(
                {
                    "trial_id": r.get("trial_id"),
                    "run_id": r.get("run_id"),
                    "access": r.get("purpose"),
                    "role": r.get("role"),
                    "universe": lk.get("universe"),
                    "confirmatory": lk.get("confirmatory", r.get("purpose") == PURPOSE),
                    "prereg_sha256": lk.get("prereg_sha256"),
                    "reason": lk.get("reuse_reason") or lk.get("reason"),
                    "seen_in": lk.get("seen_in"),
                }
            )
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "signals": {
            s: {
                "locked_looks": sum(x["access"] == PURPOSE for x in v),
                "exploratory_accesses": sum(x["access"] == REUSE for x in v),
                "diagnostic_accesses": sum(x["access"] == DIAGNOSTIC for x in v),
                "confirmatory_runs": sum(bool(x["confirmatory"]) for x in v),
                "runs": v,
            }
            for s, v in sorted(signals.items())
        },
        "signals_with_reuse": sorted(
            s for s, v in signals.items() if sum(x["access"] == PURPOSE for x in v) > 1
        ),
        "universe_window_accesses": {u: dict(c) for u, c in sorted(universes.items())},
    }


def main(argv: list[str] | None = None) -> int:
    rep = build([ROOT / "ledger" / "trials.jsonl", ROOT / "ledger" / "shards"])
    out = ROOT / "reports" / "locked" / "reuse.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, indent=1) + "\n")
    print(f"{len(rep['signals'])} signals with locked-period access, reused: {rep['signals_with_reuse']}")
    for u, c in rep["universe_window_accesses"].items():
        print(f"  {u}: {sum(c.values())} runs saw 2022+ ({c})")
    print(f"wrote reports/locked/{out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
