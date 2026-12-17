"""Write the period-access registry (which family has seen which years, and for what).

Reads the ledger (and worker shards) and writes reports/s2_review/period_registry.json.
No market data and no results are read; the registry lists trial ids, purposes,
specifications, snapshots and prior accesses only.

    uv run python scripts/period_registry.py
"""

from __future__ import annotations

import json
from pathlib import Path

from pts import period_registry as pr
from pts.locked import _rows

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    rows = _rows([ROOT / "ledger" / "trials.jsonl", ROOT / "ledger" / "shards"])
    reg = pr.build(rows)
    out = ROOT / "reports" / "s2_review" / "period_registry.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(reg, indent=1) + "\n")
    for line in pr.summary_lines(reg):
        print(line)
    print(f"{len(rows)} ledger rows; wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
