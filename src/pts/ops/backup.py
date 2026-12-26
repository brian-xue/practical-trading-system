"""Backups that never overwrite history, and restores that check everything before they touch state.

A **snapshot** is one directory, named ``<UTC stamp>-<records>-<digest>``, holding a gzip copy of
every ledger and its anchor file, the HALT switch if it is on, and ``manifest.json`` (sha256 of
every file's uncompressed bytes, each ledger's record count, head hash and provenance). Snapshots
are uploaded with no-clobber and never deleted by these tools, so every snapshot that was valid
when it was written stays restorable.

Before a snapshot is uploaded, ``check_extends`` compares the local ledgers with the newest
snapshot already in the bucket: every remote ledger must still be a prefix of the local one. A
shorter or different local history is never uploaded over the record of what happened; the
backup script turns the HALT switch on and alerts instead.

``restore`` works only on snapshots already downloaded into a staging directory, outside the
state directory. For each candidate, newest first, it checks the manifest hashes, the hash chain
and every anchor, then compares it with what is still known locally: a healthy local ledger, the
local anchor file and the last heartbeat. Local state is replaced only by a candidate that holds
all of that history. If the only valid candidate is older than history known to have existed
(local anchors or heartbeat, or a newer snapshot that failed its checks), it is installed but a
``RESTORE_HOLD`` file stops every run until an operator has looked
(``ops_run.py accept-restore``). Replaced files are moved to ``pre_restore/<stamp>/``, never
deleted. The HALT switch survives: it is on after a restore if it was on locally, in the
snapshot, or in the restored ledger's last recorded halt state.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path

from pts.ops.ledger import (
    Ledger,
    LedgerCorruptError,
    RunLock,
    canonical,
    read_anchors,
    sha256,
)

MANIFEST = "manifest.json"
FORMAT = "pts-shadow-snapshot-v1"


def _now(clock=None) -> datetime:
    return (clock or (lambda: datetime.now(UTC)))().astimezone(UTC)


def _file_sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _provenance_of(path: Path) -> str:
    first = path.read_bytes().split(b"\n", 1)[0]
    return json.loads(first)["provenance"]


def _ledger_files(state: Path) -> list[Path]:
    d = Path(state) / "ledger"
    return sorted(p for p in d.glob("*.jsonl") if p.is_file()) if d.exists() else []


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".restore-tmp")
    tmp.write_bytes(data)
    with open(tmp, "rb") as fh:
        os.fsync(fh.fileno())
    os.replace(tmp, path)


# -- snapshot ---------------------------------------------------------------------------------
def make_snapshot(state: Path, out_root: Path, *, clock=None) -> dict:
    """Copy and describe the current state. Returns the manifest (``unchanged`` when the ledger
    heads equal the last uploaded snapshot's)."""
    state, out_root = Path(state), Path(out_root)
    with RunLock(state / "run.lock").hold():
        ledgers, files = {}, {}
        blobs: dict[str, bytes] = {}
        for p in _ledger_files(state):
            # Verifies the chain and every anchor, and writes nothing: a torn record is left for the
            # next run, which records the recovery itself.
            led = Ledger(p, _provenance_of(p), read_only=True)
            if led.pending:
                raise LedgerCorruptError(f"{p.name} needs recovery ({led.pending}); run once first")
            ledgers[p.name] = {
                "records": len(led.records),
                "head": led.head,
                "provenance": led.provenance,
            }
            for src, name in ((p, p.name), (led.anchor_path, led.anchor_path.name)):
                blobs[name] = src.read_bytes()
        halt = state / "HALT"
        if halt.exists():
            blobs["HALT"] = halt.read_bytes()
        hb = state / "heartbeat.json"
        if hb.exists():
            blobs["heartbeat.json"] = hb.read_bytes()
    heads = {k: v["head"] for k, v in sorted(ledgers.items())}
    marker = state / "backup_last.json"
    if marker.exists():
        last = json.loads(marker.read_text())
        if last.get("heads") == heads and last.get("halt") == ("HALT" in blobs):
            return {"unchanged": True, "id": last.get("id")}
    total = sum(v["records"] for v in ledgers.values())
    digest = sha256(canonical(heads))[:12]
    sid = f"{_now(clock).strftime('%Y%m%dT%H%M%SZ')}-{total:07d}-{digest}"
    out = out_root / sid
    out.mkdir(parents=True, exist_ok=False)
    for name, data in sorted(blobs.items()):
        files[name] = {"sha256": _file_sha(data), "bytes": len(data)}
        (out / (name + ".gz")).write_bytes(gzip.compress(data, mtime=0))
    manifest = {
        "format": FORMAT,
        "id": sid,
        "created_utc": _now(clock).isoformat(),
        "ledgers": ledgers,
        "heads": heads,
        "files": files,
        "halt": "HALT" in blobs,
    }
    (out / MANIFEST).write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    return manifest


def mark_uploaded(state: Path, manifest: dict) -> None:
    rec = {"id": manifest["id"], "heads": manifest["heads"], "halt": manifest["halt"]}
    _write_atomic(Path(state) / "backup_last.json", (json.dumps(rec, sort_keys=True) + "\n").encode())


def check_extends(state: Path, remote_manifest: dict) -> list[str]:
    """Problems if any ledger in the newest remote snapshot is not a prefix of the local one."""
    problems = []
    for name, info in sorted(remote_manifest.get("ledgers", {}).items()):
        p = Path(state) / "ledger" / name
        if not p.exists():
            problems.append(f"{name}: in the bucket ({info['records']} records) but missing locally")
            continue
        try:
            led = Ledger(p, info["provenance"])
        except LedgerCorruptError as exc:
            problems.append(f"{name}: local ledger does not verify: {exc}")
            continue
        n = int(info["records"])
        if len(led.records) < n:
            problems.append(f"{name}: local has {len(led.records)} records, the bucket already has {n}")
        elif n and not led.holds(n - 1, info["head"]):
            problems.append(f"{name}: local record {n - 1} differs from the bucket's: divergent history")
    return problems


# -- restore ----------------------------------------------------------------------------------
def load_candidate(snap_dir: Path, work: Path) -> tuple[dict | None, list[str]]:
    """Check one downloaded snapshot. Unpacks into ``work`` (a scratch directory)."""
    snap_dir = Path(snap_dir)
    try:
        manifest = json.loads((snap_dir / MANIFEST).read_text())
    except (OSError, ValueError) as exc:
        return None, [f"{snap_dir.name}: unreadable manifest ({type(exc).__name__})"]
    if manifest.get("format") != FORMAT:
        return None, [f"{snap_dir.name}: unknown snapshot format {manifest.get('format')!r}"]
    problems = []
    unpacked = work / snap_dir.name
    if unpacked.exists():
        shutil.rmtree(unpacked)
    (unpacked / "ledger").mkdir(parents=True)
    for name, meta in sorted(manifest.get("files", {}).items()):
        try:
            data = gzip.decompress((snap_dir / (name + ".gz")).read_bytes())
        except (OSError, EOFError, gzip.BadGzipFile) as exc:
            problems.append(f"{snap_dir.name}: {name} unreadable ({type(exc).__name__})")
            continue
        if _file_sha(data) != meta.get("sha256"):
            problems.append(f"{snap_dir.name}: {name} does not match its manifest hash")
            continue
        dest = unpacked / ("ledger" if (name.endswith(".jsonl") or name.endswith(".anchors")) else "") / name
        dest.write_bytes(data)
    if not problems:
        for name, info in sorted(manifest.get("ledgers", {}).items()):
            try:
                led = Ledger(unpacked / "ledger" / name, info["provenance"])
            except (LedgerCorruptError, KeyError, ValueError) as exc:
                problems.append(f"{snap_dir.name}: {name} does not verify: {exc}")
                continue
            if led.recovered or len(led.records) != info["records"] or led.head != info["head"]:
                problems.append(f"{snap_dir.name}: {name} differs from its manifest")
    if problems:
        return None, problems
    manifest["_dir"] = str(unpacked)
    return manifest, []


def _local_evidence(state: Path) -> dict:
    """What the local state still proves about history: per ledger its status, anchors, head."""
    out = {}
    for p in _ledger_files(state):
        info: dict = {"status": "healthy"}
        anchor_path = p.with_name(p.name + ".anchors")
        try:
            info["anchors"] = read_anchors(anchor_path) if anchor_path.exists() else []
        except LedgerCorruptError:
            info["anchors"] = []
        try:
            led = Ledger(p, _provenance_of(p), read_only=True)
            info.update(records=len(led.records), head=led.head)
        except Exception as exc:
            info["status"] = "corrupt"
            info["reason"] = f"{type(exc).__name__}: {exc}"
        out[p.name] = info
    hb = Path(state) / "heartbeat.json"
    if hb.exists():
        try:
            out["_heartbeat_anchor"] = json.loads(hb.read_text()).get("ledger_anchor")
        except ValueError:
            pass
    return out


def _integrity_hold(state: Path) -> dict | None:
    p = Path(state) / "INTEGRITY_HOLD"
    if not p.exists():
        return None
    try:
        body = json.loads(p.read_text())
        return body if isinstance(body, dict) else {}
    except (OSError, ValueError):
        return {}


def _covers(cand_dir: Path, name: str, info: dict, provenance: str) -> list[str]:
    """Does the candidate's ledger ``name`` hold everything the local evidence proves?"""
    led = Ledger(Path(cand_dir) / "ledger" / name, provenance)
    gaps = []
    if info.get("status") == "healthy" and info.get("records"):
        if not led.holds(info["records"] - 1, info["head"]):
            gaps.append(
                f"{name}: candidate does not hold the healthy local history ({info['records']} records)"
            )
    for a in info.get("anchors", []):
        if not led.holds(int(a["seq"]), a["hash"]):
            gaps.append(f"{name}: candidate lacks anchored local record {a['seq']}")
            break
    return gaps


LISTED_FILE = "_listed.txt"


def _read_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {x.strip() for x in path.read_text().splitlines() if x.strip()}


def _halt_text(cand: Path, hold: list, ihold) -> bytes:
    snap_halt = cand / "HALT"
    if snap_halt.exists():
        return snap_halt.read_bytes()
    if hold:
        return b"restored from a snapshot older than known history; review, accept-restore, then resume\n"
    if ihold is not None:
        return b"restored after an integrity failure; review, then resume\n"
    return b"restored: halt was on\n"


def restore(state: Path, staging: Path, *, apply: bool, main_ledger: str | None = None, clock=None) -> dict:
    """Pick and (with ``apply``) install the newest snapshot that holds all known history."""
    state, staging = Path(state), Path(staging)
    report: dict = {"candidates": [], "rejected": [], "action": None, "hold": [], "halt": False}
    with RunLock(state / "run.lock").hold():
        work = staging / "_unpacked"
        work.mkdir(parents=True, exist_ok=True)
        dirs = sorted((d for d in staging.iterdir() if d.is_dir() and d.name != "_unpacked"), reverse=True)
        # The restore script writes the snapshot ids it listed. A listed snapshot that is not
        # staged (its download failed) is unknown history, never a reason to trust an older one:
        # it is treated like a newer snapshot that failed its checks.
        listed = _read_ids(staging / LISTED_FILE)
        missing = sorted((i for i in listed if not (staging / i).is_dir()), reverse=True)
        if missing:
            report["download_failed"] = missing
        local = _local_evidence(state)
        hb_anchor = local.pop("_heartbeat_anchor", None)
        ihold = _integrity_hold(state)
        if ihold is not None:
            # After an integrity failure the local ledgers prove nothing; only the trusted anchor
            # recorded before the failure (and the anchor files) count as evidence.
            for info in local.values():
                if info.get("status") == "healthy":
                    info["status"] = "untrusted"
            hb_anchor = ihold.get("trusted_anchor") or hb_anchor
            main_ledger = main_ledger or ihold.get("ledger")
            report["integrity_hold"] = ihold
        chosen = None
        newer_invalid = []
        for d in dirs:
            manifest, problems = load_candidate(d, work)
            if manifest is None:
                report["rejected"].append({"id": d.name, "problems": problems})
                newer_invalid.append(d.name)
                continue
            report["candidates"].append(manifest["id"])
            gaps = []
            for name, info in local.items():
                if name not in manifest["ledgers"]:
                    if info.get("status") == "healthy" and info.get("records"):
                        gaps.append(f"{name}: healthy locally, absent from the candidate")
                    continue
                gaps += _covers(Path(manifest["_dir"]), name, info, manifest["ledgers"][name]["provenance"])
            healthy_gaps = [g for g in gaps if "healthy local history" in g or "healthy locally" in g]
            if healthy_gaps:
                report["rejected"].append({"id": manifest["id"], "problems": healthy_gaps})
                continue
            chosen = (manifest, gaps, d.name)
            break
        if chosen is None:
            healthy = [n for n, i in local.items() if i["status"] == "healthy"]
            if local and len(healthy) == len(local):
                report["action"] = "kept_local"  # nothing valid extends the local state
            else:
                report["action"] = "no_valid_snapshot"
            return report
        manifest, gaps, chosen_dir = chosen
        cand = Path(manifest["_dir"])
        same = all(
            local.get(n, {}).get("status") == "healthy"
            and local[n].get("records") == i["records"]
            and local[n].get("head") == i["head"]
            for n, i in manifest["ledgers"].items()
        ) and set(local) == set(manifest["ledgers"])
        hold = list(gaps)
        if newer_invalid:
            hold.append(f"newer snapshots failed their checks: {newer_invalid}")
        newer_missing = [i for i in missing if i > chosen_dir]
        if newer_missing:
            hold.append(f"newer snapshots were listed but could not be downloaded: {newer_missing}")
        if hb_anchor and main_ledger and main_ledger in manifest["ledgers"]:
            seq, _, h = str(hb_anchor).partition(":")
            led = Ledger(cand / "ledger" / main_ledger, manifest["ledgers"][main_ledger]["provenance"])
            if not led.holds(int(seq), h):
                hold.append(f"the last local heartbeat saw record {seq}, which the candidate lacks")
        if ihold is not None and not (ihold.get("trusted_anchor") or hb_anchor):
            hold.append("integrity failure with no trusted anchor recorded: confirm this snapshot by hand")
        report.update(chosen=manifest["id"], hold=hold)
        # An integrity incident or a fall-back to older history leaves trading halted: decisions
        # resume only through a separate `ops_run.py resume` after review.
        halt_on = (state / "HALT").exists() or manifest.get("halt", False) or bool(hold) or ihold is not None
        report["halt"] = halt_on
        if same and not hold:
            if halt_on and not (state / "HALT").exists():
                # The ledgers match, but the operator's halt was lost locally: an operator can halt
                # between timer runs, so the snapshot's flag is evidence the ledger does not hold.
                # Only the HALT file is written; ledgers and heartbeat stay as they are.
                report["action"] = "restore" if apply else "would_restore"
                report["halt_only"] = True
                if apply:  # the run lock is already held here
                    _write_atomic(state / "HALT", _halt_text(cand, hold, ihold))
                return report
            report["action"] = "already_current"
            return report
        report["action"] = "restore" if apply else "would_restore"
        if not apply:
            return report
        stamp = _now(clock).strftime("%Y%m%dT%H%M%SZ")
        aside = state / "pre_restore" / stamp
        aside.mkdir(parents=True, exist_ok=True)
        if (state / "ledger").exists():
            for p in sorted((state / "ledger").iterdir()):
                if p.is_file():
                    shutil.copy2(p, aside / p.name)
        if (state / "heartbeat.json").exists():
            shutil.copy2(state / "heartbeat.json", aside / "heartbeat.json")
        for name in sorted(manifest["ledgers"]):
            for fname in (name, name + ".anchors"):
                _write_atomic(state / "ledger" / fname, (cand / "ledger" / fname).read_bytes())
        if halt_on and not (state / "HALT").exists():
            _write_atomic(state / "HALT", _halt_text(cand, hold, ihold))
        if ihold is not None:
            shutil.move(str(state / "INTEGRITY_HOLD"), str(aside / "INTEGRITY_HOLD"))
        if hold:
            body = {"snapshot": manifest["id"], "restored_utc": _now(clock).isoformat(), "reasons": hold}
            _write_atomic(state / "RESTORE_HOLD", (json.dumps(body, indent=1) + "\n").encode())
        # The heartbeat describes the replaced ledger; keep it aside so it cannot mislead the
        # next run's anchor check, which now relies on the restored anchor file.
        hb = state / "heartbeat.json"
        if hb.exists():
            hb.unlink()
        mark_uploaded(state, manifest)
        return report
