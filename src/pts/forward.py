"""Forward record (plan rev 4, section 5.4): dated predictions from 2027 on.

Each record holds a signal's predictions and target weights for one decision date, the model
version and the snapshot it was built from. The full record goes to private storage (default
``data/forward_private/``, never committed; set ``PTS_FORWARD_DIR`` to keep it elsewhere,
e.g. a private bucket mount). Only its SHA-256 goes in the public repo, in
``ledger/forward_hashes.jsonl``, committed and pushed the same day: the public hash with its
commit time proves the prediction existed before the outcome, without publishing it.

No broker is involved: this records what a candidate would have done, nothing is traded.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

FORWARD_START = pd.Timestamp("2027-01-01")
PUBLIC_LOG = Path("ledger/forward_hashes.jsonl")


def private_dir() -> Path:
    return Path(os.environ.get("PTS_FORWARD_DIR", "data/forward_private"))


def _canonical(record: dict) -> bytes:
    return json.dumps(record, sort_keys=True, separators=(",", ":"), default=str).encode()


def _frame_rows(df: pd.DataFrame, cols: list[str]) -> list[dict]:
    missing = set(cols) - set(df.columns)
    if missing:
        raise ValueError(f"missing columns {sorted(missing)}")
    out = df[cols].sort_values(cols[0]).copy()
    if out[cols[0]].duplicated().any():
        raise ValueError(f"duplicate {cols[0]} in forward record")
    return [{k: (float(v) if k != cols[0] else str(v)) for k, v in r.items()} for r in out.to_dict("records")]


def write_record(
    *,
    signal_id: str,
    decision_date: str | pd.Timestamp,
    predictions: pd.DataFrame,
    weights: pd.DataFrame,
    model_version: str,
    snapshot_id: str,
    data_through: str | pd.Timestamp,
    private_root: Path | None = None,
    public_log: Path = PUBLIC_LOG,
    allow_before_start: bool = False,
    now: datetime | None = None,
    extra: dict | None = None,
) -> dict:
    """Write one record privately and append its hash publicly. ``predictions`` has
    symbol, score; ``weights`` has symbol, weight. ``data_through`` is the last session the
    model saw, which may not be after the decision date. ``extra`` holds any other values
    the signal's pre-registration asks the record to keep. Records are write-once."""
    d = pd.Timestamp(decision_date).normalize()
    through = pd.Timestamp(data_through).normalize()
    if d < FORWARD_START and not allow_before_start:
        raise ValueError(
            f"the forward record starts {FORWARD_START.date()}; earlier dates are locked validation"
        )
    if through > d:
        raise ValueError("data_through is after the decision date")
    created = now or datetime.now(UTC)
    if pd.Timestamp(created).tz_convert("America/New_York").normalize().tz_localize(None) > d:
        raise ValueError("a forward record is written on or before its decision date, never after")
    record = {
        "signal_id": signal_id,
        "decision_date": str(d.date()),
        "data_through": str(through.date()),
        "model_version": model_version,
        "snapshot_id": snapshot_id,
        "created_at": created.isoformat(timespec="seconds"),
        "predictions": _frame_rows(predictions, ["symbol", "score"]),
        "weights": _frame_rows(weights, ["symbol", "weight"]),
    }
    if extra:
        record["extra"] = json.loads(json.dumps(extra, default=str))
    blob = _canonical(record)
    digest = hashlib.sha256(blob).hexdigest()
    root = Path(private_root) if private_root else private_dir()
    target = root / signal_id / f"{record['decision_date']}.json"
    if target.exists():
        raise FileExistsError(f"forward record already written: {signal_id} {record['decision_date']}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(blob)
    entry = {
        "signal_id": signal_id,
        "decision_date": record["decision_date"],
        "created_at": record["created_at"],
        "model_version": model_version,
        "sha256": digest,
    }
    public_log = Path(public_log)
    public_log.parent.mkdir(parents=True, exist_ok=True)
    with public_log.open("a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


def verify(private_root: Path | None = None, public_log: Path = PUBLIC_LOG) -> dict:
    """Recompute every private record's hash and match it with the public log. Returns
    counts and the problems found (missing record, hash mismatch, record not logged)."""
    root = Path(private_root) if private_root else private_dir()
    logged = {}
    if Path(public_log).exists():
        for line in Path(public_log).read_text().splitlines():
            if line.strip():
                e = json.loads(line)
                logged[(e["signal_id"], e["decision_date"])] = e["sha256"]
    seen, problems = set(), []
    for p in sorted(root.glob("*/*.json")) if root.exists() else []:
        key = (p.parent.name, p.stem)
        seen.add(key)
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        if key not in logged:
            problems.append(f"not in public log: {key}")
        elif logged[key] != digest:
            problems.append(f"hash mismatch: {key}")
    problems += [f"private record missing: {k}" for k in sorted(set(logged) - seen)]
    return {"records": len(seen), "logged": len(logged), "problems": problems}
