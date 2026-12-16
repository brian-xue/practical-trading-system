"""The locked 2022-2026 validation period (plan rev 4, section 5.4).

Stage 2 research (configs with ``stage: 2``) sees data up to the end of discovery only.
The locked period is opened by a run with ``purpose: locked_validation``, which must:

1. name the signal (``locked.signal_id``) and a pre-written confirmation file
   (``locked.prereg_file``) committed before the run; its SHA-256 goes in the ledger, so the
   rules cannot change after the look;
2. make its first decision in the locked period (``data.first_decision`` on or after
   2022-01-01) and end by its last day;
3. be the first locked look for that signal. A second look needs ``locked.reuse_reason``;
   every look is counted (``reuse_count`` in the ledger) and reported, never hidden.

Locked runs are written under ``runs/locked/`` and summarised by
``scripts/locked_reuse_report.py``, so the person who reviews a locked result can be kept
away from the discovery work (Track G), and the discovery side can be kept away from it.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

from pts import ledger

DISCOVERY_END = pd.Timestamp("2021-12-31")
LOCKED_START = pd.Timestamp("2022-01-01")
LOCKED_END = pd.Timestamp("2026-12-31")
PURPOSE = "locked_validation"


def is_stage2(config: dict) -> bool:
    return int(config.get("stage", 1)) >= 2


def prior_looks(signal_id: str, paths: list[Path]) -> list[dict]:
    files: list[Path] = []
    for p in map(Path, paths):
        files += sorted(p.glob("*.jsonl")) if p.is_dir() else [p]
    rows = []
    for p in files:
        if Path(p).exists():
            rows += [
                r
                for r in ledger.read_trials(Path(p))
                if r.get("purpose") == PURPOSE and (r.get("locked") or {}).get("signal_id") == signal_id
            ]
    return rows


def check(config: dict, data_end: pd.Timestamp, ledger_paths: list[Path], repo_root: Path) -> dict | None:
    """Raise if the config would see data it may not; return the ledger's ``locked`` block for
    a locked run (None otherwise). ``data_end`` is the last session the run can see."""
    if not is_stage2(config):
        return None
    if config.get("purpose") != PURPOSE:
        if data_end > DISCOVERY_END:
            raise ValueError(
                f"stage 2 research sees data to {data_end.date()}, past the end of discovery "
                f"({DISCOVERY_END.date()}); set data.end, or use purpose: {PURPOSE}"
            )
        return None
    spec = config.get("locked") or {}
    sig, prereg = spec.get("signal_id"), spec.get("prereg_file")
    if not sig or not prereg:
        raise ValueError("a locked run needs locked.signal_id and locked.prereg_file")
    path = Path(prereg) if Path(prereg).is_absolute() else Path(repo_root) / prereg
    if not path.exists():
        raise ValueError(f"pre-registration file not found: {prereg}")
    first = config["data"].get("first_decision")
    if not first or pd.Timestamp(first) < LOCKED_START:
        raise ValueError(f"a locked run needs data.first_decision on or after {LOCKED_START.date()}")
    if data_end > LOCKED_END:
        raise ValueError(f"a locked run ends by {LOCKED_END.date()}; later data is the forward record")
    looks = prior_looks(sig, ledger_paths)
    if looks and not spec.get("reuse_reason"):
        raise ValueError(
            f"signal {sig} already had {len(looks)} locked look(s); a further look needs "
            "locked.reuse_reason and is counted"
        )
    return {
        "signal_id": sig,
        "prereg_file": str(prereg),
        "prereg_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "reuse_count": len(looks),
        "reuse_reason": spec.get("reuse_reason"),
    }
