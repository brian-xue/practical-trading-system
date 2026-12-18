"""Why do some 2017-2021 S&P 500 members have no bars in the research panel?

The Alpaca panel coverage run (reports/s2_review/panel_coverage__*__2017_2021.json) found ten
member spells with no bar at all. Most are renames or mergers (BHGE, WLTW, BLL ...), but BK, IP
and MMC traded under the same ticker for the whole block. This script finds out which step lost
them, for every zero-bar spell:

1. the snapshot manifest: did the download fail for the symbol, or return nothing?
2. the snapshot's raw bars: does the symbol have bars at all, and when?
3. the reuse guard (drop_reused_segments): did it drop segments that overlap the spell?
4. optionally, Alpaca now (only with keys in .env and ``--fetch``): sessions returned for the
   spell with ``asof`` = the spell's last day and with the default ``asof`` (today).

It reads only whether a bar exists on a session: counts and first/last dates. No price, return or
strategy result is computed or written.

Writes reports/s2_review/missing_history__<snapshot>.json.

    uv run python scripts/missing_history_check.py --fetch
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd

from pts.data.checks import expected_sessions
from pts.data.panel import drop_reused_segments
from pts.data.store import load_snapshot, resolve_snapshot

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "s2_review"
LO, HI = pd.Timestamp(2017, 1, 1), pd.Timestamp(2022, 1, 1)
GAP_SESSIONS = 20
PC_START, PC_END = pd.Timestamp(2016, 6, 1), pd.Timestamp(2022, 3, 31)  # panel_coverage CAL window
DEFAULT_SYMBOLS = ("BK", "IP", "MMC", "AABA", "BHGE", "BLL", "JEC", "STI", "WLTW", "WYND")


def segments(g: pd.DataFrame, pos: pd.Series) -> list[dict]:
    g = g.sort_values("session")
    idx = pos.reindex(pd.DatetimeIndex(g["session"])).to_numpy()
    ok = ~np.isnan(idx)
    g, idx = g[ok], idx[ok]
    if not len(g):
        return []
    breaks = np.flatnonzero(np.diff(idx) > GAP_SESSIONS) + 1
    out = []
    for seg in np.split(np.arange(len(g)), breaks):
        part = g.iloc[seg]
        out.append(
            {
                "first": str(part["session"].iloc[0].date()),
                "last": str(part["session"].iloc[-1].date()),
                "bars": len(part),
            }
        )
    return out


def snapshot_view(sym: str, bars: pd.DataFrame, spells: pd.DataFrame, sessions: pd.DatetimeIndex) -> dict:
    pos = pd.Series(np.arange(len(sessions)), index=sessions)
    raw = bars[bars["symbol"] == sym]
    sp = spells[spells["symbol"] == sym]
    kept, dropped = drop_reused_segments(raw.assign(close=1.0), sp, sessions, GAP_SESSIONS)
    inside = kept[(kept["session"] >= LO) & (kept["session"] < HI)]
    # exactly as panel_coverage.py: bars cut to its calendar window before the guard
    win = sessions[(sessions >= PC_START) & (sessions <= PC_END)]
    raw_pc = raw[raw["session"].isin(win)]
    kept_pc, dropped_pc = drop_reused_segments(raw_pc.assign(close=1.0), sp, win, GAP_SESSIONS)
    inside_pc = kept_pc[(kept_pc["session"] >= LO) & (kept_pc["session"] < HI)]
    return {
        "spells": [
            {"start": str(r.start.date()), "end": None if pd.isna(r.end) else str(r.end.date())}
            for r in sp.itertuples(index=False)
        ],
        "raw_bars": len(raw),
        "raw_first_last": [str(raw["session"].min().date()), str(raw["session"].max().date())]
        if len(raw)
        else None,
        "raw_segments": segments(raw, pos),
        "segments_dropped_by_reuse_guard": dropped,
        "bars_2017_2021_after_guard": len(inside),
        "raw_bars_2017_2021": int(((raw["session"] >= LO) & (raw["session"] < HI)).sum()),
        "panel_coverage_window_segments_dropped": dropped_pc,
        "panel_coverage_window_bars_2017_2021_after_guard": len(inside_pc),
    }


def alpaca_view(client, sym: str, spells: pd.DataFrame) -> dict:
    from pts.data.alpaca import fetch_daily_bars

    sp = spells[spells["symbol"] == sym]
    a = max(sp["start"].min(), LO)
    ends = sp["end"].fillna(HI)
    b = min(ends.max(), HI) - pd.Timedelta(days=1)
    out = {}
    for label, asof in (("asof_spell_end", b.date()), ("asof_default_today", None)):
        try:
            got = fetch_daily_bars(client, [sym], a.date(), b.date(), asof=asof)
            out[label] = {
                "sessions": len(got),
                "first_last": [str(got["session"].min().date()), str(got["session"].max().date())]
                if len(got)
                else None,
            }
        except Exception as exc:  # report, never print a key
            from _env import redact

            out[label] = {"error": f"{type(exc).__name__}: {redact(str(exc))[:160]}"}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default="latest:sp500_daily_v1")
    ap.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    ap.add_argument("--fetch", action="store_true", help="also ask Alpaca now (needs keys in .env)")
    a = ap.parse_args(argv)
    path = resolve_snapshot(a.snapshot)
    manifest, data = load_snapshot(path)
    bars = data["bars"][["symbol", "session", "close"]].copy()
    bars = bars[np.isfinite(bars["close"]) & (bars["close"] > 0)][["symbol", "session"]]
    bars["session"] = pd.to_datetime(bars["session"])
    spells = data["membership"].copy()
    spells["start"] = pd.to_datetime(spells["start"])
    spells["end"] = pd.to_datetime(spells["end"])
    sessions = expected_sessions(pd.Timestamp(2015, 6, 1), pd.Timestamp(2026, 12, 31))
    syms = [s.strip() for s in a.symbols.split(",") if s.strip()]

    failed = manifest.get("failed_symbols") or manifest.get("failed") or []
    no_bars = manifest.get("symbols_with_no_bars") or []
    client = None
    if a.fetch:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from _env import alpaca_keys, load_env

        load_env()
        keys = alpaca_keys()
        if keys:
            from pts.data.alpaca import make_client

            client = make_client(*keys)
        else:
            print("no Alpaca keys in .env; skipping the live check")

    report = {"snapshot": path.name, "symbols": {}}
    for sym in syms:
        row = {
            "manifest_failed": [f for f in failed if str(f).split(":")[0] == sym],
            "manifest_no_bars": sym in no_bars,
            **snapshot_view(sym, bars, spells, sessions),
        }
        if client is not None:
            row["alpaca_now"] = alpaca_view(client, sym, spells)
        report["symbols"][sym] = row
        live = row.get("alpaca_now", {})
        print(
            f"{sym:6} raw bars {row['raw_bars']:5} {row['raw_first_last']} | raw in block "
            f"{row['raw_bars_2017_2021']} | after guard {row['bars_2017_2021_after_guard']}"
            f" / {row['panel_coverage_window_bars_2017_2021_after_guard']}"
            f" | failed {bool(row['manifest_failed'])} no_bars {row['manifest_no_bars']}"
            + (
                " | alpaca " + ", ".join(f"{k} {v.get('sessions', v.get('error'))}" for k, v in live.items())
                if live
                else ""
            )
        )
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"missing_history__{path.name}.json"
    out.write_text(json.dumps(report, indent=1) + "\n")
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
