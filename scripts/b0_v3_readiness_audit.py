"""B-0 Amendment 7: recompute the point-in-time window comparison and boilerplate diagnostics with
the final parser (v3), offline.

Usage:  python scripts/b0_v3_readiness_audit.py

Runs scripts/b0_text_audit.py --extend-to 150 --sizes 60,90,120,150 (the Amendment 4 check, first
run with parser v1) with two differences: section text comes from pts.text.sections as frozen for
Amendment 7 (v3), and no document is fetched: only the local SHA-256-verified store is read, and a
document missing from it counts as a fetch failure, so the document set cannot grow silently. The
report goes to reports/b0/v3_readiness/ (the v1 report text_audit__<snap>__n150.json is kept as a
historical record). No price or return is read.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import b0_text_audit as audit  # noqa: E402
import b0_text_feasibility as b0  # noqa: E402

from pts.text import sections  # noqa: E402


def _offline_fetch(client, store, row):
    raw = store.get(row.cik, row.accessionNumber, row.doc_ext)
    if raw is None:
        raise RuntimeError("not in the local store (offline run)")
    return raw, 0.0, "cached"


def main() -> int:
    assert sections.VERSION == "sections-v3", sections.VERSION
    sha = hashlib.sha256((ROOT / "src/pts/text/sections.py").read_bytes()).hexdigest()
    print(f"parser {sections.VERSION} sha256 {sha}", flush=True)
    b0.fetch = _offline_fetch
    out = ROOT / "reports" / "b0" / "v3_readiness"
    out.mkdir(parents=True, exist_ok=True)
    return audit.main(["--extend-to", "150", "--sizes", "60,90,120,150", "--report-dir", str(out)])


if __name__ == "__main__":
    raise SystemExit(main())
