"""Merge worker shards (ledger/shards/*.jsonl, or shards copied back from cloud jobs) into
ledger/trials.jsonl, numbering trials in the order they ran. Safe to run twice: trials
already in the ledger (same run_id) are skipped. Commit the ledger afterwards.

Usage:
  python scripts/merge_ledger.py                      # ledger/shards/*.jsonl
  python scripts/merge_ledger.py path/to/shards/*.jsonl
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pts.ledger import DEFAULT_LEDGER, SHARD_DIR, merge_shards


def main() -> int:
    paths = [Path(p) for p in sys.argv[1:]] or sorted(SHARD_DIR.glob("*.jsonl"))
    if not paths:
        print("no shard files found")
        return 0
    merged = merge_shards(paths, DEFAULT_LEDGER)
    for m in merged:
        print(f"{m['trial_id']}  <- {m['provisional_trial_id']}  ({m['experiment']})")
    print(f"merged {len(merged)} new trial(s) from {len(paths)} shard file(s) into {DEFAULT_LEDGER}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
