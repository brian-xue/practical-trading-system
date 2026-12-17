from __future__ import annotations

import pandas as pd
import pytest

from pts.text import filings, measures, sections


def _html_10k(risk: str, mdna: str) -> str:
    toc = "<p>Item 1A. Risk Factors 12</p><p>Item 7. Management's Discussion and Analysis 30</p>"
    return (
        "<html><body><ix:header><div>hidden xbrl</div></ix:header>"
        f"<div>{toc}</div><p>Item 1. Business</p><p>We make things.</p>"
        f"<p><b>ITEM 1A.</b> RISK FACTORS</p><p>{risk}</p><p>Item 1B. Unresolved Staff Comments</p>"
        "<p>None.</p><p>Item 2. Properties</p>"
        f"<p>Item 7. Management&#8217;s Discussion and Analysis of Financial Condition</p><p>{mdna}</p>"
        "<p>Item 7A. Quantitative and Qualitative Disclosures</p><p>Item 8. Financial Statements</p>"
        "</body></html>"
    )


def test_sections_skip_table_of_contents_and_hidden_xbrl():
    risk = " ".join(["Our supplier may fail to deliver parts on time."] * 60)
    mdna = " ".join(["Revenue grew because demand for our products rose."] * 60)
    text = sections.filing_text(_html_10k(risk, mdna))
    assert "hidden xbrl" not in text
    got = sections.extract_sections(text, "10-K")
    assert got["risk_factors"]["status"] == "ok"
    assert got["risk_factors"]["candidates"] == 2  # table of contents and the real heading
    assert "supplier" in got["risk_factors"]["text"] and "Unresolved" not in got["risk_factors"]["text"]
    assert got["mdna"]["status"] == "ok" and "Revenue grew" in got["mdna"]["text"]


def test_short_section_statuses():
    q = (
        "<p>Part II</p><p>Item 1A. Risk Factors</p>"
        "<p>There have been no material changes to the risk factors.</p><p>Item 2. Unregistered Sales</p>"
    )
    got = sections.extract_sections(sections.filing_text(q), "10-Q")
    assert got["risk_factors"]["status"] == "no_material_change"
    assert got["mdna"]["status"] == "missing"
    k = (
        "<p>Item 7. Management's Discussion and Analysis</p>"
        "<p>The information is incorporated herein by reference to Exhibit 13.</p><p>Item 8. Financial</p>"
    )
    assert sections.extract_sections(sections.filing_text(k), "10-K")["mdna"]["status"] == "by_reference"


def test_change_measures_and_boilerplate():
    base = "We sell widgets to retailers in North America. Our margins depend on steel prices this year."
    same = measures.change_measures(base, base)
    assert same["cosine"] == pytest.approx(1.0) and same["new_share"] == 0.0 and same["log_len"] == 0.0
    new = base + " A new competitor entered our main market and cut prices sharply last quarter."
    ch = measures.change_measures(new, base)
    assert ch["new_share"] == pytest.approx(1 / 3) and ch["removed_share"] == 0.0 and ch["cosine"] < 1.0
    legal = "This report contains forward-looking statements within the meaning of the 1995 Act."
    names = ["apples", "boats", "cables", "drills", "engines", "fabric"]
    docs = [
        (c, legal + " " + f"Our company sells {n} to customers in many markets now.")
        for c, n in enumerate(names)
    ]
    keys = measures.boilerplate_keys(docs, min_firms=5)
    kept, share = measures.strip_boilerplate(docs[0][1], keys)
    assert "forward-looking" not in kept and share == pytest.approx(0.5)


def test_numbers_do_not_make_a_sentence_new():
    a = "Net sales were $1,200 million in fiscal 2020 compared with the prior year."
    b = "Net sales were $1,350 million in fiscal 2021 compared with the prior year."
    assert measures.change_measures(b, a)["new_share"] == 0.0


def test_periodic_filings_prior_and_urls():
    subs = pd.DataFrame(
        {
            "accessionNumber": [
                "0000001-20-000001",
                "0000001-20-000002",
                "0000001-21-000003",
                "0000001-21-000004",
                "0000001-21-000005",
            ],
            "form": ["10-K", "10-Q", "10-K", "10-K/A", "10-Q"],
            "filing_date": pd.to_datetime(
                ["2020-02-20", "2020-05-01", "2021-02-18", "2021-03-01", "2021-04-30"]
            ),
            "primaryDocument": ["a.htm", "b.htm", "c.htm", "d.htm", "e.htm"],
        }
    ).assign(cik=1)
    f = filings.periodic_filings(subs)
    assert list(f["base_form"]) == ["10-K", "10-Q", "10-K", "10-K", "10-Q"]
    assert list(f["is_amendment"]) == [False, False, False, True, False]
    prior = filings.prior_comparable(f)
    assert prior[2] == "0000001-20-000001" and prior[4] == "0000001-20-000002" and pd.isna(prior[3])
    assert filings.document_url(1, "0000001-21-000003", "c.htm").endswith("/data/1/000000121000003/c.htm")
    with pytest.raises(ValueError):
        filings.document_url(1, "0000001-21-000003", "../x.htm")


def test_store_is_immutable(tmp_path):
    store = filings.TextStore(tmp_path)
    rec = store.put(1, "0000001-21-000003", "htm", b"<p>hi</p>", "https://www.sec.gov/x")
    assert store.get(1, "0000001-21-000003", "htm") == b"<p>hi</p>"
    assert store.put(1, "0000001-21-000003", "htm", b"<p>hi</p>", "u")["sha256"] == rec["sha256"]
    with pytest.raises(ValueError):
        store.put(1, "0000001-21-000003", "htm", b"<p>changed</p>", "u")


def test_usable_session_delay():
    sessions = pd.bdate_range("2021-01-04", periods=10)
    first = pd.Series(pd.to_datetime(["2021-01-05", None, "2021-01-14"]))
    out = measures.usable_session(first, sessions, 1)
    assert out[0] == pd.Timestamp("2021-01-06") and pd.isna(out[1]) and out[2] == pd.Timestamp("2021-01-15")
    assert pd.isna(measures.usable_session(first, sessions, 2)[2])


def test_lm_loader(tmp_path):
    p = tmp_path / "lm.csv"
    p.write_text("Word,Negative,Uncertainty\nLOSS,2009,0\nMAY,0,2009\n")
    lm = measures.load_lm_dictionary(p)
    tone = measures.tone_measures("We may report a loss and we expect growth", lm)
    assert lm["negative"] == {"loss"} and tone["lm_uncertainty"] > 0 and tone["forward_looking"] > 0
