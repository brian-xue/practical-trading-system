"""Execution safeguards shared by pre-registered experiment scripts.

The C-1 script (scripts/c1_primary.py) carries its own frozen copy of these checks; it is not
changed. Later experiments (B-1a, B-1b) import them from here so each check exists once:

- a real run refuses unless the pre-registration says FROZEN, its SHA-256 matches the one given
  on the command line, and the config hash written in it matches the config;
- snapshot references must be exact ids, never a mutable ``latest`` alias, and a loaded
  manifest must hash to its own id;
- one predictive look per pre-registration: a completed attempt blocks any further run, and an
  unfinished attempt (which may have read outcomes) is repeated only when named explicitly;
- a result file is never overwritten.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pandas as pd


class Refused(SystemExit):
    """A real run was refused before any outcome was read."""


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def config_sha256(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, default=str).encode()).hexdigest()


def is_mutable_ref(ref) -> bool:
    return str(ref).strip().startswith("latest")


def mutable_refs(snapshots: dict) -> dict:
    return {k: v for k, v in (snapshots or {}).items() if is_mutable_ref(v)}


def snapshot_identity(manifest: dict) -> dict:
    """Snapshot id and per-dataset content hashes; ``id_matches_content`` is False if the data
    no longer hash to the id (pts.data.store.write_snapshot builds the id from those hashes)."""
    hashes = {n: i["content_sha256"] for n, i in sorted(manifest["datasets"].items())}
    combined = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:12]
    sid = str(manifest["snapshot_id"])
    return {"snapshot_id": sid, "dataset_sha256": hashes, "id_matches_content": sid.endswith("-" + combined)}


def prereg_status(text: str) -> str:
    return next((ln for ln in text.splitlines() if ln.startswith("Status:")), "").strip()


def is_frozen(text: str) -> bool:
    status = prereg_status(text).upper()
    return "FROZEN" in status and "NOT FROZEN" not in status and "DRAFT" not in status


def check_prereg_frozen(prereg: Path, given_sha: str | None, cfg: dict) -> str:
    """Refuse unless ``prereg`` is frozen, ``given_sha`` is its SHA-256 and the config hash
    written in it (``config sha256: <hex>``) is the hash of ``cfg``."""
    text = Path(prereg).read_text()
    if not is_frozen(text):
        raise Refused(f"refused: {Path(prereg).name} is not frozen ({prereg_status(text)[:80]})")
    sha = file_sha256(prereg)
    if given_sha != sha:
        raise Refused(f"refused: the SHA-256 given does not match {Path(prereg).name}")
    m = re.search(r"config sha256:\s*`?([0-9a-f]{64})", text)
    if not m or m.group(1) != config_sha256(cfg):
        raise Refused("refused: the config hash written in the pre-registration does not match the config")
    return sha


def check_forbidden_args(args: dict, forbidden: tuple[str, ...]) -> None:
    """Real mode takes its scientific parameters from the frozen config only."""
    given = [k for k in forbidden if args.get(k) is not None]
    if given:
        raise Refused(
            "refused: real mode takes every scientific parameter from the frozen config; "
            f"remove {', '.join('--' + g.replace('_', '-') for g in given)}"
        )


def check_prior_attempts(trials: list[dict], attempt: dict, outcome_tag: str, repeat_of: str | None) -> None:
    """One predictive look per pre-registration (the C-1 rule, generalised)."""
    attempts = [t for t in trials if all(t.get(k) == v for k, v in attempt.items())]
    outcome = {t.get("attempt"): t.get("status") for t in trials if t.get("hypothesis") == outcome_tag}
    done = [t["trial_id"] for t in attempts if outcome.get(t["trial_id"]) == "completed"]
    name = attempt.get("hypothesis", "experiment")
    if done:
        raise Refused(
            f"refused: {name} already completed ({done[0]}); a further look needs a new pre-registration"
        )
    unfinished = [t["trial_id"] for t in attempts if outcome.get(t["trial_id"]) != "completed"]
    if repeat_of is None and unfinished:
        raise Refused(
            f"refused: earlier attempt {unfinished[-1]} did not complete and may have read outcomes; "
            f"to run again pass --repeat-after-failed-attempt {unfinished[-1]} (recorded in the ledger)"
        )
    if repeat_of is not None and repeat_of not in unfinished:
        raise Refused(f"refused: {repeat_of} is not an unfinished {name} attempt in the ledger")


def check_no_overwrite(path: Path) -> None:
    if Path(path).exists():
        raise Refused(f"refused: {Path(path).name} already exists; a result is never overwritten")


def frame_sha256(frame: pd.DataFrame, cols: list[str]) -> str:
    """Order-free hash of selected columns: two sets with equal counts but different rows differ."""
    rows = sorted(json.dumps([str(v) for v in r]) for r in frame[cols].itertuples(index=False, name=None))
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def guard_end(index: pd.Index, end: pd.Timestamp, what: str) -> None:
    """Nothing after the end of the discovery window may reach a run."""
    if len(index) and pd.Timestamp(index.max()) > pd.Timestamp(end):
        raise RuntimeError(
            f"{what} reach {pd.Timestamp(index.max()).date()}: "
            f"data after {pd.Timestamp(end).date()} are locked"
        )
