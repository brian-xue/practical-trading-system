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
    for name in (
        "gold.json",
        "items.json",
        "items.jsonl",
        "assignment.json",
        "gold_audit.json",
        "sample_manifest.json",
        "cases.json",
        "pilot_tickers.txt",  # revision 5.4: the X1 pilot
    ):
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


# Revision 5.4 (review of 5.3): X6 had no seal over what the owner reads and is graded on. After
# the summaries and the quiz exist, `freeze.py --exp x6 --stage materials` writes materials.lock over
# the quiz, the summaries, the assignment, the documents, the prompts and the code that shows,
# grades and scores them; session.py, grade.py and score.py refuse to run unless it still matches.
X6 = ROOT / "experiments" / "ai" / "x6"
X6_CODE = ("make_summaries_and_quiz.py", "session.py", "grade.py", "score.py", "design.py", "PROTOCOL.md")


def material_hashes(data: Path) -> dict[str, str]:
    out = {f"code:{n}": _h(X6 / n) for n in X6_CODE}
    out["prompt:summary_prompt.txt"] = _h(X6 / "materials" / "summary_prompt.txt")
    for name in ("quiz.json", "assignment.json"):
        out[name] = _h(data / name) if (data / name).exists() else "missing"
    for folder in ("summaries", "docs"):
        out[f"{folder}/"] = _tree_hash(data / folder) if (data / folder).is_dir() else "missing"
    return out


def seal_materials(data: Path) -> dict:
    data = Path(data)
    if (data / "materials.lock").exists():
        raise SystemExit("materials.lock exists; sealed materials are never overwritten")
    h = material_hashes(data)
    missing = [k for k, v in h.items() if v == "missing" and k != "docs/"]
    if missing:
        raise SystemExit(f"cannot seal X6 materials; missing: {missing}")
    when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    lk = {"experiment": "x6", "stage": "materials", "sealed_utc": when, "sha256": h}
    (data / "materials.lock").write_text(json.dumps(lk, indent=1, sort_keys=True))
    return lk


def verify_materials(data: Path) -> list[str]:
    data = Path(data)
    if not (data / "materials.lock").exists():
        return ["materials.lock (not sealed yet: run freeze.py --exp x6 --stage materials)"]
    lk = json.loads((data / "materials.lock").read_text())["sha256"]
    now = material_hashes(data)
    return sorted(k for k in set(lk) | set(now) if lk.get(k) != now.get(k))


def require_materials(data: Path) -> None:
    bad = verify_materials(data)
    if bad:
        raise SystemExit(f"X6 materials are not sealed or changed since sealing: {bad}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", required=True, choices=["x1", "x2", "x6"])
    ap.add_argument("--data", required=True)
    ap.add_argument("--stage", choices=["protocol", "materials"], default="protocol")
    a = ap.parse_args(argv)
    data = Path(a.data)
    if a.stage == "materials":
        if a.exp != "x6":
            raise SystemExit("--stage materials is for x6 only")
        print(json.dumps(seal_materials(data), indent=1))
        return
    if (data / "protocol.lock").exists():
        raise SystemExit("protocol.lock exists; a sealed protocol is never overwritten")
    lk = lock(a.exp, data)
    (data / "protocol.lock").write_text(json.dumps(lk, indent=1, sort_keys=True))
    print(json.dumps(lk, indent=1))


if __name__ == "__main__":
    main()
