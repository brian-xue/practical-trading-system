# Corrections log, 2026-12-24 (editorial round)

This round merged M1–M2 into `main` and corrected factual errors in the M3 reports and the blog
drafts. It ran no new experiments: every corrected number is read from an existing machine-readable
output. Each corrected document keeps its original text visible (dated correction section, quote, or
version note); nothing was rewritten silently. The blog drafts are on Drive only.

## Integration

| item | result |
|---|---|
| merge | `main` merge commit d1d4cc3 (`--no-ff` of `integrate/phase3-m1-m2` at 70f00d1 into 51caa7e); integration record c66023b |
| remote | `origin/main` = c66023b; 17 commits ahead of 51caa7e, 0 behind; a fresh clone matches |
| tests | pre-merge 842 passed; post-merge (fresh clone) 842 passed; this branch 997 passed |
| scope | M3.0–M3.2, selection and fusion work remain only on `feat/phase3-portfolio-core` |

## Corrections requested by the review

| document | original claim | corrected claim | evidence |
|---|---|---|---|
| fusion/FUSION_EXPERIMENTS.md, blog 13 | "With 10 to 20 resolved forecasts, every fitted rule did worse than accepting the whole shortlist" | n = 10: every fitted rule loses to the whole shortlist (−0.11 to −0.41). n = 20, ρ 0.9, σy 1: source 2 alone +0.055, estimated covariance +0.052, non-negative +0.037 beat the shortlist; OLS −0.007 and ridge −0.015 are within one SE of it. No fitted rule beats source 2 alone. Sample sizes are specific to this simulation | fusion_results.json (F2); fusion_audit_pairs.json (new paired audit) |
| m32/SIZING_REPORT.md, sizing_tables.md, memo, blog 12 | "median annual log growth" for values that are means | tables and text say mean (median); e.g. EW eligible 10.17% (10.05%), half Kelly 9.83% (9.21%), full Kelly 10.05% (9.54%) | sizing_results.json |
| SIZING_REPORT, memo, blog 12 | Kelly's result attributed mainly to caps and lower exposure | capped raw Kelly grew close to EW eligible with less capital invested and fewer large drawdowns; why is not identified. Matched-exposure comparison is future work. A reviewer's unreproduced 200-path result (EW at Kelly's exposure 7.09% vs half Kelly 9.08%, paired +1.99 points, SE 0.19) is reported as such | SIZING_REPORT v1.1 §7.1 |
| VALIDATION.md | Kelly, scenario-loss budgeting, slow signals and leverage-effect DGPs listed as pending or not authorized | status table: implemented and tested / exploratory / awaiting confirmation / deferred / discontinued, and what is on `main` vs the branch | VALIDATION.md |
| M1_M2_INTEGRATION_PLAN.md | candidate, awaiting authorization | merged at d1d4cc3 | M1_M2_INTEGRATION_RECORD.md (on `main`) |

## Additional errors found during the audit

| document | original claim | corrected claim | evidence |
|---|---|---|---|
| SIZING_REPORT | at 20 bp every active rule loses to EW eligible | several sizers beat EW eligible at 20 bp (e.g. ff10 +0.48, slb50 +0.42, hl60 half Kelly +0.88 points, SE 0.23) | sizing_results.json, cost cells |
| SIZING_REPORT | rough-market ranking "unchanged" | differences of +0.07 to +0.45 points with SE about 0.33: not resolved | E_B_rough |
| SIZING_REPORT | shrunk Kelly cost stated loosely | costs 2.7–4.0 points of mean growth against EW eligible | E_A_base |
| FUSION_EXPERIMENTS | σy = 3 threshold overstated for estimated covariance | corrected per row; +0.031, not +0.032 | fusion_results.json |
| FUSION_EXPERIMENTS | correlation-drift loss range | −0.28 to −0.47 | fusion_results.json (F3) |
| M3_CALIBRATION_REPORT_2026-12-24 §4 | perfect-foresight row had no unit | log growth as a fraction per year (1.05 = 105 points); the benchmark fix changed it by about 0.05–0.08 (continuous) and 0.53 (event) | smoke_summary.json |
| blog 10 | perfect foresight "over 160% in every environment"; fix changed excess "by 0.1 to 0.5 points" | about 140–180% (continuous), about 550% (event); fix changed excess by about 5–8 and 53 points | smoke_summary.json |
| blog 11 | raw threshold FDP 0.32 at every N; fusion premium "disappeared" | 0.30–0.32; at most about 0.04 per round, negative (−0.044) with 20 calibration rounds | selection_confirm.json; fusion_results.json |
| blog 12 | path length, SE "well under 0.2", zero-skill "0–1%", 50% floor "the same" as ff10 | 4 years with 3 scored; SE 0.20; 0–1.2%; similar, not the same (49% vs 50% invested, 5.5% vs 5.7%) | sizing_results.json |
| blog 13 | heterogeneous-precision row imprecise | corrected | fusion_results.json |
| blog 14 | 8-point benchmark error unlabelled; oracle "much more"; suite 959 | constructed one-asset test (8.4 points); about 5–8 and 53 points; 959, later 997 | calibration report; VALIDATION.md |
| blog KB | claims register: selection "2,000 paths, confirm CLI" | confirm runs 20,000 paths, seed 99991231 | selection_confirm.json |
| blog 10–13 | image links `figures/out/...` do not resolve from `drafts/` | `../figures/out/...`; figure scripts default to `out/` | Drive blog layout |

## Follow-up corrections (later on 2026-12-24, from the second independent review)

| document | original claim | corrected claim | evidence |
|---|---|---|---|
| m32/SIZING_REPORT.md §4.5 (v1.2) | at half-life 60 and 20 bp, raw Kelly is "the only rule ahead of the passive 3.69%" | passive equal weight 3.69%, `ew_elig` 4.40%, raw half Kelly 5.28%: both are ahead of the passive rule; the other sizers (3.25–3.39%) are behind it | sizing_results.json, `E_E_hl60_20bp`, mean `ann_log_growth` |
| blog 11 (v1.2) | "20 resolved rounds" (and "20 calibration rounds" in the v1.1 note) | "20 resolved shortlisted forecasts": `n_cal` counts resolved shortlisted candidates, not research rounds | scripts/fusion_study.py (`World.n_cal`); FUSION_EXPERIMENTS §3 |

Checked for the same terminology in FUSION_EXPERIMENTS, FUSION_THEORY, the decision memo, blog 13 and
the claims addendum: they already say "resolved (shortlisted) forecasts" or "candidates".

## Closeout round (2026-12-24, late)

| document | original claim | revised claim | evidence |
|---|---|---|---|
| m32/KELLY_DECOMPOSITION.md, DECISION_MEMO_KELLY, blog 12 §10 | Kelly's gain comes from "putting more weight on the higher forecasts" | still true, but most of it is a second selection: equal weight on Kelly's held names earns 82% / 66% / 69% of the lead (ordered split); within-name weights add +0.38 / +0.27 / +0.54 pp. Added as dated notes; original text kept | m32/support_decomp_confirmation.json; SELECTION_VS_SIZING.md |
| blog 14 (v1.2) | "997 tests" in the reproduction section | 1,029 at the closeout | VALIDATION.md, closeout section |

