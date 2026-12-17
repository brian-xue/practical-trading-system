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
| C-0 event feasibility | `uv run python scripts/c0_event_feasibility.py` | `reports/c0/event_feasibility__<snapshot>.json` | none (no returns read) |

Pre-registrations: `docs/prereg/B0_TEXT_FEASIBILITY.md`, `docs/prereg/C0_EVENT_FEASIBILITY.md`.
The A-3 specification stays frozen (`docs/prereg/A3_CONFIRMATION.md`); the audit changes no rule
and is not a second confirmation.

## Rules carried forward to every new pre-registration

1. Monthly statistics use complete months only; a partial final month is dropped and the count
   reported.
2. Each confirmatory look states the shrunk discovery effect (empirical Bayes over its family),
   the minimum detectable effect and the power. No locked or pre-sample look below 80% power.
3. Statistics computed on the data used to choose a signal are labelled "discovery (selection
   data)", never out of sample.
4. Each universe x period block x signal family is confirmed at most once; diagnostic reuse is
   logged and never counts as confirmation (see `reports/locked/reuse.json`).

The reasoning and the proposed pre-sample block (S&P 500, 2008-2016) are in the Stage 2 Drive
documents TEMPORAL_GENERALIZATION_AND_VALIDATION_PLAN.md and STAGE_2_INTERIM_RESEARCH_REVIEW.md.
