"""Turn the owner's X2 labels into gold.json (run before ``../freeze.py --exp x2``).

  uv run python experiments/ai/x2/make_gold.py --data runs/ai/x2

- Every held-out item needs a severity 0 to 3; a blank held-out row is refused. Development items
  may stay blank (they are only for prompt wording) and are left out of gold.json.
- hard_negative is set here, not by hand: a stream item (no price move) that the frozen rule flags.
  It counts as a hard negative in scoring only if the owner labelled it 0.
- If relabel.csv is filled, Cohen's kappa between the two passes is written to label_agreement.json
  (all four classes, and critical versus the rest). The first pass is the gold; disagreements are
  listed so they can be re-read, and any change is a logged correction, not a silent edit.
- Revision 5.2: whether an anchored item caused its move comes from cause.csv (``label.py
  --cause``, run after every severity is in), not from the first-pass sheet.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path


def cohen_kappa(a: list, b: list) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / n**2
    return None if pe == 1 else (po - pe) / (1 - pe)


def _labels(path: Path) -> dict[str, dict]:
    out = {}
    with path.open() as fh:
        for r in csv.DictReader(fh):
            out[r["item_id"]] = r
    return out


def _sev(r: dict) -> int | None:
    s = r["severity(0-3)"].strip()
    if s == "":
        return None
    v = int(s)
    if v not in (0, 1, 2, 3):
        raise SystemExit(f"{r['item_id']}: severity must be 0 to 3, got {s}")
    return v


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x2")
    a = ap.parse_args(argv)
    d = Path(a.data)
    items = [json.loads(x) for x in (d / "items.jsonl").read_text().splitlines() if x.strip()]
    labels = _labels(d / "labels.csv")
    cause_p = d / "cause.csv"
    causes = (
        {k: v["is_cause_of_move(yes|no)"].strip() or None for k, v in _labels(cause_p).items()}
        if cause_p.exists()
        else {}
    )
    gold, blank = {}, []
    for it in items:
        r = labels.get(it["item_id"])
        sev = _sev(r) if r else None
        if sev is None:
            if it["split"] == "heldout":
                blank.append(it["item_id"])
            continue
        gold[it["item_id"]] = {
            "severity": sev,
            "category": r["category"].strip() or None,
            "is_cause_of_move": causes.get(it["item_id"]) if it["source"] == "anchor" else "n/a",
            "hard_negative": bool(it["rule_flag"]) and it["source"] == "stream",
            "split": it["split"],
        }
    if blank:
        raise SystemExit(f"{len(blank)} held-out items have no severity; label every held-out item")
    (d / "gold.json").write_text(json.dumps(gold, indent=1, sort_keys=True))

    agree = {"n": 0}
    rp = d / "relabel.csv"
    if rp.exists():
        second = {k: _sev(v) for k, v in _labels(rp).items()}
        pairs = [(gold[k]["severity"], s) for k, s in second.items() if s is not None and k in gold]
        if pairs:
            a1, a2 = zip(*pairs, strict=True)
            agree = {
                "n": len(pairs),
                "kappa_all": cohen_kappa(list(a1), list(a2)),
                "kappa_critical": cohen_kappa([x >= 3 for x in a1], [x >= 3 for x in a2]),
                "disagreements": sorted(
                    k for k, s in second.items() if s is not None and k in gold and gold[k]["severity"] != s
                ),
            }
    (d / "label_agreement.json").write_text(json.dumps(agree, indent=1))
    held = [g for g in gold.values() if g["split"] == "heldout"]
    print(
        f"gold for {len(gold)} items ({len(held)} held out, "
        f"{sum(g['severity'] >= 3 for g in held)} critical, {sum(g['hard_negative'] for g in held)} "
        f"rule-flagged stream items); relabel pairs: {agree['n']}"
    )


if __name__ == "__main__":
    main()
