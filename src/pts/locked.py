"""The locked 2022-2026 validation period (plan rev 4, section 5.4).

Stage 2 research (configs with ``stage: 2``) sees data up to the end of discovery only. Two
purposes may see the locked period, and the ledger keeps them apart:

``locked_validation``, a genuine confirmation run, which must:

1. name the signal (``locked.signal_id``) and a pre-written confirmation file
   (``locked.prereg_file``) committed before the run; its SHA-256 goes in the ledger, so the
   rules cannot change after the look;
2. make its first decision in the locked period (``data.first_decision`` on or after
   2022-01-01) and end by its last day;
3. be the first locked look for that signal. A second look needs ``locked.reuse_reason``;
   every look is counted (``reuse_count`` in the ledger) and reported, never hidden.

It is recorded ``confirmatory: true`` only if the same signal has not already been explored
on that universe's locked window (an ``exploratory_reuse`` access, below).

``exploratory_reuse``, exploratory research on a universe whose 2022-2026 window was already
seen before the window was locked (Stage 1 ran H-2, H-6, H-7 and H-8 through 2026). It must
name ``locked.signal_id``, a ``locked.reason`` and ``locked.seen_in``: ledger trial ids that
already saw that window on the same universe. The runner checks those rows, so an unseen
window cannot be opened this way. Every such access is logged with ``confirmatory: false``
and a running access number, and makes any later ``locked_validation`` of the same signal on
the same universe non-confirmatory.

``diagnostic_reuse``, a post-hoc check of a signal's own locked look (for example a data
alignment audit). It must name ``locked.signal_id``, a ``locked.reason`` and
``locked.diagnostic_of``: the ``locked_validation`` trial ids of that signal it re-examines. It
is always ``confirmatory: false``, is numbered per signal, never counts as a new look and never
retunes anything; it makes any later ``locked_validation`` of the signal non-confirmatory.

Locked validation runs are written under ``runs/locked/`` and summarised, with every
exploratory access, by ``scripts/locked_reuse_report.py``, so the person who reviews a locked
result can be kept away from the discovery work (Track G).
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
REUSE = "exploratory_reuse"
DIAGNOSTIC = "diagnostic_reuse"


def is_stage2(config: dict) -> bool:
    return int(config.get("stage", 1)) >= 2


def universe_key(config: dict) -> str:
    """The universe a run trades: its membership dataset, or its fixed asset list."""
    mu = config.get("membership_universe")
    if mu:
        return str(mu.get("dataset", "membership"))
    if config.get("universe"):
        return "fixed:" + ",".join(sorted(config["universe"]))
    return "unknown"


def _rows(paths: list[Path]) -> list[dict]:
    files: list[Path] = []
    for p in map(Path, paths):
        files += sorted(p.glob("*.jsonl")) if p.is_dir() else [p]
    rows: list[dict] = []
    for p in files:
        if Path(p).exists():
            rows += ledger.read_trials(Path(p))
    return rows


def _saw_locked_window(row: dict) -> bool:
    end = (row.get("window") or {}).get("end")
    return bool(end) and pd.Timestamp(end) > DISCOVERY_END


def window_accesses(universe: str, paths: list[Path]) -> list[dict]:
    """Every ledger row, any purpose or stage, that saw ``universe`` after the end of discovery."""
    out = []
    for r in _rows(paths):
        if universe_key(r.get("config") or {}) == universe and _saw_locked_window(r):
            lk = r.get("locked") or {}
            out.append(
                {
                    "trial_id": r.get("trial_id"),
                    "purpose": r.get("purpose"),
                    "signal_id": lk.get("signal_id"),
                    "confirmatory": lk.get("confirmatory"),
                }
            )
    return out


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
    a run that sees the locked period (None otherwise). ``data_end`` is the last session the
    run can see."""
    if not is_stage2(config):
        return None
    purpose = config.get("purpose")
    if purpose not in (PURPOSE, REUSE, DIAGNOSTIC):
        if data_end > DISCOVERY_END:
            raise ValueError(
                f"stage 2 research sees data to {data_end.date()}, past the end of discovery "
                f"({DISCOVERY_END.date()}); set data.end, or use purpose: {PURPOSE} (or {REUSE} "
                "for a window already seen)"
            )
        return None
    if data_end > LOCKED_END:
        raise ValueError(f"a run ends by {LOCKED_END.date()}; later data is the forward record")
    spec = config.get("locked") or {}
    sig = spec.get("signal_id")
    universe = universe_key(config)
    if purpose == REUSE:
        return _check_reuse(spec, sig, universe, ledger_paths)
    if purpose == DIAGNOSTIC:
        return _check_diagnostic(spec, sig, universe, ledger_paths)
    prereg = spec.get("prereg_file")
    if not sig or not prereg:
        raise ValueError("a locked run needs locked.signal_id and locked.prereg_file")
    path = Path(prereg) if Path(prereg).is_absolute() else Path(repo_root) / prereg
    if not path.exists():
        raise ValueError(f"pre-registration file not found: {prereg}")
    first = config["data"].get("first_decision")
    if not first or pd.Timestamp(first) < LOCKED_START:
        raise ValueError(f"a locked run needs data.first_decision on or after {LOCKED_START.date()}")
    looks = prior_looks(sig, ledger_paths)
    if looks and not spec.get("reuse_reason"):
        raise ValueError(
            f"signal {sig} already had {len(looks)} locked look(s); a further look needs "
            "locked.reuse_reason and is counted"
        )
    accesses = window_accesses(universe, ledger_paths)
    explored = [a for a in accesses if a["purpose"] in (REUSE, DIAGNOSTIC) and a["signal_id"] == sig]
    return {
        "access": PURPOSE,
        "signal_id": sig,
        "universe": universe,
        "prereg_file": str(prereg),
        "prereg_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "reuse_count": len(looks),
        "reuse_reason": spec.get("reuse_reason"),
        "confirmatory": not explored,
        "not_confirmatory_because": (
            f"signal explored on this window in {[a['trial_id'] for a in explored]}" if explored else None
        ),
        "universe_prior_accesses": len(accesses),
    }


def _check_reuse(spec: dict, sig: str | None, universe: str, ledger_paths: list[Path]) -> dict:
    seen_in = list(spec.get("seen_in") or [])
    if not sig or not spec.get("reason") or not seen_in:
        raise ValueError(f"{REUSE} needs locked.signal_id, locked.reason and locked.seen_in")
    rows = {r.get("trial_id"): r for r in _rows(ledger_paths)}
    for tid in seen_in:
        r = rows.get(tid)
        if r is None:
            raise ValueError(f"locked.seen_in: trial {tid} is not in the ledger")
        if universe_key(r.get("config") or {}) != universe or not _saw_locked_window(r):
            raise ValueError(
                f"trial {tid} did not see the locked window of {universe}; an unseen window is "
                f"opened only by a {PURPOSE} run"
            )
    accesses = window_accesses(universe, ledger_paths)
    return {
        "access": REUSE,
        "confirmatory": False,
        "signal_id": sig,
        "universe": universe,
        "seen_in": seen_in,
        "reason": spec["reason"],
        "access_number": len(accesses) + 1,
        "signal_prior_accesses": sum(a["signal_id"] == sig for a in accesses),
    }


def _check_diagnostic(spec: dict, sig: str | None, universe: str, ledger_paths: list[Path]) -> dict:
    of = list(spec.get("diagnostic_of") or [])
    if not sig or not spec.get("reason") or not of:
        raise ValueError(f"{DIAGNOSTIC} needs locked.signal_id, locked.reason and locked.diagnostic_of")
    looks = {r.get("trial_id"): r for r in prior_looks(sig, ledger_paths)}
    for tid in of:
        if tid not in looks:
            raise ValueError(
                f"locked.diagnostic_of: {tid} is not a {PURPOSE} trial of {sig}; a diagnostic only "
                "re-examines a look that already happened"
            )
    done = [
        r
        for r in _rows(ledger_paths)
        if r.get("purpose") == DIAGNOSTIC and (r.get("locked") or {}).get("signal_id") == sig
    ]
    return {
        "access": DIAGNOSTIC,
        "confirmatory": False,
        "signal_id": sig,
        "universe": universe,
        "diagnostic_of": of,
        "reason": spec["reason"],
        "diagnostic_number": len(done) + 1,
        "universe_prior_accesses": len(window_accesses(universe, ledger_paths)),
    }
