"""Seal an experiment's ground truth and protocol before any model is run.

  uv run python experiments/ai/freeze.py --exp x1 --data runs/ai/x1

It writes <data>/protocol.lock with SHA-256 hashes of the gold file, the item list, the document
texts (docs/), the prompts, the schema module, the scorer module, the protocol with its decision
rules and, for X2, the frozen rules.yaml, plus the git commit. `run.py`
refuses a paid run unless every hash still matches, so gold and rules cannot move after outputs
are seen. A gold correction after the run is allowed only as a new, logged file; results are then
reported both with the sealed gold and with the corrected one.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _h(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _tree_hash(folder: Path) -> str:
    """One hash over every file in a folder: names and contents, in sorted order."""
    h = hashlib.sha256()
    for p in sorted(Path(folder).rglob("*")):
        if p.is_file():
            h.update(p.relative_to(folder).as_posix().encode() + b"\0" + _h(p).encode() + b"\n")
    return h.hexdigest()


def sealed_files(exp: str, data: Path) -> dict[str, Path]:
    e = ROOT / "experiments" / "ai" / exp
    files = (
        {f"prompt:{p.name}": p for p in sorted((e / "prompts").glob("*.txt"))}
        if (e / "prompts").exists()
        else {}
    )
    files.update(
        {
            "protocol": e / "PROTOCOL.md",
            "schemas": ROOT / "src" / "pts" / "ai_eval" / "schemas.py",
            "scoring": ROOT / "src" / "pts" / "ai_eval" / "scoring.py",
        }
    )
    if (e / "rules.yaml").exists():
        files["rules"] = e / "rules.yaml"
    for name in ("gold.json", "items.json", "items.jsonl", "assignment.json", "gold_audit.json"):
        if (data / name).exists():
            files[name] = data / name
    return files


def hashes(exp: str, data: Path) -> dict[str, str]:
    out = {k: _h(v) for k, v in sealed_files(exp, data).items()}
    if (data / "docs").is_dir():  # revision 5.1: the document texts sent to models are sealed too
        out["docs/"] = _tree_hash(data / "docs")
    return out


def lock(exp: str, data: Path) -> dict:
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    return {
        "experiment": exp,
        "sealed_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git_commit": commit,
        "sha256": hashes(exp, data),
    }


def verify(exp: str, data: Path) -> list[str]:
    """Names of sealed files that changed or vanished since the lock was written ([] = all match)."""
    if not (data / "protocol.lock").exists():
        return ["protocol.lock (not sealed yet: run freeze.py)"]
    lk = json.loads((data / "protocol.lock").read_text())
    now = hashes(exp, data)
    return sorted(k for k in set(lk["sha256"]) | set(now) if lk["sha256"].get(k) != now.get(k))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", required=True, choices=["x1", "x2", "x6"])
    ap.add_argument("--data", required=True)
    a = ap.parse_args(argv)
    data = Path(a.data)
    if (data / "protocol.lock").exists():
        raise SystemExit("protocol.lock exists; a sealed protocol is never overwritten")
    lk = lock(a.exp, data)
    (data / "protocol.lock").write_text(json.dumps(lk, indent=1, sort_keys=True))
    print(json.dumps(lk, indent=1))


if __name__ == "__main__":
    main()
