"""Combine XBRL gold and the owner's labels into gold.json (run before ``../freeze.py``).

  uv run python experiments/ai/x1/make_gold.py --data runs/ai/x1

Inputs written by build_dataset.py: gold_xbrl.json, labels.csv (filled by the owner) and
xbrl_audit.csv (15 XBRL values the owner checked against the document by hand).

- A tagged value is gold for a document only if build_dataset.py found it in the text sent; the
  others are listed in gold_audit.json and not scored.
- XBRL values are in base units (USD, shares). The scorer converts the model's stated unit before
  comparing, so "1,234" in thousands and 1234000 USD both match.
- A "no" in xbrl_audit.csv marks that field as unverified in every document (``verified: false``)
  and is listed in gold_audit.json; results for an unverified field are reported but not used for
  a decision until the owner settles the disagreement.
- Blank labels are refused: every row needs found or not_stated.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

KIND = {
    "fiscal_period": "period",
    "guidance_revision": "guidance_revision",
    "going_concern_language": "qualitative",
    "revenue_guidance_next_period": "numeric",
    "largest_customer_share": "numeric",
}


def _num(s: str) -> float:
    return float(str(s).replace(",", "").replace("%", "").strip())


def _same(a: dict, b: dict) -> bool:
    if a["status"].strip() != b["status"].strip():
        return False
    if a["status"].strip() != "found":
        return True
    va, vb = a["value"].strip().lower(), b["value"].strip().lower()
    try:
        return abs(_num(va) - _num(vb)) <= 0.005 * max(abs(_num(va)), 1e-9)
    except ValueError:
        return va == vb


def label_agreement(d: Path) -> dict | None:
    """Agreement between labels.csv and the second labelling in relabel.csv (None until it is filled;
    disagreements are settled by re-reading the document and logged by the owner)."""
    p = d / "relabel.csv"
    if not p.exists():
        return None
    second = list(csv.DictReader(p.open()))
    if not second or any(r["status"].strip() not in ("found", "not_stated") for r in second):
        return None
    first = {(r["doc_id"], r["field_id"]): r for r in csv.DictReader((d / "labels.csv").open())}
    diff = [(r["doc_id"], r["field_id"]) for r in second if not _same(first[(r["doc_id"], r["field_id"])], r)]
    return {"rows": len(second), "agree": len(second) - len(diff), "disagreements": diff}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x1")
    a = ap.parse_args(argv)
    d = Path(a.data)
    xb = json.loads((d / "gold_xbrl.json").read_text())

    audit_rows = list(csv.DictReader((d / "xbrl_audit.csv").open()))
    blank = [r for r in audit_rows if r["matches(yes|no)"].strip().lower() not in ("yes", "no")]
    if blank:
        raise SystemExit(f"{len(blank)} rows of xbrl_audit.csv are blank; check each against its document")
    unverified = sorted({r["field_id"] for r in audit_rows if r["matches(yes|no)"].strip().lower() == "no"})

    gold: dict[str, list[dict]] = {}
    not_in_text = []
    for did, fields in sorted(xb.items()):
        for f, v in sorted(fields.items()):
            if not v["in_text"]:
                not_in_text.append({"doc_id": did, "field_id": f, "value": v["value"]})
                continue
            gold.setdefault(did, []).append(
                {
                    "field_id": f,
                    "kind": KIND.get(f, "numeric"),
                    "status": "found",
                    "value": v["value"],
                    "unit": v["unit"],
                    "period": None,
                    "tolerance": 0.01 if f == "diluted_eps" else 0.005,
                    "quote_contains": None,
                    "ask": v.get("ask") or None,
                    "source": "xbrl",
                    "verified": f not in unverified,
                }
            )
    missing = 0
    with (d / "labels.csv").open() as fh:
        for r in csv.DictReader(fh):
            st = r["status"].strip()
            if st not in ("found", "not_stated"):
                missing += 1
                continue
            kind = KIND.get(r["field_id"], "qualitative")
            val = r["value"].strip() or None
            if kind == "numeric" and st == "found":
                val = _num(val)
            gold.setdefault(r["doc_id"], []).append(
                {
                    "field_id": r["field_id"],
                    "kind": kind,
                    "status": st,
                    "value": val,
                    "unit": r["unit"].strip() or None,
                    "period": r["period"].strip() or None,
                    "tolerance": 0.005,
                    "quote_contains": None,
                    "ask": r["ask"].strip() or None,
                    "source": "manual",
                    "verified": True,
                }
            )
    if missing:
        raise SystemExit(f"{missing} rows of labels.csv are blank; every row needs found or not_stated")
    agreement = label_agreement(d)
    (d / "gold.json").write_text(json.dumps(gold, indent=1, sort_keys=True))
    (d / "gold_audit.json").write_text(
        json.dumps(
            {
                "xbrl_not_in_text_sent": not_in_text,
                "xbrl_unverified_fields": unverified,
                "label_self_agreement": agreement,
            },
            indent=1,
        )
    )
    n = sum(len(v) for v in gold.values())
    print(
        f"gold for {len(gold)} documents, {n} fields; {len(not_in_text)} tagged values not in the text "
        f"sent were left out; unverified XBRL fields: {unverified or 'none'}"
    )


if __name__ == "__main__":
    main()
