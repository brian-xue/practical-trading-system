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
- Every append also appends ``{"seq", "hash"}`` to an anchor file beside the ledger
  (``<ledger>.anchors``), written after the record is on disk. On open, every anchor must name
  a record that is still in the ledger with the same hash. A ledger cut back to fewer records
  (truncation), replaced by an older copy (rollback) or by a different history (divergence)
  fails to open, so no later run can re-decide a session whose decision was already recorded.
  A non-empty ledger with no anchor file also fails closed; ``adopt_anchors`` rebuilds the
  file only after a restore has checked the ledger against an independent backup.
- The last line of the file needs no newline: a complete, chain-valid record without one is
  kept and the newline added before the next append, so a record is never glued to the next.
  A final line that does not parse and has no newline is a torn write from a crash: it is moved
  to a ``.torn`` file and reported, unless an anchor shows that record was once complete, which
  is corruption, not a torn write.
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
    def __init__(self, path: Path, provenance: str, clock=None, read_only: bool = False) -> None:
        """``read_only`` checks the ledger exactly as a run would but writes nothing: a torn last
        line, a missing final newline or a cut anchor line is listed in ``pending`` (what the next
        run will repair) instead of being repaired, and ``append`` is refused."""
        if provenance not in PROVENANCES:
            raise ValueError(f"unknown provenance {provenance!r}")
        self.path = Path(path)
        self.provenance = provenance
        self.read_only = read_only
        self._clock = clock or (lambda: datetime.now(UTC))
        if not read_only:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.recovered: list[str] = []
        self.pending: list[str] = []
        self._records: list[dict] = []
        self._by_key: dict[str, dict] = {}
        self._load()

    # -- loading and recovery -------------------------------------------------------------
    @property
    def anchor_path(self) -> Path:
        return self.path.with_name(self.path.name + ".anchors")

    def _load(self) -> None:
        if not self.path.exists():
            if self.anchor_path.exists() and read_anchors(self.anchor_path):
                raise LedgerCorruptError(
                    f"{self.path.name} is missing but its anchor file names recorded history"
                )
            return
        raw = self.path.read_bytes()
        terminated = raw.endswith(b"\n") or not raw
        lines = raw.split(b"\n")
        if terminated and lines and lines[-1] == b"":
            lines = lines[:-1]
        good: list[bytes] = []
        tail = b""
        for i, line in enumerate(lines):
            last = i == len(lines) - 1
            if not line.strip():
                if last and not terminated:
                    continue
                raise LedgerCorruptError(f"empty line {i + 1} in {self.path}")
            try:
                json.loads(line)
            except json.JSONDecodeError:
                if last and not terminated:
                    tail = line  # cut off mid-write: never complete, so never part of the chain
                    break
                raise LedgerCorruptError(f"unreadable line {i + 1} in {self.path}") from None
            good.append(line)
        for line in good:
            rec = json.loads(line)
            self._records.append(rec)
            self._by_key[rec["key"]] = rec
        problems = self.verify()
        if problems:
            raise LedgerCorruptError("; ".join(problems))
        anchors = read_anchors(self.anchor_path) if self.anchor_path.exists() else None
        if anchors is None and self._records:
            raise LedgerCorruptError(
                f"{self.path.name} has {len(self._records)} records but no anchor file; "
                "restore it with ops_shadow_restore.sh, which checks it against the backup"
            )
        problems = self.check_anchors(anchors or [])
        if problems:
            raise LedgerCorruptError("; ".join(problems))
        if self.read_only:
            if tail:
                self.pending.append(
                    f"incomplete last record ({len(tail)} bytes, no newline) is not part of the "
                    "chain; the next run moves it to a .torn file"
                )
            elif not terminated:
                self.pending.append("the last complete record has no newline; the next run adds it")
            if self.anchor_path.exists() and _anchor_tail_needs_repair(self.anchor_path):
                self.pending.append(
                    "the anchor file ends in a cut or unterminated line; the next run repairs it"
                )
        elif tail:
            stamp = self._clock().strftime("%Y%m%dT%H%M%SZ")
            torn = self.path.with_name(f"{self.path.name}.torn.{stamp}")
            torn.write_bytes(tail)
            body = b"\n".join(good) + (b"\n" if good else b"")
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_bytes(body)
            _fsync_file(tmp)
            os.replace(tmp, self.path)
            self.recovered.append(f"torn last line moved to {torn.name}")
        elif not terminated:
            with open(self.path, "ab") as fh:
                fh.write(b"\n")
                fh.flush()
                os.fsync(fh.fileno())
            self.recovered.append("newline added after the last complete record")
        if self.anchor_path.exists() and not self.read_only:
            note = _repair_anchor_tail(self.anchor_path)
            if note:
                self.recovered.append(note)
        if self._records and self._records[0]["provenance"] != self.provenance:
            raise LedgerCorruptError(
                f"ledger provenance is {self._records[0]['provenance']!r}, opened as {self.provenance!r}"
            )

    def check_anchors(self, anchors: list[dict]) -> list[str]:
        """Every anchor must name a record still present with the same hash."""
        problems = []
        n = len(self._records)
        for a in anchors:
            seq, h = int(a["seq"]), a["hash"]
            if seq >= n:
                problems.append(
                    f"anchor seq {seq} (hash {h[:12]}) is beyond the ledger's {n} records: "
                    "the ledger was truncated or rolled back"
                )
                break
            if self._records[seq]["hash"] != h:
                problems.append(
                    f"anchor seq {seq}: ledger hash {self._records[seq]['hash'][:12]} != anchored "
                    f"{h[:12]}: the ledger holds a different history"
                )
                break
        return problems

    def holds(self, seq: int, h: str) -> bool:
        return 0 <= seq < len(self._records) and self._records[seq]["hash"] == h

    def adopt_anchors(self) -> None:
        """Rewrite the anchor file from the ledger itself. Only after an independent check."""
        if self.read_only:
            raise LedgerCorruptError("ledger opened read-only; nothing is written")
        tmp = self.anchor_path.with_name(self.anchor_path.name + ".tmp")
        tmp.write_text("".join(canonical({"seq": r["seq"], "hash": r["hash"]}) + "\n" for r in self._records))
        _fsync_file(tmp)
        os.replace(tmp, self.anchor_path)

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
        if self.read_only:
            raise LedgerCorruptError("ledger opened read-only; nothing is written")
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
        with open(self.path, "ab") as fh:
            if fh.tell() > 0 and not _ends_with_newline(self.path):
                fh.write(b"\n")  # never glue a record onto a line without its newline
            fh.write(line.encode("ascii"))
            fh.flush()
            os.fsync(fh.fileno())
        with open(self.anchor_path, "ab") as fh:
            if fh.tell() > 0 and not _ends_with_newline(self.anchor_path):
                fh.write(b"\n")
            fh.write((canonical({"seq": rec["seq"], "hash": rec["hash"]}) + "\n").encode("ascii"))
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


def _ends_with_newline(path: Path) -> bool:
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        if fh.tell() == 0:
            return True
        fh.seek(-1, os.SEEK_END)
        return fh.read(1) == b"\n"


def _fsync_file(path: Path) -> None:
    with open(path, "rb") as fh:
        os.fsync(fh.fileno())


def _anchor_tail_needs_repair(path: Path) -> bool:
    data = Path(path).read_bytes()
    return bool(data) and not data.endswith(b"\n")


def _repair_anchor_tail(path: Path) -> str | None:
    """After a crash the anchor file may end in a cut line or lack its last newline. Drop the cut
    line (its record is still in the checked chain) or add the newline, so the next append starts
    on a fresh line. Returns a note when something changed."""
    data = Path(path).read_bytes()
    if not data or data.endswith(b"\n"):
        return None
    head, _, last = data.rpartition(b"\n")
    try:
        a = json.loads(last)
        ok = isinstance(a.get("seq"), int) and isinstance(a.get("hash"), str)
    except (json.JSONDecodeError, AttributeError):
        ok = False
    body = data + b"\n" if ok else (head + b"\n" if head else b"")
    tmp = Path(path).with_name(Path(path).name + ".tmp")
    tmp.write_bytes(body)
    _fsync_file(tmp)
    os.replace(tmp, path)
    return "newline added to the anchor file" if ok else "cut last anchor line dropped"


def read_anchors(path: Path) -> list[dict]:
    """Anchor lines; a final line cut off mid-write is ignored (its record is still checked by
    the chain, and the next append writes a full anchor)."""
    out = []
    lines = Path(path).read_bytes().split(b"\n")
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            a = json.loads(line)
            if not isinstance(a.get("seq"), int) or not isinstance(a.get("hash"), str):
                raise ValueError
        except (json.JSONDecodeError, ValueError, AttributeError):
            if i == len(lines) - 1:
                break
            raise LedgerCorruptError(f"unreadable anchor line {i + 1} in {path}") from None
        out.append(a)
    return out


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
