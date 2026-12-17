import importlib.util
import io
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("history_probe", ROOT / "scripts/history_probe.py")
hp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hp)


def _zip(df):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("supported_tickers.csv", df.to_csv(index=False))
    return b.getvalue()


def test_coverage_and_summary():
    tick = pd.DataFrame(
        {
            "ticker": ["AAA", "BRK-B", "CCC", "CCC"],
            "exchange": "NYSE",
            "assetType": "Stock",
            "priceCurrency": "USD",
            "startDate": ["2000-01-03", "1996-05-09", "2001-01-02", "2015-01-02"],
            "endDate": ["2026-12-01", "2026-12-01", "2010-06-30", "2026-12-01"],
        }
    )
    tt = hp.tiingo_table(_zip(tick))
    assert "BRK.B" in set(tt["symbol"])
    spells = pd.DataFrame(
        {
            "symbol": ["AAA", "BRK.B", "CCC", "DDD"],
            "start": pd.to_datetime(["2005-01-03", "2010-02-16", "2009-01-02", "2012-01-03"]),
            "end": pd.to_datetime([None, None, "2013-01-02", "2014-01-02"]),
        }
    )
    cov = hp.coverage(spells, tt).set_index("symbol")
    assert cov.loc["AAA", "covered"] and cov.loc["BRK.B", "covered"]
    assert cov.loc["CCC", "listed"] and not cov.loc["CCC", "covered"] and cov.loc["CCC", "reused"]
    assert not cov.loc["DDD", "listed"]
    rep = hp.summarise(cov.reset_index(), {"AAA"}, 500, 1000)
    assert rep["symbols"] == 4 and rep["download_estimate"]["months_at_symbol_limit"] == 1
    assert rep["covered_share_of_spells"] == 0.5
