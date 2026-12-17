from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import b0_score_spot_check as sc  # noqa: E402


def _labels(tmp_path, start, end, kind="human"):
    n = len(start)
    pd.DataFrame(
        {
            "n": range(1, n + 1),
            "cik": 1,
            "accession": [f"a{i}" for i in range(n)],
            "section": ["mdna"] * (n // 2) + ["risk_factors"] * (n - n // 2),
            "start_ok": start,
            "end_ok": end,
            "notes": "",
            "reviewer": "r",
            "reviewer_type": kind,
        }
    ).to_csv(tmp_path / "spot_check_labels__t.csv", index=False)


def test_gate_counts_both_ends_and_blanks(tmp_path):
    start = ["yes"] * 30
    end = ["yes"] * 27 + ["no", "", "yes"]
    start[29] = "no"
    _labels(tmp_path, start, end)
    assert sc.main(["--snapshot", "t", "--report-dir", str(tmp_path)]) == 0
    rep = json.loads((tmp_path / "spot_check_score__t__human.json").read_text())
    assert rep["pass"] == 27 and rep["passes_gate"] is True and rep["blank"] == 1
    end[0] = "no"
    _labels(tmp_path, start, end)
    sc.main(["--snapshot", "t", "--report-dir", str(tmp_path)])
    rep = json.loads((tmp_path / "spot_check_score__t__human.json").read_text())
    assert rep["pass"] == 26 and rep["passes_gate"] is False


def test_ai_read_never_passes_gate(tmp_path):
    _labels(tmp_path, ["yes"] * 30, ["yes"] * 30, kind="ai")
    sc.main(["--snapshot", "t", "--report-dir", str(tmp_path)])
    rep = json.loads((tmp_path / "spot_check_score__t__ai.json").read_text())
    assert rep["pass"] == 30 and rep["passes_gate"] is None and rep["review_kind"] == "ai"
