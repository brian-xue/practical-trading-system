# 06 Sources and how far each was checked

2027-01-01. **Opened** means the page named was fetched in this round and the quoted figures were
found there. Where the page is an abstract, only the abstract was read. Long papers were read in part.
**Helper** means a research helper read it and the figure was not checked a second time. Treat those as
leads.

## Opened: research

| Source | Used for | Status of the work |
|---|---|---|
| [Lazarus, Stanton, Walden, Option-Implied Event Risk](https://ebenlazarus.github.io/EventRisk.pdf), Nov 2026 | Event variance from two expiries | Draft |
| [Alikhver, American option pricing around earnings](https://alikhver.com/papers/alikhver-2026-american-option-pricing-around-earnings.pdf), 2026 | Implied against realized event variance | Single author, not refereed |
| [Milian](https://www.mdpi.com/1911-8074/16/5/270), 2023 | Implied against past moves, spreads | Journal (JRFM) |
| [Martin, Shi](https://www.fmg.ac.uk/sites/default/files/2025-10/DP936.pdf), 2025 | Crash probability bound | Discussion paper |
| [Li, Tang](https://fmai.memberclicks.net/assets/docs/Derivatives2021/VolatilityML_Tang.pdf), 2021 | Implied against HAR | Working paper |
| [Christensen, Siggaard, Veliyev](https://repec.econ.au.dk/repec/creates/rp/21/rp21_03.pdf), 2021 | One-day volatility | Working paper version |
| [Becker, Clements, White](https://core.ac.uk/download/10896152.pdf), 2007 | VIX against models | Repository copy |
| [Taylor, Yadav, Zhang](https://econpapers.repec.org/RePEc:eee:jbfina:v:34:y:2010:i:4:p:871-881), 2010 | Single-stock implied volatility | Journal, abstract |
| [Dew-Becker, Giglio](https://www.chicagofed.org/publications/working-papers/2025/2025-17), 2025 | Fading variance premium | Working paper |
| [Muravyev, Pearson, Pollet](https://ideas.repec.org/a/eee/jfinec/v172y2025ics0304405x25001618.html), 2025 | Borrow fees explain skew | Journal, abstract |
| [Muravyev, Pearson, Broussard](https://ideas.repec.org/a/eee/jfinec/v107y2013i2p259-283.html), 2013 | No price discovery in options | Journal, abstract |
| [Pan, Poteshman](https://www.nber.org/papers/w10925), 2006 | Signed option volume | Abstract |
| [Johnson, So](https://econpapers.repec.org/RePEc:eee:jfinec:v:106:y:2012:i:2:p:262-286), 2012 | Option-to-stock volume | Journal, abstract |
| [Patel and co-authors](https://ideas.repec.org/a/eee/finmar/v47y2020ics1386418119303544.html), 2020 | Options lead on a quarter of news | Journal, abstract |
| [Dong](https://benny.aeaweb.org/conference/2026/program/paper/27z3hKsB) | Options share below 3% | Conference paper |
| [arXiv 2608.26115](https://arxiv.org/abs/2608.26115), 2026 | Signals by period, 2015-2026 | Preprint, abstract |
| [Martin and co-authors](https://andrewjmwang.github.io/files/papers/mrww_v7.pdf) | Option-implied returns against analysts | Draft |
| [Back, Crotty, Kazempour](https://ideas.repec.org/a/eee/jfinec/v144y2022i3p732-760.html), 2022 | Return bounds not tight | Journal, abstract |
| [Jackwerth, Menner](https://ideas.repec.org/a/eee/jfinec/v137y2020i3p723-739.html), 2020 | Recovery theorem fails | Journal, abstract |
| [Cederburg and co-authors](https://econpapers.repec.org/RePEc:eee:jfinec:v:138:y:2020:i:1:p:95-117), 2020 | Volatility-managed portfolios | Journal, abstract |
| [Schindelhauer, Zhou](https://dnb.nl/media/hordszwd/working-paper-no-613_tcm47-379849.pdf), 2018 | Ten-day loss limits | Working paper |
| [FlashAlpha](https://flashalpha.com/articles/gex-dex-vex-chex-8-year-backtest-spy-vix-control) | Dealer gamma adds little to VIX | Vendor article, part behind a login |

## Opened: data and market rules

| Source | Used for |
|---|---|
| [MarketData.app option chain](https://www.marketdata.app/docs/api/options/chain) and [terms](https://www.marketdata.app/terms) | Fields, 16:00 stamp, credits, storage |
| ThetaData documentation, prices and terms | Daily record, plans, deletion |
| [Alpaca market data](https://docs.alpaca.markets/docs/about-market-data-api) and [option history](https://docs.alpaca.markets/docs/historical-option-data) | Indicative feed, limits |
| [Massive market data terms](https://massive.com/legal/market-data-terms-of-service) | 30-day deletion |
| [schwabr notes](https://stat.ethz.ch/CRAN/web/packages/schwabr/readme/README.html) | Schwab fields and seven-day sign-in, second-hand |
| Public.com API documentation | Quote times, fields |
| Cboe notices; SEC release 34-104624 | New session, zero quotes, Monday and Wednesday expiries |

## Helper only, not re-checked

Driessen, Maenhout and Vilkov (the size of the single-stock gap); Goyal, Welch and Zafirov (variance
premium out of sample); Kempf, Korn and Sassning; Jones and Wang; Conrad, Dittmar and Ghysels; Xing,
Zhang and Zhao; Stilger, Kostakis and Poon; Chen and Velikov; Chen, Li and Yang; the share of earnings
news outside trading hours (arXiv 2601.08962); the study keeping 3,817 of 23,314 announcements (Liu and
co-authors 2023). Data: Databento, ORATS, EODHD, IBKR, FirstRate, Cboe DataShop, tastytrade, Tradier,
OptionsDX, Massive plans and prices.

## Could not be opened

- Schwab's own developer documentation (needs a login).
- Full text of several journal papers, so only abstracts were used.
- Papers we wanted and did not read: Patell and Wolfson on implied volatility around earnings,
  Isakov and Pérignon, Van Buskirk, the original Moreira and Muir, and Poon and Granger's review.
- All market-data services themselves. No data field was tested.

## Gaps in the literature, as far as we could find

1. Whether implied moves or skew improve a discretionary investor's stock picks.
2. A direct comparison of implied move, past moves and their blend on absolute error.
3. Trimming a position by implied move before a report.

Not finding a study is not proof that none exists.
