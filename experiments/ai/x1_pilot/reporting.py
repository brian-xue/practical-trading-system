"""Blind source excerpts, owner audit and unblinded diagnostics are separate."""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from edgar_cache import save
from evidence import MANUAL, locate

URGENT = {
    "table_lost_despite_number_hit",
    "rendering_search_miss",
    "paired_disagreement",
    "multiple_current_values",
    "table_disagreement",
    "possible_scale_error",
    "invalid_fiscal_label",
    "ambiguous_table",
    "hidden_markup_only",
    "period_mismatch",
}


def review_files(work, docs, rows, audits, pairs):
    folder = work / "pilot"
    analysis = work / "analysis"
    shutil.copyfile(Path(__file__).with_name("PREFLIGHT_REVIEW.md"), work / "REVIEW.md")
    by_id = {d["doc_id"]: d for d in docs}
    passages = {}
    for d in docs:
        did = d["doc_id"]
        text = (folder / d["file"]).read_text()
        passages[did] = {
            "input": d["file"],
            "accession": d["accession"],
            "url": d["source_url"],
            "passages": {
                f: locate(text, p) for f, p in MANUAL.items() if ("guidance" in f) == (d["kind"] == "release")
            },
        }
    save(work / "blind_locations.json", passages)
    sample = {(r["doc_id"], r["field_id"]) for r in audits}
    save(
        work / "audit_locations.json",
        [
            {
                "doc_id": r["doc_id"],
                "field_id": r["field_id"],
                "url": r["source_url"],
                "input": by_id[r["doc_id"]]["file"],
                "first_number_hit": r["input_span"],
            }
            for r in rows
            if (r["doc_id"], r["field_id"]) in sample
        ],
    )
    conflicts = {
        (p[k], p["field_id"])
        for p in pairs
        if p["comparison"] == "potential_conflict"
        for k in ("release", "periodic")
    }
    queue = []
    for r in rows:
        key = (r["doc_id"], r["field_id"])
        if key in conflicts or r["issue"] in URGENT:
            priority = 1
        elif r["review"] in ("verify", "unresolved"):
            priority = 2
        else:
            continue
        queue.append(
            {
                "priority": priority,
                "doc_id": key[0],
                "field_id": key[1],
                "issue": r["issue"],
                "paired_conflict": key in conflicts,
                "already_sampled": key in sample,
                "accession": r["accession"],
                "url": r["source_url"],
                "input_offset": (r.get("input_span") or {}).get("offset"),
                "owner_note": "",
            }
        )
    queue.sort(key=lambda q: (q["priority"], q["doc_id"], q["field_id"]))
    with (analysis / "triage.csv").open("w", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "priority",
                "doc_id",
                "field_id",
                "issue",
                "paired_conflict",
                "already_sampled",
                "accession",
                "url",
                "input_offset",
                "owner_note",
            ],
        )
        writer.writeheader()
        writer.writerows(queue)
    return sum(not r["already_sampled"] for r in queue)


def details(group):
    stats = group["regex_status"]
    rate = group["regex_provisional_accuracy"]
    accuracy = f"{rate:.1%}" if rate is not None else "n/a"
    return (
        f"{group['candidates']}/{group['numeric_slots']} | {group['eligible']} | "
        f"{stats.get('found', 0)}/{group['rows']} | {stats.get('not_stated', 0)} | "
        f"{stats.get('extraction_failure', 0)} | {group['regex_provisional_n']} | {accuracy}"
    )


def examples(rows):
    shown = set()
    for r in rows:
        reason = r["issue"]
        if reason in shown or "xbrl" not in r:
            continue
        shown.add(reason)
        yield f"### {reason} · {r['ticker']} · {r['field_id']}"
        yield f"[{r['form']} {r['accession']}]({r['source_url']}) · periodic facts {r['periodic_accession']}"
        f = r["candidate"]
        if f:
            yield f"{f['concept']} {f['value']} {f['unit']} · {f['ask']}. Table check {r['table_check']}."
        else:
            yield r["reason"] or "No usable tag."
            yield "Candidate contexts " + json.dumps(r["contexts"][:3])
        span = r.get("input_span") or r.get("full_span")
        if span:
            source = "Input" if r.get("input_span") else "Full text"
            yield f"{source} at character {span['offset']}"
            yield "    " + " ".join(span["excerpt"].split())
        for candidate in r["sent_table_rows"][:2]:
            yield f"    Input at {candidate['offset']} — " + " ".join(candidate["row"].split())


def write_report(folder, summary, docs, rows, cost, quotas):
    total = summary["all"]
    d = summary["documents"]
    caution = sum(total["issues"].get(x, 0) for x in URGENT)
    lines = [
        "# X1 real-data preflight · provisional",
        "No owner adjudication, paid inference, seal or model decision. All rates are descriptive.",
        f"Validated {quotas['companies']} issuers, {quotas['familiarity']} routine strata and "
        f"{quotas['going_concern']} pinned filings. Industry divisions {', '.join(quotas['divisions'])}.",
        f"Non-December routine issuers {', '.join(quotas['non_december'])}.",
        "## Disclosure and input coverage",
        f"{d['count']} documents. {d['cut']} cut. Removed {d['chars_lost']:,} of {d['chars_full']:,} "
        f"characters. {d['adjusted_language']} contain adjusted-language flags, "
        f"{d['multiple_scales']} mention multiple table scales. {d['cash_flow_ytd']} quarterly "
        "filings have selected YTD cash flow. Flags alone establish no discrepancy.",
        f"Of {total['candidates']} candidate amounts, the protocol rendering search found "
        f"{total['rendering'].get('in_input', 0)} in input, {total['rendering'].get('cut_only', 0)} "
        f"only in full text and missed {total['rendering'].get('not_detected', 0)} in both. "
        "These are spelling matches. Missing text, rounding and extraction misses can overlap. "
        "The true absence rate remains unknown before review.",
        f"Cross-document comparisons {summary['paired_comparisons']}. A disagreement needs review of "
        "scope, prior periods, GAAP status, rounding and restatements before classification as a conflict.",
        f"Review allocation {total['review']}. {caution} numeric slots flagged for priority review. "
        "Counts measure exposure. False-label probabilities remain unknown.",
        f"Structured diagnostics {total['structured']}.",
        f"Context flags {total['context_flags']}. These overlap. Comparative columns and YTD figures "
        "often explain multiple dates without indicating an error.",
        f"Text table checks in input {total['sent_table_checks']}. "
        f"Full text excluding ix header and hidden blocks {total['full_table_checks']}.",
        f"All causes {total['issues']}.",
        "## Free baseline",
        "Candidate counts use seven numeric slots per document. Release candidates are borrowed "
        "from the associated filing and cannot serve as a live release-time forecast. Eligible means "
        "the original spelling and period checks passed. Regex attempted all applicable fields. "
        "Its provisional score requires a unique matching amount in a dated, scaled statement row. "
        "The parser reads the rendered text without XBRL targets. Both originate with the issuer. "
        "No XBRL self-accuracy is computed. Selection on readability may inflate regex performance.",
        f"Provisional errors and abstentions {total['regex_outcomes']}. No empirical manual-field accuracy.",
    ]
    for dim in ("form", "kind", "field_id", "division", "sic", "ticker", "doc_id"):
        lines += [
            f"### By {dim}",
            "\n".join(
                [
                    "| Group | XBRL/slots | Eligible | Found/all | Abstain | Parse error | n | Score |",
                    "|---|---:|---:|---:|---:|---:|---:|---:|",
                    *(f"| {k} | {details(v)} |" for k, v in summary[dim].items()),
                ]
            ),
        ]
    lines += [
        "## Work and cost projections",
        f"Measured prompt length implies {d['est_input_tokens']:,} tokens at four characters per "
        f"token or {d['dense_input_tokens']:,} at two, before repeats. Output length and truncation "
        "rates have not been observed. Capped scenarios include at most two output retries per "
        "qualifying document. Ledger reservations are separate holds.",
        f"Expected human workload under the stated timing assumptions {cost['work']}.",
        f"Base comparison arms USD {cost['base_typical_usd']:.3f} typical and "
        f"USD {cost['base_capped_usd']:.3f} capped at assumed inputs. No credit purchased.",
        "\n".join(
            [
                "| Operating policy | Calls | Typical USD | Capped USD | Dense capped USD |",
                "|---|---:|---:|---:|---:|",
                *(
                    f"| {n} | {s['calls']} | {s['typical_usd']:.3f} | {s['capped_with_retries_usd']:.3f} "
                    f"| {s['dense_capped_usd']:.3f} |"
                    for n, s in cost["scenarios"].items()
                ),
            ]
        ),
        "\n".join(
            [
                "| Pilot arm | Docs + repeats | Typical USD | Capped USD | Batch sum | Peak single |",
                "|---|---:|---:|---:|---:|---:|",
                *(
                    f"| {a['model']} | {a['docs']} + {a['repeats']} | {a['typical_usd']:.3f} | "
                    f"{a['capped_with_retries_usd']:.3f} | {a['batch_holds_sum_usd']:.3f} | "
                    f"{a['peak_single_hold_usd']:.3f} |"
                    for a in cost["pilot_arms_last_optional"]
                ),
            ]
        ),
        "The last arm is optional. The hard eight are provisional until manual labels exist. "
        "See economics.json for row-time assumptions, retry components and scaling projections.",
        "## Source examples",
        *examples(rows),
    ]
    (folder / "REPORT.md").write_text("\n\n".join(lines) + "\n")
    memo = [
        "# X1 decision · proceed to human review only",
        f"Of {total['numeric_slots']} numeric slots, {total['candidates']} have a structured candidate "
        f"and {total['regex_provisional_n']} have provisional text corroboration. "
        f"Investigate {caution} high-risk numeric flags and review paired discrepancies before any seal.",
        "Use structured facts first where period and scope agree. Test AI only for unresolved release "
        "language, guidance and qualitative context after checking that the necessary text survived. "
        "A model cannot recover an omitted passage under the protocol.",
        f"Projected human time {cost['work']['projected_minutes']} minutes. "
        f"Release-only routing would save about USD {cost['release_only_typical_savings_usd']:.3f} "
        "per cheap-model pass at the cost of leaving periodic judgement to a person.",
        "Keep paid work on hold. Review the blind labels, audit and disagreements, then decide whether "
        "the unresolved workload warrants a separate paid comparison. No tier has demonstrated an edge.",
    ]
    (folder / "DECISION.md").write_text("\n\n".join(memo) + "\n")
