"""Regression tests for section parser version 3 (B-0 Amendment 7).

The two failures of the fresh validation of version 2 (samples 6 and 14, now development
fixtures) are reproduced from verbatim public SEC HTML in tests/fixtures/b0_sections/, followed
by synthetic variants and negative controls: real headings with punctuation, subtitles,
dispositions and formatting variations must still end the section.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pts.text import sections, sections_v2

FIX = Path(__file__).parent / "fixtures" / "b0_sections"
FILL = " ".join(["Revenue rose because customers bought more of our products during the year."] * 40)
TAIL = " ".join(["Liquidity remained strong and we expect to fund operations from cash flow."] * 40)
AFTER = "<p>Market risk sentence that belongs to the next item and must never be kept.</p>"


def _10k(body: str, end: str = "<p>Item 8. Financial Statements and Supplementary Data</p>") -> str:
    return (
        "<html><body><p>PART II</p>"
        "<p><b>Item 7. Management&#8217;s Discussion and Analysis of Financial Condition</b></p>"
        f"<p>{FILL}</p>{body}{end}<p>See page F-1.</p></body></html>"
    )


def _mdna(doc: str, parser=sections, form: str = "10-K") -> dict:
    return parser.extract_section(parser.filing_text(doc), form, "mdna")


# ---------------------------------------------------------------- fresh failures (real HTML)


def test_fresh6_amr_parenthesised_item_letter_ends_mdna():
    head = (FIX / "amr_2013_10k_item7a_paren_excerpt.html").read_text()
    doc = _10k(f"<p>{TAIL}</p>{head}{AFTER}")
    old, new = _mdna(doc, sections_v2), _mdna(doc)
    assert "must never be kept" in old["text"]  # version 2 ran through Item 7(A)
    assert "must never be kept" not in new["text"] and "QUANTITATIVE AND QUALITATIVE" not in new["text"]
    assert new["text"].rstrip().endswith("cash flow.")
    assert new["end_rule"] == "heading"


def test_fresh14_marathon_item8_pointer_does_not_end_mdna():
    ptr = (FIX / "marathon_2021_10k_item8_pointer_excerpt.html").read_text()
    doc = _10k(f"{ptr}<p>{TAIL}</p>")
    old, new = _mdna(doc, sections_v2), _mdna(doc)
    assert "Liquidity remained strong" not in old["text"]  # version 2 stopped at the pointer
    assert "Note 26 includes" in new["text"] and "Liquidity remained strong" in new["text"]
    assert "See page F-1" not in new["text"]
    chk = sections.heading_check(sections.filing_text(ptr), 0, "10-K")
    assert chk["points_into_item"] and not chk["heading"]


# ---------------------------------------------------------------- rule 3 variants


@pytest.mark.parametrize(
    "heading",
    [
        "Item 7(A). Quantitative and Qualitative Disclosures About Market Risk",
        "ITEM 7 (a) QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK",
        "Item&#160;7( A ) &#8212; Quantitative and Qualitative Disclosures",
        "<b>Item</b> <font>7(</font><font>A).</font> Quantitative and Qualitative Disclosures",
    ],
)
def test_parenthesised_7a_variants_end_mdna(heading):
    new = _mdna(_10k(f"<p>{TAIL}</p><p>{heading}</p>{AFTER}"))
    assert "must never be kept" not in new["text"] and new["text"].rstrip().endswith("cash flow.")


def test_parenthesised_1a_starts_and_1b_ends_risk_factors():
    doc = (
        "<html><body><p>ITEM 1(A). RISK FACTORS</p>"
        f"<p>{FILL}</p><p>ITEM 1(B). UNRESOLVED STAFF COMMENTS</p><p>None.</p>"
        "<p>Item 2. Properties</p><p>Offices.</p></body></html>"
    )
    rf = sections.extract_section(sections.filing_text(doc), "10-K", "risk_factors")
    assert rf["status"] == "ok" and "UNRESOLVED" not in rf["text"]
    old = sections_v2.extract_section(sections_v2.filing_text(doc), "10-K", "risk_factors")
    assert old["status"] == "missing"  # version 2 did not read "1(A)" as Item 1A


def test_item_7_followed_by_a_list_letter_is_not_item_7a():
    # "Item 7 (a)" never appears as anything else in practice, but "Item 7 and" must not match
    new = _mdna(_10k(f"<p>{TAIL}</p><p>Item 7 and Item 8 are discussed together below.</p><p>{TAIL}</p>"))
    assert new["text"].count("Liquidity remained strong") == 80


# ---------------------------------------------------------------- rule 4 variants (references)


@pytest.mark.parametrize(
    "pointer",
    [
        "Item 8. Financial Statements and Supplementary Data &#8211; Supplementary Oil and Gas "
        "Information (Unaudited)",
        "Item 8. Financial Statements and Supplementary Data - Note 12, Debt, describes our "
        "credit facilities.",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk &#8212; Commodity "
        "price risk discusses our hedges.",
    ],
)
def test_next_item_title_then_dash_and_text_is_a_reference(pointer):
    new = _mdna(_10k(f"<p>{pointer}</p><p>{TAIL}</p>"))
    assert "Liquidity remained strong" in new["text"] and "See page F-1" not in new["text"]


# ---------------------------------------------------------------- negative controls (headings)


@pytest.mark.parametrize(
    "heading",
    [
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk.",
        "ITEM 7A &#8212; QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK",
        "Item 7A &#8211; Quantitative and Qualitative Disclosures About Market Risk &#8211;",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk (continued)",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk &#8212; Not applicable.",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk - None",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk &#8212; The information "
        "required by this item is included in Item 7.",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk: Interest Rate Risk",
        "Item 7A. Market Sensitive Instruments and Risk Management",
        "<b>ITEM 7A.</b></p><p><b>QUANTITATIVE AND QUALITATIVE DISCLOSURES</b></p><p>Interest Rate Risk",
        "Item 7A. Quantitative and Qualitative Disclosures About Market-Risk Sensitive Instruments",
    ],
)
def test_real_7a_headings_still_end_mdna(heading):
    new = _mdna(_10k(f"<p>{TAIL}</p><p>{heading}</p>{AFTER}"))
    assert "must never be kept" not in new["text"]
    assert new["text"].rstrip().endswith("cash flow.")
    assert new["end_rule"] == "heading"


def test_item8_heading_with_subtitle_on_next_line_still_ends():
    doc = _10k(
        f"<p>{TAIL}</p>",
        end="<p>Item 8. Financial Statements and Supplementary Data</p><p>Index to Financial Statements</p>",
    )
    new = _mdna(doc)
    assert new["text"].rstrip().endswith("cash flow.")


def test_cross_reference_rules_of_version_2_still_hold():
    xref = (
        "<p>For further discussion, see Part II,\nItem 7A &#8212; Quantitative and Qualitative "
        "Disclosures about Market Risk.</p>"
    )
    new = _mdna(_10k(f"{xref}<p>{TAIL}</p>"))
    assert "Liquidity remained strong" in new["text"]


def test_10q_sections_unchanged_by_version_3():
    doc = (
        "<html><body><p>PART I</p><p>Item 2. Management&#8217;s Discussion and Analysis</p>"
        f"<p>{FILL}</p><p>Item 3. Quantitative and Qualitative Disclosures About Market Risk</p>"
        "<p>No change.</p><p>PART II</p><p>Item 1A. Risk Factors</p>"
        f"<p>{TAIL}</p><p>Item 2. Unregistered Sales of Equity Securities</p><p>None.</p></body></html>"
    )
    for name in ("mdna", "risk_factors"):
        a = sections.extract_section(sections.filing_text(doc), "10-Q", name)
        b = sections_v2.extract_section(sections_v2.filing_text(doc), "10-Q", name)
        assert a["text"] == b["text"] and a["status"] == "ok"


# ---------------------------------------------------------------- found by the corpus check


def test_index_pointer_line_is_not_used_as_the_section_start():
    # a cross-reference index near the front: "Item 7. MD&A - Critical Accounting Policies" then
    # "Item 8 ... - Supplementary ..." (rule 4 refuses the Item 8 line as an end, so without the
    # start rule the index line would run through Items 1A to 6 and win as the longest)
    index = (
        "<p>Item 7. Management&#8217;s Discussion and Analysis of Financial Condition and Results of "
        "Operations &#8211; Critical Accounting Policies</p>"
        "<p>Item 8. Financial Statements and Supplementary Data &#8211; Supplementary Oil and Gas "
        "Information (Unaudited)</p>"
    )
    doc = (
        f"<html><body>{index}<p>Item 1A. Risk Factors</p><p>{TAIL}</p><p>{TAIL}</p>"
        "<p>Item 7. Management&#8217;s Discussion and Analysis of Financial Condition and Results of "
        f"Operations</p><p>{FILL}</p><p>Item 7A. Quantitative and Qualitative Disclosures</p>{AFTER}"
        "</body></html>"
    )
    new = _mdna(doc)
    assert "Liquidity remained strong" not in new["text"] and new["text"].startswith("Item 7.")
    assert "Critical Accounting Policies" not in new["text"] and "must never be kept" not in new["text"]


def test_pointer_like_start_is_used_when_it_is_the_only_one():
    doc = _10k(f"<p>{TAIL}</p>").replace(
        "Condition</b>", "Condition &#8212; Overview of the year and its main drivers</b>"
    )
    new = _mdna(doc)
    assert new["status"] == "ok" and "Liquidity remained strong" in new["text"]


def test_filer_writing_title_dash_text_headings_keeps_version_2_ends():
    # every Part II heading carries its first sentence after a dash: the next item's heading is
    # then a heading, not a pointer, so the section must still end there
    doc = (
        "<html><body><p>PART II</p><p>Item 1A. Risk Factors &#8212; There are a number of factors "
        f"that could cause actual results to differ. {TAIL}</p>"
        "<p>Item 2. Unregistered Sales of Equity Securities and Use of Proceeds &#8212; The "
        "following table provides information about share repurchases.</p>"
        "<p>Item 6. Exhibits &#8212; See the exhibit index.</p></body></html>"
    )
    rf = sections.extract_section(sections.filing_text(doc), "10-Q", "risk_factors")
    old = sections_v2.extract_section(sections_v2.filing_text(doc), "10-Q", "risk_factors")
    assert rf["text"] == old["text"] and "share repurchases" not in rf["text"]
