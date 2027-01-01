"""Read-only Mac replay. Never inspect owner worksheets, collect sources or dispatch workers."""

from __future__ import annotations

import random
import tempfile

import luna_local as luna
import luna_score
from common_edgar import html_to_text
from edgar_cache import load, save, sha

from . import audit, comparison
from .windows import FIELDS

LUNA_REPORT = "92a54d7881f671c9b7d355b52b095f57a819fc60f2a9caf324a103e25e5fd95a"
DEST = "runs/ai/x1_reliability_v1"


def snapshot():
    """Bind every prediction to the original receipt and require both published snapshots."""
    state, files, docs = luna.prepare_inputs()
    work = luna.safe(luna.ROOT / luna.LOCAL)
    if load(luna.safe(work / "run.json")) != state:
        raise ValueError("Changed Luna run")
    answers, texts = {}, {}
    for job, doc in zip(files, docs, strict=True):
        for name, content in files[job].items():
            if luna.safe(work / "jobs" / job / name).read_text() != content:
                raise ValueError("Changed input packet")
        proof, fields = luna.response(work, job, state["jobs"][job])
        if proof != load(luna.safe(work / "receipts" / (job + ".json"))):
            raise ValueError("Changed response")
        answers[job] = fields
        texts[doc["doc_id"]] = files[job]["document.txt"]
    source = luna.ROOT / luna.SOURCE
    rows, report = luna_score.evaluate(source / "analysis", docs, files, answers)
    if (
        sha(report.encode()) != LUNA_REPORT
        or (luna.ROOT / luna.PUBLIC).read_text() != report
        or luna.safe(work / "aggregate.md").read_text() != report
        or load(luna.safe(work / "evaluation.json")) != rows
    ):
        raise ValueError("Replay did not reproduce the original Luna diagnostics")
    sampled = load(luna.safe(source / "audit_locations.json"))
    seeded = {(r["doc_id"], r["field_id"]) for r in sampled}
    seed = load(source / "analysis/manifest.json")["seed"]
    repeats = set(random.Random(seed + 2).sample(list(texts), 10))
    if len(seeded) != 10 or seed != 20270115:
        raise ValueError("Unexpected audit metadata")
    design = audit.draw(rows, docs, seeded, repeats)
    responses = {d["doc_id"]: answers[job] for job, d in zip(files, docs, strict=True)}
    return design, docs, texts, responses


def cached(doc, text):
    """Resolve by URL digest only, verify every source view, never fall back to HTTP."""
    path = (luna.ROOT / luna.SOURCE).parent / "cache" / (sha(doc["source_url"].encode()) + ".bin")
    data = luna.safe(path).read_bytes()
    raw = data.decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    if (
        sha(data) != doc["raw_sha256"]
        or sha(html_to_text(raw).encode()) != doc["full_text_sha256"]
        or sha(text.encode()) != doc["input_sha256"]
    ):
        raise ValueError("Changed SEC source or input")
    return raw


def compare(folder, docs, texts, answers):
    outputs = {}
    for d in docs:
        doc = d["doc_id"]
        outputs[doc] = comparison.transform(cached(d, texts[doc]), d)
        if outputs[doc]["A"]["text"] != texts[doc]:
            raise ValueError("Original window differs")
    flags = comparison.excluded(docs, outputs)
    # The selector and deterministic predictions have finished. Join references only now.
    refs = luna_score.references(luna.ROOT / luna.SOURCE / "analysis", docs)
    stats, changed, windows, lookup = [], {}, {}, {}
    for d in docs:
        doc = d["doc_id"]
        valid = {
            f: item if luna_score.valid(f, item) else {"status": "invalid"}
            for f, item in answers[doc].items()
        }
        measures = comparison.measure(
            d, outputs[doc], {f: refs[doc, f]["candidate"] for f in FIELDS}, synthetic=False, answers=valid
        )
        stats.extend(r for r in measures if (doc, r["arm"]) not in flags)
        for arm, out in outputs[doc].items():
            if (doc, arm) in flags:
                continue
            text = out["text"]
            digest = sha(text.encode())
            windows[doc, arm] = digest
            if text != texts[doc]:
                changed[doc, digest] = text
                for field in luna.questions(d["kind"]):
                    lookup.setdefault((doc, digest, field), []).append(arm)
    # One fresh worksheet per distinct changed document view. Never import original labels.
    prompts, links = [], []
    order = sorted(lookup)
    random.Random(audit.SEED + 3).shuffle(order)
    for i, (doc, digest, field) in enumerate(order, 1):
        case = f"W{i:04d}"
        prompts.append((case, field, (doc, digest)))
        links.append(dict(case=case, doc=doc, field=field, sha256=digest, arms=lookup[doc, digest, field]))
    audit.worksheet(folder / "relabel", prompts, changed)
    local = folder / "coordinator"
    local.mkdir()
    save(local / "mapping.json", links)
    save(local / "windows.json", [dict(doc=d, arm=a, sha256=s) for (d, a), s in windows.items()])
    save(local / "diagnostics.json", stats)
    save(local / "summary.json", comparison.summarize(docs, outputs, stats, flags))


def run(action, blind_complete, supplement_complete):
    if not blind_complete or (action == "compare" and not supplement_complete):
        raise SystemExit("Pending blind work. No private files opened.")
    if action not in {"audit", "compare"}:
        raise ValueError("Unknown stage")
    parent = luna.safe(luna.ROOT / DEST)
    target = parent / action
    if target.exists() or target.is_symlink():
        raise FileExistsError("Preserve the existing review directory")
    if action == "compare" and not luna.safe(parent / "audit/coordinator/design.json").is_file():
        raise SystemExit("Generate and complete the supplementary review first.")
    design, docs, texts, responses = snapshot()
    parent.mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage = parent / tmp / "stage"
        stage.mkdir()
        if action == "audit":
            audit.prepare(stage, design, texts)
        else:
            if design != load(parent / "audit/coordinator/design.json"):
                raise ValueError("Supplementary sample changed")
            compare(stage, docs, texts, responses)
        stage.rename(target)
    name = "reviewer" if action == "audit" else "relabel"
    print(f"Prepared private worksheet. Open only {target / name / 'index.html'}")
