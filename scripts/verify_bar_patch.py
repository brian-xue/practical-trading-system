"""Checks on a patched research panel before it is used (C-1 readiness, Brian 2026-12-18 05:31Z).

Brian's patch conditions: original snapshot immutable, patched data in a separate snapshot, no
existing price overwritten, IR correction kept, ticker mappings and identities verified,
adjustment conventions consistent between old and new rows, no artificial jumps where original
and patched histories meet, provenance of every added row recorded.

This script reads prices of the patched symbols only to check the data (jumps, continuity,
adjustment). It links nothing to any event and computes no event or strategy return, so it is not
a trial. What it reports:

1. immutability: every row of the parent snapshot with a usable close is in the patched snapshot,
   unchanged (all columns);
2. provenance: every row that is new or different has a provenance record, and nothing else does;
3. conventions: (adjustment, feed, source) of the original and the patched rows;
4. boundaries: the daily close-to-close move where an original row meets a patched row in the same
   symbol (flag above 15%);
5. jumps: the three largest daily moves of each patched symbol inside its member spells, with dates
   (flag above 25%), to catch a wrong company or an unadjusted split or spin-off;
6. continuity across a rename: last close of a patched symbol's spell against the first close of
   any member spell starting within 5 days after it (about 1.0 for a pure rename);
7. adjustment consistency (with --fetch): today's Alpaca closes for control symbols whose history
   was complete in the original snapshot, against the snapshot's closes; the ratio should be one
   number per symbol (equal to 1 unless a dividend went ex between the two downloads).

Usage:
    uv run python scripts/verify_bar_patch.py --snapshot latest:sp500_daily_v1_patch2 [--fetch]
Writes reports/s2_review/verify_bar_patch__<snapshot>.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd

from pts.data.store import load_snapshot, resolve_snapshot

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "s2_review"
BOUNDARY_FLAG = 0.15
JUMP_FLAG = 0.25
SUCCESSOR_DAYS = 5
CONTROLS = ("AAPL", "JPM", "KO", "XOM", "PG")
CONTROL_RANGE = (date(2017, 1, 3), date(2021, 12, 31))
COMPARE_COLS = ("open", "high", "low", "close", "volume", "adjustment", "feed", "source", "fetched_at")


def usable(close: pd.Series) -> pd.Series:
    c = pd.to_numeric(close, errors="coerce")
    return c.notna() & np.isfinite(c) & (c > 0)


def _keyed(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["session"] = pd.to_datetime(d["session"])
    return d.set_index(["symbol", "session"]).sort_index()


def _differs(a: pd.DataFrame, b: pd.DataFrame) -> np.ndarray:
    same = (a == b) | (a.isna() & b.isna())
    return ~same.all(axis=1).to_numpy()


def immutability(parent: pd.DataFrame, patched: pd.DataFrame, prov: pd.DataFrame) -> dict:
    p, q = _keyed(parent), _keyed(patched)
    cols = [c for c in COMPARE_COLS if c in p.columns and c in q.columns]
    common = p.index.intersection(q.index)
    differs = pd.Series(_differs(p.loc[common, cols], q.loc[common, cols]), index=common)
    good = usable(p["close"])
    good_idx = p.index[good.to_numpy()]
    missing = good_idx.difference(q.index)
    changed = differs[differs & differs.index.isin(good_idx)].index
    new_or_diff = q.index.difference(p.index).union(differs[differs].index)
    pk = pd.MultiIndex.from_arrays(
        [prov["symbol"], pd.to_datetime(prov["session"])], names=["symbol", "session"]
    )
    return {
        "parent_rows_with_usable_close": len(good_idx),
        "usable_parent_rows_missing_in_patched": len(missing),
        "usable_parent_rows_changed": len(changed),
        "rows_new_or_different": len(new_or_diff),
        "provenance_rows": len(pk),
        "new_or_different_without_provenance": len(new_or_diff.difference(pk)),
        "provenance_without_change": len(pk.difference(new_or_diff)),
        "pass": len(missing) == 0 and len(changed) == 0 and len(new_or_diff.difference(pk)) == 0,
    }


def conventions(patched: pd.DataFrame, prov: pd.DataFrame) -> dict:
    keys = set(zip(prov["symbol"], pd.to_datetime(prov["session"]), strict=True))
    is_new = np.array(
        [k in keys for k in zip(patched["symbol"], pd.to_datetime(patched["session"]), strict=True)]
    )
    cols = [c for c in ("adjustment", "feed", "source") if c in patched.columns]

    def counts(d: pd.DataFrame) -> dict:
        return {" / ".join(map(str, k)): int(v) for k, v in d.groupby(cols, dropna=False).size().items()}

    orig, new = counts(patched[~is_new]), counts(patched[is_new])
    return {"original": orig, "patched": new, "pass": set(new) <= set(orig)}


def symbol_moves(g: pd.DataFrame) -> pd.DataFrame:
    g = g[usable(g["close"])].sort_values("session")
    g = g.assign(move=np.log(g["close"].astype(float)).diff())
    return g.dropna(subset=["move"])


def boundaries(patched: pd.DataFrame, prov: pd.DataFrame) -> dict:
    keys = set(zip(prov["symbol"], pd.to_datetime(prov["session"]), strict=True))
    out = {}
    for sym in sorted(set(prov["symbol"])):
        g = patched[patched["symbol"] == sym].copy()
        g["session"] = pd.to_datetime(g["session"])
        g = g[usable(g["close"])].sort_values("session")
        g["new"] = [(sym, s) in keys for s in g["session"]]
        g["move"] = np.log(g["close"].astype(float)).diff()
        edge = g[g["new"] != g["new"].shift()].iloc[1:]
        rows = [
            {
                "session": str(r.session.date()),
                "into": "patched" if r.new else "original",
                "move": round(float(r.move), 4),
            }
            for r in edge.itertuples(index=False)
        ]
        out[sym] = {"boundaries": rows, "flagged": [r for r in rows if abs(r["move"]) > BOUNDARY_FLAG]}
    return out


def jumps(patched: pd.DataFrame, spells: pd.DataFrame, symbols: list[str]) -> dict:
    out = {}
    for sym in symbols:
        g = patched[patched["symbol"] == sym].copy()
        g["session"] = pd.to_datetime(g["session"])
        sp = spells[spells["symbol"] == sym]
        inside = np.zeros(len(g), dtype=bool)
        for r in sp.itertuples(index=False):
            end = r.end if pd.notna(r.end) else g["session"].max()
            inside |= ((g["session"] >= r.start) & (g["session"] <= end)).to_numpy()
        m = symbol_moves(g[inside])
        top = m.reindex(m["move"].abs().sort_values(ascending=False).index).head(3)
        rows = [
            {"session": str(r.session.date()), "move": round(float(r.move), 4)}
            for r in top.itertuples(index=False)
        ]
        out[sym] = {"largest_daily_moves": rows, "flagged": [r for r in rows if abs(r["move"]) > JUMP_FLAG]}
    return out


def successors(patched: pd.DataFrame, spells: pd.DataFrame, symbols: list[str]) -> dict:
    bars = patched[usable(patched["close"])].copy()
    bars["session"] = pd.to_datetime(bars["session"])
    out = {}
    for sym in symbols:
        rows = []
        for r in spells[(spells["symbol"] == sym) & spells["end"].notna()].itertuples(index=False):
            nxt = spells[
                (spells["start"] > r.end - pd.Timedelta(days=1))
                & (spells["start"] <= r.end + pd.Timedelta(days=SUCCESSOR_DAYS))
                & (spells["symbol"] != sym)
            ]
            last = bars[(bars["symbol"] == sym) & (bars["session"] <= r.end)].sort_values("session").tail(1)
            for s in nxt.itertuples(index=False):
                first = (
                    bars[(bars["symbol"] == s.symbol) & (bars["session"] >= s.start)]
                    .sort_values("session")
                    .head(1)
                )
                if len(last) and len(first):
                    rows.append(
                        {
                            "spell_end": str(r.end.date()),
                            "next_symbol": s.symbol,
                            "last_close": str(last["session"].iloc[0].date()),
                            "first_close": str(first["session"].iloc[0].date()),
                            "ratio": round(float(first["close"].iloc[0] / last["close"].iloc[0]), 4),
                        }
                    )
        out[sym] = rows
    return out


def adjustment_check(parent: pd.DataFrame, fetch, controls: tuple[str, ...]) -> dict:
    out = {}
    p = parent[usable(parent["close"])].copy()
    p["session"] = pd.to_datetime(p["session"])
    for sym in controls:
        have = p[(p["symbol"] == sym) & (p["session"] >= pd.Timestamp(CONTROL_RANGE[0]))]
        have = have[have["session"] <= pd.Timestamp(CONTROL_RANGE[1])].set_index("session")["close"]
        try:
            got = fetch(sym, *CONTROL_RANGE)
        except Exception as exc:  # never print a key
            out[sym] = {"error": f"{type(exc).__name__}: {str(exc)[:160]}"}
            continue
        got = got.assign(session=pd.to_datetime(got["session"])).set_index("session")["close"]
        common = have.index.intersection(got.index)
        if len(common) == 0:
            out[sym] = {"common_sessions": 0}
            continue
        ratio = (got.loc[common] / have.loc[common]).astype(float)
        out[sym] = {
            "common_sessions": len(common),
            "ratio_median": round(float(ratio.median()), 6),
            "ratio_max_over_min": round(float(ratio.max() / ratio.min()), 6),
            "pass": bool(ratio.max() / ratio.min() < 1.001),
        }
    out["pass"] = all(v.get("pass", False) for k, v in out.items() if isinstance(v, dict))
    return out


def alpaca_fetch():
    from _env import alpaca_keys, load_env

    from pts.data.alpaca import fetch_daily_bars, make_client

    load_env()
    keys = alpaca_keys()
    if keys is None:
        raise SystemExit("Set ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY in .env (paper account keys).")
    client = make_client(*keys)

    def fetch(sym: str, start: date, end: date) -> pd.DataFrame:
        return fetch_daily_bars(client, [sym], start, end)

    return fetch


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default="latest:sp500_daily_v1_patch2")
    ap.add_argument("--fetch", action="store_true", help="also run the adjustment check against Alpaca now")
    a = ap.parse_args(argv)
    path = resolve_snapshot(a.snapshot)
    manifest, data = load_snapshot(path)
    parent_id = manifest.get("parent_snapshot")
    if not parent_id:
        raise SystemExit(f"{path.name} has no parent_snapshot: not a patched snapshot")
    _, pdata = load_snapshot(resolve_snapshot(parent_id))
    patched, parent = data["bars"], pdata["bars"]
    prov = data.get("bar_patch_provenance")
    if prov is None:
        raise SystemExit("no bar_patch_provenance dataset: written by patch 2 and later")
    spells = data["membership"].copy()
    spells["start"] = pd.to_datetime(spells["start"])
    spells["end"] = pd.to_datetime(spells["end"])
    symbols = sorted(set(prov["symbol"]))
    rep = {
        "snapshot": path.name,
        "parent_snapshot": parent_id,
        "patched_symbols": symbols,
        "immutability": immutability(parent, patched, prov),
        "conventions": conventions(patched, prov),
        "boundaries": boundaries(patched, prov),
        "jumps": jumps(patched, spells, symbols),
        "successors": successors(patched, spells, symbols),
    }
    if a.fetch:
        rep["adjustment_check"] = adjustment_check(parent, alpaca_fetch(), CONTROLS)
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / f"verify_bar_patch__{path.name}.json"
    target.write_text(json.dumps(rep, indent=1, default=str) + "\n")
    im = rep["immutability"]
    print(
        f"immutability pass {im['pass']}: {im['usable_parent_rows_changed']} usable rows changed, "
        f"{im['usable_parent_rows_missing_in_patched']} missing, {im['new_or_different_without_provenance']} "
        f"changes without provenance"
    )
    print(f"conventions pass {rep['conventions']['pass']}: patched {rep['conventions']['patched']}")
    for sym in symbols:
        b, j = rep["boundaries"][sym], rep["jumps"][sym]
        print(
            f"{sym:6} boundaries {len(b['boundaries'])} flagged {b['flagged']} | largest moves "
            f"{j['largest_daily_moves']} | successors {rep['successors'][sym]}"
        )
    if a.fetch:
        print(f"adjustment check: {rep['adjustment_check']}")
    print(f"wrote {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
