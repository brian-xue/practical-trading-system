"""Build the X1 extraction dataset on the owner's machine (EDGAR is not reachable from the cloud).

  SEC_USER_AGENT="Your Name you@example.com" uv run python experiments/ai/x1/build_dataset.py \
      --tickers experiments/ai/x1/sample_tickers.txt --out runs/ai/x1 --seed 20270104

Revision 5.1 (2026-12-30). What it does, all reproducible from the seed and the ticker list:
1. For each ticker it reads SEC's submissions index and draws one 10-Q or 10-K filed between
   --start and --end (seeded), and, where one exists, the earnings release (8-K item 2.02,
   exhibit 99.1) filed within 10 days before it.
2. Each document is converted to text and cut to --max-chars with ``select_text``: the first third
   of the budget from the start, the rest from the first income-statement heading after that, so
   the financial statements are inside the text sent. Each document is its own model item.
3. The whole text sent is scanned for Track A names. A company whose periodic document names one is
   dropped; a release that names one is dropped on its own. Reserve tickers (after "# reserve" in
   the list) replace dropped companies in order until --target companies survive. Revision 5.5: a
   ticker whose CIK is already kept (another share class or a warrant) is skipped as same_issuer.
4. Gold for tagged numeric fields comes from SEC XBRL companyfacts, matched on accession number.
   Revision 5.5: every listed concept is searched and a fact counts only if its context is the
   filing's own period (end date = SEC's reportDate; a year for a 10-K, a quarter for a 10-Q, year
   to date for 10-Q cash flow). Ambiguous fields (several values for that context, or fy/fp that
   disagree with the form and dates) are left out and listed in xbrl_unresolved.json, so a
   prior-year comparative never carries this period's label. A tagged value becomes gold for a
   document only if it can be found in that document's text as sent (``value_in_text``); the rest
   are listed in gold_audit.json, so "found" never means "found somewhere the model was not shown".
   The prompt names the period wanted ("the period from S to E", or "as of E").
5. labels.csv lists the fields XBRL does not tag, per document; the owner fills it in before any
   model run. xbrl_audit.csv lists 15 seeded XBRL gold values for the owner to check against the
   document by hand (XBRL is the baseline as well as the gold, so an independent check is needed).
   relabel.csv repeats the manual rows of 10 seeded documents for a second labelling a week later.
Then `make_gold.py` writes gold.json and `../freeze.py --exp x1` seals it.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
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
INSTANT = {"cash_and_equivalents", "total_debt_long_term", "shares_outstanding"}
# Fields the owner labels, by document kind. fiscal_period comes from XBRL fy/fp (periodic only).
MANUAL_FIELDS = {
    "periodic": ["largest_customer_share", "going_concern_language"],
    "release": ["revenue_guidance_next_period", "guidance_revision"],
}
MANUAL_ASK = {
    "largest_customer_share": "share of total revenue from the single largest customer, in percent "
    "(unit percent)",
    "going_concern_language": "yes or no (always found; no if the document has no such language)",
    "revenue_guidance_next_period": "the company's revenue guidance for its next reported period "
    "(quarter or fiscal year, as the release states; midpoint if a range; unit USD, USD_thousands, "
    "USD_millions or USD_billions); give that period as Q1FY2027 or FY2027",
    "guidance_revision": "raised, lowered, maintained, introduced or withdrawn, versus the prior guidance",
}
STATEMENT_HEAD = re.compile(r"statements? of (consolidated )?(operations|income|earnings)", re.I)


def ticker_list(path: Path) -> tuple[list[str], list[str]]:
    primary, reserve = [], []
    cur = primary
    for line in Path(path).read_text().splitlines():
        s = line.strip()
        if s.lower().startswith("# reserve"):
            cur = reserve
            continue
        if not s or s.startswith("#"):
            continue
        cur.extend(t.upper() for t in s.split())
    return primary, reserve


def ticker_map(read_json=None) -> dict[str, str]:
    data = (read_json or get_json)("https://www.sec.gov/files/company_tickers.json")
    return {v["ticker"].upper(): f"{int(v['cik_str']):010d}" for v in data.values()}


def pick_filing(cik: str, start: str, end: str, rng: random.Random, pin: str = "", *, read_json=None):
    """One seeded 10-Q or 10-K filed in [start, end] and its earnings release. ``pin`` (an accession
    number, from a ``TICKER=ACCESSION`` line) takes that filing instead: the X1 pilot pins the
    going-concern filing its sample procedure found, so the rare case is the document sent."""
    sub = (read_json or get_json)(f"https://data.sec.gov/submissions/CIK{cik}.json")["filings"]["recent"]
    items = sub.get("items", [""] * len(sub["form"]))
    reports = sub.get("reportDate", [""] * len(sub["form"]))
    rows = list(
        zip(
            sub["form"],
            sub["filingDate"],
            sub["accessionNumber"],
            sub["primaryDocument"],
            items,
            reports,
            strict=False,
        )
    )
    periodic = [r for r in rows if r[0] in ("10-Q", "10-K") and start <= r[1] <= end]
    if pin:
        periodic = [r for r in rows if r[0] in ("10-Q", "10-K") and r[2] == pin]
    if not periodic:
        return None, None
    f = rng.choice(sorted(periodic))
    f = (f[0], f[1], f[2], f[3], f[5] or None)  # form, filed, accession, document, period end
    release = None
    for form, date, acc, doc, its, _rep in rows:  # newest first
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
    matches = []
    for it in idx.get("directory", {}).get("item", []):
        n = it["name"].lower()
        if re.search(r"ex(?:hibit)?[._-]?99[._-]?0?1(?!\d)", n) and n.endswith((".htm", ".html", ".txt")):
            matches.append(doc_url(cik, acc, it["name"]))
    return matches[0] if len(matches) == 1 else None


# Revision 5.5: durations, in days, that make a fact the current period's value for each kind of
# filing. A 52/53-week year gives quarters of 91 or 98 days and years of 364 or 371 days.
QUARTER_DAYS = (80, 100)
ANNUAL_DAYS = (350, 380)
YTD_FIELDS = {"operating_cash_flow"}  # a 10-Q cash-flow statement shows year to date only


def _date(s: str):
    from datetime import date

    return date.fromisoformat(s)


def _span(v: dict) -> int | None:
    return (_date(v["end"]) - _date(v["start"])).days if v.get("start") else None


def _period_end(facts: dict, acc: str, report_date: str | None) -> str | None:
    """The filing's own period end: SEC's reportDate when known, else the latest end date of the
    accession's us-gaap facts (comparatives always end earlier; dei cover-page facts are skipped)."""
    if report_date:
        return report_date
    ends = [
        v["end"]
        for concept in facts.get("us-gaap", {}).values()
        for vals in concept.get("units", {}).values()
        for v in vals
        if v.get("accn") == acc
    ]
    return max(ends) if ends else None


def _fy_start(facts: dict, acc: str, end: str) -> tuple[str | None, str]:
    """Revision 5.6: the fiscal-year start of a 10-Q, from the filing's own contexts. It is the
    earliest start of the accession's durations that end at the period end, and it must fit the
    quarter the filing reports (Q2: about two quarters) and, where the prior annual report is in the
    data, fall the day after that year ended. Returns (start or None, reason when None)."""
    starts, fps = set(), set()
    for v in (v for c in facts.get("us-gaap", {}).values() for vs in c.get("units", {}).values() for v in vs):
        if v.get("accn") != acc:
            continue
        if v.get("end") == end and v.get("fp"):
            fps.add(v["fp"])
        if v.get("end") == end and v.get("start") and (_span(v) or 0) < ANNUAL_DAYS[0]:
            starts.add(v["start"])
    if fps == {"FY"}:
        return None, "annual"
    if len(fps) != 1 or next(iter(fps)) not in ("Q1", "Q2", "Q3"):
        return None, f"fiscal quarter unclear (fp {sorted(fps)})"
    n = int(next(iter(fps))[1])
    if not starts:
        return None, "no duration context ends at the period end"
    first = min(starts)
    span = (_date(end) - _date(first)).days
    if not n * QUARTER_DAYS[0] <= span <= n * QUARTER_DAYS[1]:
        return None, f"earliest context starts {first}, which does not fit Q{n}"
    annual_ends = {
        v["end"]
        for c in facts.get("us-gaap", {}).values()
        for vs in c.get("units", {}).values()
        for v in vs
        if v.get("fp") == "FY" and v.get("start") and ANNUAL_DAYS[0] <= (_span(v) or 0) <= ANNUAL_DAYS[1]
    }
    near = {e for e in annual_ends if abs((_date(first) - _date(e)).days) <= 60}
    if near and not any((_date(first) - _date(e)).days == 1 for e in near):
        return None, f"start {first} is not the day after the prior fiscal year ended ({sorted(near)})"
    return first, ""


def _fits(fid: str, v: dict, end: str, form: str, fy_start: str | None = None) -> bool:
    """True when fact ``v`` is the current period's value for field ``fid``: same end date as the
    filing and, for flows, the duration a 10-K (a year) or 10-Q (a quarter; year to date for cash
    flow) reports. Shares outstanding is a cover-page count dated on or after the period end.
    Revision 5.6: a 10-Q's year-to-date flow must start on the fiscal-year start (``_fy_start``);
    before, the longest duration in the filing was taken, which is the quarter when the year-to-date
    fact is missing."""
    if fid == "shares_outstanding":
        return v["end"] >= end
    if v["end"] != end:
        return False
    if fid in INSTANT:
        return not v.get("start")
    span = _span(v)
    if span is None:
        return False
    if form == "10-K" or v.get("fp") == "FY":
        return ANNUAL_DAYS[0] <= span <= ANNUAL_DAYS[1]
    if fid in YTD_FIELDS:
        return fy_start is not None and v.get("start") == fy_start and span < ANNUAL_DAYS[0]
    return QUARTER_DAYS[0] <= span <= QUARTER_DAYS[1]


def _label_ok(v: dict, form: str) -> bool:
    """The filing's fy/fp agree with its form and its period end, including non-calendar years
    (a fiscal year may end in the next calendar year, as at retailers that close in January)."""
    fy, fp = v.get("fy"), v.get("fp")
    if not fy or fp not in ("FY", "Q1", "Q2", "Q3", "Q4"):
        return False
    if (form == "10-K") != (fp == "FY"):
        return False
    year = _date(v["end"]).year
    return year in ((fy, fy + 1) if fp == "FY" else (fy - 1, fy, fy + 1))


def xbrl_select(
    cik: str, acc: str, report_date: str | None = None, form: str | None = None, *, read_json=None
):
    """Gold candidates for one filing and the fields left out, with the reason for each.

    Revision 5.5. Every concept listed for a field is searched, not only the first one that has any
    fact for the accession, because a filing tags last year's comparative under one concept and this
    period under another. A fact counts only if its context is this filing's own period: its end
    date is the period end and its duration is the one the form reports. Several distinct values for
    that context (across concepts or repeated facts) are ambiguous and left out, as is a fact whose
    fy/fp disagree with the form or the dates. Prior-year values therefore never carry this
    period's label."""
    facts = (read_json or get_json)(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")["facts"]
    end = _period_end(facts, acc, report_date)
    out, unresolved = {}, []
    if end is None:
        return out, [{"field_id": "*", "reason": "no us-gaap facts for this accession"}]
    quarterly = (form or "") != "10-K"
    fy_start, fy_why = _fy_start(facts, acc, end) if quarterly else (None, "")
    for fid, (concepts, unit) in XBRL_FIELDS.items():
        found = []
        for c in concepts:
            for tax in ("us-gaap", "dei"):
                vals = facts.get(tax, {}).get(c, {}).get("units", {}).get(unit, [])
                hits = [v for v in vals if v.get("accn") == acc]
                kind = form or (hits[0].get("form") if hits else "") or ""
                found += [(f"{tax}:{c}", v) for v in hits if _fits(fid, v, end, kind, fy_start)]
        if fid == "shares_outstanding" and found:
            latest = max(v["end"] for _, v in found)
            found = [(c, v) for c, v in found if v["end"] == latest]
        if not found:
            ytd = fid in YTD_FIELDS and quarterly and fy_why != "annual"
            why = (
                (f"no year-to-date fact from the fiscal-year start {fy_start}" if fy_start else fy_why)
                if ytd
                else f"no fact for the period ending {end}"
            )
            unresolved.append({"field_id": fid, "reason": why})
            continue
        values = sorted({v["val"] for _, v in found})
        if len(values) > 1:
            unresolved.append(
                {
                    "field_id": fid,
                    "reason": "ambiguous: several values for the current period",
                    "candidates": sorted({f"{c}={v['val']}" for c, v in found}),
                }
            )
            continue
        concept, v = found[0]
        kind = form or v.get("form") or ""
        label_ok = fid == "shares_outstanding" or _label_ok(v, kind)
        out[fid] = {
            "value": v["val"],
            "unit": "USD" if unit in ("USD", "USD/shares") else unit,
            "end": v["end"],
            "start": v.get("start"),
            "fy": v.get("fy") if label_ok else None,
            "fp": v.get("fp") if label_ok else None,
            "concept": concept,
            "period_end": end,
        }
        if not label_ok:
            unresolved.append(
                {"field_id": f"{fid}:period", "reason": "fy/fp disagree with the form or dates"}
            )
    return out, unresolved


def xbrl_facts(cik: str, acc: str, report_date: str | None = None, form: str | None = None) -> dict:
    """The selected facts of ``xbrl_select`` without the list of fields left out."""
    return xbrl_select(cik, acc, report_date, form)[0]


def fiscal_label(facts: dict) -> str | None:
    for f in ("revenue", "net_income", "diluted_eps"):
        v = facts.get(f)
        if v and v.get("fy") and v.get("fp"):
            return f"FY{v['fy']}" if v["fp"] == "FY" else f"{v['fp']}FY{v['fy']}"
    return None


def select_text(text: str, max_chars: int) -> tuple[str, bool]:
    """Whole text if it fits; otherwise the first third of the budget plus a window that starts at
    the first income-statement heading after it (the table of contents names it earlier)."""
    if len(text) <= max_chars:
        return text, False
    head_n = max_chars // 3
    m = next((m for m in STATEMENT_HEAD.finditer(text) if m.start() >= head_n), None)
    start = m.start() if m else head_n
    sep = "\n[...]\n"
    return text[:head_n] + sep + text[start : start + max_chars - head_n - len(sep)], True


def renderings(value: float, field_id: str) -> list[str]:
    """Ways a filing prints a value: whole units, thousands, millions, billions; commas; decimals."""
    v = abs(float(value))
    if field_id == "diluted_eps":
        return [f"{v:.2f}"]
    out = set()
    for scale in (1, 1e3, 1e6, 1e9):
        x = v / scale
        if x < 1:
            continue
        if x >= 100:  # a short integer ("12") would match almost anything; it needs its scale word
            out.add(f"{round(x):,}")
        elif x == int(x) and scale > 1:
            out.add(f"{int(x)} " + {1e3: "thousand", 1e6: "million", 1e9: "billion"}[scale])
        if x < 1e4:
            out.add(f"{x:,.1f}")
            out.add(f"{x:,.2f}")
    return sorted(out)


def value_in_text(value: float, field_id: str, text: str) -> bool:
    for r in renderings(value, field_id):
        if re.search(rf"(?<![\d.,]){re.escape(r)}(?![\d]|,\d)", text):
            return True
    return False


def _ask(fid: str, fact: dict) -> str:
    if fid in INSTANT or not fact.get("start"):
        return f"as of {fact['end']}"
    return f"for the period from {fact['start']} to {fact['end']}"


def main(argv=None, *, source=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", required=True)
    ap.add_argument("--out", default="runs/ai/x1")
    ap.add_argument("--start", default="2025-07-01")
    ap.add_argument("--end", default="2026-06-30")
    ap.add_argument("--seed", type=int, default=20270104)
    ap.add_argument("--max-chars", type=int, default=72_000)  # about 18k tokens, as costed
    ap.add_argument("--target", type=int, default=48)
    ap.add_argument("--audit-n", type=int, default=15)
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    out = Path(a.out)
    (out / "docs").mkdir(parents=True, exist_ok=True)
    read = source.text if source else get
    read_json = source.json if source else get_json
    tmap = ticker_map(read_json) if source else ticker_map()
    primary, reserve = ticker_list(Path(a.tickers))
    items, gold, skipped, xbrl_left_out = [], {}, [], []
    companies, seen_ciks = 0, set()
    for tok in [*primary, *reserve]:
        if companies >= a.target:
            break
        t, _, pin = tok.partition("=")
        if is_track_a(t) or t not in tmap:
            skipped.append({"ticker": t, "reason": "track_a" if is_track_a(t) else "unknown"})
            continue
        cik = tmap[t]
        if cik in seen_ciks:  # revision 5.5: another share class or warrant of a kept issuer
            skipped.append({"ticker": t, "reason": "same_issuer"})
            continue
        f, rel = pick_filing(cik, a.start, a.end, rng, pin, read_json=read_json)
        if f is None:
            skipped.append({"ticker": t, "reason": "no_filing"})
            continue
        url = doc_url(cik, f[2], f[3])
        full = html_to_text(read(url))
        text, cut = select_text(full, a.max_chars)
        if is_track_a(t, text):
            trace = {"url": url, "accession": f[2]} if source else {}
            skipped.append({"ticker": t, "reason": "names_track_a", **trace})
            continue
        facts, unresolved = xbrl_select(cik, f[2], f[4], f[0], read_json=read_json)
        if unresolved:
            xbrl_left_out.append({"ticker": t, "accession": f[2], "fields": unresolved})
        cid = f"{t}-{f[1]}"
        docs = [("periodic", f, text, len(full), cut)]
        if rel:
            u = source.exhibit(cik, rel[2]) if source else exhibit_991(cik, rel[2])
            if u:
                rfull = html_to_text(read(u))
                rtext, rcut = select_text(rfull, a.max_chars)
                if is_track_a(t, rtext):
                    skipped.append(
                        {"ticker": t, "reason": "release_names_track_a", "accession": rel[2], "url": u}
                    )
                else:
                    docs.append(("release", rel, rtext, len(rfull), rcut))
            else:
                skipped.append({"ticker": t, "reason": "no_unique_text_exhibit_99_1", "accession": rel[2]})
        elif source:
            skipped.append({"ticker": t, "reason": "no_2.02_in_window", "periodic_accession": f[2]})
        companies += 1
        seen_ciks.add(cik)
        for kind, src, txt, n_full, was_cut in docs:
            did = f"{cid}-{kind}"
            (out / "docs" / f"{did}.txt").write_text(txt)
            items.append(
                {
                    "doc_id": did,
                    "company_id": cid,
                    "ticker": t,
                    "cik": cik,
                    "kind": kind,
                    "form": src[0],
                    "filed": src[1],
                    "accession": src[2],
                    "source_url": url if kind == "periodic" else u,
                    "report_end": f[4],
                    "periodic_form": f[0],
                    "periodic_accession": f[2],
                    "file": f"docs/{did}.txt",
                    "chars_full": n_full,
                    "chars_sent": len(txt),
                    "cut": was_cut,
                    "reserve": tok in reserve,
                    "pinned": bool(pin),
                }
            )
            g = {}
            for fid, fact in facts.items():
                g[fid] = {**fact, "ask": _ask(fid, fact), "in_text": value_in_text(fact["value"], fid, txt)}
            if kind == "periodic":
                lab = fiscal_label(facts)
                if lab:
                    g["fiscal_period"] = {
                        "value": lab,
                        "unit": None,
                        "ask": "",
                        "in_text": True,
                        "concept": "xbrl:fy/fp",
                    }
            gold[did] = g
    (out / "items.json").write_text(json.dumps(items, indent=1))
    (out / "gold_xbrl.json").write_text(json.dumps(gold, indent=1, sort_keys=True))
    with (out / "labels.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["doc_id", "field_id", "ask", "status", "value", "unit", "period", "quote"])
        for it in items:
            for fld in MANUAL_FIELDS[it["kind"]]:
                w.writerow([it["doc_id"], fld, MANUAL_ASK[fld], "", "", "", "", ""])
    pool = sorted(
        (did, fid, v)
        for did, g in gold.items()
        for fid, v in g.items()
        if v["in_text"] and fid != "fiscal_period"
    )
    with (out / "xbrl_audit.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["doc_id", "field_id", "ask", "xbrl_value", "unit", "concept", "matches(yes|no)", "note"])
        for did, fid, v in random.Random(a.seed + 1).sample(pool, min(a.audit_n, len(pool))):
            w.writerow([did, fid, v["ask"], v["value"], v["unit"], v["concept"], "", ""])
    # Self-agreement: the manual rows of 10 seeded documents, in shuffled order, labelled again a week
    # later without looking at labels.csv. make_gold.py reports agreement once it is filled.
    redo = sorted(random.Random(a.seed + 2).sample([i["doc_id"] for i in items], min(10, len(items))))
    rows = [(it["doc_id"], f) for it in items if it["doc_id"] in redo for f in MANUAL_FIELDS[it["kind"]]]
    random.Random(a.seed + 3).shuffle(rows)
    with (out / "relabel.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["doc_id", "field_id", "ask", "status", "value", "unit", "period", "quote"])
        for did, f in rows:
            w.writerow([did, f, MANUAL_ASK[f], "", "", "", "", ""])
    (out / "skipped.json").write_text(json.dumps(skipped, indent=1))
    (out / "xbrl_unresolved.json").write_text(json.dumps(xbrl_left_out, indent=1))
    n_rel = sum(i["kind"] == "release" for i in items)
    n_res = sum(i["reserve"] for i in items if i["kind"] == "periodic")
    print(
        f"{companies} companies ({n_res} from the reserve), "
        f"{len(items)} documents ({n_rel} releases), {len(skipped)} skipped, "
        f"{sum(len(x['fields']) for x in xbrl_left_out)} XBRL fields left out (xbrl_unresolved.json). "
        "Next: fill labels.csv and xbrl_audit.csv, then run make_gold.py"
    )


if __name__ == "__main__":
    main()
