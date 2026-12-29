"""Build the X1 extraction dataset on the owner's machine (EDGAR is not reachable from the cloud).

  SEC_USER_AGENT="Your Name you@example.com" uv run python experiments/ai/x1/build_dataset.py \
      --tickers experiments/ai/x1/sample_tickers.txt --out runs/ai/x1 --seed 20270104

What it does, all reproducible from the seed and the ticker list:
1. For each ticker it reads SEC's submissions index and draws one 10-Q or 10-K filed between
   --start and --end (seeded), and, where one exists, the earnings release (8-K exhibit 99.1)
   filed within 10 days before it.
2. It converts both to text and keeps them as two documents per company (structured + narrative).
3. Gold for tagged numeric fields comes from SEC XBRL companyfacts, matched on the filing's
   accession number and period end. These are the "structured" fields.
4. It writes labels_template.csv for the fields XBRL does not tag (guidance, guidance revision,
   largest-customer share, going-concern language). The owner fills these in by reading the
   documents BEFORE any model is run; then `make_gold.py` merges both into gold.json and
   `../freeze.py` hashes it into protocol.lock.

Track A companies are excluded at step 1 and any document that names them is dropped.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common_edgar import get, get_json, html_to_text, is_track_a

XBRL_FIELDS = {  # field_id -> (taxonomy concept candidates, unit)
    "revenue": (
        ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
        "USD",
    ),
    "net_income": (["NetIncomeLoss"], "USD"),
    "diluted_eps": (["EarningsPerShareDiluted"], "USD/shares"),
    "operating_cash_flow": (["NetCashProvidedByUsedInOperatingActivities"], "USD"),
    "cash_and_equivalents": (["CashAndCashEquivalentsAtCarryingValue"], "USD"),
    "total_debt_long_term": (["LongTermDebtNoncurrent", "LongTermDebt"], "USD"),
    "shares_outstanding": (["EntityCommonStockSharesOutstanding"], "shares"),
}
MANUAL_FIELDS = [
    "fiscal_period",
    "revenue_guidance_next_period",
    "guidance_revision",
    "largest_customer_share",
    "going_concern_language",
    "segment_with_largest_revenue_change",
]


def ticker_map() -> dict[str, str]:
    data = get_json("https://www.sec.gov/files/company_tickers.json")
    return {v["ticker"].upper(): f"{int(v['cik_str']):010d}" for v in data.values()}


def pick_filing(cik: str, start: str, end: str, rng: random.Random):
    sub = get_json(f"https://data.sec.gov/submissions/CIK{cik}.json")["filings"]["recent"]
    items = sub.get("items", [""] * len(sub["form"]))
    rows = list(
        zip(
            sub["form"],
            sub["filingDate"],
            sub["accessionNumber"],
            sub["primaryDocument"],
            items,
            strict=False,
        )
    )
    periodic = [r for r in rows if r[0] in ("10-Q", "10-K") and start <= r[1] <= end]
    if not periodic:
        return None, None
    f = rng.choice(sorted(periodic))
    release = None
    for form, date, acc, doc, its in rows:  # newest first
        if form == "8-K" and "2.02" in (its or "") and date <= f[1] and _days(date, f[1]) <= 10:
            release = (form, date, acc, doc)
            break
    return f, release


def _days(a: str, b: str) -> int:
    from datetime import date

    return abs((date.fromisoformat(b) - date.fromisoformat(a)).days)


def doc_url(cik: str, acc: str, name: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{name}"


def exhibit_991(cik: str, acc: str) -> str | None:
    idx = get_json(doc_url(cik, acc, "index.json"))
    for it in idx.get("directory", {}).get("item", []):
        n = it["name"].lower()
        if "ex99" in n.replace("-", "").replace("_", "") and n.endswith((".htm", ".html", ".txt")):
            return doc_url(cik, acc, it["name"])
    return None


def xbrl_gold(cik: str, acc: str) -> dict:
    facts = get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")["facts"]
    out = {}
    for fid, (concepts, unit) in XBRL_FIELDS.items():
        for c in concepts:
            for tax in ("us-gaap", "dei"):
                vals = facts.get(tax, {}).get(c, {}).get("units", {}).get(unit, [])
                hit = [v for v in vals if v.get("accn") == acc]
                if hit:
                    # The current period is the one with the latest end date; prior-year comparatives
                    # are tagged with the same accession number, which is the trap X1 tests.
                    v = max(hit, key=lambda v: (v["end"], v.get("start", "")))
                    out[fid] = {
                        "value": v["val"],
                        "unit": "USD" if unit == "USD" else unit,
                        "end": v["end"],
                        "start": v.get("start"),
                        "concept": f"{tax}:{c}",
                    }
                    break
            if fid in out:
                break
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", required=True)
    ap.add_argument("--out", default="runs/ai/x1")
    ap.add_argument("--start", default="2025-07-01")
    ap.add_argument("--end", default="2026-06-30")
    ap.add_argument("--seed", type=int, default=20270104)
    ap.add_argument("--max-chars", type=int, default=72_000)  # about 18k tokens, as costed
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    out = Path(a.out)
    (out / "docs").mkdir(parents=True, exist_ok=True)
    tmap = ticker_map()
    tickers = [
        t.upper()
        for line in Path(a.tickers).read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
        for t in line.split()
    ]
    items, gold, skipped = [], {}, []
    for t in tickers:
        if is_track_a(t) or t not in tmap:
            skipped.append((t, "track_a" if is_track_a(t) else "unknown"))
            continue
        cik = tmap[t]
        f, rel = pick_filing(cik, a.start, a.end, rng)
        if f is None:
            skipped.append((t, "no_filing"))
            continue
        text = html_to_text(get(doc_url(cik, f[2], f[3])))[: a.max_chars]
        if is_track_a(t, text):
            skipped.append((t, "names_track_a"))
            continue
        fid = f"{t}-{f[1]}"
        (out / "docs" / f"{fid}-periodic.txt").write_text(text)
        docs = [f"{fid}-periodic.txt"]
        if rel:
            u = exhibit_991(cik, rel[2])
            if u:
                rtext = html_to_text(get(u))[: a.max_chars]
                if not is_track_a(t, rtext):
                    (out / "docs" / f"{fid}-release.txt").write_text(rtext)
                    docs.append(f"{fid}-release.txt")
        items.append(
            {"filing_id": fid, "ticker": t, "form": f[0], "filed": f[1], "accession": f[2], "docs": docs}
        )
        gold[fid] = xbrl_gold(cik, f[2])
    (out / "items.json").write_text(json.dumps(items, indent=1))
    (out / "gold_xbrl.json").write_text(json.dumps(gold, indent=1, sort_keys=True))
    with (out / "labels_template.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["filing_id", "field_id", "status(found|not_stated)", "value", "unit", "period", "quote"])
        for it in items:
            for fld in MANUAL_FIELDS:
                w.writerow([it["filing_id"], fld, "", "", "", "", ""])
    (out / "skipped.json").write_text(json.dumps(skipped))
    print(f"{len(items)} filings, {len(skipped)} skipped; fill labels_template.csv, then run freeze_gold.py")


if __name__ == "__main__":
    main()
