"""Read-only operational summary of a shadow state directory (``ops_run.py ops-summary``).

It reads the run logs, alerts, publication probe, backup marker, hold switches and the
forward ledger, and changes nothing. The ledger is opened read-only (``Ledger(read_only=True)``):
a torn last record or a missing newline is reported as pending recovery and left for the next
run, which records the recovery event itself. The checks are the ones a run makes before it
touches the ledger: the hash chain, the anchor file, the anchor in the last heartbeat, a recorded
INTEGRITY_HOLD or RESTORE_HOLD, plus the same ``audit`` as ``verify``. Any integrity failure is
listed under ``problems`` and makes ``ops_run.py ops-summary`` exit non-zero. It runs under the
run lock, so a summary never reads a half-written record; if a run holds the lock, the ledger
part says so and the rest is still reported.

Cost and request figures are estimates from counts in the state directory; the billing
console and the provider's own dashboard are the records of what was actually used.
"""

from __future__ import annotations

import itertools
import json
import statistics
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from pts.ops.calendar import MarketCalendar
from pts.ops.ledger import Ledger, LedgerCorruptError, LockHeldError, RunLock
from pts.ops.probe import summarize as probe_summary
from pts.ops.runner import audit, heartbeat_anchor_problem, read_integrity_hold

# OPERATIONS §5: e2-small, 20 GB balanced disk, logs and a small bucket, from Free Trial credit.
EST_MONTHLY_USD = 18.0
HOLD_FILES = ("HALT", "RESTORE_HOLD", "INTEGRITY_HOLD")


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue  # a torn last line is reported by the ledger check, not here
    return out


def _time(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def _runs(state: Path, since: datetime) -> dict:
    lines = []
    for f in sorted((state / "logs").glob("*.jsonl")):
        lines += [r for r in _jsonl(f) if "time" in r and _time(r["time"]) >= since]
    lines.sort(key=lambda r: r["time"])
    events = Counter(r.get("event") for r in lines)
    # Every run that gets the lock ends with one heartbeat line carrying its exit code.
    codes = Counter(r.get("exit_code") for r in lines if r.get("event") == "heartbeat")
    times = [_time(r["time"]) for r in lines]
    gaps = [(b - a) for a, b in itertools.pairwise(times)]
    return {
        "log_lines": len(lines),
        "runs": sum(codes.values()),
        "ok": codes.get(0, 0),
        "retry_later": codes.get(75, 0),
        "failed": sum(v for k, v in codes.items() if k not in (0, 75)),
        "skipped_lock_held": events.get("skipped", 0),
        "data_request_failures": events.get("data_request_failed", 0),
        "probe_failures": events.get("publication_probe_failed", 0),
        "errors": sum(1 for r in lines if r.get("severity") in ("ERROR", "CRITICAL")),
        "warnings": sum(1 for r in lines if r.get("severity") == "WARNING"),
        "first": lines[0]["time"] if lines else None,
        "last": lines[-1]["time"] if lines else None,
        "longest_gap_minutes": round(max(gaps).total_seconds() / 60) if gaps else None,
    }


def _probe(state: Path, since: datetime) -> dict:
    rows = [r for r in probe_summary(state) if r["session"] >= since.date().isoformat()]
    seen = [r["first_seen_minutes"] for r in rows if "first_seen_minutes" in r]
    # The delay lies between the last confirmed absence and the first sighting.
    tight = [r for r in rows if "first_seen_minutes" in r and "last_absent_minutes" in r]
    return {
        "rows": len(rows),
        "sessions": len({r["session"] for r in rows}),
        "not_yet_seen": sorted(
            f"{r['session']} {r['symbol']}" for r in rows if "first_seen_minutes" not in r
        ),
        "failed_checks": sum(r.get("failed_checks", 0) for r in rows),
        "first_seen_median_minutes": statistics.median(seen) if seen else None,
        "first_seen_max_minutes": max(seen) if seen else None,
        "bounded_rows": len(tight),
        "requests_estimate": sum(
            len(r.get("present", [])) + len(r.get("absent", [])) + len(r.get("unknown", []))
            for r in _jsonl(state / "probe" / "publication.jsonl")
            if r.get("checked_utc", "") >= since.isoformat()
        ),
    }


def _backup(state: Path, now: datetime) -> dict:
    marker = state / "backup_last.json"
    if not marker.exists():
        return {"last_id": None, "age_hours": None}
    rec = json.loads(marker.read_text())
    sid = rec.get("id") or ""
    try:
        made = datetime.strptime(sid[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        age = round((now - made).total_seconds() / 3600, 1)
    except ValueError:
        age = None
    return {"last_id": sid, "age_hours": age, "halt_in_backup": bool(rec.get("halt"))}


def _provenance(path: Path) -> str:
    """Provenance from the first complete line, without opening the ledger for writing."""
    for line in path.read_bytes().split(b"\n"):
        if line.strip():
            return json.loads(line)["provenance"]
    return "forward"


def _ledger(state: Path, cfg: dict) -> dict:
    path = state / "ledger" / f"{cfg['version']}.jsonl"
    ihold = read_integrity_hold(state)
    held = []
    if ihold:
        held.append(
            f"INTEGRITY_HOLD since {ihold.get('detected_utc')}: {str(ihold.get('reason'))[:300]} "
            f"(trusted anchor {ihold.get('trusted_anchor')})"
        )
    if (state / "RESTORE_HOLD").exists():
        held.append("RESTORE_HOLD: an older snapshot was installed; accept-restore, then resume")
    if not path.exists():
        # A run has recorded history before: a missing ledger is a failure, not a fresh start.
        try:
            Ledger(path, "forward", read_only=True)  # raises if the anchor file names history
        except LedgerCorruptError as exc:
            held.append(f"ledger unreadable: {exc}")
        try:
            hb = json.loads((state / "heartbeat.json").read_text())
        except (OSError, ValueError):
            hb = {}
        if hb.get("ledger_anchor"):
            held.append(
                f"ledger file is missing but the last heartbeat saw record {hb['ledger_anchor'][:24]}"
            )
        if not held:
            return {"exists": False}  # a fresh state: the ledger starts at the first session
        return {"exists": False, "checked": True, "problems": held, "pending_recovery": []}
    try:
        with RunLock(state / "run.lock").hold():
            prov = _provenance(path)
            led = Ledger(path, prov, read_only=True)
            hb = heartbeat_anchor_problem(state, led, prov)
            problems = held + ([hb] if hb else [])
            problems += audit(led, cfg, MarketCalendar(cfg.get("calendar", "XNYS")))
            recs = list(led.records)
            pending = list(led.pending)
    except LockHeldError:
        return {
            "exists": True,
            "checked": False,
            "problems": held,
            "note": "a run holds the lock; try again in a minute",
        }
    except (LedgerCorruptError, ValueError, KeyError) as exc:
        return {
            "exists": True,
            "checked": True,
            "problems": [*held, f"ledger unreadable: {exc}"],
            "pending_recovery": [],
        }
    kinds = Counter(r["kind"] for r in recs)
    decisions = [r["payload"] for r in recs if r["kind"] == "decision"]
    books: dict[str, dict] = {}
    for r in recs:
        if r["kind"] == "book":
            books[r["payload"]["portfolio"]] = r["payload"]
    inits = {r["payload"].get("portfolio"): r["payload"] for r in recs if r["kind"] == "init"}
    costs: Counter = Counter()
    for r in recs:
        if r["kind"] == "book":
            for f in r["payload"].get("fills", []):
                costs[r["payload"]["portfolio"]] += float(f.get("fee", 0.0) or 0.0)
    portfolios = {}
    for p, b in sorted(books.items()):
        start = inits.get(p, {}).get("capital")
        portfolios[p] = {
            "session": b["session"],
            "equity": round(b["equity"], 2),
            "cash": round(b["cash"], 2),
            "costs": round(costs[p], 2),
            "return_pct": round(100 * (b["equity"] / start - 1), 3) if start else None,
        }
    sessions = [r["payload"]["session"] for r in recs if r["kind"] == "session_done"]
    return {
        "exists": True,
        "checked": True,
        "provenance": recs[0]["provenance"] if recs else None,
        "records": len(recs),
        "head": recs[-1]["hash"][:16] if recs else None,
        "problems": problems,
        "pending_recovery": pending,
        "sessions_done": len(sessions),
        "last_session": sessions[-1] if sessions else None,
        "decisions": dict(Counter(d.get("action") for d in decisions)),
        "data_status": dict(Counter(d.get("data_status") for d in decisions)),
        "revisions": {
            k: v for k, v in kinds.items() if k in ("data_revision", "ca_correction", "ca_revision")
        },
        "alerts_in_ledger": kinds.get("alert", 0),
        "portfolios": portfolios,
    }


def operational_summary(state: Path, cfg: dict, days: int = 7, now: datetime | None = None) -> dict:
    state = Path(state)
    now = (now or datetime.now(UTC)).astimezone(UTC)
    since = now - timedelta(days=days)
    alerts = [a for a in _jsonl(state / "alerts.jsonl") if "time" in a and _time(a["time"]) >= since]
    size = sum(f.stat().st_size for f in state.rglob("*") if f.is_file()) if state.exists() else 0
    runs = _runs(state, since)
    first = runs["first"]
    vm_days = (now - _time(first)).total_seconds() / 86400 if first else 0.0
    return {
        "generated_utc": now.isoformat(),
        "window_days": days,
        "config_version": cfg.get("version"),
        "start_session": str(cfg.get("start_session")),
        "forward_recording": now.date() >= date.fromisoformat(str(cfg["start_session"])),
        "holds": [h for h in HOLD_FILES if (state / h).exists()],
        "runs": runs,
        "probe": _probe(state, since),
        "backup": _backup(state, now),
        "ledger": _ledger(state, cfg),
        "alerts": {
            "count": len(alerts),
            "codes": dict(Counter(a.get("code") for a in alerts)),
            "last": alerts[-3:],
        },
        "consumption": {
            "state_bytes": size,
            "vm_cost_estimate_usd": round(min(vm_days, days) * EST_MONTHLY_USD / 30, 2),
            "monthly_estimate_usd": EST_MONTHLY_USD,
            "note": "estimates; the billing console is the record",
        },
    }


def render(s: dict) -> str:
    r, p, b, led, a, c = (s[k] for k in ("runs", "probe", "backup", "ledger", "alerts", "consumption"))
    lines = [
        f"# Shadow operations summary, last {s['window_days']} days "
        f"(generated {s['generated_utc'][:16]} UTC)",
        "",
        f"- Config {s['config_version']}, first session {s['start_session']}; forward recording "
        + ("started" if s["forward_recording"] else "not started yet (probe only)"),
        f"- Holds: {', '.join(s['holds']) if s['holds'] else 'none'}",
        f"- Runs: {r['runs']} ({r['ok']} ok, {r['retry_later']} waiting for data, {r['failed']} failed), "
        f"{r['skipped_lock_held']} skipped because another run held the lock; "
        f"{r['data_request_failures']} failed data requests, {r['probe_failures']} failed probe runs; "
        f"{r['errors']} error and {r['warnings']} warning log lines; longest gap between log lines "
        f"{'-' if r['longest_gap_minutes'] is None else str(r['longest_gap_minutes']) + ' min'}; "
        f"last log line {r['last'] or '-'}",
        f"- Publication probe: {p['sessions']} sessions, {p['rows']} session-symbol rows, "
        f"first sighting median {p['first_seen_median_minutes'] or '-'} "
        f"/ max {p['first_seen_max_minutes'] or '-'} "
        f"min after close, {p['failed_checks']} failed checks (unknown, not absent), "
        f"about {p['requests_estimate']} probe requests",
    ]
    if p["not_yet_seen"]:
        lines.append(f"  - Not seen yet: {', '.join(p['not_yet_seen'][:8])}")
    lines.append(
        f"- Backup: last snapshot {b['last_id'] or 'none yet'}"
        + (f", {b['age_hours']} h old" if b.get("age_hours") is not None else "")
    )
    if not led.get("exists") and not led.get("problems"):
        lines.append("- Ledger: none yet (it starts at the first session)")
    elif not led.get("exists"):
        lines.append(f"- Ledger: missing, {len(led['problems'])} PROBLEMS: " + "; ".join(led["problems"][:3]))
    elif not led.get("checked"):
        probs = led.get("problems") or []
        extra = f"; {len(probs)} PROBLEMS: " + "; ".join(probs[:3]) if probs else ""
        lines.append(f"- Ledger: not checked, {led['note']}{extra}")
    else:
        probs = led["problems"]
        lines.append(
            f"- Ledger: {led.get('records', 0)} records, head {led.get('head')}, integrity "
            + ("OK" if not probs else f"{len(probs)} PROBLEMS: " + "; ".join(probs[:3]))
        )
        for note in led.get("pending_recovery", []):
            lines.append(f"  - Pending recovery (left for the next run, nothing changed): {note}")
        if led.get("sessions_done"):
            lines.append(
                f"  - {led['sessions_done']} sessions done, last {led['last_session']}; decisions "
                f"{led['decisions']}; data status {led['data_status']}; "
                f"revisions {led['revisions'] or 'none'}"
            )
            for name, q in led["portfolios"].items():
                ret = "-" if q["return_pct"] is None else f"{q['return_pct']:+.3f}%"
                lines.append(
                    f"  - {name}: equity ${q['equity']:,.2f} ({ret}), cash ${q['cash']:,.2f}, "
                    f"costs ${q['costs']:,.2f} on {q['session']}"
                )
    lines.append(f"- Alerts: {a['count']}" + (f" {a['codes']}" if a["count"] else ""))
    lines.append(
        f"- Consumption: state {c['state_bytes'] / 1e6:.1f} MB; VM cost in window about "
        f"${c['vm_cost_estimate_usd']:.2f} (${c['monthly_estimate_usd']:.0f}/month estimate; the billing "
        "console is the record)"
    )
    return "\n".join(lines) + "\n"
