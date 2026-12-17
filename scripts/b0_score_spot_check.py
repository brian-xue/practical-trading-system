"""Score the B-0 section spot check (pre-registered gate: at least 27 of 30 sections pass).

Usage:  python scripts/b0_score_spot_check.py [--snapshot <facts snapshot id>] [--labels <csv>]

Reads reports/b0/spot_check_labels__<snap>.csv, filled in from spot_check__<snap>.md. A section
passes when start_ok and end_ok are both yes (it starts at its own item heading and ends before
the next item); a blank counts as a fail. Every row must carry reviewer_type (human or ai), one
kind per file: only a human read can pass the gate, and an AI read is reported as an AI read
(Brian, 2026-12-17 15:12Z). Writes reports/b0/spot_check_score__<snap>__<kind>.json.
No prices or returns are read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from c0_score_502 import _yes, review_kind

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "b0"
GATE = 27


def score(lab: pd.DataFrame, gate: int = GATE) -> dict:
    s_ok, e_ok = lab["start_ok"].map(_yes), lab["end_ok"].map(_yes)
    blank = (lab["start_ok"].fillna("").str.strip() == "") | (lab["end_ok"].fillna("").str.strip() == "")
    ok = s_ok & e_ok
    by_section = {
        str(k): {"sections": len(g), "pass": int(ok[g.index].sum())} for k, g in lab.groupby("section")
    }
    n = len(lab)
    return {
        "sections": n,
        "blank": int(blank.sum()),
        "start_fail": int((~s_ok).sum()),
        "end_fail": int((~e_ok).sum()),
        "pass": int(ok.sum()),
        "gate": f"at least {gate} of 30 pass (pre-registered; a blank counts as a fail)",
        "passes": bool(n == 30 and int(ok.sum()) >= gate),
        "by_section": by_section,
        "failures": lab.loc[~ok, ["n", "accession", "section", "start_ok", "end_ok", "notes"]]
        .fillna("")
        .to_dict("records"),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot")
    ap.add_argument("--labels")
    ap.add_argument("--report-dir", default=str(OUT))
    a = ap.parse_args(argv)
    out = Path(a.report_dir)
    snap = a.snapshot
    if not snap:
        files = sorted(out.glob("spot_check_labels__*.csv"))
        if not files:
            print("no spot_check_labels file; run b0_text_audit.py first", file=sys.stderr)
            return 2
        snap = files[-1].stem.split("__", 1)[1]
    path = Path(a.labels) if a.labels else out / f"spot_check_labels__{snap}.csv"
    lab = pd.read_csv(path, dtype=str)
    if lab[["start_ok", "end_ok"]].fillna("").apply(lambda c: c.str.strip()).eq("").all().all():
        print(f"{path.name} has no labels yet", file=sys.stderr)
        return 2
    kind = review_kind(lab)
    rep = score(lab)
    rep.update(snapshot=snap, labels_file=path.name, review_kind=kind)
    rep["passes_gate"] = rep["passes"] if kind == "human" else None
    if kind != "human":
        rep["note"] = "AI review: reported for comparison only; the gate needs an independent human read"
    dest = out / f"spot_check_score__{snap}__{kind}.json"
    dest.write_text(json.dumps(rep, indent=1))
    print(
        f"{kind} review: {rep['pass']}/{rep['sections']} pass (gate {GATE}): passes_gate={rep['passes_gate']}"
    )
    print(f"wrote {dest.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
