"""Read-only validation of the real market data pipeline for the shadow portfolios.

Fetches each symbol from Tiingo once (plus its metadata and three deliberate error requests),
checks the raw end-of-day bars, then replays the most recent completed sessions through the full
shadow pipeline (P0, P1, P2) from the recorded responses. The replay is a **retrospective
reconstruction**: its ledger has provenance ``reconstruction`` and lives in a private directory,
apart from the forward ledger, and it is never a forward observation.

Real prices are personal-use data under the Tiingo terms: they stay in the private output
directory (never the repository). The markdown summary holds no prices or amounts.

About 11 requests in total, well inside the free tier's hourly and daily limits.
"""

from __future__ import annotations

import io
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Protocol

from pts.ops.calendar import MarketCalendar
from pts.ops.data import DataSourceError, _bar_problem, tiingo_raw_rows
from pts.ops.ledger import Ledger
from pts.ops.runner import EXIT_OK, EXIT_RETRY, Runner, audit

SYMBOLS = ("SPY", "EFA", "IEF", "GLD")
RAW_FIELDS = ("date", "open", "high", "low", "close", "volume", "divCash", "splitFactor")
ADJ_FIELDS = ("adjOpen", "adjHigh", "adjLow", "adjClose", "adjVolume")


class Client(Protocol):
    def meta(self, symbol: str) -> dict: ...

    def prices(self, symbol: str, start: date, end: date) -> list[dict]: ...


class TiingoClient:
    """The real API. Raises ``DataSourceError`` with the HTTP status, never the token."""

    def __init__(self, token: str) -> None:
        self.token = token
        self.requests = 0

    def _get(self, url: str, params: dict | None = None):
        import requests

        from pts.data.retry import call_with_retry

        self.requests += 1

        def op():
            r = requests.get(
                url,
                params=params or {},
                headers={"Authorization": f"Token {self.token}", "Content-Type": "application/json"},
                timeout=30,
            )
            r.raise_for_status()
            return r.json()

        try:
            return call_with_retry(op)
        except Exception as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            raise DataSourceError(f"{type(exc).__name__} (HTTP {status})") from None

    def meta(self, symbol: str) -> dict:
        return self._get(f"https://api.tiingo.com/tiingo/daily/{symbol}")

    def prices(self, symbol: str, start: date, end: date) -> list[dict]:
        return self._get(
            f"https://api.tiingo.com/tiingo/daily/{symbol}/prices",
            {"startDate": start.isoformat(), "endDate": end.isoformat(), "format": "json"},
        )


@dataclass
class RecordedSource:
    """Serves recorded Tiingo responses as of a simulated day. Not live: it can feed a
    reconstruction ledger but never a forward one."""

    rows: list[dict]
    name: str = "tiingo-recorded"
    available_through: date | None = None

    def fetch(self, symbols: list[str], start: date, end: date) -> list[dict]:
        hi = min(end, self.available_through) if self.available_through else end
        return [
            dict(r)
            for r in self.rows
            if r["symbol"] in symbols and start.isoformat() <= r["session"] <= hi.isoformat()
        ]


class _Clock:
    def __init__(self) -> None:
        self.t = datetime(2000, 1, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.t


def check_symbol(
    sym: str,
    meta: dict | None,
    recs: list[dict],
    cal: MarketCalendar,
    start: date,
    end: date,
    fetched_at: datetime,
) -> dict:
    """Checks on one symbol's raw response (no prices in the result)."""
    out: dict = {"symbol": sym, "problems": [], "bars": len(recs)}
    if meta is not None:
        out["meta_start"], out["meta_end"] = meta.get("startDate"), meta.get("endDate")
    missing_fields = sorted({f for r in recs for f in (*RAW_FIELDS, *ADJ_FIELDS) if f not in r})
    if missing_fields:
        out["problems"].append(f"fields missing: {missing_fields}")
    rows = tiingo_raw_rows(sym, recs)
    dates = [r["session"] for r in rows]
    if dates != sorted(set(dates)):
        out["problems"].append("dates not strictly increasing")
    expected = [d.isoformat() for d in cal.sessions_between(start, end)]
    got = set(dates)
    out["calendar_missing"] = [d for d in expected if d not in got]
    out["calendar_extra"] = [d for d in sorted(got) if d not in set(expected)]
    if out["calendar_extra"]:
        out["problems"].append(f"bars on non-sessions: {out['calendar_extra']}")
    bad = {}
    prev = None
    for r in rows:
        why = _bar_problem(r, prev, 0.25)
        if why:
            bad[r["session"]] = why
        prev = r["close"]
    if bad:
        out["problems"].append(f"bars the validator rejects: {bad}")
    out["dividend_dates"] = [r["session"] for r in rows if (r["div_cash"] or 0) != 0]
    out["split_dates"] = [r["session"] for r in rows if (r["split_factor"] or 1) != 1]
    # adjClose / close may change only on a corporate-action date (or the day after for a
    # backward-adjusted series): any other change means a CA field is missing from the raw feed.
    unexplained = []
    for a, b in pairwise(recs):
        try:
            ra, rb = a["adjClose"] / a["close"], b["adjClose"] / b["close"]
        except (KeyError, TypeError, ZeroDivisionError):
            continue
        ca = (b.get("divCash") or 0) != 0 or (b.get("splitFactor") or 1) != 1
        if not ca and abs(rb / ra - 1) > 1e-6:
            unexplained.append(str(b["date"])[:10])
    out["adjustment_changes_without_ca"] = unexplained
    if unexplained:
        out["problems"].append(f"adjustment factor changes without a dividend or split on {unexplained}")
    last = max(dates) if dates else None
    latest = cal.latest_finished(fetched_at, timedelta(0))
    out["latest_bar"], out["latest_finished_session"] = last, latest.isoformat() if latest else None
    if last and latest:
        out["sessions_behind"] = len(cal.sessions_between(date.fromisoformat(last), latest)) - 1
        out["hours_since_latest_bar_close"] = round(
            (fetched_at - cal.info(date.fromisoformat(last)).close_utc).total_seconds() / 3600, 1
        )
    return out


def replay(rows: list[dict], cfg: dict, sessions: list[date], state: Path, cal: MarketCalendar) -> dict:
    """Run the full pipeline over ``sessions`` from recorded rows, as a reconstruction."""
    cfg = dict(cfg, start_session=sessions[0].isoformat(), version=f"{cfg['version']}-reconstruction")
    clock = _Clock()
    src = RecordedSource(rows)
    log = io.StringIO()
    r = Runner(
        cfg,
        state,
        src,
        provenance="reconstruction",
        clock=clock,
        calendar=cal,
        code_version="real-data-validation",
        log_stream=log,
    )
    codes = {}
    ready = timedelta(minutes=int(cfg["data"]["ready_delay_minutes"]) + 5)
    for s in sessions:
        clock.t = cal.info(s).close_utc + ready
        src.available_through = s
        code = r.run()
        if code == EXIT_RETRY:  # not complete: record at the final attempt, as on the VM
            clock.t = cal.info(cal.next_session(s)).open_utc - timedelta(minutes=45)
            code = r.run()
        codes[s.isoformat()] = code
    led = Ledger(r.ledger_path, "reconstruction")
    decisions: dict[str, int] = {}
    for rec in led.of_kind("decision"):
        k = f"{rec['payload']['portfolio']} {rec['payload']['action']}"
        decisions[k] = decisions.get(k, 0) + 1
    alerts = (
        [json.loads(x) for x in (state / "alerts.jsonl").read_text().splitlines()]
        if (state / "alerts.jsonl").exists()
        else []
    )
    return {
        "sessions": [s.isoformat() for s in sessions],
        "exit_codes_ok": all(c == EXIT_OK for c in codes.values()),
        "exit_codes": codes,
        "records": len(led.records),
        "provenance": led.records[0]["provenance"],
        "decisions": dict(sorted(decisions.items())),
        "audit_problems": audit(led, cfg, cal),
        "alerts": [{"code": a["code"], "level": a["level"]} for a in alerts],
        "data_status": {rec["payload"]["session"]: rec["payload"]["status"] for rec in led.of_kind("data")},
        "corrections": len(led.of_kind("ca_correction")),
        "portfolios": sorted(cfg["portfolios"]),
        "_private_final_equity": {
            n: led.payload(f"book:{n}:{sessions[-1]}")["equity"] for n in sorted(cfg["portfolios"])
        },
    }


# Deployment-readiness acceptance. These are stricter than the runner's normal handling of
# missing data (which records SKIP or MISSED and carries on): a window in which data is missing
# proves nothing about the pipeline, so it fails here with the reason spelled out.
MIN_COMPLETE_SESSIONS = 20  # of the replayed sessions, with every symbol present and valid
MAX_SESSIONS_BEHIND = 1  # latest bar at most one finished session behind at fetch time
MAX_SKIPPED_SESSIONS = 5  # per portfolio, out of the replayed sessions


def acceptance_failures(report: dict, n_sessions: int) -> list[str]:
    """Why this window does not count as a successful validation (empty list = it does)."""
    fails = []
    replay_days = set((report.get("replay") or {}).get("sessions", []))
    for sym in SYMBOLS:
        v = report["symbols"].get(sym)
        if not v:
            fails.append(f"{sym}: no response recorded")
            continue
        for p in v.get("problems", []):
            fails.append(f"{sym}: {p}")
        if not v.get("bars"):
            fails.append(f"{sym}: no bars returned for the window")
            continue
        missed = sorted(d for d in v.get("calendar_missing", []) if d in replay_days)
        if missed:
            fails.append(f"{sym}: {len(missed)} replayed sessions have no bar ({missed[0]} first)")
        behind = v.get("sessions_behind")
        if behind is None or behind > MAX_SESSIONS_BEHIND:
            fails.append(
                f"{sym}: latest bar {v.get('latest_bar')} is {behind} sessions behind "
                f"(max {MAX_SESSIONS_BEHIND})"
            )
    if not report["error_paths"].get("unknown_ticker", {}).get("raised"):
        fails.append("unknown ticker did not raise an error")
    r = report.get("replay")
    if r is None:
        fails.append("replay not run: not every symbol could be fetched")
        return fails
    if len(r["sessions"]) < n_sessions:
        fails.append(f"replay covered {len(r['sessions'])} sessions, expected {n_sessions}")
    if not r["exit_codes_ok"]:
        bad = {k: v for k, v in r["exit_codes"].items() if v != 0}
        fails.append(f"runs did not exit 0: {bad}")
    if r["audit_problems"]:
        fails.append(f"audit problems: {len(r['audit_problems'])}")
    complete = sum(1 for s in r["data_status"].values() if s == "complete")
    if complete < MIN_COMPLETE_SESSIONS:
        fails.append(
            f"only {complete} complete sessions of {len(r['sessions'])} (need {MIN_COMPLETE_SESSIONS})"
        )
    for name in r.get("portfolios", []):
        counts = {a: r["decisions"].get(f"{name} {a}", 0) for a in ("HOLD", "TRADE", "SKIP", "MISSED")}
        evaluated = counts["HOLD"] + counts["TRADE"]
        if evaluated == 0:
            fails.append(f"{name}: never evaluated (decisions {counts})")
        elif counts["TRADE"] == 0:
            fails.append(f"{name}: no trade in the window, so its order path was not exercised")
        if counts["SKIP"] + counts["MISSED"] > MAX_SKIPPED_SESSIONS:
            fails.append(
                f"{name}: {counts['SKIP'] + counts['MISSED']} SKIP/MISSED decisions "
                f"(max {MAX_SKIPPED_SESSIONS})"
            )
    return fails


def validate(
    client: Client,
    cfg: dict,
    out: Path,
    *,
    n_sessions: int = 25,
    now: Callable[[], datetime] | None = None,
    cal: MarketCalendar | None = None,
) -> dict:
    cal = cal or MarketCalendar()
    fetched_at = (now or (lambda: datetime.now(UTC)))()
    latest = cal.latest_finished(fetched_at, timedelta(hours=3))
    sessions = []
    d = latest
    while len(sessions) < n_sessions:
        sessions.append(d)
        d = cal.prev_session(d)
    sessions.reverse()
    start = sessions[0] - timedelta(days=40)  # enough history for the validator's reference closes
    end = latest
    report: dict = {
        "fetched_at_utc": fetched_at.isoformat(),
        "window": [start.isoformat(), end.isoformat()],
        "symbols": {},
        "error_paths": {},
    }
    raw: dict[str, list[dict]] = {}
    for sym in SYMBOLS:
        try:
            meta = client.meta(sym)
        except DataSourceError as exc:
            meta = None
            report["symbols"].setdefault(sym, {})["meta_error"] = str(exc)
        try:
            raw[sym] = client.prices(sym, start, end)
        except DataSourceError as exc:
            report["symbols"][sym] = {"symbol": sym, "problems": [f"request failed: {exc}"]}
            continue
        report["symbols"][sym] = {
            **report["symbols"].get(sym, {}),
            **check_symbol(sym, meta, raw[sym], cal, start, end, fetched_at),
        }
    # Error paths the runner must survive: unknown ticker, a window in the future, a bad token.
    for name, call in (
        ("unknown_ticker", lambda: client.prices("PTSNOSUCHTICKER", start, end)),
        ("future_window", lambda: client.prices("SPY", end + timedelta(days=30), end + timedelta(days=40))),
    ):
        try:
            res = call()
            report["error_paths"][name] = {
                "raised": False,
                "rows": len(res) if isinstance(res, list) else None,
            }
        except DataSourceError as exc:
            report["error_paths"][name] = {"raised": True, "error": str(exc)}
    if isinstance(client, TiingoClient):
        bad = TiingoClient("invalid-token-for-validation")
        try:
            bad.prices("SPY", end - timedelta(days=5), end)
            report["error_paths"]["bad_token"] = {"raised": False}
        except DataSourceError as exc:
            report["error_paths"]["bad_token"] = {"raised": True, "error": str(exc)}
        report["requests"] = client.requests + bad.requests
    out.mkdir(parents=True, exist_ok=True)
    (out / "raw").mkdir(exist_ok=True)
    for sym, recs in raw.items():
        (out / "raw" / f"{sym}.json").write_text(json.dumps(recs, indent=1, sort_keys=True))
    rows = [r for sym in SYMBOLS for r in tiingo_raw_rows(sym, raw.get(sym, []))]
    state = out / "reconstruction_state"
    if state.exists():
        raise SystemExit(f"{state} exists: use a new --out directory (records are never overwritten)")
    report["replay"] = replay(rows, cfg, sessions, state, cal) if len(raw) == len(SYMBOLS) else None
    report["acceptance_failures"] = acceptance_failures(report, n_sessions)
    report["passed"] = not report["acceptance_failures"]
    (out / "validation_private.json").write_text(json.dumps(report, indent=1, sort_keys=True))
    (out / "SUMMARY.md").write_text(summary_markdown(report))
    return report


def summary_markdown(rep: dict) -> str:
    """A summary without prices or amounts, safe to copy into project documents."""
    lines = [
        "# Real-data validation summary (read-only; retrospective reconstruction)",
        "",
        f"- Fetched at (UTC): {rep['fetched_at_utc']}; window {rep['window'][0]} to {rep['window'][1]}",
        f"- Requests: {rep.get('requests', 'n/a')}",
        f"- Overall: {'PASS' if rep['passed'] else 'FAIL'}",
        "",
    ]
    if rep.get("acceptance_failures"):
        lines += ["## Why it failed", ""] + [f"- {f}" for f in rep["acceptance_failures"]] + [""]
    lines += [
        "| Symbol | Bars | Missing sessions | Latest bar | Sessions behind | Dividends | Splits | Problems |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for sym in SYMBOLS:
        v = rep["symbols"].get(sym, {})
        divs = ", ".join(v.get("dividend_dates", [])) or "none"
        splits = ", ".join(v.get("split_dates", [])) or "none"
        probs = "; ".join(v.get("problems", [])) or "none"
        missing = len(v.get("calendar_missing", []))
        lines.append(
            f"| {sym} | {v.get('bars', 0)} | {missing} | {v.get('latest_bar')} | "
            f"{v.get('sessions_behind')} | {divs} | {splits} | {probs} |"
        )
    lines += ["", "## Error paths", ""]
    for k, v in rep["error_paths"].items():
        what = "raised " + v.get("error", "") if v.get("raised") else "returned " + str(v.get("rows"))
        lines.append(f"- {k}: {what}")
    r = rep.get("replay")
    lines += ["", "## Replay through P0, P1 and P2 (provenance reconstruction)", ""]
    if r is None:
        lines.append("- Not run: not every symbol could be fetched.")
    else:
        lines += [
            f"- Sessions: {len(r['sessions'])} ({r['sessions'][0]} to {r['sessions'][-1]})",
            f"- All runs exited 0: {r['exit_codes_ok']}; records: {r['records']}",
            f"- Corporate-action corrections: {r['corrections']}",
            f"- Audit problems: {len(r['audit_problems'])}",
            f"- Decisions: {r['decisions']}",
            f"- Data status counts: {_counts(r['data_status'].values())}",
            f"- Alerts: {_counts(a['code'] for a in r['alerts']) or 'none'}",
        ]
    return "\n".join(lines) + "\n"


def _counts(xs) -> dict:
    out: dict = {}
    for x in xs:
        out[x] = out.get(x, 0) + 1
    return dict(sorted(out.items()))
