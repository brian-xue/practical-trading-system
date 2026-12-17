"""Forward evaluation registry (docs/prereg/FORWARD_EVALUATION.md).

The forward record (``pts.forward``) proves that a prediction existed before its outcome. This
module adds what makes a forward record count as confirmation:

* a **spec log** (``ledger/forward_specs.jsonl``, public): each strategy version is frozen once,
  with the SHA-256 of its specification file and an activation date strictly after the freeze;
* an **event log** (``ledger/forward_events.jsonl``, public): modifications, retirements,
  replacements, data corrections, operational failures and scheduled evaluations, append-only;
* **outcomes**: realised results for a decision date, written privately after that date with only
  their hash public, like the records themselves.

Both logs are append-only: nothing here edits or removes a line. A materially changed strategy is
a new version with its own activation date; its forward record starts empty.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from pts import forward

SPEC_LOG = Path("ledger/forward_specs.jsonl")
EVENT_LOG = Path("ledger/forward_events.jsonl")
OUTCOME_LOG = Path("ledger/forward_outcomes.jsonl")
EVENT_KINDS = (
    "scheduled_evaluation",
    "data_correction",
    "operational_failure",
    "retire",
    "replace",
    "note",
)


class SpecError(ValueError):
    """A forward record or event that no frozen, active spec version covers."""


def _read(log: Path) -> list[dict]:
    log = Path(log)
    if not log.exists():
        return []
    return [json.loads(x) for x in log.read_text().splitlines() if x.strip()]


def _append(log: Path, entry: dict) -> None:
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def _ny_day(t: datetime) -> pd.Timestamp:
    return pd.Timestamp(t).tz_convert("America/New_York").normalize().tz_localize(None)


def specs(log: Path = SPEC_LOG) -> list[dict]:
    return _read(log)


def events(log: Path = EVENT_LOG) -> list[dict]:
    return _read(log)


def freeze_spec(
    *,
    strategy_id: str,
    version: str,
    signal_id: str,
    spec_path: Path,
    activation_date: str | pd.Timestamp,
    supersedes: str | None = None,
    note: str = "",
    log: Path = SPEC_LOG,
    event_log: Path = EVENT_LOG,
    now: datetime | None = None,
) -> dict:
    """Freeze one strategy version. Its forward record may start on ``activation_date``, which
    must be on or after the forward start and strictly after the freeze day (New York time).
    ``spec_path`` is the pre-registration or spec file; its hash is recorded so any later edit of
    the file is visible. A second version of a strategy must name the version it supersedes,
    which is then marked replaced from the new activation date."""
    created = now or datetime.now(UTC)
    act = pd.Timestamp(activation_date).normalize()
    if act < forward.FORWARD_START:
        raise SpecError(f"activation before the forward start {forward.FORWARD_START.date()}")
    if act <= _ny_day(created):
        raise SpecError("activation must be after the day the spec is frozen")
    existing = [s for s in specs(log) if s["strategy_id"] == strategy_id]
    if any(s["version"] == version for s in existing):
        raise SpecError(f"{strategy_id} {version} is already frozen; a change needs a new version")
    if any(s["signal_id"] == signal_id for s in specs(log)):
        raise SpecError(f"signal_id {signal_id} already belongs to a frozen version")
    if existing and supersedes not in {s["version"] for s in existing}:
        raise SpecError(
            f"{strategy_id} has versions {[s['version'] for s in existing]}; name the one superseded"
        )
    if not existing and supersedes:
        raise SpecError("a first version supersedes nothing")
    entry = {
        "strategy_id": strategy_id,
        "version": version,
        "signal_id": signal_id,
        "spec_file": Path(spec_path).name,
        "spec_sha256": hashlib.sha256(Path(spec_path).read_bytes()).hexdigest(),
        "frozen_at": created.isoformat(timespec="seconds"),
        "activation_date": str(act.date()),
        "supersedes": supersedes,
        "note": note,
    }
    _append(log, entry)
    if supersedes:
        log_event(
            strategy_id=strategy_id,
            version=supersedes,
            kind="replace",
            event_date=act,
            note=f"replaced by {version}",
            log=event_log,
            spec_log=log,
            now=created,
        )
    return entry


def log_event(
    *,
    strategy_id: str,
    version: str,
    kind: str,
    event_date: str | pd.Timestamp,
    note: str,
    affects: list[str] | None = None,
    log: Path = EVENT_LOG,
    spec_log: Path = SPEC_LOG,
    now: datetime | None = None,
) -> dict:
    """Append one event. ``event_date`` is the date it takes effect (a retirement or replacement
    applies to decision dates on or after it). ``affects`` lists decision dates a data correction
    or operational failure touched. Retirements and replacements cannot be backdated."""
    if kind not in EVENT_KINDS:
        raise ValueError(f"unknown event kind {kind}; one of {EVENT_KINDS}")
    if not any(s["strategy_id"] == strategy_id and s["version"] == version for s in specs(spec_log)):
        raise SpecError(f"{strategy_id} {version} is not a frozen version")
    created = now or datetime.now(UTC)
    d = pd.Timestamp(event_date).normalize()
    if kind in ("retire", "replace") and d < _ny_day(created):
        raise SpecError("a retirement or replacement takes effect today or later, never in the past")
    entry = {
        "strategy_id": strategy_id,
        "version": version,
        "kind": kind,
        "event_date": str(d.date()),
        "created_at": created.isoformat(timespec="seconds"),
        "note": note,
        "affects": sorted(affects or []),
    }
    _append(log, entry)
    return entry


def active_spec(
    signal_id: str, decision_date: str | pd.Timestamp, spec_log: Path = SPEC_LOG, event_log: Path = EVENT_LOG
) -> dict:
    """The frozen version a forward record on ``decision_date`` belongs to, or SpecError."""
    d = pd.Timestamp(decision_date).normalize()
    match = [s for s in specs(spec_log) if s["signal_id"] == signal_id]
    if not match:
        raise SpecError(f"{signal_id} has no frozen spec; its records are not confirmation")
    s = match[0]
    if d < pd.Timestamp(s["activation_date"]):
        raise SpecError(f"{signal_id} activates {s['activation_date']}; {d.date()} is before it")
    for e in events(event_log):
        if (
            e["strategy_id"] == s["strategy_id"]
            and e["version"] == s["version"]
            and e["kind"] in ("retire", "replace")
            and d >= pd.Timestamp(e["event_date"])
        ):
            raise SpecError(f"{s['strategy_id']} {s['version']} was {e['kind']}d from {e['event_date']}")
    return s


def write_registered_record(
    *, signal_id: str, decision_date, spec_log: Path = SPEC_LOG, event_log: Path = EVENT_LOG, **kw
) -> dict:
    """``forward.write_record`` for a frozen, active version; the version is kept in the record."""
    s = active_spec(signal_id, decision_date, spec_log, event_log)
    extra = dict(kw.pop("extra", None) or {})
    extra["spec"] = {k: s[k] for k in ("strategy_id", "version", "spec_sha256")}
    return forward.write_record(signal_id=signal_id, decision_date=decision_date, extra=extra, **kw)


def write_outcome(
    *,
    signal_id: str,
    decision_date: str | pd.Timestamp,
    outcome_through: str | pd.Timestamp,
    values: dict,
    private_root: Path | None = None,
    public_log: Path = OUTCOME_LOG,
    now: datetime | None = None,
) -> dict:
    """The realised outcome of one forward record, written privately after the period it
    measures has ended, with its hash public. Write-once; a later correction is a new outcome
    file under ``corrections/`` plus a data_correction event, never an overwrite."""
    root = Path(private_root) if private_root else forward.private_dir()
    d = pd.Timestamp(decision_date).normalize()
    through = pd.Timestamp(outcome_through).normalize()
    if not (root / signal_id / f"{d.date()}.json").exists():
        raise SpecError(f"no forward record for {signal_id} {d.date()}")
    if through <= d:
        raise ValueError("an outcome measures a period after the decision date")
    created = now or datetime.now(UTC)
    if _ny_day(created) <= through:
        raise ValueError("an outcome is written after the period it measures has ended")
    rec = {
        "signal_id": signal_id,
        "decision_date": str(d.date()),
        "outcome_through": str(through.date()),
        "created_at": created.isoformat(timespec="seconds"),
        "values": json.loads(json.dumps(values, default=str)),
    }
    blob = json.dumps(rec, sort_keys=True, separators=(",", ":")).encode()
    target = root / "_outcomes" / signal_id / f"{d.date()}.json"
    if target.exists():
        target = root / "_outcomes" / signal_id / "corrections" / f"{d.date()}__{created:%Y%m%dT%H%M%S}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(blob)
    entry = {
        "signal_id": signal_id,
        "decision_date": rec["decision_date"],
        "file": target.relative_to(root).as_posix(),
        "created_at": rec["created_at"],
        "sha256": hashlib.sha256(blob).hexdigest(),
    }
    _append(public_log, entry)
    return entry


def audit(
    private_root: Path | None = None,
    record_log: Path = forward.PUBLIC_LOG,
    spec_log: Path = SPEC_LOG,
    event_log: Path = EVENT_LOG,
) -> dict:
    """Which logged forward records count as confirmation (a frozen version was active on the
    decision date and the record was hashed on or before it) and which do not, with reasons."""
    counts, problems = {}, []
    for e in _read(record_log):
        sig, day = e["signal_id"], e["decision_date"]
        try:
            s = active_spec(sig, day, spec_log, event_log)
            if pd.Timestamp(s["frozen_at"]) > pd.Timestamp(e["created_at"]):
                raise SpecError("record written before its spec was frozen")
            key = f"{s['strategy_id']}@{s['version']}"
            counts[key] = counts.get(key, 0) + 1
        except SpecError as exc:
            problems.append(f"{sig} {day}: {exc}")
    base = forward.verify(private_root, record_log)
    return {"confirmation_records": counts, "not_confirmation": problems, "hash_check": base}
