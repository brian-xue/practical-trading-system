"""Combine XBRL gold and the owner's manual labels into gold.json (run before freeze.py).

XBRL values are in base units (USD, shares). The scorer converts a model's stated unit to base
units before comparing, so "1,234" in thousands and 1234000 in USD both match. Each gold row keeps
its source: xbrl or manual."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

KIND = {
    "fiscal_period": "period",
    "guidance_revision": "guidance_revision",
    "going_concern_language": "qualitative",
    "segment_with_largest_revenue_change": "qualitative",
}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x1")
    a = ap.parse_args(argv)
    d = Path(a.data)
    xb = json.loads((d / "gold_xbrl.json").read_text())
    gold: dict[str, list[dict]] = {}
    for fid, fields in xb.items():
        for f, v in fields.items():
            unit = {"USD/shares": "USD"}.get(v["unit"], v["unit"])
            gold.setdefault(fid, []).append(
                {
                    "field_id": f,
                    "kind": "numeric",
                    "status": "found",
                    "value": v["val"] if "val" in v else v["value"],
                    "unit": unit,
                    "period": None,
                    "tolerance": 0.01 if f == "diluted_eps" else 0.005,
                    "source": "xbrl",
                }
            )
    missing = 0
    with (d / "labels_filled.csv").open() as fh:
        for r in csv.DictReader(fh):
            st = r["status(found|not_stated)"].strip()
            if st not in ("found", "not_stated"):
                missing += 1
                continue
            num = r["field_id"] in ("revenue_guidance_next_period", "largest_customer_share")
            gold.setdefault(r["filing_id"], []).append(
                {
                    "field_id": r["field_id"],
                    "kind": "numeric" if num else KIND.get(r["field_id"], "qualitative"),
                    "status": st,
                    "value": (float(r["value"]) if num and st == "found" else r["value"] or None),
                    "unit": r["unit"] or None,
                    "period": r["period"] or None,
                    "tolerance": 0.005,
                    "quote_contains": None,
                    "source": "manual",
                }
            )
    if missing:
        raise SystemExit(f"{missing} manual labels are blank; every row needs found or not_stated")
    (d / "gold.json").write_text(json.dumps(gold, indent=1, sort_keys=True))
    print(f"gold for {len(gold)} filings, {sum(len(v) for v in gold.values())} fields")


if __name__ == "__main__":
    main()
