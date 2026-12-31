"""Retrospective X1 Luna diagnostics. No human labels or acceptance decision."""

from __future__ import annotations

import math
from collections import Counter

import jsonschema
import preflight as pf
from edgar_cache import load

from pts.ai_eval import schemas, scoring

NUMERIC = tuple(pf.diag.evidence.ROWS)
BASES = ("quarter", "year_to_date", "fiscal_year", "instant", "unknown")
OUTCOMES = (
    "correct",
    "false_abstention",
    "wrong_value",
    "wrong_unit",
    "wrong_period",
    "unsupported",
    "schema_failure",
    "extraction_failure",
    "gold_invalid",
)
FIELD = jsonschema.Draft202012Validator(schemas.VALUE)


def valid(fid, item):
    if not isinstance(item, dict):
        return False
    basic = {k: v for k, v in item.items() if k not in ("header", "basis")}
    if not FIELD.is_valid(basic) or item.get("basis") not in (*BASES, None):
        return False
    if item.get("header") is not None and not isinstance(item["header"], str):
        return False
    if item["status"] == "not_stated":
        return fid != "going_concern_language" and all(v is None for k, v in item.items() if k != "status")
    v = item["value"]
    if fid == "going_concern_language":
        return v in ("yes", "no")
    if fid == "guidance_revision":
        return v in ("raised", "lowered", "maintained", "introduced", "withdrawn")
    if fid == "fiscal_period":
        return isinstance(v, str) and bool(v.strip())
    return (
        type(v) in (float, int) and abs(v) < 1e100 and math.isfinite(v) and item["unit"] in scoring.UNIT_SCALE
    )


def in_text(span, text):
    return bool(span and span.strip() and " ".join(span.split()) in text)


def consistent_candidate(row, item):
    """Diagnostic only. Candidate and source belong to the same issuer."""
    f = row["candidate"]
    fid = row["field_id"]
    if fid in pf.diag.build.INSTANT:
        expected = "instant"
    elif row["periodic_form"] == "10-K":
        expected = "fiscal_year"
    else:
        expected = "year_to_date" if fid == "operating_cash_flow" else "quarter"
    return (
        item.get("basis") == expected
        and scoring.norm_period(item["period"]) == scoring.norm_period(pf.diag.period_label(f))
        and scoring.UNIT_DIM[item["unit"]] == scoring.UNIT_DIM[f["unit"]]
        and math.isclose(
            item["value"] * scoring.UNIT_SCALE[item["unit"]],
            f["value"] * scoring.UNIT_SCALE[f["unit"]],
            rel_tol=0.01 if fid == "diluted_eps" else 0.005,
            abs_tol=1e-9,
        )
    )


def assess(row, item, text, normalized):
    fid = row["field_id"]
    numeric = fid in NUMERIC
    status = item["status"] if valid(fid, item) else "schema_failure"
    found = status == "found"
    quoted = found and in_text(item["quote"], normalized)
    carries = False
    if numeric and quoted:
        field = scoring.GoldField(fid, "numeric", "found", tolerance=0.01 if fid == "diluted_eps" else 0.005)
        carries = scoring.quote_supports(field, item)[0]
    outcome = "unscored"
    violations = []
    if row["review"] == "auto_candidate":
        if not numeric or not row["candidate"] or row["issue"] != "provisional_match":
            raise ValueError("Invalid provisional set")
        if status == "schema_failure":
            outcome = status
        else:
            result = pf.diag.score(row, item, text)
            outcome = result["outcome"]
            violations = result.get("violations", [])
    header = found and in_text(item.get("header"), normalized)
    return {
        "doc_id": row["doc_id"],
        "field": fid,
        "kind": row["kind"],
        "issue": row["issue"],
        "eligible": row["eligible"],
        "status": status,
        "quote_present": quoted,
        "carries": carries,
        "header_present": header,
        "traceable_candidate": carries and header and row["eligible"] and consistent_candidate(row, item),
        "basis": item.get("basis", "unknown") if found else None,
        "outcome": outcome,
        "violations": violations,
        "regex_status": row["prediction"]["status"],
        "regex_outcome": row["regex_score"]["outcome"],
    }


def references(analysis, docs):
    refs = load(analysis / "provisional.json")
    indexed = {(r["doc_id"], r["field_id"]): r for r in refs}
    coverage = load(analysis / "coverage.json")
    coverage.pop("paired_comparisons")
    if len(refs) != 248 or len(indexed) != 248 or pf.diag.coverage(refs, docs) != coverage:
        raise ValueError("Preflight coverage mismatch")
    return indexed


def evaluate(analysis, docs, files, answers):
    indexed = references(analysis, docs)
    rows = []
    for i, d in enumerate(docs, 1):
        key = f"D{i:02d}"
        text = files[key]["document.txt"]
        normalized = " ".join(text.split())
        for fid, item in answers[key].items():
            row = indexed[d["doc_id"], fid]
            if (
                row["verified"] is not False
                or row["accession"] != d["accession"]
                or row["kind"] != d["kind"]
                or row["form"] != d["form"]
            ):
                raise ValueError("Mismatched preflight row")
            result = assess(row, item, text, normalized)
            if (result["outcome"] == "unscored") != (result["regex_outcome"] == "unscored"):
                raise ValueError("Scoring sets differ")
            rows.append(result)
    return rows, public_report(rows)


def public_report(rows):
    """Publish only computed counts and constant labels. Never render response strings."""
    nums = [r for r in rows if r["field"] in NUMERIC]
    scored = [r for r in nums if r["outcome"] != "unscored"]
    if len(rows) != 248 or len(nums) != 182 or not scored:
        raise ValueError("Incomplete comparison")
    lines = [
        "# X1 pilot | Luna on the original 26 inputs",
        "",
        "Exploratory Codex run, gpt-6-luna at low effort as attested by the local coordinator. "
        "One pass per document. Original [preflight](x1_preflight_summary.md) at 062d8dc. "
        "No provider API runner, owner labels or confirmed accuracy. "
        "The release comparison uses later periodic references only after extraction.",
        "",
        "## Numeric extraction",
        "",
        "All seven numeric questions were asked on every document. Regex found uses the same rows. "
        "A quote hit requires the span in the input and the signed number in that span. "
        "With header also requires a supplied header span in the input. "
        "Neither establishes accounting scope, scale or column alignment.",
        "",
        "The last column additionally requires an eligible XBRL candidate with compatible amount, "
        "units, fiscal label and explicit time basis. This is a review lead, not a verified answer.",
        "",
        "| Group | Rows | Regex found | Luna found | Abstain | Invalid | Quote hit | With header | "
        "Also consistent with candidate |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    groups = [
        ("All", nums),
        *((k, [r for r in nums if r["kind"] == k]) for k in ("periodic", "release")),
        *((k, [r for r in nums if r["field"] == k]) for k in NUMERIC),
    ]
    probes = [
        ("Eligible spelling", [r for r in nums if r["eligible"]]),
        (
            "Missing or unclear table row",
            [r for r in nums if r["issue"] in ("no_table_row", "unclear_table")],
        ),
        *(
            (k, [r for r in nums if r["issue"] == k])
            for k in (
                "no_table_row",
                "unclear_table",
                "truncation",
                "table_lost_despite_number_hit",
                "no_recognized_rendering",
                "no_tag_for_accession",
                "multiple_current_values",
                "table_disagreement",
                "provisional_match",
            )
        ),
    ]
    for name, part in groups + probes:
        s = Counter(r["status"] for r in part)
        lines.append(
            f"| {name} | {len(part)} | {sum(r['regex_status'] == 'found' for r in part)} | "
            f"{s['found']} | {s['not_stated']} | {s['schema_failure']} | "
            f"{sum(r['carries'] for r in part)} | "
            f"{sum(r['carries'] and r['header_present'] for r in part)} | "
            f"{sum(r['traceable_candidate'] for r in part)} |"
        )
    lines.extend(
        [
            "",
            "## Fixed provisional comparison",
            "",
            f"Only {len(scored)} of 182 numeric rows have a provisional reference. "
            "Keep abstentions and invalid responses in the denominator. "
            "No scoring of the other numeric rows, 14 period labels or 52 owner questions. "
            "Counts below use the original X1 numeric, fiscal-label and quote checks.",
            "",
            "| Method / subset | N | " + " | ".join(OUTCOMES) + " |",
            "|---|" + "---:|" * (1 + len(OUTCOMES)),
        ]
    )
    for name, part in [("Regex", scored), ("Luna", scored), *groups[1:]]:
        attr = "regex_outcome" if name == "Regex" else "outcome"
        counts = Counter(r[attr] for r in part if r[attr] != "unscored")
        if set(counts) - set(OUTCOMES):
            raise ValueError("Unexpected scoring category")
        if counts:
            lines.append(
                f"| {name} | {counts.total()} | " + " | ".join(str(counts[k]) for k in OUTCOMES) + " |"
            )
    cf = [r for r in scored if r["field"] == "operating_cash_flow" and r["kind"] == "periodic"]
    lines.extend(
        [
            "",
            "### Additional checks",
            "",
            "Violation counts may overlap. A period error includes a missing required label. "
            "The separate duration check does not change the original outcome.",
            "",
            *(
                f"- {k} violations on scored Luna rows: {sum(k in r['violations'] for r in scored)}"
                for k in ("unit", "scale", "period", "value")
            ),
            f"- Scored periodic operating cash-flow rows: {len(cf)}. "
            f"Found with explicit YTD basis: {sum(r['basis'] == 'year_to_date' for r in cf)}.",
            f"- Invalid responses outside numeric fields: "
            f"{sum(r['field'] not in NUMERIC and r['status'] == 'schema_failure' for r in rows)}.",
            "",
            "The fields and issue groups overlap. No row-level answers, private quotes, "
            "owner notes or identity data are included. No model selection or protocol change.",
        ]
    )
    return "\n".join(lines) + "\n"
