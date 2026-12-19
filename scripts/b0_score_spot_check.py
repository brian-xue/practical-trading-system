"""Score the B-0 section spot check (pre-registered gate: at least 27 of 30 sections pass).

Usage:  python scripts/b0_score_spot_check.py [--snapshot <facts snapshot id>] [--labels <csv>]

Reads reports/b0/spot_check_labels__<snap>.csv, filled in from spot_check__<snap>.md. A section
passes when start_ok and end_ok are both yes (it starts at its own item heading and ends before
the next item); a blank counts as a fail. Every row must carry reviewer_type (human or ai), one
kind per file: only a human read can pass the gate, and an AI read is reported as an AI read
(Brian, 2026-12-17 15:12Z). Writes reports/b0/spot_check_score__<snap>__<kind>.json.

``--amended`` scores a validation sheet under B-0 Amendment 5 (AI-assisted review with targeted
human verification; reviewer_type ``ai_assisted`` on every row). Each row has the AI labels
(ai_start_ok, ai_end_ok, ai_confidence, ai_flag), optional human labels (human_start_ok,
human_end_ok) and an ``audit`` marker for the optional blind audit subset. The final label is the
human one where a human read the row, else the AI one. The gate (at least 27 of 30 final passes)
is decided once every row that needs a human (AI fail, uncertain, low or medium confidence, or any
ai_flag) has human labels, or earlier if no outcome of the rows still pending could change it;
otherwise passes_gate is null. If any audited row
has an AI pass and a human fail, the AI read is void and passes_gate is null ("full human read
required"). Pass rates are also given per stratum, because the sample is stratified.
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


def _filled(c: pd.Series) -> pd.Series:
    return c.fillna("").astype(str).str.strip() != ""


def score_amended(lab: pd.DataFrame, gate: int = GATE, sections: int = 30) -> dict:
    """B-0 Amendment 5: final labels from AI review plus targeted human verification."""
    if set(lab["reviewer_type"].fillna("").str.strip().str.lower()) != {"ai_assisted"}:
        raise ValueError("an amended sheet has reviewer_type ai_assisted on every row")
    lab = lab.copy()
    lab["n"] = lab["n"].astype(int)
    for col in ("human_start_ok", "human_end_ok", "audit", "ai_flag"):
        if col not in lab:
            lab[col] = ""
    ai_ok = lab["ai_start_ok"].map(_yes) & lab["ai_end_ok"].map(_yes)
    uncertain = ~lab["ai_start_ok"].fillna("").str.lower().isin(["yes", "no"]) | ~lab["ai_end_ok"].fillna(
        ""
    ).str.lower().isin(["yes", "no"])
    conf = lab["ai_confidence"].fillna("").str.strip().str.lower()
    needs = (~ai_ok) | uncertain | conf.isin(["low", "medium"]) | _filled(lab["ai_flag"])
    human = _filled(lab["human_start_ok"]) & _filled(lab["human_end_ok"])
    h_ok = lab["human_start_ok"].map(_yes) & lab["human_end_ok"].map(_yes)
    final = h_ok.where(human, ai_ok)
    audit = lab["audit"].map(_yes)
    void = bool((audit & human & ai_ok & ~h_ok).any())
    pending = lab.loc[needs & ~human, "n"].tolist()
    n = len(lab)
    by_stratum = {
        str(k): {"sections": len(g), "pass": int(final[g.index].sum()), "ai_pass": int(ai_ok[g.index].sum())}
        for k, g in lab.groupby("stratum" if "stratum" in lab else "section")
    }
    # Rows still waiting for a human count as unknown: the gate is decided once no outcome of
    # those rows could change it (all failing still passes, or all passing still fails).
    settled = final.copy()
    worst = int(settled[~lab["n"].isin(pending)].sum())
    best = worst + len(pending)
    verdict = True if worst >= gate else (False if best < gate else None)
    return {
        "procedure": "B-0 Amendment 5 (AI-assisted review, targeted human verification)",
        "sections": n,
        "ai_pass": int(ai_ok.sum()),
        "final_pass": int(final.sum()),
        "human_read": int(human.sum()),
        "needs_human": lab.loc[needs, "n"].tolist(),
        "pending_human": pending,
        "audit_rows": lab.loc[audit, "n"].tolist(),
        "audit_labelled": int((audit & human).sum()),
        "audit_ai_pass_human_fail": lab.loc[audit & human & ai_ok & ~h_ok, "n"].tolist(),
        "ai_read_void": void,
        "gate": f"at least {gate} of {n} final passes (Amendment 5)",
        "final_pass_range": [worst, best],
        "passes_gate": (verdict if (n == sections and not void) else None),
        "note": (
            "AI read void: full human read required"
            if void
            else ("human verification pending for rows " + str(pending) if pending else "decided")
        ),
        "by_stratum": by_stratum,
        "failures": lab.loc[~final, ["n", "accession", "section"]].to_dict("records"),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot")
    ap.add_argument("--labels")
    ap.add_argument("--report-dir", default=str(OUT))
    ap.add_argument("--amended", action="store_true", help="score under B-0 Amendment 5")
    ap.add_argument("--out", help="destination JSON (amended mode)")
    ap.add_argument("--gate", type=int, default=GATE, help="amended mode: passes required (Amendment 7: 14)")
    ap.add_argument("--sections", type=int, default=30, help="amended mode: sample size (Amendment 7: 15)")
    a = ap.parse_args(argv)
    if a.amended:
        lab = pd.read_csv(a.labels, dtype=str)
        rep = score_amended(lab, a.gate, a.sections)
        rep["labels_file"] = Path(a.labels).name
        dest = Path(a.out) if a.out else Path(a.labels).with_suffix(".score.json")
        dest.write_text(json.dumps(rep, indent=1))
        print(
            f"amended: final {rep['final_pass']}/{rep['sections']} (AI {rep['ai_pass']}); "
            f"passes_gate={rep['passes_gate']} ({rep['note']})"
        )
        return 0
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
