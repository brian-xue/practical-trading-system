# X1 | Reconciliation by issuer and industry

Source SHA-256 `11aceb250c31d1ef031a5c9797b93b468178f632adf43538a7ec6a1114b27b67`.

Seven numeric fields per document. Each periodic filing supplies one reference set. Its paired release reuses that set retrospectively. Hits require an eligible spelling. Matches additionally require provisional table support. No owner labels enter these counts.

## Issuer coverage

| CIK | SIC | Form | Tagged / 7 | Periodic hits | Release hits | Matches P / R | Cut only |
|---|---|---|---:|---:|---:|---:|---:|
| 0000004977 | 6321 | 10-Q | 6 | 5 | 4 | 1 / 0 | 1 |
| 0000029905 | 3530 | 10-K | 4 | 1 | — | 0 / — | 3 |
| 0000073124 | 6022 | 10-Q | 5 | 4 | 4 | 0 / 0 | 1 |
| 0000093751 | 6022 | 10-Q | 5 | 4 | — | 0 / — | 1 |
| 0000815556 | 5200 | 10-Q | 6 | 6 | 6 | 1 / 1 | 0 |
| 0000854775 | 3576 | 10-Q | 7 | 7 | 6 | 2 / 2 | 0 |
| 0000857005 | 7372 | 10-Q | 7 | 7 | 6 | 0 / 0 | 0 |
| 0000890821 | 2834 | 10-Q | 4 | 4 | 2 | 0 / 0 | 0 |
| 0000912093 | 3674 | 10-Q | 7 | 7 | 6 | 2 / 1 | 0 |
| 0000926282 | 3661 | 10-Q | 6 | 1 | 5 | 0 / 0 | 5 |
| 0001090012 | 1311 | 10-Q | 5 | 3 | 2 | 0 / 0 | 2 |
| 0001383312 | 7389 | 10-Q | 6 | 6 | 6 | 1 / 1 | 0 |
| 0001406666 | 4899 | 10-Q | 6 | 6 | 0 | 2 / 0 | 0 |
| 0001425287 | 3711 | 10-Q | 7 | 7 | 5 | 1 / 1 | 0 |

P and R denote periodic filings and releases. A dash means no paired release. Cut only counts periodic spellings found exclusively in the longer filing.

## SIC division

| Division | Issuers | Periodic tagged / slots | Periodic hits | Release hits / tags | Matches P / R |
|---|---:|---:|---:|---:|---:|
| finance | 3 | 16/21 | 13 | 8/11 | 1 / 0 |
| manufacturing | 6 | 35/42 | 27 | 24/31 | 5 / 4 |
| mining | 1 | 5/7 | 3 | 2/5 | 0 / 0 |
| retail | 1 | 6/7 | 6 | 6/6 | 1 / 1 |
| services | 2 | 13/14 | 13 | 12/13 | 1 / 1 |
| transport utilities | 1 | 6/7 | 6 | 0/6 | 2 / 0 |
| All | 14 | 81/98 | 68 | 52/72 | 10 / 6 |

## Evidence concentration

12 documents from 7 issuers supply the provisional scoring set. 6 documents have cut-only spellings.

| Group | Documents | Full characters | Sent characters | Estimated prompt tokens |
|---|---:|---:|---:|---:|
| Periodic | 14 | 3,384,181 | 1,008,000 | 259,516 |
| Releases | 12 | 309,933 | 309,933 | 84,266 |
| All | 26 | 3,694,114 | 1,317,933 | 343,782 |

## Matched issuers only

12 pairs share 72 selected fields. Periodic inputs have 63 hits and releases have 52. For each issuer with T tags, P periodic hits and R release hits, the intersection ranges from max(0, P + R - T) to min(P, R). Summing these per-issuer bounds gives the following ranges.

| Location of spelling | Lower | Upper |
|---|---:|---:|
| Both | 43 | 48 |
| Only periodic | 15 | 20 |
| Only release | 4 | 9 |
| Neither | 0 | 5 |

These are arithmetic bounds from marginal counts. They do not measure agreement, verified availability or real-time forecasting performance.
