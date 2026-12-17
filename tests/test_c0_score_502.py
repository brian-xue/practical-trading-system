from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import c0_score_502 as sc  # noqa: E402


def _files(tmp_path, hand_labels, rules, kind="human"):
    n = len(rules)
    acc = [f"a{i}" for i in range(n)]
    pd.DataFrame(
        {
            "n": range(1, n + 1),
            "accession": acc,
            "primary_label": hand_labels,
            "negation": ["yes"] + [""] * (n - 1),
            "reviewer": "r",
            "reviewer_type": kind,
        }
    ).to_csv(tmp_path / "item502_hand_labels__t.csv", index=False)
    (tmp_path / "item502_predictions__t.json").write_text(
        json.dumps(
            {
                "labels": [
                    {"n": i + 1, "accession": a, "rule": r}
                    for i, (a, r) in enumerate(zip(acc, rules, strict=True))
                ]
            }
        )
    )


def test_score_gate_and_metrics(tmp_path):
    rules = ["top_departure"] * 10 + ["other_departure"] * 10 + ["other_appointment"] * 10
    hand = list(rules)
    hand[0] = "other_departure"  # rule false positive for top departure
    hand[10] = "top_departure"  # rule false negative
    hand[20] = "ambiguous"  # counts as a miss
    hand[21] = "other_appointment"
    _files(tmp_path, hand, rules)
    assert sc.main(["--snapshot", "t", "--report-dir", str(tmp_path)]) == 0
    rep = json.loads((tmp_path / "item502_score__t__human.json").read_text())
    assert rep["agreements"] == 27 and rep["passes"] is True
    top = rep["top_departure_binary"]
    assert (top["tp"], top["fp"], top["fn"]) == (9, 1, 1) and top["precision"] == 0.9
    assert rep["per_class"]["other_departure"]["recall"] == 0.9
    assert rep["flags"]["negation"]["filings"] == 1 and rep["flags"]["negation"]["rule_disagrees"] == 1
    assert rep["confusion_hand_rows_rule_columns"]["ambiguous"]["other_appointment"] == 1


def test_score_fails_below_gate_and_blank(tmp_path):
    rules = ["top_departure"] * 30
    hand = ["top_departure"] * 24 + ["other_departure"] * 6
    _files(tmp_path, hand, rules)
    sc.main(["--snapshot", "t", "--report-dir", str(tmp_path)])
    rep = json.loads((tmp_path / "item502_score__t__human.json").read_text())
    assert rep["agreements"] == 24 and rep["passes"] is False
    hand = ["top_departure"] * 29 + [""]
    _files(tmp_path, hand, rules)
    sc.main(["--snapshot", "t", "--report-dir", str(tmp_path)])
    rep = json.loads((tmp_path / "item502_score__t__human.json").read_text())
    assert rep["blank_hand_labels"] == 1 and rep["passes"] is False


def test_reviewer_type_is_required_and_ai_never_passes(tmp_path):
    import pytest

    rules = ["top_departure"] * 30
    _files(tmp_path, list(rules), rules, kind="ai")
    assert sc.main(["--snapshot", "t", "--report-dir", str(tmp_path)]) == 0
    rep = json.loads((tmp_path / "item502_score__t__ai.json").read_text())
    assert rep["agreements"] == 30 and rep["review_kind"] == "ai" and rep["passes_gate"] is None
    _files(tmp_path, list(rules), rules, kind="")
    with pytest.raises(ValueError):
        sc.main(["--snapshot", "t", "--report-dir", str(tmp_path)])
    h = pd.read_csv(tmp_path / "item502_hand_labels__t.csv", dtype=str)
    h.loc[0, "reviewer_type"] = "human"
    h.loc[1:, "reviewer_type"] = "ai"
    h.to_csv(tmp_path / "item502_hand_labels__t.csv", index=False)
    with pytest.raises(ValueError):
        sc.main(["--snapshot", "t", "--report-dir", str(tmp_path)])
