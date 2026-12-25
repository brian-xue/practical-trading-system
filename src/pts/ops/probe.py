"""Read-only record of when each session's bar first appears at the data provider.

Before ``start_session`` the runner has nothing to decide, so it fetches nothing. This probe
uses those otherwise idle runs to note, for the latest finished session, which symbols already
have a complete bar and which do not. It writes only ``probe/publication.jsonl`` in the state
directory, never the ledger, and the runner calls it only from the pre-start path, so it stops
by itself once forward recording begins. Once every symbol has been seen for a session it makes
no further requests for that session.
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
            out.append(rec)
    return out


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
    }
    try:
        rows = source.fetch(missing, latest, latest)
    except DataSourceError as exc:
        rec.update(present=[], absent=sorted(missing), error=str(exc)[:200])
    else:
        have = {
            r["symbol"]
            for r in rows
            if r.get("session") == day and r.get("close") is not None and r.get("open") is not None
        }
        rec.update(
            present=sorted(s for s in missing if s in have),
            absent=sorted(s for s in missing if s not in have),
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        fh.write(json.dumps(rec, sort_keys=True) + "\n")
    return rec


def summarize(state_dir: Path) -> list[dict]:
    """Per session and symbol: the last check without the bar and the first check with it.

    The bar appeared somewhere between the two, so the pair bounds the publication delay at the
    timer's resolution (30 minutes on the ops VM).
    """
    rows: dict[tuple[str, str], dict] = {}
    for r in sorted(_records(Path(state_dir) / PROBE_FILE), key=lambda x: x["checked_utc"]):
        m = r["minutes_after_close"]
        for s in r.get("absent", []):
            cur = rows.setdefault((r["session"], s), {"session": r["session"], "symbol": s})
            if "first_seen_minutes" not in cur:
                cur["last_absent_minutes"] = m
        for s in r.get("present", []):
            cur = rows.setdefault((r["session"], s), {"session": r["session"], "symbol": s})
            cur.setdefault("first_seen_minutes", m)
            cur.setdefault("first_seen_utc", r["checked_utc"])
    return [rows[k] for k in sorted(rows)]
