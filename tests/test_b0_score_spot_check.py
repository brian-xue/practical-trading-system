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


def _amended(tmp_path, ai_end, human_end=None, audit=None, conf=None):
    n = len(ai_end)
    df = pd.DataFrame(
        {
            "n": range(1, n + 1),
            "stratum": ["10-K mdna"] * 15 + ["10-Q mdna"] * 8 + ["risk_factors"] * (n - 23),
            "accession": [f"a{i}" for i in range(n)],
            "section": "mdna",
            "ai_start_ok": "yes",
            "ai_end_ok": ai_end,
            "ai_confidence": conf or ["high"] * n,
            "ai_flag": "",
            "human_start_ok": ["yes" if h else "" for h in (human_end or [""] * n)],
            "human_end_ok": human_end or [""] * n,
            "audit": audit or [""] * n,
            "reviewer": "r",
            "reviewer_type": "ai_assisted",
        }
    )
    path = tmp_path / "fresh.csv"
    df.to_csv(path, index=False)
    sc.main(["--amended", "--labels", str(path), "--out", str(tmp_path / "s.json")])
    return json.loads((tmp_path / "s.json").read_text())


def test_amended_gate_waits_for_human_verification(tmp_path):
    ai = ["yes"] * 26 + ["no"] * 4
    rep = _amended(tmp_path, ai)
    assert rep["passes_gate"] is None and rep["pending_human"] == [27, 28, 29, 30]
    ai = ["yes"] * 28 + ["no", "no"]
    rep = _amended(tmp_path, ai)
    assert rep["pending_human"] == [29, 30] and rep["passes_gate"] is True  # 28 already settled
    human = [""] * 28 + ["no", "yes"]  # human confirms one failure, overturns the other
    rep = _amended(tmp_path, ai, human)
    assert rep["final_pass"] == 29 and rep["passes_gate"] is True
    assert rep["by_stratum"]["risk_factors"] == {"sections": 7, "pass": 6, "ai_pass": 5}


def test_amended_low_confidence_needs_human_and_gate_can_fail(tmp_path):
    conf = ["high"] * 29 + ["medium"]
    ai = ["yes"] * 26 + ["no"] * 4
    human = [""] * 26 + ["no"] * 4
    rep = _amended(tmp_path, ai, human, conf=conf)
    assert 30 in rep["needs_human"] and rep["passes_gate"] is False


def test_amended_audit_disagreement_voids_ai_read(tmp_path):
    ai = ["yes"] * 30
    audit = ["yes"] * 5 + [""] * 25
    human = ["no"] + ["yes"] * 4 + [""] * 25
    rep = _amended(tmp_path, ai, human, audit=audit)
    assert rep["ai_read_void"] and rep["passes_gate"] is None


def test_amended_gate_for_the_amendment7_15_section_check():
    def lab(ai_end):
        return pd.DataFrame(
            {
                "n": range(1, 16),
                "stratum": "10-K mdna",
                "accession": [f"a{i}" for i in range(15)],
                "section": "mdna",
                "ai_start_ok": "yes",
                "ai_end_ok": ai_end,
                "ai_confidence": "high",
                "reviewer_type": "ai_assisted",
            }
        )

    assert sc.score_amended(lab(["yes"] * 15), 14, 15)["passes_gate"] is True
    assert sc.score_amended(lab(["yes"] * 14 + ["no"]), 14, 15)["passes_gate"] is True  # 14 settled
    rep = sc.score_amended(lab(["yes"] * 13 + ["no"] * 2), 14, 15)
    assert rep["passes_gate"] is None and rep["final_pass_range"] == [13, 15]
    assert sc.score_amended(lab(["yes"] * 15))["passes_gate"] is None  # default is the 30-row gate
