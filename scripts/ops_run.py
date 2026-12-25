"""Operate the shadow system: run, verify, report, status, halt, resume, unblock.

    uv run python scripts/ops_run.py run --config configs/ops/shadow_v1.yaml --state <dir>
    uv run python scripts/ops_run.py verify --config ... --state ...
    uv run python scripts/ops_run.py report --session 2027-01-04 --config ... --state ...
    uv run python scripts/ops_run.py status --state ...
    uv run python scripts/ops_run.py halt --reason "..." --state ...
    uv run python scripts/ops_run.py resume --reason "..." --state ...
    uv run python scripts/ops_run.py unblock --reason "..." --config ... --state ...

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
from pts.ops.runner import EXIT_ERROR, EXIT_OK, Runner, audit, load_config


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
    ap.add_argument("command", choices=["run", "verify", "report", "status", "halt", "resume", "unblock"])
    ap.add_argument("--config", type=Path, default=Path("configs/ops/shadow_v1.yaml"))
    ap.add_argument("--state", type=Path, default=Path(os.environ.get("PTS_STATE_DIR", "state/ops")))
    ap.add_argument("--provenance", default="forward", choices=["forward", "reconstruction"])
    ap.add_argument("--session")
    ap.add_argument("--reason", default="")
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

    if a.command in ("halt", "resume"):
        if not a.reason.strip():
            raise SystemExit("--reason is required")
        halt = state / "HALT"
        if a.command == "halt":
            state.mkdir(parents=True, exist_ok=True)
            halt.write_text(a.reason + "\n")
        elif halt.exists():
            halt.unlink()
        print(f"HALT switch {'ON' if a.command == 'halt' else 'off'}: {a.reason}")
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
            first = json.loads(path.read_text().splitlines()[0])
            led = Ledger(path, first["provenance"])
            OrderManager(None, led, env="paper", portfolio=p["portfolio"], halt_path=state / "HALT").unblock(
                a.reason
            )
        print(f"paper orders unblocked for {p['portfolio']}: {a.reason}")
        return EXIT_OK

    ledger_path = state / "ledger" / f"{cfg['version']}.jsonl"
    with RunLock(state / "run.lock").hold():
        first = json.loads(ledger_path.read_text().splitlines()[0])
        ledger = Ledger(ledger_path, first["provenance"])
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
