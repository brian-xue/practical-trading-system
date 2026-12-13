"""H-7 probe parsers: SEC fund tickers, EDGAR Atom listings, N-PORT XML, iShares CSV."""

from pts.data.fund_holdings import (
    equity_holdings,
    parse_browse_atom,
    parse_ishares_csv,
    parse_nport,
    series_for_tickers,
)

ATOM = b"""<?xml version="1.0" encoding="ISO-8859-1" ?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><content type="text/xml">
<accession-number>0001752724-24-000001</accession-number>
<filing-date>2024-02-27</filing-date>
<filing-href>https://www.sec.gov/Archives/edgar/data/1100663/000175272424000001/0001752724-24-000001-index.htm</filing-href>
<filing-type>NPORT-P</filing-type>
</content></entry>
<entry><content type="text/xml">
<accession-number>x</accession-number><filing-date>2024-01-01</filing-date>
<filing-href>https://evil.example/Archives/edgar/data/1/2/x-index.htm</filing-href>
<filing-type>NPORT-P</filing-type>
</content></entry>
</feed>"""

NPORT = b"""<edgarSubmission xmlns="http://www.sec.gov/edgar/nport"><formData>
<genInfo><repPdDate>2023-12-31</repPdDate></genInfo>
<invstOrSecs>
<invstOrSec><name>Acme Corp</name><lei>X</lei><title>Acme Corp</title><cusip>000000001</cusip>
<identifiers><isin value="US0000000011"/><ticker value="ACME"/></identifiers>
<balance>100</balance><units>NS</units><valUSD>5000.5</valUSD><pctVal>0.5</pctVal>
<assetCat>EC</assetCat><invCountry>US</invCountry></invstOrSec>
<invstOrSec><name>Cash fund</name><cusip>000000002</cusip>
<identifiers><isin value="US0000000029"/></identifiers>
<balance>1</balance><valUSD>10</valUSD><pctVal>0.1</pctVal><assetCat>STIV</assetCat></invstOrSec>
</invstOrSecs></formData></edgarSubmission>"""

CSV = (
    "\ufeffiShares Core S&P Small-Cap ETF\n"
    'Fund Holdings as of,"Jun 30, 2016"\n'
    'Inception Date,"May 22, 2000"\n \n'
    "Ticker,Name,Sector,Asset Class,Market Value,Weight (%)\n"
    '"ACME","ACME CORP","Industrials","Equity","1,000","0.50"\n'
    '"USD","USD CASH","Cash","Cash","10","0.01"\n \n'
    '"The content contained herein"\n'
)


def test_series_lookup():
    mf = {
        "fields": ["cik", "seriesId", "classId", "symbol"],
        "data": [[1100663, "S000004354", "C000012", "IJR"]],
    }
    assert series_for_tickers(mf, ["IJR", "IWM"]) == {
        "IJR": {"cik": 1100663, "series_id": "S000004354", "class_id": "C000012"}
    }


def test_atom_keeps_only_edgar_archive_links():
    f = parse_browse_atom(ATOM)
    assert len(f) == 1 and f[0]["folder"].endswith("/000175272424000001")


def test_nport_parse_and_equity_filter():
    rep, h = parse_nport(NPORT)
    assert rep == "2023-12-31" and len(h) == 2
    eq = equity_holdings(h)
    assert list(eq["ticker"]) == ["ACME"] and eq["value_usd"].iloc[0] == 5000.5


def test_ishares_csv():
    as_of, rows = parse_ishares_csv(CSV)
    assert as_of == "Jun 30, 2016" and len(rows) == 2 and rows["Ticker"].iloc[0] == "ACME"
