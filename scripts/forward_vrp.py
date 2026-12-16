"""D-0 forward record: one dated 3-month SPY forecast from the VRP signal each month, from 2027
(docs/prereg/D0_VRP_LOCKED.md, section "Forward record").

    uv run python scripts/forward_vrp.py record     # after a month's last close, before the next open
    uv run python scripts/forward_vrp.py verify     # check private records against the public hashes

`record` runs only between the close (16:15 New York) of a month's last session and 09:30 New
York on the next session, which is the record's decision date. It downloads Cboe VIX3M, Tiingo
SPY (TIINGO_API_KEY in .env) and the Ken French daily risk-free rate, refuses if any of them
doesn't reach that month-end yet, and writes:

- a local snapshot (name vrp_forward_v1, never committed);
- the full record in private storage (data/forward_private/, or PTS_FORWARD_DIR);
- its SHA-256 in ledger/forward_hashes.jsonl, to commit and push the same day.

Nothing is traded: the record holds a forecast and an information-only weight.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from _env import load_env, redact

from pts import forward
from pts.data import cboe
from pts.data.free_sources import fetch_ff3_daily
from pts.data.store import write_snapshot
from pts.data.tiingo import fetch_daily_bars_tiingo
from pts.strategies import trend, vrp

ROOT = Path(__file__).resolve().parents[1]
PREREG = "docs/prereg/D0_VRP_LOCKED.md"
SIGNAL_ID = "d0_vrp_har_h3_spy_forecast"
FIT_START = pd.Timestamp("2009-09-30")
H = 3
NY = "America/New_York"
CLOSE_READY = pd.Timedelta(hours=16, minutes=15)
OPEN = pd.Timedelta(hours=9, minutes=30)


def _sessions(start: pd.Timestamp, end: pd.Timestamp) -> pd.DatetimeIndex:
    from pts.data.checks import expected_sessions

    return expected_sessions(start, end)


def record_dates(now: datetime) -> tuple[pd.Timestamp, pd.Timestamp]:
    """(month-end session, decision date) for a record written at ``now``, or raise if ``now``
    is outside the window from that month-end's close to the next session's open."""
    local = pd.Timestamp(now).tz_convert(NY)
    today = local.normalize().tz_localize(None)
    sessions = _sessions(today - pd.Timedelta(days=50), today + pd.Timedelta(days=15))
    # the calendar runs past today, so the current month's last session is known
    month_ends = trend.rebalance_dates(sessions, "ME")
    m = month_ends[month_ends <= today].max()
    d = sessions[sessions > m].min()
    since_close = local.tz_localize(None) - m
    if since_close < CLOSE_READY:
        raise ValueError(f"too early: {m.date()} closes at 16:00 New York; run after 16:15")
    if local.tz_localize(None) >= d + OPEN:
        raise ValueError(
            f"too late for the {m.date()} record: its decision date {d.date()} opened at 09:30 "
            "New York. That month has no record; the next one is due after the next month-end close."
        )
    return m, d


def forecast_at(
    spy: pd.Series, cboe_indices: pd.DataFrame, rf_daily: pd.Series, month_end: pd.Timestamp
) -> dict:
    """The pre-registered values at one month-end session: vrp_har, the OLS forecast on all
    complete pairs from 2009-09-30, the benchmark mean and the D-0 3-month exposure."""
    spy = spy[spy.index <= month_end]
    rf_daily = rf_daily[rf_daily.index <= month_end]
    dates = trend.rebalance_dates(spy.index, "ME")
    if dates.max() != month_end:
        raise ValueError(f"SPY data ends {spy.index.max().date()}, not at {month_end.date()}")
    sig = vrp.signals(spy, cboe_indices, dates, H)["vrp_har"]
    sig.index = sig.index.to_period("M").to_timestamp("M")
    t = month_end.to_period("M").to_timestamp("M")
    if pd.isna(sig.get(t)):
        raise ValueError(f"no VIX3M close for {month_end.date()} yet")
    y = vrp.excess_targets(vrp.monthly_excess(spy, rf_daily), H)
    y.index = y.index.to_period("M").to_timestamp("M")
    f = vrp.expanding_forecasts(y, sig, t, t, H, FIT_START).iloc[0]
    used = y[(y.index >= FIT_START) & (y.index <= (t.to_period("M") - H).to_timestamp("M"))].dropna()
    expo = vrp.exposure(sig, H).get(t)
    return {
        "horizon_months": H,
        "vrp_har": float(f["x"]),
        "forecast_vrp": float(f["f_vrp"]),
        "forecast_mean": float(f["f_mean"]),
        "n_train": int(f["n_train"]),
        "last_training_pair": str(used.index.max().date()) if len(used) else None,
        "exposure_d0_h3": None if pd.isna(expo) else float(expo),
    }


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False).stdout


def record(args: argparse.Namespace) -> int:
    now = datetime.now(UTC)
    try:
        m, d = record_dates(now)
    except ValueError as exc:
        print(exc)
        return 2
    if _git("status", "--porcelain", "--", PREREG, "src", "scripts/forward_vrp.py").strip():
        print("Commit or discard local changes to the code first, so the record names the exact code.")
        return 2
    load_env()
    token = os.getenv("TIINGO_API_KEY")
    if not token:
        print("Set TIINGO_API_KEY in .env (free Tiingo account token).")
        return 1
    try:
        import requests

        resp = requests.get(
            cboe.INDEX_URL.format(sym="VIX3M"), timeout=60, headers={"User-Agent": "pts-research/1.0"}
        )
        resp.raise_for_status()
        cb = cboe.parse_index(resp.text, "VIX3M")
        spy = fetch_daily_bars_tiingo(["SPY"], date(1993, 1, 29), m.date(), token, fetched_at=now)
        factors = fetch_ff3_daily()
    except Exception as exc:
        print(f"download failed: {type(exc).__name__}: {redact(str(exc))[:200]}")
        return 1
    snap = write_snapshot(
        {"spy_history": spy, "cboe_indices": cb, "factors": factors},
        {
            "name": "vrp_forward_v1",
            "source": "Cboe VIX3M daily file; Tiingo SPY; Ken French daily factors",
            "terms": "Cboe site terms and Tiingo free account: personal, non-commercial use; never committed",
            "month_end": str(m.date()),
        },
    )
    rf = factors.set_index("session")["rf"].sort_index()
    try:
        values = forecast_at(vrp.spy_close(spy), cb, rf, m)
    except ValueError as exc:
        print(f"{exc}; the source hasn't published {m.date()} yet. Try again before 09:30 on {d.date()}.")
        return 2
    commit = _git("rev-parse", "--short", "HEAD").strip()
    values["prereg_sha256"] = hashlib.sha256((ROOT / PREREG).read_bytes()).hexdigest()
    entry = forward.write_record(
        signal_id=SIGNAL_ID,
        decision_date=d,
        predictions=pd.DataFrame({"symbol": ["SPY"], "score": [values["forecast_vrp"]]}),
        weights=pd.DataFrame({"symbol": ["SPY"], "weight": [values["exposure_d0_h3"] or 0.0]}),
        model_version=f"{SIGNAL_ID}@{commit}",
        snapshot_id=snap.name,
        data_through=m,
        public_log=ROOT / forward.PUBLIC_LOG,
        now=now,
        extra=values,
    )
    print(f"record for decision date {d.date()} (data through {m.date()}), sha256 {entry['sha256'][:16]}")
    print(
        f"  vrp_har {values['vrp_har']:.5f}; 3-month forecast {values['forecast_vrp']:+.4f} "
        f"vs mean {values['forecast_mean']:+.4f}; weight {values['exposure_d0_h3']}"
    )
    print("Now commit and push the hash today:")
    print(f'  git add ledger/forward_hashes.jsonl && git commit -m "Forward record {d.date()}" && git push')
    return 0


def verify(args: argparse.Namespace) -> int:
    out = forward.verify(public_log=ROOT / forward.PUBLIC_LOG)
    print(out)
    return 0 if not out["problems"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("record")
    sub.add_parser("verify")
    a = ap.parse_args(argv)
    return record(a) if a.cmd == "record" else verify(a)


if __name__ == "__main__":
    raise SystemExit(main())
