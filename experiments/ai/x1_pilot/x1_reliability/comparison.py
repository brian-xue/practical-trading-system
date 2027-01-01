"""Post-selection measurements. Synthetic truth and real reference proxies are kept separate."""

from __future__ import annotations

import json
import math
import time
from collections import Counter, defaultdict

import diagnostics
from common_edgar import is_track_a

from pts.ai_eval.baselines import regex_x1

from .reader import column_checks, extract, read, validate
from .windows import CAP, FIELDS, GAP, KEYS, norm, parse, select

ARMS = "ABCD"


def transform(raw, doc):
    """No answer, XBRL, model response or owner argument. Include HTML parsing in each timing."""
    outputs = {}
    for arm in ARMS:
        start = time.process_time_ns()
        blocks = parse(raw)
        text = select(raw, blocks, arm)
        if len(text) > CAP:
            raise ValueError("Over budget")
        elapsed = time.process_time_ns() - start
        t = time.process_time_ns()
        cells = read(blocks, text, doc["periodic_form"], doc["report_end"])
        outputs[arm] = dict(
            text=text, cells=cells, selection_ns=elapsed, reader_ns=time.process_time_ns() - t
        )
    return outputs


def excluded(docs, outputs):
    flags = {}
    for arm in ARMS:
        drop = set()
        for d in docs:
            key = d["doc_id"], arm
            text = outputs[key[0]][arm]["text"]
            if not text.strip() or is_track_a(d["ticker"], text):
                flags[key] = "empty" if not text.strip() else "track_a"
                if d["kind"] == "periodic":
                    drop.add(d["cik"])
        for d in docs:
            if d["kind"] == "release" and d["cik"] in drop:
                flags[d["doc_id"], arm] = "excluded_periodic"
    if any(arm == "A" for _, arm in flags):
        raise ValueError("Original inclusion failed")
    return flags


def synthetic_oracle(truth, text):
    """Both labelled line and correct dated heading must survive, in order, in one passage."""
    if not truth:
        return False
    for section in text.split(GAP):
        _, sep, after = norm(section).partition(truth["head"])
        if sep and truth["line"] in after:
            return True
    return False


def measure(doc, outputs, refs, *, synthetic, answers=None):
    stats = []
    for arm, out in outputs.items():
        text, cells = out["text"], out["cells"]
        try:
            regex = json.loads(regex_x1(text, list(FIELDS)))["fields"]
        except (ValueError, OverflowError):
            regex = {}
        for field in FIELDS:
            ref = refs.get(field)
            candidates = cells[field]
            picked = extract(candidates)
            ok = any(not c.issues for c in candidates)
            target = ref["value"] if ref else None
            if synthetic:
                evidence = synthetic_oracle(ref, text)
            else:
                evidence = bool(
                    ref
                    and diagnostics.period_label(ref)
                    and any(
                        not c.issues
                        and not column_checks(
                            field, c.column, doc["periodic_form"], doc["report_end"], ref.get("fp")
                        )
                        and math.isclose(
                            c.value, target, rel_tol=0.01 if field == "diluted_eps" else 0.005, abs_tol=1e-9
                        )
                        and ref.get("end") == doc["report_end"]
                        for c in candidates
                    )
                )
            hit = bool(KEYS[field].search(text))
            row = dict(
                arm=arm,
                doc=doc["doc_id"],
                issuer=doc["cik"],
                kind=doc["kind"],
                form=doc["form"],
                field=field,
                reference=bool(ref),
                retrieved=hit,
                context=ok,
                weak_selection=hit and not evidence,
                evidence=evidence,
                regex=regex.get(field, {}).get("status") == "found",
                regex_failure=not regex,
                returned=bool(picked),
                abstain=not picked,
                issues=sorted({x for c in candidates for x in c.issues}),
                cell=list(picked.source) if picked else None,
                amount=str(picked.value) if picked else None,
            )
            if synthetic:
                row["wrong"] = bool(picked and (not evidence or picked.value != target))
                row["correct"] = bool(picked and not row["wrong"])
            else:
                row["unconfirmed"] = bool(picked and not evidence)
                row["spelling"] = bool(ref and diagnostics.build.value_in_text(target, field, text))
                if answers and arm == "A":
                    pred = answers[field]
                    row["answer_returned"] = pred["status"] == "found"
                    row["invalid_response"] = pred["status"] == "invalid"
                    row["citation_flags"] = (
                        validate(
                            candidates,
                            field,
                            pred,
                            text,
                            doc["periodic_form"],
                            diagnostics.period_label(ref) if ref else None,
                        )
                        if pred["status"] == "found"
                        else []
                    )
                    row["citation_flagged"] = bool(row["citation_flags"])
            stats.append(row)
    original = {r["field"]: r for r in stats if r["arm"] == "A"}
    for r in stats:
        a = original[r["field"]]
        for measure_name in ("evidence", "context", "retrieved", "spelling"):
            if measure_name in r:
                r["gain_" + measure_name] = r[measure_name] and not a[measure_name]
                r["loss_" + measure_name] = a[measure_name] and not r[measure_name]
    return stats


def summarize(docs, outputs, stats, flags):
    """Counts use the same included documents for each arm's paired differences against A."""
    groups = defaultdict(Counter)
    for r in stats:
        arm = r["arm"]
        if (r["doc"], arm) in flags:
            continue
        for tag in ("all", "field", "kind", "form", "issuer", "doc"):
            key = arm + "/" + tag + ("/" + r[tag] if tag != "all" else "")
            groups[key].update({"questions": 1, **{k: int(v) for k, v in r.items() if type(v) is bool}})
    resources = []
    for d in docs:
        doc = d["doc_id"]
        for arm, out in outputs[doc].items():
            text = out["text"]
            resources.append(
                dict(
                    doc=doc,
                    issuer=d["cik"],
                    form=d["form"],
                    kind=d["kind"],
                    arm=arm,
                    excluded=flags.get((doc, arm)),
                    chars=len(text),
                    tokens=(len(text) + 3) // 4,
                    dense_tokens=(len(text) + 1) // 2,
                    selection_ns=out["selection_ns"],
                    reader_ns=out["reader_ns"],
                    changed=text != outputs[doc]["A"]["text"],
                )
            )
    narrative = []
    for d in docs:
        doc = d["doc_id"]
        for field in diagnostics.build.MANUAL_FIELDS[d["kind"]]:
            original = bool(KEYS[field].search(outputs[doc]["A"]["text"]))
            for arm, out in outputs[doc].items():
                if (doc, arm) not in flags:
                    hit = bool(KEYS[field].search(out["text"]))
                    narrative.append(
                        dict(
                            doc=doc,
                            issuer=d["cik"],
                            form=d["form"],
                            arm=arm,
                            field=field,
                            hit=hit,
                            gained=hit and not original,
                            lost=original and not hit,
                        )
                    )
    return dict(groups=dict(groups), resources=resources, narrative_keywords=narrative)
