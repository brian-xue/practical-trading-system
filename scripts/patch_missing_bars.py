"""One targeted re-download of the S&P 500 members whose bars are missing from the research
panel, written as a new snapshot that keeps the old one untouched (C-1 readiness, 2026-12-18).

The zero-bar check (reports/s2_review/missing_history__20261212-8e232d919190.json) showed that
Alpaca now returns full 2017-2021 history for BK, IP, MMC, BLL, WLTW, JEC and BHGE, and for STI
when asked with ``asof`` on its last member day, although the snapshot holds none of it. AABA and
WYND are listed under tickers that only existed after their spells (Yahoo traded as YHOO, Wyndham
Worldwide as WYN), so they are asked under those tickers. ANDV and APTV miss the months before a
rename, which ``asof`` should also cover. IR is left alone: its pre-2020 bars belong to another
company and the identity correction already handles them.

Rules:
- every request uses ``asof`` = the spell's last member day, so a ticker is read as it was then;
- only (symbol, session) pairs absent from the snapshot are added; no existing row is changed;
- added rows carry the membership symbol, so every later script reads them as before;
- the new snapshot gets its own name; defaults that read ``latest:sp500_daily_v1`` keep reading
  the old one, so nothing changes silently.

Patch 2 (2026-12-18, after patch 1): IP came back with 2,752 bars and none added, because the
snapshot already holds an IP row for every session, but with no usable close (only 5 rows from
December 2026 pass the finite, positive close check that every research script applies). Such a
row carries no price, so patch 2 treats it as missing: it is replaced by the fetched bar and the
replacement is counted and summarised in the report. A row with a usable close is never changed.
Patch 2 starts again from the original snapshot (patch 1 stays as recorded) and also writes a
``bar_patch_provenance`` dataset: one row per added or replaced bar with the symbol asked, the
``asof`` date, the fetch time and whether it replaced a row without a usable close.

Usage:
    uv run python scripts/patch_missing_bars.py            # fetch, write snapshot and report
    uv run python scripts/patch_missing_bars.py --dry-run  # fetch and report only
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd

from pts.data.store import load_snapshot, resolve_snapshot, write_snapshot

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "s2_review"
PATCH_NAME = "sp500_daily_v1_patch2"
DEFAULT_SYMBOLS = ("BK", "IP", "MMC", "BLL", "WLTW", "JEC", "BHGE", "STI", "AABA", "WYND", "ANDV", "APTV")
DEFAULT_ALIASES = "AABA=YHOO,WYND=WYN"

Fetch = Callable[[str, date, date, date], pd.DataFrame]


def parse_aliases(text: str) -> dict[str, str]:
    out = {}
    for part in text.split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def requests_for(sym: str, spells: pd.DataFrame, lo: pd.Timestamp, hi: pd.Timestamp) -> list[tuple]:
    """One (start, end, asof) per spell, clipped to the snapshot window; asof = last member day."""
    out = []
    for r in spells[spells["symbol"] == sym].itertuples(index=False):
        start = max(pd.Timestamp(r.start), lo)
        last = (pd.Timestamp(r.end) - pd.Timedelta(days=1)) if pd.notna(r.end) else hi
        end = min(last, hi)
        if start <= end:
            out.append((start.date(), end.date(), end.date()))
    return out


def usable(close: pd.Series) -> pd.Series:
    c = pd.to_numeric(close, errors="coerce")
    return c.notna() & np.isfinite(c) & (c > 0)


def patch_bars(
    bars: pd.DataFrame,
    spells: pd.DataFrame,
    symbols: list[str],
    aliases: dict[str, str],
    fetch: Fetch,
    lo: pd.Timestamp,
    hi: pd.Timestamp,
    replace_unusable: bool = True,
) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    """Add fetched bars for (symbol, session) pairs the snapshot lacks. With ``replace_unusable``
    a row whose close is missing, infinite or not positive also counts as lacking, and is replaced.
    Returns the patched bars, the per-symbol report and one provenance row per bar written."""
    bars = bars.copy()
    bars["session"] = pd.to_datetime(bars["session"])
    ok = usable(bars["close"]) if replace_unusable else pd.Series(True, index=bars.index)
    have = set(zip(bars.loc[ok, "symbol"], bars.loc[ok, "session"], strict=True))
    unusable = set(zip(bars.loc[~ok, "symbol"], bars.loc[~ok, "session"], strict=True))
    added_parts, prov_parts, report = [], [], {}
    for sym in symbols:
        asked = aliases.get(sym, sym)
        row = {"asked_as": asked, "requests": [], "rows_returned": 0, "rows_added": 0, "rows_replaced": 0}
        bad = bars[(bars["symbol"] == sym) & ~ok]
        if len(bad):
            row["unusable_rows_before"] = {
                "rows": len(bad),
                "close_missing": int(pd.to_numeric(bad["close"], errors="coerce").isna().sum()),
                "first_last": [str(bad["session"].min().date()), str(bad["session"].max().date())],
                "columns_with_values": [c for c in bad.columns if bad[c].notna().any()],
            }
        for start, end, asof in requests_for(sym, spells, lo, hi):
            try:
                got = fetch(asked, start, end, asof)
            except Exception as exc:  # report and go on; never print a key
                row["requests"].append(
                    {
                        "start": str(start),
                        "end": str(end),
                        "asof": str(asof),
                        "error": f"{type(exc).__name__}: {str(exc)[:160]}",
                    }
                )
                continue
            got = got.copy()
            got["symbol"] = sym
            got["session"] = pd.to_datetime(got["session"])
            got = got[usable(got["close"])]
            keys = list(zip(got["symbol"], got["session"], strict=True))
            new = got[[k not in have for k in keys]]
            replaced = [k in unusable for k in zip(new["symbol"], new["session"], strict=True)]
            have |= set(zip(new["symbol"], new["session"], strict=True))
            n_rep = int(sum(replaced))
            row["requests"].append(
                {
                    "start": str(start),
                    "end": str(end),
                    "asof": str(asof),
                    "returned": len(got),
                    "added": len(new),
                    "replaced_unusable": n_rep,
                    "first_last_added": [str(new["session"].min().date()), str(new["session"].max().date())]
                    if len(new)
                    else None,
                }
            )
            row["rows_returned"] += len(got)
            row["rows_added"] += len(new)
            row["rows_replaced"] += n_rep
            if len(new):
                added_parts.append(new)
                prov_parts.append(
                    pd.DataFrame(
                        {
                            "symbol": sym,
                            "session": new["session"].to_numpy(),
                            "asked_as": asked,
                            "asof": pd.Timestamp(asof),
                            "fetched_at": new["fetched_at"].to_numpy() if "fetched_at" in new else pd.NaT,
                            "replaced_unusable_row": replaced,
                        }
                    )
                )
        report[sym] = row
    prov_cols = ["symbol", "session", "asked_as", "asof", "fetched_at", "replaced_unusable_row"]
    if not added_parts:
        return bars, report, pd.DataFrame(columns=prov_cols)
    added = pd.concat(added_parts, ignore_index=True)[list(bars.columns)]
    drop = set(zip(added["symbol"], added["session"], strict=True)) & unusable
    keep = [k not in drop for k in zip(bars["symbol"], bars["session"], strict=True)]
    out = pd.concat([bars[keep], added], ignore_index=True).sort_values(["symbol", "session"])
    prov = pd.concat(prov_parts, ignore_index=True)[prov_cols]
    return out.reset_index(drop=True), report, prov


def alpaca_fetch(fetched_at: datetime) -> Fetch:
    from _env import alpaca_keys, load_env

    from pts.data.alpaca import fetch_daily_bars, make_client

    load_env()
    keys = alpaca_keys()
    if keys is None:
        raise SystemExit("Set ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY in .env (paper account keys).")
    client = make_client(*keys)

    def fetch(sym: str, start: date, end: date, asof: date) -> pd.DataFrame:
        return fetch_daily_bars(client, [sym], start, end, asof=asof, fetched_at=fetched_at)

    return fetch


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default="latest:sp500_daily_v1")
    ap.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    ap.add_argument("--aliases", default=DEFAULT_ALIASES)
    ap.add_argument("--name", default=PATCH_NAME, help="config name of the new snapshot")
    ap.add_argument("--keep-unusable", action="store_true", help="patch 1 behaviour: never replace a row")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    parent = resolve_snapshot(a.snapshot)
    manifest, data = load_snapshot(parent)
    bars = data["bars"].copy()
    bars["session"] = pd.to_datetime(bars["session"])
    spells = data["membership"].copy()
    spells["start"] = pd.to_datetime(spells["start"])
    spells["end"] = pd.to_datetime(spells["end"])
    lo, hi = bars["session"].min(), bars["session"].max()
    symbols = [s.strip() for s in a.symbols.split(",") if s.strip()]
    aliases = parse_aliases(a.aliases)
    fetched_at = datetime.now(UTC)

    patched, report, prov = patch_bars(
        bars, spells, symbols, aliases, alpaca_fetch(fetched_at), lo, hi, replace_unusable=not a.keep_unusable
    )
    for sym, r in report.items():
        print(
            f"{sym:6} asked as {r['asked_as']:5} returned {r['rows_returned']:5} added {r['rows_added']:5}"
            f" (replacing {r['rows_replaced']} rows without a usable close)"
        )
    total = sum(r["rows_added"] for r in report.values())
    out = {
        "parent_snapshot": parent.name,
        "fetched_at": fetched_at.isoformat(),
        "rule": "asof = last member day; only (symbol, session) pairs without a usable close are"
        " written; a row with a usable close is never changed",
        "rows_added": total,
        "rows_replaced_unusable": sum(r["rows_replaced"] for r in report.values()),
        "symbols": report,
    }
    if a.dry_run or total == 0:
        print(f"{total} rows would be added; nothing written" if a.dry_run else "nothing to add")
    else:
        meta = {k: v for k, v in manifest.items() if k not in ("snapshot_id", "created_at", "datasets")}
        meta["config"] = {**(meta.get("config") or {}), "name": a.name}
        meta["parent_snapshot"] = parent.name
        meta["patch"] = {
            k: out[k] for k in ("fetched_at", "rule", "rows_added", "rows_replaced_unusable")
        } | {
            "symbols": {
                s: {"asked_as": r["asked_as"], "rows_added": r["rows_added"]} for s, r in report.items()
            }
        }
        datasets = {**data, "bars": patched, "bar_patch_provenance": prov}
        path = write_snapshot(datasets, meta)
        out["snapshot"] = path.name
        print(f"snapshot {path.name} ({a.name}): {len(bars)} -> {len(patched)} bar rows")
    OUT.mkdir(parents=True, exist_ok=True)
    name = out.get("snapshot", f"{parent.name}__dry_run")
    target = OUT / f"bar_patch__{name}.json"
    target.write_text(json.dumps(out, indent=1) + "\n")
    print(f"wrote {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
