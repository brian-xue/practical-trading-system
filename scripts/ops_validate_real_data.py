"""Read-only check of real Tiingo data for the shadow portfolios (SPY, EFA, IEF, GLD).

    TIINGO_API_KEY=... uv run python scripts/ops_validate_real_data.py --out ~/pts-private/realdata-YYYYMMDD

Makes about 11 requests, writes the raw responses, a private JSON report and a reconstruction
ledger under --out (which must be outside the repository: Tiingo data is for personal use), and
a SUMMARY.md without prices that can be copied into the project documents. Exit 0 when every
check passes, 1 otherwise, 2 when it could not run (no key, no network).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from pts.ops.data import DataSourceError
from pts.ops.real_data import TiingoClient, validate
from pts.ops.runner import load_config

REPO = Path(__file__).resolve().parents[1]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--config", type=Path, default=REPO / "configs" / "ops" / "shadow_v1.yaml")
    ap.add_argument("--sessions", type=int, default=25)
    a = ap.parse_args()
    out = a.out.expanduser().resolve()
    if out == REPO or REPO in out.parents:
        print("--out must be outside the repository (real prices stay private)", file=sys.stderr)
        return 2
    token = os.environ.get("TIINGO_API_KEY", "")
    if not token:
        print("TIINGO_API_KEY is not set", file=sys.stderr)
        return 2
    try:
        rep = validate(TiingoClient(token), load_config(a.config), out, n_sessions=a.sessions)
    except DataSourceError as exc:
        print(f"could not reach Tiingo: {exc}", file=sys.stderr)
        return 2
    print((out / "SUMMARY.md").read_text())
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
