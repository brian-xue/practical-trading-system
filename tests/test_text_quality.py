"""Extraction quality flags (B-0 Amendment 6): diagnostics only, point in time."""

from __future__ import annotations

import pandas as pd

from pts.text import quality


def test_ends_incomplete():
    assert quality.ends_incomplete(
        "Text.\nSee also Part II,\nItem 7 \u2014 Liquidity and Capital Resources, and"
    )
    assert not quality.ends_incomplete("We expect to fund operations from cash flow.\n27\nTable of Contents")
    assert not quality.ends_incomplete("A table follows\n2015 | 2014\n$33 | $46")


def test_embedded_next_heading():
    head = "Item 7A. Quantitative and Qualitative Disclosures about Market Risk"
    body = f"Item 7. MD&A\nIntro\nText.\n{head}\nMore."
    assert quality.embedded_next_heading(body, "10-K", "mdna")
    long = "Item 7. MD&A\nIntro\n" + "See Item 7A, Quantitative and Qualitative Disclosures, " * 3
    assert not quality.embedded_next_heading(long, "10-K", "mdna")  # a long sentence, not a heading


def test_xref_termination():
    xref = "Item 7A. Quantitative and Qualitative Disclosures for further discussion."
    full = f"Item 7. MD&A\nBody text, see also\n{xref}\nMore"
    sec = full[: full.index("Item 7A")]
    assert quality.xref_termination(full, sec, "10-K")
    full2 = (
        "Item 7. MD&A\nBody text.\nItem 7A. Quantitative and Qualitative Disclosures About Market Risk\nMore"
    )
    assert not quality.xref_termination(full2, full2[: full2.index("Item 7A")], "10-K")


def _frame(rows):
    return pd.DataFrame(rows, columns=["cik", "accession", "form", "section", "words", "available", "prior"])


def test_history_flags_are_point_in_time():
    t = pd.Timestamp
    base = [
        (1, "a1", "10-K", "mdna", 9000, t("2010-03-01"), None),
        (1, "a2", "10-K", "mdna", 9500, t("2011-03-01"), "a1"),
        (1, "a3", "10-K", "mdna", 2000, t("2012-03-01"), "a2"),
    ]
    f = quality.history_flags(_frame(base)).set_index("accession")
    assert f.loc["a3", "short_vs_history"] and f.loc["a3", "abrupt_length_change"]
    assert not f.loc["a2", "short_vs_history"] and not f.loc["a1", "short_vs_history"]
    later = [
        *base,
        (1, "a4", "10-K", "mdna", 100, t("2013-03-01"), "a3"),
        (1, "a0", "10-K", "mdna", 1, t("2014-01-01"), None),
    ]
    g = quality.history_flags(_frame(later)).set_index("accession")
    for acc in ("a1", "a2", "a3"):  # later filings never change an earlier flag
        assert g.loc[acc, "short_vs_history"] == f.loc[acc, "short_vs_history"]
        assert g.loc[acc, "abrupt_length_change"] == f.loc[acc, "abrupt_length_change"]


def test_parse_disagreement():
    assert quality.parse_disagreement(2359, 29133) and not quality.parse_disagreement(8088, 8090)
