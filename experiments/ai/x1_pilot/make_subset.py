"""Copy the pilot's hardest documents into their own data folder for the limited flagship run.

  uv run python experiments/ai/x1_pilot/make_subset.py --data runs/ai/x1_pilot \
      --out runs/ai/x1_pilot_hard --n 8

Revision 5.4 (2026-12-30). Run after make_gold.py and tag_cases.py, before freeze.py. Documents are
ranked by how many difficult-case tags they carry (cases.json), every going-concern document first,
ties broken by a seeded shuffle, and the first --n are copied with their gold rows. The copies are
byte-identical, so a flagship answer is bound to the same document and prompt as the other models'.
The subset is sealed on its own (freeze.py --data runs/ai/x1_pilot_hard) and scored only against
the same documents of the other methods.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tag_cases import HARD

SEED = 20270116


def pick(cases: dict, n: int, seed: int = SEED) -> list[str]:
    docs = cases["docs"]
    ids = sorted(docs)
    random.Random(seed).shuffle(ids)
    ids.sort(key=lambda d: ("going_concern" not in docs[d], -len(set(docs[d]) & set(HARD))))
    return sorted(ids[:n])


def make(data: Path, out: Path, n: int, seed: int = SEED) -> list[str]:
    data, out = Path(data), Path(out)
    if (out / "protocol.lock").exists():
        raise SystemExit(f"{out} is sealed already; a sealed subset is never rewritten")
    cases = json.loads((data / "cases.json").read_text())
    chosen = pick(cases, n, seed)
    items = [it for it in json.loads((data / "items.json").read_text()) if it["doc_id"] in chosen]
    gold = json.loads((data / "gold.json").read_text())
    (out / "docs").mkdir(parents=True, exist_ok=True)
    for it in items:
        shutil.copyfile(data / it["file"], out / it["file"])
    (out / "items.json").write_text(json.dumps(items, indent=1))
    (out / "gold.json").write_text(
        json.dumps({d: gold[d] for d in chosen if d in gold}, indent=1, sort_keys=True)
    )
    sub = {"docs": {d: cases["docs"][d] for d in chosen}, "parent": str(data), "seed": seed, "n": n}
    (out / "cases.json").write_text(json.dumps(sub, indent=1, sort_keys=True))
    return chosen


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x1_pilot")
    ap.add_argument("--out", default="runs/ai/x1_pilot_hard")
    ap.add_argument("--n", type=int, default=8)
    a = ap.parse_args(argv)
    chosen = make(Path(a.data), Path(a.out), a.n)
    print(f"{len(chosen)} documents copied to {a.out}. Next: freeze.py --exp x1 --data {a.out}")
    return chosen


if __name__ == "__main__":
    main()
