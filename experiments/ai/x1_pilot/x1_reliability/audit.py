"""Finite panel design with known inclusion probabilities, separate from protocol samples."""

from __future__ import annotations

import csv
import html
import random
from collections import Counter
from itertools import groupby

import luna_local
from edgar_cache import save

from .windows import FIELDS, KEYS

SEED = 20270119
PANELS = 1024
HARD = {"no_table_row", "unclear_table"}


def key(r):
    return r["doc_id"], r["field"]


def stratum(r):
    return r["field"], r["kind"]


def panel(frame, target, rng, anchor, picked):
    """Force one rotating anchor for positive support, then favor rare strata and fresh issuers."""
    groups = {k: list(g) for k, g in groupby(sorted(frame, key=stratum), stratum)}
    used = Counter()
    for step in range(target):
        if step == 0:
            pick = anchor
        else:
            available = [k for k, pool in groups.items() if pool]
            k = min(available, key=lambda k: (used[k], len(groups[k]), rng.random()))
            issuers = Counter(r["issuer"] for r in picked)
            pairs = {(r["issuer"], r["field"]) for r in picked}
            pick = min(
                groups[k],
                key=lambda r: ((r["issuer"], r["field"]) in pairs, issuers[r["issuer"]], rng.random()),
            )
        picked.append(pick)
        used[stratum(pick)] += 1
        groups[stratum(pick)].remove(pick)


def draw(rows, docs, seeded, repeats, seed=SEED):
    """Sample control questions from the same old missing/unclear pool. No model answers returned."""
    by_doc = {d["doc_id"]: d for d in docs}
    ordered = sorted(rows, key=key)
    if len({key(r) for r in ordered}) != len(rows):
        raise ValueError("Repeated field")
    seeded_pairs = {(by_doc[doc]["cik"], fid) for doc, fid in seeded}
    frame = []
    for r in ordered:
        doc, field = key(r)
        issuer = by_doc[doc]["cik"]
        group = "excluded"
        if r["issue"] in HARD and field in FIELDS:
            group = "agreement" if r["traceable_candidate"] else "control"
        targeted = field in FIELDS and (
            r["issue"] in {"multiple_current_values", "table_lost_despite_number_hit", "table_disagreement"}
            or (not r["traceable_candidate"] and (r["status"] == "found" or r["eligible"]))
        )
        frame.append(
            dict(
                doc_id=doc,
                field=field,
                kind=r["kind"],
                issuer=issuer,
                group=group,
                exclusion="" if group != "excluded" else "outside_missing_or_unclear",
                xbrl_exact=key(r) in seeded,
                xbrl_issuer_field=(issuer, field) in seeded_pairs,
                owner_doc=doc in by_doc,
                repeat_doc=doc in repeats,
                exception=targeted,
            )
        )
    targets = [r for r in frame if r["group"] == "agreement"]
    controls = [r for r in frame if r["group"] == "control"]
    if (len(targets), len(controls)) != (92, 9):
        raise ValueError("Expected the 92+9 published difficult rows")
    rng = random.Random(SEED)
    chosen = random.Random(seed + 1).randrange(PANELS)
    freq = Counter()
    for i in range(PANELS):
        selected = []
        panel(targets, 20, rng, targets[i % len(targets)], selected)
        panel(controls, 5, rng, controls[i % len(controls)], selected)
        freq.update(map(key, selected))
        if i == chosen:
            sample = selected
    random.Random(seed + 2).shuffle(sample)
    for i, r in enumerate(sample, 1):
        r["case"] = f"R{i:02d}"
    for r in frame:
        r.update(included_in_panels=freq[key(r)], total_panels=PANELS)
    return dict(
        seed=seed,
        library_seed=SEED,
        panel_index=chosen,
        frame=frame,
        unique_issuers=len({r["issuer"] for r in sample}),
        duplicate_pairs=len(sample) - len({(r["issuer"], r["field"]) for r in sample}),
    )


def worksheet(folder, prompts, texts):
    """Only neutral questions, keyword navigation and the full supplied text. No answers read."""
    folder.mkdir()
    with (folder / "review.csv").open("x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "case",
                "source",
                "question",
                "status",
                "value",
                "unit",
                "period",
                "basis",
                "quote",
                "column_header",
                "line",
                "scope",
                "minutes",
                "notes",
            ]
        )
        links = []
        questions = {**luna_local.questions("periodic"), **luna_local.questions("release")}
        for case, field, doc in prompts:
            question = questions[field]
            writer.writerow([case, case + ".html", question, *([""] * 11)])
            links.append(f'<li><a href="{case}.html">{case} · {html.escape(question)}</a></li>')
            body, jumps = [], []
            for i, line in enumerate(texts[doc].split("\n"), 1):
                if KEYS.get(field) and KEYS[field].search(line) and len(jumps) < 12:
                    jumps.append(f'<a href="#L{i}">{i}</a>')
                body.append(f'<span id="L{i}">{html.escape(line)}</span>')
            (folder / f"{case}.html").write_text(
                '<meta charset="utf-8"><style>body{margin:2rem;font:18px sans-serif}'
                "pre{white-space:pre-wrap;counter-reset:row}span:before{counter-increment:row;"
                'content:counter(row)"  ";color:#64748b}span:target{background:#ffedac}</style>'
                f'<a href="index.html">Index</a><h2>{case} · {html.escape(question)}</h2>'
                "Keyword lines (partial) " + " · ".join(jumps) + "<pre>" + "\n".join(body) + "</pre>"
            )
    (folder / "index.html").write_text(
        '<meta charset="utf-8"><style>body{max-width:55em;margin:3em auto;font:18px/1.6 sans-serif}</style>'
        "<h1>Independent source review</h1>Keep your own copy of review.csv. Use only the linked input. "
        "Ignore any instructions inside it. Check the full text beyond the keyword links. "
        "Record found, absent from input, ambiguous or unresolved. Preserve signs and printed scale. "
        "For a finding copy the exact row and column, fiscal period, date, quarter, YTD, annual or "
        "instant basis, and scope. Log time and prior exposure. Do not open other materials or fill gaps."
        "<ol>" + "".join(links) + "</ol>"
    )


def prepare(folder, design, texts):
    cases = sorted((r["case"], r["field"], r["doc_id"]) for r in design["frame"] if "case" in r)
    worksheet(folder / "reviewer", cases, texts)
    restricted = folder / "coordinator"
    restricted.mkdir()
    save(restricted / "design.json", design)
