"""Download a small data snapshot defined by a data config, check it, and store it.

Usage:  python scripts/download_data.py configs/data/etf_daily.yaml
        python scripts/download_data.py configs/data/etf_daily_tiingo.yaml
The data config's ``provider`` picks the source: alpaca (default) or tiingo.
Prints the snapshot id (the data version experiments refer to). Read-only market data.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import os

import pandas as pd
from _env import alpaca_keys, load_env, read_yaml

from pts.data.alpaca import fetch_daily_bars, make_client
from pts.data.checks import expected_sessions, validate_bars
from pts.data.free_sources import fetch_ff3_daily, fetch_ff5_daily, fetch_ff_momentum_daily
from pts.data.store import write_snapshot
from pts.data.tiingo import fetch_daily_bars_tiingo


def main(config_path: str) -> int:
    load_env()
    cfg = read_yaml(config_path)
    provider = cfg.get("provider", "alpaca")
    if provider == "alpaca" and alpaca_keys() is None:
        print("Set ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY in .env (paper account keys).")
        return 2
    if provider == "tiingo" and not os.getenv("TIINGO_API_KEY"):
        print("Set TIINGO_API_KEY in .env (free Tiingo account token).")
        return 2
    start = date.fromisoformat(cfg["start"])
    sessions_all = expected_sessions(pd.Timestamp(start), pd.Timestamp(date.today()))
    end = (
        date.fromisoformat(cfg["end"])
        if cfg.get("end")
        else sessions_all[sessions_all < pd.Timestamp(date.today())][-1].date()
    )
    fetched_at = datetime.now(UTC)
    if provider == "tiingo":
        feed = "tiingo_eod"
        bars = fetch_daily_bars_tiingo(
            cfg["universe"], start, end, os.environ["TIINGO_API_KEY"], fetched_at=fetched_at
        )
    else:
        bars, feed = fetch_alpaca(cfg, start, end, fetched_at)
    sessions = expected_sessions(pd.Timestamp(start), pd.Timestamp(end), cfg.get("calendar", "XNYS"))
    quality = validate_bars(bars, sessions, expected_latest=pd.Timestamp(end))
    datasets = {"bars": bars}
    if cfg.get("factors", {}).get("ken_french_ff3_daily"):
        ff = fetch_ff3_daily()
        datasets["factors"] = ff[(ff.session >= pd.Timestamp(start)) & (ff.session <= pd.Timestamp(end))]
    if cfg.get("factors", {}).get("ken_french_ff5_daily"):
        f5 = fetch_ff5_daily()
        datasets["factors5"] = f5[(f5.session >= pd.Timestamp(start)) & (f5.session <= pd.Timestamp(end))]
    if cfg.get("factors", {}).get("ken_french_momentum_daily"):
        mom = fetch_ff_momentum_daily()
        keep = (mom.session >= pd.Timestamp(start)) & (mom.session <= pd.Timestamp(end))
        datasets["momentum_factor"] = mom[keep]
    meta = {
        "config": cfg,
        "config_file": config_path,
        "provider": provider,
        "feed_used": feed,
        "alpaca_feed_used": feed if provider == "alpaca" else None,
        "window": {"start": str(start), "end": str(end)},
        "quality": quality.to_dict(),
        "fetched_at": fetched_at.isoformat(),
    }
    path = write_snapshot(datasets, meta)
    print(f"snapshot: {path.name}  ({len(bars)} bar rows, feed={feed})")
    print(
        f"quality valid: {quality.valid}; missing: {list(quality.missing_sessions)[:5]}; "
        f"invalid: {quality.invalid_bars[:3]}; warnings: {quality.warnings[:5]}"
    )
    return 0 if quality.valid else 1


def fetch_alpaca(cfg: dict, start: date, end: date, fetched_at: datetime) -> tuple[pd.DataFrame, str]:
    feed = cfg["alpaca"].get("feed", "sip")
    client = make_client(*alpaca_keys())
    try:
        bars = fetch_daily_bars(
            client,
            cfg["universe"],
            start,
            end,
            feed=feed,
            adjustment=cfg["alpaca"].get("adjustment", "all"),
            fetched_at=fetched_at,
        )
    except Exception as exc:
        if feed != "sip":
            raise
        print(f"SIP feed refused ({exc}); retrying with IEX. IEX OHLC/volume are IEX-only.")
        feed = "iex"
        bars = fetch_daily_bars(
            client,
            cfg["universe"],
            start,
            end,
            feed=feed,
            adjustment=cfg["alpaca"].get("adjustment", "all"),
            fetched_at=fetched_at,
        )
    return bars, feed


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "configs/data/etf_daily.yaml"))
