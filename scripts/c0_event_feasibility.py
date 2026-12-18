"""Track C feasibility (C-0): how many events of each kind exist, how well they are dated, and
whether the surprise and insider measures can be built point in time.

Pipeline measurements only. No price or return is read, so nothing here is a trial. Fixed in
docs/prereg/C0_EVENT_FEASIBILITY.md before the first run.

Usage:  python scripts/c0_event_feasibility.py
Needs SEC_USER_AGENT in .env. Uses S&P 500 member companies from the XBRL CIK map and, for
2006-2021 only (nothing from the locked 2022-2026 window):
- 8-K item families from the submissions JSON (cached in data/raw/edgar from H-4 and A-1);
- a fixed-seed sample of 200 item 5.02 filings, read to see how often the text says who left;
- open-market insider trades from the quarterly Form 3/4/5 data sets (cached), with the
  routine / opportunistic split and purchase clusters;
- standardised unexpected earnings from first-reported XBRL diluted EPS, and the gap between
  the earnings 8-K and the 10-Q or 10-K that carries the XBRL value.
Writes reports/c0/event_feasibility__<snapshot>.json (counts only).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
from _env import load_env, redact

from pts.data import edgar, eightk, insider, xbrl
from pts.data.checks import expected_sessions
from pts.data.sec_events import submissions_frame
from pts.data.store import load_snapshot, resolve_snapshot
from pts.features import event_dependence as dep
from pts.features import power, surprise
from pts.text import filings
from pts.text import sections_v1 as sections  # pinned: C-0/C-1 used parser v1 (B-0 Amendment 6)

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "edgar"
STORE = ROOT / "data" / "raw" / "edgar_8k"
OUT = ROOT / "reports" / "c0"
EVENT_START = pd.Timestamp("2009-01-01")
HISTORY_START = pd.Timestamp("2006-01-01")
END = pd.Timestamp("2021-12-31")
SEED = 20261217
# planning assumption (not estimated here): s.d. of a 21-session abnormal return per S&P 500 event,
# and a variance inflation for events that share dates
SIGMA_21D = 0.08
CLUSTER_INFLATION = 1.5

# Item 5.02 rule classifier, revision 2 (C-0 Amendment 2). Revision 1 searched the first 20,000
# characters of the whole filing, so the item's own heading ("Departure of Directors or Certain
# Officers ...") matched every 5.02 filing as a departure. Revision 2 reads only the item's body,
# with the heading removed, and judges each sentence on its own.
ITEM_502 = re.compile(r"item\s*5\.02\b", re.I)
NEXT_ITEM = re.compile(r"\n\s*(?:item\s*\d{1,2}\.\d{2}\b|signatures?\b)", re.I)
HEADING_502 = re.compile(
    r"^[\s.:;\-]*departure of directors or (?:certain |principal )*officers.*?"
    r"compensatory arrangements of certain officers[\s.:;]*",
    re.I | re.S,
)
DEPART = re.compile(
    r"\b(?:resign(?:ed|s|ation)?|retire(?:d|s|ment)?\b(?!\s+(?:plan|benefit|savings|income|account|program))"
    r"|step(?:s|ped|ping)? down|will not (?:stand|seek)|not to stand|decided not to stand"
    r"|depart(?:s|ed|ure)?|terminat(?:ed|ion of) (?:his|her|their|the) employment"
    r"|separat(?:ed|ion) from)",
    re.I,
)
# "named executive officers" is the proxy-statement term for the paid officers, not an appointment
APPOINT = re.compile(
    r"\b(?:appoint(?:ed|s|ment)?|elect(?:ed|s)?|named\b(?!\s+executive)|promot(?:ed|ion))\b", re.I
)
TOP_ROLE = re.compile(
    r"\b(?:chief executive officer|chief financial officer|ceo|cfo|principal executive officer"
    r"|principal financial officer)\b",
    re.I,
)
SENTENCE = re.compile(r"(?<=[.;])\s+(?=[A-Z(])")


def item_502_body(text: str, limit: int = 8000) -> str:
    m = ITEM_502.search(text)
    if not m:
        return ""
    rest = text[m.end() :]
    nxt = NEXT_ITEM.search(rest)
    body = rest[: nxt.start()] if nxt else rest
    body = HEADING_502.sub("", body[:600], count=1) + body[600:]
    return body.strip()[:limit]


def classify_502(text: str) -> str:
    """Label from the Item 5.02 body: a departure (any sentence that says someone leaves) beats an
    appointment; 'top' when that sentence names the CEO or CFO role."""
    body = item_502_body(text)
    if not body:
        return "no_item_body"
    sents = [s for s in SENTENCE.split(body.replace("\n", " ")) if s.strip()]
    dep = [s for s in sents if DEPART.search(s)]
    if dep:
        return "top_departure" if any(TOP_ROLE.search(s) for s in dep) else "other_departure"
    app = [s for s in sents if APPOINT.search(s)]
    if app:
        return "top_appointment" if any(TOP_ROLE.search(s) for s in app) else "other_appointment"
    return "compensation_or_other"


def classify_502_v1(text: str) -> str:
    """Revision 1, kept so the old labels can be reproduced and compared."""
    low = text[:20000]
    top = bool(re.search(r"\b(chief executive officer|chief financial officer|ceo|cfo)\b", low, re.I))
    old_depart = r"\b(resign\w*|retire\w*|terminat\w*|depart\w*|step(?:ping|ped)? down|will not stand)\b"
    if re.search(old_depart, low, re.I):
        return "top_departure" if top else "other_departure"
    if re.search(r"\b(appoint\w*|elect\w*|named|promot\w*)\b", low, re.I):
        return "top_appointment" if top else "other_appointment"
    return "unclear"


def fetch_text(r, store, client) -> str:
    doc = str(r.primary_document or "")
    ext = (doc.rsplit(".", 1)[-1].lower() if "." in doc else "bin")[:8]
    raw = store.get(r.cik, r.accession, ext)
    if raw is None:
        url = filings.document_url(r.cik, r.accession, doc)
        raw = client.get(url).content
        store.put(r.cik, r.accession, ext, raw, url)
    return sections.filing_text(raw)


def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    if n == 0:
        return [float("nan"), float("nan")]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


def sample_502(orig: pd.DataFrame, n: int) -> pd.DataFrame:
    """The fixed-seed sample of the first run (C-0 prereg step 2): unchanged by the audit."""
    p = orig[orig["management_change"]]
    rng = np.random.default_rng(SEED)
    return p.iloc[sorted(rng.choice(len(p), size=min(n, len(p)), replace=False))] if len(p) else p


def reserve_502(orig: pd.DataFrame, used: set[str], n: int = 30) -> pd.DataFrame:
    """A fresh fixed-seed sample of 5.02 filings outside the 200, kept unread. It is used only if
    the classifier is revised after the hand read (audit item 3), so the revision is judged on
    filings that did not shape it."""
    p = orig[orig["management_change"] & ~orig["accession"].isin(used)]
    rng = np.random.default_rng(SEED + 5021)
    return p.iloc[sorted(rng.choice(len(p), size=min(n, len(p)), replace=False))] if len(p) else p


HAND_LABELS = (
    "top_departure",
    "other_departure",
    "top_appointment",
    "other_appointment",
    "compensation_or_other",
    "no_item_body",
    "ambiguous",
)


def item502_block(orig: pd.DataFrame, store, client, n: int, spot_n: int = 30) -> tuple[dict, str, str]:
    """Labels for the fixed-seed sample of item 5.02 filings (revisions 1 and 2), a blind sheet of
    ``spot_n`` of them for the hand read (no rule label shown), and an empty label file. The rule
    labels for the sheet are written to a separate predictions file, read only after the hand
    labels are fixed (scripts/c0_score_502.py)."""
    pick = sample_502(orig, n)
    rows, read_fail = [], 0
    for r in pick.itertuples(index=False):
        try:
            text = fetch_text(r, store, client)
            rows.append(
                {
                    "cik": int(r.cik),
                    "accession": r.accession,
                    "filing_date": str(pd.Timestamp(r.filing_date).date()),
                    "label": classify_502(text),
                    "label_v1": classify_502_v1(text),
                    "body": item_502_body(text),
                }
            )
        except Exception:
            read_fail += 1
    lab = pd.DataFrame(rows)
    rng2 = np.random.default_rng(SEED + 502)
    spot_idx = sorted(rng2.choice(len(lab), size=min(spot_n, len(lab)), replace=False)) if len(lab) else []
    lines = [
        "# Item 5.02 blind hand-read sheet (C-0 Amendment 3)",
        "",
        "Public SEC 8-K text: the whole Item 5.02 body as the classifier reads it (up to 8,000",
        "characters). No rule label is shown. Write one primary label per filing in the label file",
        "(item502_hand_labels__<snapshot>.csv), before opening the predictions file.",
        "",
        "Primary label, by the event the filing reports (not events it only mentions as history):",
        "- top_departure: the CEO or CFO (or principal executive / financial officer) leaves, or will",
        "  leave, that role. Wins over everything else in the filing.",
        "- other_departure: any other officer or director leaves (no CEO or CFO departure).",
        "- top_appointment: a CEO or CFO is appointed or elected, and nobody leaves.",
        "- other_appointment: another officer or director is appointed or elected, and nobody leaves.",
        "- compensation_or_other: pay, plans, agreements or anything else.",
        "- no_item_body: the excerpt is empty or is not Item 5.02.",
        "- ambiguous: the text does not settle the primary label (counts as a disagreement).",
        "Flags (yes/blank): mixed (a departure and an appointment), succession (a planned handover",
        "announced in advance), negation (a sentence that says someone is NOT leaving), retrospective",
        "(a departure mentioned only as past history), multiple (several people), interim.",
        "",
    ]
    for k, i in enumerate(spot_idx, 1):
        r = lab.iloc[i]
        excerpt = " ".join(str(r["body"]).split())
        lines += [f"## {k}. cik {r['cik']} {r['accession']} filed {r['filing_date']}", "", f"> {excerpt}", ""]
    template = (
        "n,accession,primary_label,mixed,succession,negation,retrospective,multiple,interim,notes,"
        "reviewer,reviewer_type\n"
    )
    template += "".join(f"{k},{lab.iloc[i]['accession']},,,,,,,,,,\n" for k, i in enumerate(spot_idx, 1))
    reserve = reserve_502(orig, set(pick["accession"]))
    top = int((lab["label"] == "top_departure").sum()) if len(lab) else 0
    report = {
        "sampled": len(pick),
        "sample_fingerprint": hashlib.sha256(",".join(pick["accession"]).encode()).hexdigest()[:16],
        "read_failures": read_fail,
        "classes": lab["label"].value_counts().to_dict() if len(lab) else {},
        "classes_revision_1": lab["label_v1"].value_counts().to_dict() if len(lab) else {},
        "no_item_body_share": round(float((lab["label"] == "no_item_body").mean()), 4) if len(lab) else None,
        "top_departure_share_rule": round(top / len(lab), 4) if len(lab) else None,
        "top_departure_share_wilson_95": wilson(top, len(lab)),
        "projected_top_departures_2009_2021": {
            "filings_5_02": int(orig["management_change"].sum()),
            "point": round(top / len(lab) * int(orig["management_change"].sum())) if len(lab) else None,
            "wilson_95": [round(x * int(orig["management_change"].sum())) for x in wilson(top, len(lab))]
            if len(lab)
            else None,
            "note": "rule labels on 200 filings, before the hand read validates the rule",
        },
        "blind_sheet": [{"n": k, "accession": lab.iloc[i]["accession"]} for k, i in enumerate(spot_idx, 1)],
        "reserve_sample": {
            "seed": SEED + 5021,
            "accessions": list(reserve["accession"]),
            "use": "only if the classifier is revised after the hand read; never read before that",
        },
    }
    predictions = {
        "note": "rule labels for the blind sheet; open only after the hand labels are written",
        "labels": [
            {
                "n": k,
                "accession": lab.iloc[i]["accession"],
                "rule": lab.iloc[i]["label"],
                "rule_v1": lab.iloc[i]["label_v1"],
            }
            for k, i in enumerate(spot_idx, 1)
        ],
    }
    report["_predictions"] = predictions
    return report, "\n".join(lines) + "\n", template


def classify_all_502(orig: pd.DataFrame, store, client) -> pd.DataFrame:
    """Rule label for every item 5.02 filing (about 15,500 documents, cached after the first run)."""
    p = orig[orig["management_change"]]
    rows = []
    for i, r in enumerate(p.itertuples(index=False), 1):
        try:
            label = classify_502(fetch_text(r, store, client))
        except Exception:
            label = "read_failure"
        rows.append({"accession": r.accession, "rule": label})
        if i % 1000 == 0:
            print(f"  5.02 filings classified {i}/{len(p)}", flush=True)
    return p.merge(pd.DataFrame(rows), on="accession", how="left")


def member_at(cmap: pd.DataFrame, cik: int, d: pd.Timestamp) -> bool:
    m = cmap[cmap["cik"] == cik]
    return bool(((m["start"] <= d) & (m["end"].isna() | (m["end"] >= d))).any())


def mde(n: int) -> float | None:
    return round(2.8 * SIGMA_21D * CLUSTER_INFLATION / math.sqrt(n), 4) if n > 0 else None


def member_years(cmap: pd.DataFrame) -> pd.DataFrame:
    """(cik, year) for each calendar year 2009-2021 a company was an S&P 500 member all year."""
    rows = []
    for r in cmap.itertuples(index=False):
        end = r.end if pd.notna(r.end) else END
        for y in range(max(r.start.year, EVENT_START.year), min(end.year, END.year) + 1):
            if r.start <= pd.Timestamp(y, 1, 1) and end >= pd.Timestamp(y, 12, 31):
                rows.append((int(r.cik), y))
    return pd.DataFrame(sorted(set(rows)), columns=["cik", "year"])


def asset_quintiles(facts: pd.DataFrame, events: pd.DataFrame) -> pd.Series:
    """Quintile (1-5, within the event year) of the last total assets filed before each event."""
    a = facts[facts["tag"] == "Assets"][["cik", "filed", "val"]].dropna().rename(columns={"val": "value"})
    a = a.assign(filed=pd.to_datetime(a["filed"]).astype("datetime64[ns]")).sort_values("filed")
    e = events.assign(_i=range(len(events)), filing_date=events["filing_date"].astype("datetime64[ns]"))
    e = e.sort_values("filing_date")
    m = pd.merge_asof(
        e,
        a,
        left_on="filing_date",
        right_on="filed",
        by="cik",
        direction="backward",
        allow_exact_matches=False,
    )
    m["year"] = m["filing_date"].dt.year
    m["q"] = m.groupby("year")["value"].transform(
        lambda v: pd.qcut(v.rank(method="first"), 5, labels=False) + 1 if v.notna().sum() >= 5 else np.nan
    )
    return m.sort_values("_i")["q"].fillna(0).astype(int).reset_index(drop=True)


def load_context(facts_snapshot: str) -> dict:
    load_env()
    client = edgar.SecClient(os.getenv("SEC_USER_AGENT", ""), RAW, per_second=5.0)
    fman, fds = load_snapshot(resolve_snapshot(facts_snapshot))
    cmap = fds["xbrl_cik_map"]
    for c in ("start", "end"):
        cmap[c] = pd.to_datetime(cmap[c])
    cmap = cmap[(cmap["universe"] == "sp500") & cmap["cik"].notna()].assign(
        cik=lambda d: d["cik"].astype(int)
    )
    return {
        "client": client,
        "fman": fman,
        "fds": fds,
        "cmap": cmap,
        "ciks": sorted(set(cmap["cik"])),
        "sessions": expected_sessions(HISTORY_START, END + pd.Timedelta(days=15)),
    }


def load_8k(ctx: dict) -> tuple[pd.DataFrame, list, dict, dict]:
    """Every 8-K of a member company filed 2009-2021 (cached submissions JSON), with the acceptance
    time read the way that matches EDGAR's filing dates (audit item 4: the first run read it as
    Eastern; Stage 1 H-4 measured UTC)."""
    client, cmap = ctx["client"], ctx["cmap"]
    evs, fails, sic_now = [], [], {}
    for i, cik in enumerate(ctx["ciks"], 1):
        try:
            objs = client.submissions(cik)
            subs = submissions_frame(objs)
            sic_now[cik] = objs[0].get("sic") if objs else None
        except Exception as exc:
            fails.append({"cik": cik, "error": type(exc).__name__, "detail": redact(str(exc))[:100]})
            continue
        evs.append(eightk.eightk_events(subs, cik))
        if i % 100 == 0:
            print(f"  submissions {i}/{len(ctx['ciks'])}", flush=True)
    ev = pd.concat(evs, ignore_index=True)
    ev = ev[(ev["filing_date"] >= EVENT_START) & (ev["filing_date"] <= END)]
    ev["member"] = [member_at(cmap, c, d) for c, d in zip(ev["cik"], ev["filing_date"], strict=False)]
    ev = ev[ev["member"]].copy()
    bdays = edgar.edgar_business_days(EVENT_START - pd.Timedelta(days=10), END + pd.Timedelta(days=30))
    chosen, match = edgar.choose_acceptance_reading(ev["acceptance_raw"], ev["filing_date"], bdays)
    reading = {"used": chosen or "eastern", "filing_date_match": match, "min_match": 0.95}
    if chosen is None:
        reading["warning"] = "neither reading matches 95% of filing dates; Eastern kept, timing unreliable"
    ev["acceptance_local"] = edgar.acceptance_local(ev["acceptance_raw"], reading["used"])
    return ev, fails, sic_now, reading


def insider_events(ctx: dict) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Open-market trades 2006-2021 (cached quarterly Form 3/4/5 sets): all trades, member purchases
    2009-2021, opportunistic purchases and purchase clusters."""
    client, cmap, ciks = ctx["client"], ctx["cmap"], ctx["ciks"]
    trades = []
    for y, q in edgar.quarters(HISTORY_START, END):
        try:
            tables = edgar.read_form345_zip(client.form345(y, q))
        except Exception as exc:
            print(f"  form345 {y}q{q}: skipped ({type(exc).__name__})", flush=True)
            continue
        trades.append(insider.open_market_trades(tables, ciks))
    tr = pd.concat(trades, ignore_index=True)
    tr = tr[tr["filing_date"] <= END]
    tr["class"] = insider.label_trades(tr)
    tr["year"] = tr["filing_date"].dt.year
    buys = tr[(tr["code"] == "P") & (tr["filing_date"] >= EVENT_START)]
    buys = buys[
        [member_at(cmap, c, d) for c, d in zip(buys["issuer_cik"], buys["filing_date"], strict=False)]
    ]
    opp = buys[buys["class"] == "opportunistic"]
    clusters = insider.purchase_clusters(tr[tr["filing_date"] >= EVENT_START])
    clusters = clusters[
        [member_at(cmap, c, d) for c, d in zip(clusters["issuer_cik"], clusters["event_date"], strict=False)]
    ]
    return tr, buys, opp, clusters


def sue_frame(ctx: dict) -> pd.DataFrame:
    """SUE from first-reported XBRL diluted EPS for member companies, filed 2009-2021."""
    facts, cmap, ciks = ctx["fds"]["xbrl_facts"], ctx["cmap"], ctx["ciks"]
    eps = facts[(facts["tag"] == "EarningsPerShareDiluted") & facts["cik"].isin(ciks)]
    fr = xbrl.first_reported(eps)
    fr = fr.sort_values(["filed", "accn"]).drop_duplicates(["cik", "start", "end"])
    s = surprise.sue(surprise.quarterly(fr))
    s = s[(s["filed"] >= EVENT_START) & (s["filed"] <= END)]
    s["member"] = [member_at(cmap, c, d) for c, d in zip(s["cik"], s["filed"], strict=False)]
    return s[s["member"]].copy()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--sample-502", type=int, default=200)
    ap.add_argument("--store", default=str(STORE))
    ap.add_argument("--report-dir", default=str(OUT))
    ap.add_argument("--skip-form345", action="store_true", help="tests only")
    ap.add_argument(
        "--only-502", action="store_true", help="redo only the item 5.02 sample (Amendment 2) and stop"
    )
    ap.add_argument(
        "--all-502",
        action="store_true",
        help="also classify every item 5.02 filing (Amendment 3; ~15,500 documents)",
    )
    a = ap.parse_args(argv)
    ctx = load_context(a.facts_snapshot)
    client, fman, fds, cmap, ciks, sessions = (
        ctx["client"],
        ctx["fman"],
        ctx["fds"],
        ctx["cmap"],
        ctx["ciks"],
        ctx["sessions"],
    )
    print(f"{len(ciks)} S&P 500 companies from {fman['snapshot_id']}", flush=True)
    ev, fails, sic_now, reading = load_8k(ctx)
    first = edgar.first_tradable_session(
        ev["acceptance_local"], sessions, close_hours=edgar.session_close_hours(sessions)
    )
    ev["after_close"] = first > ev["acceptance_local"].dt.normalize()
    ev["year"] = ev["filing_date"].dt.year
    orig = ev[~ev["is_amendment"]]
    fam_stats = {}
    for fam in eightk.FAMILIES:
        g = orig[orig[fam]]
        fam_stats[fam] = {
            "events": len(g),
            "companies": int(g["cik"].nunique()),
            "by_year": g.groupby("year").size().to_dict(),
            "with_earnings_share": round(float(g["earnings"].mean()), 3) if len(g) else None,
            "after_close_share": round(float(g["after_close"].mean()), 3) if len(g) else None,
            "min_detectable_21d_car": mde(len(g)),
        }
    eightk_report = {
        "filings": len(ev),
        "amendment_share": round(float(ev["is_amendment"].mean()), 4),
        "items_blank_share": round(float(orig["items_blank"].mean()), 4),
        "acceptance_missing_share": round(float(ev["acceptance_local"].isna().mean()), 4),
        "after_close_share": round(float(orig["after_close"].mean()), 4),
        "multi_item_share": round(float((orig["n_items"] > 2).mean()), 4),
        "earnings_8k": int(orig["earnings"].sum()),
        "families": fam_stats,
        "failures": fails[:20],
    }

    # ---- dependence among events (counts only; correlations are assumptions)
    sess_idx = pd.DatetimeIndex(sessions).normalize()
    orig = orig.assign(first=first.loc[orig.index])
    orig = orig.dropna(subset=["first"])
    orig = orig.assign(session=sess_idx.searchsorted(pd.DatetimeIndex(orig["first"]).normalize()))
    orig["month"] = orig["filing_date"].dt.to_period("M")
    orig["division"] = orig["cik"].map(lambda c: dep.sic_division(sic_now.get(c)))
    assets = asset_quintiles(fds["xbrl_facts"], orig[["cik", "filing_date"]])
    orig["size_quintile"] = assets.to_numpy()
    families = [*eightk.FAMILIES, "earnings"]
    dependence = {}
    for fam in families:
        g = orig[orig[fam]]
        dependence[fam] = {
            "profile": dep.dependence_profile(g, sigma=SIGMA_21D),
            "sector_current_sic": dep.concentration(g["division"]),
            "size_quintile_by_assets": dep.concentration(g["size_quintile"].astype(str)),
        }
    eightk_report["dependence"] = dependence
    eightk_report["simultaneous_with_earnings_8k"] = dep.simultaneity(orig, list(eightk.FAMILIES))
    eightk_report["timestamps"] = dep.timestamp_quality(ev, sess_idx)
    eightk_report["missing_events"] = dep.missing_events(orig, member_years(cmap))
    eightk_report["submissions_fetch_failures"] = len(fails)

    eightk_report["acceptance_time_reading"] = reading

    # ---- what item 5.02 text says (fixed-seed sample; blind sheet, Amendment 3)
    store = filings.TextStore(Path(a.store))
    item502, sheet_md, template = item502_block(orig, store, client, a.sample_502)
    out = Path(a.report_dir)
    out.mkdir(parents=True, exist_ok=True)
    snap = fman["snapshot_id"]
    (out / f"item502_blind_sheet__{snap}.md").write_text(sheet_md)
    (out / f"item502_predictions__{snap}.json").write_text(
        json.dumps(item502.pop("_predictions"), indent=1, default=str)
    )
    labels = out / f"item502_hand_labels__{snap}.csv"
    if not labels.exists():  # never overwrite a hand read
        labels.write_text(template)
    if a.all_502:
        allp = classify_all_502(orig, store, client)
        top = allp[allp["rule"] == "top_departure"]
        item502["all_filings"] = {
            "filings": len(allp),
            "read_failures": int((allp["rule"] == "read_failure").sum()),
            "classes": allp["rule"].value_counts().to_dict(),
            "top_departures_by_year": top.groupby(top["filing_date"].dt.year).size().to_dict(),
            "note": "rule labels; valid for C-1 only if the blind hand read passes (>= 25 of 30)",
        }
        (out / f"item502_all_labels__{snap}.csv").write_text(
            allp[["cik", "accession", "filing_date", "rule"]].to_csv(index=False)
        )
    if a.only_502:
        path = out / f"item502__{snap}.json"
        path.write_text(json.dumps(item502, indent=1, default=str))
        print(
            json.dumps(
                {k: v for k, v in item502.items() if k not in ("blind_sheet", "reserve_sample")}, indent=1
            )
        )
        print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name}")
        print(f"blind sheet: reports/c0/item502_blind_sheet__{snap}.md; labels go in {labels.name}")
        return 0

    # ---- insider trades
    ins_report = {"skipped": True}
    if not a.skip_form345:
        tr, buys, opp, clusters = insider_events(ctx)
        opp_events = opp.groupby(["issuer_cik", "filing_date"]).size()
        sess_idx = pd.DatetimeIndex(sessions).normalize()

        def _ev(cik, dates):
            d = pd.DataFrame({"cik": cik, "date": pd.to_datetime(dates)})
            # filing date known only to the day: usable from the next session
            d["session"] = sess_idx.searchsorted(d["date"].dt.normalize(), side="right")
            d["month"] = d["date"].dt.to_period("M")
            return d

        oe = opp_events.reset_index()
        ins_dependence = {
            "opportunistic": dep.dependence_profile(
                _ev(oe["issuer_cik"].to_numpy(), oe["filing_date"].to_numpy()), sigma=SIGMA_21D
            ),
            "clusters": dep.dependence_profile(
                _ev(clusters["issuer_cik"].to_numpy(), clusters["event_date"].to_numpy()), sigma=SIGMA_21D
            ),
        }
        ins_report = {
            "trades": len(tr),
            "purchases_2009_2021_members": len(buys),
            "purchase_class_share": buys["class"].value_counts(normalize=True).round(4).to_dict(),
            "all_trade_class_share": tr.loc[tr["filing_date"] >= EVENT_START, "class"]
            .value_counts(normalize=True)
            .round(4)
            .to_dict(),
            "opportunistic_purchase_events": len(opp_events),
            "opportunistic_purchase_events_by_year": opp.groupby("year")["issuer_cik"].nunique().to_dict(),
            "officer_share_of_opportunistic_buys": round(float(opp["officer"].mean()), 3)
            if len(opp)
            else None,
            "purchase_clusters": len(clusters),
            "purchase_clusters_by_year": clusters.groupby(clusters["event_date"].dt.year).size().to_dict(),
            "min_detectable_21d_car": {"opportunistic": mde(len(opp_events)), "clusters": mde(len(clusters))},
            "dependence": ins_dependence,
            "rule_10b5_1_flag": "not in the data sets before April 2023, so unavailable for 2009-2021",
        }

    # ---- earnings surprise from XBRL
    s = sue_frame(ctx)
    earn = orig[orig["earnings"]][["cik", "acceptance_local", "filing_date"]].dropna(
        subset=["acceptance_local"]
    )
    gaps = []
    for cik, g in s.groupby("cik"):
        e = earn[earn["cik"] == cik]["filing_date"].sort_values().to_numpy()
        for fdate in g["filed"].to_numpy():
            j = np.searchsorted(e, fdate, side="right") - 1
            if j >= 0:
                gap = (fdate - e[j]) / np.timedelta64(1, "D")
                gaps.append(gap if gap <= 75 else np.nan)
            else:
                gaps.append(np.nan)
    gaps = pd.Series(gaps, dtype=float)
    sue_report = {
        "quarters": len(s),
        "derived_q4_share": round(float(s["derived"].mean()), 4) if len(s) else None,
        "sue_available_share": round(float(s["sue"].notna().mean()), 4) if len(s) else None,
        "sue_available_by_year": s.groupby(s["filed"].dt.year)["sue"]
        .apply(lambda x: round(float(x.notna().mean()), 3))
        .to_dict(),
        "gap_days_from_earnings_8k_to_xbrl_filing": {
            "matched_share": round(float(gaps.notna().mean()), 4) if len(gaps) else None,
            "median": float(gaps.median()) if gaps.notna().any() else None,
            "p90": float(gaps.quantile(0.9)) if gaps.notna().any() else None,
            "same_day_share": round(float((gaps == 0).mean()), 4) if len(gaps) else None,
        },
        # two tails of n/10 each, a difference of two means (audit item 1; the first run used the
        # one-sample formula on n/5 and printed half the true value)
        "min_detectable_21d_spread_top_vs_bottom_decile": round(
            power.mde_two_sample(
                int(s["sue"].notna().sum() / 10),
                int(s["sue"].notna().sum() / 10),
                SIGMA_21D,
                inflation=CLUSTER_INFLATION,
            ),
            4,
        )
        if s["sue"].notna().sum() >= 20
        else None,
    }
    sv = s[s["sue"].notna()]
    if len(sv):
        sd = pd.DataFrame({"cik": sv["cik"].to_numpy(), "date": pd.to_datetime(sv["filed"]).to_numpy()})
        sd["session"] = pd.DatetimeIndex(sessions).normalize().searchsorted(sd["date"], side="right")
        sd["month"] = sd["date"].dt.to_period("M")
        sue_report["dependence"] = dep.dependence_profile(sd, sigma=SIGMA_21D)

    report = {
        "purpose": "feasibility (no prices or returns read; not a trial)",
        "prereg": "docs/prereg/C0_EVENT_FEASIBILITY.md",
        "facts_snapshot": fman["snapshot_id"],
        "window": {
            "events": [str(EVENT_START.date()), str(END.date())],
            "insider_history_from": str(HISTORY_START.date()),
        },
        "power_assumptions": {
            "sigma_21d_abnormal": SIGMA_21D,
            "cluster_inflation": CLUSTER_INFLATION,
            "z": 2.8,
        },
        "eightk": eightk_report,
        "item_502_text": item502,
        "insider": ins_report,
        "earnings_surprise": sue_report,
    }
    out = Path(a.report_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"event_feasibility__{fman['snapshot_id']}.json"
    path.write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps(report, indent=1, default=str)[:6000])
    print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
