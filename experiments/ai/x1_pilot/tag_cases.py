"""Tag each pilot document with the difficult cases it contains (run after build_dataset.py).

  uv run python experiments/ai/x1_pilot/tag_cases.py --data runs/ai/x1_pilot

Revision 5.4 (2026-12-30). Every tag is computed from the files, with no judgement, so the pilot
report can break results down by case and say which cases the sample did not reach:

- unit:<scale>      the scale the document states first ("in thousands", "in millions", ...).
- unit_change       the document states more than one scale, or the company's periodic report and
                    earnings release state different ones.
- period_ambiguity  the company's fiscal year does not end in December, or the document is a 10-K
                    (annual and fourth-quarter figures side by side).
- conflicting_figures  an earnings release that also reports non-GAAP or "adjusted" figures.
- missing_field     a tagged field asked of the document is not in the text sent (XBRL found it
                    elsewhere), or, once gold.json exists, a field labelled not_stated.
- going_concern     drawn as a going-concern case, or labelled "yes" in gold.json.
- cut               the document was longer than the text budget and was cut.

Writes cases.json: {"docs": {doc_id: [tags]}, "coverage": {tag: documents}, "untested": [...]}.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

SCALE = re.compile(r"\bin (thousands|millions|billions)\b", re.I)
NON_GAAP = re.compile(r"\bnon[- ]gaap\b|\badjusted (diluted )?(eps|earnings|net income)\b", re.I)
HARD = ("unit_change", "period_ambiguity", "conflicting_figures", "missing_field", "going_concern")


def scales(text: str) -> list[str]:
    seen = []
    for m in SCALE.finditer(text):
        s = m.group(1).lower()
        if s not in seen:
            seen.append(s)
    return seen


def tag(data: Path) -> dict:
    data = Path(data)
    items = json.loads((data / "items.json").read_text())
    gx = json.loads((data / "gold_xbrl.json").read_text()) if (data / "gold_xbrl.json").exists() else {}
    gold = json.loads((data / "gold.json").read_text()) if (data / "gold.json").exists() else {}
    man = (
        json.loads((data / "sample_manifest.json").read_text())
        if (data / "sample_manifest.json").exists()
        else {}
    )
    meta = man.get("meta", {})
    gc_tickers = {p["ticker"] for p in man.get("picks", []) if p.get("case") == "going_concern"}
    texts = {it["doc_id"]: (data / it["file"]).read_text() for it in items}
    by_co: dict[str, set] = {}
    for it in items:
        sc = scales(texts[it["doc_id"]])
        by_co.setdefault(it["company_id"], set()).update(sc[:1])
    docs = {}
    for it in items:
        did, text = it["doc_id"], texts[it["doc_id"]]
        tags = set()
        sc = scales(text)
        tags.add(f"unit:{sc[0]}" if sc else "unit:none_stated")
        if len(sc) > 1 or len(by_co[it["company_id"]]) > 1:
            tags.add("unit_change")
        fye = meta.get(it["ticker"], {}).get("fiscal_year_end")
        if (fye and fye != "1231") or it.get("form") == "10-K":
            tags.add("period_ambiguity")
        if it["kind"] == "release" and NON_GAAP.search(text):
            tags.add("conflicting_figures")
        if any(not v.get("in_text") for v in gx.get(did, {}).values()):
            tags.add("missing_field")
        for r in gold.get(did, []):
            if r.get("status") == "not_stated":
                tags.add("missing_field")
            if r.get("field_id") == "going_concern_language" and str(r.get("value")).lower() == "yes":
                tags.add("going_concern")
        if it["ticker"] in gc_tickers and it["kind"] == "periodic":
            tags.add("going_concern")
        if it.get("cut"):
            tags.add("cut")
        docs[did] = sorted(tags)
    coverage = {}
    for tags in docs.values():
        for t in tags:
            coverage[t] = coverage.get(t, 0) + 1
    out = {
        "docs": docs,
        "coverage": dict(sorted(coverage.items())),
        "untested": [h for h in HARD if not coverage.get(h)],
        "hard_documents": sorted(d for d, t in docs.items() if set(t) & set(HARD)),
    }
    (data / "cases.json").write_text(json.dumps(out, indent=1, sort_keys=True))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="runs/ai/x1_pilot")
    a = ap.parse_args(argv)
    out = tag(Path(a.data))
    print(json.dumps({"coverage": out["coverage"], "untested": out["untested"]}, indent=1))
    if out["untested"]:
        print("These difficult cases are not in the sample; the pilot report lists them as untested.")
    return out


if __name__ == "__main__":
    main()
