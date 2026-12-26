"""Operate the shadow system: run, verify, report, status, halt, resume, unblock, backup, restore.

    uv run python scripts/ops_run.py run --config configs/ops/shadow_v1.yaml --state <dir>
    uv run python scripts/ops_run.py verify --config ... --state ...
    uv run python scripts/ops_run.py report --session 2027-01-04 --config ... --state ...
    uv run python scripts/ops_run.py status --state ...
    uv run python scripts/ops_run.py ops-summary --config ... --state ... [--days 7] [--json]
    uv run python scripts/ops_run.py halt --reason "..." --state ...
    uv run python scripts/ops_run.py resume --reason "..." --state ...
    uv run python scripts/ops_run.py unblock --reason "..." --config ... --state ...
    uv run python scripts/ops_run.py snapshot --state ... --out <outbox>          (backup script)
    uv run python scripts/ops_run.py check-extends --state ... --manifest <remote manifest>
    uv run python scripts/ops_run.py mark-uploaded --state ... --manifest <uploaded manifest>
    uv run python scripts/ops_run.py restore --state ... --staging <downloaded snapshots> [--apply]
    uv run python scripts/ops_run.py accept-restore --reason "..." --state ...

``run`` is what the timer starts every 30 minutes. Exit codes: 0 ok or nothing to do;
75 data not ready yet (the timer simply runs again later); 1 error (an alert was raised).
The data token comes from ``TIINGO_API_KEY`` in the environment, never from a file in the
repository. Paper trading stays off unless the config enables it and every isolation check
in ``pts.ops.broker.alpaca_paper`` passes.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

from pts.ops.calendar import MarketCalendar
from pts.ops.data import TiingoRawSource
from pts.ops.ledger import Ledger, RunLock
from pts.ops.report import write_daily_report
from pts.ops.runner import EXIT_ERROR, EXIT_OK, Runner, audit, load_config, resume_halt


def _paper(cfg: dict, state: Path):
    p = cfg.get("paper") or {}
    if not p.get("enabled"):
        return None
    if p.get("broker") != "alpaca_paper":
        raise SystemExit("forward runs support only the alpaca_paper broker when paper is enabled")
    from pts.ops.broker.alpaca_paper import AlpacaPaperBroker
    from pts.ops.broker.order_manager import PaperMirror

    broker = AlpacaPaperBroker(enabled=True)
    return PaperMirror(
        broker,
        state / "ledger" / f"paper_{p['portfolio']}.jsonl",
        env="paper",
        portfolio=p["portfolio"],
        halt_path=state / "HALT",
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "command",
        choices=[
            "run",
            "verify",
            "report",
            "status",
            "halt",
            "resume",
            "unblock",
            "snapshot",
            "check-extends",
            "mark-uploaded",
            "restore",
            "accept-restore",
            "probe-report",
            "ops-summary",
        ],
    )
    ap.add_argument("--config", type=Path, default=Path("configs/ops/shadow_v1.yaml"))
    ap.add_argument("--state", type=Path, default=Path(os.environ.get("PTS_STATE_DIR", "state/ops")))
    ap.add_argument("--provenance", default="forward", choices=["forward", "reconstruction"])
    ap.add_argument("--session")
    ap.add_argument("--reason", default="")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--manifest", type=Path)
    ap.add_argument("--staging", type=Path)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--days", type=int, default=7, help="ops-summary window")
    ap.add_argument("--json", action="store_true", help="ops-summary as JSON")
    ap.add_argument(
        "--anchor",
        action="append",
        default=[],
        help="SEQ:HASH from an earlier heartbeat backup; verify checks the ledger still holds it",
    )
    a = ap.parse_args(argv)
    state = a.state

    if a.command == "status":
        hb = state / "heartbeat.json"
        print(hb.read_text() if hb.exists() else "no heartbeat yet")
        print("HALT switch:", "ON" if (state / "HALT").exists() else "off")
        alerts = state / "alerts.jsonl"
        if alerts.exists():
            for line in alerts.read_text().splitlines()[-10:]:
                print(line)
        return EXIT_OK

    if a.command == "probe-report":
        from pts.ops.probe import summarize

        rows = summarize(state)
        if not rows:
            print("no publication probe records yet")
            return EXIT_OK
        print("Minutes after close. A dash means no successful observation of that kind.")
        print("Failed checks (network, authentication, provider errors) are unknown, not absent.")
        print("session     symbol  last confirmed absent  first check with bar  failed checks")
        for r in rows:
            absent = r.get("last_absent_minutes")
            seen = r.get("first_seen_minutes")
            print(
                f"{r['session']}  {r['symbol']:<6}  {'-' if absent is None else absent:>21}  "
                f"{'-' if seen is None else seen:>20}  {r.get('failed_checks', 0):>13}"
            )
        return EXIT_OK

    if a.command == "ops-summary":
        from pts.ops.summary import operational_summary, render

        summ = operational_summary(state, load_config(a.config), days=a.days)
        print(
            json.dumps(summ, indent=1, default=str) if a.json else render(summ),
            end="" if not a.json else "\n",
        )
        led = summ["ledger"]
        return EXIT_ERROR if led.get("problems") or summ["holds"] else EXIT_OK

    if a.command == "halt":
        if not a.reason.strip():
            raise SystemExit("--reason is required")
        state.mkdir(parents=True, exist_ok=True)
        (state / "HALT").write_text(a.reason + "\n")  # takes effect at once, even mid-run
        print(f"HALT switch ON: {a.reason} (the next run records it in the ledger)")
        return EXIT_OK

    if a.command == "resume":
        cfg = load_config(a.config)
        try:
            resume_halt(state, state / "ledger" / f"{cfg['version']}.jsonl", a.reason)
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
        print(f"HALT switch off: {a.reason}")
        return EXIT_OK

    if a.command == "snapshot":
        from pts.ops.backup import make_snapshot

        m = make_snapshot(state, a.out)
        print("unchanged" if m.get("unchanged") else m["id"])
        return EXIT_OK

    if a.command == "check-extends":
        from pts.ops.backup import check_extends

        problems = check_extends(state, json.loads(a.manifest.read_text()))
        print(json.dumps({"problems": problems}, indent=1))
        return EXIT_OK if not problems else EXIT_ERROR

    if a.command == "mark-uploaded":
        from pts.ops.backup import mark_uploaded

        mark_uploaded(state, json.loads(a.manifest.read_text()))
        return EXIT_OK

    if a.command == "restore":
        from pts.ops.backup import restore

        cfg = load_config(a.config)
        rep = restore(state, a.staging, apply=a.apply, main_ledger=f"{cfg['version']}.jsonl")
        print(json.dumps(rep, indent=1))
        return (
            EXIT_OK
            if rep["action"] in ("restore", "would_restore", "already_current", "kept_local")
            and not rep.get("download_failed")
            else EXIT_ERROR
        )

    if a.command == "accept-restore":
        if not a.reason.strip():
            raise SystemExit("--reason is required")
        hold = state / "RESTORE_HOLD"
        if not hold.exists():
            print("no RESTORE_HOLD to accept")
            return EXIT_OK
        with RunLock(state / "run.lock").hold():
            accepted = state / "pre_restore" / "accepted_holds.jsonl"
            accepted.parent.mkdir(parents=True, exist_ok=True)
            with open(accepted, "a") as fh:
                fh.write(json.dumps({"hold": hold.read_text(), "reason": a.reason}) + "\n")
            hold.unlink()
        print("RESTORE_HOLD cleared; the HALT switch stays as it is (use resume to turn it off)")
        return EXIT_OK

    cfg = load_config(a.config)
    if a.command == "run":
        runner = Runner(
            cfg,
            state,
            TiingoRawSource(),
            provenance=a.provenance,
            code_version=os.environ.get("PTS_GIT_COMMIT") or os.environ.get("GIT_COMMIT", "unknown"),
            paper=_paper(cfg, state),
        )
        return runner.run()

    if a.command == "unblock":
        if not a.reason.strip():
            raise SystemExit("--reason is required")
        p = cfg.get("paper") or {}
        if not p.get("portfolio"):
            raise SystemExit("the config has no paper portfolio")
        from pts.ops.broker.order_manager import OrderManager

        with RunLock(state / "run.lock").hold():
            path = state / "ledger" / f"paper_{p['portfolio']}.jsonl"
            led = Ledger(path, json.loads(path.read_text().splitlines()[0])["provenance"])
            OrderManager(None, led, env="paper", portfolio=p["portfolio"], halt_path=state / "HALT").unblock(
                a.reason
            )
        print(f"paper orders unblocked for {p['portfolio']}: {a.reason}")
        return EXIT_OK

    ledger_path = state / "ledger" / f"{cfg['version']}.jsonl"
    with RunLock(state / "run.lock").hold():
        first = json.loads(ledger_path.read_text().splitlines()[0])
        ledger = Ledger(ledger_path, first["provenance"], read_only=a.command == "verify")
        if a.command == "verify":
            problems = audit(ledger, cfg, MarketCalendar(cfg.get("calendar", "XNYS")))
            for anchor in a.anchor:
                seq, _, h = anchor.partition(":")
                recs = ledger.records
                if int(seq) >= len(recs) or recs[int(seq)]["hash"] != h:
                    problems.append(f"anchor {anchor} not found: history before it was rewritten")
            print(
                json.dumps(
                    {"records": len(ledger.records), "head": ledger.head, "problems": problems}, indent=1
                )
            )
            return EXIT_OK if not problems else EXIT_ERROR

        class _View:
            pass

        view = _View()
        view.ledger, view.cfg, view.state = ledger, cfg, state
        sessions = (
            [date.fromisoformat(a.session)]
            if a.session
            else [date.fromisoformat(r["payload"]["session"]) for r in ledger.of_kind("session_done")]
        )
        for s in sessions:
            print(write_daily_report(view, s))
        return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
