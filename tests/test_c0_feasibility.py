from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _load():
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("c0", ROOT / "scripts" / "c0_event_feasibility.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Resp:
    def __init__(self, content: bytes):
        self.content = content


def install_fakes(c0, monkeypatch, ciks=(201, 202)):
    """Fake SEC client and XBRL snapshot for two issuers, 2010-2021 (shared with the power audit test)."""
    ciks = list(ciks)

    def subs(cik):
        acc, form, fdate, prim, accept, items = [], [], [], [], [], []
        for y in range(2010, 2022):
            for m, it in ((2, "2.02,9.01"), (5, "2.02,9.01"), (8, "2.02"), (11, "2.02"), (6, "5.02")):
                a = f"0000{cik}-{y % 100:02d}-{len(acc):06d}"
                acc.append(a)
                form.append("8-K")
                fdate.append(f"{y}-{m:02d}-10")
                prim.append("ex.htm")
                accept.append(f"{y}-{m:02d}-10T16:10:00.000Z")
                items.append(it)
        return [
            {
                "filings": {
                    "recent": {
                        "accessionNumber": acc,
                        "form": form,
                        "filingDate": fdate,
                        "primaryDocument": prim,
                        "acceptanceDateTime": accept,
                        "items": items,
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
            return _Resp(
                b"<p>Item 5.02</p><p>Jane Roe resigned as Chief Financial Officer effective May 1.</p>"
            )

    rows = []
    for cik in ciks:
        for y in range(2010, 2022):
            for qn, (sm, em) in enumerate(((1, 3), (4, 6), (7, 9))):
                start, end = (
                    pd.Timestamp(f"{y}-{sm:02d}-01"),
                    pd.Timestamp(f"{y}-{em:02d}-01") + pd.offsets.MonthEnd(0),
                )
                rows.append(
                    (
                        cik,
                        start,
                        end,
                        1.0 + 0.05 * y % 7 + qn * 0.03 + 0.01 * ((y + qn) % 3),
                        end + pd.Timedelta(days=45),
                    )
                )
    facts = pd.DataFrame(rows, columns=["cik", "start", "end", "val", "filed"]).assign(
        taxonomy="us-gaap",
        tag="EarningsPerShareDiluted",
        unit="USD/shares",
        accn="x",
        fy=None,
        fp=None,
        form="10-Q",
    )
    facts["qtrs"] = 1
    cmap = pd.DataFrame(
        {
            "universe": "sp500",
            "symbol": ["A", "B"],
            "cik": ciks,
            "start": pd.Timestamp("2005-01-01"),
            "end": pd.NaT,
        }
    )
    monkeypatch.setattr(c0.edgar, "SecClient", FakeClient)
    monkeypatch.setattr(c0, "resolve_snapshot", lambda s: s)
    monkeypatch.setattr(
        c0, "load_snapshot", lambda s: ({"snapshot_id": "t"}, {"xbrl_cik_map": cmap, "xbrl_facts": facts})
    )


def test_c0_end_to_end(tmp_path, monkeypatch):
    c0 = _load()
    install_fakes(c0, monkeypatch)
    rc = c0.main(
        [
            "--skip-form345",
            "--sample-502",
            "5",
            "--store",
            str(tmp_path / "s"),
            "--report-dir",
            str(tmp_path / "r"),
        ]
    )
    assert rc == 0
    rep = json.loads((tmp_path / "r" / "event_feasibility__t.json").read_text())
    fam = rep["eightk"]["families"]["management_change"]
    assert fam["events"] == 2 * 12 and fam["with_earnings_share"] == 0.0 and fam["after_close_share"] == 1.0
    assert rep["eightk"]["earnings_8k"] == 2 * 12 * 4
    assert rep["item_502_text"]["classes"] == {"top_departure": 5}
    assert rep["earnings_surprise"]["sue_available_share"] > 0
    assert rep["earnings_surprise"]["gap_days_from_earnings_8k_to_xbrl_filing"]["matched_share"] > 0.5
    dep = rep["eightk"]["dependence"]["earnings"]["profile"]
    assert dep["events"] == 2 * 12 * 4 and dep["issuers"] == 2
    assert "rho_0.05" in dep["by_assumed_same_day_correlation"]
    assert rep["eightk"]["simultaneous_with_earnings_8k"]["management_change"]["events"] == 24
    assert rep["eightk"]["timestamps"]["acceptance_missing_share"] == 0.0
    assert "under_3_earnings_8k_share" in rep["eightk"]["missing_events"]
    assert rep["earnings_surprise"]["dependence"]["events"] > 0
