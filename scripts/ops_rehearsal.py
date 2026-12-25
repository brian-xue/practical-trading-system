"""Offline end-to-end rehearsal of the shadow system (synthetic data, mock broker).

    uv run python scripts/ops_rehearsal.py --out docs/phase5

Runs the 2026-11-16 .. 2027-01-08 scenario (37 sessions, holidays and early closes from the
real XNYS calendar) twice with process faults and once without, then checks:

- the two faulted runs write byte-identical ledgers (determinism);
- every keyed record of the faulted run equals the reference run (restarts, a crash, a torn
  write, duplicate and concurrent runs change nothing but events);
- recomputing every book and decision from the recorded data reproduces the ledger;
- a rewrite of an existing record is refused, a hand-edited ledger is detected, and a changed
  config under the same version stops the run.

Writes REHEARSAL_RESULTS.json and example daily reports under ``--out``.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import tempfile
from collections import Counter
from pathlib import Path

from pts.ops.calendar import MarketCalendar
from pts.ops.data import ReplaySource
from pts.ops.ledger import ImmutableRecordError, Ledger, LedgerCorruptError, canonical
from pts.ops.rehearsal import REHEARSAL_END, REHEARSAL_START, run_scenario
from pts.ops.runner import Runner, audit

EVENT_KINDS = ("alert", "data_attempt", "recovery", "submit_timeout", "resubmit_after_query", "unblock")
EXAMPLES = ["2026-11-16", "2026-11-20", "2026-12-01", "2026-12-09", "2026-12-10", "2027-01-05"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def keyed(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        if r["kind"] not in EVENT_KINDS:
            out[r["key"]] = r["payload_sha256"]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("docs/phase5"))
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="pts_rehearsal_"))
    runs = {}
    for name, pf in (("faulted_a", True), ("faulted_b", True), ("reference", False)):
        runs[name] = run_scenario(tmp / name, process_faults=pf)
    cfg = runs["faulted_a"]["cfg"]
    lname = f"{cfg['version']}.jsonl"
    led = {n: tmp / n / "ledger" / lname for n in runs}
    pled = {n: tmp / n / "ledger" / "paper_P1.jsonl" for n in runs}
    cal = MarketCalendar()
    res: dict = {
        "scenario": {"first_session": REHEARSAL_START.isoformat(), "last_session": REHEARSAL_END.isoformat()}
    }
    sessions = cal.sessions_between(REHEARSAL_START, REHEARSAL_END)
    res["scenario"]["sessions"] = len(sessions)
    res["scenario"]["early_closes"] = [s.isoformat() for s in sessions if cal.info(s).early_close]
    res["scenario"]["holidays_skipped"] = ["2026-11-26", "2026-12-25", "2027-01-01"]
    res["scenario"]["timer_runs"] = sum(len(v) for v in runs["faulted_a"]["codes"].values())
    res["scenario"]["exit_codes"] = dict(Counter(c for v in runs["faulted_a"]["codes"].values() for c in v))
    res["scenario"]["injected"] = runs["faulted_a"]["events"]

    checks = {}
    checks["deterministic_rerun"] = sha(led["faulted_a"]) == sha(led["faulted_b"]) and sha(
        pled["faulted_a"]
    ) == sha(pled["faulted_b"])
    ka, kr = keyed(led["faulted_a"]), keyed(led["reference"])
    pa, pr = keyed(pled["faulted_a"]), keyed(pled["reference"])
    checks["faulted_equals_reference_keyed_records"] = ka == kr and pa == pr
    checks["keyed_records"] = {"shadow": len(ka), "paper_mirror": len(pa)}
    ledger = Ledger(led["faulted_a"], "rehearsal")
    checks["audit_problems"] = audit(ledger, cfg, cal)

    # Overwrite attempt: same key, different payload.
    before = sha(led["faulted_a"])
    key = "decision:P1:2026-12-01"
    forged = dict(ledger.payload(key), orders=[])
    try:
        ledger.append(key, "decision", forged)
        checks["overwrite_refused"] = False
    except ImmutableRecordError:
        checks["overwrite_refused"] = sha(led["faulted_a"]) == before

    # Hand edit of a recorded decision, then a run on that state.
    t_state = tmp / "tampered"
    shutil.copytree(tmp / "faulted_a", t_state)
    t_led = t_state / "ledger" / lname
    lines = t_led.read_text().splitlines()
    i = next(n for n, line in enumerate(lines) if json.loads(line)["key"] == "decision:P1:2026-12-01")
    rec = json.loads(lines[i])
    rec["payload"]["orders"][0]["qty"] *= 10  # a silent edit of a recorded order
    lines[i] = canonical(rec)
    t_led.write_text("\n".join(lines) + "\n")
    try:
        Ledger(t_led, "rehearsal")
        checks["tamper_detected"] = False
    except LedgerCorruptError as exc:
        checks["tamper_detected"] = True
        checks["tamper_message"] = str(exc)
    src = ReplaySource([])
    r = Runner(cfg, t_state, src, provenance="rehearsal", calendar=cal, log_stream=io.StringIO())
    checks["run_on_tampered_ledger_exit_code"] = r.run()

    # Changed config under the same version.
    c_state = tmp / "config_change"
    shutil.copytree(tmp / "faulted_a", c_state)
    cfg2 = json.loads(json.dumps(cfg))
    cfg2["weights"] = {"SPY": 0.5, "EFA": 0.1, "IEF": 0.3, "GLD": 0.1}
    before_keys = keyed(c_state / "ledger" / lname)
    r = Runner(cfg2, c_state, src, provenance="rehearsal", calendar=cal, log_stream=io.StringIO())
    checks["changed_config_exit_code"] = r.run()
    checks["changed_config_history_unchanged"] = keyed(c_state / "ledger" / lname) == before_keys

    # Forward ledger refuses synthetic data.
    f_state = tmp / "forward_refusal"
    r = Runner(cfg, f_state, src, provenance="forward", calendar=cal, log_stream=io.StringIO())
    checks["forward_ledger_refuses_synthetic_data_exit_code"] = r.run()
    res["checks"] = checks

    # Outcomes.
    recs = ledger.records
    res["decisions"] = dict(
        Counter(
            f"{r['payload']['portfolio']} {r['payload']['action']}" for r in recs if r["kind"] == "decision"
        )
    )
    res["non_hold_decisions"] = [
        {
            "session": r["payload"]["session"],
            "portfolio": r["payload"]["portfolio"],
            "action": r["payload"]["action"],
            "reason": r["payload"]["reason"],
            "orders": [f"{o['side']} {o['qty']} {o['symbol']}" for o in r["payload"]["orders"]],
        }
        for r in recs
        if r["kind"] == "decision" and r["payload"]["action"] != "HOLD"
    ]
    res["alerts"] = [r["payload"] for r in recs if r["kind"] == "alert"]
    res["data_records"] = dict(Counter(r["payload"]["status"] for r in recs if r["kind"] == "data"))
    res["final_equity"] = {
        n: ledger.payload(f"book:{n}:{REHEARSAL_END}")["equity"] for n in sorted(cfg["portfolios"])
    }
    paper = Ledger(pled["faulted_a"], "rehearsal").records
    res["paper_mirror"] = {
        "kinds": dict(Counter(r["kind"] for r in paper)),
        "final_orders": [
            {k: r["payload"].get(k) for k in ("client_order_id", "status", "qty", "filled_qty", "detail")}
            for r in paper
            if r["kind"] == "paper_final"
        ],
        "mismatches": [r["payload"] for r in paper if r["kind"] == "reconcile_mismatch"],
        "broker_positions_end": runs["faulted_a"]["broker"].get_positions(),
        "shadow_P1_positions_end": ledger.payload(f"book:P1:{REHEARSAL_END}")["book"]["shares"],
    }
    res["ledger_sha256"] = {"shadow": sha(led["faulted_a"]), "paper_mirror": sha(pled["faulted_a"])}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "REHEARSAL_RESULTS.json").write_text(
        json.dumps(res, indent=1, sort_keys=True, allow_nan=False) + "\n"
    )
    ex = a.out / "examples"
    ex.mkdir(exist_ok=True)
    for s in EXAMPLES:
        for suf in ("md", "json"):
            shutil.copy(tmp / "faulted_a" / "reports" / "daily" / f"{s}.{suf}", ex / f"daily_{s}.{suf}")
    ok = (
        checks["deterministic_rerun"]
        and checks["faulted_equals_reference_keyed_records"]
        and not checks["audit_problems"]
        and checks["overwrite_refused"]
        and checks["tamper_detected"]
        and checks["run_on_tampered_ledger_exit_code"] == 1
        and checks["changed_config_exit_code"] == 1
        and checks["changed_config_history_unchanged"]
        and checks["forward_ledger_refuses_synthetic_data_exit_code"] == 1
    )
    print(json.dumps(checks, indent=1))
    print("REHEARSAL", "PASSED" if ok else "FAILED")
    shutil.rmtree(tmp)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
