"""Coverage of the research stock panel (Alpaca bars), 2017-2021, against the fixed thresholds.

Why: `history_probe.py --years 2017-2021` measures Tiingo's supported-tickers list, matched by
the historical symbol. Renamed members (FB, ANTM, ABC ...) then count as misses even though the
panel the research uses (Alpaca bars, `latest:sp500_daily_v1`) has them under the old symbol
for the stretch they traded under it. This script measures the same quantities on that panel,
so the eligible block is judged on the data that experiments actually read.

Reads only whether a real bar exists on each member session. No return, no price level and no
strategy result is computed or written. The expected sessions come from an independent exchange
calendar (XNYS, exchange_calendars), not from the panel's own bars, so a market-wide missing day
lowers coverage instead of dropping out of both numerator and denominator; the report lists any
day where the calendar and the panel disagree. The thresholds are copied unchanged from
HISTORICAL_DATA_FEASIBILITY.md section 5 and from history_probe.py (USABLE), and both are applied.

Writes reports/s2_review/panel_coverage__<snapshot>__2017_2021.json.

    uv run python scripts/panel_coverage.py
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

LO, HI = 2017, 2021
GAP_SESSIONS = 20  # same reuse guard as the research panel (h2_base.yaml)
SPELL_COVERED = 0.95  # a spell counts as covered when bars exist on >= 95% of its member sessions
# Fixed before any run; copied, not changed.
SECTION5 = {
    "member_days_whole_block": 0.95,
    "member_days_worst_year": 0.90,
    "removed_spells_covered": 0.85,
    "removal_gap_points_max": 20.0,
}
PROBE_USABLE = {"member_days_covered_by_year": 0.95, "removed_covered": 0.80}


CAL_START, CAL_END = pd.Timestamp(LO - 1, 6, 1), pd.Timestamp(HI + 1, 3, 31)  # margin for the reuse guard
THIN_DAY = 0.5  # a calendar session with bars for under half the usual number of symbols


def session_check(bars: pd.DataFrame, sessions: pd.DatetimeIndex) -> dict:
    """Compare the exchange calendar with the sessions present in the panel, inside LO..HI."""
    win = sessions[(sessions.year >= LO) & (sessions.year <= HI)]
    counts = bars[bars["session"].isin(win)].groupby("session")["symbol"].nunique().reindex(win, fill_value=0)
    usual = float(counts.median()) if len(counts) else 0.0
    empty = counts[counts == 0]
    thin = counts[(counts > 0) & (counts < THIN_DAY * usual)]
    panel_days = pd.DatetimeIndex(bars["session"].unique())
    extra = panel_days[(panel_days.year >= LO) & (panel_days.year <= HI) & ~panel_days.isin(sessions)]
    return {
        "calendar": "XNYS (exchange_calendars), independent of the panel",
        "calendar_sessions": len(win),
        "panel_sessions_with_any_bar": int((counts > 0).sum()),
        "median_symbols_per_session": usual,
        "calendar_sessions_with_no_bars": [str(d.date()) for d in empty.index],
        "calendar_sessions_thin": {str(d.date()): int(v) for d, v in thin.items()},
        "panel_sessions_not_on_calendar": [str(d.date()) for d in sorted(extra)],
        "agrees": bool(empty.empty and thin.empty and len(extra) == 0),
    }


def spell_table(bars: pd.DataFrame, spells: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """One row per spell clipped to LO..HI: member sessions, sessions with a real bar, removal."""
    start, end_excl = pd.Timestamp(LO, 1, 1), pd.Timestamp(HI + 1, 1, 1)
    win = sessions[(sessions >= start) & (sessions < end_excl)]
    have = bars.groupby("symbol")["session"].apply(lambda s: pd.DatetimeIndex(s))
    rows = []
    for sp in spells.itertuples(index=False):
        a = max(pd.Timestamp(sp.start), start)
        b = min(pd.Timestamp(sp.end) if pd.notna(sp.end) else end_excl, end_excl)
        if a >= b:
            continue
        member = win[(win >= a) & (win < b)]
        if len(member) == 0:
            continue
        got = have.get(sp.symbol)
        hit = member[member.isin(got)] if got is not None else member[:0]
        removed = bool(pd.notna(sp.end) and pd.Timestamp(sp.end) < end_excl)
        first = hit.min() if len(hit) else pd.NaT
        last = hit.max() if len(hit) else pd.NaT
        rows.append((sp.symbol, a, b, len(member), len(hit), removed, first, last))
    cols = ["symbol", "a", "b", "member_sessions", "bar_sessions", "removed", "first_bar", "last_bar"]
    t = pd.DataFrame(rows, columns=cols)
    t["share"] = t["bar_sessions"] / t["member_sessions"]
    t["covered"] = t["share"] >= SPELL_COVERED
    return t


def by_year(bars: pd.DataFrame, spells: pd.DataFrame, sessions: pd.DatetimeIndex) -> dict:
    out = {}
    have = set(zip(bars["symbol"], bars["session"], strict=False))
    for y in range(LO, HI + 1):
        yrs = sessions[(sessions.year == y)]
        tot = hit = 0
        for sp in spells.itertuples(index=False):
            a = pd.Timestamp(sp.start)
            b = pd.Timestamp(sp.end) if pd.notna(sp.end) else pd.Timestamp.max
            m = yrs[(yrs >= a) & (yrs < b)]
            tot += len(m)
            hit += sum((sp.symbol, d) in have for d in m)
        out[y] = {"member_days": tot, "covered_share_of_member_days": round(hit / tot, 4) if tot else None}
    return out


def judge(t: pd.DataFrame, years: dict) -> dict:
    whole = float(t["bar_sessions"].sum() / t["member_sessions"].sum())
    worst = min(v["covered_share_of_member_days"] for v in years.values())
    rem = t[t["removed"]]
    rem_cov = float(rem["covered"].mean()) if len(rem) else None
    cov_rm = float(t.loc[t["covered"], "removed"].mean()) if t["covered"].any() else 0.0
    unc_rm = float(t.loc[~t["covered"], "removed"].mean()) if (~t["covered"]).any() else 0.0
    gap = abs(cov_rm - unc_rm) * 100
    s5 = {
        "member_days_whole_block": [round(whole, 4), whole >= SECTION5["member_days_whole_block"]],
        "member_days_worst_year": [worst, worst >= SECTION5["member_days_worst_year"]],
        "removed_spells_covered": [
            None if rem_cov is None else round(rem_cov, 4),
            rem_cov is not None and rem_cov >= SECTION5["removed_spells_covered"],
        ],
        "removal_gap_points": [
            round(gap, 1),
            gap <= SECTION5["removal_gap_points_max"],
        ],
    }
    probe = {
        "every_year": all(v["covered_share_of_member_days"] >= 0.95 for v in years.values()),
        "removed": rem_cov is not None and rem_cov >= PROBE_USABLE["removed_covered"],
    }
    miss = {}
    for k, part in (("removed", t[t["removed"]]), ("not_removed", t[~t["removed"]])):
        m = int(part["member_sessions"].sum())
        miss[k] = {
            "member_days": m,
            "missing_member_days": int(m - part["bar_sessions"].sum()),
            "missing_share": round(float(1 - part["bar_sessions"].sum() / m), 4) if m else None,
        }
    return {
        "missing_member_days_by_removal": miss,
        "section5": s5,
        "section5_pass": all(v[1] for v in s5.values()),
        "probe_thresholds": probe,
        "probe_pass": all(probe.values()),
        "uncovered_spells": int((~t["covered"]).sum()),
        "removed_spells": len(rem),
        "covered_removal_share": round(cov_rm, 4),
        "uncovered_removal_share": round(unc_rm, 4),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default="latest:sp500_daily_v1")
    a = ap.parse_args(argv)
    manifest, data = load_snapshot(resolve_snapshot(a.snapshot))
    bars, spells = data["bars"], data["membership"]
    bars = bars[np.isfinite(bars["close"]) & (bars["close"] > 0)][["symbol", "session"]].copy()
    bars["session"] = pd.to_datetime(bars["session"])
    spells = spells.copy()
    spells["start"] = pd.to_datetime(spells["start"])
    spells["end"] = pd.to_datetime(spells["end"])
    sessions = expected_sessions(CAL_START, CAL_END)
    calendar_check = session_check(bars, sessions)
    bars = bars[bars["symbol"].isin(set(spells["symbol"])) & bars["session"].isin(sessions)]
    bars, dropped = drop_reused_segments(bars.assign(close=1.0), spells, sessions, GAP_SESSIONS)
    bars = bars[["symbol", "session"]]

    t = spell_table(bars, spells, sessions)
    years = by_year(bars, spells, sessions)
    unc = t[~t["covered"]].sort_values("share")
    report = {
        "snapshot": manifest["snapshot_id"],
        "window": [f"{LO}-01-01", f"{HI}-12-31"],
        "source": "research panel bars (Alpaca), same reuse guard as the experiments",
        "reads": "bar presence per member session only; no prices, returns or results",
        "spell_covered_rule": f"real bars on >= {SPELL_COVERED:.0%} of the spell's member sessions",
        "spells": len(t),
        "symbols": int(t["symbol"].nunique()),
        "reused_segments_dropped": len(dropped),
        "denominator": calendar_check,
        "by_year": years,
        "verdict": judge(t, years),
        "uncovered_examples": [
            {
                "symbol": r.symbol,
                "a": str(r.a.date()),
                "b": str(r.b.date()),
                "removed": bool(r.removed),
                "bar_share": round(float(r.share), 3),
                "member_sessions": int(r.member_sessions),
                "first_bar": None if pd.isna(r.first_bar) else str(r.first_bar.date()),
                "last_bar": None if pd.isna(r.last_bar) else str(r.last_bar.date()),
            }
            for r in unc.head(40).itertuples()
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"panel_coverage__{manifest['snapshot_id']}__{LO}_{HI}.json"
    path.write_text(json.dumps(report, indent=1, default=str))
    brief = {
        "calendar_agrees_with_panel": calendar_check["agrees"],
        "calendar_sessions_with_no_bars": calendar_check["calendar_sessions_with_no_bars"],
        "spells": len(t),
        "by_year": years,
        "verdict": report["verdict"],
        "uncovered_spells": report["uncovered_examples"],
    }
    print(json.dumps(brief, indent=1, default=str))
    print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
