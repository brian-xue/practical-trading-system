# Stage 2 interim review: how to reproduce

Run from the repository root on a machine with the data snapshots and a `.env` holding
`SEC_USER_AGENT` and `TIINGO_API_KEY` (never committed). Each step writes a JSON report with
statistics only; no prices are committed.

| Step | Command | Writes | Ledger |
|---|---|---|---|
| A-3 complete-month audit (diagnostic reuse of 2022-2026) | `uv run python scripts/a3_audit.py` | `reports/a3/a3_audit__<facts>.json` | one `diagnostic_reuse` row |
| Locked-window reuse report | `uv run python scripts/locked_reuse_report.py` | `reports/locked/reuse.json` | none |
| Factor environment by window | `uv run python scripts/s2_regime_check.py` | `reports/s2_review/regime_check.json` | none |
| Long-history feasibility (no prices) | `uv run python scripts/history_probe.py` | `reports/s2_review/history_probe.json` | none |
| B-0 filing text feasibility | `uv run python scripts/b0_text_feasibility.py` (add `--lm <file>` only if the Loughran-McDonald licence is confirmed) | `reports/b0/text_feasibility__<snapshot>.json` | none (no returns read) |
| C-0 event feasibility, with dependence among events | `uv run python scripts/c0_event_feasibility.py` | `reports/c0/event_feasibility__<snapshot>.json` | none (no returns read) |
| C-0 item 5.02 rerun (Amendment 2) | `uv run python scripts/c0_event_feasibility.py --only-502` | `reports/c0/item502__<snapshot>.json` and the spot-check sheet | none (no returns read) |
| Period-access registry | `uv run python scripts/period_registry.py` | `reports/s2_review/period_registry.json` | none |
| Selection-correction Monte Carlo (synthetic only, any machine) | `uv run python scripts/mc_calibration.py configs/methods/mc_calibration_v1.yaml` | `reports/methods/mc_calibration_v1__<config hash>.json` | none (kept out of the ledger) |

Pre-registrations: `docs/prereg/B0_TEXT_FEASIBILITY.md`, `docs/prereg/C0_EVENT_FEASIBILITY.md`.
The A-3 specification stays frozen (`docs/prereg/A3_CONFIRMATION.md`); the audit changes no rule
and is not a second confirmation.

## Audit before B-1 and C-1 (2026-12-17): one consolidated rerun

None of these steps reads prices or returns, except that `history_probe.py --price-sample 40`
counts missing sessions in 40 sampled price spells (no bars are stored or committed). Run in this
order; step 1 takes about an hour because it fetches every item 5.02 filing once.

```
uv run python scripts/c0_event_feasibility.py --only-502 --all-502
uv run python scripts/c0_power_audit.py
uv run python scripts/b0_text_feasibility.py
uv run python scripts/b0_text_audit.py
uv run python scripts/history_probe.py --price-sample 40
uv run pytest -q
git add reports && git commit -m "Audit reruns before B-1 and C-1" && git push
```

| Step | Writes |
|---|---|
| Item 5.02, blind sheet and all-filing rule labels | `reports/c0/item502__<snap>.json`, `item502_blind_sheet__<snap>.md`, `item502_predictions__<snap>.json`, `item502_hand_labels__<snap>.csv` (blank template, never overwritten), `item502_all_labels__<snap>.csv` |
| SUE two-sample power, dependence, timestamps, restructuring, departures | `reports/c0/power_audit__<snap>.json` |
| B-0 rerun with corrected timestamps and the 30-section sheet | `reports/b0/text_feasibility__<snap>.json`, `reports/b0/spot_check__<snap>.md` |
| B-0 storage on disk, cosine decomposition, scale curve | `reports/b0/text_audit__<snap>.json`, `reports/b0/spot_check_labels__<snap>.csv` (blank template) |
| Long-history coverage, usability of 2008-2011 and 2012-2016 | `reports/s2_review/history_probe.json` |

After the run, the hand reads are recorded in the two label CSVs and scored with
`uv run python scripts/c0_score_502.py` (item 5.02, at least 25 of 30) and the B-0 counts (at
least 27 of 30 sections start and end correctly). The history probe's usability thresholds were set
before it ran: at least 95% of member-days with prices, at least 80% of later-removed members
covered, and at least 90% of member-years with XBRL by year end for fundamental designs.

## Rules carried forward to every new pre-registration

1. Monthly statistics use complete months only; a partial final month is dropped and the count
   reported.
2. Each pre-registration states the shrunk discovery effect (shrink-to-zero James-Stein over its
   family, with the block-bootstrap rank correction as the optimistic bound), the minimum
   detectable effect and the power, and is classed by power: at least 80% may be a formal
   confirmation; 50-80% is limited-evidence replication or exploratory evaluation; below 50% is
   feasibility work, data accumulation or forward observation. A null at low power is reported
   as "not established", not as evidence that no effect exists; absence needs an equivalence
   test against the economic margin.
3. Statistics computed on the data used to choose a signal are labelled "discovery (selection
   data)", never out of sample.
4. Each universe x period block x signal family is confirmed at most once; diagnostic reuse is
   logged and never counts as confirmation (see `reports/locked/reuse.json` and
   `reports/s2_review/period_registry.json`). A block that overlaps the sample of the paper that
   proposed the family is project-uninspected but not independent of the published evidence.
5. Screens that choose candidates for confirmation use the studentized block-bootstrap max-t
   (`pts.methods.selection_mc`), or Holm with Student-t p-values when there are at least 120
   monthly observations and no overlapping horizons. Benjamini-Hochberg is for exploratory
   screens only. The mean-correlation effective-number-of-tests formula is not used.

The reasoning and the proposed pre-sample block (S&P 500, 2008-2016) are in the Stage 2 Drive
documents TEMPORAL_GENERALIZATION_AND_VALIDATION_PLAN.md and STAGE_2_INTERIM_RESEARCH_REVIEW.md.
