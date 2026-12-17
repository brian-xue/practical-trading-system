"""Score the item 5.02 rule against the blind hand read (C-0 Amendment 3).

Usage:  python scripts/c0_score_502.py [--snapshot <facts snapshot id>] [--labels <csv>]

Reads reports/c0/item502_hand_labels__<snap>.csv (filled in by hand from the blind sheet, before
the predictions are opened) and reports/c0/item502_predictions__<snap>.json, and writes
reports/c0/item502_score__<snap>.json with:
- agreement on the primary label (the pre-registered gate: at least 25 of 30; "ambiguous" or an
  empty hand label counts as a disagreement);
- the confusion matrix and per-class precision, recall and F1 (None where a class never occurs);
- the binary top-officer-departure check (precision, recall, F1), the estimand of C-1c;
- counts of the hand flags (mixed, succession, negation, retrospective, multiple, interim) and
  rule errors on flagged filings.
No prices or returns are read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "c0"
GATE = 25
FLAGS = ("mixed", "succession", "negation", "retrospective", "multiple", "interim")
CLASSES = (
    "top_departure",
    "other_departure",
    "top_appointment",
    "other_appointment",
    "compensation_or_other",
    "no_item_body",
    "read_failure",
)


REVIEWER_TYPES = ("human", "ai")


def review_kind(hand: pd.DataFrame) -> str:
    """Every row must say who labelled it (reviewer_type human or ai), and one file holds one kind.
    Only a human file can pass the pre-registered gate; an AI review is reported as such and is
    never independent human validation (Brian, 2026-12-17 15:12Z)."""
    if "reviewer_type" not in hand.columns:
        raise ValueError("label file has no reviewer_type column (human or ai)")
    kinds = set(hand["reviewer_type"].fillna("").astype(str).str.strip().str.lower())
    if not kinds <= set(REVIEWER_TYPES) or len(kinds) != 1:
        raise ValueError(
            f"reviewer_type must be one of {REVIEWER_TYPES} on every row, one kind per file: {kinds}"
        )
    return kinds.pop()


def _yes(x) -> bool:
    return str(x).strip().lower() in {"yes", "y", "1", "true", "x"}


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": None if p is None else round(p, 3),
        "recall": None if r is None else round(r, 3),
        "f1": None if f is None else round(f, 3),
    }


def score(hand: pd.DataFrame, pred: pd.DataFrame, gate: int = GATE) -> dict:
    h = hand.copy()
    h["primary_label"] = h["primary_label"].fillna("").astype(str).str.strip()
    m = h.merge(pred[["accession", "rule"]], on="accession", how="left", validate="one_to_one")
    if m["rule"].isna().any():
        raise ValueError("hand labels name accessions missing from the predictions file")
    blank = int((m["primary_label"] == "").sum())
    agree = m["primary_label"] == m["rule"]
    labels = sorted(set(m["primary_label"]) | set(m["rule"]) - {""})
    cm = pd.crosstab(m["primary_label"].replace("", "(blank)"), m["rule"]).reindex(
        columns=[c for c in labels if c in set(m["rule"])], fill_value=0
    )
    per_class = {}
    for c in sorted(set(CLASSES) | set(labels)):
        tp = int(((m["rule"] == c) & (m["primary_label"] == c)).sum())
        fp = int(((m["rule"] == c) & (m["primary_label"] != c)).sum())
        fn = int(((m["rule"] != c) & (m["primary_label"] == c)).sum())
        if tp + fp + fn:
            per_class[c] = prf(tp, fp, fn)
    top_h, top_r = m["primary_label"] == "top_departure", m["rule"] == "top_departure"
    flags = {}
    for f in FLAGS:
        if f in m.columns:
            on = m[f].map(_yes)
            flags[f] = {"filings": int(on.sum()), "rule_disagrees": int((on & ~agree).sum())}
    n = len(m)
    return {
        "filings": n,
        "blank_hand_labels": blank,
        "ambiguous_hand_labels": int((m["primary_label"] == "ambiguous").sum()),
        "agreements": int(agree.sum()),
        "gate": f"at least {gate} of 30 agree (pre-registered; ambiguous or blank counts as a miss)",
        "passes": bool(n == 30 and blank == 0 and int(agree.sum()) >= gate),
        "confusion_hand_rows_rule_columns": {
            r: {c: int(v) for c, v in row.items()} for r, row in cm.iterrows()
        },
        "per_class": per_class,
        "top_departure_binary": prf(
            int((top_h & top_r).sum()), int((~top_h & top_r).sum()), int((top_h & ~top_r).sum())
        ),
        "flags": flags,
        "disagreements": m.loc[~agree, ["n", "accession", "primary_label", "rule"]].to_dict("records"),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", help="facts snapshot id in the file names (default: newest sheet)")
    ap.add_argument("--labels", help="hand label CSV (default: reports/c0/item502_hand_labels__<snap>.csv)")
    ap.add_argument("--report-dir", default=str(OUT))
    a = ap.parse_args(argv)
    out = Path(a.report_dir)
    snap = a.snapshot
    if not snap:
        sheets = sorted(out.glob("item502_predictions__*.json"))
        if not sheets:
            print(
                "no item502_predictions file; run c0_event_feasibility.py --only-502 first", file=sys.stderr
            )
            return 2
        snap = sheets[-1].stem.split("__", 1)[1]
    labels = Path(a.labels) if a.labels else out / f"item502_hand_labels__{snap}.csv"
    hand = pd.read_csv(labels, dtype=str)
    if hand["primary_label"].fillna("").str.strip().eq("").all():
        print(f"{labels.name} has no hand labels yet", file=sys.stderr)
        return 2
    pred = pd.DataFrame(json.loads((out / f"item502_predictions__{snap}.json").read_text())["labels"])
    kind = review_kind(hand)
    rep = score(hand, pred)
    rep.update(snapshot=snap, labels_file=labels.name, review_kind=kind)
    if kind != "human":
        rep["passes_gate"] = None
        rep["note"] = "AI review: reported for comparison only; the gate needs an independent human read"
    else:
        rep["passes_gate"] = rep["passes"]
    path = out / f"item502_score__{snap}__{kind}.json"
    path.write_text(json.dumps(rep, indent=1))
    print(
        f"{kind} review: agreement {rep['agreements']}/{rep['filings']} (gate {GATE}):"
        f" passes_gate={rep['passes_gate']}"
    )
    print("top departure:", rep["top_departure_binary"])
    for c, v in rep["per_class"].items():
        print(f"  {c:24s} P {v['precision']} R {v['recall']} F1 {v['f1']}")
    print(f"wrote {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
