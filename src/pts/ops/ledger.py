"""Append-only, hash-chained record store with idempotent keys.

Every record is one JSON line::

    {"seq", "key", "kind", "provenance", "written_at", "payload", "payload_sha256",
     "prev_hash", "hash"}

- ``key`` is unique. Appending an existing key with the same payload returns the stored record
  (a rerun or duplicate schedule is a no-op); a different payload raises
  ``ImmutableRecordError``. Nothing is ever rewritten.
- ``hash`` = sha256 of the canonical JSON of the record without ``hash``; ``prev_hash`` is the
  previous record's hash. ``verify`` recomputes the chain, so an edited or deleted line is
  detected.
- ``provenance`` separates genuine forward observations (``forward``) from rehearsals
  (``rehearsal``) and retrospective reconstruction (``reconstruction``). A ledger holds one
  provenance only, fixed by its first record.
- A line cut off by a crash mid-write is moved to a ``.torn`` file on open and reported; the
  chain stays valid because the torn line was never part of it.
- ``RunLock`` is an exclusive non-blocking ``flock``: two scheduled runs never write at once.

Payloads must be deterministic functions of the inputs so a restart reproduces them exactly;
wall-clock times belong in ``written_at``, never in the payload.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

PROVENANCES = ("forward", "rehearsal", "reconstruction")
GENESIS = "0" * 64


class ImmutableRecordError(RuntimeError):
    """An attempt to write a different payload under an existing key."""


class LedgerCorruptError(RuntimeError):
    """The hash chain does not verify."""


class LockHeldError(RuntimeError):
    """Another run holds the lock."""


def canonical(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=True)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def record_hash(rec: dict) -> str:
    return sha256(canonical({k: v for k, v in rec.items() if k != "hash"}))


class Ledger:
    def __init__(self, path: Path, provenance: str, clock=None) -> None:
        if provenance not in PROVENANCES:
            raise ValueError(f"unknown provenance {provenance!r}")
        self.path = Path(path)
        self.provenance = provenance
        self._clock = clock or (lambda: datetime.now(UTC))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.recovered: list[str] = []
        self._records: list[dict] = []
        self._by_key: dict[str, dict] = {}
        self._load()

    # -- loading and recovery -------------------------------------------------------------
    def _load(self) -> None:
        if not self.path.exists():
            return
        raw = self.path.read_bytes()
        lines = raw.split(b"\n")
        good: list[bytes] = []
        tail = b""
        for i, line in enumerate(lines):
            if not line:
                continue
            try:
                json.loads(line)
            except json.JSONDecodeError:
                if i == len(lines) - 1 or all(not x for x in lines[i + 1 :]):
                    tail = line
                    break
                raise LedgerCorruptError(f"unreadable line {i + 1} in {self.path}") from None
            good.append(line)
        if tail:
            stamp = self._clock().strftime("%Y%m%dT%H%M%SZ")
            torn = self.path.with_name(f"{self.path.name}.torn.{stamp}")
            torn.write_bytes(tail)
            body = b"\n".join(good) + (b"\n" if good else b"")
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_bytes(body)
            os.replace(tmp, self.path)
            self.recovered.append(f"torn last line moved to {torn.name}")
        for line in good:
            rec = json.loads(line)
            self._records.append(rec)
            self._by_key[rec["key"]] = rec
        problems = self.verify()
        if problems:
            raise LedgerCorruptError("; ".join(problems))
        if self._records and self._records[0]["provenance"] != self.provenance:
            raise LedgerCorruptError(
                f"ledger provenance is {self._records[0]['provenance']!r}, opened as {self.provenance!r}"
            )

    # -- reading ---------------------------------------------------------------------------
    @property
    def records(self) -> list[dict]:
        return list(self._records)

    def get(self, key: str) -> dict | None:
        return self._by_key.get(key)

    def payload(self, key: str) -> dict | None:
        rec = self._by_key.get(key)
        return None if rec is None else rec["payload"]

    def of_kind(self, kind: str) -> list[dict]:
        return [r for r in self._records if r["kind"] == kind]

    @property
    def head(self) -> str:
        return self._records[-1]["hash"] if self._records else GENESIS

    def verify(self) -> list[str]:
        problems = []
        prev = GENESIS
        seen: set[str] = set()
        for i, rec in enumerate(self._records):
            if rec.get("seq") != i:
                problems.append(f"record {i}: seq {rec.get('seq')}")
            if rec.get("prev_hash") != prev:
                problems.append(f"record {i}: broken chain")
            if rec.get("payload_sha256") != sha256(canonical(rec.get("payload"))):
                problems.append(f"record {i}: payload hash mismatch")
            if rec.get("hash") != record_hash(rec):
                problems.append(f"record {i}: record hash mismatch")
            if rec.get("key") in seen:
                problems.append(f"record {i}: duplicate key {rec.get('key')}")
            seen.add(rec.get("key"))
            prev = rec.get("hash")
        return problems

    # -- writing ---------------------------------------------------------------------------
    def append(self, key: str, kind: str, payload: dict) -> tuple[dict, bool]:
        """Write ``payload`` under ``key``. Returns ``(record, created)``."""
        digest = sha256(canonical(payload))
        existing = self._by_key.get(key)
        if existing is not None:
            if existing["payload_sha256"] == digest:
                return existing, False
            raise ImmutableRecordError(
                f"record {key!r} already exists with a different payload; history is never rewritten"
            )
        rec = {
            "seq": len(self._records),
            "key": key,
            "kind": kind,
            "provenance": self.provenance,
            "written_at": self._clock().astimezone(UTC).isoformat(),
            "payload": payload,
            "payload_sha256": digest,
            "prev_hash": self.head,
        }
        rec["hash"] = record_hash(rec)
        line = canonical(rec) + "\n"
        with open(self.path, "a", encoding="ascii") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())
        self._records.append(rec)
        self._by_key[key] = rec
        return rec, True

    def append_event(self, kind: str, payload: dict) -> dict:
        """Non-unique events (attempts, alerts, recoveries) get a sequential key."""
        n = sum(1 for r in self._records if r["kind"] == kind)
        rec, _ = self.append(f"{kind}:{n:06d}", kind, payload)
        return rec


class RunLock:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @contextmanager
    def hold(self) -> Iterator[None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(self.path, "a+")
        try:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise LockHeldError(f"another run holds {self.path}") from None
            yield
        finally:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            finally:
                fh.close()
