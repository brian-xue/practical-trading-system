"""scripts/download_edgar.py end to end with a fake SEC client (no network)."""

import importlib.util
import io
import json
import zipfile
from pathlib import Path

import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from pts.data.checks import expected_sessions
from pts.data.store import load_snapshot, resolve_snapshot, write_snapshot
from pts.data.synthetic import make_synthetic, make_synthetic_members

ROOT = Path(__file__).resolve().parents[1]


def _load_script():
    spec = importlib.util.spec_from_file_location("download_edgar", ROOT / "scripts" / "download_edgar.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _form345(symbols: list[str], quarter_start: pd.Timestamp) -> bytes:
    d = (quarter_start + pd.Timedelta(days=20)).strftime("%d-%b-%Y").upper()
    sub = [
        "ACCESSION_NUMBER\tFILING_DATE\tDOCUMENT_TYPE\tISSUERCIK\tISSUERNAME\tISSUERTRADINGSYMBOL\tAFF10B5ONE"
    ]
    own = ["ACCESSION_NUMBER\tRPTOWNERCIK\tRPTOWNER_RELATIONSHIP\tRPTOWNER_TITLE"]
    tr = [
        "ACCESSION_NUMBER\tTRANS_DATE\tTRANS_CODE\tTRANS_SHARES\tTRANS_PRICEPERSHARE\t"
        "TRANS_ACQUIRED_DISP_CD\tDIRECT_INDIRECT_OWNERSHIP"
    ]
    for i, s in enumerate(symbols):
        acc = f"{quarter_start:%Y%m}-{i}"
        sub.append(f"{acc}\t{d}\t4\t{1000 + i}\t{s} Inc\t{s}\t")
        own.append(f"{acc}\t9\tDirector\t")
        tr.append(f"{acc}\t{d}\tP\t1000\t50\tA\tD")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, lines in (("SUBMISSION", sub), ("REPORTINGOWNER", own), ("NONDERIV_TRANS", tr)):
            z.writestr(f"{name}.tsv", "\n".join(lines) + "\n")
    return buf.getvalue()


def test_download_edgar_with_fake_client(tmp_path, monkeypatch):
    sessions = expected_sessions(pd.Timestamp("2016-01-04"), pd.Timestamp("2018-12-31"))
    _etf, factors = make_synthetic(sessions, seed=2)
    bars, spells = make_synthetic_members(sessions, 12, seed=2)
    monkeypatch.chdir(tmp_path)
    write_snapshot(
        {"bars": bars, "factors": factors, "membership": spells},
        {"config": {"name": "sp500_daily_v1"}, "synthetic": True},
    )
    mod = _load_script()
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setenv("SEC_USER_AGENT", "Test Person test@example.com")
    symbols = sorted(spells["symbol"].unique())

    class Fake:
        def __init__(self, *a, **k):
            pass

        def form345(self, y, q):
            return _form345(symbols, pd.Period(f"{y}Q{q}").start_time)

        def ticker_list(self):
            return {}

        def submissions(self, cik):
            hol = USFederalHolidayCalendar().holidays("2015-01-01", "2020-01-01")
            days = [d for d in sessions[5::21] if d not in hol]  # EDGAR is shut on federal holidays
            return [
                {
                    "name": "X",
                    "sic": "1000",
                    "filings": {
                        "recent": {
                            "accessionNumber": [f"{cik}-{k}" for k in range(len(days))],
                            "filingDate": [str(d.date()) for d in days],
                            "acceptanceDateTime": [f"{d.date()}T07:15:00.000Z" for d in days],
                            "form": ["8-K"] * len(days),
                            "items": ["2.02,9.01"] * len(days),
                        },
                        "files": [],
                    },
                }
            ]

    monkeypatch.setattr(mod.edgar, "SecClient", Fake)
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text(
        "name: sp500_edgar_v1\nbase_snapshot: latest:sp500_daily_v1\nform345_start: '2015-10-01'\n"
        "form345_end: null\nacceptance_match_min: 0.95\nduplicate_event_sessions: 3\n"
    )
    assert mod.main(str(cfg)) == 0
    snap = resolve_snapshot("latest:sp500_edgar_v1")
    _m, data = load_snapshot(snap)
    assert {"bars", "membership", "issuers", "earnings_events", "insider_purchases"} <= set(data)
    ev = data["earnings_events"]
    assert len(ev) and (ev["event_session"] == ev["acceptance_local"].dt.normalize()).all()  # before the open
    assert len(data["insider_purchases"]) and data["insider_purchases"]["director"].all()
    report = json.loads((tmp_path / "reports" / "h4" / f"coverage__{snap.name}.json").read_text())
    assert report["acceptance_time_reading"]["used"] == "eastern"
    assert report["issuer_match"]["by_method"].get("form345", 0) >= len(symbols) - 1
