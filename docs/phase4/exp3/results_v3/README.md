# Experiment 3 results, final correction round v3

Supplementary results (2026-12-28). The frozen v1 results in `../results/` and the v2 results in
`../results_v2/` are unchanged.

| file | what it is | written by |
|---|---|---|
| `confirm.json` | confirmation rerun on the v3 engine, same seeds and paths as v1 | `scripts/p4e3_run.py confirm --out` |
| `confirm_verdicts.json` | verdicts from that rerun; identical to v1 and v2 | `scripts/p4e3_analyze.py --out` |
| `explore.json` | D6_suspension_illiquidity rerun (400 exploration paths) | `scripts/p4e3_run.py explore --paths 400 --envs D6_suspension_illiquidity --out` |
| `mech_capital.json` | account-size study rerun (whole shares and minimum commissions) | `scripts/p4e3_mech.py capital --out` |
| `v3_compare.json` | largest differences between each rerun and its v2 file | `scripts/p4e3_v2_compare.py --base ... --new ... --out ...` |
| `v3_bench.json` | CORE70_dip against the monthly mix and the matched passive hold, 31 cells | `scripts/p4e3_v3_study.py bench` |
| `v3_power.json` | power of the ten-year (and twenty-year) monthly autocorrelation test, 30 cells plus the null, with an engine cross-check | `scripts/p4e3_v3_study.py power` |

Seeds: benchmark maps 33001 (evaluation, 2,000 paths) and 33002 (calibration, 1,000 paths), the same as the
v2 main map, so the monthly-mix column reproduces v2 exactly; power 34001 (Gaussian model) and 34002
(engine check). Tables and the figure come from `scripts/p4e3_v3_tables.py` (`../V3_TABLES.md`,
`../figures/v3_core70_benchmarks.png`). Units: differences in mean log growth as fractions a year
(multiply by 100 for pp); σ_X as an annualized fraction (stationary deviation SD).
