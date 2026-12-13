"""Stage 1 audit (P0-1): the date each N-PORT-P holdings report became public.

For every fund in the small-cap snapshot (IWM, IJH, IJR) this reads EDGAR's filing list
(a few small Atom pages per fund) and, for each filing, the report period date from the
holdings file download_smallcap.py already cached (data/raw/holdings/nport/...; a filing not
in the cache is fetched once). It writes, per fund, every original and amended N-PORT-P with
its report date, filing date and accession number to

    reports/audit/nport_filing_dates.json

That file holds public SEC metadata only (no holdings, no prices) and is committed, so
corrected runs (availability: filing_date) are reproducible.

Usage:  uv run python scripts/fetch_nport_filing_dates.py [--funds IWM IJH IJR]
Needs SEC_USER_AGENT in .env. Read-only; nothing is ordered or bought.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _env import load_env

from pts.data.edgar import SecClient
from pts.data.fund_holdings import (
    BROWSE_URL,
    MF_TICKERS_URL,
    parse_browse_atom,
    parse_nport,
    series_for_tickers,
)

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "raw" / "holdings"
OUT = ROOT / "reports" / "audit" / "nport_filing_dates.json"
FORMS = ("NPORT-P", "NPORT-P/A")


def filings(sec: SecClient, series: str, form: str) -> list[dict]:
    out, start = [], 0
    while True:
        page = parse_browse_atom(sec.get(BROWSE_URL.format(series=series, form=form, start=start)).content)
        out += [f for f in page if f["form"] == form]
        if len(page) < 100:
            return out
        start += 100


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--funds", nargs="+", default=["IWM", "IJH", "IJR"])
    args = ap.parse_args()
    load_env()
    ua = os.getenv("SEC_USER_AGENT", "")
    if not ua:
        print("SEC_USER_AGENT is not set in .env")
        return 2
    sec = SecClient(ua, CACHE)
    mf = json.loads(sec.cached_bytes(MF_TICKERS_URL, "company_tickers_mf.json"))
    series = series_for_tickers(mf, [f.upper() for f in args.funds])
    result: dict = {"fetched_at": datetime.now(UTC).isoformat(timespec="seconds"), "funds": {}}
    for t in args.funds:
        t = t.upper()
        if t not in series:
            print(f"{t}: not in the SEC fund ticker list")
            return 1
        rows = []
        for form in FORMS:
            for f in filings(sec, series[t]["series_id"], form):
                # the original files are already cached under the same names as the download used
                name = f"nport/{t}/{f['accession']}.xml"
                rep, _ = parse_nport(sec.cached_bytes(f"{f['folder']}/primary_doc.xml", name))
                rows.append(
                    {
                        "form": form,
                        "report_date": rep,
                        "filing_date": f["filing_date"],
                        "accession": f["accession"],
                    }
                )
        rows.sort(key=lambda r: (r["report_date"] or "", r["filing_date"]))
        result["funds"][t] = rows
        orig = [r for r in rows if r["form"] == "NPORT-P" and r["report_date"]]
        lags = sorted(
            (datetime.fromisoformat(r["filing_date"]) - datetime.fromisoformat(r["report_date"])).days
            for r in orig
        )
        print(
            f"{t}: {len(orig)} original reports, {len(rows) - len(orig)} amendments; days from report "
            f"date to filing: min {lags[0]}, median {lags[len(lags) // 2]}, max {lags[-1]}"
        )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=1))
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
