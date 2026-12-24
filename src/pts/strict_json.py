"""Strict JSON for machine-readable research outputs (added 2026-12-24, Phase 4).

Python's ``json`` writes ``NaN``, ``Infinity`` and ``-Infinity`` by default. Those tokens are not
JSON (RFC 8259) and break strict parsers (JavaScript ``JSON.parse``, ``jq``, most other
languages). Phase 4 outputs therefore go through ``to_strict``: non-finite floats become
``null`` (an unavailable diagnostic), numpy scalars and arrays become plain Python values, and
the result is serialised with ``allow_nan=False`` so that a missed case fails loudly instead of
writing an invalid file.

``validate_file`` / ``find_non_strict`` check existing files (used by the tests and by
``scripts/check_strict_json.py``).
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np


def to_strict(x: Any) -> Any:
    """A copy of ``x`` that ``json.dumps(..., allow_nan=False)`` accepts."""
    if isinstance(x, Mapping):
        return {str(k): to_strict(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [to_strict(v) for v in x]
    if isinstance(x, np.ndarray):
        return [to_strict(v) for v in x.tolist()]
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        f = float(x)
        return f if math.isfinite(f) else None
    if x is None or isinstance(x, str):
        return x
    raise TypeError(f"cannot serialise {type(x).__name__} as strict JSON")


def dumps_strict(x: Any, **kw) -> str:
    return json.dumps(to_strict(x), allow_nan=False, **kw)


def _reject(token: str) -> None:
    raise ValueError(f"non-strict JSON constant {token}")


def loads_strict(text: str) -> Any:
    """Parse, refusing NaN / Infinity / -Infinity."""
    return json.loads(text, parse_constant=_reject)


def validate_file(path: str | Path) -> None:
    loads_strict(Path(path).read_text())


def find_non_strict(root: str | Path, pattern: str = "*.json") -> list[str]:
    """Files under ``root`` that are not strict JSON (sorted, relative to ``root``)."""
    root = Path(root)
    bad = []
    for p in sorted(root.rglob(pattern)):
        try:
            validate_file(p)
        except ValueError:
            bad.append(str(p.relative_to(root)))
    return bad
