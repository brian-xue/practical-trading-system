"""Prepare, checkpoint and assess the 26 X1 inputs for native Codex Luna workers."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

import luna_score
import preflight as pf
import publish_summary as pub
from edgar_cache import load, save, sha
from luna_submit import invalid_number, unique

ROOT = pf.ROOT
HERE = Path(__file__).resolve().parent
SOURCE = Path("runs/ai/x1_preflight/results")
LOCAL = Path("runs/ai/x1_luna_v1")
PUBLIC = Path("docs/phase6_7/results/x1_luna_summary.md")
SUBJECT = "X1 pilot: publish aggregate local Luna extraction diagnostics"
# Published on the Mac in 062d8dc. Recompute from the private run as well.
SNAPSHOT = "11aceb250c31d1ef031a5c9797b93b468178f632adf43538a7ec6a1114b27b67"
MODEL = "gpt-6-luna"
QUESTIONS = {
    "revenue": "Consolidated GAAP revenue for the current quarter or annual reporting period.",
    "net_income": "GAAP net income or loss attributable to the parent for that period.",
    "diluted_eps": "GAAP diluted earnings or loss per share for that period.",
    "operating_cash_flow": "Net cash from operating activities, fiscal year to date for an interim "
    "report, full year for annual results. Do not substitute a standalone later quarter.",
    "cash_and_equivalents": "Cash and cash equivalents at period end, excluding restricted cash.",
    "total_debt_long_term": "Long-term debt, noncurrent portion. Do not combine with current maturities.",
    "shares_outstanding": "Actual common shares outstanding at the latest stated cover date or "
    "period end. Exclude weighted averages and diluted counts.",
}


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def questions(kind):
    fields = QUESTIONS.copy()
    if kind == "periodic":
        fields["fiscal_period"] = "Issuer's quarter or annual fiscal label for this report."
    build = pf.diag.build
    for fid in build.MANUAL_FIELDS[kind]:
        fields[fid] = build.MANUAL_ASK[fid]
    return fields


def packet(key, doc, text):
    kind = doc["kind"]
    fields = questions(kind)
    lines = "\n".join(f"- {k} — {v}" for k, v in fields.items())
    template = (HERE / "LUNA_TASK.md").read_text()
    prompt = template.format(
        JOB=key,
        FORM=doc["form"],
        KIND="report" if kind == "periodic" else "earnings release",
        LENGTH=len(text),
        FIELDS=lines,
    )
    digest = sha((MODEL + "\nlow\n" + prompt + "\n" + text).encode())
    job = f"{key}-{digest[:12]}"
    return {"job": job, "digest": digest, "fields": list(fields)}, prompt.replace(key, job)


def prepare_inputs():
    source = ROOT / SOURCE
    analysis = source / "analysis"
    require(analysis.is_dir(), "Missing local X1 results. Check the Mac checkout. No downloads attempted.")
    require(
        sha((ROOT / pub.REPORT).read_bytes()) == SNAPSHOT and sha(pub.report(analysis).encode()) == SNAPSHOT,
        "Expected the published 062d8dc pilot. Preserve this directory and check the checkout.",
    )
    docs = load(analysis / "manifest.json")["documents"]
    require(
        Counter(d["kind"] for d in docs) == {"periodic": 14, "release": 12}
        and len({d["doc_id"] for d in docs}) == 26,
        "Expected 14 reports and 12 releases.",
    )
    state = {
        "model": MODEL,
        "effort": "low",
        "snapshot": SNAPSHOT,
        "reference_sha256": sha((analysis / "provisional.json").read_bytes()),
        "code": {
            p.name: sha(p.read_bytes())
            for p in (
                Path(__file__),
                HERE / "luna_score.py",
                HERE / "diagnostics.py",
                HERE.parents[2] / "src/pts/ai_eval/scoring.py",
                HERE.parents[2] / "src/pts/ai_eval/schemas.py",
            )
        },
        "jobs": {},
    }
    files = {}
    docroot = source / "pilot/docs"
    for i, d in enumerate(docs, 1):
        key = f"D{i:02d}"
        path = source / "pilot" / d["file"]
        require(
            path.resolve().parent == docroot.resolve()
            and not path.is_symlink()
            and path.name == d["doc_id"] + ".txt"
            and path.is_file(),
            f"{key} input missing or redirected.",
        )
        text = path.read_text()
        require(
            sha(text.encode()) == d["input_sha256"]
            and len(text) == d["chars_sent"]
            and 0 < len(text) <= 72000,
            f"{key} differs from the preflight input.",
        )
        metadata, prompt = packet(key, d, text)
        state["jobs"][key] = metadata
        files[key] = {
            "task.md": prompt,
            "document.txt": text,
            "submit.py": (HERE / "luna_submit.py").read_text(),
        }
    return state, files, docs


def safe(path):
    require(path.resolve() == path.absolute(), "Refusing a redirected Luna work path.")
    return path


def initialize(work, state, files):
    with tempfile.TemporaryDirectory(dir=work.parent) as tmp:
        folder = Path(tmp)
        (folder / "receipts").mkdir()
        for key, named in files.items():
            job = folder / "jobs" / key
            job.mkdir(parents=True)
            for name, value in named.items():
                (job / name).write_text(value)
        save(folder / "run.json", state)
        folder.rename(work)


def response(work, key, meta):
    path = safe(work / "jobs" / key / "response.json")
    require(path.is_file() and 0 < path.stat().st_size <= 131072, f"{key} needs a completed response.json.")
    raw = path.read_bytes()
    try:
        data = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid_number)
    except (ValueError, RecursionError):
        raise SystemExit(f"{key} has malformed JSON. Preserve the attempt and check the file.") from None
    require(
        isinstance(data, dict)
        and set(data) == {"job", "fields"}
        and data["job"] == meta["job"]
        and isinstance(data["fields"], dict)
        and set(data["fields"]) == set(meta["fields"]),
        f"{key} requires its own job token and exact field IDs. No answer recorded.",
    )
    return {
        "model": MODEL,
        "effort": "low",
        "task_sha256": meta["digest"],
        "response_sha256": sha(raw),
    }, data["fields"]


def checkpoint(work, jobs, requested):
    require(set(requested) <= jobs.keys(), "Unknown job. Use IDs D01 through D26.")
    complete, waiting, pending = {}, [], []
    for key, meta in jobs.items():
        receipt = safe(work / "receipts" / (key + ".json"))
        if receipt.exists() or key in requested:
            proof, fields = response(work, key, meta)
            if receipt.exists():
                require(load(receipt) == proof, f"{key} changed after recording. Restore the original.")
            else:
                save(receipt, proof)
            complete[key] = fields
        elif safe(work / "jobs" / key / "response.json").exists():
            waiting.append(key)
        else:
            pending.append(key)
    print(f"Recorded {len(complete)}/26. Jobs directory: {work / 'jobs'}")
    print("Unrecorded files:", " ".join(waiting) or "none")
    print("Pending:", " ".join(pending) or "none")
    return complete


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    for action in ("prepare", "status", "score", "publish"):
        modes.add_parser(action)
    record = modes.add_parser("record", help="Attest that each listed job ran in a fresh Luna worker.")
    record.add_argument("--model", choices=[MODEL], required=True)
    record.add_argument("jobs", nargs="+")
    args = parser.parse_args(argv)
    work = safe(ROOT / LOCAL)
    require(work.parent.is_dir(), "Missing runs/ai. Use the local checkout with the completed preflight.")
    if args.action == "publish":
        pub.check_checkout(ROOT)
    with safe(work.with_suffix(".running")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state, files, docs = prepare_inputs()
        if args.action == "prepare" and not work.exists():
            luna_score.references(ROOT / SOURCE / "analysis", docs)
            initialize(work, state, files)
        require(work.is_dir(), "Run prepare first.")
        require(
            load(safe(work / "run.json")) == state, "The run, model or code has changed. Do not mix runs."
        )
        for key, named in files.items():
            for name, value in named.items():
                require(safe(work / "jobs" / key / name).read_text() == value, f"{key} packet changed. Stop.")
        answers = checkpoint(work, state["jobs"], getattr(args, "jobs", []))
        if args.action not in ("score", "publish"):
            return
        require(len(answers) == 26, "Incomplete Luna run. No results released.")
        rows, report = luna_score.evaluate(ROOT / SOURCE / "analysis", docs, files, answers)
        save(safe(work / "evaluation.json"), rows)
        summary = safe(work / "aggregate.md")
        if summary.exists():
            require(summary.read_text() == report, "A previous aggregate differs. Preserve both runs.")
        else:
            summary.write_text(report)
        print("Complete. Private review files and aggregate generated. No scores shown.")
        if args.action == "publish":
            pub.push_report(ROOT, PUBLIC, SUBJECT, report)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, AttributeError, OverflowError) as e:
        raise SystemExit(
            f"Cannot validate local Luna files ({type(e).__name__}). Check the runbook."
        ) from None
