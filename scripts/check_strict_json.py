"""List JSON files that are not strict JSON (contain NaN / Infinity tokens).

    uv run --frozen python scripts/check_strict_json.py [root ...]   # default: docs

Exit status 1 if any file under a root that must be strict (docs/phase4) fails.
Phase 3 outputs are reported but not rewritten here: they are frozen research records.
"""

from __future__ import annotations

import sys
from pathlib import Path

from pts.strict_json import find_non_strict

ROOT = Path(__file__).resolve().parents[1]
MUST_BE_STRICT = ("docs/phase4",)


def main() -> int:
    roots = sys.argv[1:] or ["docs"]
    fail = False
    for r in roots:
        bad = find_non_strict(ROOT / r)
        for b in bad:
            print(f"non-strict: {r}/{b}")
        if any((Path(r) / b).as_posix().startswith(m) for b in bad for m in MUST_BE_STRICT):
            fail = True
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
