"""Local, versioned data snapshots: Parquet files plus a manifest.

A snapshot is one directory under ``data/snapshots/<snapshot_id>/`` holding one Parquet
file per dataset and ``manifest.json``. The snapshot id is the download date plus a short
hash of the datasets' *content* (not file bytes, which vary by library version), so
re-running a download over the same range gives the same content hash. Experiments
record the snapshot id as their data version. Data never goes into git.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

DEFAULT_ROOT = Path("data/snapshots")
_VOLATILE = ("fetched_at",)  # excluded from the content hash


def content_hash(frame: pd.DataFrame) -> str:
    stable = frame.drop(columns=[c for c in _VOLATILE if c in frame.columns])
    stable = stable.sort_values(list(stable.columns[:2])).reset_index(drop=True)
    payload = stable.to_csv(index=False, float_format="%.10g").encode()
    return hashlib.sha256(payload).hexdigest()


def write_snapshot(
    datasets: dict[str, pd.DataFrame],
    meta: dict,
    root: Path = DEFAULT_ROOT,
    created_at: datetime | None = None,
) -> Path:
    created = created_at or datetime.now(UTC)
    hashes = {name: content_hash(df) for name, df in sorted(datasets.items())}
    combined = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:12]
    snapshot_id = f"{created:%Y%m%d}-{combined}"
    target = Path(root) / snapshot_id
    target.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, df in datasets.items():
        path = target / f"{name}.parquet"
        df.to_parquet(path, index=False)
        files[name] = {
            "file": path.name,
            "rows": len(df),
            "content_sha256": hashes[name],
            "columns": list(df.columns),
        }
    manifest = {
        "snapshot_id": snapshot_id,
        "created_at": created.isoformat(),
        "datasets": files,
        **meta,
    }
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
    return target


def _snapshot_name(manifest: dict) -> str | None:
    # data-config snapshots keep the name under config; Stage 2 builders write it at the top
    return (manifest.get("config") or {}).get("name") or manifest.get("name")


def resolve_snapshot(snapshot: str, root: Path = DEFAULT_ROOT) -> Path:
    """An explicit snapshot id, ``latest`` (newest of any), or ``latest:<name>`` (newest
    snapshot built from the data config with that ``name``). Newest means latest
    ``created_at``; ids alone don't order snapshots made on the same day."""
    root = Path(root)
    if snapshot == "latest" or snapshot.startswith("latest:"):
        want = snapshot.split(":", 1)[1] if ":" in snapshot else None
        found = []
        for p in root.iterdir() if root.exists() else ():
            mf = p / "manifest.json"
            if not mf.exists():
                continue
            manifest = json.loads(mf.read_text())
            if want is None or _snapshot_name(manifest) == want:
                found.append((manifest.get("created_at", ""), p.name, p))
        if not found:
            raise FileNotFoundError(f"no snapshots under {root}" + (f" named {want}" if want else ""))
        return max(found)[2]
    path = root / snapshot
    if not (path / "manifest.json").exists():
        raise FileNotFoundError(f"snapshot not found: {path}")
    return path


def load_snapshot(path: Path) -> tuple[dict, dict[str, pd.DataFrame]]:
    manifest = json.loads((Path(path) / "manifest.json").read_text())
    datasets = {}
    for name, info in manifest["datasets"].items():
        df = pd.read_parquet(Path(path) / info["file"])
        if content_hash(df) != info["content_sha256"]:
            raise ValueError(f"{name}: content hash mismatch, snapshot was modified")
        datasets[name] = df
    return manifest, datasets


def pivot_field(bars: pd.DataFrame, field: str) -> pd.DataFrame:
    return bars.pivot(index="session", columns="symbol", values=field).sort_index()
