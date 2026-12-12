"""A point-in-time stock panel from member bars and membership spells (H-2 and later).

Rules, all fixed before any H-2 return was computed:
- Bars with a missing or non-positive close are dropped.
- Ticker-reuse guard: each symbol's bars are split into segments wherever more than
  ``gap_sessions`` sessions are missing; only segments that overlap one of that symbol's
  membership spells are kept. A later company that reused the ticker (BBBY in 2025, for
  example) then never enters the panel under the old member's name. Extra symbols (ETF
  benchmarks) are kept whole.
- A stock is *eligible* on day t when it is a member on t (point in time, or the latest
  member list for the survivorship check), has a real bar on t, and has at least
  ``min_history`` real bars in the last ``min_history + history_slack`` sessions.
- ``close`` is forward-filled after a stock's last bar, so a holding that is acquired or
  delisted keeps its last price until the next rebalance sells it there. That ignores
  delisting returns (CRSP-style); for bankruptcies it flatters the strategy slightly, which
  the report states as a caveat.
- Renamed tickers are not aliased: where the member list uses an old ticker that the price
  source files under a new one (BK and BNY, for example), that stretch is missing. This is
  the documented ~1% of member-days without prices.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class MemberPanel:
    close_raw: pd.DataFrame  # real closes only (NaN where no bar)
    close: pd.DataFrame  # forward-filled after the last bar, for valuation and fills
    open_: pd.DataFrame
    volume: pd.DataFrame
    member: pd.DataFrame  # bool, membership on each session
    eligible: pd.DataFrame  # bool, member & real bar & enough history
    info: dict = field(default_factory=dict)


def member_mask(
    spells: pd.DataFrame, sessions: pd.DatetimeIndex, mode: str = "point_in_time"
) -> pd.DataFrame:
    """Bool frame sessions x symbols. ``point_in_time`` uses each spell's dates;
    ``current`` marks the symbols still in the newest list as members on every session
    (the naive, survivorship-biased universe used only to measure that bias)."""
    sessions = pd.DatetimeIndex(sessions)
    symbols = sorted(spells["symbol"].unique())
    out = pd.DataFrame(False, index=sessions, columns=symbols)
    if mode == "current":
        current = sorted(spells.loc[spells["end"].isna(), "symbol"].unique())
        out.loc[:, current] = True
        return out
    if mode != "point_in_time":
        raise ValueError(f"unknown membership mode {mode}")
    for sp in spells.itertuples(index=False):
        end = sp.end if pd.notna(sp.end) else sessions[-1] + pd.Timedelta(days=1)
        out.loc[(sessions >= sp.start) & (sessions < end), sp.symbol] = True
    return out


def drop_reused_segments(
    bars: pd.DataFrame, spells: pd.DataFrame, sessions: pd.DatetimeIndex, gap_sessions: int = 20
) -> tuple[pd.DataFrame, list[dict]]:
    """Keep, per member symbol, only bar segments that overlap one of its spells."""
    pos = pd.Series(np.arange(len(sessions)), index=pd.DatetimeIndex(sessions))
    spell_map = {s: g for s, g in spells.groupby("symbol")}
    keep_parts, dropped = [], []
    for sym, g in bars.groupby("symbol", sort=False):
        if sym not in spell_map:
            keep_parts.append(g)
            continue
        g = g.sort_values("session")
        idx = pos.reindex(pd.DatetimeIndex(g["session"])).to_numpy()
        breaks = np.flatnonzero(np.diff(idx) > gap_sessions) + 1
        for seg in np.split(np.arange(len(g)), breaks):
            part = g.iloc[seg]
            first, last = part["session"].iloc[0], part["session"].iloc[-1]
            sp = spell_map[sym]
            ends = sp["end"].fillna(pd.Timestamp.max)
            if ((sp["start"] <= last) & (ends > first)).any():
                keep_parts.append(part)
            else:
                dropped.append(
                    {"symbol": sym, "first": str(first.date()), "last": str(last.date()), "bars": len(part)}
                )
    kept = pd.concat(keep_parts, ignore_index=True) if keep_parts else bars.iloc[:0]
    return kept, dropped


def build_member_panel(
    bars: pd.DataFrame,
    spells: pd.DataFrame,
    *,
    start: pd.Timestamp,
    end: pd.Timestamp,
    extra_symbols: list[str] = (),
    mode: str = "point_in_time",
    min_history: int = 252,
    history_slack: int = 21,
    gap_sessions: int = 20,
    calendar_symbol: str | None = "SPY",
) -> MemberPanel:
    bars = bars[np.isfinite(bars["close"]) & (bars["close"] > 0)]
    if calendar_symbol and calendar_symbol in set(bars["symbol"]):
        sessions = pd.DatetimeIndex(sorted(bars.loc[bars["symbol"] == calendar_symbol, "session"].unique()))
    else:
        sessions = pd.DatetimeIndex(sorted(bars["session"].unique()))
    wanted = set(spells["symbol"]) | set(extra_symbols)
    bars = bars[bars["symbol"].isin(wanted) & bars["session"].isin(sessions)]
    bars, dropped = drop_reused_segments(bars, spells, sessions, gap_sessions)

    def wide(field_: str) -> pd.DataFrame:
        return bars.pivot(index="session", columns="symbol", values=field_).reindex(sessions)

    close_raw, open_, volume = wide("close"), wide("open"), wide("volume")
    columns = sorted(close_raw.columns)
    close_raw, open_, volume = (x.reindex(columns=columns) for x in (close_raw, open_, volume))

    member = member_mask(spells, sessions, mode).reindex(columns=columns, fill_value=False)
    has_bar = close_raw.notna()
    history = has_bar.rolling(min_history + history_slack, min_periods=1).sum()
    eligible = member & has_bar & (history >= min_history)
    close = close_raw.ffill()

    window = (sessions >= pd.Timestamp(start)) & (sessions <= pd.Timestamp(end))
    # history needs data before ``start``: compute on the full range, then cut
    cut = [x.loc[window] for x in (close_raw, close, open_, volume, member, eligible)]
    n_elig = cut[5].sum(axis=1)
    info = {
        "membership_mode": mode,
        "min_history": min_history,
        "history_slack": history_slack,
        "gap_sessions": gap_sessions,
        "reused_segments_dropped": dropped,
        "member_symbols": int(cut[4].any().sum()),
        "eligible_count": {
            "min": int(n_elig.min()) if len(n_elig) else 0,
            "median": float(n_elig.median()) if len(n_elig) else 0.0,
            "max": int(n_elig.max()) if len(n_elig) else 0,
        },
    }
    return MemberPanel(*cut, info=info)
