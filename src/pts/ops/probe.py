"""Read-only record of when each session's bar first appears at the data provider.

Before ``start_session`` the runner has nothing to decide, so it fetches nothing. This probe
uses those otherwise idle runs to note, for the latest finished session, which symbols already
have a complete bar and which do not. It writes only ``probe/publication.jsonl`` in the state
directory, never the ledger, and the runner calls it only from the pre-start path, so it stops
by itself once forward recording begins. Once every symbol has been seen for a session it makes
no further requests for that session.

Each symbol is requested on its own, and each check ends in one of three states:

- ``present``: the provider answered with a complete bar for the session;
- ``absent``: the provider answered, and the bar is not there yet (or is incomplete);
- ``unknown``: the request failed (network, authentication, provider error), which says nothing
  about whether the bar exists. Such checks never count as "not yet published".

Records written before 2026-12-25 (schema 1) had no ``unknown`` field and listed the symbols of a
failed request under ``absent`` with an ``error``; they are read as unknown.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from pts.ops.calendar import MarketCalendar
from pts.ops.data import DataSource, DataSourceError

PROBE_FILE = Path("probe") / "publication.jsonl"


def _records(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue  # a torn last line from an interrupted write; the next probe repeats it
        if isinstance(rec, dict) and rec.get("kind") == "publication_probe":
            out.append(_upgrade(rec))
    return out


def _upgrade(rec: dict) -> dict:
    """Read a schema 1 record: a failed request's symbols are unknown, not absent."""
    if rec.get("schema", 1) >= 2:
        return rec
    rec = dict(rec)
    if rec.get("error"):
        rec["unknown"] = sorted(set(rec.get("unknown", [])) | set(rec.get("absent", [])))
        rec["absent"] = []
        rec["errors"] = {s: rec["error"] for s in rec["unknown"]}
    else:
        rec.setdefault("unknown", [])
    return rec


def probe_publication(
    source: DataSource,
    cal: MarketCalendar,
    symbols: list[str],
    now: datetime,
    state_dir: Path,
) -> dict | None:
    """Check once; return the record written, or None when there was nothing to check."""
    latest = cal.latest_finished(now, timedelta(0))
    if latest is None:
        return None
    path = Path(state_dir) / PROBE_FILE
    day = latest.isoformat()
    seen = {s for r in _records(path) if r["session"] == day for s in r.get("present", [])}
    missing = [s for s in symbols if s not in seen]
    if not missing:
        return None
    close = cal.info(latest).close_utc
    rec: dict = {
        "kind": "publication_probe",
        "session": day,
        "checked_utc": now.astimezone(close.tzinfo).isoformat(),
        "minutes_after_close": round((now - close).total_seconds() / 60, 1),
        "source": getattr(source, "name", "unknown"),
        "schema": 2,
    }
    present, absent, unknown, errors = [], [], [], {}
    for sym in missing:  # one request per symbol, so one failure leaves the others measured
        try:
            rows = source.fetch([sym], latest, latest)
        except DataSourceError as exc:
            unknown.append(sym)
            errors[sym] = str(exc)[:200]
            continue
        complete = any(
            r.get("symbol") == sym
            and r.get("session") == day
            and r.get("close") is not None
            and r.get("open") is not None
            for r in rows
        )
        (present if complete else absent).append(sym)
    rec.update(present=sorted(present), absent=sorted(absent), unknown=sorted(unknown))
    if errors:
        rec["errors"] = errors
        rec["error"] = "; ".join(f"{k}: {v}" for k, v in sorted(errors.items()))[:200]
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        fh.write(json.dumps(rec, sort_keys=True) + "\n")
    return rec


def summarize(state_dir: Path) -> list[dict]:
    """Per session and symbol: the last confirmed absence and the first check with the bar.

    The bar appeared somewhere between the two, so the pair bounds the publication delay at the
    timer's resolution (30 minutes on the ops VM). Only successful observations move a bound.
    Failed checks are counted in ``failed_checks`` (and, before the first sighting, in
    ``failed_before_seen``); if every earlier request failed, the first sighting is only an upper
    bound and ``last_absent_minutes`` stays unset.
    """
    rows: dict[tuple[str, str], dict] = {}

    def row(r, s):
        return rows.setdefault((r["session"], s), {"session": r["session"], "symbol": s})

    for r in sorted(_records(Path(state_dir) / PROBE_FILE), key=lambda x: x["checked_utc"]):
        m = r["minutes_after_close"]
        for s in r.get("absent", []):
            cur = row(r, s)
            if "first_seen_minutes" not in cur:
                cur["last_absent_minutes"] = m
        for s in r.get("unknown", []):
            cur = row(r, s)
            cur["failed_checks"] = cur.get("failed_checks", 0) + 1
            if "first_seen_minutes" not in cur:
                cur["failed_before_seen"] = cur.get("failed_before_seen", 0) + 1
                cur["last_error"] = (r.get("errors") or {}).get(s, r.get("error"))
        for s in r.get("present", []):
            cur = row(r, s)
            cur.setdefault("first_seen_minutes", m)
            cur.setdefault("first_seen_utc", r["checked_utc"])
    return [rows[k] for k in sorted(rows)]
