"""Freeze a strategy version for the forward record, log an event, or audit the record.

  uv run python scripts/forward_registry.py freeze --strategy D0 --version v1 \
      --signal d0_vrp_har_h3_spy_forecast --spec docs/prereg/D0_VRP.md --activate 2027-01-04
  uv run python scripts/forward_registry.py event --strategy D0 --version v1 \
      --kind operational_failure --date 2027-02-01 --note "snapshot job failed; record written late"
  uv run python scripts/forward_registry.py audit

Commit and push ledger/forward_specs.jsonl and ledger/forward_events.jsonl the same day.
See docs/prereg/FORWARD_EVALUATION.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pts import forward  # noqa: E402
from pts import forward_registry as reg  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze")
    f.add_argument("--strategy", required=True)
    f.add_argument("--version", required=True)
    f.add_argument("--signal", required=True)
    f.add_argument("--spec", required=True)
    f.add_argument("--activate", required=True)
    f.add_argument("--supersedes")
    f.add_argument("--note", default="")
    e = sub.add_parser("event")
    e.add_argument("--strategy", required=True)
    e.add_argument("--version", required=True)
    e.add_argument("--kind", required=True, choices=reg.EVENT_KINDS)
    e.add_argument("--date", required=True)
    e.add_argument("--note", required=True)
    e.add_argument("--affects", default="", help="comma-separated decision dates")
    sub.add_parser("audit")
    a = ap.parse_args(argv)
    specs, events = ROOT / reg.SPEC_LOG, ROOT / reg.EVENT_LOG
    if a.cmd == "freeze":
        out = reg.freeze_spec(
            strategy_id=a.strategy,
            version=a.version,
            signal_id=a.signal,
            spec_path=ROOT / a.spec,
            activation_date=a.activate,
            supersedes=a.supersedes,
            note=a.note,
            log=specs,
            event_log=events,
        )
    elif a.cmd == "event":
        out = reg.log_event(
            strategy_id=a.strategy,
            version=a.version,
            kind=a.kind,
            event_date=a.date,
            note=a.note,
            affects=[x for x in a.affects.split(",") if x],
            log=events,
            spec_log=specs,
        )
    else:
        out = reg.audit(None, ROOT / forward.PUBLIC_LOG, specs, events)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
