"""Regression tests for section parser version 2 (B-0 Amendment 6).

Two failures confirmed in the B-0 spot check are reproduced from verbatim public SEC HTML
(tests/fixtures/b0_sections/), then synthetic variants and negative controls check that the fix
is general. Parser development used only the spot-check material and these synthetic fixtures.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pts.text import sections, sections_v1

FIX = Path(__file__).parent / "fixtures" / "b0_sections"
FILL = " ".join(["Revenue rose because customers bought more of our products during the year."] * 40)
TAIL = " ".join(["Liquidity remained strong and we expect to fund operations from cash flow."] * 40)


def _10k(body: str, toc: bool = True) -> str:
    t = (
        "<table><tr><td><a href='#7'>Item 7.</a></td><td>Management's Discussion and Analysis</td>"
        "<td>30</td></tr><tr><td>Item 7A.</td><td>Quantitative and Qualitative Disclosures</td>"
        "<td>55</td></tr><tr><td>Item 8.</td><td>Financial Statements</td><td>57</td></tr></table>"
        if toc
        else ""
    )
    return (
        f"<html><body>{t}<p>PART II</p>"
        "<p><b>Item 7. Management&#8217;s Discussion and Analysis of Financial Condition</b></p>"
        f"<p>{FILL}</p>{body}"
        "<p>Item 8. Financial Statements and Supplementary Data</p><p>See page F-1.</p></body></html>"
    )


def _mdna(doc: str, form: str = "10-K", parser=sections) -> dict:
    return parser.extract_section(parser.filing_text(doc), form, "mdna")


# ---------------------------------------------------------------- confirmed failures (real HTML)


def test_incident1_nrg_wrapped_cross_reference_no_longer_ends_mdna():
    excerpt = (FIX / "nrg_2008_10k_mdna_excerpt.html").read_text()
    xref, heading = excerpt.split("<!-- real Item 7A heading -->")
    doc = _10k(f"{xref}<p>{TAIL}</p>{heading}<p>NRG is exposed to several market risks.</p>")
    old, new = _mdna(doc, parser=sections_v1), _mdna(doc)
    # version 1 stopped at the wrapped "Part II, Item 7a" line and lost the rest of the MD&A
    assert "Liquidity remained strong" not in old["text"]
    assert old["text"].rstrip().endswith("and")
    # version 2 keeps the whole MD&A and stops at the real heading
    assert "Liquidity remained strong" in new["text"] and "for a further discussion" in new["text"]
    assert "NRG is exposed to several market risks" not in new["text"]
    assert new["end_rule"] == "heading"


def test_incident2_host_tag_split_heading_is_recognised():
    excerpt = (FIX / "host_2015_10k_item7a_excerpt.html").read_text()
    doc = _10k(f"<p>{TAIL}</p>{excerpt}<p>Interest rate sensitivity is described below.</p>")
    old, new = _mdna(doc, parser=sections_v1), _mdna(doc)
    assert "All information in this section applies to Host" in old["text"]  # version 1 overran
    assert "All information in this section" not in new["text"]
    assert new["text"].rstrip().endswith("83")  # last kept line is the page number before Item 7A
    assert "Ite m 7A" not in sections.filing_text(excerpt)
    head = "Item 7A. Quantitative and Qualitative Disclosures about Market Risk"
    assert head in sections.filing_text(excerpt)


# ---------------------------------------------------------------- cross-references (negative)


@pytest.mark.parametrize(
    "xref",
    [
        # wrapped onto a new line by a hard break, starting with the next item
        "<p>For more detail, see also<br>Item 7A. Quantitative and Qualitative Disclosures About Market"
        " Risk, for further discussion.</p>",
        # a paragraph that starts with a reference to another item in the same document
        "<p>Item 7A of our Annual Report on Form 10-K for 2019 describes our market risk in detail and"
        " has not changed materially.</p>",
        # a reference inside a sentence
        "<p>We discuss interest rate exposure under Item 7A, Quantitative and Qualitative Disclosures"
        " About Market Risk, below.</p>",
        # wrapped after a comma, with 'refer to' wording, and a lower-case item number
        "<p>Our hedging program is described in Note 9,<br>Part II, Item 7a &#8212; Quantitative and"
        " Qualitative Disclosures, to which we refer for further discussion.</p>",
        # a long untitled sentence that happens to start with the next item's number
        "<p>Item 8 contains our audited statements, and the auditors' report on internal control over"
        " financial reporting appears after the notes to those statements.</p>",
    ],
)
def test_cross_references_do_not_end_the_section(xref):
    got = _mdna(_10k(f"{xref}<p>{TAIL}</p><p>Item 7A. Quantitative and Qualitative Disclosures</p>"))
    assert "Liquidity remained strong" in got["text"]
    assert got["end_rule"] == "heading"


# ---------------------------------------------------------------- genuine headings (positive)


@pytest.mark.parametrize(
    "heading",
    [
        "<p>Item 7A. Quantitative and Qualitative Disclosures About Market Risk</p>",
        "<p>ITEM 7A.<br>QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK</p>",  # title next line
        "<table><tr><td><b>Item 7A &#8212;</b></td><td><b>Quantitative and Qualitative</b></td></tr></table>",
        "<p><b>Item 7A. Quantitative and Qualitative Disclosures About Market Risk.</b> The information"
        " required by this item appears in Note 12.</p>",  # run-in heading
        "<p>Item 7A. Market Sensitivity</p>",  # unusual title: still a heading, never an overrun
        "<p>Item&#160;7A&#8201;&#8212;&#160;Quantitative and Qualitative Disclosures</p>",  # odd spaces
        # nested inline formatting splitting the word and the number
        "<p><span><b><i>It</i></b></span><font>em</font>&nbsp;<span style='x'>7</span><b>A.</b>"
        " <i>Quantitative and Qualitative Disclosures</i></p>",
        # inline XBRL wrappers and zero-width characters
        "<div><ix:nonNumeric name='dei:x' contextRef='c'><span>Item&#8203; 7A.</span></ix:nonNumeric>"
        "<span> Quantitative and Qualitative Disclosures</span></div>",
    ],
)
def test_genuine_next_item_headings_end_the_section(heading):
    got = _mdna(_10k(f"<p>{TAIL}</p>{heading}<p>Market risk body text follows here.</p>"))
    assert "Liquidity remained strong" in got["text"]
    assert "Market risk body text" not in got["text"]
    assert got["end_rule"] == "heading"


def test_inline_tags_join_words_but_blocks_and_cells_stay_apart():
    t = sections.filing_text(
        "<p>The com<b>pa</b>ny&nbsp;grew.</p><p>Next paragraph.</p>"
        "<table><tr><td>Revenue</td><td>100</td></tr><tr><td>Costs</td><td>40</td></tr></table>"
    )
    lines = t.split("\n")
    assert lines[0] == "The company grew." and lines[1] == "Next paragraph."
    assert "Revenue 100" in lines and "Costs 40" in lines  # cells separated, rows on own lines
    assert "Revenue100" not in t


def test_source_line_breaks_inside_a_paragraph_are_not_lines():
    doc = "<div>first part of a sentence\n   Item 7A continues it.</div><div>Second.</div>"
    t = sections.filing_text(doc)
    assert t.split("\n") == ["first part of a sentence Item 7A continues it.", "Second."]


def test_pre_blocks_and_plain_text_keep_their_lines():
    assert sections.filing_text("<html><pre>ITEM 7A.\nMARKET RISK</pre></html>").split("\n") == [
        "ITEM 7A.",
        "MARKET RISK",
    ]
    plain = (
        "<DOCUMENT>\n<TYPE>10-K\n<TEXT>\nITEM 7. MANAGEMENT'S DISCUSSION AND ANALYSIS\n"
        + FILL
        + "\n<TABLE>\n<CAPTION>\n<S>          <C>\nRevenue      100\n</TABLE>\n<PAGE>\n"
        + "ITEM 7A. QUANTITATIVE\nx"
    )
    got = sections.extract_section(sections.filing_text(plain), "10-K", "mdna")
    assert got["status"] == "ok" and "QUANTITATIVE" not in got["text"]
    assert len(sections.filing_text(plain).split("\n")) >= 6  # SGML markers do not make it HTML


# ---------------------------------------------------------------- table of contents, missing items


def test_table_of_contents_entries_are_not_selected():
    got = _mdna(_10k(f"<p>{TAIL}</p><p>Item 7A. Quantitative and Qualitative Disclosures</p>"))
    assert got["candidates"] == 2  # contents line and body heading
    # the body heading is chosen (a "PART II" line directly above it is part of the start match,
    # as in version 1); no contents row with its page number is included
    assert got["text"].split("\n")[1].startswith("Item 7. Management")
    assert "Revenue rose" in got["text"] and "Disclosures 55" not in got["text"]


def test_10q_without_item_3_ends_at_item_4():
    # samples 2 and 18: the 10-Q has no Part I Item 3, so MD&A runs to Item 4
    doc = (
        "<p>Item 2. Management's Discussion and Analysis of Financial Condition</p>"
        f"<p>{FILL}</p><p>As discussed in Item 3 of our 2007 Form 10-K, product liability claims"
        " continue.</p><p>Item 4. Controls and Procedures</p><p>Evaluation of controls.</p>"
        "<p>PART II</p><p>Item 1. Legal Proceedings</p>"
    )
    got = sections.extract_section(sections.filing_text(doc), "10-Q", "mdna")
    assert "product liability claims" in got["text"] and "Evaluation of controls" not in got["text"]


def test_10k_without_item_7a_ends_at_item_8():
    doc = _10k(f"<p>{TAIL}</p>", toc=False)
    got = _mdna(doc)
    assert "Liquidity remained strong" in got["text"] and "See page F-1" not in got["text"]


def test_no_end_heading_falls_back_to_document_end():
    doc = f"<p>Item 7. Management's Discussion and Analysis</p><p>{FILL}</p>"
    assert _mdna(doc)["end_rule"] == "document_end"


# ---------------------------------------------------------------- risk factors and 10-Q preserved


def test_risk_factor_extraction_preserved():
    risk = " ".join(["Our supplier may fail to deliver parts on time."] * 60)
    k = (
        "<p>Item 1A. Risk Factors 12</p><p>Item 1B. Unresolved Staff Comments 20</p>"
        f"<p>Item 1A. Risk Factors</p><p>{risk}</p><p>Item 1B. Unresolved Staff Comments</p><p>None.</p>"
    )
    for p in (sections, sections_v1):
        got = p.extract_section(p.filing_text(k), "10-K", "risk_factors")
        assert got["status"] == "ok" and "Unresolved" not in got["text"] and "supplier" in got["text"]
    q = (
        "<p>PART II</p><p>Item 1A. Risk Factors</p><p>There have been no material changes to our risk"
        " factors.</p><p>Item 2. Unregistered Sales of Equity Securities and Use of Proceeds</p><p>None.</p>"
    )
    got = sections.extract_section(sections.filing_text(q), "10-Q", "risk_factors")
    assert got["status"] == "no_material_change" and "Unregistered" not in got["text"]
    k2 = f"<p>Item 1A. Risk Factors</p><p>{risk}</p><p>Item 2. Properties</p><p>We lease offices.</p>"
    got = sections.extract_section(sections.filing_text(k2), "10-K", "risk_factors")
    assert "We lease offices" not in got["text"]


def test_10q_mdna_ends_at_item_3():
    doc = (
        "<p>Item 2. Management&#146;s Discussion and Analysis of Financial Condition</p>"
        f"<p>{FILL}</p><p>Item 3. Quantitative and Qualitative Disclosures About Market Risk</p>"
        "<p>The information required by this item is included in Part I, Item 2.</p>"
        "<p>Item 4. Controls and Procedures</p>"
    )
    got = sections.extract_section(sections.filing_text(doc), "10-Q", "mdna")
    assert "information required by this item" not in got["text"]  # Item 3 body not included
    assert got["end_rule"] == "heading"


def test_heading_check_reports_reasons():
    t = "We refer to the discussion in Part II, and\nItem 7A. Quantitative and Qualitative Disclosures."
    pos = t.index("Item 7A")
    r = sections.heading_check(t, pos, "10-K")
    assert r["continues_sentence"] and not r["heading"]
    t2 = "Prior paragraph ends here.\nItem 7A. Quantitative and Qualitative Disclosures About Market Risk"
    assert sections.heading_check(t2, t2.index("Item 7A"), "10-K")["heading"]
