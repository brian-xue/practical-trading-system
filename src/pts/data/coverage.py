"""How much of a point-in-time universe a price source actually covers.

For a survivorship-free test the question is not "does every symbol have data" but "on
each day a stock was in the index, do we have its price": a stock that left the index by
merger or bankruptcy and is missing from the source is exactly the survivorship bias the
universe is meant to remove.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def spell_coverage(bars: pd.DataFrame, spells: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """One row per membership spell clipped to ``sessions``: expected member sessions, how
    many have a bar, the first and last bar inside the spell."""
    sessions = pd.DatetimeIndex(sessions)
    have = {s: pd.DatetimeIndex(g["session"]) for s, g in bars.groupby("symbol")}
    rows = []
    for sp in spells.itertuples(index=False):
        end = sp.end if pd.notna(sp.end) else sessions[-1] + pd.Timedelta(days=1)
        exp = sessions[(sessions >= sp.start) & (sessions < end)]
        if len(exp) == 0:
            continue
        got = have.get(sp.symbol, pd.DatetimeIndex([])).intersection(exp)
        rows.append(
            {
                "symbol": sp.symbol,
                "start": exp[0],
                "end": exp[-1],
                "left_index": pd.notna(sp.end) and sp.end <= sessions[-1],
                "expected": len(exp),
                "covered": len(got),
                "coverage": len(got) / len(exp),
                "first_bar": got.min() if len(got) else pd.NaT,
                "last_bar": got.max() if len(got) else pd.NaT,
            }
        )
    return pd.DataFrame(rows)


def member_day_coverage(bars: pd.DataFrame, spells: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.Series:
    """Share of (member, session) pairs with a bar, by calendar year."""
    sessions = pd.DatetimeIndex(sessions)
    have = set(zip(bars["symbol"], bars["session"], strict=True))
    tot: dict[int, int] = {}
    hit: dict[int, int] = {}
    for sp in spells.itertuples(index=False):
        end = sp.end if pd.notna(sp.end) else sessions[-1] + pd.Timedelta(days=1)
        for d in sessions[(sessions >= sp.start) & (sessions < end)]:
            tot[d.year] = tot.get(d.year, 0) + 1
            hit[d.year] = hit.get(d.year, 0) + ((sp.symbol, d) in have)
    return pd.Series({y: hit[y] / tot[y] for y in sorted(tot)}, name="member_day_coverage")


def splice_suspects(
    bars: pd.DataFrame, jump: float = 0.5, gap_sessions: int = 20, sessions: pd.DatetimeIndex | None = None
) -> pd.DataFrame:
    """Daily moves above ``jump`` in log terms, and breaks of more than ``gap_sessions``
    trading days inside one symbol's history: the marks of a reused ticker (two companies
    spliced under one symbol) or a broken adjustment."""
    out = []
    pos = None if sessions is None else pd.Series(np.arange(len(sessions)), index=pd.DatetimeIndex(sessions))
    for sym, g in bars.sort_values("session").groupby("symbol"):
        r = np.log(g["close"]).diff()
        for d, v in r[r.abs() > jump].items():
            out.append({"symbol": sym, "session": g.loc[d, "session"], "kind": "jump", "value": float(v)})
        if pos is not None and len(g) > 1:
            idx = pos.reindex(pd.DatetimeIndex(g["session"])).to_numpy()
            gaps = np.diff(idx)
            for i in np.flatnonzero(gaps > gap_sessions):
                out.append(
                    {
                        "symbol": sym,
                        "session": g["session"].iloc[i + 1],
                        "kind": "gap",
                        "value": float(gaps[i]),
                    }
                )
    return pd.DataFrame(out, columns=["symbol", "session", "kind", "value"])
