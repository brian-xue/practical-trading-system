"""S2-0: SEC-based ending classification, cash-price parsing and the source order of
delisting returns (pts.data.sec_events)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from pts.data import sec_events
from pts.data.delisting import SCENARIOS


def _subs(rows):
    """A submissions JSON (main file layout) from (form, date, items, accession, primary)."""
    keys = sec_events.SUBMISSION_KEYS
    recent = {k: [] for k in keys}
    for form, date, items, acc, prim in rows:
        recent["accessionNumber"].append(acc)
        recent["filingDate"].append(date)
        recent["acceptanceDateTime"].append(date + "T16:30:00.000Z")
        recent["form"].append(form)
        recent["items"].append(items)
        recent["primaryDocument"].append(prim)
    return [{"filings": {"recent": recent, "files": []}}]


LAST = pd.Timestamp("2021-06-15")


def test_merger_from_closing_8k():
    f = sec_events.submissions_frame(
        _subs(
            [
                ("DEFM14A", "2021-04-01", "", "a1", "p.htm"),
                ("8-K", "2021-06-16", "2.01,3.01,5.01,5.03", "a2", "close.htm"),
                ("25-NSE", "2021-06-16", "", "a3", "x.xml"),
            ]
        )
    )
    r = sec_events.classify_sec_ending(f, LAST)
    assert r["sec_class"] == "sec_merger"
    assert r["closing_8k"] == {"accession": "a2", "primary_document": "close.htm"}
    assert {e["accession"] for e in r["evidence"]} >= {"a2", "a3"}


def test_merger_from_delisting_plus_proxy_without_closing_8k():
    f = sec_events.submissions_frame(
        _subs([("SC 14D9", "2021-03-01", "", "b1", "p"), ("15-12G", "2021-06-25", "", "b2", "q")])
    )
    r = sec_events.classify_sec_ending(f, LAST)
    assert r["sec_class"] == "sec_merger" and r["closing_8k"] is None


def test_bankruptcy_beats_listing_notice_and_order_of_rules():
    f = sec_events.submissions_frame(
        _subs([("8-K", "2021-02-01", "3.01", "c1", "p"), ("8-K", "2021-05-20", "1.03,7.01", "c2", "q")])
    )
    assert sec_events.classify_sec_ending(f, LAST)["sec_class"] == "sec_bankruptcy"
    f2 = sec_events.submissions_frame(_subs([("8-K", "2021-02-01", "3.01", "c1", "p")]))
    assert sec_events.classify_sec_ending(f2, LAST)["sec_class"] == "sec_listing_failure"
    f3 = sec_events.submissions_frame(_subs([("25", "2021-06-20", "", "c3", "p")]))
    assert sec_events.classify_sec_ending(f3, LAST)["sec_class"] == "sec_deregistered"


def test_filings_outside_windows_are_ignored():
    f = sec_events.submissions_frame(
        _subs(
            [
                ("8-K", "2019-01-01", "1.03", "d1", "p"),  # bankruptcy years before
                ("8-K", "2021-09-01", "2.01", "d2", "q"),  # acquisition long after
                ("10-Q", "2021-05-10", "", "d3", "r"),
            ]
        )
    )
    assert sec_events.classify_sec_ending(f, LAST)["sec_class"] == "sec_no_evidence"
    assert sec_events.classify_sec_ending(None, LAST)["sec_class"] == "unmapped"


def test_parse_cash_consideration():
    text = sec_events.html_to_text(
        "<p>Each share of common stock was converted into the right to receive "
        "$12.50 in cash, without interest.</p><p>Holders will receive $12.50 per share in cash.</p>"
    )
    r = sec_events.parse_cash_consideration(text)
    assert r["cash_per_share"] == 12.5 and r["unique"] and not r["stock_component"]
    mixed = sec_events.parse_cash_consideration(
        "the right to receive $3.00 in cash and 0.25 shares of Parent common stock (the exchange ratio)"
    )
    assert mixed["cash_per_share"] == 3.0 and mixed["stock_component"]
    assert sec_events.parse_cash_consideration("no price here")["cash_per_share"] is None
    two = sec_events.parse_cash_consideration("$4.00 per share in cash ... $4.50 per share in cash")
    assert not two["unique"]


def test_resolve_returns_follows_source_order():
    s = pd.date_range("2021-01-01", periods=5)
    close_raw = pd.DataFrame(
        {"A": 10.0, "B": 10.0, "C": 10.0, "D": 10.0, "E": 10.0, "F": 10.0, "G": 10.0}, index=s
    )
    last = s[-1]
    endings = pd.DataFrame(
        {
            "symbol": list("ABCDEFG"),
            "last_session": last,
            "cls": [
                "acquisition_like",
                "distress_like",
                "unclassified",
                "unclassified",
                "distress_like",
                "ticker_change",
                "acquisition_like",
            ],
        }
    )
    sec = pd.DataFrame(
        {
            "symbol": list("ABCDEG"),
            "sec_class": [
                "sec_merger",
                "sec_merger",
                "sec_bankruptcy",
                "sec_no_evidence",
                "unmapped",
                "sec_merger",
            ],
            "cash_per_share": [10.5, 30.0, None, None, None, None],
            "cash_unique": [True, True, False, False, False, False],
            "stock_component": [False, False, False, False, False, False],
        }
    )
    verified = {"E": {"return": -0.9, "source": "plan"}}
    r = sec_events.resolve_returns(endings, sec, SCENARIOS["primary"], close_raw, verified).set_index(
        "symbol"
    )
    assert (
        r.at["A", "basis"] == "sec_cash"
        and np.isclose(r.at["A", "return"], 0.05)
        and not r.at["A", "imputed"]
    )
    # a cash price 3x the last close fails the sanity check: merger kept, price not trusted
    assert r.at["B", "basis"] == "sec_merger_close" and r.at["B", "return"] == 0.0 and r.at["B", "imputed"]
    assert r.at["C", "basis"] == "sec_distress" and r.at["C", "return"] == -0.55
    assert r.at["D", "basis"] == "heuristic" and r.at["D", "return"] == -0.30
    assert r.at["E", "basis"] == "verified" and r.at["E", "return"] == -0.9
    assert r.at["F", "basis"] == "none"
    assert r.at["G", "basis"] == "sec_merger_close"


def test_sale_out_of_bankruptcy_is_bankruptcy():
    f = sec_events.submissions_frame(
        _subs(
            [
                ("8-K", "2021-04-03", "1.03,7.01", "b1", "ch11.htm"),
                ("8-K", "2021-06-16", "2.01,3.01,5.01", "b2", "close.htm"),
                ("25-NSE", "2021-06-16", "", "b3", "x.xml"),
            ]
        )
    )
    r = sec_events.classify_sec_ending(f, LAST)
    assert r["sec_class"] == "sec_bankruptcy" and r["closing_8k"] is None
    # a bankruptcy filed only after the closing filing does not override the merger
    g = sec_events.submissions_frame(
        _subs(
            [
                ("8-K", "2021-06-16", "2.01,5.01", "c1", "close.htm"),
                ("8-K", "2021-07-20", "1.03", "c2", "x.htm"),
            ]
        )
    )
    assert sec_events.classify_sec_ending(g, LAST)["sec_class"] == "sec_merger"
