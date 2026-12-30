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
- Revision 5.2: every label is checked before anything is written, because a bad one would only
  surface as a crash after a paid batch. Units must be one the scorer knows, labels one of the
  allowed values, numbers must parse, and periods must read like Q1FY2027 or FY2027 (a guidance
  period is stored without the "_guidance" suffix; the scorer ignores that suffix either way).
  Going-concern language is always found (yes or no).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

from pts.ai_eval.scoring import PERIOD_RE, UNIT_SCALE, norm_period

KIND = {
    "fiscal_period": "period",
    "guidance_revision": "guidance_revision",
    "going_concern_language": "qualitative",
    "revenue_guidance_next_period": "numeric",
    "largest_customer_share": "numeric",
}


def _num(s: str) -> float:
    return float(str(s).replace(",", "").replace("%", "").replace("$", "").strip())


LABELS = {
    "guidance_revision": {"raised", "lowered", "maintained", "introduced", "withdrawn"},
    "going_concern_language": {"yes", "no"},
}
UNITS_FOR = {
    "largest_customer_share": {"percent"},
    "revenue_guidance_next_period": {"USD", "USD_thousands", "USD_millions", "USD_billions"},
}
PERIOD_REQUIRED = {"revenue_guidance_next_period"}


def check_label(r: dict) -> list[str]:
    """Problems with one filled row of labels.csv (empty list when it is usable)."""
    f, st = r["field_id"].strip(), r["status"].strip()
    val, unit, per = r["value"].strip(), r["unit"].strip(), r["period"].strip()
    where = f"{r['doc_id']} / {f}"
    if f not in KIND:
        return [f"{where}: unknown field"]
    if st == "not_stated":
        if f == "going_concern_language":
            return [f"{where}: going-concern language is always found, yes or no"]
        if val or unit or per:
            return [f"{where}: not_stated rows leave value, unit and period empty"]
        return []
    errs = []
    if f in LABELS:
        if val.lower() not in LABELS[f]:
            errs.append(f"{where}: value {val!r} is not one of {sorted(LABELS[f])}")
        if unit:
            errs.append(f"{where}: a label takes no unit")
    elif KIND[f] == "numeric":
        try:
            _num(val)
        except ValueError:
            errs.append(f"{where}: value {val!r} is not a number")
        if unit not in UNIT_SCALE:
            errs.append(f"{where}: unit {unit!r} is not one of {sorted(UNIT_SCALE)}")
        elif f in UNITS_FOR and unit not in UNITS_FOR[f]:
            errs.append(f"{where}: unit {unit!r} should be one of {sorted(UNITS_FOR[f])}")
    if f in PERIOD_REQUIRED and not per:
        errs.append(f"{where}: give the period, like Q1FY2027 or FY2027")
    if per and not PERIOD_RE.match(per.replace(" ", "").upper()):
        errs.append(f"{where}: period {per!r} should read like Q1FY2027 or FY2027")
    return errs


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


def xbrl_period(fact: dict) -> str | None:
    """The fiscal period label (Q1FY2026, FY2026) of an XBRL fact from its fy/fp, or None."""
    fy, fp = fact.get("fy"), fact.get("fp")
    if not fy or not fp:
        return None
    return f"FY{fy}" if fp == "FY" else f"{fp}FY{fy}"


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
    not_in_text, no_period = [], []
    for did, fields in sorted(xb.items()):
        for f, v in sorted(fields.items()):
            if not v["in_text"]:
                not_in_text.append({"doc_id": did, "field_id": f, "value": v["value"]})
                continue
            per = xbrl_period(v) if KIND.get(f, "numeric") == "numeric" else None
            if KIND.get(f, "numeric") == "numeric" and per is None:
                # Revision 5.4: an XBRL value is gold only with its fiscal period, so an answer from
                # the wrong year cannot score correct; without fy/fp it is left out and listed.
                no_period.append({"doc_id": did, "field_id": f, "value": v["value"]})
                continue
            gold.setdefault(did, []).append(
                {
                    "field_id": f,
                    "kind": KIND.get(f, "numeric"),
                    "status": "found",
                    "value": v["value"],
                    "unit": v["unit"],
                    "period": per,
                    "tolerance": 0.01 if f == "diluted_eps" else 0.005,
                    "quote_contains": None,
                    "ask": v.get("ask") or None,
                    "source": "xbrl",
                    "verified": f not in unverified,
                }
            )
    missing, problems = 0, []
    items_path = d / "items.json"
    docs = {i["doc_id"] for i in json.loads(items_path.read_text())} if items_path.exists() else None
    with (d / "labels.csv").open() as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        if r["status"].strip() not in ("found", "not_stated"):
            missing += 1
            continue
        if docs is not None and r["doc_id"] not in docs:
            problems.append(f"{r['doc_id']} / {r['field_id']}: no such document")
        problems += check_label(r)
    if missing:
        raise SystemExit(f"{missing} rows of labels.csv are blank; every row needs found or not_stated")
    if problems:
        shown = "\n  ".join(problems[:25])
        more = f"\n  ... and {len(problems) - 25} more" if len(problems) > 25 else ""
        raise SystemExit(f"labels.csv has {len(problems)} problems; nothing was written:\n  {shown}{more}")
    for r in rows:
        st = r["status"].strip()
        kind = KIND.get(r["field_id"], "qualitative")
        val = r["value"].strip() or None
        if kind == "numeric" and st == "found":
            val = _num(val)
        elif val is not None and r["field_id"] in LABELS:
            val = val.lower()
        gold.setdefault(r["doc_id"], []).append(
            {
                "field_id": r["field_id"],
                "kind": kind,
                "status": st,
                "value": val,
                "unit": r["unit"].strip() or None,
                "period": norm_period(r["period"]) or None,
                "tolerance": 0.005,
                "quote_contains": None,
                "ask": r["ask"].strip() or None,
                "source": "manual",
                "verified": True,
            }
        )
    agreement = label_agreement(d)
    (d / "gold.json").write_text(json.dumps(gold, indent=1, sort_keys=True))
    (d / "gold_audit.json").write_text(
        json.dumps(
            {
                "xbrl_not_in_text_sent": not_in_text,
                "xbrl_without_period": no_period,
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
