"""Check option-chain files already saved on this computer. Reads files only; never connects.

python scripts/p7_check_saved_chain.py FOLDER --rate 0.04 [--events events.csv] [--out report.json]

FOLDER holds one MarketData.app JSON per name and session. events.csv (optional) has columns
symbol, announcement (ISO time with zone), window_end (date), and optionally confirmed (yes/no).
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd

from pts.research.options_info.chain import session_close
from pts.research.options_info.saved_files import provider_clock, read_marketdata
from pts.research.options_info.snapshot import EventSpec, carry, snapshot


def clean(x):
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [clean(v) for v in x]
    return None if isinstance(x, float) and not math.isfinite(x) else x


def load_events(path: Path | None) -> dict[str, list[EventSpec]]:
    out: dict[str, list[EventSpec]] = {}
    if path is None:
        return out
    for r in pd.read_csv(path).to_dict("records"):
        t = pd.Timestamp(r["announcement"])
        if t.tzinfo is None:
            raise ValueError(f"{r['symbol']}: announcement needs a timezone, e.g. 2027-02-03T16:05-05:00")
        ok = str(r.get("confirmed", "yes")).strip().lower() in ("yes", "true", "1")
        ev = EventSpec(f"{r['symbol']} report", t.to_pydatetime(), date.fromisoformat(r["window_end"]), ok)
        out.setdefault(r["symbol"], []).append(ev)
    return out


def check(path: Path, rate: float, events: dict[str, list[EventSpec]]) -> dict:
    try:
        c = read_marketdata(path)
    except (ValueError, KeyError, json.JSONDecodeError) as e:
        return {"file": path.name, "grade": "F", "reasons": [f"unreadable: {e}"]}
    session, spot = c["session"].iloc[0], float(c["underlying"].median())
    close = session_close(session)
    coming = sorted((e for e in events.get(c["symbol"].iloc[0], []) if e.window_end > session),
                    key=lambda e: e.window_end)  # fmt: skip
    disc, fwd = carry(spot, rate, session)
    r = snapshot(
        c,
        discount=disc,
        carry_forward=fwd,
        event=coming[0] if coming else None,
        next_event=coming[1].window_end if len(coming) > 1 else None,
        reference_time=close,
    )
    stamps = c["quote_time"].dropna()
    r.update(
        file=path.name,
        stamp_first=str(stamps.min()),
        stamp_last=str(stamps.max()),
        stamp_is_close=bool((stamps == pd.Timestamp(close)).all()),
        provider_iv=provider_clock(c, rate),
    )
    return r


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--rate", type=float, required=True, help="annual rate, e.g. 0.04")
    ap.add_argument("--events", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    events = load_events(a.events)
    res = [check(p, a.rate, events) for p in sorted(a.folder.glob("*.json"))]
    if not res:
        raise SystemExit("no .json files in that folder")
    for r in res:
        m = (r.get("event_move") or {}).get("sd")
        move = f"{m:.1%}" if m and math.isfinite(m) else "-"
        print(
            f"{r['grade']}  {r['file']:32s} implied move SD {move:>6s}  {', '.join(r['reasons']) or 'clean'}"
        )
    print("grades:", dict(Counter(r["grade"] for r in res)))
    print(
        "volatility clock:", dict(Counter(r.get("provider_iv", {}).get("clock", "unreadable") for r in res))
    )
    if a.out:
        a.out.write_text(json.dumps(clean(res), indent=1) + "\n")


if __name__ == "__main__":
    main()
