"""Cross-check the two published aggregates without reading any Mac artifacts."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/ai/x1_pilot"))

import analyze_luna as analysis

PREFLIGHT = (analysis.RESULTS / "x1_preflight_summary.md").read_text()
LUNA = (analysis.RESULTS / "x1_luna_summary.md").read_text()


def test_published_margins():
    result = analysis.analyze(PREFLIGHT, LUNA)
    assert "periodic: 52/56 hard matches across >= 12 documents" in result
    assert "release: 40/45 hard matches across >= 9 documents" in result
    assert "total_debt_long_term: 14 found, 6/6 eligible matched, 0 scored" in result
    assert "Coverage gain: 127 net, 69.8 pp" in result
    assert "Hard set: 95/101 with evidence, 92/101 consistent" in result
    assert "Eligible: 111 consistent, 3 other answers, 6 abstentions, 0 invalid" in result
    assert "Outside: 17 answers, 45 abstentions, 0 invalid" in result
    assert "Provisional: regex 0/16, Luna 16/16" in result


@pytest.mark.parametrize(
    ("original", "changed", "problem"),
    [
        ("131 | 51", "131 | 50", "Invalid extraction"),
        ("130 | 130 | 111", "129 | 130 | 111", "Invalid extraction"),
        ("95 | 95 | 92", "95 | 95 | 91", "Extraction totals"),
        ("Luna | 16 | 16 | 0", "Luna | 16 | 15 | 1", "Inconsistent provisional"),
        ("Regex | 16 | 0 | 14", "Regex | 15 | 0 | 13", "Different scoring sets"),
    ],
)
def test_reject_inconsistent_margins(original, changed, problem):
    with pytest.raises(ValueError, match=problem):
        analysis.analyze(PREFLIGHT, LUNA.replace(original, changed, 1))


def test_reject_changed_preflight_field():
    changed = PREFLIGHT.replace("8/26 | 6", "8/26 | 5")
    with pytest.raises(ValueError, match="Field counts differ for total_debt_long_term"):
        analysis.analyze(changed, LUNA)
