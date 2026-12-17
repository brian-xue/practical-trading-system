from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _load():
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("b0", ROOT / "scripts" / "b0_text_feasibility.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Resp:
    def __init__(self, content: bytes):
        self.content = content


def _doc(cik: int, year: int, form: str) -> bytes:
    shared = "This report contains forward-looking statements within the meaning of the securities laws."
    word = {101: "apples", 102: "boats", 103: "cables", 104: "drills", 105: "engines", 106: "fabric"}[cik]
    risk = " ".join([f"Our {word} business faces supply risk for its main product line."] * 40)
    if year == 2021:
        risk += " A new regulation may restrict sales of our main product in several large markets."
    mdna = " ".join([f"Sales of {word} rose in fiscal {year} because demand improved."] * 40)
    if form == "10-K":
        body = (
            f"<p>Item 1A. Risk Factors</p><p>{shared} {risk}</p><p>Item 1B. Unresolved</p>"
            f"<p>Item 7. Management's Discussion and Analysis</p><p>{shared} {mdna}</p>"
            "<p>Item 8. Financial</p>"
        )
    else:
        body = (
            f"<p>Part I</p><p>Item 2. Management's Discussion and Analysis</p><p>{mdna}</p>"
            "<p>Item 3. Market</p><p>Part II</p><p>Item 1A. Risk Factors</p>"
            "<p>There have been no material changes.</p><p>Item 2. Sales</p>"
        )
    return f"<html><body>{body}</body></html>".encode()


def install_fakes(b0, monkeypatch):
    """Fake SEC client and CIK map for six issuers, 2019-2021 (shared with the B-0 audit test)."""
    ciks = [101, 102, 103, 104, 105, 106]
    docs = {}

    def subs(cik):
        acc, form, fdate, rdate, prim, accept = [], [], [], [], [], []
        for y in (2019, 2020, 2021):
            for form_, md, rd in (
                ("10-K", f"{y}-02-20", f"{y - 1}-12-31"),
                ("10-Q", f"{y}-05-01", f"{y}-03-31"),
            ):
                a = f"0000{cik}-{y % 100:02d}-{len(acc):06d}"
                acc.append(a)
                form.append(form_)
                fdate.append(md)
                rdate.append(rd)
                prim.append("doc.htm")
                accept.append(f"{md}T16:30:00.000Z")
                docs[a] = _doc(cik, y, form_)
        return [
            {
                "filings": {
                    "recent": {
                        "accessionNumber": acc,
                        "form": form,
                        "filingDate": fdate,
                        "reportDate": rdate,
                        "primaryDocument": prim,
                        "acceptanceDateTime": accept,
                        "items": [""] * len(acc),
                    },
                    "files": [],
                }
            }
        ]

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def submissions(self, cik):
            return subs(cik)

        def get(self, url):
            acc = url.split("/")[-2]
            for k, v in docs.items():
                if k.replace("-", "") == acc:
                    return _Resp(v)
            raise KeyError(url)

    cmap = pd.DataFrame(
        {
            "universe": "sp500",
            "symbol": [f"S{c}" for c in ciks],
            "cik": ciks,
            "start": "2010-01-01",
            "end": None,
        }
    )
    monkeypatch.setattr(b0.edgar, "SecClient", FakeClient)
    monkeypatch.setattr(b0, "resolve_snapshot", lambda s: s)
    monkeypatch.setattr(b0, "load_snapshot", lambda s: ({"snapshot_id": "test-xbrl"}, {"xbrl_cik_map": cmap}))


def test_b0_end_to_end(tmp_path, monkeypatch):
    b0 = _load()
    install_fakes(b0, monkeypatch)
    rc = b0.main(
        [
            "--companies",
            "6",
            "--store",
            str(tmp_path / "store"),
            "--report-dir",
            str(tmp_path / "rep"),
            "--audit-dir",
            str(tmp_path / "audit"),
        ]
    )
    assert rc == 0
    rep = json.loads((tmp_path / "rep" / "text_feasibility__test-xbrl.json").read_text())
    assert rep["filings"]["total"] == 36 and rep["filings"]["fetch_failures"] == 0
    assert rep["extraction"]["10-K:risk_factors"]["all_years"] == {"ok": 1.0}
    assert rep["extraction"]["10-Q:risk_factors"]["all_years"] == {"no_material_change": 1.0}
    assert rep["timing"]["after_close_share"] == 1.0
    assert rep["change_coverage_share"] > 0.5
    # the shared sentence is removed as boilerplate; the 2021 risk text has a new sentence
    assert rep["boilerplate_share"]["10-K:risk_factors"]["median"] > 0
    cmp = rep["corpus_window_comparison"]["by_mode"]
    assert set(cmp) == {"rolling", "expanding", "prior_year", "calendar_year_lookahead"}
    # the first filings of the sample cannot see a prior-year corpus, so prior_year removes less
    assert (
        cmp["prior_year"]["boilerplate_share_median"]
        <= cmp["calendar_year_lookahead"]["boilerplate_share_median"]
    )
    store_manifest = (tmp_path / "store" / "manifest.jsonl").read_text().splitlines()
    assert len(store_manifest) == 36
    # a rerun reads the store and fetches nothing
    rc = b0.main(
        [
            "--companies",
            "6",
            "--store",
            str(tmp_path / "store"),
            "--report-dir",
            str(tmp_path / "rep"),
            "--audit-dir",
            str(tmp_path / "audit"),
        ]
    )
    assert len((tmp_path / "store" / "manifest.jsonl").read_text().splitlines()) == 36
