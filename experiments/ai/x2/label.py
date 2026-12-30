"""Blind labelling for X2 (revision 5.2).

labels.csv holds only item ids; the text sits in items.jsonl next to the rule's flag and whether
the item came from a price move, so opening items.jsonl to read an item unblinds it. This tool
shows the text and nothing else, one item at a time, in the sheet's own (shuffled) order, and
writes each answer to the sheet at once, so stopping and starting again loses nothing.

  uv run python experiments/ai/x2/label.py --data runs/ai/x2                 # first pass, labels.csv
  uv run python experiments/ai/x2/label.py --data runs/ai/x2 --sheet relabel # two weeks later
  uv run python experiments/ai/x2/label.py --data runs/ai/x2 --export DIR    # or: one text file
                                                                               # per item, to read
                                                                               # in any editor
  uv run python experiments/ai/x2/label.py --data runs/ai/x2 --cause         # second pass, below

Shown per item: its position in the sheet, the item id (company and accession number), the form,
the filing day and the 8-K item numbers, then the text. Not shown: the rule's flag, the source
(price move or stream) and the split.

At each item type a severity 0 to 3 (0 routine, 1 minor, 2 material, 3 critical, as in
prompts/system.txt), then an optional category and note. Enter on its own skips the item, "b" goes
back one, "q" saves and stops. Items already labelled are skipped unless --redo is given.

The cause pass (--cause) asks, for the items that came from a price move only, whether the item is
the cause of that move. It shows that a move happened, so it runs only once every held-out item
has a severity in labels.csv, and it writes cause.csv, never labels.csv.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

HEAD = ["item_id", "severity(0-3)", "category", "note"]
CAUSE_HEAD = ["item_id", "is_cause_of_move(yes|no)", "note"]


def _items(d: Path) -> dict[str, dict]:
    return {
        r["item_id"]: r
        for r in (json.loads(x) for x in (d / "items.jsonl").read_text().splitlines() if x.strip())
    }


def _read(path: Path) -> tuple[list[str], list[dict]]:
    with path.open() as fh:
        rd = csv.DictReader(fh)
        return list(rd.fieldnames or []), list(rd)


def _write(path: Path, head: list[str], rows: list[dict]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
        fh.flush()
        os.fsync(fh.fileno())
    tmp.replace(path)


def blind_view(it: dict, pos: int, total: int) -> str:
    """What the labeller sees: no rule flag, no source, no split."""
    head = f"[{pos}/{total}] {it['item_id']}  {it['form']}  filed {it['day']}"
    if it.get("items"):
        head += f"  items {it['items']}"
    return f"{'=' * 78}\n{head}\n{'-' * 78}\n{it['text']}\n{'=' * 78}"


def export(d: Path, sheet: str, outdir: Path) -> int:
    items = _items(d)
    _, rows = _read(d / f"{sheet}.csv")
    outdir.mkdir(parents=True, exist_ok=True)
    for i, r in enumerate(rows, 1):
        (outdir / f"{i:04d}.txt").write_text(blind_view(items[r["item_id"]], i, len(rows)) + "\n")
    return len(rows)


def label(d: Path, sheet: str, *, redo: bool = False, ask=input, show=print) -> int:
    """Interactive first pass (or relabel). Returns how many rows were labelled in this session."""
    path = d / f"{sheet}.csv"
    head, rows = _read(path)
    items = _items(d)
    done_now, i, again = 0, 0, set()
    while i < len(rows):
        r = rows[i]
        if r["severity(0-3)"].strip() and not redo and i not in again:
            i += 1
            continue
        show(blind_view(items[r["item_id"]], i + 1, len(rows)))
        s = ask("severity 0-3 (Enter skip, b back, q quit): ").strip().lower()
        if s == "q":
            break
        if s == "b":
            i = max(0, i - 1)
            again.add(i)
            continue
        if s == "":
            i += 1
            continue
        if s not in ("0", "1", "2", "3"):
            show("type 0, 1, 2 or 3")
            continue
        r["severity(0-3)"] = s
        r["category"] = ask("category (optional): ").strip()
        r["note"] = ask("note (optional): ").strip()
        _write(path, head, rows)
        again.discard(i)
        done_now += 1
        i += 1
    _write(path, head, rows)
    return done_now


def cause(d: Path, *, ask=input, show=print) -> int:
    items = _items(d)
    _, rows = _read(d / "labels.csv")
    sev = {r["item_id"]: r["severity(0-3)"].strip() for r in rows}
    blank = [k for k, it in items.items() if it["split"] == "heldout" and not sev.get(k)]
    if blank:
        raise SystemExit(f"{len(blank)} held-out items have no severity yet; finish labels.csv first")
    path = d / "cause.csv"
    have = {r["item_id"]: r for r in _read(path)[1]} if path.exists() else {}
    todo = [r["item_id"] for r in rows if items[r["item_id"]]["source"] == "anchor"]
    out = [have.get(k, {"item_id": k, "is_cause_of_move(yes|no)": "", "note": ""}) for k in todo]
    n = 0
    for pos, r in enumerate(out, 1):
        if r["is_cause_of_move(yes|no)"].strip():
            continue
        show(blind_view(items[r["item_id"]], pos, len(out)))
        show("The stock moved by more than the protocol's threshold on this filing's day or the next.")
        a = ask("is this item the cause of that move? yes/no (Enter skip, q quit): ").strip().lower()
        if a == "q":
            break
        if a in ("yes", "no"):
            r["is_cause_of_move(yes|no)"] = a
            r["note"] = ask("note (optional): ").strip()
            _write(path, CAUSE_HEAD, out)
            n += 1
    _write(path, CAUSE_HEAD, out)
    return n


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x2")
    ap.add_argument("--sheet", choices=["labels", "relabel"], default="labels")
    ap.add_argument("--redo", action="store_true", help="show items that already have a severity")
    ap.add_argument("--export", help="write one blind text file per item to this folder and stop")
    ap.add_argument("--cause", action="store_true", help="second pass: cause of the move (anchors only)")
    a = ap.parse_args(argv)
    d = Path(a.data)
    if a.export:
        n = export(d, a.sheet, Path(a.export))
        print(f"wrote {n} files to {a.export}; type severities into {a.sheet}.csv in the same order")
        return
    if a.cause:
        print(f"labelled {cause(d)} items in cause.csv")
        return
    print(f"labelled {label(d, a.sheet, redo=a.redo)} items in {a.sheet}.csv", file=sys.stderr)


if __name__ == "__main__":
    main()
