"""Load the real X1 and X2 datasets that the builders and ``make_gold.py`` write (revision 5.1).

X1 layout (``experiments/ai/x1/build_dataset.py`` then ``make_gold.py``):
  items.json   list of documents: doc_id, company_id, ticker, kind (periodic | release), file, ...
  docs/<doc_id>.txt   the text exactly as it is sent to the model
  gold.json    {doc_id: [gold field, ...]}; each field has GoldField's keys plus ``ask`` (what the
               prompt asks for, e.g. the period) and ``source`` (xbrl | manual)
X2 layout (``experiments/ai/x2/build_dataset.py`` then ``make_gold.py``):
  items.jsonl  one item per line: item_id, day, text, split, source, rule_flag, ...
  gold.json    {item_id: {severity, category, hard_negative}}
"""

from __future__ import annotations

import json
from dataclasses import fields as dc_fields
from pathlib import Path

from .scoring import GoldField

_GF = {f.name for f in dc_fields(GoldField)}


class DatasetError(RuntimeError):
    pass


def load_x1(data: Path) -> tuple[list[tuple], dict[str, str]]:
    """Returns ([(doc_id, text, [GoldField], asks)], {doc_id: company_id})."""
    data = Path(data)
    for name in ("items.json", "gold.json"):
        if not (data / name).exists():
            raise DatasetError(f"{data / name} is missing: run build_dataset.py, then make_gold.py")
    items = json.loads((data / "items.json").read_text())
    gold = json.loads((data / "gold.json").read_text())
    out, cluster = [], {}
    for it in items:
        rows = gold.get(it["doc_id"], [])
        if not rows:
            continue
        text = (data / it["file"]).read_text()
        gfs = [GoldField(**{k: v for k, v in r.items() if k in _GF}) for r in rows]
        asks = {r["field_id"]: r.get("ask") for r in rows if r.get("ask")}
        out.append((it["doc_id"], text, gfs, asks))
        cluster[it["doc_id"]] = it["company_id"]
    if not out:
        raise DatasetError("no X1 document has gold fields")
    return out, cluster


def load_x2(data: Path, split: str = "heldout") -> list[dict]:
    data = Path(data)
    for name in ("items.jsonl", "gold.json"):
        if not (data / name).exists():
            raise DatasetError(f"{data / name} is missing: run build_dataset.py, then make_gold.py")
    gold = json.loads((data / "gold.json").read_text())
    out = []
    for line in (data / "items.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        it = json.loads(line)
        if split != "all" and it["split"] != split:
            continue
        g = gold.get(it["item_id"])
        if g is None:
            raise DatasetError(f"item {it['item_id']} has no label in gold.json")
        out.append(
            {
                "item_id": it["item_id"],
                "day": it["day"],
                "text": it["text"],
                "gold_severity": int(g["severity"]),
                "hard_negative": bool(g.get("hard_negative")),
                "rule_flag": bool(it["rule_flag"]),
            }
        )
    if not out:
        raise DatasetError(f"no X2 items in split {split!r}")
    return out
