"""Provisional diagnostic rows, kept separate from make_gold and the acceptance tests."""

from __future__ import annotations

import re
from collections import Counter, defaultdict

import evidence
import select_sample as select
import tag_cases
from common_edgar import html_to_text
from costing import message
from edgar_cache import sha

from pts.ai_eval.scoring import GoldField, score_field

build = select._x1_build_dataset()
HIDDEN = re.compile(r"<ix:(header|hidden)\b[^>]*>.*?</ix:\1\s*>", re.S | re.I)


def history(facts, acc, fid):
    concepts, _unit = build.XBRL_FIELDS[fid]
    return [
        {"concept": f"{tax}:{concept}", "unit": u, **v}
        for tax in ("us-gaap", "dei")
        for concept in concepts
        for u, values in facts.get(tax, {}).get(concept, {}).get("units", {}).items()
        for v in values
        if v.get("accn") == acc
    ]


def period_label(f):
    if f.get("fp") and f.get("fy"):
        return ("FY" if f["fp"] == "FY" else f["fp"] + "FY") + str(f["fy"])
    return None


def structured_state(f, contexts, why, unit):
    if f:
        return "selected" if period_label(f) else "invalid_fiscal_label"
    if not contexts:
        return "no_tag_for_accession"
    if not any(r["unit"] == unit for r in contexts):
        return "other_unit"
    if why.startswith("ambiguous"):
        return "multiple_current_values"
    return "context_rejected"


def assess(fid, f, contexts, why, text, full, visible, tables, full_tables):
    state = structured_state(f, contexts, why, build.XBRL_FIELDS[fid][1])
    check = evidence.compare(tables, f)
    long_check = evidence.compare(full_tables, f)
    row = {
        "xbrl": state,
        "reason": why,
        "table_check": check,
        "full_table_check": long_check,
        "contexts": contexts,
        "candidate": f,
        "sent_table_rows": tables,
        "verified": False,
        "full_table_rows": full_tables,
        "rendering": "no_candidate",
        "eligible": False,
    }
    if not f:
        row["review"] = "unresolved" if not tables and not contexts else "verify"
        row["issue"] = state
        return row
    variants = build.renderings(f["value"], fid)
    short = evidence.matching_rendering(text, variants)
    long = evidence.matching_rendering(full, variants)
    seen = evidence.matching_rendering(visible, variants)
    row["rendering"] = "in_input" if short else "cut_only" if long else "not_detected"
    row["input_span"] = evidence.snippet(text, short.start()) if short else None
    row["full_span"] = evidence.snippet(full, long.start()) if long else None
    row["eligible"] = bool(f["in_text"] and period_label(f))
    row["ask"] = f["ask"]
    if state != "selected":
        issue = state
    elif not short and check == "exact_table_match":
        issue = "rendering_search_miss"
    elif long and not seen:
        issue = "hidden_markup_only"
    elif not short:
        issue = "truncation" if long else "no_recognized_rendering"
    elif check != "exact_table_match" and long_check == "exact_table_match" and len(full) > len(text):
        issue = "table_lost_despite_number_hit"
    elif check != "exact_table_match":
        issue = check
    elif long_check != "exact_table_match":
        issue = "full_text_" + long_check
    else:
        issue = "provisional_match"
    row.update(issue=issue, review="auto_candidate" if issue == "provisional_match" else "verify")
    return row


def score(row, pred, text):
    """Only the existing regex has a provisional accuracy denominator. No self-score for XBRL."""
    if row["review"] != "auto_candidate":
        return {"outcome": "unscored"}
    f = row["candidate"]
    ref = GoldField(
        row["field_id"],
        "numeric",
        "found",
        f["value"],
        f["unit"],
        period_label(f),
        0.01 if row["field_id"] == "diluted_eps" else 0.005,
        source="xbrl",
        verified=False,
    )
    if pred["status"] == "extraction_failure":
        return {"outcome": "extraction_failure"}
    return score_field(ref, pred, text)


def inspect_doc(item, folder, archive, meta, gx, unresolved):
    did = item["doc_id"]
    text = (folder / item["file"]).read_text()
    manual = build.MANUAL_FIELDS[item["kind"]]
    predictions, tables = evidence.extract(text, manual)
    raw = archive.text(item["source_url"])
    full = html_to_text(raw)
    if build.select_text(full, 72000)[0] != text or not text.strip():
        raise ValueError(f"{did}: source conversion and input do not match or text is empty")
    visible = html_to_text(HIDDEN.sub(" ", raw))
    full_tables = evidence.read_tables(visible)
    # Only now join to the references. Both documents use the periodic accession.
    acc = item["periodic_accession"]
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{item['cik']}.json"
    facts = archive.json(url)["facts"]
    source = archive.entries[item["source_url"]]
    base = {
        k: item[k]
        for k in ("ticker", "doc_id", "form", "kind", "accession", "source_url", "periodic_accession")
    }
    base.update(
        periodic_form=item["periodic_form"],
        sic=meta.get("sic") or "unknown",
        division=select.sic_division(meta.get("sic")),
        fiscal_year_end=meta.get("fiscal_year_end"),
        non_december=select.non_december(meta),
    )
    doc = {
        **item,
        **base,
        "issuer": meta.get("name"),
        "industry": meta.get("sic_description"),
        "retrieved_utc": source["retrieved_utc"],
        "raw_sha256": source["sha256"],
        "input_sha256": sha(text.encode()),
        "full_text_sha256": sha(full.encode()),
        "facts_url": url,
        "facts_http": archive.entries[url]["http"],
        "chars_lost": len(full) - len(text),
        "adjusted_language": bool(tag_cases.NON_GAAP.search(text)),
        "scales": tag_cases.scales(text),
        "hidden_markup_removed_chars": len(full) - len(visible),
    }
    rows = []
    asks = {f: build.MANUAL_ASK[f] for f in manual}
    for fid, pred in predictions.items():
        row = {**base, "field_id": fid, "prediction": pred, "verified": False}
        f = gx.get(fid)
        if fid in manual:
            row.update(review="judgement", issue="manual_label", eligible=False)
        elif fid == "fiscal_period":
            row.update(
                review="verify" if f else "unresolved",
                issue="derived_period" if f else "missing_period",
                candidate=f,
                eligible=False,
            )
            if f:
                asks[fid] = ""
        else:
            reason = unresolved.get(fid) or unresolved.get(fid + ":period") or unresolved.get("*", "")
            ctx = history(facts, acc, fid)
            row.update(assess(fid, f, ctx, reason, text, full, visible, tables[fid], full_tables[fid]))
            end = item["report_end"]
            unit = build.XBRL_FIELDS[fid][1]
            row["context_flags"] = [
                name
                for name, flag in {
                    "other_end_dates": any(v.get("end") != end for v in ctx),
                    "other_units": any(v["unit"] != unit for v in ctx),
                    "multiple_starts_at_report_end": len({v.get("start") for v in ctx if v.get("end") == end})
                    > 1,
                    "nonmatching_form": any(
                        v.get("form") and v["form"] != item["periodic_form"] for v in ctx
                    ),
                    "post_period_shares": bool(fid == "shares_outstanding" and f and end and f["end"] > end),
                }.items()
                if flag
            ]
            if row["eligible"]:
                asks[fid] = f["ask"]
            if fid == "operating_cash_flow" and f and item["form"] == "10-Q":
                doc["cash_flow_ytd"] = {"start": f["start"], "end": f["end"], "fp": f["fp"]}
        row["regex_score"] = score(row, pred, text)
        rows.append(row)
    # An internally inconsistent fiscal label is never suitable for provisional scoring.
    labels = {period_label(f) for f in gx.values() if period_label(f)}
    if len(labels) > 1:
        doc["conflicting_fiscal_labels"] = sorted(labels)
        for row in rows:
            if row["review"] == "auto_candidate":
                row.update(review="verify", issue="invalid_fiscal_label", regex_score={"outcome": "unscored"})
    doc.update(message(did, text, asks))
    return doc, rows


def overview(rows):
    nums = [r for r in rows if "xbrl" in r]
    avail = [r for r in nums if r["candidate"]]
    outcomes = Counter(r["regex_score"]["outcome"] for r in rows)
    outcomes.pop("unscored", None)
    n = sum(outcomes.values())
    return {
        "rows": len(rows),
        "numeric_slots": len(nums),
        "candidates": len(avail),
        "eligible": sum(r["eligible"] for r in nums),
        "structured": dict(Counter(r["xbrl"] for r in nums)),
        "rendering": dict(Counter(r["rendering"] for r in avail)),
        "no_input_rendering_share": sum(r["rendering"] != "in_input" for r in avail) / len(avail)
        if avail
        else None,
        "review": dict(Counter(r["review"] for r in rows)),
        "issues": dict(Counter(r["issue"] for r in rows)),
        "context_flags": dict(Counter(flag for r in nums for flag in r["context_flags"])),
        "sent_table_checks": dict(Counter(r["table_check"] for r in nums)),
        "full_table_checks": dict(Counter(r["full_table_check"] for r in nums)),
        "regex_status": dict(Counter(r["prediction"]["status"] for r in rows)),
        "regex_provisional_n": n,
        "regex_outcomes": dict(outcomes),
        "regex_provisional_accuracy": outcomes["correct"] / n if n else None,
    }


def cross_documents(rows):
    periodic = {(r["ticker"], r["field_id"]): r for r in rows if r["kind"] == "periodic" and "xbrl" in r}
    pairs = []
    for r in rows:
        if r["kind"] != "release" or "xbrl" not in r:
            continue
        other = periodic[r["ticker"], r["field_id"]]

        def values(row):
            return {(x["end"], x["months"], x["value"]) for x in row["sent_table_rows"] if not x["issues"]}

        a, b = values(other), values(r)
        state = "insufficient_evidence"
        if len(a) == len(b) == 1:
            first, second = next(iter(a)), next(iter(b))
            state = (
                "agree"
                if first == second
                else ("different_period" if first[:2] != second[:2] else "potential_conflict")
            )
        if state == "potential_conflict":
            for row in (other, r):
                if row["review"] == "auto_candidate":
                    row.update(
                        review="verify", issue="paired_disagreement", regex_score={"outcome": "unscored"}
                    )
        pairs.append(
            {
                "ticker": r["ticker"],
                "field_id": r["field_id"],
                "periodic": other["doc_id"],
                "release": r["doc_id"],
                "periodic_values": sorted(a),
                "release_values": sorted(b),
                "comparison": state,
                "visibility": [other["rendering"], r["rendering"]],
            }
        )
    return pairs


def coverage(rows, docs):
    summary = {"all": overview(rows)}
    for dimension in ("ticker", "sic", "division", "doc_id", "form", "kind", "field_id", "non_december"):
        groups = defaultdict(list)
        for row in rows:
            groups[str(row[dimension])].append(row)
        summary[dimension] = {name: overview(part) for name, part in groups.items()}
    summary["kind_by_field"] = {
        kind: {
            fid: overview([r for r in rows if r["kind"] == kind and r["field_id"] == fid])
            for fid in sorted({r["field_id"] for r in rows if r["kind"] == kind})
        }
        for kind in summary["kind"]
    }
    summary["documents"] = {
        "count": len(docs),
        "cut": sum(d["cut"] for d in docs),
        "adjusted_language": sum(d["adjusted_language"] for d in docs),
        "multiple_scales": sum(len(d["scales"]) > 1 for d in docs),
        "cash_flow_ytd": sum("cash_flow_ytd" in d for d in docs),
        **{
            key: sum(d[key] for d in docs)
            for key in ("chars_full", "chars_sent", "chars_lost", "est_input_tokens", "dense_input_tokens")
        },
    }
    return summary
