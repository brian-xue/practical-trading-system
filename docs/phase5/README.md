# Phase 5 — Continuous operation and forward validation

Branch `feat/phase5-shadow-ops` (from `main` c66023b; not merged). Status 2026-12-25:
**offline prototype complete and tested; deployment-readiness fixes done (rev 2); not deployed; no broker orders.**
Readiness checklist and recommendation: [DEPLOYMENT_READINESS.md](DEPLOYMENT_READINESS.md);
corrections in this round: [CORRECTIONS_2026-12-25.md](CORRECTIONS_2026-12-25.md).

| Document | Contents |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | hosting decision, components, records and guarantees, universe and portfolios |
| [DEPLOYMENT_READINESS.md](DEPLOYMENT_READINESS.md) | PASS / FAIL / UNVERIFIED checklist, real-data result, deployment procedure |
| [DEPLOY_RUNBOOK_MAC.md](DEPLOY_RUNBOOK_MAC.md) | Step-by-step deployment from the Mac: read-only preflight first, dry runs, expected output, where to stop, emergency stop, rollback and cleanup |
| [CORRECTIONS_2026-12-25.md](CORRECTIONS_2026-12-25.md) | ledger integrity, restore, delayed corporate actions, monitoring: before and after |
| [CORRECTIONS_2026-12-25b.md](CORRECTIONS_2026-12-25b.md) | second review: rollback recovery, real-data acceptance, withdrawn revisions, bucket listing and permissions |
| [CORRECTIONS_2026-12-25c.md](CORRECTIONS_2026-12-25c.md) | third round: snapshot download failure, HALT-only restore, failed probe requests, Mac preflight, alert rerun safety, ops-summary |
| [CORRECTIONS_2026-12-26.md](CORRECTIONS_2026-12-26.md) | fourth round: read-only ops-summary, alert setup that lists before it creates, billing states in setup_project |
| [OPERATIONS.md](OPERATIONS.md) | deployment steps, daily cycle, recovery, backups, monthly cost, Free Trial |
| [PAPER_TRADING_PATH.md](PAPER_TRADING_PATH.md) | Alpaca paper-only path built against a mock broker; gaps before enabling |
| [REHEARSAL_RESULTS.md](REHEARSAL_RESULTS.md) | 37-session rehearsal with injected faults; integrity checks |
| [examples/](examples/) | daily reports from the rehearsal (synthetic data, labelled) |

## Implementation status

| Brief item | Status |
|---|---|
| 2.1 Hosting choice | ops VM + systemd timer (ARCHITECTURE §2) |
| Deployment config and scripts | `scripts/cloud/deploy_ops_shadow.sh`, `ops_shadow_run.sh`, `deploy/ops/` systemd units; dry-run tested |
| Container build | existing Dockerfile and `build_image.sh`; image pinned by digest at deploy |
| Calendar-aware scheduling | timer every 30 min; NYSE calendar, holidays and early closes in the runner |
| Persistent state | append-only hash-chained ledgers on the VM disk |
| Incremental data collection and validation | Tiingo end-of-day per session, validated, recorded with snapshot id |
| Logs and daily reports | JSON logs to stdout (Cloud Logging) and files; Markdown + JSON report per session |
| Failure detection and notification | `PTS_ALERT` log alerts (container and host) and a 2-hour missing-heartbeat alert by email (`setup_ops_alerts.sh`, dry-run tested) |
| Backup and recovery | anchored ledgers, snapshots with manifests, upload refused if local history shrank, staged restore that keeps HALT (rev 2) |
| Credentials | `/etc/pts/.env` 0600 on the VM only |
| Cost monitoring | $25/month budget alert; cost table in OPERATIONS §5 |
| 2.2 Forward decision records | done (ARCHITECTURE §4) |
| 2.3 P0 / P1 / P2 | done; universe SPY/EFA/IEF/GLD 40/20/30/10, $100k each |
| 2.4 Paper path | adapter, lifecycle, duplicate prevention, reconciliation, halt, live isolation; mock-tested only |
| 2.5 Rehearsal ≥ 20 sessions | 37 sessions, all scenarios, passed |

## Before deployment and paper trading: decisions for Brian

Current list: DEPLOYMENT_READINESS §3. Real-data check passed 2026-12-25 ([REAL_DATA_VALIDATION_2026-12-25.md](REAL_DATA_VALIDATION_2026-12-25.md)).

1. **Go-ahead to create the ops VM** (e2-small, ≈ $18/month from Free Trial credit, inside the
   approved $200 scope) and deploy the shadow system.
2. **Universe and weights**: SPY 40 / EFA 20 / IEF 30 / GLD 10, $100k per portfolio (a
   financial assumption; placeholder for comparing the three mechanics).
3. **Start date**: 2027-01-04 as configured, or another session.
4. **Alert email address** for `setup_ops_alerts.sh`.
5. **After the Free Trial (early March 2027)**: upgrade billing and keep e2-small (~$18/month),
   upgrade and use free-tier e2-micro, or move the same image to the Mac.
6. **Paper trading, later**: Alpaca paper account and keys (created by Brian), which portfolios
   to mirror, and closing the gaps in PAPER_TRADING_PATH §5 first.
7. **Merge** of this branch into `main` (not done).

Known limitations: cash earns no interest in any portfolio (penalises P2, which holds cash for a
year); fills at the open with modelled costs, not real fills; Tiingo free tier, personal use;
the end-of-day data delay is a fixed 120 minutes with revisions recorded, not corrected.
