"""Guard against code that exists locally but never reaches git.

A fresh clone only has tracked files, so every Python file under src/ and
scripts/ must be tracked. This caught src/pts/data/ being ignored by a
broad ``data/`` pattern in .gitignore.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _ignored(paths: list[str]) -> list[str]:
    # git check-ignore exits 0 when some path is ignored, 1 when none is.
    out = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin"],
        cwd=ROOT,
        input="\n".join(paths),
        capture_output=True,
        text=True,
    )
    if out.returncode not in (0, 1):
        raise RuntimeError(out.stderr)
    return sorted(out.stdout.split())


@pytest.mark.skipif(shutil.which("git") is None or not (ROOT / ".git").exists(), reason="not a git checkout")
def test_no_source_file_is_gitignored():
    local = {
        p.relative_to(ROOT).as_posix()
        for d in ("src", "scripts", "tests", "configs")
        for p in (ROOT / d).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    ignored = _ignored(sorted(local))
    assert not ignored, f"source files hidden by .gitignore: {ignored}"
