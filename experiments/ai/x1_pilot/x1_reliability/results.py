"""Public development diagnostics and planning scenarios. Never consume private review paths."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import analyze_luna
import analyze_summary
from edgar_cache import sha

from pts.ai_eval.prices import call_cost

from . import comparison, fixtures

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]


def fingerprints():
    files = [
        *sorted(HERE.glob("*.py")),
        HERE.parent / "reliability_run.py",
        HERE.parent.parent / "common_edgar.py",
        HERE.parent.parent / "x1/build_dataset.py",
        *(HERE.parent / name for name in ("evidence.py", "diagnostics.py", "luna_score.py", "luna_local.py")),
        ROOT / "src/pts/ai_eval/scoring.py",
        ROOT / "src/pts/ai_eval/baselines.py",
        ROOT / "src/pts/ai_eval/prices.py",
    ]
    return {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in files}


def costs():
    preflight = (analyze_luna.RESULTS / "x1_preflight_summary.md").read_text()
    luna = (analyze_luna.RESULTS / "x1_luna_summary.md").read_text()
    analyze_luna.analyze(preflight, luna)
    rows, _ = analyze_luna.read_tables(luna)
    total = rows["All"]
    eligible = rows["Eligible spelling"]
    hard = rows["Missing or unclear table row"]
    documents = analyze_summary.parse(preflight)[2]["Documents"]
    # Union of previous and new numeric priorities. No double count for returned competing values.
    targeted = (
        total.found
        - total.consistent
        + eligible.abstain
        + rows["multiple_current_values"].abstain
        + rows["table_disagreement"].n
        + rows["table_lost_despite_number_hit"].n
    )
    output = 14 * 1800 + 12 * 1600
    base = documents["est_input_tokens"]
    small = call_cost("gpt-6-luna", base, output)
    strong = call_cost("claude-opus-5-6", base, output, batch=True)
    stress = call_cost("gpt-6-luna", documents["dense_input_tokens"], 26 * 4000)
    result = []
    for n in (50, 100, 500, 1000):
        k = n / 14
        review = (targeted + hard.consistent * 0.1) * 2
        hours = (review + 52 * 1.2 + 14) * k / 60
        result.append(
            dict(
                issuers=n,
                documents=round(26 * k, 1),
                numeric=round(total.n * k, 1),
                small_api=round(small * k, 3),
                dense_small_api=round(stress * k, 3),
                small_plus_10pct_strong=round((small + strong * 0.1) * k, 3),
                strong_batch=round(strong * k, 3),
                targeted_hours=round(targeted * 2 * k / 60, 2),
                review_hours=round(hours, 2),
                full_hours=round((total.n * 2 + 52 * 1.2 + 14) * k / 60, 2),
                review_usd=round(hours * 30, 2),
            )
        )
    return dict(
        pilot_numeric_targeted=targeted,
        original_estimated_input=base,
        assumed_output=output,
        quarterly_scenarios=result,
    )


def synthetic():
    docs, outputs, rows = [], {}, []
    for doc, raw, truth in fixtures.documents():
        docs.append(doc)
        views = comparison.transform(raw, doc)
        outputs[doc["doc_id"]] = views
        rows.extend(comparison.measure(doc, views, truth, synthetic=True))
    flags = comparison.excluded(docs, outputs)
    if flags:
        raise ValueError("Development inputs changed")
    summary = comparison.summarize(docs, outputs, rows, flags)
    breakdown = {}
    for arm in comparison.ARMS:
        resources = [r for r in summary["resources"] if r["arm"] == arm]
        totals = Counter()
        for r in resources:
            totals.update({k: r[k] for k in ("tokens", "chars", "dense_tokens", "selection_ns", "reader_ns")})
        breakdown[arm] = dict(
            totals, max_chars=max(r["chars"] for r in resources), **summary["groups"][arm + "/all"]
        )
    trials = fixtures.challenges()
    counts = {}
    for good, tag in ((True, "valid"), (False, "misleading")):
        part = [r for r in trials if r["valid"] == good]
        counts[tag] = dict(
            n=len(part),
            old_flagged=sum(not r["old_agrees"] for r in part),
            new_flagged=sum(bool(r["new_flags"]) for r in part),
        )
    return dict(
        status="Synthetic development diagnostics only. Real audit and replay pending.",
        methods=fingerprints(),
        stress=counts,
        challenges=trials,
        windows=breakdown,
        layouts={d["doc_id"]: d["variant"] for d in docs},
        **summary,
        economics=costs(),
    )
