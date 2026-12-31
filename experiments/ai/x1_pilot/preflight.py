"""Run the free X1 pilot through the blind review handoff. See PREFLIGHT_REVIEW.md."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import csv
import fcntl
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import diagnostics as diag
import make_subset
import publish_summary
import select_sample as select
import tag_cases
from costing import economics
from edgar_cache import Archive, load, save, sec_user_agent, sha
from reporting import review_files, write_report

WORK = ROOT / "runs/ai/x1_preflight"
START, END = "2025-07-01", "2026-06-30"


def plan():
    pool = select.read_pool(HERE / "pool.txt")
    select.check_pool(pool)
    # Only lengths and counts from scripts/x1_pilot_costs.py. No invented companies or disclosures.
    lengths = [
        {
            "doc_id": str(i),
            "kind": "periodic" if i < 14 else "release",
            "est_input_tokens": n,
            "dense_input_tokens": 2 * n,
            "prompt_chars": 4 * n,
        }
        for i, n in enumerate([18500] * 14 + [7500] * 11)
    ]
    projections = economics(lengths, ["0", "1", "2", "3", "4", "14", "15", "16"], 10, 0)
    projections.pop("projected_hard_ids")
    return {
        "status": "design_only_no_sec_observations",
        "seed": select.SEED,
        "target": 14,
        "pool_sha256": sha((HERE / "pool.txt").read_bytes()),
        "confirmatory_list_sha256": sha((HERE.parent / "x1/sample_tickers.txt").read_bytes()),
        "pool_counts": dict(Counter(s for _, s in pool)),
        "ticker_overlap": len({t for t, _ in pool} & select.excluded()),
        "date_window": [START, END],
        "efts": [select.gc_query(START, END, 100 * i) for i in range(3)],
        "observed_documents": None,
        "empirical_coverage": None,
        "baseline_accuracy": None,
        "assumed_14_periodic_11_releases_5_plus_3_hard_no_extra_checks": projections,
    }


def validate(items, manifest):
    for pick in manifest["picks"]:
        if pick["case"] == "going_concern":
            check = [d for d in items if d["accession"] == pick["accession"] and d["kind"] == "periodic"]
            if (
                len(check) != 1
                or check[0]["cik"] != pick["cik"]
                or check[0]["ticker"] != pick["ticker"]
                or not START <= check[0]["filed"] <= END
                or not check[0]["pinned"]
            ):
                raise SystemExit("Pinned filing identity/date mismatch")
    excluded_ciks = {manifest["ticker_map"][t] for t in select.excluded() if t in manifest["ticker_map"]}
    for item in items:
        if item["cik"] in excluded_ciks or item["cik"] != manifest["meta"][item["ticker"]]["cik"]:
            raise SystemExit("Excluded issuer or ticker identity mismatch")
        if item["kind"] == "periodic" and item["pinned"]:
            sic = str(manifest["meta"][item["ticker"]].get("sic") or "")
            if not sic or sic == "6770":
                raise SystemExit("Missing SIC or blank-check issuer on a pinned filing")


def inputs():
    paths = [
        HERE / "pool.txt",
        HERE.parent / "x1/sample_tickers.txt",
        HERE.parent / "x1/PROTOCOL.md",
        HERE / "PILOT.md",
        HERE.parent / "common_edgar.py",
        HERE.parent / "x1/build_dataset.py",
        *HERE.glob("*.py"),
        *(HERE.parent / "x1/prompts").glob("*.txt"),
        *(
            ROOT / "src/pts/ai_eval" / n
            for n in ("baselines.py", "scoring.py", "prices.py", "adapters.py", "runner.py")
        ),
    ]
    return {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in paths}


def collect(work, archive):
    pilot = work / "pilot"
    analysis = work / "analysis"
    analysis.mkdir()
    select.main(["--out", str(pilot), "--start", START, "--end", END], source=archive)
    diag.build.main(
        [
            "--tickers",
            str(pilot / "pilot_tickers.txt"),
            "--out",
            str(pilot),
            "--start",
            START,
            "--end",
            END,
            "--seed",
            str(select.SEED),
            "--target",
            "14",
            "--audit-n",
            "10",
        ],
        source=archive,
    )
    items = load(pilot / "items.json")
    manifest = load(pilot / "sample_manifest.json")
    quotas = select.main(["--out", str(pilot), "--check-built"])
    validate(items, {**manifest, "ticker_map": load(pilot / "ticker_map.json")})
    gx = load(pilot / "gold_xbrl.json")
    unresolved = {
        it["accession"]: {r["field_id"]: r["reason"] for r in it["fields"]}
        for it in load(pilot / "xbrl_unresolved.json")
    }
    cases = tag_cases.tag(pilot)
    docs, rows = [], []
    for item in items:
        d, rr = diag.inspect_doc(
            item,
            pilot,
            archive,
            manifest["meta"][item["ticker"]],
            gx[item["doc_id"]],
            unresolved.get(item["periodic_accession"], {}),
        )
        docs.append(d)
        rows.extend(rr)
    # Preserve all hits including display names that could not be parsed.
    omitted = []
    for offset in (0, 100, 200):
        page = archive.json(select.gc_query(START, END, offset))
        for hit in page["hits"]["hits"]:
            if not select.parse_gc_hits({"hits": {"hits": [hit]}}):
                omitted.append({"id": hit.get("_id"), "reason": "wrong_form_or_unparsed_identity"})
    save(
        analysis / "manifest.json",
        {
            "status": "provisional_no_owner_labels",
            "period": [START, END],
            "seed": select.SEED,
            "quota_check": quotas,
            "input_sha256": inputs(),
            "sample": manifest,
            "documents": docs,
            "build_exclusions": load(pilot / "skipped.json"),
            "unparsed_search_hits": omitted,
            "sources": list(archive.entries.values()),
            "artifact_sha256": {p.name: sha(p.read_bytes()) for p in pilot.iterdir() if p.is_file()},
        },
    )
    pairs = diag.cross_documents(rows)
    summary = diag.coverage(rows, docs)
    summary["paired_comparisons"] = dict(Counter(p["comparison"] for p in pairs))
    save(analysis / "coverage.json", summary)
    save(analysis / "provisional.json", rows)
    save(analysis / "pairs.json", pairs)
    with (pilot / "xbrl_audit.csv").open() as f:
        audit = list(csv.DictReader(f))
    extra = review_files(work, docs, rows, audit, pairs)
    costs = economics(docs, make_subset.pick(cases, 8), len(audit), extra)
    save(analysis / "economics.json", costs)
    write_report(analysis, summary, docs, rows, costs, quotas)
    return summary


def run(folder: Path, offline=False):
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / ("replay" if offline else "results")
    with (folder / ".running").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if dest.exists():
            raise SystemExit(
                f"Preserving existing {dest} including any manual work. Use --offline for replay."
            )
        archive = Archive(folder / "cache", offline)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            work = Path(tmp)
            try:
                summary = collect(work, archive)
            except (Exception, SystemExit) as e:
                failure = {
                    "completed": False,
                    "reason": str(e) if isinstance(e, SystemExit) else type(e).__name__,
                    "sources": list(archive.entries.values()),
                }
                for name in ("sample_manifest", "skipped", "items", "xbrl_unresolved"):
                    path = work / "pilot" / (name + ".json")
                    if path.exists():
                        failure[name] = load(path)
                save(folder / "last_failure.json", failure)
                raise
            work.rename(dest)
        print(f"Free preflight only. {summary['documents']['count']} documents. Read {dest}/REVIEW.md.")
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="Replay the SEC cache to a separate tree.")
    mode.add_argument("--plan", action="store_true", help="Print design and cost assumptions only.")
    mode.add_argument(
        "--publish",
        action="store_true",
        help="Reuse completed results or run once, then push a public summary to the research branch.",
    )
    mode.add_argument(
        "--check-config", action="store_true", help="Check SEC contact locally without printing it."
    )
    opts = parser.parse_args()
    if opts.check_config:
        _, source = sec_user_agent()
        print(f"SEC_USER_AGENT OK (source: {source}). No SEC requests made.")
    elif opts.plan:
        print(json.dumps(plan(), indent=2, sort_keys=True))
    elif opts.publish:
        publish_summary.check_checkout(ROOT)
        results = WORK / "results"
        if not results.exists():
            run(WORK)
        else:
            print("Reusing completed X1 results. No SEC requests.")
        publish_summary.publish(ROOT, results / "analysis")
    else:
        run(WORK, opts.offline)


if __name__ == "__main__":
    main()
