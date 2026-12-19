"""B-1 combined-filing check (text and membership only; reads no price, return or volatility).

A combined filing is one document listed under two CIKs. The corpus keeps it under one company.
The rule in the build that made the pinned corpus broke ties between non-members (or between two
members) with each CIK's filing count over the whole 2012-2021 window, which can look ahead. The
rule now uses only what was known at the filing date (membership at the date, then the CIK's
original filings strictly before the date, then the lower CIK).

This script reads the pinned corpus snapshot (its ``filings`` table lists every candidate row)
and the pinned facts snapshot (S&P 500 membership intervals), and reports for every combined
filing: which rule decided under the old and the new procedure, whether the choice differs, and
whether the pinned corpus already holds each filing under the point-in-time choice. Exit 0 when
no assignment changes (no rebuild needed), 3 when the corpus must be rebuilt.

Usage:  uv run python scripts/b1_combined_check.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from pts.data.store import load_snapshot, resolve_snapshot  # noqa: E402
from pts.text import b1_corpus  # noqa: E402

OUT = ROOT / "reports" / "b1"


def full_window_choice(orig: pd.DataFrame, cmap: pd.DataFrame) -> pd.Series:
    """The superseded rule (as built into the pinned corpus): membership at filing date, then the
    CIK's original filings over the whole fetch window, then the lower CIK. acc -> chosen cik."""
    dec = b1_corpus.combined_filing_decisions(orig, cmap)
    if dec.empty:
        return pd.Series(dtype="int64")
    o = orig.drop_duplicates(subset=["cik", "acc"])
    count = o["cik"].value_counts()
    d = dec[["acc", "cik", "covered"]].copy()
    d["n_full"] = d["cik"].map(count).fillna(0)
    d = d.sort_values(["acc", "covered", "n_full", "cik"], ascending=[True, False, False, True])
    return d.groupby("acc").head(1).set_index("acc")["cik"]


def originals(filings: pd.DataFrame) -> pd.DataFrame:
    f = filings.copy()
    amend = f["is_amendment"].astype("boolean").fillna(False).astype(bool)
    f = f[~amend & f["doc_sha256"].notna()].rename(columns={"accession": "acc"})
    f["cik"] = f["cik"].astype(int)
    f["filing_date"] = pd.to_datetime(f["filing_date"])
    return f[["cik", "acc", "filing_date"]]


def check(filings: pd.DataFrame, features: pd.DataFrame, cmap: pd.DataFrame) -> dict:
    orig = originals(filings)
    dec = b1_corpus.combined_filing_decisions(orig, cmap)
    old = full_window_choice(orig, cmap)
    held = features.assign(cik=features["cik"].astype(int)).set_index("accession")["cik"]
    per_acc = dec.groupby("acc").agg(
        chosen=("chosen", "first"),
        decided_by=("decided_by", "first"),
        filing_date=("filing_date", "first"),
        candidates=("cik", lambda s: sorted(int(x) for x in s)),
        covered=("covered", lambda s: [bool(x) for x in s]),
        n_prior=("n_prior", lambda s: [int(x) for x in s]),
    )
    per_acc["old_chosen"] = per_acc.index.map(old)
    per_acc["held_in_corpus"] = per_acc.index.map(held)
    changed = per_acc[per_acc["chosen"] != per_acc["old_chosen"]]
    not_held = per_acc[per_acc["held_in_corpus"] != per_acc["chosen"]]
    old_tier = []
    for acc, r in per_acc.iterrows():
        g = dec[dec["acc"] == acc]
        if r["decided_by"] == "membership":
            old_tier.append("membership")
        else:
            top = g[g["covered"] == g["covered"].max()]
            n = top["cik"].map(orig.drop_duplicates(["cik", "acc"])["cik"].value_counts())
            old_tier.append("full_window_count" if (n == n.max()).sum() == 1 else "lower_cik")
    per_acc["old_decided_by"] = old_tier
    rows = per_acc.reset_index().assign(filing_date=lambda d: d["filing_date"].dt.date.astype(str))
    return {
        "combined_filings": len(per_acc),
        "rows_dropped": int((dec["cik"] != dec["chosen"]).sum()),
        "decided_by_point_in_time_rule": per_acc["decided_by"].value_counts().to_dict(),
        "decided_by_superseded_rule": pd.Series(old_tier).value_counts().to_dict() if old_tier else {},
        "assignments_changed_by_point_in_time_rule": len(changed),
        "pinned_corpus_rows_not_under_point_in_time_choice": len(not_held),
        "rebuild_needed": bool(len(not_held)),
        "changed": changed.reset_index().astype({"chosen": int, "old_chosen": int}).to_dict("records")
        if len(changed)
        else [],
        "filings": rows.to_dict("records"),
    }


def main(argv: list[str] | None = None) -> int:
    from b1_run import load_config

    cfg = load_config()
    snaps = cfg["snapshots"]
    cman, cds = load_snapshot(resolve_snapshot(snaps["text_corpus"]))
    fman, fds = load_snapshot(resolve_snapshot(snaps["facts"]))
    if cman.get("facts_snapshot") != fman["snapshot_id"]:
        print(
            f"refused: corpus was built on facts {cman.get('facts_snapshot')}, "
            f"config pins {fman['snapshot_id']}"
        )
        return 2
    cmap = fds["xbrl_cik_map"].copy()
    for c in ("start", "end"):
        cmap[c] = pd.to_datetime(cmap[c])
    rep = check(cds["filings"], cds["filing_features"], cmap)
    rep = {
        "purpose": "B-1 combined-filing point-in-time check (text and membership only)",
        "corpus_snapshot": cman["snapshot_id"],
        "facts_snapshot": fman["snapshot_id"],
        **rep,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"combined_filings_check__{cman['snapshot_id']}.json"
    path.write_text(json.dumps(rep, indent=1, default=str))
    summary = {k: v for k, v in rep.items() if k not in ("filings", "changed")}
    print(json.dumps(summary, indent=1, default=str))
    print(f"wrote {path.relative_to(ROOT)}")
    return 3 if rep["rebuild_needed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
