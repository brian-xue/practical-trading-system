# Stage 2 admission register

One row per candidate estimand. Append only: a changed decision gets a new row with its date and
basis; earlier rows stay. Gate: at least 300 events and written-rule MDE at most 1.0% (z 2.8,
sigma 8%, allowance 1.5). No row was decided from returns.

| Date | Candidate (estimand) | Sample | Events | MDE | Decision | Basis |
|---|---|---|---|---|---|---|
| 2026-12-16 | SUE decile spread | pooled 2009-2021 | 19,926 valid | 0.53% (one-sample, wrong formula) | admitted | C-0 first run |
| 2026-12-17 | SUE decile spread | pooled 2009-2021 | 2,048 / 2,015 | 1.05% | insufficient power | Amendment 3 (two-sample) |
| 2026-12-17 | SUE decile spread | eligible 2017-2021 | 1,010 / 930 | 1.53% | parked | Amendment 4 |
| 2026-12-17 | EAR spread | pooled 2009-2021 | 2,561 / 2,512 | 0.94% | passed | Amendment 3 |
| 2026-12-17 | EAR spread | eligible 2017-2021 | 1,044 / 1,025 | 1.48% | parked | Amendment 4 |
| 2026-12-17 | SUE-with-reaction spread (simulated signs) | pooled 2009-2021 | 5,779 / 3,557 | 0.72% | passed | Amendment 3 |
| 2026-12-17 | SUE-with-reaction spread (simulated signs) | eligible 2017-2021 | 2,737 / 1,619 | 1.05% | future candidate, no exception | Amendment 4 |
| 2026-12-17 | Top-officer departures, mean | pooled 2009-2021 | 1,614 | 0.84% | pending 5.02 blind read | Amendment 3 |
| 2026-12-17 | Top-officer departures, mean | eligible 2017-2021 | 707 | 1.26% | blind read continues; fails gate as it stands | Amendment 4 |
| 2026-12-17 | Restructuring and impairment, mean | pooled 2009-2021 | 704 | 1.27% | failed; exploratory (Brian) | Amendment 3 |
| 2026-12-17 | Restructuring and impairment, mean | eligible 2017-2021 | 219 | 2.27% | exploratory, low priority | Amendment 4 |
| 2026-12-17 | Material agreements, mean (family, before filters) | eligible 2017-2021 | 3,705 | 0.55% | pre-registration drafted; final sample pending | Amendment 4 |
| 2026-12-17 | Material agreements, reaction spread 50/50 | eligible 2017-2021 | 3,705 | 1.10% (analytic) | fails | Amendment 4 |
| 2026-12-17 | New obligations, mean (family, before filters) | eligible 2017-2021 | 2,320 | 0.70% | design drafted; final sample pending | Amendment 4 |
| 2026-12-17 | Insider opportunistic / clusters, mean | eligible 2017-2021 | 248 / 230 | 2.13% / 2.22% | insufficient power | Amendment 4 |

Final-sample rows for material agreements, new obligations and departures are added from
`reports/c0/eligible_power__<snapshot>.json` once Brian runs `scripts/c0_eligible_power.py`.
