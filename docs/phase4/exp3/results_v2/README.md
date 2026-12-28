# Experiment 3 results, correction round v2

Corrected and supplementary results (2026-12-28). The frozen v1 results in `../results/` are unchanged.

| file | what it is | written by |
|---|---|---|
| `confirm.json` | confirmation rerun on the corrected engine, same seeds and paths as v1 | `scripts/p4e3_run.py confirm --out` |
| `confirm_verdicts.json` | verdicts from that rerun; identical to v1 | `scripts/p4e3_analyze.py --out` |
| `explore.json` | D6 (suspension and illiquidity) rerun, the exploration market that uses the liquidity spread | `scripts/p4e3_run.py explore --envs ... --out` |
| `mech_capital.json` | account-size study rerun (whole shares and minimum commissions) | `scripts/p4e3_mech.py capital --out` |
| `v2_compare.json` | largest differences between each rerun and its v1 file | `scripts/p4e3_v2_compare.py` |
| `v2_param.json` | innovation vs stationary volatility and implied autocorrelation, on the v1 grid and the new σ_X grid | `scripts/p4e3_v2_study.py param` |
| `v2_bounds.json` | boundary maps for five policies (main map, fair-value and cost slices, rerun of the v1 grid) | `scripts/p4e3_v2_study.py bounds` |
| `v2_core70.json` | CORE70_dip against four benchmarks in 16 markets, E3 by impairment timing, rate × severity grid | `scripts/p4e3_v2_study.py core70` |

Seeds: boundary maps 33001 (evaluation) and 33002 (calibration), v1-grid rerun 33003 and 33004,
CORE70_dip 33101 and 33102. Tables and the figure come from `scripts/p4e3_v2_tables.py`
(`../V2_TABLES.md`, `../figures/v2_region_maps.png`). Units in the v2 studies: differences in mean log
growth as fractions a year (multiply by 100 for pp); σ_X and x_vol as annualized fractions.
